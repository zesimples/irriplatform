from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import math
import re
from typing import Any

import requests
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from core.config import settings
from models import Field, SatelliteObservation


@dataclass
class ProbeCalibration:
    device_id: int
    device_name: str
    sensor_ids: list[str]
    pairs_count: int
    slope: float
    intercept: float
    rmse: float
    r2: float
    probe_daily_pct: dict[date, float]


class MyIrrigationClient:
    def __init__(self):
        self.base_url = (settings.myirrigation_base_url or '').rstrip('/')
        self.username = settings.myirrigation_username
        self.password = settings.myirrigation_password
        self.client_id = settings.myirrigation_client_id
        self.client_secret = settings.myirrigation_client_secret
        self.timeout = max(5, int(settings.myirrigation_timeout_seconds or 25))
        self._token: str | None = None

    @property
    def enabled(self) -> bool:
        return bool(
            settings.myirrigation_enabled
            and self.base_url
            and self.username
            and self.password
            and self.client_id
            and self.client_secret
        )

    def _headers(self) -> dict[str, str]:
        if not self._token:
            return {'Accept': 'application/json'}
        return {
            'Accept': 'application/json',
            'Content-Type': 'application/x-www-form-urlencoded',
            'Authorization': f'Bearer {self._token}',
        }

    def login(self) -> bool:
        if not self.enabled:
            return False
        url = f'{self.base_url}/login'
        payload = {
            'username': self.username,
            'password': self.password,
            'client_id': self.client_id,
            'client_secret': self.client_secret,
        }
        r = requests.post(url, data=payload, headers={'Accept': 'application/json'}, timeout=self.timeout)
        if not r.ok:
            return False
        j = r.json() if r.content else {}
        token = j.get('token') or j.get('access_token') or (j.get('data') or {}).get('token')
        if not token:
            return False
        self._token = str(token)
        return True

    def list_devices(self) -> list[dict[str, Any]]:
        if not self._token and not self.login():
            return []
        r = requests.get(f'{self.base_url}/data/devices', headers=self._headers(), timeout=self.timeout)
        if not r.ok:
            return []
        j = r.json()
        return j if isinstance(j, list) else []

    def get_device_data(self, device_id: int, use_key_index: str = '') -> dict[str, Any] | None:
        if not self._token and not self.login():
            return None
        r = requests.get(
            f'{self.base_url}/data/devices/{int(device_id)}/data?use_key_index={use_key_index}',
            headers=self._headers(),
            timeout=self.timeout,
        )
        if not r.ok:
            return None
        j = r.json() if r.content else {}
        if not isinstance(j, dict):
            return None
        return j.get('data') if isinstance(j.get('data'), dict) else None


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2.0) ** 2
    return 2 * r * math.asin(math.sqrt(max(0.0, min(1.0, a))))


def _field_centroid_latlon(db: Session, field_id: int) -> tuple[float, float] | None:
    row = db.execute(
        select(
            func.ST_Y(func.ST_Centroid(Field.geom)),
            func.ST_X(func.ST_Centroid(Field.geom)),
        ).where(Field.id == field_id)
    ).first()
    if not row:
        return None
    lat, lon = row
    if lat is None or lon is None:
        return None
    return float(lat), float(lon)


def _pick_soil_moisture_sensors(payload: dict[str, Any]) -> list[dict[str, Any]]:
    sensors = payload.get('sensors') or []
    out: list[dict[str, Any]] = []
    for s in sensors:
        st = str(s.get('sensor_type') or '').lower()
        nm = str(s.get('name') or '').lower()
        units = str(s.get('units') or '').lower()
        if 'soil moisture' in st and 'vol' in units:
            out.append(s)
            continue
        if 'soil moisture' in nm and 'vol' in units:
            out.append(s)
    return out


def _depth_cm(sensor: dict[str, Any]) -> float | None:
    txt = f"{sensor.get('name') or ''} {sensor.get('sensor_type') or ''}".lower()
    m = re.search(r'(\d{1,3})\s*cm', txt)
    if not m:
        return None
    try:
        return float(m.group(1))
    except Exception:
        return None


def _sensor_weight(depth_cm: float | None) -> float:
    if depth_cm is None:
        return 1.0
    # Root-zone emphasis around 30cm; still keeps deep layers contributing.
    return 1.0 / (1.0 + abs(depth_cm - 30.0) / 25.0)


def _probe_daily_from_payload(payload: dict[str, Any]) -> tuple[dict[date, float], list[str]]:
    sensors = _pick_soil_moisture_sensors(payload)
    if not sensors:
        return {}, []

    values = payload.get('values') or {}
    if not isinstance(values, dict):
        return {}, []

    sensor_ids = [str(s.get('id')) for s in sensors if s.get('id')]
    selected = [s for s in sensors if str(s.get('id')) in values]
    if not selected:
        return {}, []

    day_vals: dict[date, list[float]] = {}
    for s in selected:
        sid = str(s.get('id'))
        sid_vals = values.get(sid)
        if not isinstance(sid_vals, dict):
            continue
        w = _sensor_weight(_depth_cm(s))
        for ts_ms, raw in sid_vals.items():
            if raw is None:
                continue
            try:
                v = float(raw)
                if not math.isfinite(v):
                    continue
                t = datetime.fromtimestamp(float(ts_ms) / 1000.0, tz=timezone.utc)
                day_vals.setdefault(t.date(), []).append(v * w)
            except Exception:
                continue

    daily: dict[date, float] = {}
    for d, arr in day_vals.items():
        if not arr:
            continue
        arr2 = sorted(arr)
        mid = len(arr2) // 2
        daily[d] = arr2[mid] if len(arr2) % 2 == 1 else 0.5 * (arr2[mid - 1] + arr2[mid])
    return daily, sensor_ids


def _fit_linear(xs: list[float], ys: list[float]) -> tuple[float, float, float, float]:
    n = len(xs)
    if n < 2:
        return 1.0, 0.0, float('inf'), 0.0

    xm = sum(xs) / n
    ym = sum(ys) / n
    var = sum((x - xm) ** 2 for x in xs)
    if var <= 1e-12:
        return 1.0, 0.0, float('inf'), 0.0
    cov = sum((x - xm) * (y - ym) for x, y in zip(xs, ys))
    slope = cov / var
    intercept = ym - slope * xm

    preds = [intercept + slope * x for x in xs]
    mse = sum((y - p) ** 2 for y, p in zip(ys, preds)) / n
    rmse = math.sqrt(max(0.0, mse))

    ss_tot = sum((y - ym) ** 2 for y in ys)
    ss_res = sum((y - p) ** 2 for y, p in zip(ys, preds))
    r2 = max(0.0, 1.0 - (ss_res / ss_tot)) if ss_tot > 1e-12 else 0.0
    return slope, intercept, rmse, r2


def build_probe_calibration(db: Session, field_id: int, days_back: int = 180) -> ProbeCalibration | None:
    client = MyIrrigationClient()
    if not client.enabled:
        return None

    center = _field_centroid_latlon(db, field_id)
    if not center:
        return None

    lat, lon = center
    devices = client.list_devices()
    if not devices:
        return None

    # Prefer nearest candidates, but keep fallback candidates with missing coordinates.
    candidates: list[tuple[float, dict[str, Any]]] = []
    fallback_no_geo: list[dict[str, Any]] = []
    for d in devices:
        dlat = d.get('latitude')
        dlon = d.get('longitude')
        if dlat is None or dlon is None:
            fallback_no_geo.append(d)
            continue
        try:
            dist = _haversine_km(lat, lon, float(dlat), float(dlon))
            candidates.append((dist, d))
        except Exception:
            fallback_no_geo.append(d)

    candidates.sort(key=lambda x: x[0])
    # Add unknown-geo devices with a neutral/penalized distance for scoring.
    candidates.extend([(120.0, d) for d in fallback_no_geo])

    if not candidates:
        return None

    sat_rows = db.scalars(
        select(SatelliteObservation)
        .where(
            and_(
                SatelliteObservation.field_id == field_id,
                SatelliteObservation.sensor == 's2',
                SatelliteObservation.day >= (date.today() - timedelta(days=max(30, int(days_back)))),
                SatelliteObservation.sm_proxy_p50.is_not(None),
            )
        )
        .order_by(SatelliteObservation.day.asc())
    ).all()
    if not sat_rows:
        return None

    sat_by_day = {r.day: float(r.sm_proxy_p50) * 100.0 for r in sat_rows if r.sm_proxy_p50 is not None}

    best: ProbeCalibration | None = None
    for dist_km, dev in candidates[:30]:
        did = int(dev.get('id'))
        payload = client.get_device_data(did)
        if not payload:
            continue
        probe_daily, sensor_ids = _probe_daily_from_payload(payload)
        if not probe_daily:
            continue

        xs: list[float] = []
        ys: list[float] = []
        for d, x in sat_by_day.items():
            y = probe_daily.get(d)
            if y is None:
                continue
            xs.append(x)
            ys.append(float(y))

        if len(xs) < 4:
            continue

        slope, intercept, rmse, r2 = _fit_linear(xs, ys)
        # Keep model sane; reject unstable fits.
        if not math.isfinite(slope) or not math.isfinite(intercept):
            continue
        if slope < 0.05 or slope > 3.5:
            continue

        score = (len(xs) * 1.5) + (r2 * 50.0) - rmse - (dist_km * 0.6)
        cand = ProbeCalibration(
            device_id=did,
            device_name=str(dev.get('name') or did),
            sensor_ids=sensor_ids,
            pairs_count=len(xs),
            slope=float(slope),
            intercept=float(intercept),
            rmse=float(rmse),
            r2=float(r2),
            probe_daily_pct=probe_daily,
        )
        if best is None:
            best = cand
        else:
            best_score = (best.pairs_count * 1.5) + (best.r2 * 50.0) - best.rmse
            if score > best_score:
                best = cand

    return best
