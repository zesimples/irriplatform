from datetime import date, timedelta
import logging

from sqlalchemy import and_, delete, select

from core.config import settings
from core.crop_profiles import get_eta_thresholds
from core.qa_qc import apply_uncertainty_penalty, evaluate_et_qc
from database.session import SessionLocal
from eta_engine.eta_pipeline import run_eta_pipeline
from eta_engine.etf_thermal import ThermalEtfPoint
from models import ETResult, Field, IrrigationEvent, Recommendation, SatelliteObservation, WaterBalanceDaily, WeatherDaily
from models.confidence import confidence_score
from models.et_engine import compute_daily_etf, eta_kc
from remote_sensing.etf_anchors import landsat_anchor_etf
from water_balance.engine import compute_taw_raw, recommend_irrigation_with_explanation, update_dr_with_explanation
from weather.et0_provider import fetch_et0_rain_daily


logger = logging.getLogger(__name__)


def _centroid_lat_lon_from_wkt(wkt: str) -> tuple[float, float]:
    # Fast rough parser for POINT(lon lat) from ST_AsText(ST_Centroid(...))
    if not wkt.startswith('POINT('):
        return 38.60, -8.82
    inner = wkt[6:-1].strip()
    lon, lat = inner.split(' ')
    return float(lat), float(lon)


def _parse_diag_flags(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [p.strip() for p in str(raw).split('|') if p and p.strip()]


def _use_hybrid_v2_eta_engine() -> bool:
    return str(settings.eta_engine_version or '').strip().lower() == 'hybrid_v2'


def run_daily(field_id: int | None = None, days_back: int = 45, days_forward: int = 7):
    db = SessionLocal()
    try:
        end_day = date.today() + timedelta(days=days_forward)
        start_day = date.today() - timedelta(days=days_back)

        q = select(Field)
        if field_id is not None:
            q = q.where(Field.id == field_id)
        fields = db.scalars(q).all()

        for field in fields:
            center_wkt = db.scalar(select(Field.geom.ST_Centroid().ST_AsText()).where(Field.id == field.id))
            lat, lon = _centroid_lat_lon_from_wkt(center_wkt or '')

            wx = fetch_et0_rain_daily(lat, lon, start_day, end_day)
            for day_s, vals in wx.items():
                d = date.fromisoformat(day_s)
                existing = db.scalar(select(WeatherDaily).where(and_(WeatherDaily.field_id == field.id, WeatherDaily.day == d)))
                if not existing:
                    existing = WeatherDaily(field_id=field.id, day=d)
                    db.add(existing)
                existing.tmin_c = vals.get('tmin')
                existing.tmax_c = vals.get('tmax')
                existing.rh_mean_pct = vals.get('rh_mean')
                existing.wind_2m_ms = vals.get('wind_2m')
                existing.rs_mj_m2_day = vals.get('rs')
                existing.et0_mm = vals.get('et0', 0.0)
                existing.et0_source = str(vals.get('et0_source', 'missing'))
                existing.fao56_et0_mm = vals.get('fao56_et0')
                existing.provider_et0_mm = vals.get('provider_et0')
                existing.elevation_m = vals.get('elevation_m')
                existing.rain_mm = vals.get('rain', 0.0)
                existing.qa_flag = str(vals.get('qa_flag', 'ok'))

            sat = db.scalars(
                select(SatelliteObservation)
                .where(
                    and_(
                        SatelliteObservation.field_id == field.id,
                        SatelliteObservation.day >= start_day,
                        SatelliteObservation.day <= end_day,
                    )
                )
            ).all()

            thermal: dict[str, float] = {}
            proxy: dict[str, float] = {}
            thermal_valid_frac: dict[str, float] = {}
            thermal_source_mode: dict[str, str] = {}
            thermal_anchor_spread: dict[str, float] = {}
            thermal_qa_diag: dict[str, list[str]] = {}
            s2_ndvi_by_day: dict[str, float] = {}
            for s in sat:
                day_key = s.day.isoformat()
                if s.sensor == 'landsat':
                    # Prefer persisted diagnostics from ingest; fallback to on-the-fly anchor compute
                    # for backwards compatibility with rows created before diagnostic persistence.
                    anchor_etf = s.thermal_anchor_etf
                    anchor_mode = s.thermal_source_mode
                    anchor_spread = s.thermal_anchor_spread_c
                    diag = _parse_diag_flags(s.thermal_qa_diag)

                    if anchor_etf is None or anchor_mode is None:
                        anchor = landsat_anchor_etf(
                            lst_p10=s.lst_p10,
                            lst_p50=s.lst_p50,
                            lst_p90=s.lst_p90,
                            valid_frac=s.valid_frac,
                            cloud_frac=s.cloud_frac,
                        )
                        anchor_etf = anchor.etf
                        anchor_mode = anchor.source_mode
                        if anchor_spread is None:
                            anchor_spread = anchor.anchor_spread_c
                        if not diag:
                            diag = list(anchor.qa_diag)

                    if anchor_etf is not None:
                        thermal[day_key] = float(anchor_etf)
                        thermal_source_mode[day_key] = str(anchor_mode or 'thermal_anchor')
                    thermal_valid_frac[day_key] = float(s.valid_frac or 0.0)
                    if anchor_spread is not None:
                        thermal_anchor_spread[day_key] = float(anchor_spread)
                    if s.qa_flag and s.qa_flag != 'ok':
                        diag.append(f'satobs:{s.qa_flag}')
                    if diag:
                        thermal_qa_diag[day_key] = sorted(set(diag))

                if s.sensor == 's2' and s.ndvi_p50 is not None:
                    proxy[day_key] = max(0.05, min(1.2, 0.15 + 1.05 * s.ndvi_p50))
                    s2_ndvi_by_day[day_key] = float(s.ndvi_p50)

            weather_rows = db.scalars(
                select(WeatherDaily)
                .where(
                    and_(
                        WeatherDaily.field_id == field.id,
                        WeatherDaily.day >= start_day,
                        WeatherDaily.day <= end_day,
                    )
                )
            ).all()
            weather_by_day = {w.day.isoformat(): w for w in weather_rows}

            hybrid_requested = _use_hybrid_v2_eta_engine()
            hybrid_enabled = False
            hybrid_eta_map = {}
            etf_map = compute_daily_etf(start_day, end_day, thermal, proxy)
            thermal_days = sorted(date.fromisoformat(x) for x in thermal.keys())

            if hybrid_requested:
                try:
                    thermal_points = {
                        day: ThermalEtfPoint(
                            day=day,
                            etf=float(etf),
                            source_mode=thermal_source_mode.get(day, 'thermal_anchor'),
                            valid_frac=float(thermal_valid_frac.get(day, 0.0)),
                            anchor_spread_c=thermal_anchor_spread.get(day),
                            qa_diag=list(thermal_qa_diag.get(day, [])),
                        )
                        for day, etf in thermal.items()
                    }
                    hybrid_eta_map = run_eta_pipeline(
                        start_day=start_day,
                        end_day=end_day,
                        thermal_points_by_day=thermal_points,
                        ndvi_by_day=s2_ndvi_by_day,
                        et0_by_day={day: float((w.et0_mm if w else 0.0) or 0.0) for day, w in weather_by_day.items()},
                        weather_ok_by_day={day: (w is not None) for day, w in weather_by_day.items()},
                        thresholds=get_eta_thresholds(),
                    )
                    etf_map = {day: (res.etf, res.source_mode) for day, res in hybrid_eta_map.items()}
                    hybrid_enabled = True
                except Exception as exc:
                    hybrid_enabled = False
                    hybrid_eta_map = {}
                    logger.warning(
                        'Hybrid ETA pipeline failed for field=%s (%s); using v1 fallback',
                        field.id,
                        exc,
                    )

            taw, raw, cp = compute_taw_raw(field.crop_type, field.soil_type)
            prev_dr = raw * 0.6

            db.execute(
                delete(ETResult).where(and_(ETResult.field_id == field.id, ETResult.day >= start_day, ETResult.day <= end_day))
            )
            db.execute(
                delete(WaterBalanceDaily).where(
                    and_(WaterBalanceDaily.field_id == field.id, WaterBalanceDaily.day >= start_day, WaterBalanceDaily.day <= end_day)
                )
            )

            for offset in range((end_day - start_day).days + 1):
                d = start_day + timedelta(days=offset)
                day_s = d.isoformat()

                w = weather_by_day.get(day_s)
                et0 = float(w.et0_mm if w else 0.0)
                rain = float(w.rain_mm if w else 0.0)

                irrigation = db.scalars(
                    select(IrrigationEvent).where(and_(IrrigationEvent.field_id == field.id, IrrigationEvent.day == d))
                ).all()
                irr_mm = sum(float(i.mm) * float(i.efficiency) for i in irrigation)

                if hybrid_enabled and day_s in hybrid_eta_map:
                    hybrid_row = hybrid_eta_map[day_s]
                    etf = hybrid_row.etf
                    src = hybrid_row.source_mode
                    if src == 'thermal' and day_s in thermal_source_mode:
                        src = thermal_source_mode[day_s]
                    eta = hybrid_row.eta_mm
                    kc = hybrid_row.kc_act
                    interp_distance = hybrid_row.interp_distance_days
                    days_since_clear = hybrid_row.days_since_clear_thermal
                    nearest_key = hybrid_row.nearest_thermal_day
                    valid_frac = hybrid_row.valid_frac
                    anchor_spread = hybrid_row.anchor_spread_c
                    signal_agreement = hybrid_row.signal_agreement
                    conf_raw = hybrid_row.confidence_raw
                else:
                    etf, src = etf_map.get(day_s, (0.55, 'default'))
                    if src == 'thermal' and day_s in thermal_source_mode:
                        src = thermal_source_mode[day_s]
                    eta, kc = eta_kc(etf, et0)

                    nearest_key: str | None = None
                    anchor_spread: float | None = None
                    if thermal_days:
                        nearest = min(thermal_days, key=lambda td: abs((td - d).days))
                        interp_distance = abs((nearest - d).days)
                        days_since_clear = max(0, (d - nearest).days)
                        nearest_key = nearest.isoformat()
                        valid_frac = thermal_valid_frac.get(nearest_key, 0.0)
                        anchor_spread = thermal_anchor_spread.get(nearest_key)
                    else:
                        interp_distance = 99
                        days_since_clear = 99
                        valid_frac = 0.0

                    ndvi_today = s2_ndvi_by_day.get(day_s)
                    signal_agreement = 0.6
                    if ndvi_today is not None:
                        # simple consistency: higher NDVI should loosely align with higher ETf
                        signal_agreement = max(0.0, min(1.0, 1.0 - abs(etf - max(0.0, min(1.2, 0.15 + 1.05 * ndvi_today))) / 1.2))

                    conf_raw = confidence_score(
                        days_since_clear_thermal=days_since_clear,
                        valid_frac=valid_frac,
                        anchor_spread_c=anchor_spread,
                        interp_distance_days=interp_distance,
                        signal_agreement=signal_agreement,
                        weather_ok=(w is not None),
                    )

                wb_step = update_dr_with_explanation(prev_dr, eta, rain, irr_mm, taw)
                dr, peff, ieff, stress = wb_step.dr_mm, wb_step.peff_mm, wb_step.ieff_mm, wb_step.stress_level
                prev_dr = dr

                thermal_diag = thermal_qa_diag.get(nearest_key) if nearest_key else []
                weather_qa_flag = (w.qa_flag if w else 'missing_weather_row')
                qc = evaluate_et_qc(
                    source_mode=src,
                    interp_distance_days=interp_distance,
                    days_since_clear_thermal=days_since_clear,
                    valid_frac=valid_frac,
                    anchor_spread_c=anchor_spread,
                    signal_agreement=signal_agreement,
                    weather_qa_flag=weather_qa_flag,
                    thermal_diag_flags=thermal_diag,
                    has_thermal_reference=bool(thermal_days),
                )
                conf_adj = apply_uncertainty_penalty(conf_raw, qc.uncertainty_penalty)

                confidence_components = '|'.join(
                    [
                        f'recency_days:{days_since_clear}',
                        f'valid_frac:{float(valid_frac):.3f}',
                        f'interp_days:{int(interp_distance)}',
                        f'signal_agreement:{float(signal_agreement):.3f}',
                        f'weather_ok:{1 if (w is not None) else 0}',
                    ]
                )

                qa_parts = [f'src:{src}', f'qa_status:{qc.qa_status}']
                if hybrid_requested and not hybrid_enabled:
                    qa_parts.append('eta_engine:fallback_v1')
                if weather_qa_flag and weather_qa_flag != 'ok':
                    qa_parts.append(f'weather:{weather_qa_flag}')

                if nearest_key:
                    qa_parts.append(f'nearest_thermal:{nearest_key}')
                    for dflag in thermal_diag:
                        qa_parts.append(f'thermal:{dflag}')
                    if anchor_spread is not None:
                        qa_parts.append(f'anchor_spread:{anchor_spread:.2f}')

                if src in {'interp', 'carry'} and interp_distance >= 8:
                    qa_parts.append('long_thermal_gap')
                if src in {'proxy', 'default'}:
                    qa_parts.append('no_thermal_anchor_support')

                qa_parts.extend(qc.qa_flags)
                qa_parts.append(f'uncertainty_penalty:{qc.uncertainty_penalty:.4f}')
                qa_flags = '|'.join(sorted(set(qa_parts))) if qa_parts else None

                db.add(
                    ETResult(
                        field_id=field.id,
                        day=d,
                        etf=etf,
                        eta_mm=eta,
                        kc_act=kc,
                        source_mode=src,
                        eta_engine_version=('hybrid_v2' if hybrid_enabled else ('v1_fallback' if hybrid_requested else 'v1')),
                        etf_thermal=thermal.get(day_s),
                        etf_proxy=proxy.get(day_s),
                        interp_distance_days=interp_distance,
                        nearest_thermal_day=(date.fromisoformat(nearest_key) if nearest_key else None),
                        days_since_clear_thermal=days_since_clear,
                        thermal_valid_frac=float(valid_frac),
                        thermal_anchor_spread_c=anchor_spread,
                        signal_agreement=float(signal_agreement),
                        weather_ok=(w is not None),
                        confidence_components=confidence_components,
                        confidence_score_raw=conf_raw,
                        uncertainty_penalty=qc.uncertainty_penalty,
                        confidence_score=conf_adj,
                        qa_status=qc.qa_status,
                        qa_flags=qa_flags,
                    )
                )

                db.add(
                    WaterBalanceDaily(
                        field_id=field.id,
                        day=d,
                        dr_mm=dr,
                        taw_mm=taw,
                        raw_mm=raw,
                        peff_mm=peff,
                        ieff_mm=ieff,
                        deep_perc_mm=wb_step.deep_perc_mm,
                        depletion_frac=wb_step.depletion_frac,
                        wb_explanation=wb_step.explanation,
                        stress_level=stress,
                    )
                )

            latest = db.scalar(
                select(WaterBalanceDaily)
                .where(WaterBalanceDaily.field_id == field.id)
                .order_by(WaterBalanceDaily.day.desc())
                .limit(1)
            )
            if latest:
                thresholds = get_eta_thresholds()
                rec = recommend_irrigation_with_explanation(
                    latest.dr_mm,
                    latest.taw_mm,
                    latest.raw_mm,
                    thresholds.default_irrigation_efficiency,
                    cp['target_refill'],
                    crop_type=field.crop_type,
                )
                db.add(
                    Recommendation(
                        field_id=field.id,
                        day=latest.day,
                        recommended_mm=rec.recommended_mm,
                        suggested_date=latest.day,
                        priority=rec.priority,
                        reason=f"{rec.reason} | {rec.explanation}",
                        confidence_score=75.0,
                        strategy_code=rec.strategy_code,
                        trigger=rec.trigger,
                        target_refill_fraction=rec.target_refill_fraction,
                        target_depletion_mm=rec.target_depletion_mm,
                        gross_depth_mm=rec.gross_depth_mm,
                        net_depth_mm=rec.net_depth_mm,
                        explanation=rec.explanation,
                    )
                )

            db.commit()

    finally:
        db.close()


if __name__ == '__main__':
    run_daily()
    print('Daily compute finished')
