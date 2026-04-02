from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BASE_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_BASE_DIR / '.env'), env_file_encoding='utf-8', extra='ignore')

    app_env: str = 'dev'
    app_name: str = 'irri-platform'
    api_prefix: str = '/v1'
    database_url: str = 'postgresql+psycopg://postgres:postgres@localhost:5432/irri_platform'

    sentinelhub_client_id: str | None = None
    sentinelhub_client_secret: str | None = None
    sentinelhub_base_url: str = 'https://services.sentinel-hub.com'
    sentinelhub_token_url: str | None = None
    enable_landsat: bool = True

    # External dry-matter (CLMS DMP) provider
    dry_matter_provider_enabled: bool = True
    dry_matter_mode: str = 'sentinelhub_byoc'
    dry_matter_stac_url: str | None = 'https://stac.dataspace.copernicus.eu/v1'
    dry_matter_collection: str = '03056184-705e-4216-a198-24a0498f56e9'
    dry_matter_unit: str = 'kg_dm_ha_day'
    dry_matter_temporal_resolution: str = 'P10D'
    dry_matter_token_url: str = 'https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token'
    dry_matter_base_url: str = 'https://sh.dataspace.copernicus.eu'
    dry_matter_client_id: str | None = None
    dry_matter_client_secret: str | None = None
    dry_matter_evalscript_path: str = 'config/evalscripts/clms_dmp.js'
    dry_matter_api_key: str | None = None

    # External probe integration (MyIrrigation)
    myirrigation_enabled: bool = False
    myirrigation_base_url: str = 'https://api.myirrigation.eu/api/v1'
    myirrigation_username: str | None = None
    myirrigation_password: str | None = None
    myirrigation_client_id: str | None = None
    myirrigation_client_secret: str | None = None
    myirrigation_timeout_seconds: int = 25

    # RBAC scaffold
    auth_enabled: bool = False

    # ET engine configuration
    eta_engine_version: str = 'hybrid_v2'
    crop_profile_overrides_json: str | None = None
    eta_thresholds_overrides_json: str | None = None

    # Observability scaffold
    observability_enabled: bool = True
    log_level: str = 'INFO'


settings = Settings()
