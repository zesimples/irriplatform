from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FieldTemperatureStats:
    lst_p10_raw: float | None
    lst_p50_raw: float | None
    lst_p90_raw: float | None
    ndvi_p50: float | None
    valid_frac: float
    cloud_frac: float
    valid_pixels: int


def extract_field_temperature_stats(lst: Any, ndvi: Any) -> FieldTemperatureStats:
    import numpy as np

    lst_arr = np.asarray(lst)
    ndvi_arr = np.asarray(ndvi)
    if lst_arr.shape != ndvi_arr.shape:
        raise ValueError('lst and ndvi arrays must have the same shape')

    valid = np.isfinite(lst_arr) & np.isfinite(ndvi_arr)
    valid_pixels = int(valid.sum())
    total_pixels = int(valid.size) if valid.size else 0

    if total_pixels <= 0 or valid_pixels <= 0:
        return FieldTemperatureStats(
            lst_p10_raw=None,
            lst_p50_raw=None,
            lst_p90_raw=None,
            ndvi_p50=None,
            valid_frac=0.0,
            cloud_frac=1.0,
            valid_pixels=0,
        )

    lst_valid = lst_arr[valid]
    ndvi_valid = ndvi_arr[valid]

    valid_frac = float(valid_pixels / total_pixels)
    cloud_frac = float(1.0 - valid_frac)

    return FieldTemperatureStats(
        lst_p10_raw=float(np.nanpercentile(lst_valid, 10)),
        lst_p50_raw=float(np.nanpercentile(lst_valid, 50)),
        lst_p90_raw=float(np.nanpercentile(lst_valid, 90)),
        ndvi_p50=float(np.nanpercentile(ndvi_valid, 50)),
        valid_frac=valid_frac,
        cloud_frac=cloud_frac,
        valid_pixels=valid_pixels,
    )
