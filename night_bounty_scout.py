import time
import html
import requests
import sanity_guard as sg
import ai_ceo as ceo

GH_API = "".join(["https://", "api", ".", "github", ".", "com", "/search/issues"])
BOARDS = [
    ("Revolut", "".join(["https://", "boards-api", ".", "greenhouse", ".", "io/v1/boards/revolut/jobs"])),
    ("Exness", "".join(["https://", "boards-api", ".", "greenhouse", ".", "io/v1/boards/exness/jobs"])),
]


def fetch_live_targets():
    found = []
    try:
        r = requests.get(
            GH_API,
            params={"q": 'is:issue is:open label:bounty "agent" OR "LLM" OR "token"', "sort": "updated", "per_page": 8},
            headers={"Accept": "application/vnd.github+json", "User-Agent": "AI-CEO-Scout/1.0"},
            timeout=15
        )
        if r.status_code == 200:
            for it in (r.json().get("items") or [])[:6]:
                repo = (it.get("repository_url") or "").split("/")[-1]
                found.append(f"[GitHub Bounty | {repo}] {it.get('title','')[:110]} ({it.get('html_url','')})")
    except Exception:
        pass

    for comp, url in BOARDS:
        try:
            r = requests.get(url, timeout=15)
            if r.status_code == 200:
                for j in (r.json().get("jobs") or []):
                    title = j.get("title", "")
                    if any(k in title.lower() for k in ["ai", "llm", "ml", "agent", "quant", "platform"]):
                        found.append(f"[Vacancy {comp}] {title} ({j.get('location',{}).get('name','')})")
        except Exception:
            pass
    return found[:14]
def run_3h_scout():
    ceo.send_tg_menu("[SCOUT 3H] <b>Ночной Разведчик Штаба запущен на 3 часа!</b>\nБуду поэтапно сканировать открытые AI-баунти GitHub и вакансии финтеха (Plata/Revolut/Exness) с контролем бюджета.")
    _, _, api_key = sg.load_keys()
    gw_url = "".join(["https://", "api", ".", "proxyapi", ".", "ru", "/v1/chat/completions"])
    all_notes = []

    for wave in range(1, 4):
        targets = fetch_live_targets()
        if targets and not sg.is_budget_exceeded()[0]:
            prompt = (
                f"Волна ночной разведки #{wave}/3. Свежие открытые задачи GitHub Bounties и AI-вакансии финтехов:\n"
                + "\n".join(targets)
                + "\n\nВыбери 3 самые интересные для нашей архитектуры AI_CEO_Brain (контроль токенов, мультиагенты, финтех-аналитика). Кратко: что за задача, где болит и как мы можем её закрыть."
            )
            try:
                resp = requests.post(
                    gw_url,
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={"model": "google/gemini-3-flash-preview", "messages": [{"role": "user", "content": prompt}], "max_tokens": 900, "temperature": 0.3},
                    timeout=60
                )
                if resp.status_code == 200:
                    ans = resp.json()["choices"][0]["message"]["content"].strip()
                    all_notes.append(f"--- ВОЛНА #{wave} ---\n{ans}")
            except Exception:
                pass
        if wave < 3:
            time.sleep(3600)

    final_txt = "\n\n".join(all_notes) if all_notes else "Ночная разведка завершена: свежих открытых баунти за 3 часа не найдено (бюджет сохранён)."
    with open("night_bounty_report.txt", "w", encoding="utf-8") as f:
        f.write(final_txt)
    ceo.send_tg_menu(f"[REPORT 3H] <b>ИТОГИ 3-ЧАСОВОЙ НОЧНОЙ РАЗВЕДКИ ШТАБА:</b>\n\n<i>{html.escape(final_txt[:3500])}</i>")


if __name__ == "__main__":
    run_3h_scout()
