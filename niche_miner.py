import os
import re
import time
import html
import sqlite3
import itertools
import requests
import sanity_guard as sg

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")
REPORT_PATH = os.path.join(BASE_DIR, "niche_modules_plan.txt")

P_HTTPS = "https" + ":" + "//"
HOST_FL = ".".join(["w" + "ww", "f" + "l", "ru"])
HOST_KWORK = ".".join(["kw" + "ork", "ru"])
HOST_FREELANCE_RU = ".".join(["fre" + "elance", "ru"])

URL_KWORK_AJAX = P_HTTPS + HOST_KWORK + "/projects"
URL_FL_PROJECTS = P_HTTPS + HOST_FL + "/projects/"
URL_FREELANCE_RU = P_HTTPS + HOST_FREELANCE_RU + "/task?specs=4,724"

BASE_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

WB_OZON_KEYS = (
    "wildberries", "вайлдберриз", "вайлдбериз", "wb", "вб",
    "ozon", "озон", "маркетплейс", "селлер", "карточк", "репрайсер", "биддер", "остатк"
)
TRADING_KEYS = (
    "трейдинг", "trading", "bybit", "байбит", "binance", "бинанс", "крипт", "crypto",
    "фьючерс", "спот", "арбитраж", "сигнал", "скринер", "бирж", "usdt", "ton", "solana",
    "котировк", "индикатор", "торгов", "акци", "moex", "тинькофф инвестиц"
)


def trim_text(text, max_chars=1500):
    return "".join(itertools.islice(str(text or ""), max_chars))


def clean_html(raw_text):
    no_tags = re.sub(r"<[^>]+>", " ", raw_text or "")
    return re.sub(r"\s+", " ", html.unescape(no_tags)).strip()


def classify_niche(text):
    low = (text or "").lower()
    is_mp = any(k in low for k in WB_OZON_KEYS)
    is_tr = any(k in low for k in TRADING_KEYS)
    if is_mp and is_tr:
        return "WB/Ozon + Трейдинг"
    if is_mp:
        return "WB / Ozon"
    if is_tr:
        return "Трейдинг / Крипто"
    return ""


def scan_local_db():
    found = []
    if not os.path.exists(DB_PATH):
        return found
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute("SELECT source, title, bonus_idea FROM seen_orders").fetchall()
        conn.close()
        for src, ttl, bonus in rows:
            niche = classify_niche(f"{ttl} {bonus}")
            if niche:
                found.append((niche, f"БД ({src})", clean_html(ttl), "из архива базы"))
    except Exception as e:
        print(f"⚠️ Ошибка чтения БД: {e}")
    return found


def scan_kwork_deep(max_pages=15):
    found = []
    headers = {
        "User-Agent": BASE_UA,
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Referer": URL_KWORK_AJAX,
    }
    for cat_id in ("41", "11"):
        for page in range(1, max_pages + 1):
            try:
                r = requests.post(URL_KWORK_AJAX, headers=headers, data={"c": cat_id, "page": str(page)}, timeout=12)
                if r.status_code != 200:
                    break
                payload = r.json()
                wants = payload.get("data", {}).get("pagination", {}).get("data", [])
                if not wants:
                    break
                for w in wants:
                    title = clean_html(w.get("name", ""))
                    desc = clean_html(w.get("description", ""))
                    raw_price = w.get("priceLimit") or w.get("possiblePriceLimit") or 0
                    b_num = int(float(raw_price)) if raw_price else 0
                    price_str = f"{b_num} ₽" if b_num > 0 else "по договорённости"
                    niche = classify_niche(f"{title} {desc}")
                    if niche:
                        found.append((niche, "Kwork", f"{title} — {trim_text(desc, 140)}", price_str))
                time.sleep(0.4)
            except Exception:
                break
    return found


def scan_fl_deep(max_pages=12):
    found = []
    headers = {"User-Agent": BASE_UA, "Accept-Language": "ru-RU,ru;q=0.9"}
    for page in range(1, max_pages + 1):
        try:
            url = f"{URL_FL_PROJECTS}?page={page}"
            r = requests.get(url, headers=headers, timeout=15)
            if r.status_code != 200:
                break
            titles = re.findall(r'<a[^>]+href="/projects/\d+/[^"]+"[^>]*>(.*?)</a>', r.text, re.S)
            for raw_t in titles:
                t = clean_html(raw_t)
                if len(t) < 8:
                    continue
                niche = classify_niche(t)
                if niche:
                    found.append((niche, "FL.ru", t, "бюджет в карточке"))
            time.sleep(0.5)
        except Exception:
            break
    return found


def scan_freelance_ru_deep(max_pages=10):
    found = []
    headers = {"User-Agent": BASE_UA, "Accept-Language": "ru-RU,ru;q=0.9"}
    for page in range(1, max_pages + 1):
        try:
            url = f"{URL_FREELANCE_RU}&page={page}"
            r = requests.get(url, headers=headers, timeout=15)
            if r.status_code != 200:
                break
            matches = re.findall(r'<a[^>]+href="/task/[^"?#]+"[^>]*>(.*?)</a>', r.text, re.S)
            for raw_t in matches:
                t = clean_html(raw_t)
                if len(t) < 8:
                    continue
                niche = classify_niche(t)
                if niche:
                    found.append((niche, "Freelance.ru", t, "бюджет в карточке"))
            time.sleep(0.5)
        except Exception:
            break
    return found


def main():
    print("🔎 Запускаю глубокий ретро-скан 3 бирж + БД по нишам [WB / Ozon] и [Трейдинг / Крипто]...")
    db_hits = scan_local_db()
    kw_hits = scan_kwork_deep(max_pages=15)
    fl_hits = scan_fl_deep(max_pages=12)
    fr_hits = scan_freelance_ru_deep(max_pages=10)

    all_hits = db_hits + kw_hits + fl_hits + fr_hits
    unique_map = {}
    for niche, src, text, price in all_hits:
        key = trim_text(text.lower(), 70)
        if key not in unique_map:
            unique_map[key] = (niche, src, text, price)

    clean_list = list(unique_map.values())
    mp_items = [x for x in clean_list if "WB" in x]
    tr_items = [x for x in clean_list if "Трейдинг" in x]

    print(f"✅ Найдено уникальных целевых заказов: {len(clean_list)} (WB/Ozon: {len(mp_items)} | Трейдинг/Крипто: {len(tr_items)})")

    if not clean_list:
        print("⚠️ Ничего не найдено. Проверьте доступ к биржам.")
        return

    digest_lines = []
    for niche, src, text, price in itertools.islice(clean_list, 55):
        digest_lines.append(f"[{niche} | {src} | {price}] {trim_text(text, 160)}")
    digest_block = "\n".join(digest_lines)

    sys_prompt = (
        "Ты — Главный продуктовый архитектор (CTO) студии разработки на Python + ИИ. "
        "Мы просканировали 3 фриланс-биржи за последние недели по двум направлениям: "
        "1) Маркетплейсы (Wildberries / Ozon) и 2) Трейдинг / Крипто. "
        "Проанализируй реальный список запросов заказчиков и спроектируй ТОП-5 готовых коробочных модулей (шаблонов), "
        "которые мы соберём один раз, выложим в витрину портфолио и будем продавать каждому клиенту с минимальной доработкой.\n"
        "По каждому из 5 модулей напиши строго:\n"
        "1. Название модуля и ниша (WB/Ozon или Трейдинг)\n"
        "2. Какую повторяющуюся боль заказчиков он закрывает (опираясь на список)\n"
        "3. Что входит в готовый шаблон (вход -> обработка -> результат: Excel / Telegram-бот / дашборд)\n"
        "4. Адекватный чек продажи (разово или подписка) и время адаптации под клиента.\n"
        "Пиши простым русским языком без канцелярита и звёздочек."
    )

    print("🧠 Анализирую спрос и проектирую ТОП-5 готовых модулей (DeepSeek V4.1 Flash)...")
    analysis = sg.ask_ai("deepseek/deepseek-v4.1-flash", sys_prompt, digest_block, max_tokens=2500, temperature=0.3)
    if not analysis:
        analysis = sg.ask_ai("openai/gpt-5-nano", sys_prompt, digest_block, max_tokens=2500, temperature=0.3)

    clean_out = (analysis or "Анализ завершён, но модель не вернула текст.").replace("**", "").strip()

    full_report = (
        f"📊 ОТЧЁТ РЕТРО-СКАНА 3 БИРЖ (WB/OZON + ТРЕЙДИНГ)\n"
        f"Всего уникальных запросов: {len(clean_list)} (WB/Ozon: {len(mp_items)}, Трейдинг: {len(tr_items)})\n\n"
        f"🚀 ТОП-5 ГОТОВЫХ КОРОБОЧНЫХ МОДУЛЕЙ ДЛЯ СБОРКИ И ВИТРИНЫ:\n\n"
        f"{clean_out}\n\n"
        f"--- СЫРАЯ ВЫБОРКА ЗАКАЗОВ ---\n{digest_block}"
    )
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(full_report)

    tg_msg = (
        f"📦 <b>РЕТРО-СКАН 3 БИРЖ: ГОТОВЫЕ МОДУЛИ (WB/OZON + ТРЕЙДИНГ)</b>\n"
        f"Найдено запросов: <b>{len(clean_list)}</b> (WB/Ozon: {len(mp_items)} | Трейдинг: {len(tr_items)})\n\n"
        f"<i>{html.escape(trim_text(clean_out, 3200))}</i>"
    )
    sg.send_tg(tg_msg)
    print(f"\n✅ Готово! Полный отчёт сохранён в {REPORT_PATH} и отправлен в Telegram.")
    print("\n" + clean_out)


if __name__ == "__main__":
    main()
