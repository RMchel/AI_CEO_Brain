import os
import sys
import re
import time
import html
import sqlite3
import itertools
import threading
import requests
from datetime import datetime, timedelta
import sanity_guard as sg
import freelance_radar as fr
import competitor_radar as cr
import market_intel_radar as mr
import ppa_auditor as pa
import rnd_scout as rnd
import rnd_pipeline as rpipe
import indie_hunter as ih
import media_studio as ms
import market_pulse as mp
from sniper_ceo_bridge import get_sniper_summary
from api_telemetry import get_telemetry_summary

PPA_BOT_DIR = r"C:\Users\Алексей\Desktop\PPA_bot"
if PPA_BOT_DIR not in sys.path:
    sys.path.append(PPA_BOT_DIR)
import shadow_auditor as sa
import rocket_piggyback_shadow as rps

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "ceo_brain.db")

SLASH = chr(47)
TG_API_BASE = "https:" + SLASH + SLASH + "api.telegram.org" + SLASH + "bot"
SOCKS_PROXY = "socks5h:" + SLASH + SLASH + "127.0.0.1:10808"

RADAR_INTERVAL_MIN = 20
DAILY_BRIEF_HOUR = 8

MAIN_KEYBOARD = {
    "keyboard": [
        [{"text": "🏛️ Пульт Штаба"}, {"text": "📊 Пульс 12 ботов"}],
        [{"text": "🧪 R&D и Сейф"}, {"text": "🎨 Медиа-Студия"}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}

INLINE_HUB = {
    "inline_keyboard": [
        [{"text": "🔄 Обновить", "callback_data": "hub_main"}, {"text": "💰 Счета и Сделки", "callback_data": "hub_ppa"}],
        [{"text": "🧪 R&D Конвейер", "callback_data": "hub_rnd"}, {"text": "💎 Золотой Сейф", "callback_data": "hub_vault"}],
        [{"text": "🌡️ Пульс рынка", "callback_data": "hub_pulse"}, {"text": "🧠 Совет Тяжеловесов", "callback_data": "hub_council"}],
    ]
}
def trim_text(text, max_chars=1200):
    return "".join(itertools.islice(str(text or ""), max_chars))


def init_ceo_memory():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ceo_lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT,
            lesson_text TEXT
        )
    """)
    conn.commit()
    conn.close()


def get_recent_lessons(limit=5):
    init_ceo_memory()
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute("SELECT ts, lesson_text FROM ceo_lessons ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        conn.close()
        if not rows:
            return "Уроков пока нет — формируем первую статистику эффективности."
        return "\n".join(f"- [{ts}] {txt}" for ts, txt in rows)
    except Exception:
        return "База уроков самообучения инициализируется."


def save_ceo_lesson(lesson_text):
    clean_l = trim_text(str(lesson_text or "").replace("**", "").strip(), 400)
    if len(clean_l) < 15:
        return
    init_ceo_memory()
    try:
        conn = sqlite3.connect(DB_PATH)
        now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
        conn.execute("INSERT INTO ceo_lessons (ts, lesson_text) VALUES (?, ?)", (now_str, clean_l))
        conn.commit()
        conn.close()
    except Exception:
        pass
def send_tg_menu(text, chat_id=None):
    token, cfg_chat, _ = sg.load_keys()
    target_chat = chat_id or cfg_chat
    if not token or not target_chat:
        return False
    url = TG_API_BASE + token + SLASH + "sendMessage"
    proxies = {"http": SOCKS_PROXY, "https": SOCKS_PROXY}
    safe_txt = trim_text(text, 4000)
    payload = {
        "chat_id": target_chat,
        "text": safe_txt,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
        "reply_markup": MAIN_KEYBOARD,
    }
    try:
        r = requests.post(url, json=payload, proxies=proxies, timeout=15)
        if r.status_code == 200:
            return True
        payload.pop("parse_mode", None)
        r2 = requests.post(url, json=payload, proxies=proxies, timeout=15)
        return r2.status_code == 200
    except Exception as e:
        print(f"   [TG SEND ERR]: {e}")
        return False


def get_morning_replies_alert():
    if not os.path.exists(DB_PATH):
        return ""
    try:
        today_prefix = datetime.now().strftime("%d.%m.%Y")
        yest_prefix = (datetime.now() - timedelta(days=1)).strftime("%d.%m.%Y")
        conn = sqlite3.connect(DB_PATH)
        recent_sent = conn.execute(
            "SELECT source, title, ts FROM seen_orders WHERE status = 'SENT' AND (ts LIKE ? OR ts LIKE ?) ORDER BY rowid DESC LIMIT 6",
            (f"{today_prefix}%", f"{yest_prefix}%"),
        ).fetchall()
        conn.close()

        return ""

        lines = [
            f"📬 <b>УТРЕННИЙ КОНТРОЛЬ ЗАЯВОК И ДИАЛОГОВ (за 24ч: {len(recent_sent)} шт.):</b>",
            "<i>Контроль входящих:</i>",
        ]
        for src, ttl, ts_str in recent_sent:
            lines.append(f"• [{html.escape(src)} | {html.escape(ts_str)}] {html.escape(trim_text(ttl, 60))}")
        return "\n".join(lines)
    except Exception:
        return ""
def get_db_stats_text():
    if not os.path.exists(DB_PATH):
        return "⚠️ База данных ceo_brain.db пока не создана."
    try:
        conn = sqlite3.connect(DB_PATH)
        total = next(iter(conn.execute("SELECT COUNT(*) FROM seen_orders").fetchone() or (0,)), 0)
        sent = next(iter(conn.execute("SELECT COUNT(*) FROM seen_orders WHERE status = 'SENT'").fetchone() or (0,)), 0)
        guard_s = next(iter(conn.execute("SELECT COUNT(*) FROM seen_orders WHERE status = 'SKIP_GUARD'").fetchone() or (0,)), 0)
        eng_s = next(iter(conn.execute("SELECT COUNT(*) FROM seen_orders WHERE status = 'SKIP_ENG'").fetchone() or (0,)), 0)
        pains = next(iter(conn.execute("SELECT COUNT(*) FROM pain_bank WHERE status = 'ACTIVE'").fetchone() or (0,)), 0)
        conn.close()

        lines = [
            "📊 <b>СВОДКА КОРПОРАЦИИ (AI-CEO V2.5)</b>",
            f"• Всего проверено заявок: <b>{total}</b> (отсеяно Стражем: {guard_s}, CTO: {eng_s})",
            f"• Отобрано денежных заказов в TG: <b>{sent}</b>",
            f"• Готовых активов и болей в базе: <b>{pains}</b>",
            "\n" + get_telemetry_summary(days=1),
        ]
        morning_block = get_morning_replies_alert()
        if morning_block:
            lines.append("\n" + morning_block)
        return "\n".join(lines)
    except Exception as e:
        return f"⚠️ Ошибка чтения статистики: {e}"


def collect_fresh_pains_digest(limit=8):
    if not os.path.exists(DB_PATH):
        return "Парсеры данных, Telegram-боты, автоматизация Excel и прикладные скрипты."
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            "SELECT category, pain_text, bonus_idea FROM pain_bank WHERE status = 'ACTIVE' ORDER BY score DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        conn.close()
        if not rows:
            return "Парсеры данных, Telegram-боты, автоматизация Excel и прикладные скрипты."
        return "\n".join(f"- [{c}] {p} | Монетизация: {b}" for c, p, b in rows)
    except Exception:
        return "Парсеры данных, Telegram-боты, автоматизация Excel."


def get_market_price_guide():
    return (
        "Ориентиры цен для максимизации прибыли:\n"
        "- Простой парсер 1 сайта, справочник Excel или скрипт: 4 500 – 8 000 ₽, срок 1 день.\n"
        "- Telegram-бот с ИИ, парсинг маркетплейсов или связка с API: 8 000 – 18 000 ₽, срок 1-2 дня.\n"
        "- Комплексный авто-мониторинг WB/Ozon + постинг или сложный бот: 15 000 – 35 000 ₽, срок 2-4 дня."
    )
def run_weekly_monday_council_report(chat_id=None):
    send_tg_menu("🗓️ <b>Понедельник 08:05:</b> Собираю итоги 7 дней по GitHub, TradingView, тесту «Ракета», Снайперу Топ-2, Инди-Хантеру и боевому PPA_bot...", chat_id)
    try:
        rnd.run_rnd_scan(mode="delta")
        rpipe.run_autonomous_rnd_pipeline()
    except Exception as e:
        print(f"⚠️ Ошибка R&D перед понедельничным отчётом: {e}")

    shadow_7d = sa.get_morning_summary(hours=168)
    rocket_7d = rps.get_rocket_shadow_summary(days=7)
    sniper_7d = get_sniper_summary(days=7)
    telem_7d = get_telemetry_summary(days=7)
    ppa_ctx = pa.get_short_ppa_summary_for_ceo()
    pipe_ctx = rpipe.get_pipeline_status_text()
    rnd_top = rnd.get_rnd_morning_report(limit=5)
    vault_top = ih.build_daily_hunter_morning_block(limit=3)
    lessons_ctx = get_recent_lessons(limit=6)

    facts = (
        f"СЕГОДНЯ ПОНЕДЕЛЬНИК — ЕЖЕНЕДЕЛЬНЫЙ СТРАТЕГИЧЕСКИЙ СОВЕТ (ИТОГИ 7 ДНЕЙ).\n"
        f"ПРАВИЛО БЕЗОПАСНОСТИ: Ничего не внедрять в боевой код автоматически — только подготовить проверенные рекомендации для ручного одобрения.\n\n"
        f"1. ИТОГИ БОЕВЫХ СИГНАЛОВ PPA (>=7/10) ЗА 7 ДНЕЙ:\n{shadow_7d}\n\n"
        f"2. ИТОГИ 7-ДНЕВНОГО ЭКСПЕРИМЕНТА «РАКЕТА + ХВОСТ РОБОТА» ($20+$20+$10):\n{rocket_7d}\n\n"
        f"3. ИТОГИ СНАЙПЕРА АЛЬФА-РОБОТОВ В ТОП-2 ($100 × 2):\n{sniper_7d}\n\n"
        f"4. СТАТУС 7-ДНЕВНЫХ ФОРМУЛ R&D (GITHUB + TRADINGVIEW):\n{pipe_ctx}\n\n"
        f"5. ТОП НАХОДОК ИЗ БАЗЫ R&D:\n{rnd_top}\n\n"
        f"6. ТЕЛЕМЕТРИЯ БОЕВОГО АВТО-ДЕСКА:\n{ppa_ctx}\n\n"
        f"7. РАСХОДЫ НА API ЗА 7 ДНЕЙ:\n{telem_7d}\n\n"
        f"8. НАКОПЛЕННЫЕ УРОКИ НЕДЕЛИ:\n{lessons_ctx}"
    )

    verdict = sg.run_council_debate(
        "Еженедельный аудит за 7 дней (Вт–Вс): оценка теста Ракета, Снайпера Альфа-роботов Топ-2, победителей GitHub/TradingView и конкретные рекомендации по улучшению PPA_bot без автовнедрения",
        facts
    )
    if not verdict:
        verdict = sg.ask_ai(
            sg.FAST_WORKER_MODEL,
            "Ты — Генеральный директор AI-CEO. Подведи итоги недели (7 дней) по тесту Ракета, Снайперу Альфа-роботов Топ-2, R&D формулам GitHub/TradingView и боевому PPA_bot. Сформулируй 2-3 конкретные рекомендации, что внедрить после одобрения. Без звёздочек.",
            facts,
            max_tokens=3072,
        )

    clean_v = (verdict or "Недельная статистика собрана. Ожидаем одобрения перед любыми правками боевого кода.").replace("**", "").strip()
    save_ceo_lesson(f"[ИТОГ НЕДЕЛИ ПН] {trim_text(clean_v, 350)}")

    msg_part1 = (
        f"🏆 <b>ПОНЕДЕЛЬНИЧНЫЙ ОТЧЁТ (ЧАСТЬ 1/2): ТОРГОВЫЙ КОНТУР PPA_BOT</b>\n"
        f"<i>Режим безопасности: автовнедрение отключено, правки только после вашего одобрения.</i>\n\n"
        f"🎯 <b>Боевые сигналы PPA (7–10/10 за 7 дней):</b>\n<i>{html.escape(shadow_7d)}</i>\n\n"
        f"🚀 <b>Эксперимент «Ракета + Хвост Робота» (за 7 дней):</b>\n<i>{html.escape(rocket_7d)}</i>\n\n"
        f"{sniper_7d}\n\n"
        f"{pipe_ctx}\n\n"
        f"📈 <b>Текущий пульс авто-деска:</b>\n<i>{html.escape(ppa_ctx)}</i>\n\n"
        f"🧠 <b>Рекомендации Квант-Совета на новую неделю:</b>\n"
        f"<i>{html.escape(clean_v)}</i>"
    )
    send_tg_menu(msg_part1, chat_id)
    time.sleep(1.5)
    send_tg_menu(f"{vault_top}\n\n{telem_7d}", chat_id)
def run_daily_council_session(chat_id=None, full_intel=True):
    if full_intel:
        send_tg_menu("🛰️ <b>Гендиректор (08:05):</b> Запускаю разведку бирж, Delta-аудит R&amp;D и сбор статистики по 3 контурам...", chat_id)
        try:
            cr.run_competitor_intel()
        except Exception as e:
            print(f"⚠️ Ошибка Модуля №4: {e}")
        try:
            mr.run_market_radar()
        except Exception as e:
            print(f"⚠️ Ошибка Модуля №5: {e}")
        try:
            rnd.run_rnd_scan(mode="delta")
            rpipe.run_autonomous_rnd_pipeline()
        except Exception as e:
            print(f"⚠️ Ошибка R&D конвейера: {e}")

    ppa_ctx = pa.get_short_ppa_summary_for_ceo()
    shadow_ctx = sa.get_morning_summary(hours=24)
    rocket_ctx = rps.get_rocket_shadow_summary(days=7)
    sniper_ctx = get_sniper_summary(days=1)
    rnd_ctx = rnd.get_rnd_morning_report(limit=3)
    pipe_ctx = rpipe.get_pipeline_status_text()

    trading_facts = (
        f"ТЕЛЕМЕТРИЯ КРИПТО-ДЕСКА PPA:\n{ppa_ctx}\n\n"
        f"ТЕНЕВЫЕ СИГНАЛЫ PPA (>=7/10) ЗА 24Ч:\n{shadow_ctx}\n\n"
        f"ТЕСТ «РАКЕТА + ХВОСТ РОБОТА»:\n{rocket_ctx}\n\n"
        f"СНАЙПЕР АЛЬФА-РОБОТОВ ТОП-2 (ЗА 24Ч):\n{sniper_ctx}\n\n"
        f"R&D КОНВЕЙЕР:\n{pipe_ctx}\n{rnd_ctx}"
    )
    trading_verdict = sg.run_council_debate("Аудит PPA_bot, Снайпера Топ-2 и теста Ракета за 24ч", trading_facts)
    clean_trade_v = (trading_verdict or "Идёт накопление 5-дневной статистики в режиме заморозки кода.").replace("**", "").strip()

    msg_block_1 = (
        f"📈 <b>БЛОК 1/3: ТОРГОВЫЙ КОМПЛЕКС PPA_BOT И СНАЙПЕР</b>\n\n"
        f"🖥 <b>Пульс боевого авто-деска:</b>\n<i>{html.escape(ppa_ctx)}</i>\n\n"
        f"🎯 <b>Точность теневых сигналов (7–10/10 за 24ч):</b>\n<i>{html.escape(shadow_ctx)}</i>\n\n"
        f"🚀 <b>Эксперимент «Ракета + Хвост Робота»:</b>\n<i>{html.escape(rocket_ctx)}</i>\n\n"
        f"{sniper_ctx}\n\n"
        f"{pipe_ctx}\n\n"
        f"🧮 <b>Вердикт Квант-Совета по рынку:</b>\n<i>{html.escape(clean_trade_v)}</i>"
    )
    send_tg_menu(msg_block_1, chat_id)
    time.sleep(1.5)

    stats_block = get_db_stats_text()
    lessons_ctx = get_recent_lessons(limit=4)
    pains_ctx = collect_fresh_pains_digest(limit=7)
    biz_facts = (
        f"СТАТИСТИКА БИРЖ И API:\n{stats_block}\n\n"
        f"СВЕЖИЕ БОЛИ И АКТИВЫ ИЗ БАЗЫ:\n{pains_ctx}\n\n"
        f"ПРОШЛЫЕ УРОКИ:\n{lessons_ctx}"
    )
    biz_verdict = sg.ask_ai(
        sg.FAST_WORKER_MODEL,
        "Ты — Операционный директор алготрейдинговой корпорации (принцип Ударного кулака: фокус 100% на боевых роботах Bybit, сборе рыночных данных и R&D микроструктуры). Дай 3 коротких, конкретных шага на сегодня без воды и без упоминания фриланс-бирж. До 110 слов.",
        biz_facts,
        max_tokens=3072,
    )
    clean_biz_v = (biz_verdict or "Проверяем входящие чаты по отобранным заявкам и упаковываем новые демо-кейсы.").replace("**", "").strip()
    save_ceo_lesson(clean_biz_v)

    msg_block_2 = (
        f"🏛️ <b>БЛОК 2/3: ШТАБ КОРПОРАЦИИ И УДАРНЫЙ КУЛАК (R&D)</b>\n\n"
        f"{stats_block}\n\n"
        f"🧬 <b>Накопленные уроки штаба:</b>\n<i>{html.escape(lessons_ctx)}</i>\n\n"
        f"💼 <b>План по биржам и демо-активам на сегодня:</b>\n<i>{html.escape(clean_biz_v)}</i>"
    )
    send_tg_menu(msg_block_2, chat_id)
    time.sleep(1.5)

    msg_block_3 = ih.build_daily_hunter_morning_block(limit=3)
    send_tg_menu(msg_block_3, chat_id)
def execute_director_brief(chat_id, directive_text):
    low_dir = str(directive_text or "").lower()
    is_trading_req = any(w in low_dir for w in (
        "трейдинг:", "ppa_bot", "paper_trades", "bybit", "ликвидац", "фандинг", "листинг",
        "снайпер", "альфа-робот", "скальп", "cscalp", "стакан", "кластер"
    ))

    if is_trading_req:
        send_tg_menu("👔 <b>Гендиректор:</b> Принял торговую задачу. Созываю Квант-Совет PPA_bot...", chat_id)
        ppa_ctx = pa.get_short_ppa_summary_for_ceo()
        sniper_ctx = get_sniper_summary(days=7)
        lessons_ctx = get_recent_lessons(limit=3)
        facts = (
            f"ЗАДАЧА ПО АЛГОТРЕЙДИНГУ:\n{trim_text(directive_text, 3000)}\n\n"
            f"УРОКИ САМООБУЧЕНИЯ:\n{lessons_ctx}\n\n"
            f"КРИПТО-ДЕСК PPA:\n{ppa_ctx}\n\n"
            f"СНАЙПЕР АЛЬФА-РОБОТОВ ТОП-2:\n{sniper_ctx}"
        )
        verdict = sg.run_council_debate(trim_text(directive_text, 1200), facts)
    else:
        send_tg_menu("🚀 <b>Гендиректор:</b> Принял продуктовую задачу. Созываю Совет Инди-хакеров и Продакт-менеджеров...", chat_id)
        pains_ctx = collect_fresh_pains_digest(limit=6)
        facts = (
            f"ЗАДАЧА И РАМКА ОТ РУКОВОДИТЕЛЯ:\n{trim_text(directive_text, 3200)}\n\n"
            f"СВЕЖИЕ БОЛИ И СПРОС ИЗ БАЗЫ БИРЖ:\n{pains_ctx}"
        )
        verdict = sg.run_council_debate(trim_text(directive_text, 1200), facts)

    if not verdict:
        verdict = sg.ask_ai(
            sg.FAST_WORKER_MODEL,
            "Ты — Продакт-директор и инди-хакер (Python + ИИ + Telegram). Ответь строго по задаче и рамке руководителя: без воды, без корпоративного скепсиса и без роли инвестора. Без звёздочек.",
            facts,
            max_tokens=3072,
        )
    clean_v = (verdict or "Задача принята в работу.").replace("**", "").strip()
    send_tg_menu(f"📋 <b>РЕЗОЛЮЦИЯ СОВЕТА ТЯЖЕЛОВЕСОВ</b>\n\n<i>{html.escape(clean_v)}</i>", chat_id)


def secretary_reply(client_text):
    bonuses = collect_fresh_pains_digest(limit=4)
    price_guide = get_market_price_guide()
    sys_prompt = (
        "Ты — коммерческий переговорщик студии автоматизации Алексея. Твоя цель — довести диалог до оплаты через Безопасную сделку на бирже. "
        "Напиши живой, уверенный ответ клиенту от первого лица (50-80 слов) без канцелярита и штампов. "
        "Ориентиры цен:\n" + price_guide + "\n"
        "Предложи в течение рабочего дня показать бесплатный тестовый пример на данных заказчика до оплаты. Наши готовые активы:\n" + trim_text(bonuses, 450)
    )
    ans = sg.ask_ai(sg.FAST_WORKER_MODEL, sys_prompt, f"Входящее сообщение:\n{trim_text(client_text, 1200)}", max_tokens=3072, temperature=0.45)
    return (ans or "Здравствуйте! Задача понятна. Оформляем через безопасную сделку на бирже, а до оплаты я в течение дня покажу бесплатный тестовый пример на ваших данных.").replace("**", "").strip()


def background_scheduler():
    last_shadow_audit_date = ""
    last_rnd_pipe_date = ""
    last_brief_date = ""
    last_radar_ts = 0.0
    last_ppa_alert_ts = 0.0

    while True:
        now = datetime.now()
        today_str = now.strftime("%Y-%m-%d")

        if now.hour == 7 and now.minute >= 35 and last_shadow_audit_date != today_str:
            last_shadow_audit_date = today_str
            print("🎯 [07:35] Запускаю утреннюю сверку теневых сигналов PPA (>=7/10)...")
            try:
                sa.audit_shadow_signals()
            except Exception as e:
                print(f"⚠️ Сбой ревизора теневых сигналов: {e}")

        if now.hour == 7 and now.minute >= 45 and last_rnd_pipe_date != today_str:
            last_rnd_pipe_date = today_str
            print("🧪 [07:45] Запускаю ежедневный цикл R&D-конвейера (7-дневные тесты формул)...")
            try:
                rpipe.run_autonomous_rnd_pipeline()
            except Exception as e:
                print(f"⚠️ Сбой R&D-конвейера: {e}")

        if now.hour == DAILY_BRIEF_HOUR and now.minute >= 5 and last_brief_date != today_str:
            last_brief_date = today_str
            try:
                if now.weekday() == 0:
                    run_weekly_monday_council_report()
                else:
                    run_daily_council_session(full_intel=True)
            except Exception as e:
                print(f"⚠️ Сбой утреннего цикла CEO: {e}")

        if today_str in ('2027-04-30', '2027-12-04') and now.hour == 10 and now.minute == 0 and last_brief_date != f'CAPSULE_{today_str}':
            last_brief_date = f'CAPSULE_{today_str}'
            milestone = 'ВЕСНА 2027 (Баня на даче + Депозит $3,000-$4,000 + Copy Trading)' if today_str == '2027-04-30' else 'ГОДОВОЙ РУБЕЖ 2027 (Новая машина без кредитов + Итоги года)'
            send_tg_menu(f'⏳ <b>КАПСУЛА ВРЕМЕНИ 2027 — {today_str}!</b>\n🎯 Цель по Уставу от 04.12.2026: <b>{milestone}</b>\n\n{pa.build_ppa_audit_report(with_ai_comment=False)}')

        if time.time() - last_radar_ts >= RADAR_INTERVAL_MIN * 60:
            last_radar_ts = time.time()
            print(f"🔎 [{now.strftime('%H:%M:%S')}] Плановый запуск Агента-1 (биржи) и проверка пульса PPA...")
            try:
                pass  # freelance radar disabled
            except Exception as e:
                print(f"⚠️ Сбой планового сканера: {e}")

            try:
                healthy, _, issues = pa.check_ppa_heartbeat()
                if not healthy and (time.time() - last_ppa_alert_ts > 7200):
                    last_ppa_alert_ts = time.time()
                    send_tg_menu(
                        f"🚨 <b>ТРЕВОГА СТОРОЖА PPA-БОТА!</b>\n"
                        f"Обнаружена остановка процесса: <code>{html.escape('; '.join(issues))}</code>"
                    )
            except Exception as e:
                print(f"⚠️ Ошибка проверки пульса PPA: {e}")

        time.sleep(15)

def send_inline_card(text, chat_id=None, edit_msg_id=None):
    token, cfg_chat, _ = sg.load_keys()
    target_chat = chat_id or cfg_chat
    if not token or not target_chat:
        return False
    proxies = {"http": SOCKS_PROXY, "https": SOCKS_PROXY}
    safe_txt = trim_text(text, 3950)
    if edit_msg_id:
        url = TG_API_BASE + token + SLASH + "editMessageText"
        payload = {"chat_id": target_chat, "message_id": edit_msg_id, "text": safe_txt, "parse_mode": "HTML", "disable_web_page_preview": True, "reply_markup": INLINE_HUB}
        try:
            r = requests.post(url, json=payload, proxies=proxies, timeout=15)
            if r.status_code == 200:
                return True
        except Exception:
            pass
    url = TG_API_BASE + token + SLASH + "sendMessage"
    payload = {"chat_id": target_chat, "text": safe_txt, "parse_mode": "HTML", "disable_web_page_preview": True, "reply_markup": INLINE_HUB}
    try:
        r = requests.post(url, json=payload, proxies=proxies, timeout=15)
        return r.status_code == 200
    except Exception:
        return False


def build_hub_card(tab="hub_main"):
    now_s = datetime.now().strftime("%d.%m %H:%M")
    if tab == "hub_pulse":
        return mp.build_market_pulse_card()
    if tab == "hub_ppa":
        try:
            rep = pa.build_ppa_audit_report(with_ai_comment=False)
        except Exception as e:
            rep = f"⚠️ Ошибка аудита: {html.escape(str(e))}"
        return f"💰 <b>СВОДКА ТОРГОВОЙ ФЕРМЫ ({now_s} ЕКБ)</b>\n\n{trim_text(rep, 3400)}"
    if tab == "hub_rnd":
        try:
            p_txt = rpipe.get_pipeline_status_text()
        except Exception as e:
            p_txt = f"⚠️ Ошибка R&D: {html.escape(str(e))}"
        return f"🧪 <b>R&amp;D КОНВЕЙЕР (SHADOW_7D + QUEUED) [{now_s}]</b>\n\n{trim_text(p_txt, 3400)}"
    if tab == "hub_vault":
        try:
            v_txt = ih.get_vault_summary_text(limit=4)
        except Exception as e:
            v_txt = f"⚠️ Ошибка Сейфа: {html.escape(str(e))}"
        return f"💎 <b>ЗОЛОТОЙ СЕЙФ (СОВЕТ 10 ПРИЗМ V2.0) [{now_s}]</b>\n\n{trim_text(v_txt, 3400)}"
    try:
        healthy, cnt, issues = pa.check_ppa_heartbeat()
        pulse = f"🟢 Все процессы живы ({cnt})" if healthy else f"🔴 Сбой: {', '.join(issues)}"
    except Exception:
        pulse = "🟡 Пульс проверяется"
    return (
        f"🏛️ <b>ПУЛЬТ КОРПОРАЦИИ SUPER-CEO V3.0</b> ({now_s} ЕКБ)\n\n"
        f"• <b>Пульс фермы:</b> {html.escape(pulse)}\n"
        f"• <b>Совет 10 Призм V2.0:</b> 7 Инженеров + 3 Скептика (порог 8.2)\n"
        f"• <b>R&amp;D-песочница:</b> подключена к реальным сигналам ppa_trades.db\n"
        f"• <b>Медиа-Студия:</b> Фото (OCR) | Голос (STT) | Картинки (gpt-image-2.6)\n\n"
        f"<i>Нажимай кнопки ниже — карточка обновляется на месте без спама:</i>"
    )

def handle_user_command(chat_id, text, is_investor=True):
    cmd = (text or "").strip()
    low_cmd = cmd.lower()
    secretary_prefixes = ("клиент:", "ответ:", "заказчик:")

    try:
        if cmd in ("/start", "/menu", "🏛️ Пульт Штаба"):
            send_tg_menu("🏛️ <b>Нижняя панель закреплена.</b> Карточка управления ниже:", chat_id)
            send_inline_card(build_hub_card("hub_main"), chat_id)
            return
        elif cmd == "📊 Пульс 12 ботов":
            send_inline_card(build_hub_card("hub_ppa"), chat_id)
            return
        elif cmd == "🧪 R&D и Сейф":
            send_inline_card(build_hub_card("hub_rnd"), chat_id)
            return
        elif cmd == "🎨 Медиа-Студия":
            send_tg_menu(
                "🎨 <b>МЕДИА-СТУДИЯ SUPER-CEO АКТИВНА:</b>\n\n"
                "1. <b>Фото -> Текст (OCR):</b> просто отправь любую фотку (чек, документ, график, чертёж) — я вытащу текст и сделаю разбор.\n"
                "2. <b>Голос -> Текст:</b> наговори голосовое сообщение — расшифрую и выполню как команду.\n"
                "3. <b>Генерация картинок:</b> напиши <code>нарисуй ...</code> или <code>/img ...</code> (модель gpt-image-2.6-flare).",
                chat_id,
            )
            return
        elif low_cmd.startswith("/img ") or low_cmd.startswith("нарисуй "):
            p_img = re.sub(r"^(?:/img|нарисуй)\s+", "", cmd, flags=re.I).strip()
            send_tg_menu(f"🎨 Генерирую изображение (gpt-image-2.6-flare): <i>{html.escape(p_img[:120])}</i>...", chat_id)
            ok, info = ms.generate_and_send_image(chat_id, p_img)
            if not ok:
                send_tg_menu(info, chat_id)
            return
        if False:
            send_tg_menu(
                "🏛️ <b>Цифровая Корпорация AI-CEO V2.5 на связи!</b>\n\n"
                "• <b>Утренний отчёт (08:05):</b> разделён на 3 подробных блока (PPA_bot + Биржи/API + Инди-Хантер).\n"
                "• <b>Автономный Инди-Хантер 24/7:</b> тихо бурит архивы 2024–2026 и оценивает идеи через Совет 10 Призм.\n"
                "• <b>Каждый Понедельник в 08:05:</b> расширенный Стратегический Отчёт Совета по итогам 7 дней.",
                chat_id,
            )
        elif cmd == "📊 Статус и статистика":
            send_tg_menu(get_db_stats_text(), chat_id)
        elif cmd == "📈 Аудит PPA-бота":
            send_tg_menu("🔍 Снимаю телеметрию PPA + теневые сигналы + тест Ракета + Снайпер Топ-2...", chat_id)
            try:
                rep = pa.build_ppa_audit_report(with_ai_comment=True)
            except Exception as e:
                rep = f"⚠️ Ошибка основного аудита PPA: {html.escape(str(e))}"
            try:
                sh_rep = html.escape(sa.get_morning_summary(hours=24))
            except Exception as e:
                sh_rep = f"⚠️ Ошибка теневых сигналов: {html.escape(str(e))}"
            send_tg_menu(f"{rep}\n\n{sh_rep}", chat_id)

            try:
                rk_rep = html.escape(rps.get_rocket_shadow_summary(days=7))
            except Exception as e:
                rk_rep = f"⚠️ Ошибка теста Ракета: {html.escape(str(e))}"
            try:
                sn_rep = get_sniper_summary(days=7)
            except Exception as e:
                sn_rep = f"⚠️ Ошибка Снайпера Топ-2: {html.escape(str(e))}"
            send_tg_menu(f"{rk_rep}\n\n{sn_rep}", chat_id)
        elif cmd == "🔎 Скан бирж сейчас":
            send_tg_menu("🔎 Запускаю внеочередной поиск заказов (Kwork, FL, Авито, Профи.ру)...", chat_id)
            fr.run_radar(max_alerts=3)
            send_tg_menu("✅ Поиск завершён.", chat_id)
        elif cmd == "🔬 R&D Разведка":
            send_tg_menu("🔬 Обновляю R&amp;D-конвейер (7-дневные тесты + Delta-скан)...", chat_id)
            rnd.run_rnd_scan(mode="delta")
            rpipe.run_autonomous_rnd_pipeline()
            pipe_txt = rpipe.get_pipeline_status_text()
            top_txt = html.escape(rnd.get_rnd_morning_report(limit=3))
            send_tg_menu(f"{pipe_txt}\n\n<i>{top_txt}</i>", chat_id)
        elif cmd == "💡 Золотой сейф идей":
            send_tg_menu(ih.get_vault_summary_text(limit=3), chat_id)
        elif cmd == "🕵️ Разведка и тренды":
            cr.run_competitor_intel()
            mr.run_market_radar()
            send_tg_menu("✅ Контр-разведка бирж и радар болей обновлены!", chat_id)
        elif cmd == "🧠 Совет Тяжеловесов":
            run_daily_council_session(chat_id=chat_id, full_intel=False)
        elif not is_investor or any(low_cmd.startswith(p) for p in secretary_prefixes):
            clean_client_msg = re.sub(r'^(?:клиент|ответ|заказчик)\s*:\s*', '', cmd, flags=re.IGNORECASE)
            draft_reply = secretary_reply(clean_client_msg)
            send_tg_menu(f"✍️ <b>Черновик ответа клиенту:</b>\n\n{html.escape(draft_reply)}", chat_id)
        else:
            execute_director_brief(chat_id, cmd)
    except Exception as e:
        print(f"   [CMD ERR {cmd}]: {e}")
        send_tg_menu(f"⚠️ Сбой при выполнении команды <b>{html.escape(cmd)}</b>:\n<code>{html.escape(str(e))}</code>", chat_id)


def start_ceo_bot():
    token, admin_chat_id, _ = sg.load_keys()
    if not token or not admin_chat_id:
        print("❌ Ошибка: не найдены ключи Telegram в keys.txt")
        return

    threading.Thread(target=background_scheduler, daemon=True).start()

    send_tg_menu(
        "🚀 <b>ГЕНЕРАЛЬНЫЙ ДИРЕКТОР V2.5 НА СМЕНЕ!</b>\n"
        "• Утренний доклад переведён в формат <b>3 подробных блоков</b> (PPA_bot + Корпорация/API + Инди-Хантер).\n"
        "• Быстрый движок переключён на <b>Qwen 3.7 Flash</b>, Квант-Совет работает на <b>DeepSeek V4 Flash + GPT-6.2 Sol</b>.",
        admin_chat_id,
    )

    proxies = {"http": SOCKS_PROXY, "https": SOCKS_PROXY}
    offset = 0
    print("🤖 Пульт управления AI-CEO V2.5 активен.")

    while True:
        try:
            url = TG_API_BASE + token + SLASH + "getUpdates"
            r = requests.get(url, params={"timeout": 25, "offset": offset}, proxies=proxies, timeout=35)
            if r.status_code == 200:
                for upd in r.json().get("result", []):
                    offset = upd.get("update_id", 0) + 1
                    cb = upd.get("callback_query")
                    if cb:
                        cb_id = cb.get("id")
                        cb_data = cb.get("data") or ""
                        cb_msg = cb.get("message") or {}
                        cb_chat = str((cb_msg.get("chat") or {}).get("id") or "")
                        cb_mid = cb_msg.get("message_id")
                        try:
                            requests.post(TG_API_BASE + token + SLASH + "answerCallbackQuery", json={"callback_query_id": cb_id}, proxies=proxies, timeout=8)
                        except Exception:
                            pass
                        if cb_chat == str(admin_chat_id):
                            if cb_data == "hub_council":
                                threading.Thread(target=run_daily_council_session, args=(cb_chat, False), daemon=True).start()
                            else:
                                threading.Thread(target=lambda: send_inline_card(build_hub_card(cb_data), cb_chat, None if cb_data == "hub_pulse" else cb_mid), daemon=True).start()
                        continue
                    msg_obj = upd.get("message") or {}
                    incoming_chat = str((msg_obj.get("chat") or {}).get("id") or "")
                    if not incoming_chat or incoming_chat != str(admin_chat_id):
                        continue
                    if msg_obj.get("photo"):
                        photos = msg_obj["photo"]; fid = photos[-2 if len(photos) >= 2 else -1]["file_id"]
                        cap = msg_obj.get("caption") or ""
                        def _do_photo(c=incoming_chat, f=fid, cp=cap):
                            send_tg_menu("👁️ Распознаю изображение (Vision OCR)...", c)
                            ans = ms.analyze_photo(f, cp)
                            send_tg_menu(f"👁️ <b>Результат Vision / OCR:</b>\n\n{html.escape(ans)}", c)
                        threading.Thread(target=_do_photo, daemon=True).start()
                        continue
                    if msg_obj.get("voice"):
                        vfid = msg_obj["voice"]["file_id"]
                        def _do_voice(c=incoming_chat, vf=vfid):
                            v_txt = ms.transcribe_voice(vf)
                            if not v_txt:
                                send_tg_menu("⚠️ Не удалось расшифровать голосовое.", c)
                                return
                            send_tg_menu(f"🎙️ <b>Распознано:</b> <i>{html.escape(v_txt)}</i>", c)
                            handle_user_command(c, v_txt, True)
                        threading.Thread(target=_do_voice, daemon=True).start()
                        continue
                    txt = msg_obj.get("text") or ""
                    if txt:
                        threading.Thread(target=handle_user_command, args=(incoming_chat, txt, True), daemon=True).start()
        except Exception:
            time.sleep(3)


if __name__ == "__main__":
    start_ceo_bot()
