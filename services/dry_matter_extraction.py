from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from core.config import settings


@dataclass
class ZonalExtractionResult:
    mean_value: float | None
    valid_pixel_count: int
    total_pixel_count: int
    coverage_fraction: float
    method: str
    note: str | None = None


def _coords_for_bbox(field_geojson: dict[str, Any]) -> list[list[float]]:
    coords = field_geojson.get('coordinates', [])
    if field_geojson.get('type') == 'Polygon' and coords:
        return coords[0]
    if field_geojson.get('type') == 'MultiPolygon' and coords and coords[0]:
        return coords[0][0]
    return []


def extract_mean_from_raster_uri(storage_uri: str, field_geojson: dict[str, Any]) -> ZonalExtractionResult:
    """
    Best-effort zonal extraction from raster URI.

    Scientific safety behavior:
    - Returns explicit unavailable result when extraction stack isn't present.
    - Never fabricates a value.
    """
    try:
        import numpy as np  # type: ignore
        import rasterio  # type: ignore
        from rasterio.mask import mask  # type: ignore
    except Exception:
        return ZonalExtractionResult(
            mean_value=None,
            valid_pixel_count=0,
            total_pixel_count=0,
            coverage_fraction=0.0,
            method='unavailable',
            note='raster_stack_unavailable',
        )

    try:
        with rasterio.open(storage_uri) as ds:
            out_image, _ = mask(ds, [field_geojson], crop=True, filled=False)
            if out_image.size == 0:
                return ZonalExtractionResult(
                    mean_value=None,
                    valid_pixel_count=0,
                    total_pixel_count=0,
                    coverage_fraction=0.0,
                    method='rasterio_mask',
                    note='no_overlap',
                )

            band = out_image[0]
            if hasattr(band, 'compressed'):
                valid = band.compressed()
                total = int(band.size)
            else:
                arr = np.asarray(band)
                valid = arr[~np.isnan(arr)]
                total = int(arr.size)

            valid_count = int(valid.size)
            if valid_count == 0:
                return ZonalExtractionResult(
                    mean_value=None,
                    valid_pixel_count=0,
                    total_pixel_count=total,
                    coverage_fraction=0.0,
                    method='rasterio_mask',
                    note='all_masked',
                )

            mean_val = float(valid.mean())
            coverage = float(valid_count / total) if total > 0 else 0.0
            return ZonalExtractionResult(
                mean_value=mean_val,
                valid_pixel_count=valid_count,
                total_pixel_count=total,
                coverage_fraction=coverage,
                method='rasterio_mask',
                note=None,
            )
    except Exception as exc:
        return ZonalExtractionResult(
            mean_value=None,
            valid_pixel_count=0,
            total_pixel_count=0,
            coverage_fraction=0.0,
            method='failed',
            note=f'extraction_failed:{exc.__class__.__name__}',
        )


def extract_mean_from_sentinelhub_byoc(collection_id: str, timestamp: datetime, field_geojson: dict[str, Any]) -> ZonalExtractionResult:
    try:
        import numpy as np  # type: ignore
        from sentinelhub import BBox, CRS, DataCollection, MimeType, SentinelHubRequest, SHConfig, bbox_to_dimensions
    except Exception:
        return ZonalExtractionResult(None, 0, 0, 0.0, 'unavailable', 'sentinelhub_stack_unavailable')

    coords = _coords_for_bbox(field_geojson)
    if not coords:
        return ZonalExtractionResult(None, 0, 0, 0.0, 'failed', 'invalid_geometry')

    lons = [c[0] for c in coords if len(c) >= 2]
    lats = [c[1] for c in coords if len(c) >= 2]
    if not lons or not lats:
        return ZonalExtractionResult(None, 0, 0, 0.0, 'failed', 'invalid_geometry_coords')

    bbox = BBox((min(lons), min(lats), max(lons), max(lats)), crs=CRS.WGS84)
    size = bbox_to_dimensions(bbox, resolution=300)

    cfg = SHConfig()
    if settings.dry_matter_client_id:
        cfg.sh_client_id = settings.dry_matter_client_id
    elif settings.sentinelhub_client_id:
        cfg.sh_client_id = settings.sentinelhub_client_id

    if settings.dry_matter_client_secret:
        cfg.sh_client_secret = settings.dry_matter_client_secret
    elif settings.sentinelhub_client_secret:
        cfg.sh_client_secret = settings.sentinelhub_client_secret

    if settings.dry_matter_base_url:
        cfg.sh_base_url = settings.dry_matter_base_url
    elif settings.sentinelhub_base_url:
        cfg.sh_base_url = settings.sentinelhub_base_url

    if settings.dry_matter_token_url:
        cfg.sh_token_url = settings.dry_matter_token_url
    elif settings.sentinelhub_token_url:
        cfg.sh_token_url = settings.sentinelhub_token_url

    evalscript_path = Path(settings.dry_matter_evalscript_path)
    if not evalscript_path.is_absolute():
        evalscript_path = Path(__file__).resolve().parents[1] / evalscript_path

    if evalscript_path.is_file():
        evalscript = evalscript_path.read_text(encoding='utf-8')
    else:
        evalscript = """
        //VERSION=3
        function setup(){
          return {input:["DMP","dataMask"], output:[{id:"default", bands:2, sampleType:"FLOAT32"}]};
        }
        function evaluatePixel(s){ return [s.DMP, s.dataMask]; }
        """

    dc = DataCollection.define_byoc(collection_id)
    day0 = timestamp.date().isoformat()
    day1 = (timestamp.date() + timedelta(days=1)).isoformat()

    try:
        req = SentinelHubRequest(
            evalscript=evalscript,
            input_data=[
                SentinelHubRequest.input_data(
                    data_collection=dc,
                    time_interval=(day0, day1),
                    mosaicking_order='mostRecent',
                )
            ],
            responses=[SentinelHubRequest.output_response('default', MimeType.TIFF)],
            bbox=bbox,
            size=size,
            config=cfg,
        )
        data = req.get_data()
        if not data:
            return ZonalExtractionResult(None, 0, 0, 0.0, 'sentinelhub_byoc', 'no_data')

        arr = data[0]
        if arr.ndim < 3:
            return ZonalExtractionResult(None, 0, 0, 0.0, 'sentinelhub_byoc', 'unexpected_array')

        band = arr[:, :, 0]
        if arr.shape[2] > 1:
            mask = arr[:, :, 1] > 0.5
        else:
            mask = ~np.isnan(band)

        total = int(mask.size)
        valid = band[mask]
        valid = valid[~np.isnan(valid)]
        valid_count = int(valid.size)
        if valid_count == 0:
            return ZonalExtractionResult(None, 0, total, 0.0, 'sentinelhub_byoc', 'all_masked')

        mean_val = float(valid.mean())
        cov = float(valid_count / total) if total > 0 else 0.0
        return ZonalExtractionResult(mean_val, valid_count, total, cov, 'sentinelhub_byoc', None)
    except Exception as exc:
        msg = str(exc).replace('\n', ' ').strip()
        if len(msg) > 1200:
            msg = msg[:1200]
        return ZonalExtractionResult(None, 0, 0, 0.0, 'failed', f'byoc_request_failed:{exc.__class__.__name__}:{msg}')
