from __future__ import annotations

from dataclasses import dataclass

from core.crop_profiles import crop_profile_dict, get_eta_thresholds


@dataclass(frozen=True)
class WaterBalanceStep:
    dr_mm: float
    peff_mm: float
    ieff_mm: float
    deep_perc_mm: float
    depletion_frac: float
    stress_level: str
    explanation: str


@dataclass(frozen=True)
class RecommendationDecision:
    recommended_mm: float
    priority: str
    reason: str
    strategy_code: str
    trigger: str
    target_refill_fraction: float
    target_depletion_mm: float
    gross_depth_mm: float
    net_depth_mm: float
    explanation: str


def crop_params(crop_type: str) -> dict[str, float]:
    return crop_profile_dict(crop_type)


def soil_awc_mm_per_m(soil_type: str) -> float:
    s = (soil_type or 'loam').lower()
    if s == 'sand':
        return 80.0
    if s == 'clay':
        return 200.0
    return 140.0


def compute_taw_raw(crop_type: str, soil_type: str) -> tuple[float, float, dict[str, float]]:
    cp = crop_params(crop_type)
    taw = soil_awc_mm_per_m(soil_type) * cp['zr']
    raw = cp['p'] * taw
    return taw, raw, cp


def _classify_stress(depletion_frac: float, warning_frac: float, severe_frac: float) -> str:
    if depletion_frac >= 0.95:
        return 'critical'
    if depletion_frac >= severe_frac:
        return 'severe'
    if depletion_frac >= warning_frac:
        return 'warning'
    if depletion_frac >= 0.30:
        return 'mild'
    return 'normal'


def update_dr_with_explanation(
    prev_dr: float,
    eta_mm: float,
    rain_mm: float,
    irrigation_mm: float,
    taw_mm: float,
) -> WaterBalanceStep:
    thresholds = get_eta_thresholds()

    prev = max(0.0, float(prev_dr))
    eta = max(0.0, float(eta_mm))
    rain = max(0.0, float(rain_mm))
    irrigation = max(0.0, float(irrigation_mm))
    taw = max(0.0, float(taw_mm))

    peff = rain * thresholds.peff_fraction
    ieff = irrigation

    dr_raw = prev + eta - peff - ieff
    deep_perc = max(0.0, -dr_raw)

    dr = max(0.0, min(taw, dr_raw))
    depletion_frac = (dr / taw) if taw > 0 else 1.0
    stress = _classify_stress(depletion_frac, thresholds.stress_warning_fraction, thresholds.stress_severe_fraction)

    explanation = (
        f"Dr_t = clamp(Dr_t-1 + ETa - Peff - Ieff) => "
        f"{prev:.2f} + {eta:.2f} - {peff:.2f} - {ieff:.2f} = {dr_raw:.2f}; "
        f"clamped={dr:.2f}; deep_perc={deep_perc:.2f}"
    )

    return WaterBalanceStep(
        dr_mm=dr,
        peff_mm=peff,
        ieff_mm=ieff,
        deep_perc_mm=deep_perc,
        depletion_frac=depletion_frac,
        stress_level=stress,
        explanation=explanation,
    )


def update_dr(prev_dr: float, eta_mm: float, rain_mm: float, irrigation_mm: float, taw_mm: float) -> tuple[float, float, float, str]:
    step = update_dr_with_explanation(prev_dr, eta_mm, rain_mm, irrigation_mm, taw_mm)
    return step.dr_mm, step.peff_mm, step.ieff_mm, step.stress_level


def _strategy_for_crop(
    crop_type: str | None,
    target_refill: float,
    depletion_frac: float,
    severe_frac: float,
) -> tuple[str, float]:
    c = (crop_type or 'olive').strip().lower()
    target = float(target_refill)

    if c == 'maize':
        strategy = 'aggressive_full_refill'
        target = max(target, 0.92)
    elif c == 'almond':
        strategy = 'balanced_refill'
        target = max(0.82, min(0.92, target))
    else:
        strategy = 'deficit_friendly_refill'
        target = min(max(target, 0.65), 0.82)

    if depletion_frac >= severe_frac:
        strategy = 'stress_recovery_refill'
        target = min(0.96, max(target, 0.90))

    return strategy, max(0.55, min(0.98, target))


def recommend_irrigation_with_explanation(
    dr_mm: float,
    taw_mm: float,
    raw_mm: float,
    irrigation_eff: float,
    target_refill: float,
    crop_type: str | None = None,
) -> RecommendationDecision:
    thresholds = get_eta_thresholds()

    dr = max(0.0, float(dr_mm))
    taw = max(0.0, float(taw_mm))
    raw = max(0.0, float(raw_mm))
    depletion_frac = (dr / taw) if taw > 0 else 1.0

    if dr <= raw:
        reason = 'Depletion below RAW threshold.'
        return RecommendationDecision(
            recommended_mm=0.0,
            priority='low',
            reason=reason,
            strategy_code='hold_below_raw',
            trigger='below_raw',
            target_refill_fraction=float(target_refill),
            target_depletion_mm=max(0.0, taw * (1.0 - float(target_refill))),
            gross_depth_mm=0.0,
            net_depth_mm=0.0,
            explanation='No refill needed: Dr <= RAW.',
        )

    strategy, target_refill_adj = _strategy_for_crop(
        crop_type=crop_type,
        target_refill=target_refill,
        depletion_frac=depletion_frac,
        severe_frac=thresholds.stress_severe_fraction,
    )

    target_depletion_mm = max(0.0, taw * (1.0 - target_refill_adj))
    net = max(0.0, dr - target_depletion_mm)
    gross = net / max(thresholds.irrigation_efficiency_floor, float(irrigation_eff))
    gross_capped = min(gross, thresholds.max_recommendation_mm)

    if depletion_frac >= thresholds.stress_severe_fraction:
        priority = 'high'
        trigger = 'severe_depletion'
    else:
        priority = 'medium'
        trigger = 'above_raw'

    reason = (
        f"{strategy}: Dr {dr:.1f}mm > RAW {raw:.1f}mm; "
        f"target refill {target_refill_adj:.0%}, recommend {gross_capped:.1f}mm"
    )
    explanation = (
        f"strategy={strategy}; trigger={trigger}; target_depletion_mm={target_depletion_mm:.2f}; "
        f"net_depth_mm={net:.2f}; gross_depth_mm={gross:.2f}; cap_mm={thresholds.max_recommendation_mm:.2f}"
    )

    return RecommendationDecision(
        recommended_mm=gross_capped,
        priority=priority,
        reason=reason,
        strategy_code=strategy,
        trigger=trigger,
        target_refill_fraction=target_refill_adj,
        target_depletion_mm=target_depletion_mm,
        gross_depth_mm=gross,
        net_depth_mm=net,
        explanation=explanation,
    )


def recommend_irrigation(
    dr_mm: float,
    taw_mm: float,
    raw_mm: float,
    irrigation_eff: float,
    target_refill: float,
    crop_type: str | None = None,
) -> tuple[float, str, str]:
    rec = recommend_irrigation_with_explanation(
        dr_mm=dr_mm,
        taw_mm=taw_mm,
        raw_mm=raw_mm,
        irrigation_eff=irrigation_eff,
        target_refill=target_refill,
        crop_type=crop_type,
    )
    return rec.recommended_mm, rec.priority, rec.reason
