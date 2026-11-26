from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.constants.workflow import RegistrationStatus
from src.models.base import Base, new_id, utcnow


class Registration(Base):
    """One photo's place in the volunteer manual and the basis that put it there.

    ``basis`` is the adjudication under ``calibration_id`` that currently backs
    the row.  ``checks`` keep every earlier basis so the workbench can show what
    was known when the photo was first released.
    """

    __tablename__ = "registrations"
    __table_args__ = (UniqueConstraint("sample_id", name="one_registration_per_photo"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    sample_id: Mapped[str] = mapped_column(String(120), index=True)
    station: Mapped[str] = mapped_column(String(120))
    camera: Mapped[str] = mapped_column(String(40))
    measurement: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default=RegistrationStatus.REGISTERED.value, index=True)
    calibration_id: Mapped[str] = mapped_column(ForeignKey("calibrations.id"), index=True)
    basis: Mapped[dict] = mapped_column(JSON)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    registered_by: Mapped[str] = mapped_column(String(160))
    registered_at: Mapped[datetime] = mapped_column(default=utcnow)
    suspended_at: Mapped[datetime | None]
    suspended_reason: Mapped[str | None] = mapped_column(Text)


class RegistrationCheck(Base):
    """Append-only trail of each adjudication that touched a registration."""

    __tablename__ = "registration_checks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    sample_id: Mapped[str] = mapped_column(String(120), index=True)
    calibration_id: Mapped[str] = mapped_column(ForeignKey("calibrations.id"), index=True)
    action: Mapped[str] = mapped_column(String(60))
    decision: Mapped[str] = mapped_column(String(20))
    basis: Mapped[dict] = mapped_column(JSON)
    actor: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
