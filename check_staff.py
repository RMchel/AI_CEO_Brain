import os
import sqlite3
import html
import requests
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
KEYS_PATH = os.path.join(BASE_DIR, "keys.txt")
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")

HOST_PROXY = "".join(["https://", "api.proxyapi.ru"])
TG_API_BASE = "".join(["https://", "api.telegram.org", "/bot"])
SOCKS_PROXY = "".join(["socks5h://", "127.0.0.1", ":10808"])

STAFF_MODELS = [
    ("Сито спама (Nano)", "openai/gpt-5-nano"),
    ("Резерв сита (Qwen Flash)", "qwen/qwen3.5-flash-02-23"),
    ("Анти-конфликт (Safeguard)", "openai/gpt-oss-safeguard-20b"),
    ("Инженер-оценщик (DeepSeek)", "deepseek/deepseek-v4.1-flash"),
    ("Веб-разведка (Perplexity)", "perplexity/sonar-pro"),
    ("Боевой аналитик (Sonnet 5.5)", "anthropic/claude-sonnet-5-5"),
    ("Критик-математик (GPT-6.2 Sol)", "openai/gpt-6.2-sol"),
    ("Главный стратег (Opus 5.5)", "anthropic/claude-opus-5-5"),
]


def load_keys():
    if not os.path.exists(KEYS_PATH):
        return "", "", ""
    with open(KEYS_PATH, "r", encoding="utf-8") as f:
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
        api_key = cfg.get("PROXY_API_KEY") or cfg.get("OPENAI_API_KEY") or ""

    return tg_token, chat_id, api_key


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS system_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT,
            module TEXT,
            status TEXT,
            details TEXT
        )
    """)
    conn.commit()
    conn.close()


def ping_model(api_key, model_id):
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    if model_id.startswith("openai/") and "gpt-oss" not in model_id:
        url = "".join([HOST_PROXY, "/v1/chat/completions"])
        clean_model = model_id.split("/", 1).pop()
        payload = {
            "model": clean_model,
            "messages": [{"role": "user", "content": "Ответь одним словом: Готов"}],
            "max_completion_tokens": 20,
        }
    elif model_id.startswith("anthropic/"):
        url = "".join([HOST_PROXY, "/anthropic/v1/messages"])
        clean_model = model_id.split("/", 1).pop()
        headers["anthropic-version"] = "2023-06-01"
        payload = {
            "model": clean_model,
            "messages": [{"role": "user", "content": "Ответь одним словом: Готов"}],
            "max_tokens": 20,
        }
    else:
        url = "".join([HOST_PROXY, "/v1/chat/completions"])
        payload = {
            "model": model_id,
            "messages": [{"role": "user", "content": "Ответь одним словом: Готов"}],
            "max_tokens": 20,
            "temperature": 0.1,
        }

    try:
        r = requests.post(url, headers=headers, json=payload, timeout=25)
        if r.status_code == 200:
            data = r.json()
            if "content" in data and isinstance(data.get("content"), list):
                first_blk = next(iter(data.get("content", [])), {})
                msg = (first_blk.get("text") or "Готов").strip()
                return True, msg
            choices = data.get("choices", [])
            first = next(iter(choices), {})
            msg_obj = first.get("message") or {}
            msg = (msg_obj.get("content") or "Готов").strip()
            return True, msg
        return False, f"HTTP {r.status_code}: {r.text[:65]}"
    except Exception as e:
        return False, str(e)[:65]


def send_tg(token, chat_id, text):
    if not token or not chat_id:
        return
    url = "".join([TG_API_BASE, token, "/sendMessage"])
    proxies = {"http": SOCKS_PROXY, "https": SOCKS_PROXY}
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        requests.post(url, json=payload, proxies=proxies, timeout=15)
    except Exception as e:
        print(f"⚠️ Ошибка Telegram: {e}")


def main():
    print("🏛️ Повторная перекличка штаба AI-CEO V1.1 (Умный роутинг ProxyAPI)...")
    init_db()
    tg_token, chat_id, api_key = load_keys()
    if not api_key:
        print("❌ Ошибка: нет ключа в keys.txt")
        return

    report_lines = ["🏛️ <b>AI-CEO V1.1: ПЕРЕКЛИЧКА ШТАБА (НАТИВНЫЕ ШЛЮЗЫ)</b>\n"]
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")

    conn = sqlite3.connect(DB_PATH)
    for role_name, model_id in STAFF_MODELS:
        ok, reply = ping_model(api_key, model_id)
        mark = "✅" if ok else "❌"
        clean_reply = html.escape(str(reply))
        line = f"{mark} <b>{html.escape(role_name)}</b>\n    <code>{html.escape(model_id)}</code> → {clean_reply}"
        print(f"{mark} {role_name} ({model_id}) -> {reply}")
        report_lines.append(line)
        conn.execute(
            "INSERT INTO system_logs (ts, module, status, details) VALUES (?, ?, ?, ?)",
            (now_str, model_id, "OK" if ok else "FAIL", str(reply)),
        )
    conn.commit()
    conn.close()

    full_msg = "\n".join(report_lines)
    send_tg(tg_token, chat_id, full_msg)
    print("🏁 Перекличка завершена!")


if __name__ == "__main__":
    main()
