from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class LayerDefinitionResponse(BaseModel):
    layer_key: str
    display_name: str
    unit: str
    trust_classification: str
    category: str
    source_type: str
    temporal_resolution: str
    spatial_mode: str
    supports_raster: bool
    supports_field_values: bool
    provider_or_model: str
    confidence_enabled: bool
    experimental_flag: bool
    legend_style: str


class FieldLayerValueResponse(BaseModel):
    field_id: int
    layer_key: str
    value: float | None
    unit: str
    timestamp: datetime | None
    trust_classification: str
    confidence: float | None
    experimental_flag: bool
    provenance: str | None
    quality_flags: str | None
    status: str | None = None
    status_reason: str | None = None
    aggregation_type: str | None = None
    periods_included: int | None = None


class LayerMapResponse(BaseModel):
    layer_key: str
    display_name: str
    unit: str
    legend: str
    color_ramp: str
    min_value: float | None
    max_value: float | None
    timestamp: datetime | None
    confidence: float | None
    experimental_flag: bool
    raster_available: bool
    source_dataset: str | None = None
    resolution_m: float | None = None
    aggregation_method: str | None = None
    raster_message: str | None = None
    raster_asset_id: str | None = None
    raster_uri: str | None = None
