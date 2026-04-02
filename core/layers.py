from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

TrustClassification = Literal['MEASURED', 'EXTERNAL_PRODUCT', 'DERIVED_MODEL', 'EXPERIMENTAL_MODEL']


@dataclass(frozen=True)
class LayerDefinitionSpec:
    layer_key: str
    display_name: str
    unit: str
    trust_classification: TrustClassification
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


LAYER_REGISTRY: dict[str, LayerDefinitionSpec] = {
    'eta': LayerDefinitionSpec(
        layer_key='eta',
        display_name='Actual Evapotranspiration',
        unit='mm/day',
        trust_classification='DERIVED_MODEL',
        category='water',
        source_type='internal_model',
        temporal_resolution='daily',
        spatial_mode='field',
        supports_raster=False,
        supports_field_values=True,
        provider_or_model='hybrid_v2_eta_pipeline',
        confidence_enabled=True,
        experimental_flag=False,
        legend_style='blue_red_linear',
    ),
    'et0': LayerDefinitionSpec(
        layer_key='et0',
        display_name='Reference Evapotranspiration',
        unit='mm/day',
        trust_classification='EXTERNAL_PRODUCT',
        category='weather',
        source_type='weather_provider',
        temporal_resolution='daily',
        spatial_mode='field',
        supports_raster=False,
        supports_field_values=True,
        provider_or_model='openmeteo_fao56_blend',
        confidence_enabled=True,
        experimental_flag=False,
        legend_style='orange_linear',
    ),
    'soil_moisture_external': LayerDefinitionSpec(
        layer_key='soil_moisture_external',
        display_name='Soil Moisture (External Estimate)',
        unit='% vol',
        trust_classification='EXTERNAL_PRODUCT',
        category='soil',
        source_type='raster_provider',
        temporal_resolution='irregular',
        spatial_mode='field+raster',
        supports_raster=True,
        supports_field_values=True,
        provider_or_model='sentinelhub_s2_ndmi_proxy',
        confidence_enabled=True,
        experimental_flag=False,
        legend_style='green_brown_linear',
    ),
    'rootzone_water_balance_estimate': LayerDefinitionSpec(
        layer_key='rootzone_water_balance_estimate',
        display_name='Root-zone Water Balance Estimate',
        unit='% depletion',
        trust_classification='DERIVED_MODEL',
        category='soil',
        source_type='internal_model',
        temporal_resolution='daily',
        spatial_mode='field',
        supports_raster=False,
        supports_field_values=True,
        provider_or_model='water_balance_engine',
        confidence_enabled=True,
        experimental_flag=False,
        legend_style='blue_orange_linear',
    ),
    'dry_matter_production': LayerDefinitionSpec(
        layer_key='dry_matter_production',
        display_name='Dry Matter Production',
        unit='kg/ha',
        trust_classification='EXTERNAL_PRODUCT',
        category='crop',
        source_type='raster_provider',
        temporal_resolution='irregular',
        spatial_mode='field+raster',
        supports_raster=True,
        supports_field_values=True,
        provider_or_model='external_productivity_raster',
        confidence_enabled=True,
        experimental_flag=False,
        legend_style='viridis',
    ),
    'dry_matter_proxy_highres': LayerDefinitionSpec(
        layer_key='dry_matter_proxy_highres',
        display_name='Dry Matter Proxy (High-Res)',
        unit='kg/ha',
        trust_classification='DERIVED_MODEL',
        category='crop',
        source_type='derived_calculation',
        temporal_resolution='irregular',
        spatial_mode='field+raster',
        supports_raster=True,
        supports_field_values=True,
        provider_or_model='s2_productivity_proxy_v1',
        confidence_enabled=True,
        experimental_flag=False,
        legend_style='viridis',
    ),
    'uniformity': LayerDefinitionSpec(
        layer_key='uniformity',
        display_name='Uniformity',
        unit='-',
        trust_classification='DERIVED_MODEL',
        category='analytics',
        source_type='derived_calculation',
        temporal_resolution='on_demand',
        spatial_mode='field',
        supports_raster=False,
        supports_field_values=True,
        provider_or_model='uniformity_v1',
        confidence_enabled=True,
        experimental_flag=False,
        legend_style='traffic_light',
    ),
    'leaf_nitrogen': LayerDefinitionSpec(
        layer_key='leaf_nitrogen',
        display_name='Nitrogen in Leaves',
        unit='N %',
        trust_classification='EXPERIMENTAL_MODEL',
        category='nutrition',
        source_type='experimental_model',
        temporal_resolution='irregular',
        spatial_mode='field+raster',
        supports_raster=True,
        supports_field_values=True,
        provider_or_model='leaf_n_spectral_model_v1',
        confidence_enabled=True,
        experimental_flag=True,
        legend_style='purple_yellow_linear',
    ),
    'soil_organic_carbon_baseline': LayerDefinitionSpec(
        layer_key='soil_organic_carbon_baseline',
        display_name='Soil Organic Carbon Baseline',
        unit='mg/kg',
        trust_classification='EXTERNAL_PRODUCT',
        category='soil',
        source_type='lab_or_baseline_import',
        temporal_resolution='static',
        spatial_mode='field',
        supports_raster=False,
        supports_field_values=True,
        provider_or_model='baseline_soc_dataset',
        confidence_enabled=True,
        experimental_flag=False,
        legend_style='brown_scale',
    ),
    'soil_carbon_sequestration_estimate': LayerDefinitionSpec(
        layer_key='soil_carbon_sequestration_estimate',
        display_name='Soil Carbon Sequestration Estimate',
        unit='mg/kg',
        trust_classification='EXPERIMENTAL_MODEL',
        category='soil',
        source_type='experimental_model',
        temporal_resolution='seasonal',
        spatial_mode='field',
        supports_raster=False,
        supports_field_values=True,
        provider_or_model='soc_sequestration_model_v0',
        confidence_enabled=True,
        experimental_flag=True,
        legend_style='brown_green_diverging',
    ),
}
