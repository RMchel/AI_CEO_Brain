import os
import sqlite3
import requests
from datetime import datetime

SLASH = chr(47)
FNG_URL = "https:" + SLASH + SLASH + "api.alternative.me" + SLASH + "fng" + SLASH
BYTICK_URL = "https:" + SLASH + SLASH + "https://bytick.com" + SLASH + "v5" + SLASH + "market" + SLASH + "tickers"
SOCKS = {"http": "socks5h:" + SLASH + SLASH + "127.0.0.1:10808", "https": "socks5h:" + SLASH + SLASH + "127.0.0.1:10808"}


def get_fear_and_greed():
    try:
        r = requests.get(FNG_URL, params={"limit": 2}, proxies=SOCKS, timeout=5).json()
        data = r.get("data") or []
        now_v = int(data[0]["value"])
        now_cls = data[0]["value_classification"]
        prev_v = int(data[1]["value"]) if len(data) > 1 else now_v
        diff = now_v - prev_v
        sign = "+" if diff > 0 else ""
        return f"<b>{now_v}/100</b> ({now_cls}, {sign}{diff} за сутки)"
    except Exception:
        return "н/д"


def _read_ppa_http_proxy():
    cfg_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "PPA_bot", "config.py")
    if os.path.exists(cfg_p):
        with open(cfg_p, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.strip().startswith("JP_PROXY_URL"):
                    ns = {}
                    exec(line.strip(), {"__builtins__": {"chr": chr}}, ns)
                    u = ns.get("JP_PROXY_URL")
                    if u:
                        return {"http": u, "https": u}
    return SOCKS


def get_bybit_pulse():
    try:
        prx = _read_ppa_http_proxy()
        bybit_u = "https:" + SLASH + SLASH + "https://bybit.com" + SLASH + "v5" + SLASH + "market" + SLASH + "tickers"
        resp = requests.get(bybit_u, params={"category": "linear"}, proxies=prx, timeout=6)
        if resp.status_code == 200 and "BTCUSDT" in resp.text:
            items = [x for x in (resp.json().get("result") or {}).get("list") or [] if x.get("symbol", "").endswith("USDT")]
            btc = next((x for x in items if x["symbol"] == "BTCUSDT"), None)
            btc_str = "н/д"
            if btc:
                p = float(btc.get("lastPrice") or 0)
                chg = float(btc.get("price24hPcnt") or 0) * 100
                hi, lo = float(btc.get("highPrice24h") or p), float(btc.get("lowPrice24h") or p)
                rng = ((hi - lo) / lo * 100) if lo > 0 else 0
                btc_str = f"<b>${p:,.0f}</b> ({chg:+.2f}%, размах {rng:.1f}%)"
            top_vol = sorted(items, key=lambda x: float(x.get("turnover24h") or 0), reverse=True)[:50]
            green = sum(1 for x in top_vol if float(x.get("price24hPcnt") or 0) > 0)
            tot_turn = sum(float(x.get("turnover24h") or 0) for x in top_vol) / 1e9
            avg_fund = sum(float(x.get("fundingRate") or 0) for x in top_vol) / max(1, len(top_vol)) * 100
            hot = sorted(top_vol, key=lambda x: abs(float(x.get("price24hPcnt") or 0)), reverse=True)[:3]
            hot_s = ", ".join(f"{x['symbol'].replace('USDT','')} ({float(x['price24hPcnt'])*100:+.1f}%)" for x in hot)
            return btc_str, f"{green}/50 в плюсе", f"${tot_turn:.1f} млрд", f"{avg_fund:+.4f}%", hot_s
    except Exception:
        pass
    return "н/д", "н/д", "н/д", "н/д", "н/д"


def get_ppa_activity():
    mem_db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "PPA_bot", "ppa_memory.db")
    if not os.path.exists(mem_db):
        return "база недоступна", ""
    try:
        conn = sqlite3.connect(mem_db, timeout=5)
        cur = conn.cursor()
        t_cnt = cur.execute("SELECT COUNT(*) FROM sniper_targets").fetchone()[0]
        last_ev = cur.execute("SELECT symbol, exit_time, pnl_usd FROM evening_sniper_trades ORDER BY id DESC LIMIT 1").fetchone()
        rad = cur.execute("SELECT bybit_price, kimchi_premium, coinbase_premium FROM external_radar_logs ORDER BY id DESC LIMIT 1").fetchone()
        conn.close()
        last_s = f"{last_ev[0]} ({last_ev[2]:+.2f}$ в {str(last_ev[1])[-8:]})" if last_ev else "нет сделок"
        rad_s = f"BTC(радар): ${rad[0]:,.0f} | Kimchi: {rad[1]:+.2f}% | Coinbase: {rad[2]:+.2f}%" if rad else ""
        return f"целей в прицеле: <b>{t_cnt}</b> | крайняя: {last_s}", rad_s
    except Exception:
        return "ошибка чтения БД", ""


def build_market_pulse_card():
    now_s = datetime.now().strftime("%d.%m %H:%M")
    fng = get_fear_and_greed()
    btc_s, breadth, turn_s, fund_s, hot_s = get_bybit_pulse()
    ppa_s, rad_s = get_ppa_activity()
    regime = "🔥 Горячий (есть топливо)" if ("млрд" in turn_s and float(turn_s.replace("$","").replace(" млрд","")) > 35) else "🌊 Умеренный / Выборочный"
    lines = [
        f"🌡️ <b>ПУЛЬС РЫНКА И ИНТЕНСИВНОСТЬ</b> ({now_s} ЕКБ)",
        "",
        f"• <b>Страх и Жадность:</b> {fng}",
        f"• <b>Поводырь BTC:</b> {btc_s}",
    ]
    if rad_s:
        lines.append(f"• <b>Премии (PPA Радар):</b> {rad_s}")
    lines.extend([
        f"• <b>Ширина Топ-50 Bybit:</b> {breadth} | Оборот: <b>{turn_s}</b>",
        f"• <b>Средний Funding:</b> <code>{fund_s}</code>",
        f"• <b>Режим потока:</b> {regime}",
        f"• <b>Топ движения (24ч):</b> {hot_s}",
        f"• <b>Радар PPA_bot:</b> {ppa_s}",
        "",
        "<i>Нажми «🔄 Обновить» или «🌡️ Пульс рынка» для свежего среза:</i>",
    ])
    return chr(10).join(lines)
