import json
import logging
from datetime import date, timedelta

from sqlalchemy import and_, func, select

from core.config import settings
from database.session import SessionLocal
from models import Field, SatelliteObservation
from remote_sensing.sentinelhub import SentinelHubAdapter, feature_datetime_day

logger = logging.getLogger(__name__)


def upsert_sat_obs(db, field_id: int, day: date, sensor: str, stats: dict):
    row = db.scalar(
        select(SatelliteObservation).where(
            and_(
                SatelliteObservation.field_id == field_id,
                SatelliteObservation.day == day,
                SatelliteObservation.sensor == sensor,
            )
        )
    )
    if not row:
        row = SatelliteObservation(field_id=field_id, day=day, sensor=sensor)
        db.add(row)

    row.ndvi_p50 = stats.get('ndvi_p50')
    row.ndre_p50 = stats.get('ndre_p50')
    row.evi_p50 = stats.get('evi_p50')
    row.ndmi_p50 = stats.get('ndmi_p50')
    row.sm_proxy_p50 = stats.get('sm_proxy_p50')
    row.lst_p10 = stats.get('lst_p10')
    row.lst_p50 = stats.get('lst_p50')
    row.lst_p90 = stats.get('lst_p90')
    row.cloud_frac = stats.get('cloud_frac')
    row.valid_frac = stats.get('valid_frac')

    row.thermal_anchor_etf = stats.get('thermal_anchor_etf')
    row.thermal_anchor_spread_c = stats.get('thermal_anchor_spread_c')
    row.thermal_source_mode = stats.get('thermal_source_mode')
    row.thermal_qa_diag = stats.get('thermal_qa_diag')

    qa_flag = stats.get('qa_flag')
    if qa_flag:
        row.qa_flag = str(qa_flag)
    else:
        row.qa_flag = 'ok' if (stats.get('valid_frac') or 0.0) >= 0.2 else 'low_valid_fraction'


def run_ingest(field_id: int | None = None, days_back: int = 45):
    db = SessionLocal()
    adapter = SentinelHubAdapter()
    try:
        start_day = date.today() - timedelta(days=days_back)
        end_day = date.today()

        q = select(Field)
        if field_id is not None:
            q = q.where(Field.id == field_id)
        fields = db.scalars(q).all()

        for field in fields:
            fid = field.id
            gj = db.scalar(select(func.ST_AsGeoJSON(Field.geom)).where(Field.id == fid))
            if not gj:
                continue
            geom = json.loads(gj)

            s2 = adapter.search_s2(geom, start_day, end_day, max_cloud=70.0, limit=80)
            seen_s2_days = set()
            for f in s2:
                d = feature_datetime_day(f)
                if not d or d in seen_s2_days:
                    continue
                seen_s2_days.add(d)
                stats = adapter.stats_s2_for_date(geom, d)
                if stats:
                    upsert_sat_obs(db, fid, d, 's2', stats)

            if settings.enable_landsat:
                try:
                    ls = adapter.search_landsat(geom, start_day, end_day, max_cloud=80.0, limit=80)
                    seen_ls_days = set()
                    for f in ls:
                        d = feature_datetime_day(f)
                        if not d or d in seen_ls_days:
                            continue
                        seen_ls_days.add(d)
                        try:
                            stats = adapter.stats_landsat_for_date(
                                geom,
                                d,
                                crop_type=field.crop_type,
                                use_contextual_anchor=True,
                            )
                        except Exception as exc_ctx:
                            logger.warning(
                                'Contextual Landsat anchor failed field=%s day=%s (%s); retrying raw fallback',
                                fid,
                                d,
                                exc_ctx,
                            )
                            stats = adapter.stats_landsat_for_date(
                                geom,
                                d,
                                crop_type=field.crop_type,
                                use_contextual_anchor=False,
                            )
                            if stats:
                                stats['qa_flag'] = 'contextual_fallback_raw'

                        if stats:
                            upsert_sat_obs(db, fid, d, 'landsat', stats)
                except Exception as exc:
                    logger.warning('Landsat ingest skipped for field=%s: %s', fid, exc)
            else:
                logger.info('Landsat ingest disabled by config for field=%s', fid)

            db.commit()
    finally:
        db.close()


if __name__ == '__main__':
    run_ingest()
    print('Satellite observation ingest complete')
