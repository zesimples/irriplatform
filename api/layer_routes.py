from __future__ import annotations

import json
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, desc, func, select
from sqlalchemy.orm import Session

from api.layer_schemas import FieldLayerValueResponse, LayerDefinitionResponse, LayerMapResponse
from api.security import ActorContext, enforce_actor_farm_scope, require_roles
from database.session import get_db
from models import ETResult, Field, FieldLayerCurrent, FieldLayerTimeseries, LayerDefinition, LayerRun, RasterAsset, SatelliteObservation, WaterBalanceDaily, WeatherDaily
from services.layer_registry import sync_layer_registry
from services.dry_matter_provider import DryMatterRasterProductProvider
from services.soil_moisture_probe import build_probe_calibration
from workers.layer_jobs import (
    compute_eta_layer,
    compute_uniformity_layer,
    compute_dry_matter_proxy_highres,
    extract_soil_moisture,
    ingest_dry_matter_product,
    run_leaf_n_model,
    sync_weather_layer,
    update_soil_carbon_baseline,
    update_soil_carbon_sequestration_estimate,
)


router = APIRouter()
_RECOMPUTE_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix='layer-recompute')


def _geom_bbox_wgs84(geom: dict | None) -> list[float] | None:
    points: list[tuple[float, float]] = []
    g = geom or {}
    gtype = g.get('type')
    coords = g.get('coordinates') or []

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


def _bbox_intersects(a: list[float] | None, b: list[float] | None) -> bool:
    if not a or not b or len(a) < 4 or len(b) < 4:
        return False
    a_minx, a_miny, a_maxx, a_maxy = a[:4]
    b_minx, b_miny, b_maxx, b_maxy = b[:4]
    return not (a_maxx < b_minx or b_maxx < a_minx or a_maxy < b_miny or b_maxy < a_miny)


def _parse_asset_bbox(bounds: str | None) -> list[float] | None:
    if not bounds:
        return None
    try:
        arr = json.loads(bounds)
        if isinstance(arr, list) and len(arr) >= 4:
            return [float(arr[0]), float(arr[1]), float(arr[2]), float(arr[3])]
    except Exception:
        return None
    return None


def _derive_status(value: float | None, quality_flags: str | None, provenance: str | None, experimental: bool) -> tuple[str, str | None]:
    q = (quality_flags or '').lower()
    p = (provenance or '').lower()

    if 'provider_not_connected' in q or 'provider_disabled' in q:
        return 'PROVIDER_NOT_CONNECTED', quality_flags
    if 'source_input_missing' in q or 'no_overlap' in q or 'all_masked' in q:
        return 'SOURCE_INPUT_MISSING', quality_flags
    if 'failed' in q or 'error' in q:
        return 'COMPUTATION_FAILED', quality_flags
    if experimental and ('unavailable' in q or 'not_calibrated' in p or value is None):
        return 'EXPERIMENTAL_UNAVAILABLE', quality_flags or provenance
    if value is None:
        return 'READY_NO_DATA_YET', quality_flags or provenance
    return 'READY_WITH_DATA', None


def _field_or_404(db: Session, field_id: int) -> Field:
    field = db.scalar(select(Field).where(Field.id == field_id))
    if not field:
        raise HTTPException(status_code=404, detail='Field not found')
    return field


def _aggregate_series(values: list[FieldLayerValueResponse], aggregation: str) -> list[FieldLayerValueResponse]:
    if aggregation == 'raw' or not values:
        for v in values:
            if v.aggregation_type is None:
                v.aggregation_type = 'raw_10d' if v.layer_key == 'dry_matter_production' else 'raw'
            if v.periods_included is None:
                v.periods_included = 1
        return values

    bucketed: dict[str, list[FieldLayerValueResponse]] = {}
    for v in values:
        if v.timestamp is None:
            continue
        ts = v.timestamp
        if aggregation == 'last_10_day_sum':
            key = f"{ts.year}-d{(ts.timetuple().tm_yday // 10):03d}"
        elif aggregation == 'monthly_sum':
            key = f'{ts.year}-{ts.month:02d}'
        elif aggregation == 'seasonal_sum':
            season_year = ts.year if ts.month >= 10 else ts.year - 1
            key = f'{season_year}-season'
        else:
            return values
        bucketed.setdefault(key, []).append(v)

    out: list[FieldLayerValueResponse] = []
    for _, rows in sorted(bucketed.items(), key=lambda x: x[0]):
        base = rows[-1]
        total = sum(r.value or 0.0 for r in rows)
        out.append(
            FieldLayerValueResponse(
                field_id=base.field_id,
                layer_key=base.layer_key,
                value=total,
                unit=base.unit,
                timestamp=base.timestamp,
                trust_classification=base.trust_classification,
                confidence=base.confidence,
                experimental_flag=base.experimental_flag,
                provenance=f'{base.provenance};aggregation={aggregation}' if base.provenance else f'aggregation={aggregation}',
                quality_flags=base.quality_flags,
                aggregation_type=aggregation,
                periods_included=len(rows),
            )
        )
    return out


def _current_fallback(db: Session, field_id: int, layer_key: str) -> FieldLayerValueResponse | None:
    ts = datetime.now(timezone.utc)
    if layer_key == 'eta':
        row = db.scalar(select(ETResult).where(ETResult.field_id == field_id).order_by(desc(ETResult.day)).limit(1))
        if not row:
            return None
        status, status_reason = _derive_status(row.eta_mm, row.qa_flags, f'source_mode={row.source_mode};engine={row.eta_engine_version}', False)
        return FieldLayerValueResponse(
            field_id=field_id,
            layer_key='eta',
            value=row.eta_mm,
            unit='mm/day',
            timestamp=datetime.combine(row.day, datetime.min.time(), tzinfo=timezone.utc),
            trust_classification='DERIVED_MODEL',
            confidence=row.confidence_score,
            experimental_flag=False,
            provenance=f'source_mode={row.source_mode};engine={row.eta_engine_version}',
            quality_flags=row.qa_flags,
            status=status,
            status_reason=status_reason,
        )

    if layer_key == 'et0':
        row = db.scalar(select(WeatherDaily).where(WeatherDaily.field_id == field_id).order_by(desc(WeatherDaily.day)).limit(1))
        if not row:
            return None
        completeness = 'complete' if row.qa_flag == 'ok' else 'incomplete'
        prov = f'weather_provider=openmeteo;et0_source={row.et0_source};completeness={completeness}'
        status, status_reason = _derive_status(row.et0_mm, row.qa_flag, prov, False)
        return FieldLayerValueResponse(
            field_id=field_id,
            layer_key='et0',
            value=row.et0_mm,
            unit='mm/day',
            timestamp=datetime.combine(row.day, datetime.min.time(), tzinfo=timezone.utc),
            trust_classification='EXTERNAL_PRODUCT',
            confidence=95.0 if row.qa_flag == 'ok' else 70.0,
            experimental_flag=False,
            provenance=prov,
            quality_flags=row.qa_flag,
            status=status,
            status_reason=status_reason,
        )

    if layer_key == 'soil_moisture_external':
        row = db.scalar(
            select(SatelliteObservation)
            .where(and_(SatelliteObservation.field_id == field_id, SatelliteObservation.sensor == 's2'))
            .order_by(desc(SatelliteObservation.day))
            .limit(1)
        )
        if not row:
            return None
        val = None if row.sm_proxy_p50 is None else max(0.0, min(100.0, row.sm_proxy_p50 * 100.0))
        confidence = None if row.valid_frac is None else max(0.0, min(100.0, row.valid_frac * 100.0))
        prov = 'dataset=sentinel2_ndmi_proxy;note=external_soil_moisture_estimate'
        status, status_reason = _derive_status(val, row.qa_flag, prov, False)
        return FieldLayerValueResponse(
            field_id=field_id,
            layer_key='soil_moisture_external',
            value=val,
            unit='% vol',
            timestamp=datetime.combine(row.day, datetime.min.time(), tzinfo=timezone.utc),
            trust_classification='EXTERNAL_PRODUCT',
            confidence=confidence,
            experimental_flag=False,
            provenance=prov,
            quality_flags=row.qa_flag,
            status=status,
            status_reason=status_reason,
        )

    if layer_key == 'rootzone_water_balance_estimate':
        row = db.scalar(select(WaterBalanceDaily).where(WaterBalanceDaily.field_id == field_id).order_by(desc(WaterBalanceDaily.day)).limit(1))
        if not row:
            return None
        depletion_pct = None if row.depletion_frac is None else max(0.0, min(100.0, row.depletion_frac * 100.0))
        prov = 'model=water_balance_engine;note=internal_rootzone_estimate'
        status, status_reason = _derive_status(depletion_pct, row.stress_level, prov, False)
        return FieldLayerValueResponse(
            field_id=field_id,
            layer_key='rootzone_water_balance_estimate',
            value=depletion_pct,
            unit='% depletion',
            timestamp=datetime.combine(row.day, datetime.min.time(), tzinfo=timezone.utc),
            trust_classification='DERIVED_MODEL',
            confidence=80.0,
            experimental_flag=False,
            provenance=prov,
            quality_flags=row.stress_level,
            status=status,
            status_reason=status_reason,
        )

    experimental = layer_key in {'leaf_nitrogen', 'soil_carbon_sequestration_estimate'}
    quality = 'experimental_unavailable' if experimental else 'ready_no_data_yet'
    status, status_reason = _derive_status(None, quality, 'status=unavailable', experimental)
    return FieldLayerValueResponse(
        field_id=field_id,
        layer_key=layer_key,
        value=None,
        unit='-',
        timestamp=ts,
        trust_classification='EXPERIMENTAL_MODEL' if experimental else 'EXTERNAL_PRODUCT',
        confidence=0.0,
        experimental_flag=experimental,
        provenance='status=unavailable',
        quality_flags=quality,
        status=status,
        status_reason=status_reason,
    )


@router.get('/layers', response_model=list[LayerDefinitionResponse])
def list_layers(
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    sync_layer_registry(db)
    db.commit()
    rows = db.scalars(select(LayerDefinition).order_by(LayerDefinition.layer_key.asc())).all()
    return [LayerDefinitionResponse.model_validate(r, from_attributes=True) for r in rows]


@router.get('/layers/{layer_key}', response_model=LayerDefinitionResponse)
def get_layer(
    layer_key: str,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    sync_layer_registry(db)
    db.commit()
    row = db.scalar(select(LayerDefinition).where(LayerDefinition.layer_key == layer_key))
    if not row:
        raise HTTPException(status_code=404, detail='Layer not found')
    return LayerDefinitionResponse.model_validate(row, from_attributes=True)


@router.get('/fields/{field_id}/layers/current', response_model=list[FieldLayerValueResponse])
def get_field_layers_current(
    field_id: int,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    defs = db.scalars(select(LayerDefinition).order_by(LayerDefinition.layer_key.asc())).all()
    if not defs:
        sync_layer_registry(db)
        db.commit()
        defs = db.scalars(select(LayerDefinition).order_by(LayerDefinition.layer_key.asc())).all()

    out: list[FieldLayerValueResponse] = []
    for d in defs:
        cur = db.scalar(
            select(FieldLayerCurrent)
            .where(and_(FieldLayerCurrent.field_id == field_id, FieldLayerCurrent.layer_key == d.layer_key))
            .limit(1)
        )
        if cur:
            status, status_reason = _derive_status(cur.value, cur.quality_flags, cur.provenance, d.experimental_flag)
            out.append(
                FieldLayerValueResponse(
                    field_id=field_id,
                    layer_key=d.layer_key,
                    value=cur.value,
                    unit=cur.unit,
                    timestamp=cur.timestamp,
                    trust_classification=cur.trust_classification,
                    confidence=cur.confidence,
                    experimental_flag=d.experimental_flag,
                    provenance=cur.provenance,
                    quality_flags=cur.quality_flags,
                    status=status,
                    status_reason=status_reason,
                )
            )
            continue

        fb = _current_fallback(db, field_id, d.layer_key)
        if fb:
            out.append(fb)
    return out


@router.get('/fields/{field_id}/layers/{layer_key}/timeseries', response_model=list[FieldLayerValueResponse])
def get_field_layer_timeseries(
    field_id: int,
    layer_key: str,
    aggregation: str = Query(default='raw', pattern='^(raw|last_10_day_sum|monthly_sum|seasonal_sum)$'),
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    d = db.scalar(select(LayerDefinition).where(LayerDefinition.layer_key == layer_key))
    if not d:
        raise HTTPException(status_code=404, detail='Layer not found')

    rows = db.scalars(
        select(FieldLayerTimeseries)
        .where(and_(FieldLayerTimeseries.field_id == field_id, FieldLayerTimeseries.layer_key == layer_key))
        .order_by(FieldLayerTimeseries.timestamp.asc())
    ).all()

    out = []
    for r in rows:
        status, status_reason = _derive_status(r.value, r.quality_flags, r.provenance, d.experimental_flag)
        out.append(
            FieldLayerValueResponse(
                field_id=field_id,
                layer_key=layer_key,
                value=r.value,
                unit=r.unit,
                timestamp=r.timestamp,
                trust_classification=r.trust_classification,
                confidence=r.confidence,
                experimental_flag=d.experimental_flag,
                provenance=r.provenance,
                quality_flags=r.quality_flags,
                status=status,
                status_reason=status_reason,
            )
        )
    return _aggregate_series(out, aggregation)


@router.get('/fields/{field_id}/layers/{layer_key}/latest', response_model=FieldLayerValueResponse)
def get_field_layer_latest(
    field_id: int,
    layer_key: str,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    d = db.scalar(select(LayerDefinition).where(LayerDefinition.layer_key == layer_key))
    if not d:
        raise HTTPException(status_code=404, detail='Layer not found')

    cur = db.scalar(
        select(FieldLayerCurrent)
        .where(and_(FieldLayerCurrent.field_id == field_id, FieldLayerCurrent.layer_key == layer_key))
        .limit(1)
    )
    if cur:
        status, status_reason = _derive_status(cur.value, cur.quality_flags, cur.provenance, d.experimental_flag)
        return FieldLayerValueResponse(
            field_id=field_id,
            layer_key=layer_key,
            value=cur.value,
            unit=cur.unit,
            timestamp=cur.timestamp,
            trust_classification=cur.trust_classification,
            confidence=cur.confidence,
            experimental_flag=d.experimental_flag,
            provenance=cur.provenance,
            quality_flags=cur.quality_flags,
            status=status,
            status_reason=status_reason,
        )

    fb = _current_fallback(db, field_id, layer_key)
    if fb:
        return fb

    raise HTTPException(status_code=404, detail='No layer value available')


@router.get('/fields/{field_id}/layers/{layer_key}/map-metadata', response_model=LayerMapResponse)
def get_field_layer_map_metadata(
    field_id: int,
    layer_key: str,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    d = db.scalar(select(LayerDefinition).where(LayerDefinition.layer_key == layer_key))
    if not d:
        raise HTTPException(status_code=404, detail='Layer not found')

    geom_json = db.scalar(select(func.ST_AsGeoJSON(Field.geom)).where(Field.id == field_id))
    field_bbox = None
    if geom_json:
        try:
            field_bbox = _geom_bbox_wgs84(json.loads(geom_json))
        except Exception:
            field_bbox = None

    assets = db.scalars(
        select(RasterAsset)
        .where(RasterAsset.layer_key == layer_key)
        .order_by(desc(RasterAsset.timestamp))
        .limit(300)
    ).all()

    asset = None
    for candidate in assets:
        cb = _parse_asset_bbox(candidate.bounds)
        if cb is None:
            # Legacy rows without bounds: keep previous behavior so they still surface.
            asset = candidate
            break
        if field_bbox is not None and _bbox_intersects(field_bbox, cb):
            asset = candidate
            break

    if not asset:
        return LayerMapResponse(
            layer_key=layer_key,
            display_name=d.display_name,
            unit=d.unit,
            legend=d.legend_style,
            color_ramp=d.legend_style,
            min_value=None,
            max_value=None,
            timestamp=None,
            confidence=None,
            experimental_flag=d.experimental_flag,
            raster_available=False,
            raster_message='No overlapping raster available for this field',
        )

    metadata = {}
    if asset.band_metadata:
        try:
            metadata = json.loads(asset.band_metadata)
        except Exception:
            metadata = {}

    return LayerMapResponse(
        layer_key=layer_key,
        display_name=d.display_name,
        unit=d.unit,
        legend=d.legend_style,
        color_ramp=d.legend_style,
        min_value=None,
        max_value=None,
        timestamp=asset.timestamp,
        confidence=80.0,
        experimental_flag=d.experimental_flag,
        raster_available=True,
        source_dataset=metadata.get('source_dataset'),
        resolution_m=asset.resolution,
        aggregation_method=metadata.get('native_temporal_resolution'),
        raster_asset_id=asset.asset_id,
        raster_uri=asset.storage_uri,
    )


@router.get('/fields/{field_id}/layers/{layer_key}/map', response_model=LayerMapResponse)
def get_field_layer_map(
    field_id: int,
    layer_key: str,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    return get_field_layer_map_metadata(field_id=field_id, layer_key=layer_key, actor=actor, db=db)


@router.get('/ops/dry-matter/debug-bbox')
def debug_dry_matter_bbox(
    min_lon: float = Query(...),
    min_lat: float = Query(...),
    max_lon: float = Query(...),
    max_lat: float = Query(...),
    days_back: int = Query(default=210, ge=30, le=730),
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
):
    del actor  # RBAC gate only

    if min_lon >= max_lon or min_lat >= max_lat:
        raise HTTPException(status_code=400, detail='invalid_bbox')

    bbox = [min_lon, min_lat, max_lon, max_lat]
    provider = DryMatterRasterProductProvider()
    products = provider.range_for_bbox(bbox, days_back=days_back)

    return {
        'ok': True,
        'provider_enabled': provider.enabled,
        'mode': provider.mode,
        'stac_url': provider.stac_url,
        'collection': provider.collection,
        'bbox': bbox,
        'days_back': days_back,
        'count': len(products),
        'last_error': provider.last_error,
        'latest_timestamp': products[-1].timestamp if products else None,
        'earliest_timestamp': products[0].timestamp if products else None,
        'sample_asset_ids': [p.asset_id for p in products[-5:]],
    }


@router.get('/fields/{field_id}/layers/soil_moisture_external/calibration-debug')
def debug_soil_moisture_calibration(
    field_id: int,
    days_back: int = Query(default=180, ge=30, le=730),
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    calib = build_probe_calibration(db, field_id=field_id, days_back=days_back)
    if calib is None:
        return {
            'ok': True,
            'field_id': field_id,
            'calibration_available': False,
            'message': 'No usable probe calibration found (credentials, mapping, or pair count insufficient).',
        }

    days = sorted(calib.probe_daily_pct.keys())
    return {
        'ok': True,
        'field_id': field_id,
        'calibration_available': True,
        'device_id': calib.device_id,
        'device_name': calib.device_name,
        'sensor_ids': calib.sensor_ids,
        'pairs_count': calib.pairs_count,
        'slope': calib.slope,
        'intercept': calib.intercept,
        'rmse': calib.rmse,
        'r2': calib.r2,
        'probe_days': len(days),
        'probe_day_min': days[0] if days else None,
        'probe_day_max': days[-1] if days else None,
    }


@router.get('/fields/{field_id}/layers/dry_matter_production/debug-source')
def debug_dry_matter_source(
    field_id: int,
    days_back: int = Query(default=210, ge=30, le=730),
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    gj = db.scalar(select(func.ST_AsGeoJSON(Field.geom)).where(Field.id == field_id))
    if not gj:
        raise HTTPException(status_code=400, detail='field_geometry_not_available')

    geom = json.loads(gj)
    coords = geom.get('coordinates', [])
    flat = []
    if geom.get('type') == 'Polygon' and coords:
        flat = coords[0]
    elif geom.get('type') == 'MultiPolygon' and coords and coords[0]:
        flat = coords[0][0]
    if not flat:
        raise HTTPException(status_code=400, detail='invalid_field_geometry')

    lons = [c[0] for c in flat if len(c) >= 2]
    lats = [c[1] for c in flat if len(c) >= 2]
    bbox = [min(lons), min(lats), max(lons), max(lats)]

    provider = DryMatterRasterProductProvider()
    products = provider.range_for_bbox(bbox, days_back=days_back)

    return {
        'ok': True,
        'field_id': field_id,
        'provider_enabled': provider.enabled,
        'mode': provider.mode,
        'stac_url': provider.stac_url,
        'collection': provider.collection,
        'bbox': bbox,
        'days_back': days_back,
        'count': len(products),
        'last_error': provider.last_error,
        'latest_timestamp': products[-1].timestamp if products else None,
        'earliest_timestamp': products[0].timestamp if products else None,
        'sample_asset_ids': [p.asset_id for p in products[-5:]],
    }


@router.post('/fields/{field_id}/layers/{layer_key}/recompute')
def recompute_field_layer(
    field_id: int,
    layer_key: str,
    actor: ActorContext = Depends(require_roles('manager', 'admin')),
    db: Session = Depends(get_db),
):
    field = _field_or_404(db, field_id)
    enforce_actor_farm_scope(actor, field.farm_id)

    d = db.scalar(select(LayerDefinition).where(LayerDefinition.layer_key == layer_key))
    if not d:
        raise HTTPException(status_code=404, detail='Layer not found')

    jobs = {
        'eta': compute_eta_layer,
        'et0': sync_weather_layer,
        'soil_moisture_external': extract_soil_moisture,
        'dry_matter_production': ingest_dry_matter_product,
        'dry_matter_proxy_highres': compute_dry_matter_proxy_highres,
        'uniformity': compute_uniformity_layer,
        'leaf_nitrogen': run_leaf_n_model,
        'soil_organic_carbon_baseline': update_soil_carbon_baseline,
        'soil_carbon_sequestration_estimate': update_soil_carbon_sequestration_estimate,
    }
    job_fn = jobs.get(layer_key)

    run = LayerRun(layer_key=layer_key, field_id=field_id, status='queued', triggered_by='api')
    db.add(run)
    db.commit()
    db.refresh(run)

    if job_fn:
        _RECOMPUTE_EXECUTOR.submit(job_fn, field_id, run.id)

    return {
        'ok': True,
        'field_id': field_id,
        'layer_key': layer_key,
        'run_id': run.id,
        'status': run.status,
    }


@router.get('/layer-runs/{run_id}')
def get_layer_run(
    run_id: int,
    actor: ActorContext = Depends(require_roles('viewer', 'manager', 'admin')),
    db: Session = Depends(get_db),
):
    run = db.scalar(select(LayerRun).where(LayerRun.id == run_id))
    if not run:
        raise HTTPException(status_code=404, detail='Layer run not found')

    return {
        'id': run.id,
        'layer_key': run.layer_key,
        'field_id': run.field_id,
        'status': run.status,
        'triggered_by': run.triggered_by,
        'started_at': run.started_at,
        'finished_at': run.finished_at,
        'error_message': run.error_message,
    }
