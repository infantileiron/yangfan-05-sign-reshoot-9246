"""Initial schema for a fresh Compose volume."""
from sqlalchemy import select

from src.models.account import Account
from src.models.audit import Event
from src.models.calibration import Calibration, CalibrationState
from src.models.camera import Camera
from src.models.dataset import Dataset
from src.models.registration import Registration, RegistrationCheck
from src.models.review import Review
from src.models.run import Run

SCHEMA = (Account, Dataset, Run, Review, Event, Camera, Calibration, CalibrationState, Registration, RegistrationCheck)


def migrate(engine):
    tables = [model.__table__ for model in SCHEMA]
    Account.metadata.create_all(engine, tables=tables)
    # The singleton state row is the lock every publish/registration serializes on.
    with engine.begin() as connection:
        exists = connection.execute(
            select(CalibrationState.id).where(CalibrationState.id == 1)
        ).first()
        if exists is None:
            connection.execute(CalibrationState.__table__.insert().values(id=1))
