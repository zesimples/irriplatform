from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database.session import Base


class RasterAsset(Base):
    __tablename__ = 'raster_assets'

    asset_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    layer_key: Mapped[str] = mapped_column(String(64), ForeignKey('layer_definitions.layer_key'), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    storage_uri: Mapped[str] = mapped_column(Text, nullable=False)
    resolution: Mapped[float | None] = mapped_column(Float, nullable=True)
    bounds: Mapped[str | None] = mapped_column(Text, nullable=True)
    band_metadata: Mapped[str | None] = mapped_column(Text, nullable=True)
    style_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default='available')
