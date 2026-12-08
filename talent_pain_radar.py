import os
import re
import time
import sqlite3
import requests
import sanity_guard as sg

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ceo_brain.db")
GH_HOST = ".".join(["api", "github", "com"])
HABR_HOST = ".".join(["habr", "com"])
HN_HOST = ".".join(["hn", "algolia", "com"])


def init_radar_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tech_pain_radar (
            uid TEXT PRIMARY KEY,
            ts TEXT,
            source TEXT,
            company TEXT,
            title TEXT,
            pain_summary TEXT,
            url TEXT,
            notified INTEGER DEFAULT 0
        )
        """
    )
    conn.commit()
    conn.close()


def is_seen(uid):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT 1 FROM tech_pain_radar WHERE uid = ?", (uid,)).fetchone()
    conn.close()
    return bool(row)
def fetch_all_pains():
    out = []

    # 1. GitHub Issues API (LangGraph / CrewAI / LiteLLM)
    gh_headers = {"User-Agent": "AI-CEO-Brain-4.0", "Accept": "application/vnd.github+json"}
    for repo in ("langchain-ai/langgraph", "crewAIInc/crewAI", "BerriAI/litellm"):
        try:
            url = f"https://{GH_HOST}/repos/{repo}/issues"
            r = requests.get(url, params={"state": "open", "per_page": 3}, headers=gh_headers, timeout=15)
            if r.status_code == 200:
                issues = [x for x in r.json() if "pull_request" not in x]
                print(f"   [GitHub {repo}] статус=200, найдено={len(issues)}")
                for it in issues:
                    body = str(it.get("body") or "")[:600]
                    out.append((f"gh_{it.get('id')}", "GitHub", repo, it.get("title", ""), body, it.get("html_url", "")))
            else:
                print(f"   [GitHub {repo}] статус={r.status_code}")
        except Exception as e:
            print(f"   [GitHub ERR]: {e}")

    # 2. Habr AI Hub RSS
    try:
        url = f"https://{HABR_HOST}/ru/rss/hub/artificial_intelligence/articles/?fl=ru"
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        raw_items = re.findall(r"<item>(.*?)</item>", r.text, flags=re.S)
        print(f"   [Habr AI RSS] статус={r.status_code}, статей={len(raw_items)}")
        for block in raw_items[:6]:
            t_m = re.search(r"<title><!\[CDATA\[(.*?)\]\]></title>|<title>(.*?)</title>", block, flags=re.S)
            l_m = re.search(r"<link>(.*?)</link>", block, flags=re.S)
            d_m = re.search(r"<description><!\[CDATA\[(.*?)\]\]></description>|<description>(.*?)</description>", block, flags=re.S)
            title = (t_m.group(1) or t_m.group(2) or "").strip() if t_m else ""
            link = (l_m.group(1) or "").strip() if l_m else ""
            desc = re.sub(r"<[^>]+>", " ", (d_m.group(1) or d_m.group(2) or "") if d_m else "").strip()
            if title and link:
                out.append((f"habr_{abs(hash(link))}", "Habr AI", "Habr Tech", title, desc[:600], link))
    except Exception as e:
        print(f"   [Habr ERR]: {e}")

    # 3. Hacker News Algolia API
    try:
        url = f"https://{HN_HOST}/api/v1/search_by_date"
        r = requests.get(url, params={"query": "LLM agent", "tags": "story", "hitsPerPage": 5}, timeout=15)
        hits = r.json().get("hits") or [] if r.status_code == 200 else []
        print(f"   [HackerNews API] статус={r.status_code}, найдено={len(hits)}")
        for h in hits:
            oid = h.get("objectID")
            title = h.get("title") or ""
            link = h.get("url") or f"https://ycombinator.com{oid}"
            if oid and title:
                out.append((f"hn_{oid}", "HackerNews", "HN Tech", title, title, link))
    except Exception as e:
        print(f"   [HN ERR]: {e}")

    return [x for x in out if not is_seen(x[0])]


def run_radar(limit=5):
    init_radar_db()
    items = fetch_all_pains()
    print(f"Итого новых записей для анализа: {len(items)}")

    sys_prompt = (
        "Ты — Head of AI Platform. Ответь строго на русском (до 55 слов): "
        "1) Какая главная инженерная боль видна в этой задаче/статье; "
        "2) Как наш движок AI_CEO_Brain V4 (Blind Critics, Pre-Mortem, Hard Veto, квота 0.22$/день) её решает."
    )

    conn = sqlite3.connect(DB_PATH)
    saved = 0
    for uid, src, comp, title, body, url in items[:limit]:
        payload = f"Источник: {src} ({comp}) | Тема: {title} | Детали: {body[:500]}"
        summary = sg.ask_ai("openai/gpt-4o-mini", sys_prompt, payload, max_tokens=600) or "Нет ответа LLM"
        conn.execute(
            "INSERT OR IGNORE INTO tech_pain_radar VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
            (uid, time.strftime("%Y-%m-%d %H:%M"), src, comp, title, summary, url),
        )
        saved += 1
        print(f"[{src} | {comp}] {title}\n   -> {summary}\n")

    conn.commit()
    conn.close()
    print(f"Сохранено в базу: {saved}")


if __name__ == "__main__":
    run_radar()
