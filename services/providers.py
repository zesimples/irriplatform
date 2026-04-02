from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class LayerComputeResult:
    value: float | None
    unit: str
    confidence: float | None
    quality_flags: list[str]
    provenance: dict


class WeatherProvider:
    name = 'openmeteo_fao56_blend'


class SoilMoistureProvider:
    name = 'sentinelhub_s2_ndmi_proxy'


class RasterProductProvider:
    name = 'generic_raster_provider'


class DerivedLayerComputer:
    name = 'derived_layer_computer'


class ExperimentalModelProvider:
    name = 'experimental_model_provider'


def now_utc() -> datetime:
    return datetime.utcnow()
