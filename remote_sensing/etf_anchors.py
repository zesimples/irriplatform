from __future__ import annotations

import math
from dataclasses import dataclass


def _clip(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _is_finite(v: float | None) -> bool:
    return v is not None and math.isfinite(float(v))


@dataclass
class LandsatAnchorResult:
    etf: float | None
    source_mode: str
    anchor_spread_c: float | None
    qa_diag: list[str]


def landsat_anchor_etf(
    *,
    lst_p10: float | None,
    lst_p50: float | None,
    lst_p90: float | None,
    valid_frac: float | None,
    cloud_frac: float | None,
) -> LandsatAnchorResult:
    qa: list[str] = []

    if not all(_is_finite(v) for v in [lst_p10, lst_p50, lst_p90]):
        return LandsatAnchorResult(
            etf=None,
            source_mode='thermal_missing_anchors',
            anchor_spread_c=None,
            qa_diag=['missing_landsat_anchor_percentiles'],
        )

    p10 = float(lst_p10)
    p50 = float(lst_p50)
    p90 = float(lst_p90)

    # Guard against malformed percentile ordering due to upstream data issues.
    if not (p10 <= p50 <= p90):
        return LandsatAnchorResult(
            etf=None,
            source_mode='thermal_invalid_anchors',
            anchor_spread_c=(p90 - p10),
            qa_diag=['invalid_anchor_percentile_order'],
        )

    spread = p90 - p10
    if spread <= 0.0:
        return LandsatAnchorResult(etf=None, source_mode='thermal_invalid_anchors', anchor_spread_c=spread, qa_diag=['invalid_anchor_spread'])

    valid = float(valid_frac or 0.0)
    clouds = float(cloud_frac or 0.0)

    if valid < 0.10:
        qa.append('very_low_valid_fraction')
        return LandsatAnchorResult(etf=None, source_mode='thermal_low_valid_fraction', anchor_spread_c=spread, qa_diag=qa)

    if valid < 0.20:
        qa.append('low_valid_fraction')
    elif valid < 0.35:
        qa.append('moderate_valid_fraction')

    if clouds > 0.80:
        qa.append('extreme_cloud_fraction')
    elif clouds > 0.60:
        qa.append('high_cloud_fraction')

    if spread < 4.0:
        qa.append('low_anchor_spread')
        mode = 'thermal_anchor_low_spread'
    else:
        mode = 'thermal_anchor'

    etf = (p90 - p50) / spread
    etf = _clip(etf, 0.05, 1.2)

    if etf <= 0.1:
        qa.append('near_hot_anchor')
    elif etf >= 1.1:
        qa.append('near_cold_anchor')

    return LandsatAnchorResult(etf=etf, source_mode=mode, anchor_spread_c=spread, qa_diag=sorted(set(qa)))
