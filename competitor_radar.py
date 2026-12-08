import os
import re
import time
import html
import sqlite3
import itertools
import requests
from datetime import datetime
import sanity_guard as sg

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")

P_HTTPS = "https" + ":" + "//"
HOST_KWORK = ".".join(["kw" + "ork", "ru"])
HOST_FL = ".".join(["w" + "ww", "f" + "l", "ru"])
HOST_FREELANCE_RU = ".".join(["fre" + "elance", "ru"])

URL_KWORK_CAT = P_HTTPS + HOST_KWORK + "/categories/razrabotka-i-it"
URL_FL_SERVICES = P_HTTPS + HOST_FL + "/services/"
URL_FR_CATALOG = P_HTTPS + HOST_FREELANCE_RU + "/freelancers/razrabotka-i-it"

BASE_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

NICHES = (
    ("Парсинг данных", ("парсинг", "парсер", "сбор данных", "wb", "ozon", "ebay")),
    ("Telegram-боты", ("бот", "telegram", "телеграм", "aiogram")),
    ("ИИ и автоматизация", ("ии", "нейросет", "excel", "скрипт", "api", "интеграц", "crm")),
)


def trim_text(text, max_chars=900):
    return "".join(itertools.islice(str(text or ""), max_chars))


def clean_html(raw_text):
    no_tags = re.sub(r"<[^>]+>", " ", raw_text or "")
    return re.sub(r"\s+", " ", html.unescape(no_tags)).strip()


def init_intel_db():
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
    conn.execute("DELETE FROM pain_bank WHERE pain_text LIKE '%до 10 слов%' OR pain_text LIKE '%💻💻%'")
    conn.commit()
    conn.close()


def save_competitor_insight(source_tag, category, pain_text, bonus_idea):
    conn = sqlite3.connect(DB_PATH)
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    cur = conn.execute(
        "SELECT 1 FROM pain_bank WHERE source = ? AND pain_text = ?",
        (source_tag, pain_text),
    )
    if cur.fetchone() is None:
        conn.execute(
            "INSERT INTO pain_bank (ts, source, category, pain_text, bonus_idea, score, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (now_str, source_tag, category, pain_text, bonus_idea, 10, "ACTIVE"),
        )
    conn.commit()
    conn.close()


def fetch_kwork_ajax_offers():
    offers = []
    headers = {
        "User-Agent": BASE_UA,
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Referer": URL_KWORK_CAT,
    }
    try:
        for slug in ("skripty-i-boty", "parsing-dannyh"):
            url = P_HTTPS + HOST_KWORK + "/categories/" + slug
            r = requests.post(url, headers=headers, data={"page": "1"}, timeout=15)
            if r.status_code != 200:
                continue
            data = r.json()
            kworks = data.get("data", {}).get("kworks", [])
            if isinstance(kworks, dict):
                kworks = kworks.get("data", [])
            for kw in kworks:
                title = clean_html(kw.get("gtitle") or kw.get("title") or "")
                price = kw.get("price") or 1500
                rev_cnt = kw.get("rev_count") or kw.get("reviews_count") or 0
                if title:
                    offers.append(("Kwork", f"{title} (от {price} ₽, отзывов: {rev_cnt})"))
    except Exception as e:
        print(f"⚠️ Kwork AJAX витрина: {e}")
    return offers


def fetch_fl_and_fr_vitrine():
    offers = []
    headers = {"User-Agent": BASE_UA, "Accept-Language": "ru-RU,ru;q=0.9"}
    try:
        r_fl = requests.get(URL_FL_SERVICES, headers=headers, timeout=15)
        if r_fl.status_code == 200:
            titles = re.findall(r'<a[^>]+href="[^"]*service[^"]*"[^>]*>(.*?)</a>', r_fl.text, re.S)
            for raw_t in titles:
                t = clean_html(raw_t)
                if 15 <= len(t) <= 120:
                    offers.append(("FL.ru", t))
    except Exception:
        pass

    try:
        r_fr = requests.get(URL_FR_CATALOG, headers=headers, timeout=15)
        if r_fr.status_code == 200:
            titles = re.findall(r'<a[^>]+href="/service/[^"]+"[^>]*>(.*?)</a>', r_fr.text, re.S)
            for raw_t in titles:
                t = clean_html(raw_t)
                if 15 <= len(t) <= 120:
                    offers.append(("Freelance.ru", t))
    except Exception:
        pass
    return offers
def load_db_orders_sample():
    offers = []
    if not os.path.exists(DB_PATH):
        return offers
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            "SELECT source, title FROM seen_orders WHERE status != 'SKIP_GUARD' ORDER BY rowid DESC LIMIT 60"
        ).fetchall()
        conn.close()
        for src, ttl in rows:
            if ttl and len(ttl) > 10:
                offers.append((src, ttl))
    except Exception:
        pass
    return offers


def clean_insight_phrase(txt):
    t = str(txt or "").strip().lstrip("*-• ")
    t = re.sub(r"^(?:Боль клиента|Болезнь клиента|Наш убойный бонус|Бонус)\s*[:—\-]\s*", "", t, flags=re.I)
    t = re.sub(r"^\[[^\]]+\]\s*", "", t)
    return t.strip()


def analyze_niche_intel(niche_name, niche_kws, all_items):
    matched = []
    for src, txt in all_items:
        low = txt.lower()
        if any(k in low for k in niche_kws):
            line = f"- [{src}] {txt}"
            if line not in matched:
                matched.append(line)
        if len(matched) >= 12:
            break

    if not matched:
        return []

    raw_block = "\n".join(matched)
    sys_prompt = (
        "Ты — аналитик конкурентной разведки по 3 биржам (Kwork, FL.ru, Freelance.ru) для инвестора Алексея (не программист). "
        "Пиши только на русском языке без звёздочек и без шаблонных заголовков. "
        "Изучи реальные предложения конкурентов и запросы клиентов в нише «" + niche_name + "». "
        "Сформулируй 2 реальные боли заказчиков и 2 конкретных бесплатных бонуса, которые мы легко дадим на Python + ИИ. "
        "Формат строго такой (ровно 2 строки, разделитель =>):\n"
        "реальная задача клиента => конкретный бесплатный бонус от нас"
    )
    ai_out = sg.ask_ai(
        "openai/gpt-5-nano",
        sys_prompt,
        trim_text(raw_block, 2400),
        max_tokens=1500,
        temperature=0.3,
    )

    extracted = []
    for line in (ai_out or "").splitlines():
        clean_l = line.strip().lstrip("*-• ").replace("**", "")
        if "=>" in clean_l and "до 10 слов" not in clean_l.lower():
            clean_l = re.sub(r"^ITEM:\s*", "", clean_l, flags=re.I)
            parts = clean_l.split("=>", 1)
            it = iter(parts)
            pain = clean_insight_phrase(next(it, ""))
            bonus = clean_insight_phrase(next(it, ""))
            if len(pain) > 8 and len(bonus) > 8:
                extracted.append((pain, bonus))
    return extracted


def run_competitor_intel():
    init_intel_db()
    print("🕵️ Запуск Модуля №4 V1.4 (Чистая разведка 3 бирж + очистка pain_bank)...")

    kw_list = fetch_kwork_ajax_offers()
    vitrine_list = fetch_fl_and_fr_vitrine()
    db_list = load_db_orders_sample()
    all_items = kw_list + vitrine_list + db_list

    print(f"📊 Собрано данных: Kwork={len(kw_list)} | FL/Freelance={len(vitrine_list)} | Чистая база={len(db_list)}")

    report_blocks = []
    for niche_name, niche_kws in NICHES:
        print(f"🔎 Анализирую нишу: {niche_name}...")
        insights = analyze_niche_intel(niche_name, niche_kws, all_items)
        if insights:
            lines = [f"📌 <b>{html.escape(niche_name)}:</b>"]
            for pain, bonus in insights:
                save_competitor_insight("Multi_Spy", niche_name, pain, bonus)
                lines.append(f"• <i>Боль:</i> {html.escape(pain)}\n  🎁 <i>Бонус:</i> <b>{html.escape(bonus)}</b>")
            report_blocks.append("\n".join(lines))
        time.sleep(0.5)

    if report_blocks:
        msg = (
            "🕵️ <b>ОТЧЁТ КОНТР-РАЗВЕДКИ 3 БИРЖ (Модуль №4)</b>\n"
            "<i>Чистые козыри и бонусы сохранены в базу Корпорации:</i>\n\n"
            + "\n\n".join(report_blocks)
        )
        if sg.send_tg(msg):
            print("📨 Сводка контр-разведки отправлена в Telegram!")
    print("🏁 Мульти-разведка завершена.")


if __name__ == "__main__":
    run_competitor_intel()
