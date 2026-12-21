from dataclasses import dataclass


@dataclass(frozen=True)
class MarketSnapshot:
    btc_5m_pct: float
    btc_15m_pct: float
    btc_24h_pct: float
    green_coins_pct: float
    fear_greed_daily: int
    hurst_72h: float


def classify_market_regime(snap: MarketSnapshot) -> tuple[str, float]:
    """
    Separates hard intraday shock protection (5m/15m micro-momentum)
    from daily macro sentiment (converted into a position size multiplier).
    """
    if snap.btc_15m_pct <= -1.2 or (snap.btc_24h_pct <= -3.5 and snap.green_coins_pct < 20.0):
        return "0_OUT_OF_PHASE_SHOCK", 0.0

    if snap.btc_5m_pct > 0.05 and snap.btc_15m_pct > 0.05 and snap.hurst_72h >= 0.55:
        phase, mult = "3_POST_DUMP_ACCUM", 0.80
    elif snap.btc_24h_pct > 1.5 and snap.green_coins_pct >= 55.0:
        phase, mult = "2_TREND_EXPANSION", 1.00
    else:
        phase, mult = "1_CHOP_RANGE", 0.50

    if snap.fear_greed_daily <= 15:
        mult = round(mult * 0.75, 2)

    return phase, mult


if __name__ == "__main__":
    sample = MarketSnapshot(
        btc_5m_pct=0.14,
        btc_15m_pct=0.09,
        btc_24h_pct=-1.37,
        green_coins_pct=33.3,
        fear_greed_daily=14,
        hurst_72h=0.63,
    )
    phase, size_mult = classify_market_regime(sample)
    assert phase == "3_POST_DUMP_ACCUM", f"Unexpected phase: {phase}"
    assert size_mult == 0.60, f"Unexpected multiplier: {size_mult}"
    print(f"[PASS] {phase} | size_mult={size_mult}x")
