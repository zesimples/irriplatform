from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from database.session import Base


class Field(Base):
    __tablename__ = 'fields'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    area_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    geom = mapped_column(Geometry('MULTIPOLYGON', srid=4326, spatial_index=True), nullable=False)

    crop_type: Mapped[str] = mapped_column(String(32), nullable=False, default='olive')
    soil_type: Mapped[str] = mapped_column(String(32), nullable=False, default='loam')
    irrigation_system: Mapped[str | None] = mapped_column(String(32), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
