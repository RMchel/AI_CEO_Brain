import os
import re
import time
import html
import sqlite3
import itertools
import xml.etree.ElementTree as ET
import requests
from datetime import datetime
import sanity_guard as sg

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")

MIN_BUDGET_RUB = 2500
MAX_OFFERS_LIMIT = 12

SLASH = chr(47)
P_HTTPS = "https:" + SLASH + SLASH
HOST_FL = ".".join(["w" + "ww", "f" + "l", "ru"])
HOST_KWORK = ".".join(["kw" + "ork", "ru"])
HOST_FREELANCE_RU = ".".join(["fre" + "elance", "ru"])

URL_KWORK_AJAX = P_HTTPS + HOST_KWORK + SLASH + "projects"
URL_FREELANCE_RU = P_HTTPS + HOST_FREELANCE_RU + SLASH + "task?specs=4,724"
FEED_FL = P_HTTPS + HOST_FL + SLASH + "rss" + SLASH + "all.xml?category=5"
FEED_FL_BOTS = P_HTTPS + HOST_FL + SLASH + "rss" + SLASH + "all.xml?subcategory=273"

BASE_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

KEYWORDS = (
    "парсер", "парсинг", "бот", "telegram", "телеграм", "скрипт",
    "автоматизац", "парсинг ozon", "парсинг wildberries", "парсер wb", "парсер авито", "бот авито",
    "excel", "таблиц", "google таблиц", "api", "chatgpt api", "openai api", "интеграция gpt", "bybit", "крипт", "python",
    "трейдинг", "бирж", "скринер", "индикатор", "сигнал", "quik", "transaq", "binance", "okx", "торгов",
    "интеграц", "вебхук", "webhook",
    "аудио", "транскрибац", "расшифров", "диктофон", "субтитр", "голосов", "в текст", "перепечатк",
    "распознаван", "ocr", "скриншот", "чек", "накладн", "pdf",
    "справочник", "базу данных", "база данных", "сбор базы", "собрать базу", "структурир",
    "каталог", "выгрузк", "прайс", "нормо-час", "нормочас", "csv", "json", "kaspi", "каспи"
)

STOP_WORDS = (
    "ios", "android", "андроид", "айос", "мобильное приложен", "мобильного приложен",
    "вёрстк", "верстк", "figma", "фигм", "дизайн сайт", "дизайн приложен", "веб-дизайн",
    "тильда", "tilda", "wordpress", "вордпресс", "bitrix24", "битрикс24", "битрикс",
    "1с", "1c", "видеомонтаж", "монтаж видео", "презентац", "логотип", "баннер",
    "react native", "flutter", "swift", "kotlin", "веб-интерфейс", "веб-приложен",
    "копирайт", "рерайт", "написать текст", "написание текст", "стать", "пост",
    "описан", "карточк", "инфографик", "таргет", "яндекс директ", "директ",
    "реклам", "продвижен", "seo", "сео", "smm", "смм", "авитолог", "менеджер маркетплейс", "контекстн"
)


def trim_text(text, max_chars=900):
    return "".join(itertools.islice(str(text or ""), max_chars))


def init_radar_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS seen_orders (
            link TEXT PRIMARY KEY,
            ts TEXT,
            source TEXT,
            title TEXT,
            category TEXT,
            bonus_idea TEXT,
            status TEXT
        )
    """)
    conn.commit()
    conn.close()


def is_seen(link):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute("SELECT 1 FROM seen_orders WHERE link = ?", (link,))
    row = cur.fetchone()
    conn.close()
    return row is not None


def save_order(link, source, title, category, bonus_idea, status):
    conn = sqlite3.connect(DB_PATH)
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    conn.execute(
        "INSERT OR IGNORE INTO seen_orders (link, ts, source, title, category, bonus_idea, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (link, now_str, source, title, category, bonus_idea, status),
    )
    if status == "SENT":
        conn.execute(
            "INSERT INTO pain_bank (ts, source, category, pain_text, bonus_idea, score, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (now_str, source, category, title, bonus_idea, 9, "ACTIVE"),
        )
    conn.commit()
    conn.close()


def clean_html(raw_text):
    no_tags = re.sub(r"<[^>]+>", " ", raw_text or "")
    return re.sub(r"\s+", " ", html.unescape(no_tags)).strip()


def extract_rub_budget(text):
    cleaned = re.sub(r"1\s*500\s*₽\s*/\s*30\s*дней|3\s*500\s*₽\s*/\s*30\s*дней", "", str(text or ""), flags=re.I)
    m = re.search(r"(\d[\d\s]{2,7})\s*(?:₽|руб)", cleaned, re.I)
    if m:
        digits = re.sub(r"\s+", "", m.group(1))
        if digits.isdigit():
            return int(digits)
    return 0


def extract_offers_count(text):
    patterns = (
        r"(?:Откликов|Предложений|Отклики)\s*[:\-]?\s*(\d{1,3})",
        r"(\d{1,3})\s*(?:отклик|предложени)",
    )
    for pat in patterns:
        m = re.search(pat, str(text or ""), re.I)
        if m and m.group(1).isdigit():
            return int(m.group(1))
    return -1
def fetch_kwork_ajax():
    items = []
    headers = {
        "User-Agent": BASE_UA,
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Referer": URL_KWORK_AJAX,
    }
    try:
        for cat_id in ("41", "11"):
            r = requests.post(URL_KWORK_AJAX, headers=headers, data={"c": cat_id, "page": "1"}, timeout=12)
            if r.status_code != 200:
                continue
            payload = r.json()
            wants = payload.get("data", {}).get("pagination", {}).get("data", [])
            for w in wants:
                pid = w.get("id")
                title = clean_html(w.get("name", ""))
                desc = clean_html(w.get("description", ""))
                raw_price = w.get("priceLimit") or w.get("possiblePriceLimit") or 0
                offers = int(w.get("kwork_count") or 0)
                if not pid or not title or offers > MAX_OFFERS_LIMIT:
                    continue
                is_long = any(k in f"{title} {desc}".lower() for k in ("долгосроч", "постоянн", "ежемесяч", "абонент"))
                budget_num = int(float(raw_price)) if raw_price else 0
                if 0 < budget_num < MIN_BUDGET_RUB and not is_long:
                    continue
                price_str = f"{budget_num} ₽" if budget_num > 0 else "по договорённости"
                link = P_HTTPS + HOST_KWORK + SLASH + "projects" + SLASH + f"{pid}" + SLASH + "view"
                meta = f"Бюджет: {price_str} | Откликов: {offers}"
                items.append(("Kwork", title, link, desc, meta, budget_num))
    except Exception as e:
        print(f"⚠️ Kwork AJAX: {e}")
    return items


def fetch_freelance_ru_tasks():
    items = []
    headers = {"User-Agent": BASE_UA, "Accept-Language": "ru-RU,ru;q=0.9"}
    try:
        r = requests.get(URL_FREELANCE_RU, headers=headers, timeout=15)
        if r.status_code != 200:
            return items
        matches = re.findall(r'<a[^>]+href="(/task/[^"?#]+)"[^>]*>(.*?)</a>', r.text, re.S)
        seen_local = set()
        for rel, raw_t in matches:
            title = clean_html(raw_t)
            if len(title) < 6 or rel in seen_local:
                continue
            seen_local.add(rel)
            items.append(("Freelance.ru", title, P_HTTPS + HOST_FREELANCE_RU + rel, title, "Бюджет: по договорённости", 0))
    except Exception as e:
        print(f"⚠️ Freelance.ru: {e}")
    return items


def enrich_order_page(source, link, fallback_desc, fallback_meta):
    headers = {"User-Agent": BASE_UA, "Accept-Language": "ru-RU,ru;q=0.9"}
    full_desc = fallback_desc
    new_meta = fallback_meta
    is_closed = False
    is_pro = False
    budget_num = extract_rub_budget(fallback_meta)
    offers_num = extract_offers_count(fallback_meta)

    try:
        r = requests.get(link, headers=headers, timeout=12)
        if r.status_code == 200:
            raw_html = r.text
            page_low = raw_html.lower()
            if any(x in page_low for x in ("заказчик выбрал исполнителя", "проект закрыт", "исполнитель определен", "исполнитель определён")):
                is_closed = True

            if source == "Freelance.ru":
                if "только для премиум" in page_low or "владельцев премиум-аккаунтов" in page_low:
                    is_pro = True
                m = re.search(r"<h1[^>]*>.*?</h1>(.*?)(?:Гонорар|Требуемые навыки|Откликнуться)", raw_html, re.S)
                if m:
                    txt = clean_html(m.group(1))
                    if len(txt) > 15:
                        full_desc = txt
                b_num = extract_rub_budget(raw_html)
                if b_num > 0:
                    budget_num = b_num
                off_n = extract_offers_count(raw_html)
                if off_n >= 0:
                    offers_num = off_n
                meta_parts = [f"Бюджет: {budget_num} ₽" if budget_num > 0 else "Бюджет: по договорённости"]
                if offers_num >= 0:
                    meta_parts.append(f"Откликов: {offers_num}")
                if is_pro:
                    meta_parts.append("👑 Только для Премиум")
                new_meta = " | ".join(meta_parts)

            elif source in ("FL.ru", "FL.ru Боты"):
                if "только для pro" in page_low or "владельцев аккаунта pro" in page_low or "только для владельцев pro" in page_low:
                    is_pro = True
                desc_patterns = (
                    r'<div[^>]+id="projectp\d+"[^>]*>(.*?)</div>',
                    r'<div[^>]+class="[^"]*b-layout__txt[^"]*b-layout__txt_padbot_20[^"]*"[^>]*>(.*?)</div>',
                    r"<h1[^>]*>.*?</h1>(.*?)(?:Бюджет|Раздел|Предложения фрилансеров|Ответить на проект)",
                )
                for pat in desc_patterns:
                    m_desc = re.search(pat, raw_html, re.S)
                    if m_desc:
                        cand_txt = clean_html(m_desc.group(1))
                        if len(cand_txt) > len(full_desc) and len(cand_txt) > 20:
                            full_desc = cand_txt
                            break
                b_fl = extract_rub_budget(raw_html)
                if b_fl > 0:
                    budget_num = b_fl
                off_fl = extract_offers_count(raw_html)
                if off_fl >= 0:
                    offers_num = off_fl
                meta_parts = [f"Бюджет: {budget_num} ₽" if budget_num > 0 else "Бюджет: по договорённости"]
                if offers_num >= 0:
                    meta_parts.append(f"Откликов: {offers_num}")
                if is_pro:
                    meta_parts.append("👑 Только для PRO")
                new_meta = " | ".join(meta_parts)
    except Exception:
        pass
    return full_desc, new_meta, is_closed, is_pro, budget_num, offers_num


def fetch_fl_rss(url, source_name):
    items = []
    headers = {"User-Agent": BASE_UA}
    try:
        r = requests.get(url, headers=headers, timeout=15)
        if r.status_code != 200:
            return items
        root = ET.fromstring(r.content)
        for item in root.iter("item"):
            title_el = item.find("title")
            link_el = item.find("link")
            desc_el = item.find("description")
            title = clean_html(title_el.text if title_el is not None else "")
            link = (link_el.text or "").strip() if link_el is not None else ""
            desc = clean_html(desc_el.text if desc_el is not None else "")
            if not title or not link:
                continue
            budget_num = extract_rub_budget(f"{title} {desc}")
            is_long = any(w in f"{title} {desc}".lower() for w in ("долгосроч", "постоянн", "ежемесяч", "абонент"))
            if 0 < budget_num < MIN_BUDGET_RUB and not is_long:
                continue
            b_str = f"{budget_num} ₽" if budget_num > 0 else "по договорённости"
            items.append((source_name, title, link, desc, f"Бюджет: {b_str}", budget_num))
    except Exception as e:
        print(f"⚠️ {source_name}: {e}")
    return items
def clean_ai_field(text):
    t = str(text or "").strip().lstrip("*-• ")
    t = re.sub(r"\([A-Za-z0-9\s\.\,\-\?\!\:\;]+\)", "", t)
    t = t.replace("**", "").strip()
    return re.sub(r"\s+", " ", t).strip()


def ensure_complete_text(text):
    t = clean_ai_field(text)
    if not t:
        return ""
    if t.endswith((".", "!", "?", "»", ")")):
        return t
    last_pos = max(t.rfind("."), t.rfind("!"), t.rfind("?"))
    if last_pos > 40:
        return trim_text(t, last_pos + 1).strip()
    return t + "."


def parse_turbo_lines(raw_text):
    res = {}
    draft_lines = []
    cmd_lines = []
    mode = ""
    for line in (raw_text or "").splitlines():
        clean_l = line.strip().lstrip("*-• ")
        if not clean_l:
            continue
        upper_l = clean_l.upper()
        if upper_l.startswith("DRAFT:"):
            mode = "DRAFT"
            after = clean_l.split(":", 1).pop().strip()
            if after:
                draft_lines.append(after)
            continue
        if upper_l.startswith("TEST_CMD:"):
            mode = "TEST_CMD"
            after = clean_l.split(":", 1).pop().strip()
            if after:
                cmd_lines.append(after)
            continue
        if ":" in clean_l and any(upper_l.startswith(k) for k in ("MATCH:", "REASON:", "CASE:", "PLAN:", "QUOTE:", "CAT:")):
            mode = ""
            k, v = clean_l.split(":", 1)
            res[k.strip().upper().replace("*", "")] = v.strip()
            continue
        if mode == "DRAFT":
            draft_lines.append(clean_l)
        elif mode == "TEST_CMD":
            cmd_lines.append(clean_l)
    if draft_lines:
        res["DRAFT"] = " ".join(draft_lines)
    if cmd_lines:
        res["TEST_CMD"] = " ".join(cmd_lines)
    return res


def analyze_and_draft(title, desc, meta):
    turbo_sys = (
        "Ты — технический директор студии автоматизации Алексея (Python, ИИ/OCR, Telegram-боты, парсинг). "
        "У Алексея на витрине 4 упакованных продукта:\n"
        "[1] Парсинг сайтов и каталогов в чистый Excel / CSV (до 50 000 позиций, от 5 000 ₽)\n"
        "[2] Выгрузка заказов, остатков и цен Wildberries и Ozon в Google Таблицы и Excel (от 3 500 ₽)\n"
        "[3] ИИ-распознавание скриншотов, фото, чеков и PDF в Excel и текст (от 7 500 ₽)\n"
        "[4] Умный Telegram-бот приёма заявок 24/7 и автоответов с выгрузкой в Excel (от 6 500 ₽)\n\n"
        "Одобряй (MATCH: ДА) ТОЛЬКО инженерные задачи под эти 4 продукта + скрипты/Excel/аудио-в-текст/трейдинг-боты (Bybit, QUIK, скринеры). "
        "ЖЁСТКО ОТКЛОНЯЙ (MATCH: НЕТ): копирайтинг/статьи, дизайн/инфографику, SEO/SMM/рекламу/авитологов, 1С/Битрикс24, вёрстку сайтов, мобильные приложения и пустые ТЗ.\n\n"
        "Выведи СТРОГО 8 строк на русском языке:\n"
        "MATCH: ДА или НЕТ\n"
        "REASON: причина отказа в 4-6 словах\n"
        "CASE: какой из 4 продуктов прикрепить к отклику\n"
        "PLAN: 1 короткое предложение для Алексея — как сделаем на Python и за сколько времени\n"
        "QUOTE: ориентир цены и срока (например: 5 000 – 8 000 ₽ | 1-2 дня)\n"
        "CAT: парсинг / wb-ozon / ocr-ии / tg-бот / трейдинг\n"
        "DRAFT: спокойный, уверенный отклик инженера без нажима (40-50 слов). "
        "ПРАВИЛА ДЛЯ DRAFT: 1) НИ СЛОВА про оплату, предоплату или безопасную сделку. "
        "2) НИКАКИХ продажных крючков, восклицательных знаков, спешки и навязчивых вопросов ('запускаем?', 'готовы начать?'). "
        "3) Спокойно обозначь техническое решение на Python и предложи прислать ссылку / пару примеров, чтобы бесплатно собрать тестовый образец на данных заказчика (с аккуратной очисткой и фильтрами) для проверки качества.\n"
        "TEST_CMD: спокойная команда для ИИ-Штаба, которую Алексей скопирует с телефона, когда клиент пришлёт вводные: "
        "'Штаб, подготовь спокойный тестовый образец по задаче «...» с аккуратной структурой и очисткой данных по вводным клиента: [вставь ссылку или текст от заказчика]'."
    )
    user_msg = f"Заказ: {title}\nУсловия: {meta}\nОписание: {trim_text(desc, 1200)}"
    raw_out = sg.ask_ai("deepseek/deepseek-v4.1-flash", turbo_sys, user_msg, max_tokens=2200, temperature=0.3)
    if not raw_out:
        raw_out = sg.ask_ai("openai/gpt-5-nano", turbo_sys, user_msg, max_tokens=2600, temperature=0.3)

    parsed = parse_turbo_lines(raw_out)
    match_val = parsed.get("MATCH", "НЕТ").upper()
    reason_cto = clean_ai_field(parsed.get("REASON") or "Не наш профиль или мутное ТЗ")
    if "ДА" not in match_val and "YES" not in match_val:
        return None, reason_cto, None, None, None, None

    case_str = clean_ai_field(parsed.get("CASE")) or "Продукт №1 (Парсинг / Python-скрипт)"
    plan_str = clean_ai_field(parsed.get("PLAN")) or "Соберём рабочий скрипт на Python и выдадим чистый результат."
    quote_str = clean_ai_field(parsed.get("QUOTE")) or "5 000 – 8 000 ₽ | 1-2 дня"
    category = clean_ai_field(parsed.get("CAT")) or "автоматизация"
    draft = ensure_complete_text(parsed.get("DRAFT") or "")
    test_cmd = ensure_complete_text(parsed.get("TEST_CMD") or f"Штаб, подготовь спокойный тестовый образец по задаче «{title}» по вводным клиента: [вставь ответ заказчика]")

    return plan_str, quote_str, category, draft, case_str, test_cmd


def run_radar(max_alerts=5):
    init_radar_db()
    all_items = (
        fetch_kwork_ajax()
        + fetch_fl_rss(FEED_FL, "FL.ru")
        + fetch_fl_rss(FEED_FL_BOTS, "FL.ru Боты")
        + fetch_freelance_ru_tasks()
    )
    pro_queue = []
    std_queue = []

    for source, title, link, desc, meta, b_init in all_items:
        if is_seen(link):
            continue

        low_title = title.lower()
        if any(sw in low_title for sw in STOP_WORDS):
            save_order(link, source, title, "stopped", "Стоп-слово в заголовке", "SKIP_STOP")
            continue

        if not any(kw in low_title for kw in KEYWORDS) and source != "Freelance.ru":
            save_order(link, source, title, "other", "", "SKIP_KW")
            continue

        is_closed = False
        is_pro = False
        b_real = b_init
        off_real = -1

        if source in ("Freelance.ru", "FL.ru", "FL.ru Боты"):
            desc, meta, is_closed, is_pro, b_real, off_real = enrich_order_page(source, link, desc, meta)

        if is_closed:
            save_order(link, source, title, "closed", "Заказчик уже выбрал исполнителя", "CLOSED_ORDER")
            continue

        is_long = any(w in f"{title} {desc}".lower() for w in ("долгосроч", "постоянн", "ежемесяч", "абонент"))
        if 0 < b_real < MIN_BUDGET_RUB and not is_long:
            save_order(link, source, title, "filtered", f"Низкий бюджет ({b_real} ₽)", "SKIP_BUDGET")
            continue

        if off_real > MAX_OFFERS_LIMIT:
            save_order(link, source, title, "filtered", f"Много откликов ({off_real})", "SKIP_OFFERS")
            continue

        low_text = f"{title} {desc}".lower()
        if any(sw in low_text for sw in STOP_WORDS):
            save_order(link, source, title, "stopped", "Стоп-слово в описании", "SKIP_STOP")
            continue

        if not any(kw in low_text for kw in KEYWORDS):
            save_order(link, source, title, "other", "", "SKIP_KW")
            continue

        item_pack = (source, title, link, desc, meta, is_pro)
        if is_pro:
            pro_queue.append(item_pack)
        else:
            std_queue.append(item_pack)

    prioritized_items = pro_queue + std_queue
    sent_count = 0
    for source, title, link, desc, meta, is_pro in prioritized_items:
        if sent_count >= max_alerts:
            break

        safe_ok, reason = sg.check_order_safety(title, desc, meta)
        if not safe_ok:
            save_order(link, source, title, "filtered", reason, "SKIP_GUARD")
            continue

        plan_str, quote_str, category, draft, case_str, test_cmd = analyze_and_draft(title, desc, meta)
        if plan_str is None:
            save_order(link, source, title, "filtered", quote_str, "SKIP_ENG")
            continue

        if not draft or len(draft.strip()) < 60:
            save_order(link, source, title, "filtered", "", "SKIP_DRAFT")
            continue

        save_order(link, source, title, category, quote_str, "SENT")

        pro_badge = "👑 <b>[PRO]</b> " if is_pro else ""
        client_raw = trim_text(desc, 550)
        msg = (
            f"{pro_badge}⚡ <b>НОВЫЙ ЗАКАЗ ({html.escape(source)})</b>\n"
            f"📌 <b>{html.escape(title)}</b>\n"
            f"💰 <code>{html.escape(meta)}</code>\n\n"
            f"🗣 <b>ТЕКСТ ЗАКАЗЧИКА:</b>\n"
            f"<blockquote>{html.escape(client_raw)}</blockquote>\n\n"
            f"📎 <b>Прикрепить витрину:</b> <code>{html.escape(case_str)}</code>\n"
            f"⚙️ <b>Как делаем:</b> <i>{html.escape(plan_str)}</i>\n"
            f"🎯 <b>Ориентир:</b> <code>{html.escape(quote_str)}</code>\n\n"
            f"✍️ <b>1. ОТКЛИК КЛИЕНТУ (нажмите чтобы скопировать):</b>\n"
            f"<pre>{html.escape(draft)}</pre>\n"
            f"🧪 <b>2. ЕСЛИ КЛИЕНТ ПОПРОСИЛ ТЕСТ (команда для Штаба):</b>\n"
            f"<pre>{html.escape(test_cmd)}</pre>\n"
            f"🔗 <a href=\"{html.escape(link)}\">Открыть заказ на бирже</a>"
        )
        if sg.send_tg(msg):
            sent_count += 1
            time.sleep(1.5)


run_scan_cycle = run_radar
if __name__ == "__main__":
    run_radar()
