import os
import time
import sqlite3
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")

# Ориентировочная стоимость за 1M токенов ($) для популярных моделей OpenRouter/OpenAI
MODEL_PRICES_PER_1M = {
    "deepseek": (0.27, 1.10),   # (input_$, output_$)
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude": (3.00, 15.00),
    "gemini": (0.10, 0.40),
    "qwen": (0.20, 0.60),
}
USD_TO_RUB = 92.0


def init_telemetry_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS api_usage_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT,
            model TEXT,
            prompt_chars INTEGER,
            reply_chars INTEGER,
            latency_sec REAL,
            est_cost_usd REAL,
            status TEXT
        )
    """)
    conn.commit()
    conn.close()


def _estimate_cost(model: str, p_chars: int, r_chars: int) -> float:
    m_low = (model or "").lower()
    in_price, out_price = 0.30, 1.20
    for key, (ip, op) in MODEL_PRICES_PER_1M.items():
        if key in m_low:
            in_price, out_price = ip, op
            break
    in_tokens = p_chars / 3.5
    out_tokens = r_chars / 3.5
    return (in_tokens / 1_000_000) * in_price + (out_tokens / 1_000_000) * out_price


def log_llm_call(model: str, prompt_text: str, reply_text: str, latency_sec: float, ok: bool = True):
    try:
        init_telemetry_db()
        p_len = len(str(prompt_text or ""))
        r_len = len(str(reply_text or ""))
        cost_usd = _estimate_cost(model, p_len, r_len)
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            """
            INSERT INTO api_usage_log (ts, model, prompt_chars, reply_chars, latency_sec, est_cost_usd, status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                str(model or "unknown"),
                p_len,
                r_len,
                round(latency_sec, 2),
                round(cost_usd, 6),
                "OK" if ok else "ERR",
            ),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def get_telemetry_summary(days: int = 1) -> str:
    if not os.path.exists(DB_PATH):
        return "📡 <b>Наблюдаемость API:</b> база инициализируется."
    try:
        init_telemetry_db()
        cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            "SELECT model, latency_sec, est_cost_usd, status FROM api_usage_log WHERE ts >= ?",
            (cutoff,),
        ).fetchall()
        conn.close()

        if not rows:
            return f"📡 <b>Наблюдаемость API (за {days} дн.):</b> вызовов LLM пока не зафиксировано."

        total_calls = len(rows)
        ok_calls = sum(1 for r in rows if r[3] == "OK")
        avg_lat = sum(r[1] for r in rows) / total_calls
        total_usd = sum(r[2] for r in rows)
        total_rub = total_usd * USD_TO_RUB

        return (
            f"📡 <b>Наблюдаемость API (за {days} дн.):</b>\n"
            f"• Запросов к ИИ: <b>{total_calls}</b> (успешно: {ok_calls}) | Ср. скорость: <b>{avg_lat:.1f}с</b>\n"
            f"• Расход баланса API: <b>${total_usd:.4f} (~{total_rub:.2f} ₽)</b>"
        )
    except Exception as e:
        return f"📡 <b>Наблюдаемость API:</b> ошибка чтения ({e})"
