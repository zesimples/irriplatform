from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class ThermalEtfPoint:
    day: str
    etf: float
    source_mode: str
    valid_frac: float = 0.0
    anchor_spread_c: float | None = None
    qa_diag: list[str] = field(default_factory=list)


def nearest_thermal_day(target_day: date, thermal_days: list[date]) -> date | None:
    if not thermal_days:
        return None
    return min(thermal_days, key=lambda td: abs((td - target_day).days))


def clip_etf(etf: float, lo: float = 0.05, hi: float = 1.2) -> float:
    return max(lo, min(hi, float(etf)))
