from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from eta_engine.etf_thermal import clip_etf, nearest_thermal_day


@dataclass(frozen=True)
class GapfilledEtfPoint:
    day: str
    etf: float
    source_mode: str
    interp_distance_days: int
    nearest_thermal_day: str | None
    days_since_clear_thermal: int


def _iter_days(start_day: date, end_day: date):
    d = start_day
    while d <= end_day:
        yield d
        d += timedelta(days=1)


def gapfill_etf_series(
    *,
    start_day: date,
    end_day: date,
    thermal_etf_by_day: dict[str, float],
    proxy_etf_by_day: dict[str, float],
    max_interp_gap_days: int = 12,
    default_etf: float = 0.55,
    clip_min: float = 0.05,
    clip_max: float = 1.2,
) -> dict[str, GapfilledEtfPoint]:
    thermal_days_iso = sorted(thermal_etf_by_day.keys())
    thermal_days = [date.fromisoformat(x) for x in thermal_days_iso]

    out: dict[str, GapfilledEtfPoint] = {}
    last_known: float | None = None

    for d in _iter_days(start_day, end_day):
        day = d.isoformat()

        nearest = nearest_thermal_day(d, thermal_days)
        nearest_iso = nearest.isoformat() if nearest else None
        interp_distance = abs((d - nearest).days) if nearest else 99
        days_since_clear = max(0, (d - nearest).days) if nearest else 99

        if day in thermal_etf_by_day:
            etf = clip_etf(thermal_etf_by_day[day], lo=clip_min, hi=clip_max)
            out[day] = GapfilledEtfPoint(
                day=day,
                etf=etf,
                source_mode='thermal',
                interp_distance_days=0,
                nearest_thermal_day=day,
                days_since_clear_thermal=0,
            )
            last_known = etf
            continue

        prev_iso = max([td for td in thermal_days_iso if td < day], default=None)
        next_iso = min([td for td in thermal_days_iso if td > day], default=None)
        if prev_iso and next_iso:
            prev_day = date.fromisoformat(prev_iso)
            next_day = date.fromisoformat(next_iso)
            span = (next_day - prev_day).days
            if 1 <= span <= max_interp_gap_days:
                frac = (d - prev_day).days / span
                interp = float(thermal_etf_by_day[prev_iso]) + frac * (float(thermal_etf_by_day[next_iso]) - float(thermal_etf_by_day[prev_iso]))
                etf = clip_etf(interp, lo=clip_min, hi=clip_max)
                out[day] = GapfilledEtfPoint(
                    day=day,
                    etf=etf,
                    source_mode='interp',
                    interp_distance_days=interp_distance,
                    nearest_thermal_day=nearest_iso,
                    days_since_clear_thermal=days_since_clear,
                )
                last_known = etf
                continue

        if day in proxy_etf_by_day:
            etf = clip_etf(proxy_etf_by_day[day], lo=clip_min, hi=clip_max)
            out[day] = GapfilledEtfPoint(
                day=day,
                etf=etf,
                source_mode='proxy',
                interp_distance_days=interp_distance,
                nearest_thermal_day=nearest_iso,
                days_since_clear_thermal=days_since_clear,
            )
            last_known = etf
            continue

        if last_known is not None:
            out[day] = GapfilledEtfPoint(
                day=day,
                etf=last_known,
                source_mode='carry',
                interp_distance_days=interp_distance,
                nearest_thermal_day=nearest_iso,
                days_since_clear_thermal=days_since_clear,
            )
            continue

        out[day] = GapfilledEtfPoint(
            day=day,
            etf=default_etf,
            source_mode='default',
            interp_distance_days=interp_distance,
            nearest_thermal_day=nearest_iso,
            days_since_clear_thermal=days_since_clear,
        )

    return out
