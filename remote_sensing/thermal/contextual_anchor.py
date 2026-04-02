from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.crop_profiles import get_crop_profile
from remote_sensing.thermal.field_temperature import FieldTemperatureStats


@dataclass(frozen=True)
class ContextualAnchorResult:
    lst_p10: float | None
    lst_p50: float | None
    lst_p90: float | None
    anchor_method: str
    source_mode: str
    anchor_spread_c: float | None
    cold_pixel_frac: float
    hot_pixel_frac: float
    stability_score: float
    qa_diag: list[str]


def _clip01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def derive_contextual_anchor(
    *,
    lst: Any,
    ndvi: Any,
    crop_type: str | None,
    base_stats: FieldTemperatureStats,
    min_class_pixels: int = 25,
) -> ContextualAnchorResult:
    import numpy as np

    qa: list[str] = []

    if base_stats.valid_pixels <= 0:
        return ContextualAnchorResult(
            lst_p10=None,
            lst_p50=None,
            lst_p90=None,
            anchor_method='none',
            source_mode='thermal_contextual_no_valid_pixels',
            anchor_spread_c=None,
            cold_pixel_frac=0.0,
            hot_pixel_frac=0.0,
            stability_score=0.0,
            qa_diag=['contextual_no_valid_pixels'],
        )

    profile = get_crop_profile(crop_type)

    lst_arr = np.asarray(lst)
    ndvi_arr = np.asarray(ndvi)
    valid = np.isfinite(lst_arr) & np.isfinite(ndvi_arr)

    cold_mask = valid & (ndvi_arr >= profile.ts_cold_ndvi_threshold)
    hot_mask = valid & (ndvi_arr <= profile.ts_hot_ndvi_threshold)

    valid_pixels = int(valid.sum())
    cold_pixels = int(cold_mask.sum())
    hot_pixels = int(hot_mask.sum())

    cold_frac = float(cold_pixels / valid_pixels) if valid_pixels else 0.0
    hot_frac = float(hot_pixels / valid_pixels) if valid_pixels else 0.0

    if cold_pixels < min_class_pixels or hot_pixels < min_class_pixels:
        qa.append('contextual_insufficient_class_pixels')

        lst_p10 = base_stats.lst_p10_raw
        lst_p50 = base_stats.lst_p50_raw
        lst_p90 = base_stats.lst_p90_raw
        spread = (lst_p90 - lst_p10) if (lst_p10 is not None and lst_p90 is not None) else None

        return ContextualAnchorResult(
            lst_p10=lst_p10,
            lst_p50=lst_p50,
            lst_p90=lst_p90,
            anchor_method='fallback_raw',
            source_mode='thermal_anchor_fallback_raw',
            anchor_spread_c=spread,
            cold_pixel_frac=cold_frac,
            hot_pixel_frac=hot_frac,
            stability_score=0.45,
            qa_diag=qa,
        )

    cold_ts = float(np.nanpercentile(lst_arr[cold_mask], 25) + profile.ts_cold_bias_c)
    hot_ts = float(np.nanpercentile(lst_arr[hot_mask], 75) + profile.ts_hot_bias_c)
    mid_ts = float(np.nanpercentile(lst_arr[valid], 50))

    if not (cold_ts < mid_ts < hot_ts):
        qa.append('contextual_invalid_anchor_order')
        lst_p10 = base_stats.lst_p10_raw
        lst_p50 = base_stats.lst_p50_raw
        lst_p90 = base_stats.lst_p90_raw
        spread = (lst_p90 - lst_p10) if (lst_p10 is not None and lst_p90 is not None) else None
        return ContextualAnchorResult(
            lst_p10=lst_p10,
            lst_p50=lst_p50,
            lst_p90=lst_p90,
            anchor_method='fallback_raw',
            source_mode='thermal_anchor_fallback_raw',
            anchor_spread_c=spread,
            cold_pixel_frac=cold_frac,
            hot_pixel_frac=hot_frac,
            stability_score=0.35,
            qa_diag=qa,
        )

    spread = hot_ts - cold_ts
    stability = 1.0

    if spread < 4.0:
        qa.append('contextual_low_anchor_spread')
        stability -= 0.35

    if min(cold_frac, hot_frac) < 0.05:
        qa.append('contextual_unbalanced_classes')
        stability -= 0.20

    if base_stats.lst_p10_raw is not None and base_stats.lst_p90_raw is not None:
        raw_spread = base_stats.lst_p90_raw - base_stats.lst_p10_raw
        if raw_spread > 0:
            ratio = spread / raw_spread
            if ratio < 0.55 or ratio > 1.55:
                qa.append('contextual_spread_deviation')
                stability -= 0.15

    stability = _clip01(stability)

    source_mode = 'thermal_anchor_contextual'
    if spread < 4.0 or stability < 0.6:
        source_mode = 'thermal_anchor_contextual_degraded'

    return ContextualAnchorResult(
        lst_p10=cold_ts,
        lst_p50=mid_ts,
        lst_p90=hot_ts,
        anchor_method='contextual',
        source_mode=source_mode,
        anchor_spread_c=spread,
        cold_pixel_frac=cold_frac,
        hot_pixel_frac=hot_frac,
        stability_score=stability,
        qa_diag=qa,
    )
