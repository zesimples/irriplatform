from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.layers import LAYER_REGISTRY
from models import LayerDefinition


def sync_layer_registry(db: Session) -> None:
    for key, spec in LAYER_REGISTRY.items():
        row = db.scalar(select(LayerDefinition).where(LayerDefinition.layer_key == key))
        if row is None:
            row = LayerDefinition(layer_key=key)
            db.add(row)

        row.display_name = spec.display_name
        row.unit = spec.unit
        row.trust_classification = spec.trust_classification
        row.category = spec.category
        row.source_type = spec.source_type
        row.temporal_resolution = spec.temporal_resolution
        row.spatial_mode = spec.spatial_mode
        row.supports_raster = spec.supports_raster
        row.supports_field_values = spec.supports_field_values
        row.provider_or_model = spec.provider_or_model
        row.confidence_enabled = spec.confidence_enabled
        row.experimental_flag = spec.experimental_flag
        row.legend_style = spec.legend_style
