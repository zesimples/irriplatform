from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from database.session import Base


class Recommendation(Base):
    __tablename__ = 'recommendations'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    field_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    recommended_mm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    suggested_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default='low')
    reason: Mapped[str] = mapped_column(String(512), nullable=False, default='')
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)

    strategy_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    trigger: Mapped[str | None] = mapped_column(String(48), nullable=True)
    target_refill_fraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_depletion_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    gross_depth_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_depth_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    explanation: Mapped[str | None] = mapped_column(String(512), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
