from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from typing import Any

from core.config import settings


@dataclass(frozen=True)
class CropProfile:
    crop_type: str
    root_depth_m: float
    depletion_fraction_p: float
    target_refill_fraction: float
    ts_cold_ndvi_threshold: float
    ts_hot_ndvi_threshold: float
    ts_cold_bias_c: float
    ts_hot_bias_c: float


@dataclass(frozen=True)
class EtaThresholds:
    etf_clip_min: float
    etf_clip_max: float
    max_interp_gap_days: int
    peff_fraction: float
    stress_warning_fraction: float
    stress_severe_fraction: float
    irrigation_efficiency_floor: float
    default_irrigation_efficiency: float
    max_recommendation_mm: float


DEFAULT_CROP_PROFILES: dict[str, CropProfile] = {
    'olive': CropProfile(
        crop_type='olive',
        root_depth_m=1.2,
        depletion_fraction_p=0.55,
        target_refill_fraction=0.70,
        ts_cold_ndvi_threshold=0.62,
        ts_hot_ndvi_threshold=0.22,
        ts_cold_bias_c=-0.6,
        ts_hot_bias_c=0.7,
    ),
    'maize': CropProfile(
        crop_type='maize',
        root_depth_m=1.0,
        depletion_fraction_p=0.45,
        target_refill_fraction=0.90,
        ts_cold_ndvi_threshold=0.68,
        ts_hot_ndvi_threshold=0.25,
        ts_cold_bias_c=-0.3,
        ts_hot_bias_c=1.2,
    ),
    'almond': CropProfile(
        crop_type='almond',
        root_depth_m=1.5,
        depletion_fraction_p=0.50,
        target_refill_fraction=0.85,
        ts_cold_ndvi_threshold=0.58,
        ts_hot_ndvi_threshold=0.20,
        ts_cold_bias_c=-0.8,
        ts_hot_bias_c=0.5,
    ),
}

DEFAULT_THRESHOLDS = EtaThresholds(
    etf_clip_min=0.05,
    etf_clip_max=1.2,
    max_interp_gap_days=12,
    peff_fraction=0.80,
    stress_warning_fraction=0.50,
    stress_severe_fraction=0.85,
    irrigation_efficiency_floor=0.50,
    default_irrigation_efficiency=0.85,
    max_recommendation_mm=40.0,
)


def _safe_parse_json(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        obj = json.loads(raw)
    except Exception:
        return {}
    if isinstance(obj, dict):
        return obj
    return {}


def _norm_crop_key(crop_type: str | None) -> str:
    c = (crop_type or '').strip().lower()
    return c if c else 'olive'


def _apply_profile_overrides(
    base: CropProfile,
    crop_overrides: dict[str, Any] | None,
) -> CropProfile:
    if not crop_overrides:
        return base

    allowed = set(base.__dataclass_fields__.keys()) - {'crop_type'}
    patch: dict[str, Any] = {}
    for key, value in crop_overrides.items():
        if key not in allowed:
            continue
        if isinstance(value, (int, float)):
            patch[key] = float(value)

    if not patch:
        return base

    return replace(base, **patch)


def _apply_threshold_overrides(
    base: EtaThresholds,
    threshold_overrides: dict[str, Any] | None,
) -> EtaThresholds:
    if not threshold_overrides:
        return base

    allowed = set(base.__dataclass_fields__.keys())
    patch: dict[str, Any] = {}
    for key, value in threshold_overrides.items():
        if key not in allowed:
            continue
        if isinstance(value, bool):
            continue
        if key == 'max_interp_gap_days':
            if isinstance(value, (int, float)):
                patch[key] = int(value)
            continue
        if isinstance(value, (int, float)):
            patch[key] = float(value)

    if not patch:
        return base

    return replace(base, **patch)


def _override_maps() -> tuple[dict[str, Any], dict[str, Any]]:
    crop_overrides = _safe_parse_json(settings.crop_profile_overrides_json)
    threshold_overrides = _safe_parse_json(settings.eta_thresholds_overrides_json)
    return crop_overrides, threshold_overrides


@lru_cache(maxsize=1)
def _cached_profiles_and_thresholds() -> tuple[dict[str, CropProfile], EtaThresholds]:
    crop_overrides, threshold_overrides = _override_maps()

    out_profiles: dict[str, CropProfile] = {}
    for crop_key, profile in DEFAULT_CROP_PROFILES.items():
        override_for_crop = crop_overrides.get(crop_key) if isinstance(crop_overrides.get(crop_key), dict) else None
        out_profiles[crop_key] = _apply_profile_overrides(profile, override_for_crop)

    thresholds = _apply_threshold_overrides(DEFAULT_THRESHOLDS, threshold_overrides)
    return out_profiles, thresholds


def get_crop_profile(crop_type: str | None, profile_overrides: dict[str, Any] | None = None) -> CropProfile:
    crop_key = _norm_crop_key(crop_type)

    if profile_overrides is None:
        profiles, _ = _cached_profiles_and_thresholds()
        return profiles.get(crop_key, profiles['olive'])

    base = DEFAULT_CROP_PROFILES.get(crop_key, DEFAULT_CROP_PROFILES['olive'])
    override_for_crop = profile_overrides.get(crop_key) if isinstance(profile_overrides.get(crop_key), dict) else None
    return _apply_profile_overrides(base, override_for_crop)


def get_all_crop_profiles(profile_overrides: dict[str, Any] | None = None) -> dict[str, CropProfile]:
    if profile_overrides is None:
        profiles, _ = _cached_profiles_and_thresholds()
        return dict(profiles)

    return {
        crop: get_crop_profile(crop, profile_overrides=profile_overrides)
        for crop in DEFAULT_CROP_PROFILES.keys()
    }


def get_eta_thresholds(threshold_overrides: dict[str, Any] | None = None) -> EtaThresholds:
    if threshold_overrides is None:
        _, thresholds = _cached_profiles_and_thresholds()
        return thresholds
    return _apply_threshold_overrides(DEFAULT_THRESHOLDS, threshold_overrides)


def crop_profile_dict(crop_type: str | None, profile_overrides: dict[str, Any] | None = None) -> dict[str, float]:
    profile = get_crop_profile(crop_type, profile_overrides=profile_overrides)
    return {
        'zr': profile.root_depth_m,
        'p': profile.depletion_fraction_p,
        'target_refill': profile.target_refill_fraction,
    }


def reset_crop_profile_cache() -> None:
    _cached_profiles_and_thresholds.cache_clear()


def as_public_dict(crop_type: str | None, profile_overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    profile = get_crop_profile(crop_type, profile_overrides=profile_overrides)
    return asdict(profile)
