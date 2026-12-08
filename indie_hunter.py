import os
import re
import json
import time
import html
import sqlite3
import itertools
import xml.etree.ElementTree as ET
import requests
import sanity_guard as sg

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")

PROTO = "https:" + chr(47) + chr(47)
SLASH = chr(47)
SOCKS_PROXY = "socks5h:" + chr(47) + chr(47) + "127.0.0.1:10808"

CYCLE_INTERVAL_MIN = 20
GOLD_SCORE_THRESHOLD = 8.2

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "*/*",
}


def build_url(*parts):
    return PROTO + SLASH.join(parts)


HABR_ALL_RSS = build_url("habr.com", "ru", "rss", "all", "all", "?fl=ru")
HABR_DEV_RSS = build_url("habr.com", "ru", "rss", "flows", "develop", "all", "?fl=ru")
HABR_MNG_RSS = build_url("habr.com", "ru", "rss", "flows", "management", "all", "?fl=ru")

SEED_QUERIES = [
    ("github", "orderbook imbalance OR microprice python stars:>25"),
    ("github", "vpin OR order-flow-toxicity trading stars:>20"),
    ("github", "hawkes-process limit-order-book stars:>20"),
    ("github", "bybit websocket orderbook python stars:>30"),
    ("github", "crypto market-making OR scalping engine python stars:>45"),
    ("github", "kyle-lambda OR amihud illiquidity python stars:>15"),
    ("github", "iceberg order detection limit order book stars:>15"),
    ("github", "adaptive trailing stop volatility crypto python stars:>20"),
]

TEN_LENSES_PROMPT = """Ты — «Совет 10 Призм V2.0» (7 Инженеров-Алгоритмистов + 3 Жёстких Скептика-Антагониста).
Фокус 100%: математика микроструктуры рынка, детекторы крупных игроков, адаптивный выход и HFT-исполнение для фьючерсов Bybit.

ЖЁСТКИЕ ФИЛЬТРЫ ОТСЕВА (если нарушено — ставь is_valid = false, final_score = 0):
1. ЗАПРЕЩЕНЫ: любые парсеры, Telegram-боты, веб-приложения, курсовые работы без рабочего кода, README-заглушки и всё, что уже есть в PPA_bot (базовый CopySafe, спрэд-фильтр, обычный TWAP, Coinbase/Kimchi Premium).
2. ДОПУСКАЮТСЯ ТОЛЬКО: рабочие репозитории (Python/C++) с реальной математикой LOB, OFI, VPIN, Hawkes, детекцией айсбергов, динамическим трейлингом или оценкой market impact.

ОЦЕНИ ЧЕРЕЗ 10 ПРИЗМ (от 1 до 10):
[ИНЖЕНЕРЫ ПОЛЬЗЫ]
1) Охотник за крупняком (ловит скрытые айсберги, OFI, VPIN до движения цены).
2) Анти-фейк для EVENING_SNIPER (отличает реальный импульс от пробоя в пустоту).
3) Удержание ракеты для ROCKET_SHADOW (адаптивный выход / динамический трейлинг по затуханию потока).
4) Выкуп проливов для BLACK_SWAN (отличает V-образный разворот от падающего ножа).
5) Инженерная зрелость кода (чистый рабочий код на Python/C++, не студенческая поделка).
6) Скорость встраивания в контур WS_L2 + Bybit UTA (1–2 дня без тяжёлых ML-монстров).
7) Масштабирование под AUM $10k-$100k (учёт Kyle's Lambda и глубины стакана).
[СКЕПТИКИ-АНТАГОНИСТЫ — ОБЯЗАНЫ СРЕЗАТЬ БАЛЛ ЗА ДЕФЕКТЫ]
8) Скептик данных (снижай балл до 1-3, если нужны платные L3-фиды CME/NASDAQ, которых нет на Bybit).
9) Скептик риска (снижай балл до 1, если есть намёк на мартингейл, сетки без стопов или пересиживание).
10) Скептик новизны (снижай балл до 1-3, если идея дублирует уже готовые фильтры PPA_bot V4.2).

ВЕРНИ ОТВЕТ СТРОГО В JSON БЕЗ MARKDOWN:
{
  "is_valid": true,
  "skip_reason": "",
  "product_name": "Короткое название алгоритма для PPA_bot",
  "core_pain": "Какую конкретную боль V4.2 решает",
  "our_twist": "Точная формула или модуль для встраивания в WS_L2 / снайперов",
  "top_lenses": ["Призма X: оценка", "Призма Y: оценка", "Вердикт скептиков 8-10: оценка"],
  "viral_hook": "Инженерный тезис для штаба",
  "monetization": "Ожидаемый эффект для Win Rate / снижения стопов",
  "mvp_days": 2,
  "final_score": 8.4,
  "next_search_query": "Точный запрос на английском для GitHub с фильтрами stars:>20"
}"""


def trim_text(text, max_chars=1500):
    return "".join(itertools.islice(str(text or ""), max_chars))


def smart_get(url, params=None, headers=None, timeout=15, prefer_direct=False):
    req_headers = dict(DEFAULT_HEADERS)
    if headers:
        req_headers.update(headers)
    proxies = {"http": SOCKS_PROXY, "https": SOCKS_PROXY}

    order = [False, True] if prefer_direct else [True, False]
    last_err = ""
    for use_proxy in order:
        try:
            if use_proxy:
                r = requests.get(url, params=params, headers=req_headers, proxies=proxies, timeout=timeout)
            else:
                r = requests.get(url, params=params, headers=req_headers, timeout=timeout)
            if r.status_code == 200 and len(r.text.strip()) > 20:
                return r
            last_err = f"HTTP {r.status_code}"
        except Exception as e:
            last_err = str(e)[:60]
            continue
    if last_err:
        print(f"   [NET WARN]: {last_err}")
    return None


def init_hunter_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS hunter_seen (
            item_uid TEXT PRIMARY KEY,
            source TEXT,
            title TEXT,
            ts TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS hunter_frontier (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT,
            query_str TEXT,
            page_num INTEGER DEFAULT 0,
            priority INTEGER DEFAULT 1,
            last_used_ts REAL DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS indie_product_vault (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT,
            source TEXT,
            raw_title TEXT,
            raw_url TEXT,
            product_name TEXT,
            core_pain TEXT,
            our_twist TEXT,
            top_lenses TEXT,
            viral_hook TEXT,
            monetization TEXT,
            final_score REAL,
            notified INTEGER DEFAULT 0
        )
    """)
    # keep frontier history
    for src, q in SEED_QUERIES:
        conn.execute(
            "INSERT OR IGNORE INTO hunter_frontier (source, query_str, page_num, priority, last_used_ts) VALUES (?, ?, 0, 1, 0)",
            (src, q),
        )
    conn.commit()
    conn.close()
def get_next_frontier_task():
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT id, source, query_str, page_num FROM hunter_frontier ORDER BY priority DESC, last_used_ts ASC LIMIT 1"
    ).fetchone()
    if not row:
        conn.close()
        return None
    fid, src, q_str, page_num = row
    next_page = (page_num + 1) if page_num < 15 else 0
    conn.execute(
        "UPDATE hunter_frontier SET page_num = ?, last_used_ts = ?, priority = 1 WHERE id = ?",
        (next_page, time.time(), fid),
    )
    conn.commit()
    conn.close()
    return src, q_str, page_num


def push_new_thread(source, query_str):
    clean_q = re.sub(r"[^a-zA-Z0-9а-яА-ЯёЁ\s\-]", "", str(query_str or "")).strip()
    if len(clean_q) < 4 or len(clean_q) > 65:
        return
    conn = sqlite3.connect(DB_PATH)
    exists = conn.execute(
        "SELECT id FROM hunter_frontier WHERE LOWER(query_str) = LOWER(?)", (clean_q,)
    ).fetchone()
    if not exists:
        conn.execute(
            "INSERT OR IGNORE INTO hunter_frontier (source, query_str, page_num, priority, last_used_ts) VALUES (?, ?, 0, 2, 0)",
            (source, clean_q),
        )
        conn.commit()
    conn.close()


def fetch_habr_batch(rss_url):
    items = []
    try:
        r = smart_get(rss_url, timeout=15, prefer_direct=True)
        if not r:
            print("   [Habr ERR]: пустой ответ RSS")
            return []
        root = ET.fromstring(r.text)
        for item_el in itertools.islice(root.findall(".//item"), 10):
            title = (item_el.findtext("title") or "").strip()
            link = (item_el.findtext("link") or "").strip()
            raw_desc = item_el.findtext("description") or ""
            clean_desc = re.sub(r"<[^>]+>", " ", raw_desc)
            clean_desc = re.sub(r"\s+", " ", clean_desc).strip()
            if not title or not link:
                continue
            uid = f"habr_{abs(hash(link))}"
            items.append({
                "uid": uid,
                "source": "Habr (Разработка/Стартапы)",
                "title": title,
                "url": link,
                "body": trim_text(clean_desc, 1400),
            })
    except Exception as e:
        print(f"   [Habr ERR]: {e}")
    return items


def fetch_reddit_batch(query_str):
    parts = query_str.split(":")
    sub = parts[0].strip()
    sort = parts[1].strip() if len(parts) > 1 else "top"
    t_filter = parts[2].strip() if len(parts) > 2 else "year"
    rss_url = build_url("www.reddit.com", "r", sub, sort, ".rss")
    fallback_url = build_url("www.reddit.com", "r", sub)
    items = []
    try:
        r = smart_get(rss_url, params={"t": t_filter, "limit": 12}, timeout=15)
        if not r:
            print(f"   [Reddit RSS ERR]: не удалось получить r/{sub}")
            return []
        root = ET.fromstring(r.text)
        entries = [el for el in root.iter() if el.tag.endswith("entry")]
        for entry in itertools.islice(entries, 10):
            title = ""
            link = ""
            entry_id = ""
            content_raw = ""
            for child in entry:
                if child.tag.endswith("title"):
                    title = (child.text or "").strip()
                elif child.tag.endswith("id"):
                    entry_id = (child.text or "").strip()
                elif child.tag.endswith("link"):
                    href = child.attrib.get("href") or ""
                    if href:
                        link = href
                elif child.tag.endswith("content"):
                    content_raw = child.text or ""
            if not title:
                continue
            clean_body = re.sub(r"<[^>]+>", " ", html.unescape(content_raw))
            clean_body = re.sub(r"\s+", " ", clean_body).strip()
            uid = f"rd_{abs(hash(entry_id or link or title))}"
            items.append({
                "uid": uid,
                "source": f"Reddit r/{sub}",
                "title": title,
                "url": link or fallback_url,
                "body": trim_text(clean_body, 1400),
            })
    except Exception as e:
        print(f"   [Reddit RSS ERR]: {e}")
    return items


def fetch_github_batch(query_str, page_num=0):
    url = build_url("api.github.com", "search", "repositories")
    params = {"q": query_str, "sort": "stars", "order": "desc", "page": page_num + 1, "per_page": 8}
    headers = {"Accept": "application/vnd.github+json"}
    items = []
    try:
        r = smart_get(url, params=params, headers=headers, timeout=15, prefer_direct=True)
        if not r:
            print("   [GitHub ERR]: пустой ответ API")
            return []
        for repo in r.json().get("items", []):
            rid = str(repo.get("id") or "")
            name = str(repo.get("full_name") or "")
            desc = str(repo.get("description") or "")
            stars = repo.get("stargazers_count", 0)
            html_url = str(repo.get("html_url") or "")
            topics = ", ".join(repo.get("topics") or [])
            if not rid or not name:
                continue
            items.append({
                "uid": f"gh_{rid}",
                "source": f"GitHub (⭐{stars})",
                "title": f"{name}: {desc}",
                "url": html_url,
                "body": f"Описание: {desc}\nТеги: {topics}\nЗвёзды: {stars}",
            })
    except Exception as e:
        print(f"   [GitHub ERR]: {e}")
    return items


def is_already_seen(uid):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT item_uid FROM hunter_seen WHERE item_uid = ?", (uid,)).fetchone()
    conn.close()
    return bool(row)


def mark_seen(uid, source, title):
    conn = sqlite3.connect(DB_PATH)
    now_str = time.strftime("%d.%m.%Y %H:%M")
    conn.execute(
        "INSERT OR IGNORE INTO hunter_seen (item_uid, source, title, ts) VALUES (?, ?, ?, ?)",
        (uid, source, trim_text(title, 120), now_str),
    )
    conn.commit()
    conn.close()


def extract_json_block(raw_text):
    txt = str(raw_text or "").strip()
    txt = re.sub(r"^```(?:json)?\s*", "", txt)
    txt = re.sub(r"\s*```$", "", txt)
    start = txt.find("{")
    end = txt.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(txt[start:end + 1])
        except Exception:
            return None
    return None
def evaluate_through_10_lenses(item):
    user_payload = (
        f"ИСТОЧНИК: {item['source']}\n"
        f"ЗАГОЛОВОК: {item['title']}\n"
        f"ДЕТАЛИ И КОММЕНТАРИИ:\n{trim_text(item['body'], 2400)}"
    )
    raw = sg.ask_ai("openai/gpt-4o-mini", TEN_LENSES_PROMPT, user_payload, max_tokens=2048, temperature=0.35)
    if not raw:
        raw = sg.ask_ai("openai/gpt-5-nano", TEN_LENSES_PROMPT, user_payload, max_tokens=2048, temperature=0.35)
    parsed = extract_json_block(raw)
    if not parsed or not parsed.get('is_valid'): return None
    base_sc = float(parsed.get('final_score') or 0.0)
    skep_raw = sg.ask_ai(sg.CRITIC_MODEL, 'Skeptic Auditor. Score 1-10. <6.0 ONLY if paid L3 data, martingale, or security leak. Reply JSON with key s and why.', str(parsed), max_tokens=512)
    skep_obj = extract_json_block(skep_raw) or {'s': base_sc}
    skep_sc = float(skep_obj.get('s') or base_sc)
    if skep_sc < 6.0:
        parsed['final_score'] = round(min(base_sc, 5.5), 2)
        parsed['product_name'] = '[VETO] ' + str(parsed.get('product_name',''))
    else:
        parsed['final_score'] = round(0.65 * base_sc + 0.35 * skep_sc, 2)
        parsed['product_name'] = '[SHADOW/R&D] ' + str(parsed.get('product_name',''))
    return parsed


def save_gold_idea(item, parsed):
    conn = sqlite3.connect(DB_PATH)
    now_str = time.strftime("%d.%m.%Y %H:%M")
    lenses_str = "\n".join(f"• {x}" for x in (parsed.get("top_lenses") or []))
    score = float(parsed.get("final_score") or 0.0)

    conn.execute(
        """
        INSERT INTO indie_product_vault
        (ts, source, raw_title, raw_url, product_name, core_pain, our_twist, top_lenses, viral_hook, monetization, final_score, notified)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (
            now_str,
            item["source"],
            trim_text(item["title"], 200),
            item["url"],
            trim_text(parsed.get("product_name"), 120),
            trim_text(parsed.get("core_pain"), 400),
            trim_text(parsed.get("our_twist"), 400),
            trim_text(lenses_str, 600),
            trim_text(parsed.get("viral_hook"), 300),
            trim_text(parsed.get("monetization"), 250),
            score,
        ),
    )
    conn.commit()
    conn.close()


def run_single_mining_step():
    task = get_next_frontier_task()
    if not task:
        return
    src, q_str, page_num = task
    print(f"⛏️ [IndieHunter] Тихое бурение: источник={src} | запрос='{trim_text(q_str, 55)}' | стр={page_num}")

    if src == "habr":
        batch = fetch_habr_batch(q_str)
    elif src == "reddit":
        batch = fetch_reddit_batch(q_str)
    else:
        batch = fetch_github_batch(q_str, page_num)

    print(f"   📦 Получено веток: {len(batch)}")
    unseen = [it for it in batch if not is_already_seen(it["uid"])]
    for it in itertools.islice(unseen, 2):
        mark_seen(it["uid"], it["source"], it["title"])
        print(f"   🔎 Прогоняю через 10 Призм: {trim_text(it['title'], 70)}...")
        parsed = evaluate_through_10_lenses(it)
        if parsed:
            score = float(parsed.get("final_score") or 0.0)
            print(f"   ✨ Оценка 10 Призм: {score:.1f}/10 -> {parsed.get('product_name')} (сохранено в Сейф)")
            if score >= 7.2:
                save_gold_idea(it, parsed)
            next_q = parsed.get("next_search_query")
            if next_q and score >= 7.8:
                push_new_thread("github", f"{next_q} stars:>15")
        time.sleep(2)


def build_daily_hunter_morning_block(limit=3):
    """Формирует глубокий утренний блок Лаборатории Продуктов (без спама днём)."""
    conn = sqlite3.connect(DB_PATH)
    seen_cnt = next(iter(conn.execute("SELECT COUNT(*) FROM hunter_seen").fetchone() or (0,)), 0)
    vault_cnt = next(iter(conn.execute("SELECT COUNT(*) FROM indie_product_vault").fetchone() or (0,)), 0)
    gold_cnt = next(iter(conn.execute("SELECT COUNT(*) FROM indie_product_vault WHERE final_score >= ?", (GOLD_SCORE_THRESHOLD,)).fetchone() or (0,)), 0)

    rows = conn.execute(
        """
        SELECT id, source, product_name, core_pain, our_twist, top_lenses, viral_hook, monetization, final_score, raw_url
        FROM indie_product_vault
        WHERE notified = 0
        ORDER BY final_score DESC, id DESC LIMIT ?
        """,
        (limit,),
    ).fetchall()

    if not rows:
        rows = conn.execute(
            """
            SELECT id, source, product_name, core_pain, our_twist, top_lenses, viral_hook, monetization, final_score, raw_url
            FROM indie_product_vault
            ORDER BY final_score DESC, id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    else:
        for r in rows:
            conn.execute("UPDATE indie_product_vault SET notified = 1 WHERE id = ?", (r[0],))
        conn.commit()
    conn.close()

    lines = [
        "💎 <b>БЛОК 3/3: ЛАБОРАТОРИЯ ПРОДУКТОВ (ИНДИ-ХАНТЕР + СОВЕТ 10 ПРИЗМ)</b>",
        f"• Пробурено веток (2024–2026): <b>{seen_cnt}</b> | В сейфе: <b>{vault_cnt}</b> (Золотых >=8.0: <b>{gold_cnt}</b>)\n",
    ]
    if not rows:
        lines.append("<i>Идёт первый цикл бурения архивов и веток. Завтра в 08:05 здесь появятся первые разобранные гипотезы.</i>")
        return "\n".join(lines)

    raw_digest = []
    for idx, (_, src, pname, pain, twist, lenses, hook, mon, sc, url) in enumerate(rows, 1):
        lines.append(
            f"🚀 <b>{idx}. {html.escape(str(pname))}</b> — <b>{sc:.1f}/10</b> <i>({html.escape(str(src))})</i>\n"
            f"• <b>Боль людей:</b> {html.escape(trim_text(pain, 260))}\n"
            f"• <b>Наш продукт (Python + TG):</b> {html.escape(trim_text(twist, 260))}\n"
            f"• <b>Сильные призмы:</b>\n<i>{html.escape(trim_text(lenses, 320))}</i>\n"
            f"• <b>Вирусный хук (Reels/Shorts):</b> {html.escape(trim_text(hook, 200))}\n"
            f"• <b>Монетизация:</b> {html.escape(trim_text(mon, 160))} | <a href=\"{html.escape(str(url))}\">Источник</a>\n"
        )
        raw_digest.append(f"{pname}: {pain} -> {twist} ({mon})")

    synth_sys = (
        "Ты — Продуктовый директор и Визионер уровня раннего Miro. Посмотри на ТОП находок Инди-Хантера за сутки "
        "и дай конкретный вывод: какую из этих идей стоит первой упаковать в MVP за 3–5 дней, в чём её скрытый вирусный рычаг "
        "и какой первый тест трафика сделать. Без звёздочек. До 160 слов."
    )
    verdict = sg.ask_ai("deepseek/deepseek-v4.1-flash", synth_sys, "\n".join(raw_digest), max_tokens=1200, temperature=0.35)
    if verdict:
        lines.append(f"🧠 <b>Вердикт Продуктового Совета на запуск:</b>\n<i>{html.escape(verdict.replace('**', '').strip())}</i>")

    return "\n".join(lines)


def get_vault_summary_text(limit=5):
    return build_daily_hunter_morning_block(limit=limit)


def start_hunter_daemon():
    init_hunter_db()
    print("⛏️ Автономный Инди-Хантер (тихое бурение 24/7 + утренний синтез в 08:05) запущен.")
    for _ in range(3):
        try:
            run_single_mining_step()
        except Exception as e:
            print(f"⚠️ [IndieHunter INIT ERR]: {e}")
        time.sleep(5)

    while True:
        time.sleep(CYCLE_INTERVAL_MIN * 60)
        try:
            run_single_mining_step()
        except Exception as e:
            print(f"⚠️ [IndieHunter ERR]: {e}")


if __name__ == "__main__":
    start_hunter_daemon()
