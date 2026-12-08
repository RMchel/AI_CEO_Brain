import os
import re
import time
import html
import sqlite3
import itertools
from datetime import datetime, timedelta
import sanity_guard as sg

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DESKTOP_DIR = os.path.dirname(BASE_DIR)
PPA_DIR = os.path.join(DESKTOP_DIR, "PPA_bot")
PPA_DB = os.path.join(PPA_DIR, "ppa_memory.db")


def trim_text(text, max_chars=1500):
    return "".join(itertools.islice(str(text or ""), max_chars))


def inspect_ppa_db_readonly(ticker="FIGHTUSDT"):
    if not os.path.exists(PPA_DB):
        return f"База ppa_memory.db не найдена по пути: {PPA_DB}"

    findings = []
    uri = f"file:{PPA_DB}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        findings.append(f"Таблицы в ppa_memory.db: {', '.join(tables)}")

        for tbl in tables:
            cols = [c[1] for c in conn.execute(f"PRAGMA table_info({tbl})").fetchall()]
            if not cols:
                continue
            where_clause = " OR ".join(f"CAST({c} AS TEXT) LIKE ?" for c in cols)
            params = [f"%{ticker}%"] * len(cols)
            rows = conn.execute(
                f"SELECT * FROM {tbl} WHERE {where_clause} ORDER BY rowid DESC LIMIT 10",
                params,
            ).fetchall()
            if rows:
                findings.append(f"Таблица [{tbl}] ({', '.join(cols)}):")
                for row in rows:
                    findings.append("  -> " + " | ".join(str(v) for v in row))
        conn.close()
    except Exception as e:
        findings.append(f"Ошибка чтения БД: {e}")

    if len(findings) <= 1:
        findings.append(f"Прямых записей по {ticker} в таблицах ppa_memory.db не найдено.")
    return "\n".join(findings)


def inspect_ppa_logs_4h(ticker="FIGHTUSDT"):
    if not os.path.exists(PPA_DIR):
        return f"Папка PPA_bot не найдена: {PPA_DIR}"

    cutoff_ts = time.time() - 4 * 3600
    matched_lines = []

    for root_dir, _, files in os.walk(PPA_DIR):
        for fname in files:
            if not fname.lower().endswith((".log", ".txt", ".csv")):
                continue
            fpath = os.path.join(root_dir, fname)
            try:
                if os.path.getmtime(fpath) < cutoff_ts:
                    continue
                with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if ticker in line.upper() or ("IN_PLAY" in line.upper() and "ATR" in line.upper()):
                            clean_l = re.sub(r"\s+", " ", line).strip()
                            if clean_l and clean_l not in matched_lines:
                                matched_lines.append(f"[{fname}] {trim_text(clean_l, 180)}")
                            if len(matched_lines) >= 20:
                                break
            except Exception:
                continue

    if not matched_lines:
        return f"В логах PPA_bot за последние 4 часа строк по {ticker} не найдено."
    return "\n".join(matched_lines)


def run_fight_audit():
    print("🔍 Запускаю Read-Only рентген PPA_bot по тикеру FIGHTUSDT...")
    db_report = inspect_ppa_db_readonly("FIGHTUSDT")
    log_report = inspect_ppa_logs_4h("FIGHTUSDT")

    facts = (
        f"ПРОВЕРКА ПАМЯТИ И ЛОГОВ PPA_BOT ЗА 4 ЧАСА (FIGHTUSDT):\n"
        f"{db_report}\n\n"
        f"ЛОГИ ЗА 4 ЧАСА:\n{log_report}\n\n"
        f"ДАННЫЕ СКРИНЕРА ПО FIGHTUSDT:\n"
        f"Цена +32.9% за 24ч (+3.6% за 1ч), дневной ATR 263%, объём 1ч 30.7x к 7д, "
        f"позиция 91% в 7д диапазоне, стакан Ask $6,584 против Bid $1,212, впереди разлоки токена."
    )

    question = (
        "Фиксировал ли сканер FIGHTUSDT в seen_coins за последние 4 часа, и нужно ли расширять "
        "окно in_play.py для монет, делающих +25%..+40% за 1-2 часа при экстремальном объёме, "
        "если дневной запас хода (ATR) уже превысил 140%?"
    )

    print("🧠 Передаю факты на Совет Тяжеловесов...")
    verdict = sg.run_council_debate(question, trim_text(facts, 2600))
    if not verdict:
        verdict = sg.ask_ai(
            "deepseek/deepseek-v4.1-flash",
            "Ты — Генеральный директор AI-CEO. Дай чёткий инженерный вывод по проверке FIGHTUSDT и фильтру ATR > 140% без звёздочек.",
            facts,
            max_tokens=1500,
        )

    clean_v = (verdict or "Проверка завершена.").replace("**", "").strip()
    short_facts = trim_text(db_report, 650)

    msg = (
        f"🔬 <b>СПЕЦ-ПРОВЕРКА КРИПТО-ДЕСКА: FIGHTUSDT (Read-Only)</b>\n\n"
        f"🗄️ <b>Что найдено в памяти PPA:</b>\n<code>{html.escape(short_facts)}</code>\n\n"
        f"⚖️ <b>Вердикт Совета Тяжеловесов по окну in_play.py (ATR &gt; 140%):</b>\n"
        f"<i>{html.escape(clean_v)}</i>"
    )

    if sg.send_tg(msg):
        print("📨 Отчёт по FIGHTUSDT отправлен в Telegram-кабинет AI-CEO!")
    else:
        print("⚠️ Не удалось отправить в Telegram. Вывод в консоль:\n", clean_v)


if __name__ == "__main__":
    run_fight_audit()

