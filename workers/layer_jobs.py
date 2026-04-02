from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import and_, desc, func, select

from database.session import SessionLocal
from models import ETResult, Field, FieldLayerCurrent, FieldLayerTimeseries, LayerRun, RasterAsset, SatelliteObservation, WaterBalanceDaily, WeatherDaily
from services.dry_matter_extraction import extract_mean_from_raster_uri, extract_mean_from_sentinelhub_byoc
from services.dry_matter_provider import DryMatterProduct, DryMatterRasterProductProvider
from services.soil_moisture_probe import build_probe_calibration


def _start_run(db, layer_key: str, field_id: int | None, run_id: int | None = None) -> LayerRun:
    if run_id is not None:
        run = db.scalar(select(LayerRun).where(LayerRun.id == run_id))
        if run is None:
            run = LayerRun(id=run_id, layer_key=layer_key, field_id=field_id, status='running', triggered_by='worker')
            db.add(run)
        else:
            run.status = 'running'
            run.error_message = None
        db.commit()
        db.refresh(run)
        return run

    run = LayerRun(layer_key=layer_key, field_id=field_id, status='running', triggered_by='worker')
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _finish_run(db, run: LayerRun, status: str = 'completed', error: str | None = None):
    run.status = status
    run.error_message = error
    run.finished_at = datetime.now(timezone.utc)
    db.add(run)
    db.commit()


def _upsert_value(db, field_id: int, layer_key: str, ts: datetime, value: float | None, unit: str, trust: str, confidence: float | None, provenance: str, quality_flags: str | None, run_id: int):
    cur = db.scalar(
        select(FieldLayerCurrent).where(and_(FieldLayerCurrent.field_id == field_id, FieldLayerCurrent.layer_key == layer_key))
    )
    if not cur:
        cur = FieldLayerCurrent(field_id=field_id, layer_key=layer_key)
        db.add(cur)

    cur.timestamp = ts
    cur.value = value
    cur.unit = unit
    cur.trust_classification = trust
    cur.confidence = confidence
    cur.provenance = provenance
    cur.quality_flags = quality_flags
    cur.run_id = run_id

    row = db.scalar(
        select(FieldLayerTimeseries).where(
            and_(
                FieldLayerTimeseries.field_id == field_id,
                FieldLayerTimeseries.layer_key == layer_key,
                FieldLayerTimeseries.timestamp == ts,
            )
        )
    )
    if not row:
        row = FieldLayerTimeseries(field_id=field_id, layer_key=layer_key, timestamp=ts)
        db.add(row)

    row.value = value
    row.unit = unit
    row.trust_classification = trust
    row.confidence = confidence
    row.provenance = provenance
    row.quality_flags = quality_flags
    row.run_id = run_id


def compute_eta_layer(field_id: int, run_id: int | None = None):
    db = SessionLocal()
    run = _start_run(db, 'eta', field_id, run_id=run_id)
    try:
        row = db.scalar(select(ETResult).where(ETResult.field_id == field_id).order_by(desc(ETResult.day)).limit(1))
        if row:
            ts = datetime.combine(row.day, datetime.min.time(), tzinfo=timezone.utc)
            _upsert_value(db, field_id, 'eta', ts, row.eta_mm, 'mm/day', 'DERIVED_MODEL', row.confidence_score, f'source_mode={row.source_mode}', row.qa_flags, run.id)
            db.commit()
        _finish_run(db, run)
    except Exception as exc:
        db.rollback()
        _finish_run(db, run, status='failed', error=str(exc))
    finally:
        db.close()


def sync_weather_layer(field_id: int, run_id: int | None = None):
    db = SessionLocal()
    run = _start_run(db, 'et0', field_id, run_id=run_id)
    try:
        row = db.scalar(select(WeatherDaily).where(WeatherDaily.field_id == field_id).order_by(desc(WeatherDaily.day)).limit(1))
        if row:
            ts = datetime.combine(row.day, datetime.min.time(), tzinfo=timezone.utc)
            confidence = 95.0 if row.qa_flag == 'ok' else 70.0
            _upsert_value(db, field_id, 'et0', ts, row.et0_mm, 'mm/day', 'EXTERNAL_PRODUCT', confidence, f'provider=openmeteo;et0_source={row.et0_source}', row.qa_flag, run.id)
            db.commit()
        _finish_run(db, run)
    except Exception as exc:
        db.rollback()
        _finish_run(db, run, status='failed', error=str(exc))
    finally:
        db.close()


def extract_soil_moisture(field_id: int, run_id: int | None = None):
    db = SessionLocal()
    run = _start_run(db, 'soil_moisture_external', field_id, run_id=run_id)
    try:
        sat_rows = db.scalars(
            select(SatelliteObservation)
            .where(and_(SatelliteObservation.field_id == field_id, SatelliteObservation.sensor == 's2'))
            .order_by(desc(SatelliteObservation.day))
            .limit(220)
        ).all()
        sat_rows = list(reversed(sat_rows))
        if not sat_rows:
            _finish_run(db, run)
            return

        calib = build_probe_calibration(db, field_id=field_id, days_back=200)

        wrote = 0
        for row in sat_rows:
            if row.sm_proxy_p50 is None:
                continue
            ts = datetime.combine(row.day, datetime.min.time(), tzinfo=timezone.utc)
            x_proxy_pct = float(row.sm_proxy_p50) * 100.0
            valid_frac = float(row.valid_frac or 0.0)

            if calib is None:
                value = x_proxy_pct
                confidence = max(0.0, min(100.0, valid_frac * 100.0))
                provenance = 'dataset=sentinel2_ndmi_proxy;calibration=none'
                quality = row.qa_flag
            else:
                value = calib.intercept + calib.slope * x_proxy_pct
                value = max(0.0, min(100.0, value))

                model_score = max(0.0, min(100.0, 100.0 - calib.rmse * 4.0))
                sample_score = max(0.0, min(100.0, (calib.pairs_count / 30.0) * 100.0))
                sat_score = max(0.0, min(100.0, valid_frac * 100.0))
                confidence = (0.45 * sat_score) + (0.35 * model_score) + (0.20 * sample_score)
                confidence = max(10.0, min(97.0, confidence))

                provenance = (
                    'dataset=sentinel2_ndmi_proxy;'
                    'calibration=myirrigation_probe_linear_v1;'
                    f'device_id={calib.device_id};'
                    f'device_name={calib.device_name};'
                    f'pairs={calib.pairs_count};'
                    f'slope={calib.slope:.6f};'
                    f'intercept={calib.intercept:.6f};'
                    f'rmse={calib.rmse:.3f};'
                    f'r2={calib.r2:.4f}'
                )
                if calib.rmse > 8.0:
                    quality = 'calibration_low_accuracy'
                elif calib.pairs_count < 12:
                    quality = 'calibration_low_samples'
                else:
                    quality = row.qa_flag or 'ok'

            _upsert_value(
                db,
                field_id,
                'soil_moisture_external',
                ts,
                value,
                '% vol',
                'EXTERNAL_PRODUCT',
                confidence,
                provenance,
                quality,
                run.id,
            )
            wrote += 1

        if wrote:
            db.commit()
        _finish_run(db, run)
    except Exception as exc:
        db.rollback()
        _finish_run(db, run, status='failed', error=str(exc))
    finally:
        db.close()


def _store_dry_matter_product(db, run: LayerRun, field_id: int, geom: dict, product: DryMatterProduct):
    if (product.storage_uri or '').startswith('sentinelhub-byoc://'):
        zonal = extract_mean_from_sentinelhub_byoc(product.source_dataset.replace('byoc:', ''), product.timestamp, geom)
    else:
        zonal = extract_mean_from_raster_uri(product.storage_uri, geom)

    asset = db.scalar(select(RasterAsset).where(RasterAsset.asset_id == product.asset_id))
    if asset is None:
        asset = RasterAsset(asset_id=product.asset_id, layer_key='dry_matter_production', timestamp=product.timestamp, storage_uri=product.storage_uri)
        db.add(asset)

    asset.layer_key = 'dry_matter_production'
    asset.timestamp = product.timestamp
    asset.storage_uri = product.storage_uri
    asset.resolution = product.resolution_m
    asset.bounds = json.dumps(product.bounds) if product.bounds else None
    asset.band_metadata = json.dumps(
        {
            'source_dataset': product.source_dataset,
            'product_version': product.product_version,
            'processing_level': product.processing_level,
            'native_temporal_resolution': product.aggregation_native,
            'unit': product.unit,
            'period_start': product.period_start.isoformat() if product.period_start else None,
            'period_end': product.period_end.isoformat() if product.period_end else None,
            'provider_extraction_method': product.extraction_method,
            'field_extraction_method': zonal.method,
            'valid_pixel_count': zonal.valid_pixel_count,
            'total_pixel_count': zonal.total_pixel_count,
            'coverage_fraction': zonal.coverage_fraction,
            'extraction_note': zonal.note,
        }
    )
    asset.style_key = 'viridis'
    asset.status = 'available'

    value = zonal.mean_value if zonal.mean_value is not None else product.field_value_hint
    if value is None:
        _upsert_value(
            db,
            field_id,
            'dry_matter_production',
            product.timestamp,
            None,
            product.unit,
            'EXTERNAL_PRODUCT',
            0.0,
            (
                f'source_dataset={product.source_dataset};product_version={product.product_version};'
                f'aggregation={product.aggregation_native};status=ready_no_data_yet;'
                f'period_start={product.period_start.isoformat() if product.period_start else ""};'
                f'period_end={product.period_end.isoformat() if product.period_end else ""}'
            ),
            'ready_no_data_yet',
            run.id,
        )
        return

    if zonal.total_pixel_count > 0:
        confidence = max(20.0, min(95.0, zonal.coverage_fraction * 100.0))
    else:
        confidence = 60.0

    quality = 'zonal_extracted' if zonal.mean_value is not None else 'provider_summary_value'
    _upsert_value(
        db,
        field_id,
        'dry_matter_production',
        product.timestamp,
        value,
        product.unit,
        'EXTERNAL_PRODUCT',
        confidence,
        (
            f'source_dataset={product.source_dataset};'
            f'product_version={product.product_version};'
            f'processing_level={product.processing_level or "unknown"};'
            f'aggregation_type=raw_10d;'
            f'period_start={product.period_start.isoformat() if product.period_start else ""};'
            f'period_end={product.period_end.isoformat() if product.period_end else ""};'
            f'extraction_method={zonal.method};'
            f'valid_pixel_count={zonal.valid_pixel_count};'
            f'total_pixel_count={zonal.total_pixel_count};'
            f'periods_included=1'
        ),
        quality,
        run.id,
    )


def ingest_dry_matter_product(field_id: int, run_id: int | None = None):
    db = SessionLocal()
    run = _start_run(db, 'dry_matter_production', field_id, run_id=run_id)
    provider = DryMatterRasterProductProvider()

    try:
        if not provider.enabled:
            ts = datetime.now(timezone.utc)
            _upsert_value(
                db,
                field_id,
                'dry_matter_production',
                ts,
                None,
                'kg DM/ha/day',
                'EXTERNAL_PRODUCT',
                0.0,
                'source_dataset=clms_dmp;status=provider_not_connected',
                'provider_not_connected',
                run.id,
            )
            db.commit()
            _finish_run(db, run, status='completed', error='dry_matter_provider_disabled')
            return

        gj = db.scalar(select(func.ST_AsGeoJSON(Field.geom)).where(Field.id == field_id))
        if not gj:
            _upsert_value(
                db,
                field_id,
                'dry_matter_production',
                datetime.now(timezone.utc),
                None,
                'kg DM/ha/day',
                'EXTERNAL_PRODUCT',
                0.0,
                'status=source_input_missing;input=field_geometry',
                'source_input_missing',
                run.id,
            )
            db.commit()
            _finish_run(db, run, status='failed', error='field_geometry_not_available')
            return

        geom = json.loads(gj)
        coords = geom.get('coordinates', [])
        flat = []
        if geom.get('type') == 'Polygon' and coords:
            flat = coords[0]
        elif geom.get('type') == 'MultiPolygon' and coords and coords[0]:
            flat = coords[0][0]
        if not flat:
            _upsert_value(
                db,
                field_id,
                'dry_matter_production',
                datetime.now(timezone.utc),
                None,
                'kg DM/ha/day',
                'EXTERNAL_PRODUCT',
                0.0,
                'status=source_input_missing;input=invalid_field_geometry',
                'source_input_missing',
                run.id,
            )
            db.commit()
            _finish_run(db, run, status='failed', error='invalid_field_geometry')
            return

        lons = [c[0] for c in flat if len(c) >= 2]
        lats = [c[1] for c in flat if len(c) >= 2]
        bbox = [min(lons), min(lats), max(lons), max(lats)]

        products = provider.range_for_bbox(bbox, days_back=210)
        if not products:
            provider_error = (provider.last_error or '').strip()
            benign_no_data_markers = ('empty', 'no_items_found', 'no_items')
            if provider_error and not any(marker in provider_error for marker in benign_no_data_markers):
                _upsert_value(
                    db,
                    field_id,
                    'dry_matter_production',
                    datetime.now(timezone.utc),
                    None,
                    'kg DM/ha/day',
                    'EXTERNAL_PRODUCT',
                    0.0,
                    f'source_dataset=clms_dmp;status=provider_query_failed;detail={provider_error}',
                    'provider_query_failed',
                    run.id,
                )
                db.commit()
                _finish_run(db, run, status='failed', error=provider_error)
                return

            detail = f';detail={provider_error}' if provider_error else ''
            _upsert_value(
                db,
                field_id,
                'dry_matter_production',
                datetime.now(timezone.utc),
                None,
                'kg DM/ha/day',
                'EXTERNAL_PRODUCT',
                0.0,
                f'source_dataset=clms_dmp;status=ready_no_data_yet{detail}',
                'ready_no_data_yet',
                run.id,
            )
            db.commit()
            _finish_run(db, run, status='completed', error='dry_matter_product_unavailable')
            return

        for product in products:
            _store_dry_matter_product(db, run, field_id, geom, product)

        db.commit()
        _finish_run(db, run, status='completed', error=None)
    except Exception as exc:
        db.rollback()
        _finish_run(db, run, status='failed', error=str(exc))
    finally:
        db.close()


def compute_dry_matter_proxy_highres(field_id: int, run_id: int | None = None):
    db = SessionLocal()
    run = _start_run(db, 'dry_matter_proxy_highres', field_id, run_id=run_id)
    try:
        sat_rows = db.scalars(
            select(SatelliteObservation)
            .where(and_(SatelliteObservation.field_id == field_id, SatelliteObservation.sensor == 's2'))
            .order_by(SatelliteObservation.day.asc())
        ).all()

        if not sat_rows:
            _upsert_value(
                db,
                field_id,
                'dry_matter_proxy_highres',
                datetime.now(timezone.utc),
                None,
                'kg/ha',
                'DERIVED_MODEL',
                0.0,
                'status=source_input_missing;required=satellite_observations',
                'source_input_missing',
                run.id,
            )
            db.commit()
            _finish_run(db, run, status='completed', error='no_satellite_rows')
            return

        sat_by_day = {r.day: r for r in sat_rows}

        dmp_rows = db.scalars(
            select(FieldLayerTimeseries)
            .where(
                and_(
                    FieldLayerTimeseries.field_id == field_id,
                    FieldLayerTimeseries.layer_key == 'dry_matter_production',
                    FieldLayerTimeseries.value.is_not(None),
                )
            )
            .order_by(desc(FieldLayerTimeseries.timestamp))
            .limit(30)
        ).all()

        def _raw_proxy(sr: SatelliteObservation) -> float | None:
            ndvi = sr.ndvi_p50
            ndre = sr.ndre_p50
            evi = sr.evi_p50
            if ndvi is None and ndre is None and evi is None:
                return None
            ndvi = float(ndvi if ndvi is not None else 0.0)
            ndre = float(ndre if ndre is not None else ndvi)
            evi = float(evi if evi is not None else ndvi)
            raw = 0.55 * ndvi + 0.30 * evi + 0.15 * ndre
            return max(0.0, min(1.25, raw))

        gain = 2200.0  # default kg/ha scaling for proxy signal range
        gain_source = 'default_scale'
        for dmp in dmp_rows:
            dmp_day = dmp.timestamp.date() if dmp.timestamp else None
            if dmp_day is None:
                continue
            sat = sat_by_day.get(dmp_day)
            if sat is None:
                continue
            raw_ref = _raw_proxy(sat)
            if raw_ref is None or raw_ref <= 0.02:
                continue
            g = float(dmp.value) / raw_ref
            if g <= 0:
                continue
            gain = max(900.0, min(4200.0, g))
            gain_source = f'dmp_calibration:{dmp_day.isoformat()}'
            break

        wrote = 0
        for sr in sat_rows:
            raw = _raw_proxy(sr)
            if raw is None:
                continue
            ts = datetime.combine(sr.day, datetime.min.time(), tzinfo=timezone.utc)
            valid_frac = float(sr.valid_frac or 0.0)
            confidence = max(15.0, min(96.0, valid_frac * 100.0))
            if gain_source == 'default_scale':
                confidence *= 0.82

            value = raw * gain
            qa = sr.qa_flag or 'ok'
            prov = (
                'model=s2_productivity_proxy_v1;'
                f'gain_source={gain_source};'
                f'gain={gain:.4f};'
                f'raw_proxy={raw:.5f};'
                'formula=0.55*ndvi+0.30*evi+0.15*ndre;'
                f'valid_frac={valid_frac:.4f}'
            )
            _upsert_value(
                db,
                field_id,
                'dry_matter_proxy_highres',
                ts,
                value,
                'kg/ha',
                'DERIVED_MODEL',
                confidence,
                prov,
                qa,
                run.id,
            )
            wrote += 1

        if wrote == 0:
            _upsert_value(
                db,
                field_id,
                'dry_matter_proxy_highres',
                datetime.now(timezone.utc),
                None,
                'kg/ha',
                'DERIVED_MODEL',
                0.0,
                'status=source_input_missing;required=ndvi/evi/ndre',
                'source_input_missing',
                run.id,
            )

        db.commit()
        _finish_run(db, run, status='completed', error=None)
    except Exception as exc:
        db.rollback()
        _finish_run(db, run, status='failed', error=str(exc))
    finally:
        db.close()


def compute_uniformity_layer(field_id: int, run_id: int | None = None):
    db = SessionLocal()
    run = _start_run(db, 'uniformity', field_id, run_id=run_id)
    try:
        row = db.scalar(select(SatelliteObservation).where(and_(SatelliteObservation.field_id == field_id, SatelliteObservation.sensor == 's2')).order_by(desc(SatelliteObservation.day)).limit(1))
        if row and row.valid_frac is not None and row.ndvi_p50 is not None:
            # Explicit MVP formula (v1): score = 1 - clamp(abs(ndvi - 0.75), 0, 0.75)/0.75
            # This is a spatial-consistency proxy and NOT irrigation hardware DUlq.
            value = max(0.0, min(1.0, 1.0 - abs(float(row.ndvi_p50) - 0.75) / 0.75))
            ts = datetime.combine(row.day, datetime.min.time(), tzinfo=timezone.utc)
            confidence = max(0.0, min(100.0, (row.valid_frac or 0.0) * 100.0))
            _upsert_value(
                db,
                field_id,
                'uniformity',
                ts,
                value,
                '-',
                'DERIVED_MODEL',
                confidence,
                'source_layer=ndvi;formula=1-|ndvi-0.75|/0.75;formula_version=uniformity_v1;valid_pixel_count=proxy',
                row.qa_flag,
                run.id,
            )
            db.commit()
        else:
            _upsert_value(
                db,
                field_id,
                'uniformity',
                datetime.now(timezone.utc),
                None,
                '-',
                'DERIVED_MODEL',
                0.0,
                'status=source_input_missing;required=ndvi_p50+valid_frac;source_layer=satellite_observation',
                'source_input_missing',
                run.id,
            )
            db.commit()
        _finish_run(db, run)
    except Exception as exc:
        db.rollback()
        _finish_run(db, run, status='failed', error=str(exc))
    finally:
        db.close()


def run_leaf_n_model(field_id: int, run_id: int | None = None):
    db = SessionLocal()
    run = _start_run(db, 'leaf_nitrogen', field_id, run_id=run_id)
    try:
        _upsert_value(
            db,
            field_id,
            'leaf_nitrogen',
            datetime.now(timezone.utc),
            None,
            'N %',
            'EXPERIMENTAL_MODEL',
            0.0,
            'model_version=leaf_n_spectral_model_v1;status=experimental_unavailable;reason=not_calibrated_for_crop_or_region',
            'experimental_unavailable',
            run.id,
        )
        db.commit()
        _finish_run(db, run, status='completed', error='experimental_model_not_calibrated_for_crop_or_region')
    finally:
        db.close()


def update_soil_carbon_baseline(field_id: int, run_id: int | None = None):
    db = SessionLocal()
    run = _start_run(db, 'soil_organic_carbon_baseline', field_id, run_id=run_id)
    try:
        _finish_run(db, run, status='completed', error='baseline_provider_not_connected')
    finally:
        db.close()


def update_soil_carbon_sequestration_estimate(field_id: int, run_id: int | None = None):
    db = SessionLocal()
    run = _start_run(db, 'soil_carbon_sequestration_estimate', field_id, run_id=run_id)
    try:
        wb = db.scalar(select(WaterBalanceDaily).where(WaterBalanceDaily.field_id == field_id).order_by(desc(WaterBalanceDaily.day)).limit(1))
        ts = datetime.combine(wb.day, datetime.min.time(), tzinfo=timezone.utc) if wb else datetime.now(timezone.utc)
        _upsert_value(
            db,
            field_id,
            'soil_carbon_sequestration_estimate',
            ts,
            None,
            'mg/kg',
            'EXPERIMENTAL_MODEL',
            0.0,
            'mode=change_estimate;status=experimental_unavailable;baseline_soc_must_be_separate=true;model_version=soc_seq_v0',
            'experimental_unavailable',
            run.id,
        )
        db.commit()
        _finish_run(db, run)
    except Exception as exc:
        db.rollback()
        _finish_run(db, run, status='failed', error=str(exc))
    finally:
        db.close()


# Backward-compatible aliases
compute_uniformity = compute_uniformity_layer
update_soil_carbon_layer = update_soil_carbon_sequestration_estimate
