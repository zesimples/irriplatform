from __future__ import annotations

import math
from datetime import date

import requests


_OPEN_METEO_DAILY_VARS = [
    'temperature_2m_max',
    'temperature_2m_min',
    'temperature_2m_mean',
    'relative_humidity_2m_mean',
    'wind_speed_10m_mean',
    'shortwave_radiation_sum',
    'precipitation_sum',
    # kept as fallback only; primary ET0 source is local FAO-56 from weather drivers
    'et0_fao_evapotranspiration',
]


def _safe_float(values: list | None, idx: int) -> float | None:
    if not values or idx >= len(values):
        return None
    v = values[idx]
    if v is None:
        return None
    return float(v)


def _wind_speed_2m_from_10m(wind_speed_10m_ms: float) -> float:
    # FAO-56 logarithmic wind profile adjustment from 10 m to 2 m
    return float(wind_speed_10m_ms) * 4.87 / math.log(67.8 * 10.0 - 5.42)


def _extraterrestrial_radiation_mj_m2_day(day_of_year: int, lat_rad: float) -> float:
    gsc = 0.0820  # MJ m-2 min-1
    dr = 1.0 + 0.033 * math.cos((2.0 * math.pi / 365.0) * day_of_year)
    solar_declination = 0.409 * math.sin((2.0 * math.pi / 365.0) * day_of_year - 1.39)

    # Sunset hour angle, clamped for numeric safety near poles
    arg = -math.tan(lat_rad) * math.tan(solar_declination)
    arg = max(-1.0, min(1.0, arg))
    ws = math.acos(arg)

    return (
        (24.0 * 60.0 / math.pi)
        * gsc
        * dr
        * (ws * math.sin(lat_rad) * math.sin(solar_declination) + math.cos(lat_rad) * math.cos(solar_declination) * math.sin(ws))
    )


def _saturation_vapor_pressure_kpa(temp_c: float) -> float:
    return 0.6108 * math.exp((17.27 * temp_c) / (temp_c + 237.3))


def _compute_fao56_et0_daily(
    day: date,
    lat_deg: float,
    elevation_m: float,
    tmin_c: float,
    tmax_c: float,
    tmean_c: float,
    rh_mean_pct: float,
    wind_10m_ms: float,
    rs_mj_m2_day: float,
) -> float:
    lat_rad = math.radians(lat_deg)

    delta = 4098.0 * _saturation_vapor_pressure_kpa(tmean_c) / ((tmean_c + 237.3) ** 2)

    pressure_kpa = 101.3 * (((293.0 - 0.0065 * elevation_m) / 293.0) ** 5.26)
    gamma = 0.000665 * pressure_kpa

    es_tmax = _saturation_vapor_pressure_kpa(tmax_c)
    es_tmin = _saturation_vapor_pressure_kpa(tmin_c)
    es = (es_tmax + es_tmin) / 2.0
    ea = max(0.0, min(es, (rh_mean_pct / 100.0) * es))

    ra = _extraterrestrial_radiation_mj_m2_day(day.timetuple().tm_yday, lat_rad)
    rso = (0.75 + 2e-5 * elevation_m) * ra

    rns = (1.0 - 0.23) * max(0.0, rs_mj_m2_day)

    sigma = 4.903e-9  # MJ K-4 m-2 day-1
    tmax_k = tmax_c + 273.16
    tmin_k = tmin_c + 273.16

    rs_rso = 0.0
    if rso > 0.0:
        rs_rso = max(0.0, min(1.0, rs_mj_m2_day / rso))

    cloudiness_term = max(0.05, 1.35 * rs_rso - 0.35)
    rnl = sigma * ((tmax_k**4 + tmin_k**4) / 2.0) * (0.34 - 0.14 * math.sqrt(max(0.0, ea))) * cloudiness_term
    rn = rns - rnl

    u2 = max(0.0, _wind_speed_2m_from_10m(wind_10m_ms))

    numerator = 0.408 * delta * rn + gamma * (900.0 / (tmean_c + 273.0)) * u2 * (es - ea)
    denominator = delta + gamma * (1.0 + 0.34 * u2)

    if denominator <= 0.0:
        return 0.0

    return max(0.0, numerator / denominator)


def fetch_et0_rain_daily(lat: float, lon: float, start_day: date, end_day: date) -> dict[str, dict[str, float | str | None]]:
    daily_csv = ','.join(_OPEN_METEO_DAILY_VARS)
    url = (
        'https://api.open-meteo.com/v1/forecast'
        f'?latitude={lat:.6f}&longitude={lon:.6f}'
        f'&start_date={start_day.isoformat()}&end_date={end_day.isoformat()}'
        f'&daily={daily_csv}'
        '&timezone=UTC'
    )
    r = requests.get(url, timeout=40)
    r.raise_for_status()
    j = r.json() or {}
    d = j.get('daily') or {}

    elevation_m = float(j.get('elevation') or 0.0)

    time = d.get('time') or []
    et0_provider = d.get('et0_fao_evapotranspiration') or []
    rain = d.get('precipitation_sum') or []
    tmax = d.get('temperature_2m_max') or []
    tmin = d.get('temperature_2m_min') or []
    tmean = d.get('temperature_2m_mean') or []
    rh_mean = d.get('relative_humidity_2m_mean') or []
    wind10 = d.get('wind_speed_10m_mean') or []
    rs = d.get('shortwave_radiation_sum') or []

    out: dict[str, dict[str, float | str | None]] = {}
    for i, day in enumerate(time):
        tmin_c = _safe_float(tmin, i)
        tmax_c = _safe_float(tmax, i)
        tmean_c = _safe_float(tmean, i)
        if tmean_c is None and tmin_c is not None and tmax_c is not None:
            tmean_c = (tmin_c + tmax_c) / 2.0

        rh_pct = _safe_float(rh_mean, i)
        wind10_ms = _safe_float(wind10, i)
        rs_mj = _safe_float(rs, i)
        rain_mm = _safe_float(rain, i) or 0.0

        et0_fao56 = None
        qa_flag = 'ok'
        if all(v is not None for v in [tmin_c, tmax_c, tmean_c, rh_pct, wind10_ms, rs_mj]):
            et0_fao56 = _compute_fao56_et0_daily(
                day=date.fromisoformat(day),
                lat_deg=lat,
                elevation_m=elevation_m,
                tmin_c=float(tmin_c),
                tmax_c=float(tmax_c),
                tmean_c=float(tmean_c),
                rh_mean_pct=float(rh_pct),
                wind_10m_ms=float(wind10_ms),
                rs_mj_m2_day=float(rs_mj),
            )

        provider_et0 = _safe_float(et0_provider, i)
        if et0_fao56 is not None:
            et0_mm = et0_fao56
            et0_source = 'fao56_pm'
        elif provider_et0 is not None:
            et0_mm = provider_et0
            et0_source = 'openmeteo_et0_fallback'
            qa_flag = 'fallback_provider_et0'
        else:
            et0_mm = 0.0
            et0_source = 'missing'
            qa_flag = 'missing_weather_data'

        out[day] = {
            'et0': float(et0_mm),
            'et0_source': et0_source,
            'fao56_et0': float(et0_fao56) if et0_fao56 is not None else None,
            'provider_et0': float(provider_et0) if provider_et0 is not None else None,
            'elevation_m': elevation_m,
            'rain': float(rain_mm),
            'tmax': tmax_c,
            'tmin': tmin_c,
            'rh_mean': rh_pct,
            'wind_2m': _wind_speed_2m_from_10m(wind10_ms) if wind10_ms is not None else None,
            'rs': rs_mj,
            'qa_flag': qa_flag,
        }
    return out
