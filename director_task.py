import os
import html
import sanity_guard as sg
import ai_ceo as ceo
import ppa_auditor as pa

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PLAN_OUT_PATH = os.path.join(BASE_DIR, "last_director_plan.txt")


def read_multiline_brief():
    print("======================================================")
    print("📋 ПОСТАНОВКА ЗАДАЧИ ГЕНЕРАЛЬНОМУ ДИРЕКТОРУ (AI-CEO)")
    print("Вставьте текст брифа ниже.")
    print("Чтобы отправить, нажмите Enter дважды (пустая строка):")
    print("======================================================")
    lines = []
    empty_streak = 0
    while True:
        try:
            line = input()
        except EOFError:
            break
        if not line.strip():
            empty_streak += 1
            if empty_streak >= 1 and lines:
                break
        else:
            empty_streak = 0
            lines.append(line)
    return "\n".join(lines).strip()


def main():
    brief_text = read_multiline_brief()
    if not brief_text:
        print("⚠️ Пустой бриф. Отмена.")
        return

    print("\n🧠 Передаю бриф Генеральному директору и Совету Тяжеловесов...")
    pains_ctx = ceo.collect_fresh_pains_digest(limit=6)
    ppa_ctx = pa.get_short_ppa_summary_for_ceo()
    facts = (
        f"УТРЕННИЙ БРИФ АКЦИОНЕРА / CTO:\n{brief_text}\n\n"
        f"АКТУАЛЬНЫЙ БАНК БОЛЕЙ И КОЗЫРЕЙ:\n{pains_ctx}\n\n"
        f"СТАТУС КРИПТО-ДЕСКА PPA:\n{ppa_ctx}"
    )

    verdict = sg.run_council_debate("Исполнение утреннего брифа Акционера", facts)
    if not verdict:
        verdict = sg.ask_ai(
            "deepseek/deepseek-v4.1-flash",
            "Ты — Генеральный директор AI-CEO. Разбери бриф Акционера и выдай конкретный пошаговый план на сегодня без воды и звёздочек.",
            facts,
            max_tokens=1500,
        )
    if not verdict:
        verdict = sg.ask_ai(
            "openai/gpt-5-nano",
            "Ты — Генеральный директор AI-CEO. Выдай конкретный план на сегодня по брифу Акционера без звёздочек.",
            facts,
            max_tokens=1500,
        )

    clean_v = (verdict or "Бриф принят: фокус на текущих откликах бирж и быстрой сборке MVP.").replace("**", "").strip()
    with open(PLAN_OUT_PATH, "w", encoding="utf-8") as f:
        f.write(clean_v)

    msg = (
        f"📋 <b>ПЛАН ДНЯ ОТ ГЕНЕРАЛЬНОГО ДИРЕКТОРА (ПО БРИФУ CTO)</b>\n\n"
        f"<i>{html.escape(clean_v)}</i>"
    )
    ok = ceo.send_tg_menu(msg)
    print("\n✅ Готово! Резолюция сохранена в last_director_plan.txt.")
    print(f"📲 Отправка в Telegram: {'УСПЕШНО' if ok else 'ОШИБКА СЕТИ'}")
    print("\n--- ТЕКСТ РЕЗОЛЮЦИИ ---")
    print(clean_v)


if __name__ == "__main__":
    main()
