from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from core.crop_profiles import EtaThresholds, get_eta_thresholds
from eta_engine.confidence import hybrid_raw_confidence, signal_agreement_score
from eta_engine.etf_gapfill import gapfill_etf_series
from eta_engine.etf_thermal import ThermalEtfPoint
from eta_engine.etf_vegetation import build_proxy_etf_map


@dataclass(frozen=True)
class EtaDayResult:
    day: str
    etf: float
    eta_mm: float
    kc_act: float
    source_mode: str
    nearest_thermal_day: str | None
    interp_distance_days: int
    days_since_clear_thermal: int
    valid_frac: float
    anchor_spread_c: float | None
    signal_agreement: float
    confidence_raw: float


def _eta_kc(etf: float, et0: float) -> tuple[float, float]:
    eta = float(etf) * max(0.0, float(et0))
    kc = (eta / et0) if et0 > 0.1 else 0.0
    return eta, kc


def run_eta_pipeline(
    *,
    start_day: date,
    end_day: date,
    thermal_points_by_day: dict[str, ThermalEtfPoint],
    ndvi_by_day: dict[str, float],
    et0_by_day: dict[str, float],
    weather_ok_by_day: dict[str, bool] | None = None,
    thresholds: EtaThresholds | None = None,
) -> dict[str, EtaDayResult]:
    thresholds = thresholds or get_eta_thresholds()

    thermal_etf_by_day = {day: p.etf for day, p in thermal_points_by_day.items()}
    proxy_etf_by_day = build_proxy_etf_map(
        ndvi_by_day,
        clip_min=thresholds.etf_clip_min,
        clip_max=thresholds.etf_clip_max,
    )

    gapfilled = gapfill_etf_series(
        start_day=start_day,
        end_day=end_day,
        thermal_etf_by_day=thermal_etf_by_day,
        proxy_etf_by_day=proxy_etf_by_day,
        max_interp_gap_days=thresholds.max_interp_gap_days,
        clip_min=thresholds.etf_clip_min,
        clip_max=thresholds.etf_clip_max,
    )

    out: dict[str, EtaDayResult] = {}
    for day, pt in gapfilled.items():
        et0 = float(et0_by_day.get(day, 0.0) or 0.0)
        eta, kc = _eta_kc(pt.etf, et0)

        nearest = thermal_points_by_day.get(pt.nearest_thermal_day) if pt.nearest_thermal_day else None
        valid_frac = float(nearest.valid_frac) if nearest else 0.0
        anchor_spread = float(nearest.anchor_spread_c) if nearest and nearest.anchor_spread_c is not None else None

        agree = signal_agreement_score(pt.etf, proxy_etf_by_day.get(day))
        weather_ok = weather_ok_by_day.get(day, et0 > 0.0) if weather_ok_by_day else et0 > 0.0

        conf_raw = hybrid_raw_confidence(
            days_since_clear_thermal=pt.days_since_clear_thermal,
            valid_frac=valid_frac,
            anchor_spread_c=anchor_spread,
            interp_distance_days=pt.interp_distance_days,
            signal_agreement=agree,
            weather_ok=weather_ok,
        )

        out[day] = EtaDayResult(
            day=day,
            etf=pt.etf,
            eta_mm=eta,
            kc_act=kc,
            source_mode=pt.source_mode,
            nearest_thermal_day=pt.nearest_thermal_day,
            interp_distance_days=pt.interp_distance_days,
            days_since_clear_thermal=pt.days_since_clear_thermal,
            valid_frac=valid_frac,
            anchor_spread_c=anchor_spread,
            signal_agreement=agree,
            confidence_raw=conf_raw,
        )

    return out
