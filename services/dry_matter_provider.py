from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from core.config import settings


@dataclass
class DryMatterProduct:
    asset_id: str
    timestamp: datetime
    period_start: datetime | None
    period_end: datetime | None
    storage_uri: str
    resolution_m: float
    bounds: list[float] | None
    source_dataset: str
    product_version: str
    processing_level: str | None
    unit: str
    aggregation_native: str
    field_value_hint: float | None
    extraction_method: str


class DryMatterRasterProductProvider:
    name = 'clms_dmp_stac'

    def __init__(self):
        self.enabled = settings.dry_matter_provider_enabled
        self.stac_url = (settings.dry_matter_stac_url or '').rstrip('/')
        self.collection = settings.dry_matter_collection
        self.mode = settings.dry_matter_mode
        self.api_key = settings.dry_matter_api_key
        self.last_error: str | None = None

    def _headers(self) -> dict[str, str]:
        h = {'Accept': 'application/json'}
        if self.api_key:
            h['Authorization'] = f'Bearer {self.api_key}'
        return h

    @staticmethod
    def _parse_dt(raw: Any) -> datetime | None:
        if not raw:
            return None
        try:
            dt = datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except Exception:
            return None

    def _parse_feature(self, f: dict[str, Any]) -> DryMatterProduct | None:
        props = f.get('properties') or {}
        assets = f.get('assets') or {}
        data_asset = assets.get('data') or assets.get('dmp') or next(iter(assets.values()), None)
        if not data_asset:
            return None

        dt = self._parse_dt(props.get('datetime') or props.get('start_datetime'))
        if not dt:
            return None

        p_start = self._parse_dt(props.get('start_datetime') or props.get('dekad_start') or props.get('valid_from'))
        p_end = self._parse_dt(props.get('end_datetime') or props.get('dekad_end') or props.get('valid_to'))

        value_hint = None
        for key in ('dmp_mean', 'dmp', 'mean', 'field_mean'):
            if props.get(key) is not None:
                try:
                    value_hint = float(props.get(key))
                    break
                except Exception:
                    pass

        item_id = str(f.get('id') or props.get('id') or f'dmp-{int(dt.timestamp())}')

        return DryMatterProduct(
            asset_id=f'dmp::{item_id}',
            timestamp=dt,
            period_start=p_start,
            period_end=p_end,
            storage_uri=str(data_asset.get('href') or ''),
            resolution_m=float(props.get('gsd') or 300.0),
            bounds=f.get('bbox'),
            source_dataset=str(props.get('dataset') or self.collection),
            product_version=str(props.get('product_version') or props.get('version') or 'unknown'),
            processing_level=(props.get('processing_level') or props.get('product_status')),
            unit=str(props.get('unit') or settings.dry_matter_unit or 'kg DM/ha/day'),
            aggregation_native='10-daily',
            field_value_hint=value_hint,
            extraction_method='zonal_mean_300m_or_provider_hint',
        )

    def _search_stac(self, bbox_wgs84: list[float], time_range: str, limit: int = 24) -> list[DryMatterProduct]:
        self.last_error = None
        if not self.enabled:
            self.last_error = 'provider_disabled'
            return []
        if not self.stac_url:
            self.last_error = 'stac_url_missing'
            return []

        payload: dict[str, Any] = {
            'collections': [self.collection],
            'limit': limit,
            'bbox': bbox_wgs84,
            'datetime': time_range,
            'sortby': [{'field': 'properties.datetime', 'direction': 'desc'}],
        }
        r = requests.post(f'{self.stac_url}/search', json=payload, headers=self._headers(), timeout=45)
        r.raise_for_status()

        features = ((r.json() or {}).get('features') or [])
        out: list[DryMatterProduct] = []
        for f in features:
            p = self._parse_feature(f)
            if p:
                out.append(p)
        out.sort(key=lambda x: x.timestamp)
        return out

    def _search_byoc(self, bbox_wgs84: list[float], time_range: str, limit: int = 24) -> list[DryMatterProduct]:
        try:
            from sentinelhub import BBox, CRS, DataCollection, SHConfig, SentinelHubCatalog
        except Exception as exc:
            self.last_error = f'byoc_stack_unavailable:{exc.__class__.__name__}'
            return []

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

        if not cfg.sh_client_id or not cfg.sh_client_secret:
            self.last_error = 'byoc_credentials_missing'
            return []

        catalog = SentinelHubCatalog(config=cfg)
        bbox = BBox((bbox_wgs84[0], bbox_wgs84[1], bbox_wgs84[2], bbox_wgs84[3]), crs=CRS.WGS84)
        dc = DataCollection.define_byoc(self.collection)

        start, end = time_range.split('/')
        try:
            items = list(catalog.search(dc, bbox=bbox, time=(start, end), limit=limit))
        except Exception as exc:
            self.last_error = f'byoc_search_failed:{exc.__class__.__name__}:{exc}'
            return []

        out: list[DryMatterProduct] = []
        for it in items:
            props = it.get('properties') or {}
            dt = self._parse_dt(props.get('datetime') or props.get('start_datetime'))
            if not dt:
                continue
            p_start = self._parse_dt(props.get('start_datetime'))
            p_end = self._parse_dt(props.get('end_datetime'))
            item_id = str(it.get('id') or f'byoc-{int(dt.timestamp())}')
            out.append(
                DryMatterProduct(
                    asset_id=f'dmp::{item_id}',
                    timestamp=dt,
                    period_start=p_start,
                    period_end=p_end,
                    storage_uri=f'sentinelhub-byoc://{self.collection}/{item_id}',
                    resolution_m=300.0,
                    bounds=it.get('bbox'),
                    source_dataset=f'byoc:{self.collection}',
                    product_version=str(props.get('product_version') or props.get('version') or 'unknown'),
                    processing_level=(props.get('processing_level') or props.get('product_status')),
                    unit=str(props.get('unit') or settings.dry_matter_unit or 'kg DM/ha/day'),
                    aggregation_native='10-daily',
                    field_value_hint=None,
                    extraction_method='sentinelhub_byoc_item',
                )
            )
        out.sort(key=lambda x: x.timestamp)
        if not out:
            self.last_error = 'byoc_no_items_found_for_bbox_time_range'
        return out

    def _search(self, bbox_wgs84: list[float], time_range: str, limit: int = 24) -> list[DryMatterProduct]:
        rows = self._search_stac(bbox_wgs84, time_range, limit)
        if rows:
            return rows

        stac_error = self.last_error

        if self.mode == 'sentinelhub_byoc':
            byoc_rows = self._search_byoc(bbox_wgs84, time_range, limit)
            if byoc_rows:
                return byoc_rows
            if stac_error and self.last_error:
                self.last_error = f'stac={stac_error}|byoc={self.last_error}'
            elif stac_error and not self.last_error:
                self.last_error = f'stac={stac_error}|byoc=empty'
            elif not stac_error and not self.last_error:
                self.last_error = 'stac_empty|byoc_empty'
            return []

        if not stac_error:
            self.last_error = 'stac_no_items_found_for_bbox_time_range'
        return []

    def latest_for_bbox(self, bbox_wgs84: list[float]) -> DryMatterProduct | None:
        now = datetime.now(timezone.utc)
        start = (now - timedelta(days=60)).isoformat().replace('+00:00', 'Z')
        end = now.isoformat().replace('+00:00', 'Z')
        rows = self._search(bbox_wgs84, f'{start}/{end}', limit=6)
        return rows[-1] if rows else None

    def range_for_bbox(self, bbox_wgs84: list[float], days_back: int = 180) -> list[DryMatterProduct]:
        now = datetime.now(timezone.utc)
        start = (now - timedelta(days=max(30, days_back))).isoformat().replace('+00:00', 'Z')
        end = now.isoformat().replace('+00:00', 'Z')
        return self._search(bbox_wgs84, f'{start}/{end}', limit=96)
