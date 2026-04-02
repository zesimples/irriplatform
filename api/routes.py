from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse, Response
from geoalchemy2 import WKTElement
import json

from sqlalchemy import and_, desc, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from core.config import settings
from api.layer_routes import router as layer_router
from api.schemas import (
    DailySeriesRow,
    FarmDashboardOverview,
    FarmFieldHealthRow,
    FieldCreate,
    FieldDashboardOverview,
    FieldResponse,
    IrrigationEventCreate,
    QaStatusCounts,
    RecommendationResponse,
    DashboardKpis,
    RsSeriesResponse,
    RsSeriesRow,
)
from api.security import ActorContext, enforce_actor_farm_scope, require_roles, scoped_farm_id
from core.observability import APP_METRICS
from database.session import get_db
from models import ETResult, Field, IrrigationEvent, Recommendation, SatelliteObservation, WaterBalanceDaily, WeatherDaily
from orchestration.prefect_runner import get_flow_run_logs, get_flow_run_status, trigger_field_pipeline_deployment
from remote_sensing.sentinelhub import SentinelHubAdapter
from workers.daily_compute import run_daily
from workers.ingest_satellite_observations import run_ingest
from workers.map_layer_prep import get_job as get_map_layer_prep_job, start_prepare_layers_job

router = APIRouter()
_FRONTEND_DIR = Path(__file__).resolve().parents[1] / 'frontend'


MAP_BASEMAPS = [
    {
        'id': 'standard',
        'title': 'Standard',
        'kind': 'base',
        'tile_url': 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
        'attribution': '&copy; OpenStreetMap contributors',
        'max_zoom': 19,
    },
    {
        'id': 'satellite',
        'title': 'Satellite',
        'kind': 'base',
        'tile_url': 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        'attribution': 'Tiles &copy; Esri',
        'max_zoom': 20,
    },
    {
        'id': 'streets',
        'title': 'Streets',
        'kind': 'overlay',
        'tile_url': 'https://{s}.basemaps.cartocdn.com/light_only_labels/{z}/{x}/{y}{r}.png',
        'attribution': '&copy; OpenStreetMap &copy; CARTO',
        'max_zoom': 20,
        'default_visible': True,
    },
]

MAP_LAYERS = [
    {
        'id': 'ndvi',
        'title': 'NDVI',
        'source_layer': 'ndvi',
        'default_visible': True,
        'default_opacity': 0.82,
        'description': 'Primary vigor signal.',
        'type': 'gradient',
        'min_label': 'Bare / weak',
        'max_label': 'Dense / healthy',
        'gradient': 'linear-gradient(90deg, #7f1d1d 0%, #d73027 14%, #fc8d59 28%, #fee08b 42%, #d9ef8b 58%, #66bd63 72%, #1a9850 86%, #2c7fb8 100%)',
    },
    {
        'id': 'ndmi',
        'title': 'NDMI',
        'source_layer': 'ndmi',
        'default_visible': False,
        'default_opacity': 0.78,
        'description': 'Moisture status indicator.',
        'type': 'gradient',
        'min_label': 'Drier',
        'max_label': 'Wetter',
        'gradient': 'linear-gradient(90deg, #a50026 0%, #ef623f 18%, #fee08b 34%, #abdda4 52%, #66c2a5 70%, #3288bd 86%, #2b54a5 100%)',
        'tags': ['9-step classed', 'moisture contrast'],
        'tag_colors': ['#f97316', '#38bdf8'],
    },
    {
        'id': 'sm',
        'title': 'SM Proxy',
        'source_layer': 'sm',
        'default_visible': False,
        'default_opacity': 0.75,
        'description': '0..1 soil moisture proxy map.',
        'type': 'gradient',
        'min_label': 'Drier',
        'max_label': 'Wetter',
        'gradient': 'linear-gradient(90deg, #5c341f 0%, #8c510a 18%, #dfc27d 36%, #f6e8c3 52%, #a6d96a 70%, #1a9641 86%, #006d2c 100%)',
    },
    {
        'id': 'ndre',
        'title': 'NDRE',
        'source_layer': 'ndre',
        'default_visible': False,
        'default_opacity': 0.70,
        'description': 'Red-edge crop response indicator.',
        'type': 'gradient',
        'min_label': 'Stressed',
        'max_label': 'High chlorophyll',
        'gradient': 'linear-gradient(90deg, #67001f 0%, #b2182b 14%, #ef8a62 30%, #fddbc7 46%, #e6f5a9 62%, #78c679 78%, #238443 100%)',
    },
    {
        'id': 'evi',
        'title': 'EVI',
        'source_layer': 'evi',
        'default_visible': False,
        'default_opacity': 0.70,
        'description': 'Enhanced vegetation index.',
        'type': 'gradient',
        'min_label': 'Low biomass',
        'max_label': 'High biomass',
        'gradient': 'linear-gradient(90deg, #313695 0%, #4575b4 14%, #74add1 30%, #abd9e9 46%, #e0f3f8 62%, #c7e9b4 78%, #41ab5d 100%)',
    },
    {
        'id': 'dmp',
        'title': 'Dry Matter Production',
        'source_layer': 'dmp',
        'default_visible': False,
        'default_opacity': 0.72,
        'description': 'Copernicus BYOC dry matter production raster.',
        'type': 'gradient',
        'min_label': 'Low DMP',
        'max_label': 'High DMP',
        'gradient': 'linear-gradient(90deg, #440154 0%, #482777 16%, #3f4a8a 33%, #2c718e 50%, #21908d 66%, #5dc863 82%, #fde725 100%)',
        'tags': ['Native 300m', 'Dekadal (10-day)', '9-step contrast'],
        'tag_colors': ['#f59e0b', '#6366f1', '#22c55e'],
    },
    {
        'id': 'dmp_proxy',
        'title': 'DMP Proxy (High-Res)',
        'source_layer': 'dmp_proxy',
        'default_visible': False,
        'default_opacity': 0.80,
        'description': 'Sentinel-2 high-resolution productivity proxy (10–20m).',
        'type': 'gradient',
        'min_label': 'Lower productivity',
        'max_label': 'Higher productivity',
        'gradient': 'linear-gradient(90deg, #440154 0%, #482777 16%, #3f4a8a 33%, #2c718e 50%, #21908d 66%, #5dc863 82%, #fde725 100%)',
        'tags': ['S2 10–20m', 'Derived proxy', 'DMP-calibrated when available'],
        'tag_colors': ['#22c55e', '#6366f1', '#f59e0b'],
    },
]


@router.get('/ops/job-monitor')
def ops_job_monitor():
    return FileResponse(str(_FRONTEND_DIR / 'job_monitor.html'))


@router.get('/ops/dashboard')
def ops_dashboard():
    return FileResponse(str(_FRONTEND_DIR / 'dashboard.html'))


@router.get('/ops/metrics')
def ops_metrics():
    return APP_METRICS.snapshot()


@router.get('/ops/metrics.prom', response_class=PlainTextResponse)
def ops_metrics_prometheus():
    return PlainTextResponse(APP_METRICS.render_prometheus(), media_type='text/plain; version=0.0.4')


def _date_range(from_day: str | None, to_day: str | None) -> tuple[date, date]:
    d1 = date.today()
    d0 = d1 - timedelta(days=29)
    if from_day:
        d0 = date.fromisoformat(from_day)
    if to_day:
        d1 = date.fromisoformat(to_day)
    if d0 > d1:
        raise HTTPException(status_code=400, detail='from_day must be <= to_day')
    return d0, d1


def _map_daily_rows(rows) -> list[DailySeriesRow]:
    out: list[DailySeriesRow] = []
    for et, wb, wx in rows:
        out.append(
            DailySeriesRow(
                day=et.day,
                et0_mm=wx.et0_mm,
                et0_source=getattr(wx, 'et0_source', None),
                weather_qa_flag=getattr(wx, 'qa_flag', None),
                eta_mm=et.eta_mm,
                kc_act=et.kc_act,
                etf=et.etf,
                et_source=et.source_mode,
                eta_engine_version=getattr(et, 'eta_engine_version', None),
                etf_thermal=getattr(et, 'etf_thermal', None),
                etf_proxy=getattr(et, 'etf_proxy', None),
                interp_distance_days=getattr(et, 'interp_distance_days', None),
                nearest_thermal_day=getattr(et, 'nearest_thermal_day', None),
                days_since_clear_thermal=getattr(et, 'days_since_clear_thermal', None),
                thermal_valid_frac=getattr(et, 'thermal_valid_frac', None),
                thermal_anchor_spread_c=getattr(et, 'thermal_anchor_spread_c', None),
                signal_agreement=getattr(et, 'signal_agreement', None),
                weather_ok=getattr(et, 'weather_ok', None),
                confidence_components=getattr(et, 'confidence_components', None),
                confidence_score=et.confidence_score,
                confidence_score_raw=getattr(et, 'confidence_score_raw', None),
                uncertainty_penalty=getattr(et, 'uncertainty_penalty', None),
                qa_status=getattr(et, 'qa_status', None),
                qa_flags=getattr(et, 'qa_flags', None),
                dr_mm=wb.dr_mm,
                taw_mm=wb.taw_mm,
                raw_mm=wb.raw_mm,
                rain_mm=wx.rain_mm,
                peff_mm=wb.peff_mm,
                ieff_mm=wb.ieff_mm,
                deep_perc_mm=getattr(wb, 'deep_perc_mm', None),
                depletion_frac=getattr(wb, 'depletion_frac', None),
                wb_explanation=getattr(wb, 'wb_explanation', None),
                stress_level=wb.stress_level,
            )
        )
    return out


def _field_or_404(db: Session, field_id: int) -> Field:
    field = db.scalar(select(Field).where(Field.id == field_id))
    if not field:
        raise HTTPException(status_code=404, detail='Field not found')
    return field


def _geojson_bounds(geom: dict) -> list[float] | None:
    points: list[tuple[float, float]] = []
    gtype = (geom or {}).get('type')
    coords = (geom or {}).get('coordinates') or []

    if gtype == 'Polygon':
        for ring in coords:
            for c in ring:
                if isinstance(c, list) and len(c) >= 2:
                    points.append((float(c[0]), float(c[1])))
    elif gtype == 'MultiPolygon':
        for poly in coords:
            for ring in poly:
                for c in ring:
                    if isinstance(c, list) and len(c) >= 2:
                        points.append((float(c[0]), float(c[1])))

    if not points:
        return None

    min_lon = min(p[0] for p in points)
    min_lat = min(p[1] for p in points)
    max_lon = max(p[0] for p in points)
    max_lat = max(p[1] for p in points)
    return [min_lon, min_lat, max_lon, max_lat]


@router.get('/health')
def health():
    return {'ok': True, 'service': 'irri-platform-api'}


@router.get('/ops/data-sources')
def ops_data_sources():
    return {
        'ok': True,
        'landsat_enabled': bool(settings.enable_landsat),
        'sentinelhub_configured': bool(settings.sentinelhub_client_id and settings.sentinelhub_client_secret),
    }


@router.get('/dashboard/map/config')
def dashboard_map_config(
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
):
    return {
        'ok': True,
        'basemaps': MAP_BASEMAPS,
        'layers': MAP_LAYERS,
        'default_basemap': 'standard',
    }


@router.get('/dashboard/fields/{field_id}/layer-manifest')
def field_layer_manifest(
    field_id: int,
    from_day: str | None = None,
    to_day: str | None = None,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    d0, d1 = _date_range(from_day, to_day)
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    rows = db.scalars(
        select(SatelliteObservation)
        .where(
            and_(
                SatelliteObservation.field_id == field_id,
                SatelliteObservation.sensor == 's2',
                SatelliteObservation.day >= d0,
                SatelliteObservation.day <= d1,
            )
        )
        .order_by(SatelliteObservation.day.asc())
    ).all()

    days = [r.day.isoformat() for r in rows]
    return {
        'ok': True,
        'field_id': field_id,
        'from_day': d0,
        'to_day': d1,
        'days': days,
        'latest_day': days[-1] if days else None,
        'layer_sources': sorted({item['source_layer'] for item in MAP_LAYERS}),
    }


@router.post('/jobs/map-layer-prep/{field_id}')
def start_map_layer_prep(
    field_id: int,
    day: str,
    actor: ActorContext = Depends(require_roles('manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    job_id = start_prepare_layers_job(field_id=field_id, requested_day=day, layers=sorted({x['source_layer'] for x in MAP_LAYERS}))
    return {'ok': True, 'job_id': job_id, 'field_id': field_id, 'day': day}


@router.get('/jobs/map-layer-prep/{job_id}')
def map_layer_prep_status(
    job_id: str,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
):
    job = get_map_layer_prep_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail='Map layer prep job not found')
    return {'ok': True, **job}


@router.post('/fields', response_model=FieldResponse)
def create_field(
    payload: FieldCreate,
    actor: ActorContext = Depends(require_roles('manager', 'admin')),
    db: Session = Depends(get_db),
):
    enforce_actor_farm_scope(actor, payload.farm_id)

    try:
        obj = Field(
            name=payload.name,
            farm_id=payload.farm_id,
            crop_type=payload.crop_type,
            soil_type=payload.soil_type,
            area_ha=payload.area_ha,
            geom=WKTElement(payload.geom_wkt, srid=4326),
        )
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return FieldResponse(
            id=obj.id,
            name=obj.name,
            farm_id=obj.farm_id,
            crop_type=obj.crop_type,
            soil_type=obj.soil_type,
            area_ha=obj.area_ha,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=f'Field creation failed: {exc.__class__.__name__}: {exc}') from exc


@router.get('/fields')
def list_fields(
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    q = select(Field)
    farm_scope = scoped_farm_id(actor, None)
    if farm_scope:
        q = q.where(Field.farm_id == farm_scope)
    rows = db.scalars(q.order_by(Field.id.desc()).limit(200)).all()
    return [
        FieldResponse(
            id=r.id,
            name=r.name,
            farm_id=r.farm_id,
            crop_type=r.crop_type,
            soil_type=r.soil_type,
            area_ha=r.area_ha,
        )
        for r in rows
    ]


@router.post('/fields/{field_id}/irrigation-events')
def add_irrigation_event(
    field_id: int,
    payload: IrrigationEventCreate,
    actor: ActorContext = Depends(require_roles('manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    db.add(
        IrrigationEvent(
            field_id=field_id,
            day=payload.day,
            mm=payload.mm,
            efficiency=payload.efficiency,
            source=payload.source,
            note=payload.note,
        )
    )
    db.commit()
    return {'ok': True}


@router.post('/jobs/ingest-satellite/{field_id}')
def ingest_satellite(
    field_id: int,
    actor: ActorContext = Depends(require_roles('manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)
    run_ingest(field_id=field_id)
    return {'ok': True, 'field_id': field_id}


@router.post('/jobs/recompute-field/{field_id}')
def recompute_field(
    field_id: int,
    actor: ActorContext = Depends(require_roles('manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)
    run_daily(field_id=field_id)
    return {'ok': True, 'field_id': field_id}


@router.post('/jobs/pipeline-field/{field_id}')
async def pipeline_field(
    field_id: int,
    days_back: int = 45,
    days_forward: int = 7,
    allow_fallback: bool = True,
    actor: ActorContext = Depends(require_roles('manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)
    try:
        run_id = await trigger_field_pipeline_deployment(field_id=field_id, days_back=days_back, days_forward=days_forward)
        return {'ok': True, 'field_id': field_id, 'pipeline': 'prefect-async', 'flow_run_id': run_id}
    except Exception as exc:
        if not allow_fallback:
            raise HTTPException(status_code=500, detail=f'Failed to trigger Prefect deployment: {exc}') from exc

        # Graceful local fallback
        run_ingest(field_id=field_id, days_back=days_back)
        run_daily(field_id=field_id, days_back=days_back, days_forward=days_forward)
        return {
            'ok': True,
            'field_id': field_id,
            'pipeline': 'local-sync-fallback',
            'flow_run_id': None,
            'warning': f'Prefect unavailable, executed local fallback: {exc}',
        }


@router.get('/jobs/pipeline-runs/{flow_run_id}')
async def pipeline_run_status(
    flow_run_id: str,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
):
    try:
        status = await get_flow_run_status(flow_run_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f'Flow run not found or Prefect unavailable: {exc}') from exc
    return {'ok': True, **status}


@router.get('/jobs/pipeline-runs/{flow_run_id}/logs')
async def pipeline_run_logs(
    flow_run_id: str,
    limit: int = 200,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
):
    try:
        out = await get_flow_run_logs(flow_run_id=flow_run_id, limit=max(1, min(1000, int(limit))))
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f'Unable to fetch flow run logs: {exc}') from exc
    return {'ok': True, **out}


@router.get('/fields/{field_id}/timeseries')
def field_timeseries(
    field_id: int,
    from_day: str,
    to_day: str,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    d0 = date.fromisoformat(from_day)
    d1 = date.fromisoformat(to_day)

    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    rows = db.execute(
        select(ETResult, WaterBalanceDaily, WeatherDaily)
        .join(WaterBalanceDaily, and_(WaterBalanceDaily.field_id == ETResult.field_id, WaterBalanceDaily.day == ETResult.day))
        .join(WeatherDaily, and_(WeatherDaily.field_id == ETResult.field_id, WeatherDaily.day == ETResult.day))
        .where(
            and_(
                ETResult.field_id == field_id,
                ETResult.day >= d0,
                ETResult.day <= d1,
            )
        )
        .order_by(ETResult.day.asc())
    ).all()

    return _map_daily_rows(rows)


@router.get('/dashboard/fields/{field_id}/rs-series', response_model=RsSeriesResponse)
def field_rs_series(
    field_id: int,
    from_day: str | None = None,
    to_day: str | None = None,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    d0, d1 = _date_range(from_day, to_day)
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    rows = db.scalars(
        select(SatelliteObservation)
        .where(
            and_(
                SatelliteObservation.field_id == field_id,
                SatelliteObservation.sensor == 's2',
                SatelliteObservation.day >= d0,
                SatelliteObservation.day <= d1,
            )
        )
        .order_by(SatelliteObservation.day.asc())
    ).all()

    return RsSeriesResponse(
        field_id=field_id,
        from_day=d0,
        to_day=d1,
        rows=[
            RsSeriesRow(
                day=r.day,
                ndvi_p50=r.ndvi_p50,
                ndre_p50=r.ndre_p50,
                ndmi_p50=getattr(r, 'ndmi_p50', None),
                sm_proxy_p50=getattr(r, 'sm_proxy_p50', None),
                cloud_frac=r.cloud_frac,
                valid_frac=r.valid_frac,
            )
            for r in rows
        ],
    )


@router.get('/dashboard/fields/{field_id}/geometry')
def field_geometry(
    field_id: int,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    gj = db.scalar(select(func.ST_AsGeoJSON(Field.geom)).where(Field.id == field_id))
    if not gj:
        raise HTTPException(status_code=404, detail='Field geometry not found')

    geom = json.loads(gj)
    return {
        'field_id': field_id,
        'geometry': geom,
        'bbox': _geojson_bounds(geom),
    }


@router.get('/dashboard/fields/{field_id}/s2-layer')
def field_s2_layer_png(
    field_id: int,
    day: str,
    layer: str = 'ndvi',
    auto_contrast: bool = False,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    if layer not in {'ndvi', 'ndmi', 'sm', 'ndre', 'evi', 'dmp', 'dmp_proxy'}:
        raise HTTPException(status_code=400, detail='layer must be ndvi|ndmi|sm|ndre|evi|dmp|dmp_proxy')

    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)
    gj = db.scalar(select(func.ST_AsGeoJSON(Field.geom)).where(Field.id == field_id))
    if not gj:
        raise HTTPException(status_code=404, detail='Field geometry not found')

    adapter = SentinelHubAdapter()
    content = adapter.render_layer_png(
        json.loads(gj),
        date.fromisoformat(day),
        layer=layer,
        auto_contrast=auto_contrast,
    )
    if content is None:
        raise HTTPException(status_code=404, detail='No S2 layer available for this date')

    return Response(content=content, media_type='image/png')


@router.get('/dashboard/fields/{field_id}/overview', response_model=FieldDashboardOverview)
def field_dashboard_overview(
    field_id: int,
    from_day: str | None = None,
    to_day: str | None = None,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    d0, d1 = _date_range(from_day, to_day)

    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    rows = db.execute(
        select(ETResult, WaterBalanceDaily, WeatherDaily)
        .join(WaterBalanceDaily, and_(WaterBalanceDaily.field_id == ETResult.field_id, WaterBalanceDaily.day == ETResult.day))
        .join(WeatherDaily, and_(WeatherDaily.field_id == ETResult.field_id, WeatherDaily.day == ETResult.day))
        .where(
            and_(
                ETResult.field_id == field_id,
                ETResult.day >= d0,
                ETResult.day <= d1,
            )
        )
        .order_by(ETResult.day.asc())
    ).all()
    series = _map_daily_rows(rows)

    qa_counts = {'ok': 0, 'watch': 0, 'poor': 0, 'critical': 0}
    for r in series:
        key = (r.qa_status or '').lower()
        if key in qa_counts:
            qa_counts[key] += 1

    irrigation = db.scalars(
        select(IrrigationEvent).where(
            and_(
                IrrigationEvent.field_id == field_id,
                IrrigationEvent.day >= d0,
                IrrigationEvent.day <= d1,
            )
        )
    ).all()
    irrigation_eff_sum = sum(float(i.mm) * float(i.efficiency) for i in irrigation)

    latest_rec = db.scalar(
        select(Recommendation)
        .where(Recommendation.field_id == field_id)
        .order_by(desc(Recommendation.day), desc(Recommendation.id))
        .limit(1)
    )
    rec = None
    if latest_rec:
        rec = RecommendationResponse(
            field_id=latest_rec.field_id,
            day=latest_rec.day,
            recommended_mm=latest_rec.recommended_mm,
            suggested_date=latest_rec.suggested_date,
            priority=latest_rec.priority,
            reason=latest_rec.reason,
            confidence_score=latest_rec.confidence_score,
            strategy_code=getattr(latest_rec, 'strategy_code', None),
            trigger=getattr(latest_rec, 'trigger', None),
            target_refill_fraction=getattr(latest_rec, 'target_refill_fraction', None),
            target_depletion_mm=getattr(latest_rec, 'target_depletion_mm', None),
            gross_depth_mm=getattr(latest_rec, 'gross_depth_mm', None),
            net_depth_mm=getattr(latest_rec, 'net_depth_mm', None),
            explanation=getattr(latest_rec, 'explanation', None),
        )

    latest_row = series[-1] if series else None

    conf_avg = round(sum(r.confidence_score for r in series) / len(series), 2) if series else None
    conf_raw_vals = [r.confidence_score_raw for r in series if r.confidence_score_raw is not None]
    conf_raw_avg = round(sum(conf_raw_vals) / len(conf_raw_vals), 2) if conf_raw_vals else None
    penalty_vals = [r.uncertainty_penalty for r in series if r.uncertainty_penalty is not None]
    penalty_avg = round(sum(penalty_vals) / len(penalty_vals), 4) if penalty_vals else None

    return FieldDashboardOverview(
        field=FieldResponse(
            id=field.id,
            name=field.name,
            farm_id=field.farm_id,
            crop_type=field.crop_type,
            soil_type=field.soil_type,
            area_ha=field.area_ha,
        ),
        from_day=d0,
        to_day=d1,
        generated_at=datetime.now(timezone.utc),
        kpis=DashboardKpis(
            et0_sum_mm=round(sum(r.et0_mm for r in series), 2),
            eta_sum_mm=round(sum(r.eta_mm for r in series), 2),
            rain_sum_mm=round(sum(r.rain_mm for r in series), 2),
            irrigation_eff_sum_mm=round(irrigation_eff_sum, 2),
            dr_latest_mm=(latest_row.dr_mm if latest_row else None),
            taw_latest_mm=(latest_row.taw_mm if latest_row else None),
            raw_latest_mm=(latest_row.raw_mm if latest_row else None),
            confidence_avg=conf_avg,
            confidence_raw_avg=conf_raw_avg,
            uncertainty_penalty_avg=penalty_avg,
            qa_status_counts=QaStatusCounts(**qa_counts),
        ),
        latest_recommendation=rec,
        series=series,
    )


@router.get('/dashboard/farms/{farm_id}/overview', response_model=FarmDashboardOverview)
def farm_dashboard_overview(
    farm_id: str,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    farm_id = scoped_farm_id(actor, farm_id) or farm_id
    fields = db.scalars(select(Field).where(Field.farm_id == farm_id).order_by(Field.id.asc())).all()

    qa_counts = {'ok': 0, 'watch': 0, 'poor': 0, 'critical': 0}
    priority_counts: dict[str, int] = {}
    out: list[FarmFieldHealthRow] = []

    for f in fields:
        et = db.scalar(
            select(ETResult)
            .where(ETResult.field_id == f.id)
            .order_by(desc(ETResult.day), desc(ETResult.id))
            .limit(1)
        )
        wb = db.scalar(
            select(WaterBalanceDaily)
            .where(WaterBalanceDaily.field_id == f.id)
            .order_by(desc(WaterBalanceDaily.day), desc(WaterBalanceDaily.id))
            .limit(1)
        )
        rec = db.scalar(
            select(Recommendation)
            .where(Recommendation.field_id == f.id)
            .order_by(desc(Recommendation.day), desc(Recommendation.id))
            .limit(1)
        )

        qa_status = getattr(et, 'qa_status', None) if et else None
        if qa_status and qa_status in qa_counts:
            qa_counts[qa_status] += 1

        if rec and rec.priority:
            priority_counts[rec.priority] = priority_counts.get(rec.priority, 0) + 1

        out.append(
            FarmFieldHealthRow(
                field_id=f.id,
                field_name=f.name,
                crop_type=f.crop_type,
                area_ha=f.area_ha,
                latest_day=(et.day if et else None),
                qa_status=qa_status,
                confidence_score=(et.confidence_score if et else None),
                dr_mm=(wb.dr_mm if wb else None),
                recommendation_mm=(rec.recommended_mm if rec else None),
                recommendation_priority=(rec.priority if rec else None),
            )
        )

    return FarmDashboardOverview(
        farm_id=farm_id,
        generated_at=datetime.now(timezone.utc),
        fields_total=len(fields),
        qa_status_counts=QaStatusCounts(**qa_counts),
        priority_counts=priority_counts,
        fields=out,
    )


@router.get('/fields/{field_id}/recommendation/latest', response_model=RecommendationResponse)
def latest_recommendation(
    field_id: int,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    rec = db.scalar(
        select(Recommendation)
        .where(Recommendation.field_id == field_id)
        .order_by(desc(Recommendation.day), desc(Recommendation.id))
        .limit(1)
    )
    if not rec:
        raise HTTPException(status_code=404, detail='No recommendation found')

    return RecommendationResponse(
        field_id=rec.field_id,
        day=rec.day,
        recommended_mm=rec.recommended_mm,
        suggested_date=rec.suggested_date,
        priority=rec.priority,
        reason=rec.reason,
        confidence_score=rec.confidence_score,
        strategy_code=getattr(rec, 'strategy_code', None),
        trigger=getattr(rec, 'trigger', None),
        target_refill_fraction=getattr(rec, 'target_refill_fraction', None),
        target_depletion_mm=getattr(rec, 'target_depletion_mm', None),
        gross_depth_mm=getattr(rec, 'gross_depth_mm', None),
        net_depth_mm=getattr(rec, 'net_depth_mm', None),
        explanation=getattr(rec, 'explanation', None),
    )


router.include_router(layer_router)
