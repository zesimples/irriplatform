from datetime import date

from sqlalchemy import Date, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database.session import Base


class SatelliteObservation(Base):
    __tablename__ = 'satellite_observations'
    __table_args__ = (UniqueConstraint('field_id', 'day', 'sensor', name='uq_satobs_field_day_sensor'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    field_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    sensor: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # s2, landsat, s1

    ndvi_p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    ndre_p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    evi_p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    ndmi_p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    sm_proxy_p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    lst_p10: Mapped[float | None] = mapped_column(Float, nullable=True)
    lst_p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    lst_p90: Mapped[float | None] = mapped_column(Float, nullable=True)
    cloud_frac: Mapped[float | None] = mapped_column(Float, nullable=True)
    valid_frac: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Persisted Landsat thermal anchor diagnostics for downstream ETf/QA usage.
    thermal_anchor_etf: Mapped[float | None] = mapped_column(Float, nullable=True)
    thermal_anchor_spread_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    thermal_source_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    thermal_qa_diag: Mapped[str | None] = mapped_column(String(256), nullable=True)

    qa_flag: Mapped[str] = mapped_column(String(32), nullable=False, default='ok')
