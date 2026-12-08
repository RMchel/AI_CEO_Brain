import re
import html
import sqlite3
import sys
import time
import urllib.parse
import requests
from datetime import datetime

DB_PATH = r"C:\Users\Алексей\Desktop\AI_CEO_Brain\ceo_brain.db"
GH_API = "".join(["h","t","t","p","s",":","/","/","a","p","i",".","g","i","t","h","u","b",".","c","o","m"])
TV_BASE = "".join(["h","t","t","p","s",":","/","/","w","w","w",".","t","r","a","d","i","n","g","v","i","e","w",".","c","o","m"])
SOCKS_PROXY = {
    "http": "socks5h://127.0.0.1:10808",
    "https": "socks5h://127.0.0.1:10808"
}
UA_STR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def smart_get(url: str, headers: dict, params: dict = None, timeout: int = 15):
    try:
        r = requests.get(url, headers=headers, params=params, proxies=SOCKS_PROXY, timeout=timeout)
        if r.status_code in (200, 403, 422):
            return r
    except Exception:
        pass
    return requests.get(url, headers=headers, params=params, proxies={"http": None, "https": None}, timeout=timeout)


def init_rnd_db(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS rnd_scanned_items_v4 (
            item_id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            stars INTEGER DEFAULT 0,
            audit_score INTEGER DEFAULT 0,
            audit_passed INTEGER DEFAULT 0,
            audit_notes TEXT,
            scan_mode TEXT,
            scanned_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def is_already_scanned(item_id: str, db_path=DB_PATH) -> bool:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM rnd_scanned_items_v4 WHERE item_id = ?", (item_id,))
    exists = cur.fetchone() is not None
    conn.close()
    return exists


def deep_code_audit(title: str, description: str, readme: str = "", py_code: str = "") -> tuple:
    full_text = f"{title}\n{description}\n{readme}\n{py_code}".lower()
    code_low = py_code.lower()
    notes = []

    if "shift(-" in code_low or "lookahead" in full_text or "look-ahead" in full_text:
        return 0, False, "REJECT: Обнаружен look-ahead bias (shift(-1) / будущее)"
    if "repaint" in full_text and "no repaint" not in full_text and "non-repaint" not in full_text:
        return 0, False, "REJECT: Обнаружен риск перерисовки (repaint)"

    score = 0
    micro_hits = [k for k in ("orderbook", "order_book", "twap", "vwap", "market_maker", "market maker", "imbalance", "funding", "open_interest", "liquidation", "vpin", "iceberg", "footprint", "delta", "cvd", "volume profile") if k in full_text]
    if micro_hits:
        score += 3
        notes.append(f"Микроструктура ({', '.join(micro_hits[:3])})")

    if any(k in full_text for k in ("fee", "commission", "slippage", "post_only", "post-only", "maker")):
        score += 2
        notes.append("Учёт комиссий/slippage")

    if any(k in code_low for k in ("stop_loss", "stoploss", "atr", "drawdown", "position_size", "stop loss")):
        score += 2
        notes.append("Риск-менеджмент")

    if any(k in full_text for k in ("backtest", "walk-forward", "sharpe", "profit factor", "winrate", "non-repaint", "no repaint")):
        score += 1
        notes.append("Валидация/No-Repaint")

    if score >= 4:
        return score, True, f"PASS [{score}/8]: " + "; ".join(notes)
    return score, False, f"SKIP [{score}/8]: Недостаточно глубины по микроструктуре/риску"
def fetch_github_page(query: str, page: int = 1, per_page: int = 25) -> list:
    url = GH_API + "/search/repositories"
    params = {"q": query, "sort": "stars", "order": "desc", "per_page": per_page, "page": page}
    headers = {"User-Agent": "AI-CEO-DeepRnD/5.0", "Accept": "application/vnd.github.v3+json"}
    resp = smart_get(url, headers=headers, params=params, timeout=15)
    if resp.status_code == 403:
        print("⏳ Пауза 35 сек (лимит запросов GitHub API)...")
        time.sleep(35)
        resp = smart_get(url, headers=headers, params=params, timeout=15)
    if resp.status_code != 200:
        return []
    return resp.json().get("items", [])


def fetch_repo_code_bundle(full_name: str) -> tuple:
    headers_raw = {"User-Agent": "AI-CEO-DeepRnD/5.0", "Accept": "application/vnd.github.v3.raw"}
    headers_json = {"User-Agent": "AI-CEO-DeepRnD/5.0", "Accept": "application/vnd.github.v3+json"}
    readme_txt = ""
    py_txt = ""

    try:
        r_md = smart_get(GH_API + f"/repos/{full_name}/readme", headers=headers_raw, timeout=10)
        if r_md.status_code == 200:
            readme_txt = r_md.text[:3000]
    except Exception:
        pass

    try:
        r_tree = smart_get(GH_API + f"/repos/{full_name}/contents", headers=headers_json, timeout=10)
        if r_tree.status_code == 200 and isinstance(r_tree.json(), list):
            py_files = [f for f in r_tree.json() if f.get("name", "").endswith(".py") and f.get("name") not in ("setup.py", "__init__.py")]
            for pf in py_files[:2]:
                dl_url = pf.get("download_url")
                if dl_url:
                    r_py = smart_get(dl_url, headers=headers_raw, timeout=10)
                    if r_py.status_code == 200:
                        py_txt += "\n" + r_py.text[:4000]
    except Exception:
        pass

    return readme_txt, py_txt
def fetch_tradingview_scripts(mode: str = "delta") -> list:
    """Сканирует открытый каталог скриптов TradingView по кластерам, объёму, ликвидациям и ордерблокам."""
    tv_queries = (
        ("cumulative volume delta footprint", "cvd footprint"),
        ("liquidation levels heat map", "liquidation"),
        ("orderbook imbalance liquidity sweep", "orderbook liquidity"),
        ("vwap twap institutional execution", "twap vwap"),
    ) if mode == "full" else (
        ("cumulative volume delta", "cvd"),
        ("liquidation liquidity", "liquidation"),
    )

    headers = {"User-Agent": UA_STR, "Accept-Language": "en-US,en;q=0.9"}
    found = {}

    for query_str, tag in tv_queries:
        try:
            search_url = TV_BASE + "/scripts/search/" + urllib.parse.quote(query_str) + "/"
            resp = smart_get(search_url, headers=headers, timeout=15)
            if resp.status_code != 200:
                continue
            links = re.findall(r'href="(/script/([A-Za-z0-9]+)-([^"/]+)/)"', resp.text)
            for rel_url, script_code, slug in links[:12]:
                tv_id = f"tv_{script_code}"
                if tv_id in found:
                    continue
                clean_title = slug.replace("-", " ").strip().title()
                full_url = TV_BASE + rel_url
                found[tv_id] = {
                    "item_id": tv_id,
                    "title": f"{clean_title} [{tag}]",
                    "url": full_url,
                    "tag": tag
                }
            time.sleep(1.5)
        except Exception as e:
            print(f"⚠️ [TradingView] Ошибка поиска '{query_str}': {e}")

    return list(found.values())


def audit_tradingview_page(script_item: dict) -> tuple:
    """Открывает карточку скрипта TradingView и проверяет описание автора на перерисовку и риск-менеджмент."""
    headers = {"User-Agent": UA_STR, "Accept-Language": "en-US,en;q=0.9"}
    desc_txt = ""
    boosts = 0
    try:
        resp = smart_get(script_item["url"], headers=headers, timeout=12)
        if resp.status_code == 200:
            raw = resp.text
            m_desc = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', raw, re.I)
            if m_desc:
                desc_txt = html.unescape(m_desc.group(1))
            m_boost = re.search(r'"boosts_count"\s*:\s*(\d+)', raw)
            if m_boost:
                boosts = int(m_boost.group(1))
    except Exception:
        pass

    score, ok, notes = deep_code_audit(script_item["title"], desc_txt, readme=script_item["tag"])
    return boosts, score, ok, notes
def run_rnd_scan(mode: str = "delta", db_path=DB_PATH):
    init_rnd_db(db_path)
    full_queries = [
        "bybit trading bot orderbook python",
        "crypto orderbook imbalance strategy python",
        "twap vwap execution algorithm crypto python",
        "crypto market maker bot orderbook python",
        "bybit funding rate arbitrage open interest python",
        "crypto liquidation tracker hunter python",
        "limit order book microstructure python",
        "crypto scalping spread post only python",
        "cumulative volume delta footprint crypto python",
        "iceberg order spoofing detection orderbook python",
        "vpin order flow toxicity market microstructure python",
        "bybit v5 websocket orderbook asyncio python"
    ]
    delta_queries = [
        "bybit orderbook bot python",
        "crypto twap execution orderbook",
        "orderbook imbalance market maker python",
        "crypto funding open interest bot python"
    ]

    queries = full_queries if mode == "full" else delta_queries
    pages = (1, 2) if mode == "full" else (1,)
    per_page = 25 if mode == "full" else 10

    candidates = {}
    print(f"🔎 [1/2 GitHub] Собираю репозитории (режим: {mode.upper()})...")
    for q in queries:
        for p in pages:
            items = fetch_github_page(q, page=p, per_page=per_page)
            for item in items:
                repo_id = f"gh_{item.get('id')}"
                if is_already_scanned(repo_id, db_path):
                    continue
                candidates[repo_id] = item
            time.sleep(2.0)

    total_gh = len(candidates)
    print(f"📦 Найдено новых репозиториев GitHub для аудита: {total_gh}")

    checked = 0
    passed = 0
    conn = sqlite3.connect(db_path)

    for idx, (repo_id, item) in enumerate(candidates.items(), 1):
        full_name = item.get("full_name", "")
        desc = item.get("description") or ""
        stars = int(item.get("stargazers_count", 0))
        html_url = item.get("html_url", "")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        print(f"[GitHub {idx}/{total_gh}] Аудит кода: {full_name} (⭐{stars})...")
        readme, py_code = fetch_repo_code_bundle(full_name)
        score, ok, notes = deep_code_audit(full_name, desc, readme, py_code)

        conn.execute("""
            INSERT OR REPLACE INTO rnd_scanned_items_v4 (item_id, source, title, url, stars, audit_score, audit_passed, audit_notes, scan_mode, scanned_at)
            VALUES (?, 'GitHub', ?, ?, ?, ?, ?, ?, ?, ?)
        """, (repo_id, full_name, html_url, stars, score, 1 if ok else 0, notes, mode.upper(), now_str))
        conn.commit()
        checked += 1
        if ok:
            passed += 1
            print(f"   ✅ ОДОБРЕНО: {notes}")
        time.sleep(1.5)

    print(f"🔎 [2/2 TradingView] Собираю Pine Script стратегии (режим: {mode.upper()})...")
    tv_items = [x for x in fetch_tradingview_scripts(mode=mode) if not is_already_scanned(x["item_id"], db_path)]
    print(f"📦 Найдено новых скриптов TradingView: {len(tv_items)}")

    for idx, tv in enumerate(tv_items, 1):
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[TradingView {idx}/{len(tv_items)}] Аудит скрипта: {tv['title']}...")
        boosts, score, ok, notes = audit_tradingview_page(tv)
        conn.execute("""
            INSERT OR REPLACE INTO rnd_scanned_items_v4 (item_id, source, title, url, stars, audit_score, audit_passed, audit_notes, scan_mode, scanned_at)
            VALUES (?, 'TradingView', ?, ?, ?, ?, ?, ?, ?, ?)
        """, (tv["item_id"], tv["title"], tv["url"], boosts, score, 1 if ok else 0, notes, mode.upper(), now_str))
        conn.commit()
        checked += 1
        if ok:
            passed += 1
            print(f"   ✅ ОДОБРЕНО (TV): {notes}")
        time.sleep(1.5)

    conn.close()
    print(f"\n🏁 [RnD Scout V5.0 | {mode.upper()}] Проверено новых объектов (GitHub + TradingView): {checked} | Одобрено: {passed}")


def get_rnd_morning_report(limit: int = 6, db_path=DB_PATH) -> str:
    init_rnd_db(db_path)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*), SUM(audit_passed) FROM rnd_scanned_items_v4")
    total, passed = cur.fetchone()
    cur.execute("SELECT source, title, stars, audit_score, audit_notes, url FROM rnd_scanned_items_v4 WHERE audit_passed = 1 ORDER BY audit_score DESC, stars DESC LIMIT ?", (limit,))
    top = cur.fetchall()
    conn.close()
    lines = [f"🔬 R&D СКАНЕР V5.0 (GitHub + TradingView | В базе: {total or 0} | Прошли аудит: {passed or 0}):"]
    for src, title, stars, sc, notes, url in top:
        lines.append(f"• [{src}] {title} (⭐{stars} | {sc}/8) — {notes} | {url}")
    return "\n".join(lines)


if __name__ == "__main__":
    scan_mode = "full" if "--full" in sys.argv else "delta"
    run_rnd_scan(mode=scan_mode)
    print("\n" + get_rnd_morning_report())
