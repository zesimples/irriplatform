def _clip01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def confidence_score(
    days_since_clear_thermal: int,
    valid_frac: float | None,
    anchor_spread_c: float | None,
    interp_distance_days: int,
    signal_agreement: float,
    weather_ok: bool,
) -> float:
    s_thermal_recency = _clip01(2.718281828 ** (-(max(0, days_since_clear_thermal) / 7.0)))
    s_valid = _clip01((valid_frac or 0.0) / 0.8)

    if anchor_spread_c is None:
        s_anchor = 0.5
    else:
        # 6C minimum useful spread, 14C excellent
        s_anchor = _clip01((anchor_spread_c - 6.0) / (14.0 - 6.0))

    if interp_distance_days <= 0:
        s_interp = 1.0
    elif interp_distance_days >= 20:
        s_interp = 0.2
    else:
        s_interp = 1.0 - (interp_distance_days / 25.0)

    s_agree = _clip01(signal_agreement)
    s_weather = 1.0 if weather_ok else 0.4

    score = 100.0 * (
        0.30 * s_thermal_recency
        + 0.20 * s_valid
        + 0.15 * s_anchor
        + 0.15 * s_interp
        + 0.10 * s_agree
        + 0.10 * s_weather
    )
    return round(max(0.0, min(100.0, score)), 2)
