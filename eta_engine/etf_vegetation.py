from __future__ import annotations

from eta_engine.etf_thermal import clip_etf


def vegetation_proxy_etf(
    ndvi: float | None,
    *,
    intercept: float = 0.15,
    slope: float = 1.05,
    clip_min: float = 0.05,
    clip_max: float = 1.2,
) -> float | None:
    if ndvi is None:
        return None
    return clip_etf(intercept + slope * float(ndvi), lo=clip_min, hi=clip_max)


def build_proxy_etf_map(
    ndvi_by_day: dict[str, float],
    *,
    intercept: float = 0.15,
    slope: float = 1.05,
    clip_min: float = 0.05,
    clip_max: float = 1.2,
) -> dict[str, float]:
    out: dict[str, float] = {}
    for day, ndvi in ndvi_by_day.items():
        prox = vegetation_proxy_etf(
            ndvi,
            intercept=intercept,
            slope=slope,
            clip_min=clip_min,
            clip_max=clip_max,
        )
        if prox is not None:
            out[day] = prox
    return out
