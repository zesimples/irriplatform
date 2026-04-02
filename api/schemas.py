from datetime import date, datetime

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    ok: bool = True
    service: str


class FieldCreate(BaseModel):
    name: str
    farm_id: str
    crop_type: str = Field(default='olive')
    soil_type: str = Field(default='loam')
    area_ha: float | None = None
    geom_wkt: str


class FieldResponse(BaseModel):
    id: int
    name: str
    farm_id: str
    crop_type: str
    soil_type: str
    area_ha: float | None = None


class RecommendationResponse(BaseModel):
    field_id: int
    day: date
    recommended_mm: float
    suggested_date: date | None
    priority: str
    reason: str
    confidence_score: float

    # Backward-compatible optional strategy/explanation fields (M5).
    strategy_code: str | None = None
    trigger: str | None = None
    target_refill_fraction: float | None = None
    target_depletion_mm: float | None = None
    gross_depth_mm: float | None = None
    net_depth_mm: float | None = None
    explanation: str | None = None


class IrrigationEventCreate(BaseModel):
    day: date
    mm: float
    efficiency: float = 0.85
    source: str = 'user'
    note: str | None = None


class DailySeriesRow(BaseModel):
    day: date
    et0_mm: float
    et0_source: str | None = None
    weather_qa_flag: str | None = None
    eta_mm: float
    kc_act: float
    etf: float
    et_source: str

    # Backward-compatible optional ET component lineage fields (M5).
    eta_engine_version: str | None = None
    etf_thermal: float | None = None
    etf_proxy: float | None = None
    interp_distance_days: int | None = None
    nearest_thermal_day: date | None = None
    days_since_clear_thermal: int | None = None
    thermal_valid_frac: float | None = None
    thermal_anchor_spread_c: float | None = None
    signal_agreement: float | None = None
    weather_ok: bool | None = None
    confidence_components: str | None = None

    confidence_score: float
    confidence_score_raw: float | None = None
    uncertainty_penalty: float | None = None
    qa_status: str | None = None
    qa_flags: str | None = None
    dr_mm: float
    taw_mm: float
    raw_mm: float
    rain_mm: float
    peff_mm: float
    ieff_mm: float
    deep_perc_mm: float | None = None
    depletion_frac: float | None = None
    wb_explanation: str | None = None
    stress_level: str


class QaStatusCounts(BaseModel):
    ok: int = 0
    watch: int = 0
    poor: int = 0
    critical: int = 0


class DashboardKpis(BaseModel):
    et0_sum_mm: float
    eta_sum_mm: float
    rain_sum_mm: float
    irrigation_eff_sum_mm: float
    dr_latest_mm: float | None
    taw_latest_mm: float | None
    raw_latest_mm: float | None
    confidence_avg: float | None
    confidence_raw_avg: float | None
    uncertainty_penalty_avg: float | None
    qa_status_counts: QaStatusCounts


class FieldDashboardOverview(BaseModel):
    field: FieldResponse
    from_day: date
    to_day: date
    generated_at: datetime
    kpis: DashboardKpis
    latest_recommendation: RecommendationResponse | None
    series: list[DailySeriesRow]


class FarmFieldHealthRow(BaseModel):
    field_id: int
    field_name: str
    crop_type: str
    area_ha: float | None
    latest_day: date | None
    qa_status: str | None
    confidence_score: float | None
    dr_mm: float | None
    recommendation_mm: float | None
    recommendation_priority: str | None


class FarmDashboardOverview(BaseModel):
    farm_id: str
    generated_at: datetime
    fields_total: int
    qa_status_counts: QaStatusCounts
    priority_counts: dict[str, int]
    fields: list[FarmFieldHealthRow]


class RsSeriesRow(BaseModel):
    day: date
    ndvi_p50: float | None = None
    ndre_p50: float | None = None
    ndmi_p50: float | None = None
    sm_proxy_p50: float | None = None
    cloud_frac: float | None = None
    valid_frac: float | None = None


class RsSeriesResponse(BaseModel):
    field_id: int
    from_day: date
    to_day: date
    rows: list[RsSeriesRow]
