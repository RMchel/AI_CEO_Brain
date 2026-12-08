import os
import re
import time
import html
import sqlite3
import itertools
import urllib.parse
import requests
from datetime import datetime
import sanity_guard as sg

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")

P_HTTPS = "https" + ":" + "//"
HOST_SUGGEST_YT = ".".join(["suggestqueries", "google", "com"])
URL_YT_SUGGEST = P_HTTPS + HOST_SUGGEST_YT + "/complete/search"

BASE_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

SEED_PAIN_QUERIES = (
    "как автоматизировать в excel",
    "телеграм бот для бизнеса",
    "парсер сайтов для",
    "нейросеть для wildberries",
    "скрипт на python для",
    "автоматизация рутины на работе",
)


def trim_text(text, max_chars=900):
    return "".join(itertools.islice(str(text or ""), max_chars))


def init_market_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pain_bank (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT,
            source TEXT,
            category TEXT,
            pain_text TEXT,
            bonus_idea TEXT,
            score INTEGER,
            status TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_market_pain(category, pain_text, product_idea):
    conn = sqlite3.connect(DB_PATH)
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    cur = conn.execute(
        "SELECT 1 FROM pain_bank WHERE source = 'Market_Radar' AND pain_text = ?",
        (pain_text,),
    )
    if cur.fetchone() is None:
        conn.execute(
            "INSERT INTO pain_bank (ts, source, category, pain_text, bonus_idea, score, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (now_str, "Market_Radar", category, pain_text, product_idea, 10, "ACTIVE"),
        )
    conn.commit()
    conn.close()


def fetch_youtube_pains(seed_query):
    pains = []
    params = {
        "client": "firefox",
        "ds": "yt",
        "hl": "ru",
        "q": seed_query,
    }
    headers = {"User-Agent": BASE_UA}
    try:
        r = requests.get(URL_YT_SUGGEST, params=params, headers=headers, timeout=12)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list) and len(data) > 1:
                it = iter(data)
                next(it, None)
                suggestions = next(it, [])
                if isinstance(suggestions, list):
                    for s in suggestions:
                        clean_s = str(s or "").strip()
                        if len(clean_s) > len(seed_query) + 2:
                            pains.append(clean_s)
    except Exception as e:
        print(f"⚠️ Ошибка сбора запросов ({seed_query}): {e}")
    return pains
def load_recent_freelance_pains():
    items = []
    if not os.path.exists(DB_PATH):
        return items
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            "SELECT title FROM seen_orders WHERE status = 'SENT' ORDER BY rowid DESC LIMIT 15"
        ).fetchall()
        conn.close()
        for row in rows:
            ttl = next(iter(row), "")
            if ttl:
                items.append(ttl)
    except Exception:
        pass
    return items


def generate_product_ideas(raw_pains):
    if not raw_pains:
        return []

    unique_pains = []
    for p in raw_pains:
        if p not in unique_pains:
            unique_pains.append(p)
        if len(unique_pains) >= 35:
            break

    block = "\n".join(f"- {p}" for p in unique_pains)
    sys_prompt = (
        "Ты — продуктовый стратег цифровой корпорации для инвестора Алексея (не программист, бюджет запуска до 3000 руб, "
        "время управления <= 15 мин/день). Пиши только на чистом русском языке без звёздочек. "
        "Изучи свежие поисковые боли людей с YouTube и запросы бизнеса с бирж. "
        "Выбери 3 самые денежные идеи готовых микро-продуктов (коробочный Telegram-бот, парсер или мини-сервис по подписке), "
        "которые легко собрать на Python + ИИ и продавать много раз. "
        "Ответь СТРОГО 3 строками формата (разделитель =>):\n"
        "Ниша (2-3 слова) => Реальная боль людей => Готовый микро-продукт и модель оплаты (до 18 слов)"
    )
    ai_out = sg.ask_ai(
        "openai/gpt-5-nano",
        sys_prompt,
        trim_text(block, 2400),
        max_tokens=1500,
        temperature=0.35,
    )

    ideas = []
    for line in (ai_out or "").splitlines():
        clean_l = line.strip().lstrip("*-•123. ").replace("**", "")
        if "=>" in clean_l:
            parts = clean_l.split("=>")
            it = iter(parts)
            cat = next(it, "").strip()
            pain = next(it, "").strip()
            prod = next(it, "").strip()
            if cat and pain and prod:
                ideas.append((cat, pain, prod))
    return ideas


def run_market_radar():
    init_market_db()
    print("📡 Запуск Модуля №5 V1.0 (Ночной прослушиватель болей YouTube и рынка)...")

    yt_pains = []
    for q in SEED_PAIN_QUERIES:
        found = fetch_youtube_pains(q)
        yt_pains.extend(found)
        time.sleep(0.4)

    fl_pains = load_recent_freelance_pains()
    print(f"📊 Собрано сигналов: YouTube-боли={len(yt_pains)} | Горячие заказы={len(fl_pains)}")

    ideas = generate_product_ideas(yt_pains + fl_pains)
    if ideas:
        lines = [
            "📡 <b>УТРЕННИЙ РАДАР БОЛЕЙ И ИДЕЙ (Модуль №5)</b>",
            "<i>Свежие ниши для коробочных продуктов (Поток №2) сохранены в базу Корпорации:</i>\n",
        ]
        for cat, pain, prod in ideas:
            save_market_pain(cat, pain, prod)
            lines.append(
                f"💎 <b>{html.escape(cat)}</b>\n"
                f"• <i>Боль:</i> {html.escape(pain)}\n"
                f"• 🚀 <i>Продукт:</i> <b>{html.escape(prod)}</b>"
            )
        msg = "\n\n".join(lines)
        if sg.send_tg(msg):
            print("📨 Сводка трендов и микро-продуктов отправлена в Telegram!")
        else:
            print("⚠️ Не удалось отправить сводку в Telegram (проверьте прокси).")
    else:
        print("ℹ️ За этот проход новых идей не сформировано.")

    print("🏁 Разведка трендов завершена.")


if __name__ == "__main__":
    run_market_radar()
