from datetime import datetime

from sqlalchemy import JSON, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base, new_id, utcnow


class Calibration(Base):
    """A frozen adjudication rule: finalized tree, miss cost and camera error ranges.

    Each row is immutable once written; the newest version is the active rule.
    Registrations bind to the calibration that was active when they were released.
    """

    __tablename__ = "calibrations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    version: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    source_run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    parameter: Mapped[float] = mapped_column(Float)
    tree: Mapped[dict] = mapped_column(JSON)
    tolerances: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class CalibrationState(Base):
    """Singleton pointer to the active calibration; row lock serializes finalize/register."""

    __tablename__ = "calibration_state"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    active_id: Mapped[str | None] = mapped_column(ForeignKey("calibrations.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
