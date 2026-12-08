import os
import time
import sqlite3
from datetime import datetime, timezone, timedelta

PPA_DB_PATH = r"C:\Users\Алексей\Desktop\PPA_bot\ppa_memory.db"
TZ_CHELYABINSK = timezone(timedelta(hours=5))


def _get_alpha_sniper_block(cur, days: int) -> str:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='evening_sniper_trades'")
    if not cur.fetchone():
        return f"🎯 <b>СНАЙПЕР АЛЬФА-РОБОТОВ (за {days} дн.):</b> таблица ещё не создана."

    cutoff = (datetime.now(TZ_CHELYABINSK) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    rows = cur.execute(
        """
        SELECT symbol, side, pnl_pct, pnl_usd, exit_reason, entry_time
        FROM evening_sniper_trades
        WHERE entry_time >= ?
        ORDER BY id ASC
        """,
        (cutoff,),
    ).fetchall()

    if not rows:
        return f"🎯 <b>СНАЙПЕР АЛЬФА-РОБОТОВ (за {days} дн. | $100 × 2):</b> выловлено <b>0</b> входов."

    total_trades = len(rows)
    longs = [r for r in rows if r[1] == "LONG"]
    shorts = [r for r in rows if r[1] == "SHORT"]
    wins = sum(1 for r in rows if (r[3] or 0) > 0)
    winrate = (wins / total_trades) * 100.0
    total_pct = sum((r[2] or 0) for r in rows)
    total_usd = sum((r[3] or 0) for r in rows)

    best_trade = max(rows, key=lambda r: (r[3] or 0))
    worst_trade = min(rows, key=lambda r: (r[3] or 0))

    return (
        f"🎯 <b>СНАЙПЕР АЛЬФА-РОБОТОВ В ТОП-2 (за {days} дн. | база $100 × 2):</b>\n"
        f"• Частота входов: <b>{total_trades}</b> (LONG: {len(longs)} | SHORT: {len(shorts)})\n"
        f"• Винрейт: <b>{winrate:.1f}%</b> | Чистый итог (3x + комиссия): <b>{total_pct:+.2f}% ({total_usd:+.2f}$)</b>\n"
        f"• Лучший хвост: <b>{best_trade[0]} [{best_trade[1]}]</b> ({best_trade[2]:+.2f}% / {best_trade[3]:+.2f}$)\n"
        f"• Худший выход: <b>{worst_trade[0]} [{worst_trade[1]}]</b> ({worst_trade[2]:+.2f}% / {worst_trade[3]:+.2f}$)"
    )


def _get_emergency_short_block(cur, days: int) -> str:
    cutoff_ts = time.time() - days * 86400
    rows = cur.execute(
        """
        SELECT symbol, outcome_status, pnl_pct, max_gain_pct, signal_source
        FROM paper_trades
        WHERE created_ts >= ?
          AND (short_alerted = 1 OR LOWER(COALESCE(signal_source, '')) LIKE '%short%')
        """,
        (cutoff_ts,),
    ).fetchall()

    targets_cnt = 0
    try:
        targets_cnt = cur.execute("SELECT COUNT(*) FROM sniper_targets WHERE added_ts >= ?", (cutoff_ts,)).fetchone()[0]
    except Exception:
        pass

    if not rows:
        return f"🩸 <b>ЭКСТРЕННЫЙ SHORT (за {days} дн.):</b> сигналов <b>0</b> (целей на волне: {targets_cnt})."

    total = len(rows)
    closed = [r for r in rows if r[1] and r[1] not in ("OPEN", "PENDING")]
    wins = sum(1 for r in closed if (r[2] or 0) > 0 or "TP" in str(r[1]).upper())
    losses = sum(1 for r in closed if (r[2] or 0) < 0 or "SL" in str(r[1]).upper())
    open_cnt = total - len(closed)
    avg_pnl = (sum((r[2] or 0) for r in closed) / len(closed)) if closed else 0.0
    wr = (wins / len(closed) * 100.0) if closed else 0.0

    return (
        f"🩸 <b>ЭКСТРЕННЫЙ SHORT (за {days} дн.):</b>\n"
        f"• Частота сигналов: <b>{total} шт.</b> (целей на волне: {targets_cnt} | в игре: {open_cnt})\n"
        f"• Отработка закрытых ({len(closed)} шт.): ✅ <b>{wins}</b> | ❌ <b>{losses}</b> (WR: <b>{wr:.1f}%</b> | ср. PnL: <b>{avg_pnl:+.2f}%</b>)"
    )


def _get_black_swan_block(cur, days: int) -> str:
    cutoff_ts = time.time() - days * 86400
    rows = cur.execute(
        """
        SELECT symbol, drop_pct, buys_pct, confirmed_disaster
        FROM black_swan_events
        WHERE created_ts >= ?
        ORDER BY id DESC
        """,
        (cutoff_ts,),
    ).fetchall()

    if not rows:
        return f"🦢 <b>ЧЁРНЫЙ ЛЕБЕДЬ (за {days} дн.):</b> тревог <b>0</b> (рынок без аномальных проливов)."

    total = len(rows)
    confirmed = sum(1 for r in rows if int(r[3] or 0) == 1)
    avg_drop = sum(abs(float(r[1] or 0)) for r in rows) / total
    max_row = max(rows, key=lambda r: abs(float(r[1] or 0)))

    return (
        f"🦢 <b>ЧЁРНЫЙ ЛЕБЕДЬ (за {days} дн.):</b>\n"
        f"• Частота срабатываний: <b>{total} раз</b> (подтверждено новостью/катастрофой: <b>{confirmed}</b>)\n"
        f"• Средний пролив: <b>-{avg_drop:.2f}%</b> | Макс. удар: <b>{max_row[0]} (-{abs(float(max_row[1] or 0)):.2f}%)</b>"
    )


def get_sniper_summary(days: int = 7) -> str:
    if not os.path.exists(PPA_DB_PATH):
        return "🎯 <b>СНАЙПЕР И СПЕЦ-РЕЖИМЫ PPA:</b> база данных пока не найдена."

    conn = sqlite3.connect(PPA_DB_PATH)
    cur = conn.cursor()
    try:
        alpha_txt = _get_alpha_sniper_block(cur, days)
        short_txt = _get_emergency_short_block(cur, days)
        swan_txt = _get_black_swan_block(cur, days)
    finally:
        conn.close()

    return f"{alpha_txt}\n\n{short_txt}\n\n{swan_txt}"


if __name__ == "__main__":
    print(get_sniper_summary(days=7))
