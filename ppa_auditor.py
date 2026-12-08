import os
import re
import json
import time
import html
import hashlib
import sqlite3
import itertools
from datetime import datetime
import sanity_guard as sg

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CEO_DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")


def trim_text(text, max_chars=900):
    return "".join(itertools.islice(str(text or ""), max_chars))


def find_ppa_dir():
    parent = os.path.dirname(BASE_DIR)
    candidates = (
        os.path.join(parent, "PPA_bot"),
        os.path.join(parent, "PPA_Trader"),
        os.path.join(parent, "ppa_bot"),
    )
    for c in candidates:
        if os.path.isdir(c):
            return c
    if os.path.isdir(parent):
        for name in os.listdir(parent):
            if "ppa" in name.lower() and os.path.isdir(os.path.join(parent, name)):
                return os.path.join(parent, name)
    return ""


def find_ppa_dbs(ppa_dir):
    dbs = []
    if not ppa_dir or not os.path.isdir(ppa_dir):
        return dbs
    for root, _, files in os.walk(ppa_dir):
        for f in files:
            if f.endswith((".db", ".sqlite", ".sqlite3")) and "backup" not in root.lower():
                dbs.append(os.path.join(root, f))
    return dbs


def open_ro_db(db_path):
    uri = f"file:{db_path}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=5)


def init_auditor_memory():
    conn = sqlite3.connect(CEO_DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ppa_revision_state (
            item_key TEXT PRIMARY KEY,
            item_hash TEXT,
            details TEXT,
            updated_ts TEXT
        )
    """)
    conn.commit()
    conn.close()


def detect_ppa_changes(ppa_dir, db_paths):
    init_auditor_memory()
    if not ppa_dir:
        return []

    current_map = {}
    for root, dirs, files in os.walk(ppa_dir):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", "venv", ".venv") and "backup" not in d.lower()]
        for f in files:
            if f.endswith((".py", ".json", ".ini", ".cfg", ".txt")) and "key" not in f.lower():
                full_p = os.path.join(root, f)
                rel_p = os.path.relpath(full_p, ppa_dir)
                try:
                    with open(full_p, "rb") as fp:
                        h = hashlib.md5(fp.read()).hexdigest()
                    current_map[f"FILE:{rel_p}"] = (h, f"Файл кода/конфига: {rel_p}")
                except Exception:
                    pass

    for db_p in db_paths:
        db_name = os.path.basename(db_p)
        try:
            conn = open_ro_db(db_p)
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for t in tables:
                cols = conn.execute(f"PRAGMA table_info('{t}')").fetchall()
                col_sig = json.dumps([(c[1], c[2], c[4]) for c in cols], ensure_ascii=False)
                h = hashlib.md5(col_sig.encode("utf-8")).hexdigest()
                current_map[f"TABLE:{db_name}:{t}"] = (h, f"Таблица {t} ({len(cols)} полей): {[c[1] for c in cols]}")
            conn.close()
        except Exception:
            pass

    conn = sqlite3.connect(CEO_DB_PATH)
    old_rows = dict(conn.execute("SELECT item_key, item_hash FROM ppa_revision_state").fetchall())
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    changes = []

    for k, (new_h, desc) in current_map.items():
        old_h = old_rows.get(k)
        if old_h is None:
            changes.append(f"+ Новый элемент: {desc}")
        elif old_h != new_h:
            changes.append(f"~ Обновлено: {desc}")
        conn.execute(
            "INSERT OR REPLACE INTO ppa_revision_state (item_key, item_hash, details, updated_ts) VALUES (?, ?, ?, ?)",
            (k, new_h, desc, now_str),
        )

    if changes:
        summary_txt = "; ".join(itertools.islice(changes, 6))
        conn.execute(
            "INSERT INTO pain_bank (ts, source, category, pain_text, bonus_idea, score, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (now_str, "Авто-ревизор PPA", "PPA_UPDATE", f"Изменение структуры PPA_bot: {trim_text(summary_txt, 250)}", "Учитывать новую архитектуру PPA при анализе", 8, "ACTIVE"),
        )

    conn.commit()
    conn.close()
    return changes
def parse_any_ts(val):
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        v = float(val)
        if v > 1e12:
            v = v / 1000.0
        if 1.5e9 < v < 3e9:
            return v
        return 0.0
    s = str(val).strip()
    if s.isdigit():
        return parse_any_ts(float(s))
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(trim_text(s, 19), fmt)
            return dt.timestamp()
        except Exception:
            pass
    return 0.0


def scan_adaptive_heartbeats(ppa_dir, db_paths):
    now_ts = time.time()
    workers = {}
    wal_age_min = -1

    for db_p in db_paths:
        wal_p = db_p + "-wal"
        if os.path.exists(wal_p):
            age_m = max(0, int((now_ts - os.path.getmtime(wal_p)) / 60))
            if wal_age_min < 0 or age_m < wal_age_min:
                wal_age_min = age_m

        try:
            conn = open_ro_db(db_p)
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for t in tables:
                cols = [c[1] for c in conn.execute(f"PRAGMA table_info('{t}')").fetchall()]
                low_cols = [c.lower() for c in cols]
                ts_cols = [cols[i] for i, c in enumerate(low_cols) if any(k in c for k in ("ts", "time", "updated", "seen", "heartbeat", "date"))]
                name_cols = [cols[i] for i, c in enumerate(low_cols) if any(k in c for k in ("worker", "module", "service", "bot", "mode", "name", "process"))]

                if not ts_cols:
                    continue

                t_col = ts_cols[0]
                if name_cols and ("heartbeat" in t.lower() or "worker" in t.lower() or "status" in t.lower() or "pulse" in t.lower()):
                    n_col = name_cols[0]
                    rows = conn.execute(f"SELECT {n_col}, MAX({t_col}) FROM '{t}' GROUP BY {n_col}").fetchall()
                    for w_name, raw_t in rows:
                        ts_val = parse_any_ts(raw_t)
                        if ts_val > 0 and w_name:
                            age_m = max(0, int((now_ts - ts_val) / 60))
                            workers[str(w_name)] = age_m
                else:
                    row = conn.execute(f"SELECT MAX({t_col}) FROM '{t}'").fetchone()
                    if row and row[0]:
                        ts_val = parse_any_ts(row[0])
                        if ts_val > 0:
                            age_m = max(0, int((now_ts - ts_val) / 60))
                            if age_m <= 1440:
                                workers[f"БД:{t}"] = age_m
            conn.close()
        except Exception:
            pass

    if ppa_dir and os.path.isdir(ppa_dir):
        for root, dirs, files in os.walk(ppa_dir):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", "venv", ".venv")]
            is_backup_dir = "backup" in root.lower()
            for f in files:
                fp = os.path.join(root, f)
                try:
                    age_m = max(0, int((now_ts - os.path.getmtime(fp)) / 60))
                    if is_backup_dir and age_m <= 1440:
                        prev = workers.get("backup_archive", 9999)
                        if age_m < prev:
                            workers["backup_archive"] = age_m
                    elif not is_backup_dir and f.endswith((".log", ".json", ".db", ".sqlite", ".txt")) and age_m <= 120:
                        workers[f"Файл:{f}"] = age_m
                except Exception:
                    pass

    return workers, wal_age_min
def read_night_desk_and_signals(db_paths):
    desk_info = {
        "session": "не найдена",
        "balance": 0.0,
        "pnl": 0.0,
        "open_pos": 0,
        "total_trades": 0,
        "wins": 0,
        "active": False,
    }
    signals_24h = []
    weights_top = []

    for db_p in db_paths:
        try:
            conn = open_ro_db(db_p)
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]

            if "night_desk_account" in tables:
                cols = [c[1] for c in conn.execute("PRAGMA table_info('night_desk_account')").fetchall()]
                row = conn.execute("SELECT * FROM night_desk_account ORDER BY rowid DESC LIMIT 1").fetchone()
                if row:
                    rec = dict(zip(cols, row))
                    desk_info["session"] = str(rec.get("session_id") or rec.get("id") or "ACTIVE")
                    desk_info["balance"] = float(rec.get("balance_usdt") or rec.get("balance") or rec.get("equity") or 0.0)
                    desk_info["pnl"] = float(rec.get("pnl_24h") or rec.get("daily_pnl") or rec.get("realized_pnl") or 0.0)
                    desk_info["total_trades"] = int(rec.get("session_trades") or rec.get("total_trades") or 0)
                    desk_info["wins"] = int(rec.get("wins") or rec.get("win_trades") or 0)
                    st_val = str(rec.get("status") or rec.get("is_active") or "1").lower()
                    desk_info["active"] = st_val in ("1", "true", "active", "on", "running")

            if "night_desk_orders" in tables:
                cols = [c[1] for c in conn.execute("PRAGMA table_info('night_desk_orders')").fetchall()]
                if "status" in cols:
                    cnt = conn.execute("SELECT COUNT(*) FROM night_desk_orders WHERE LOWER(status) IN ('open', 'active', 'filled')").fetchone()
                    if cnt:
                        desk_info["open_pos"] = int(cnt[0])

            for t in tables:
                if "signal" in t.lower() or "alert" in t.lower() or "in_play" in t.lower():
                    cols = [c[1] for c in conn.execute(f"PRAGMA table_info('{t}')").fetchall()]
                    rows = conn.execute(f"SELECT * FROM '{t}' ORDER BY rowid DESC LIMIT 5").fetchall()
                    for r in rows:
                        rec = dict(zip(cols, r))
                        sym = rec.get("symbol") or rec.get("ticker") or rec.get("coin") or ""
                        sc = rec.get("score") or rec.get("rating") or ""
                        if sym:
                            signals_24h.append(f"{sym} (балл: {sc})" if sc != "" else f"{sym}")

            for t in tables:
                if "weight" in t.lower() or "factor" in t.lower() or "rule" in t.lower():
                    cols = [c[1] for c in conn.execute(f"PRAGMA table_info('{t}')").fetchall()]
                    rows = conn.execute(f"SELECT * FROM '{t}' ORDER BY rowid DESC LIMIT 4").fetchall()
                    for r in rows:
                        rec = dict(zip(cols, r))
                        nm = rec.get("name") or rec.get("rule_name") or rec.get("factor") or ""
                        wt = rec.get("weight") or rec.get("value") or ""
                        if nm:
                            weights_top.append(f"{nm}: {wt}")

            conn.close()
        except Exception:
            pass

    return desk_info, signals_24h, weights_top


def read_isolated_wallets(db_paths):
    wallets = []
    for db_p in db_paths:
        try:
            conn = open_ro_db(db_p)
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            if "isolated_wallets" in tables:
                rows = conn.execute(
                    "SELECT account_name, initial_usd, balance_usd, trades_count, wins_count FROM isolated_wallets ORDER BY balance_usd DESC, account_name ASC"
                ).fetchall()
                for name, init_u, bal_u, t_cnt, w_cnt in rows:
                    pnl = float(bal_u or 0) - float(init_u or 100)
                    wr = round((int(w_cnt or 0) / int(t_cnt)) * 100, 1) if int(t_cnt or 0) > 0 else 0.0
                    wallets.append({
                        "name": str(name),
                        "balance": float(bal_u or 0),
                        "pnl": pnl,
                        "trades": int(t_cnt or 0),
                        "wins": int(w_cnt or 0),
                        "wr": wr,
                    })
            conn.close()
        except Exception:
            pass
    return wallets


def check_ppa_heartbeat():
    ppa_dir = find_ppa_dir()
    if not ppa_dir:
        return True, "Папка PPA_bot не найдена", []

    db_paths = find_ppa_dbs(ppa_dir)
    workers, wal_age = scan_adaptive_heartbeats(ppa_dir, db_paths)

    issues = []
    backup_ages = [v for k, v in workers.items() if "backup" in k.lower()]
    if backup_ages and min(backup_ages) > 75:
        issues.append(f"backup_guard молчит {min(backup_ages)} мин")

    active_ages = [v for k, v in workers.items() if "backup" not in k.lower()]
    if not active_ages or min(active_ages) > 35:
        min_a = min(active_ages) if active_ages else 999
        issues.append(f"нет свежих циклов сканера/деска ({min_a} мин)")

    summary = f"Активных датчиков: {len(workers)} | WAL: {wal_age if wal_age >= 0 else '?'}м"
    return len(issues) == 0, summary, issues
def build_ppa_audit_report(with_ai_comment=True):
    ppa_dir = find_ppa_dir()
    if not ppa_dir:
        return "⚠️ Папка PPA_bot не найдена рядом с AI_CEO_Brain."

    db_paths = find_ppa_dbs(ppa_dir)
    changes = detect_ppa_changes(ppa_dir, db_paths)
    workers, wal_age = scan_adaptive_heartbeats(ppa_dir, db_paths)
    desk, signals, weights = read_night_desk_and_signals(db_paths)
    wallets = read_isolated_wallets(db_paths)

    backup_ages = [v for k, v in workers.items() if "backup" in k.lower()]
    b_str = f"🟢 ОК ({min(backup_ages)} мин назад)" if backup_ages else "🟡 ждёт первого цикла"

    scanner_items = [(k, v) for k, v in workers.items() if "backup" not in k.lower()]
    scanner_items.sort(key=lambda x: x[1])
    if scanner_items:
        top_s_name, top_s_age = scanner_items[0]
        s_str = f"🟢 Активен ({top_s_name}: {top_s_age} мин назад)" if top_s_age <= 25 else f"🟡 Давно ({top_s_name}: {top_s_age} мин назад)"
    else:
        s_str = "🟡 Нет свежих циклов за 24ч"

    wal_str = f"{wal_age}м" if wal_age >= 0 else "н/д"
    st_badge = "🟢 Активен" if desk["active"] else "⚪ Пауза"

    lines = [
        "📈 <b>АДАПТИВНЫЙ АУДИТ КОМПЛЕКСА PPA (Read-Only)</b>",
        f"🟢 <b>Пульс:</b> Бэкап: {b_str} | Цикл 24/7: {html.escape(s_str)} | WAL: {wal_str}",
        "",
        f"🌙 <b>Ночной авто-деск ({html.escape(desk['session'])}):</b>",
        f"• Баланс: <b>{desk['balance']:.2f} USDT</b> (24ч: {desk['pnl']:+.2f} USDT)",
        f"• Позиций открыто: <b>{desk['open_pos']}</b> | Сделок: <b>{desk['total_trades']}</b> (Побед: {desk['wins']})",
        f"• Защита: {st_badge}",
    ]

    if wallets:
        lines.append("\n🧪 <b>Рейтинг 4 изолированных лабораторий ($100 × 4):</b>")
        for w in wallets:
            badge = "🟢" if w["pnl"] > 0 else ("🔴" if w["pnl"] < 0 else "⚪")
            lines.append(
                f"{badge} <code>{html.escape(w['name'])}</code>: <b>${w['balance']:.2f}</b> ({w['pnl']:+.2f}$) | "
                f"Сделок: {w['trades']} (W:{w['wins']}, WR:{w['wr']}%)"
            )

    if signals:
        lines.append("\n🎯 <b>Свежие сигналы рынка:</b>")
        for s in itertools.islice(signals, 4):
            lines.append(f"• {html.escape(s)}")

    if weights:
        lines.append("\n⚖️ <b>Активные веса/правила:</b>")
        for w in itertools.islice(weights, 4):
            lines.append(f"• {html.escape(w)}")

    if changes:
        lines.append("\n🔄 <b>Авто-фиксация изменений PPA_bot (учтено в памяти штаба):</b>")
        for ch in itertools.islice(changes, 6):
            lines.append(f"• {html.escape(trim_text(ch, 110))}")

    report_body = "\n".join(lines)

    if with_ai_comment:
        sys_p = (
            "Ты — Математик и Риск-менеджер Совета Тяжеловесов. Дай краткий вывод в 3–4 предложениях на чистом русском языке "
            "по телеметрии торгового бота PPA_bot и зафиксированным изменениям структуры. Без звёздочек."
        )
        ai_verdict = sg.ask_ai("deepseek/deepseek-v4.1-flash", sys_p, report_body, max_tokens=800, temperature=0.3)
        if ai_verdict:
            clean_v = ai_verdict.replace("**", "").strip()
            report_body += f"\n\n🧮 <b>Вердикт Математика Совета:</b>\n<i>{html.escape(clean_v)}</i>"

    return report_body


def get_short_ppa_summary_for_ceo():
    ppa_dir = find_ppa_dir()
    if not ppa_dir:
        return "PPA_bot: папка не подключена."
    db_paths = find_ppa_dbs(ppa_dir)
    changes = detect_ppa_changes(ppa_dir, db_paths)
    workers, _ = scan_adaptive_heartbeats(ppa_dir, db_paths)
    desk, _, _ = read_night_desk_and_signals(db_paths)
    wallets = read_isolated_wallets(db_paths)
    active_cnt = sum(1 for v in workers.values() if v <= 30)
    chg_note = f" | Зафиксировано правок структуры: {len(changes)}" if changes else ""
    w_str = ""
    if wallets:
        w_parts = [f"{w['name'].replace('_100', '')}: ${w['balance']:.2f} ({w['pnl']:+.2f}$, {w['trades']} сд.)" for w in wallets]
        w_str = " | 4 Кошелька ($100): " + "; ".join(w_parts)
    return (
        f"Деск {desk['session']}: баланс {desk['balance']:.2f} USDT (PnL {desk['pnl']:+.2f}), "
        f"позиций {desk['open_pos']}, активных датчиков 24/7: {active_cnt}{chg_note}{w_str}."
    )
