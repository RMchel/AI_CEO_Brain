import os
import sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")


def save_asset_to_ceo_memory():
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

    asset_title = (
        "ГОТОВЫЙ АКТИВ СТУДИИ: Комплекс «Умный радар скидок V3.1» (9 модулей на Python: "
        "parsers.py, memory.py, ai_expert.py, dzen_poster.py, check_bot.py, report.py)"
    )
    asset_capabilities = (
        "Можем за 1 день адаптировать под ключ для клиента: 1) Парсинг и кросс-сверка цен Wildberries + Ozon "
        "с историей медианы в SQLite; 2) Telegram-бот вишлиста и уведомлений о снижении цен; "
        "3) ИИ-анализ отзывов и рейтинга товаров; 4) Автопостинг в Telegram и Яндекс Дзен через Playwright "
        "с вшиванием партнёрских ссылок CPA (чек 15 000 – 35 000 ₽)."
    )

    cur = conn.execute("SELECT id FROM pain_bank WHERE pain_text LIKE ?", ("%Умный радар скидок V3.1%",))
    existing = cur.fetchone()
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")

    if existing:
        conn.execute(
            "UPDATE pain_bank SET ts = ?, category = ?, pain_text = ?, bonus_idea = ?, score = 10, status = 'ACTIVE' WHERE id = ?",
            (now_str, "АКТИВ / WB+OZON+ДЗЕН", asset_title, asset_capabilities, next(iter(existing))),
        )
        print("🔄 Запись об активе «Умный радар скидок V3.1» обновлена в памяти Генерального директора!")
    else:
        conn.execute(
            "INSERT INTO pain_bank (ts, source, category, pain_text, bonus_idea, score, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (now_str, "Внутренний актив", "АКТИВ / WB+OZON+ДЗЕН", asset_title, asset_capabilities, 10, "ACTIVE"),
        )
        print("✅ Актив «Умный радар скидок V3.1» успешно записан в долговременную память Генерального директора!")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    save_asset_to_ceo_memory()
