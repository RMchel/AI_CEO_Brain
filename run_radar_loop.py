import os
import time
import sqlite3
from datetime import datetime
import freelance_radar as fr

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")
INTERVAL_MINUTES = 20


def print_ceo_stats():
    if not os.path.exists(DB_PATH):
        return
    try:
        conn = sqlite3.connect(DB_PATH)
        total = conn.execute("SELECT COUNT(*) FROM seen_orders").fetchone()
        sent = conn.execute("SELECT COUNT(*) FROM seen_orders WHERE status = 'SENT'").fetchone()
        guard_skip = conn.execute("SELECT COUNT(*) FROM seen_orders WHERE status = 'SKIP_GUARD'").fetchone()
        eng_skip = conn.execute("SELECT COUNT(*) FROM seen_orders WHERE status = 'SKIP_ENG'").fetchone()
        pains = conn.execute("SELECT COUNT(*) FROM pain_bank WHERE status = 'ACTIVE'").fetchone()
        conn.close()

        t_num = next(iter(total or (0,)), 0)
        s_num = next(iter(sent or (0,)), 0)
        g_num = next(iter(guard_skip or (0,)), 0)
        e_num = next(iter(eng_skip or (0,)), 0)
        p_num = next(iter(pains or (0,)), 0)

        print(
            f"📈 СВОДКА ДЛЯ AI-CEO | Просмотрено: {t_num} | "
            f"Отобрано в TG: {s_num} | Отсеял Страж: {g_num} | "
            f"Отсеял CTO: {e_num} | В банке болей: {p_num}"
        )
    except Exception as e:
        print(f"⚠️ Ошибка чтения статистики: {e}")


def start_daemon():
    print(f"🛡️ Фоновый сборщик Агента-1 запущен (цикл каждые {INTERVAL_MINUTES} мин).")
    print("💡 Чтобы остановить, нажмите Ctrl + C в этом окне.\n")
    cycle = 0
    while True:
        cycle += 1
        now_s = datetime.now().strftime("%H:%M:%S")
        print(f"--- [Цикл #{cycle} | {now_s}] ---")
        try:
            fr.run_scan_cycle(max_alerts=3)
        except Exception as e:
            print(f"⚠️ Сбой в цикле сканера: {e}")

        print_ceo_stats()
        print(f"💤 Сплю {INTERVAL_MINUTES} минут до следующей проверки...\n")
        time.sleep(INTERVAL_MINUTES * 60)


if __name__ == "__main__":
    start_daemon()
