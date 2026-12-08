import sqlite3
from datetime import datetime
import os
import time
import itertools
import requests
from api_telemetry import log_llm_call

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
KEYS_PATH = os.path.join(BASE_DIR, "keys.txt")
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")

SLASH = chr(47)
HOST_PROXY = "https:" + SLASH + SLASH + "api.proxyapi.ru"
TG_API_BASE = "https:" + SLASH + SLASH + "api.telegram.org" + SLASH + "bot"
SOCKS_PROXY = "socks5h:" + SLASH + SLASH + "127.0.0.1:10808"

FAST_WORKER_MODEL = "openai/gpt-4o-mini"
STRATEGIST_MODEL = "openai/gpt-4o-mini"
CRITIC_MODEL = "openai/gpt-6.2-sol"
FALLBACK_MODEL = "openai/gpt-5-nano"


def load_keys():
    if not os.path.exists(KEYS_PATH):
        print(f"   [KEYS ERR]: Файл не найден: {KEYS_PATH}")
        return "", "", ""
    with open(KEYS_PATH, "r", encoding="utf-8-sig") as f:
        lines = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]

    it = iter(lines)
    tg_token = next(it, "")
    chat_id = next(it, "")
    api_key = next(it, "")

    if "=" in tg_token:
        cfg = {}
        for line in lines:
            if "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip().upper()] = v.strip().strip('"').strip("'")
        tg_token = cfg.get("TG_TOKEN") or cfg.get("BOT_TOKEN") or ""
        chat_id = cfg.get("CHAT_ID") or cfg.get("ADMIN_ID") or ""
        api_key = cfg.get("PROXY_API_KEY") or cfg.get("OPENAI_API_KEY") or cfg.get("API_KEY") or ""

    if not api_key:
        print("   [KEYS ERR]: Пустой api_key после чтения keys.txt!")
    return tg_token, chat_id, api_key


def send_tg(text, token=None, chat_id=None):
    if not token or not chat_id:
        t_cfg, c_cfg, _ = load_keys()
        token = token or t_cfg
        chat_id = chat_id or c_cfg
    if not token or not chat_id:
        return False

    url = TG_API_BASE + token + SLASH + "sendMessage"
    proxies = {"http": SOCKS_PROXY, "https": SOCKS_PROXY}
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        r = requests.post(url, json=payload, proxies=proxies, timeout=25)
        return r.status_code == 200
    except Exception:
        return False


def is_daily_budget_exceeded(limit_usd=0.22):
    try:
        conn = sqlite3.connect(DB_PATH)
        today_str = datetime.now().strftime("%Y-%m-%d")
        row = conn.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM api_usage_log WHERE ts LIKE ?", (f"{today_str}%",)).fetchone()
        conn.close()
        return float(row[0] or 0.0) >= limit_usd
    except Exception:
        return False


def ask_ai(model_id, system_prompt, user_prompt, max_tokens=3072, temperature=0.3):
    _, _, api_key = load_keys()
    if not api_key:
        return ""
    if "gpt-4o-mini" in model_id and is_daily_budget_exceeded(0.22):
        print("   [BUDGET GUARD]: Достигнут суточный лимит 20 руб. Фоновый запрос отложен до 00:00.")
        return ""

    routed_model = FAST_WORKER_MODEL if model_id == "deepseek/deepseek-v4.1-flash" else model_id

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    combined_prompt = f"{system_prompt}\n\n{user_prompt}".strip()
    safe_tokens = max(max_tokens, 3072)

    if routed_model.startswith("openai/") and "gpt-oss" not in routed_model:
        url = HOST_PROXY + SLASH + "openai" + SLASH + "v1" + SLASH + "chat" + SLASH + "completions"
        clean_model = routed_model.split("/", 1).pop()
        effort = "low" if "gpt-6" in clean_model else "minimal"
        payload = {
            "model": clean_model,
            "messages": [{"role": "user", "content": combined_prompt}],
            "max_completion_tokens": safe_tokens,
        }
        if any(k in clean_model for k in ("gpt-5", "gpt-6", "o1", "o3", "o4")):
            payload["reasoning_effort"] = effort
    elif routed_model.startswith("anthropic/"):
        url = HOST_PROXY + SLASH + "anthropic" + SLASH + "v1" + SLASH + "messages"
        clean_model = routed_model.split("/", 1).pop()
        headers["anthropic-version"] = "2023-06-01"
        payload = {
            "model": clean_model,
            "messages": [{"role": "user", "content": combined_prompt}],
            "max_tokens": safe_tokens,
        }
    else:
        url = HOST_PROXY + SLASH + "openrouter" + SLASH + "v1" + SLASH + "chat" + SLASH + "completions"
        payload = {
            "model": routed_model,
            "messages": [{"role": "user", "content": combined_prompt}],
            "max_tokens": safe_tokens,
            "temperature": temperature,
            "reasoning": {"effort": "low"},
        }
    t0 = time.time()
    try:
        print(f"   [AI -> {routed_model}] отправляю запрос...")
        r = requests.post(url, headers=headers, json=payload, timeout=50)
        lat = time.time() - t0
        if r.status_code == 200:
            data = r.json()
            if "content" in data and isinstance(data.get("content"), list):
                text_parts = []
                for blk in data.get("content", []):
                    if isinstance(blk, dict) and blk.get("type") == "text":
                        part = (blk.get("text") or "").strip()
                        if part:
                            text_parts.append(part)
                if not text_parts:
                    first_blk = next(iter(data.get("content", [])), {})
                    fallback_t = (first_blk.get("text") or "").strip()
                    if fallback_t:
                        text_parts.append(fallback_t)
                txt = "\n".join(text_parts).strip()
                if not txt:
                    print(f"   [API {routed_model} EMPTY ANTHROPIC]: {str(data)[:180]}")
                log_llm_call(routed_model, combined_prompt, txt, lat, ok=bool(txt))
                return txt
            choices = data.get("choices", [])
            first = next(iter(choices), {})
            msg_obj = first.get("message") or {}
            txt = (msg_obj.get("content") or "").strip()
            if not txt:
                print(f"   [API {routed_model} EMPTY CHOICES]: {str(data)[:180]}")
            log_llm_call(routed_model, combined_prompt, txt, lat, ok=bool(txt))
            return txt
        short_err = "".join(itertools.islice(r.text, 180))
        print(f"   [API {routed_model} HTTP {r.status_code}]: {short_err}")
        log_llm_call(routed_model, combined_prompt, "", lat, ok=False)
    except Exception as e:
        lat = time.time() - t0
        print(f"   [API {routed_model} ERR]: {e}")
        log_llm_call(routed_model, combined_prompt, "", lat, ok=False)
    return ""


def check_order_safety(title, description, budget_text):
    full_low = f"{title} {description}".lower()
    stop_words = (
        "1с", "1c", "камин", "тильда", "tilda", "wordpress", "вордпресс", "лендинг",
        "вёрстка", "верстка", "рисунок", "лайнарт", "пентест", "взлом", "pubg", "пабг",
        "varwin", "vr-шлем", "3d-анимац", "marketsync", "обучение сотрудников",
        "разработка crm", "создание crm", "2d-редактор", "чертежей", "планшет android",
        "лабораторн", "ферму из", "ручная выкладка", "помощник по выкладке",
        "помощник по авито", "помощник по поиску", "помощник по размещению",
        "крауд-ссылки", "рассылка готового", "разработка сайта", "создать сайт", "мойкой",
        "видеоролик", "монтаж", "декомпиляц", "без исходников", "доработка по:",
        "тестирование", "тестировщик", "без опыта", "пошаговой инструкции",
        "товарных карт", "карточек для wb", "карточки для wb", "карточек wb",
        "заполнение карт", "инфографика", "менеджер маркетплейс", "менеджер wb",
        "нужен юрист", "юрист по", "куратор образовательн", "оператор чата",
        "директолог", "маркетолог для продвижения", "менеджер по размещению",
        "поиск экспертов", "поиск блогеров", "💻💻", "vimekostemp",
        "на сайте практически не бываю", "вам нужен именно пользователь",
        "журналист", "расследовател", "osint", "igaming", "gambling", "бенефициар",
        "подработк", "таплинк", "taplink", "курсов", "дипломн", "реферат", "контрольная работа"
    )
    if any(sw in full_low for sw in stop_words):
        return False, "Стоп-лист (не наш профиль)"

    is_longterm = any(w in full_low for w in ("долгосроч", "постоянн", "ежемесяч", "абонент"))
    tag = "💎 ДОЛГОСРОК / ЗОЛОТАЯ ЖИЛА" if is_longterm else "Одобрено Стражем"
    return True, tag


def run_council_debate(topic, facts):
    s1 = 'Tier-1 CTO Architect. Anchor every claim to [DB:...] or [ASSUMPTION]. Concrete steps, metrics. Max 180 words.'
    c1 = 'Blind Critic #1 (Security/Bugs). You see ONLY raw facts. Find flaws, API limits, leaks. Score 1-10 + 2 facts. Max 130w.'
    c2 = 'Blind Critic #2 (UnitEcon & Pre-Mortem). You see ONLY raw facts. Name 3 crash reasons in 30d (empty data/zeros). Score 1-10.'
    arb = 'Tier-1 CTO Arbiter. Reply in RUSSIAN. Hard Veto ONLY if critic<6.0 (security/law/neg math). Else CONDITIONAL_PASS [SHADOW/R&D] + 3 edge-case checks against Green-Light Illusion.'
    p = ask_ai(STRATEGIST_MODEL, s1, f'Topic: {topic}\nFacts: {facts}', max_tokens=3072)
    r1 = ask_ai(CRITIC_MODEL, c1, f'Topic: {topic}\nFacts: {facts}', max_tokens=2048)
    r2 = ask_ai('anthropic/claude-sonnet-5-5', c2, f'Topic: {topic}\nFacts: {facts}', max_tokens=2048)
    return ask_ai(STRATEGIST_MODEL, arb, f'Topic:{topic}\nPlan:{p}\nCritic1:{r1}\nCritic2:{r2}', max_tokens=3072) or p
