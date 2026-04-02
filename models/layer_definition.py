from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database.session import Base


class LayerDefinition(Base):
    __tablename__ = 'layer_definitions'

    layer_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    trust_classification: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    temporal_resolution: Mapped[str] = mapped_column(String(32), nullable=False)
    spatial_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    supports_raster: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    supports_field_values: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    provider_or_model: Mapped[str] = mapped_column(String(128), nullable=False)
    confidence_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    experimental_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    legend_style: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
