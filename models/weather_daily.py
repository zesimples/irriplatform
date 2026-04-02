from datetime import date

from sqlalchemy import Date, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database.session import Base


class WeatherDaily(Base):
    __tablename__ = 'weather_daily'
    __table_args__ = (UniqueConstraint('field_id', 'day', name='uq_weather_field_day'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    field_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    tmin_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    tmax_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    rh_mean_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_2m_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    rs_mj_m2_day: Mapped[float | None] = mapped_column(Float, nullable=True)

    et0_mm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    et0_source: Mapped[str] = mapped_column(String(32), nullable=False, default='missing')
    fao56_et0_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    provider_et0_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    elevation_m: Mapped[float | None] = mapped_column(Float, nullable=True)

    rain_mm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    qa_flag: Mapped[str] = mapped_column(String(32), nullable=False, default='ok')
