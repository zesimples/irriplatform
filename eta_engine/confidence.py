from __future__ import annotations

from models.confidence import confidence_score as legacy_confidence_score


def clip01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def signal_agreement_score(etf: float, proxy_etf: float | None) -> float:
    if proxy_etf is None:
        return 0.6
    return clip01(1.0 - abs(float(etf) - float(proxy_etf)) / 1.2)


def hybrid_raw_confidence(
    *,
    days_since_clear_thermal: int,
    valid_frac: float,
    anchor_spread_c: float | None,
    interp_distance_days: int,
    signal_agreement: float,
    weather_ok: bool,
) -> float:
    return legacy_confidence_score(
        days_since_clear_thermal=days_since_clear_thermal,
        valid_frac=valid_frac,
        anchor_spread_c=anchor_spread_c,
        interp_distance_days=interp_distance_days,
        signal_agreement=signal_agreement,
        weather_ok=weather_ok,
    )
