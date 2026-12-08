import re
import ast
import html
import json
import math
import sqlite3
import time
from datetime import datetime
import sanity_guard as sg

CEO_DB_PATH = r"C:\Users\Алексей\Desktop\AI_CEO_Brain\ceo_brain.db"
PPA_DB_PATH = r"C:\Users\Алексей\Desktop\PPA_bot\ppa_trades.db"
TEST_DURATION_SEC = 7 * 86400  # 7 дней автономного теневого теста
MAX_CONCURRENT_TESTS = 3       # Максимум 3 формулы одновременно в 7-дневном тесте


def init_pipeline_db():
    conn = sqlite3.connect(CEO_DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS rnd_pipeline_tasks (
            item_id TEXT PRIMARY KEY,
            source TEXT,
            title TEXT,
            url TEXT,
            audit_notes TEXT,
            status TEXT DEFAULT 'QUEUED',
            formula_name TEXT DEFAULT '',
            formula_desc TEXT DEFAULT '',
            py_func_code TEXT DEFAULT '',
            started_ts REAL DEFAULT 0,
            finished_ts REAL DEFAULT 0,
            verdict_summary TEXT DEFAULT ''
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS rnd_formula_votes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id TEXT,
            symbol TEXT,
            signal_ts_ms INTEGER,
            vote_pass INTEGER,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def is_safe_formula_code(code_str: str) -> bool:
    """AST-песочница: разрешает ТОЛЬКО чистую математику внутри def check_formula(ctx):"""
    if not code_str or "def check_formula" not in code_str:
        return False
    try:
        tree = ast.parse(code_str)
    except SyntaxError:
        return False

    forbidden_nodes = (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.With, ast.AsyncWith, ast.Try)
    forbidden_names = {"open", "exec", "eval", "compile", "__import__", "os", "sys", "subprocess", "requests", "socket", "sqlite3"}

    for node in ast.walk(tree):
        if isinstance(node, forbidden_nodes):
            return False
        if isinstance(node, ast.Name) and node.id in forbidden_names:
            return False
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return False
    return True


def run_sandbox_formula(code_str: str, ctx: dict) -> bool:
    """Безопасно исполняет проверенную AST-формулу на словаре метрик сигнала."""
    if not is_safe_formula_code(code_str):
        return True
    safe_builtins = {"abs": abs, "min": min, "max": max, "round": round, "float": float, "int": int, "bool": bool, "len": len, "sum": sum}
    local_env = {"math": math}
    try:
        exec(compile(code_str, "<rnd_sandbox>", "exec"), {"__builtins__": safe_builtins}, local_env)
        fn = local_env.get("check_formula")
        if callable(fn):
            return bool(fn(ctx))
    except Exception:
        return True
    return True


def sync_new_discoveries_to_pipeline() -> int:
    """Автоматически переносит все новые одобренные находки из R&D-сканера в очередь конвейера."""
    init_pipeline_db()
    conn = sqlite3.connect(CEO_DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT item_id, source, title, url, audit_notes
        FROM rnd_scanned_items_v4
        WHERE audit_passed = 1 AND audit_score >= 5
        ORDER BY audit_score DESC, stars DESC
    """)
    rows = cur.fetchall()
    added = 0
    for item_id, src, title, url, notes in rows:
        cur.execute("SELECT 1 FROM rnd_pipeline_tasks WHERE item_id = ?", (item_id,))
        if cur.fetchone():
            continue
        cur.execute("""
            INSERT INTO rnd_pipeline_tasks (item_id, source, title, url, audit_notes, status)
            VALUES (?, ?, ?, ?, ?, 'QUEUED')
        """, (item_id, src, title, url, notes))
        added += 1
    conn.commit()
    conn.close()
    return added
def auto_launch_next_shadow_test() -> str:
    """Без участия человека берёт лучшую идею из очереди, синтезирует Python-формулу и запускает 7-дневный тест."""
    init_pipeline_db()
    conn = sqlite3.connect(CEO_DB_PATH)
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM rnd_pipeline_tasks WHERE status = 'SHADOW_7D'")
    active_cnt = next(iter(cur.fetchone() or (0,)), 0)
    if active_cnt >= MAX_CONCURRENT_TESTS:
        conn.close()
        return ""

    cur.execute("SELECT item_id, source, title, url, audit_notes FROM rnd_pipeline_tasks WHERE status = 'QUEUED' LIMIT 1")
    row = cur.fetchone()
    if not row:
        conn.close()
        return ""

    item_id, source, title, url, notes = row
    sys_prompt = (
        "Ты — quant-разработчик крипто-алгоритмов Bybit. Преврати идею репозитория в компактную Python-функцию фильтрации ложных сигналов.\n"
        "Реальные ключи словаря ctx: clean_liq (float, USDT стакана), score (float, 1..10), stop_pct (float, % до стопа), tp1_pct (float, % до TP1), rr_ratio (float, отношение TP1/SL), buys_pct (float, 0..100), oi_1h (float, %), chg_24h (float, %).\n"
        "Правила:\n"
        "1. Функция должна называться СТРОГО def check_formula(ctx): и возвращать True (вход разрешён) или False (отсеять ловушку). Используй ctx.get('key', default).\n"
        "2. НИКАКИХ import, open, сетевых запросов — только чистая математика и сравнения.\n"
        "Отвечай СТРОГО JSON:\n"
        '{"name": "Короткое название правила на русском", "desc": "1 предложение: что именно отсеивает формула", "code": "def check_formula(ctx):\\n    ..."}'
    )
    user_msg = f"Источник: {source}\nНазвание: {title}\nЗаметки аудита: {notes}"

    raw_ai = sg.ask_ai("deepseek/deepseek-v4.1-flash", sys_prompt, user_msg, max_tokens=1000, temperature=0.2)
    try:
        clean_json = raw_ai.strip()
        if "```" in clean_json:
            clean_json = clean_json.split("```")[1].lstrip("json").strip()
        parsed = json.loads(clean_json)
    except Exception:
        cur.execute("UPDATE rnd_pipeline_tasks SET status = 'ARCHIVED', verdict_summary = 'Не удалось формализовать правило' WHERE item_id = ?", (item_id,))
        conn.commit()
        conn.close()
        return ""

    f_name = str(parsed.get("name") or title)[:90]
    f_desc = str(parsed.get("desc") or notes)[:240]
    f_code = str(parsed.get("code") or "")

    sample_ctx = {"clean_liq": 25000.0, "buys_pct": 64.0, "oi_1h": 3.5, "funding": 0.02, "chg_24h": 14.0, "chg_1h": 2.1, "score": 8.0}
    if not is_safe_formula_code(f_code):
        cur.execute("UPDATE rnd_pipeline_tasks SET status = 'ARCHIVED', verdict_summary = 'Не прошла AST-проверку безопасности' WHERE item_id = ?", (item_id,))
        conn.commit()
        conn.close()
        return ""

    _ = run_sandbox_formula(f_code, sample_ctx)
    now_ts = time.time()
    cur.execute("""
        UPDATE rnd_pipeline_tasks
        SET status = 'SHADOW_7D', formula_name = ?, formula_desc = ?, py_func_code = ?, started_ts = ?
        WHERE item_id = ?
    """, (f_name, f_desc, f_code, now_ts, item_id))
    conn.commit()
    conn.close()

    sg.send_tg(
        f"🧪 <b>R&amp;D АВТО-КОНВЕЙЕР: ЗАПУЩЕН 7-ДНЕВНЫЙ ТЕНЕВОЙ ТЕСТ</b>\n"
        f"📌 Правило: <b>{html.escape(f_name)}</b>\n"
        f"🔍 Суть: <i>{html.escape(f_desc)}</i>\n"
        f"📚 Источник: <a href=\"{html.escape(url)}\">{html.escape(title)}</a>\n"
        f"⏳ <i>Формула работает в песочнице без влияния на ордера. Через 7 дней пришлю вердикт с цифрами Winrate.</i>"
    )
    return f_name


def evaluate_new_ppa_signals_in_shadow():
    """Тихо прогоняет все активные 7-дневные формулы по новым сигналам из ppa_trades.db."""
    init_pipeline_db()
    ceo_conn = sqlite3.connect(CEO_DB_PATH)
    ceo_cur = ceo_conn.cursor()
    ceo_cur.execute("SELECT item_id, py_func_code FROM rnd_pipeline_tasks WHERE status = 'SHADOW_7D'")
    active_formulas = ceo_cur.fetchall()
    if not active_formulas:
        ceo_conn.close()
        return

    try:
        ppa_conn = sqlite3.connect(PPA_DB_PATH, timeout=15.0)
        ppa_cur = ppa_conn.cursor()
        cutoff_ms = int((time.time() - 86400) * 1000)
        ppa_cur.execute("""
            SELECT symbol, ts_ms, score, clean_liq_usdt, entry_price, stop_loss, tp1_price, factors
            FROM shadow_signals
            WHERE ts_ms >= ?
        """, (cutoff_ms * 7,))
        recent_sigs = ppa_cur.fetchall()
        ppa_conn.close()
    except Exception:
        ceo_conn.close()
        return

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for item_id, code_str in active_formulas:
        for sym, ts_ms, sc, clean_liq, ep, sl, tp1, fac in recent_sigs:
            ceo_cur.execute("SELECT 1 FROM rnd_formula_votes WHERE item_id = ? AND symbol = ? AND signal_ts_ms = ?", (item_id, sym, ts_ms))
            if ceo_cur.fetchone():
                continue
            ep_f = float(ep or 0)
            sl_pct = abs(ep_f - float(sl or ep_f)) / ep_f * 100.0 if ep_f > 0 else 1.0
            tp_pct = abs(float(tp1 or ep_f) - ep_f) / ep_f * 100.0 if ep_f > 0 else 1.5
            rr = round(tp_pct / sl_pct, 2) if sl_pct > 0 else 1.5
            fac_s = str(fac or "")
            m_b = re.search(r"buy[s_]?[:=]\s*([0-9.]+)", fac_s, re.I)
            m_o = re.search(r"oi[:=]\s*([+-]?[0-9.]+)", fac_s, re.I)
            m_c = re.search(r"24h[:=]\s*([+-]?[0-9.]+)", fac_s, re.I)
            ctx = {
                "clean_liq": float(clean_liq or 0),
                "score": float(sc or 7.0),
                "stop_pct": round(sl_pct, 3),
                "tp1_pct": round(tp_pct, 3),
                "rr_ratio": rr,
                "buys_pct": float(m_b.group(1)) if m_b else 60.0,
                "oi_1h": float(m_o.group(1)) if m_o else 2.5,
                "chg_24h": float(m_c.group(1)) if m_c else 12.0,
            }
            vote = 1 if run_sandbox_formula(code_str, ctx) else 0
            ceo_cur.execute("""
                INSERT INTO rnd_formula_votes (item_id, symbol, signal_ts_ms, vote_pass, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (item_id, sym, ts_ms, vote, now_str))

    ceo_conn.commit()
    ceo_conn.close()
def review_completed_7d_tests():
    """Проверяет формулы, отработавшие 7 дней, сверяет с реальными исходами Bybit и выносит вердикт."""
    init_pipeline_db()
    ceo_conn = sqlite3.connect(CEO_DB_PATH)
    ceo_cur = ceo_conn.cursor()
    ceo_cur.execute("SELECT item_id, formula_name, formula_desc, url, started_ts FROM rnd_pipeline_tasks WHERE status = 'SHADOW_7D'")
    running = ceo_cur.fetchall()
    if not running:
        ceo_conn.close()
        return

    outcomes_map = {}
    try:
        ppa_conn = sqlite3.connect(PPA_DB_PATH, timeout=15.0)
        ppa_cur = ppa_conn.cursor()
        ppa_cur.execute("SELECT symbol, ts_ms, status FROM shadow_signals WHERE status IN ('HIT_TP1', 'HIT_SL')")
        for sym, ts_ms, st in ppa_cur.fetchall():
            outcomes_map[(sym, ts_ms)] = (st == "HIT_TP1")
        ppa_conn.close()
    except Exception:
        pass

    now_ts = time.time()
    for item_id, f_name, f_desc, url, started_ts in running:
        if (now_ts - float(started_ts or now_ts)) < TEST_DURATION_SEC:
            continue

        ceo_cur.execute("SELECT symbol, signal_ts_ms, vote_pass FROM rnd_formula_votes WHERE item_id = ?", (item_id,))
        votes = ceo_cur.fetchall()

        pass_wins = pass_tot = block_wins = block_tot = 0
        for sym, ts_ms, v_pass in votes:
            if (sym, ts_ms) not in outcomes_map:
                continue
            is_win = outcomes_map[(sym, ts_ms)]
            if v_pass == 1:
                pass_tot += 1
                if is_win:
                    pass_wins += 1
            else:
                block_tot += 1
                if is_win:
                    block_wins += 1

        wr_pass = (pass_wins / pass_tot * 100.0) if pass_tot > 0 else 0.0
        wr_block = (block_wins / block_tot * 100.0) if block_tot > 0 else 0.0
        gain = wr_pass - wr_block

        if pass_tot >= 5 and wr_pass >= 55.0 and gain >= 8.0:
            new_status = "PROVEN_READY"
            verdict = f"ДОКАЗАНО ЗА 7 ДНЕЙ: Winrate одобренных {wr_pass:.0f}% ({pass_wins}/{pass_tot}) против отсеянных {wr_block:.0f}% (прирост +{gain:.0f}%). Готово к внедрению!"
            sg.send_tg(
                f"🏆 <b>R&amp;D КОНВЕЙЕР: ФОРМУЛА ДОКАЗАЛА ЭФФЕКТИВНОСТЬ!</b>\n"
                f"✅ Правило: <b>{html.escape(f_name)}</b>\n"
                f"📊 Результат 7 дней: <b>{html.escape(verdict)}</b>\n"
                f"🔗 Источник: <a href=\"{html.escape(url)}\">Открыть код</a>\n"
                f"💡 <i>Напишите «внедряй» — вошью это правило в боевой фильтр PPA_bot.</i>"
            )
        else:
            new_status = "ARCHIVED"
            verdict = f"ОТКЛОНЕНО ПО ИТОГАМ 7 ДНЕЙ: выборка {pass_tot + block_tot} сделок, Winrate {wr_pass:.0f}% vs {wr_block:.0f}% (не дало прироста)."

        ceo_cur.execute("""
            UPDATE rnd_pipeline_tasks
            SET status = ?, finished_ts = ?, verdict_summary = ?
            WHERE item_id = ?
        """, (new_status, now_ts, verdict, item_id))

    ceo_conn.commit()
    ceo_conn.close()


def get_pipeline_status_text() -> str:
    init_pipeline_db()
    conn = sqlite3.connect(CEO_DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM rnd_pipeline_tasks WHERE status = 'QUEUED'")
    q_cnt = next(iter(cur.fetchone() or (0,)), 0)
    cur.execute("SELECT formula_name, started_ts FROM rnd_pipeline_tasks WHERE status = 'SHADOW_7D'")
    active_rows = cur.fetchall()
    cur.execute("SELECT formula_name, verdict_summary FROM rnd_pipeline_tasks WHERE status = 'PROVEN_READY' ORDER BY finished_ts DESC LIMIT 3")
    proven_rows = cur.fetchall()
    conn.close()

    lines = [f"🧪 <b>R&amp;D АВТО-КОНВЕЙЕР (Очередь: {q_cnt} | В 7-дневном тесте: {len(active_rows)}/{MAX_CONCURRENT_TESTS}):</b>"]
    for name, st_ts in active_rows:
        days_left = max(0.0, 7.0 - (time.time() - float(st_ts or time.time())) / 86400.0)
        lines.append(f"• 🔄 Тестируется: <b>{html.escape(name)}</b> (осталось {days_left:.1f} дн.)")
    for name, verd in proven_rows:
        lines.append(f"• 🏆 Готово к внедрению: <b>{html.escape(name)}</b> — {html.escape(verd)}")
    if not active_rows and not proven_rows:
        lines.append("• Ожидает первых находок для запуска в 7-дневный цикл.")
    return "\n".join(lines)


def run_autonomous_rnd_pipeline():
    """Полный автономный цикл конвейера без нажатия клавиш."""
    sync_new_discoveries_to_pipeline()
    auto_launch_next_shadow_test()
    evaluate_new_ppa_signals_in_shadow()
    review_completed_7d_tests()


if __name__ == "__main__":
    run_autonomous_rnd_pipeline()
    print(get_pipeline_status_text())
