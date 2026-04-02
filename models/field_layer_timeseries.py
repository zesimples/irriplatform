from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database.session import Base


class FieldLayerTimeseries(Base):
    __tablename__ = 'field_layer_timeseries'
    __table_args__ = (UniqueConstraint('field_id', 'layer_key', 'timestamp', name='uq_field_layer_ts'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    field_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    layer_key: Mapped[str] = mapped_column(String(64), ForeignKey('layer_definitions.layer_key'), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    trust_classification: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_flags: Mapped[str | None] = mapped_column(Text, nullable=True)
    provenance: Mapped[str | None] = mapped_column(Text, nullable=True)
    run_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('layer_runs.id'), nullable=True, index=True)
