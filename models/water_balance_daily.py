from datetime import date

from sqlalchemy import Date, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database.session import Base


class WaterBalanceDaily(Base):
    __tablename__ = 'water_balance_daily'
    __table_args__ = (UniqueConstraint('field_id', 'day', name='uq_water_balance_field_day'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    field_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    dr_mm: Mapped[float] = mapped_column(Float, nullable=False)
    taw_mm: Mapped[float] = mapped_column(Float, nullable=False)
    raw_mm: Mapped[float] = mapped_column(Float, nullable=False)
    peff_mm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ieff_mm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    deep_perc_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    depletion_frac: Mapped[float | None] = mapped_column(Float, nullable=True)
    wb_explanation: Mapped[str | None] = mapped_column(String(512), nullable=True)
    stress_level: Mapped[str] = mapped_column(String(20), nullable=False, default='normal')
