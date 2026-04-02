from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ETQcOutcome:
    uncertainty_penalty: float
    qa_status: str
    qa_flags: list[str]


def _clip(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def apply_uncertainty_penalty(raw_confidence_score: float, uncertainty_penalty: float) -> float:
    raw = _clip(raw_confidence_score, 0.0, 100.0)
    p = _clip(uncertainty_penalty, 0.0, 0.95)
    return round(raw * (1.0 - p), 2)


def evaluate_et_qc(
    *,
    source_mode: str,
    interp_distance_days: int,
    days_since_clear_thermal: int,
    valid_frac: float,
    anchor_spread_c: float | None,
    signal_agreement: float,
    weather_qa_flag: str | None,
    thermal_diag_flags: list[str] | None,
    has_thermal_reference: bool = True,
) -> ETQcOutcome:
    penalty = 0.0
    flags: list[str] = []

    src_penalty = {
        'thermal_anchor': 0.00,
        'thermal': 0.00,
        'thermal_anchor_low_spread': 0.12,
        'interp': min(0.26, max(0, interp_distance_days) * 0.02),
        'carry': 0.24,
        'proxy': 0.32,
        'default': 0.48,
    }.get(source_mode, 0.20)
    if src_penalty > 0:
        flags.append(f'qc:source:{source_mode}')
    penalty += src_penalty

    if has_thermal_reference:
        if valid_frac < 0.10:
            penalty += 0.28
            flags.append('qc:very_low_valid_fraction')
        elif valid_frac < 0.20:
            penalty += 0.20
            flags.append('qc:low_valid_fraction')
        elif valid_frac < 0.35:
            penalty += 0.10
            flags.append('qc:moderate_valid_fraction')

        if anchor_spread_c is None:
            penalty += 0.14
            flags.append('qc:missing_anchor_spread')
        elif anchor_spread_c < 4.0:
            penalty += 0.20
            flags.append('qc:very_low_anchor_spread')
        elif anchor_spread_c < 6.0:
            penalty += 0.10
            flags.append('qc:low_anchor_spread')

        if interp_distance_days >= 10:
            penalty += min(0.18, (interp_distance_days - 9) * 0.015)
            flags.append('qc:long_interp_gap')

        if days_since_clear_thermal >= 12:
            penalty += min(0.12, (days_since_clear_thermal - 11) * 0.01)
            flags.append('qc:stale_thermal_reference')
    else:
        # When no thermal reference exists at all, avoid stacking thermal-gap penalties
        # that would force all scenes to critical. Keep a lighter explicit flag instead.
        penalty += 0.08
        flags.append('qc:no_thermal_reference')

    agree = _clip(signal_agreement, 0.0, 1.0)
    if agree < 0.4:
        penalty += (0.4 - agree) * 0.50
        flags.append('qc:low_signal_agreement')

    wflag = (weather_qa_flag or 'ok').strip().lower()
    if wflag != 'ok':
        if 'missing' in wflag:
            penalty += 0.22
            flags.append('qc:weather_missing')
        elif 'fallback' in wflag:
            penalty += 0.10
            flags.append('qc:weather_fallback')
        else:
            penalty += 0.08
            flags.append('qc:weather_issue')

    for d in thermal_diag_flags or []:
        dl = d.lower()
        if 'very_low_valid_fraction' in dl:
            penalty += 0.14
        elif 'missing_landsat_anchor_percentiles' in dl:
            penalty += 0.12
        elif 'invalid_anchor_percentile_order' in dl:
            penalty += 0.16
        elif 'invalid_anchor_spread' in dl:
            penalty += 0.14
        elif 'extreme_cloud_fraction' in dl:
            penalty += 0.12
        elif 'high_cloud_fraction' in dl:
            penalty += 0.08
        elif 'low_anchor_spread' in dl:
            penalty += 0.08

    penalty = _clip(penalty, 0.0, 0.90)

    if penalty <= 0.15:
        status = 'ok'
    elif penalty <= 0.35:
        status = 'watch'
    elif penalty <= 0.60:
        status = 'poor'
    else:
        status = 'critical'

    return ETQcOutcome(
        uncertainty_penalty=round(penalty, 4),
        qa_status=status,
        qa_flags=sorted(set(flags)),
    )
