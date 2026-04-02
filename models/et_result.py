from datetime import date

from sqlalchemy import Boolean, Date, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database.session import Base


class ETResult(Base):
    __tablename__ = 'et_results'
    __table_args__ = (UniqueConstraint('field_id', 'day', name='uq_et_field_day'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    field_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    etf: Mapped[float] = mapped_column(Float, nullable=False)
    eta_mm: Mapped[float] = mapped_column(Float, nullable=False)
    kc_act: Mapped[float] = mapped_column(Float, nullable=False)
    source_mode: Mapped[str] = mapped_column(String(32), nullable=False, default='interp')

    # Hybrid ET component lineage (nullable for backward compatibility).
    eta_engine_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    etf_thermal: Mapped[float | None] = mapped_column(Float, nullable=True)
    etf_proxy: Mapped[float | None] = mapped_column(Float, nullable=True)
    interp_distance_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nearest_thermal_day: Mapped[date | None] = mapped_column(Date, nullable=True)
    days_since_clear_thermal: Mapped[int | None] = mapped_column(Integer, nullable=True)
    thermal_valid_frac: Mapped[float | None] = mapped_column(Float, nullable=True)
    thermal_anchor_spread_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    signal_agreement: Mapped[float | None] = mapped_column(Float, nullable=True)
    weather_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    confidence_components: Mapped[str | None] = mapped_column(String(512), nullable=True)

    confidence_score_raw: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    uncertainty_penalty: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    qa_status: Mapped[str] = mapped_column(String(16), nullable=False, default='ok')
    qa_flags: Mapped[str | None] = mapped_column(String(256), nullable=True)
