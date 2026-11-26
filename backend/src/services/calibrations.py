"""Freeze a run's tree plus the current camera ranges into a calibration version.

Making a version active re-adjudicates every existing registration under the new
rule: photos whose reading still resolves to all-可用 leaves stay registered under
the new calibration; everything else (补拍 or 复测) is suspended first, while the
rest of the same batch is released as usual.  Activation takes a row lock on the
singleton state so that a concurrent registration either lands fully before the
swap or is judged by the new rule.
"""

from fastapi import HTTPException
from sqlalchemy import func, select

from src.business.features import ERROR_KEYS
from src.business.interval import adjudicate, basis as basis_of
from src.config.settings import Session
from src.constants.workflow import IntervalDecision, RegistrationStatus, Stage
from src.models.base import utcnow
from src.models.calibration import Calibration, CalibrationState
from src.models.registration import Registration, RegistrationCheck
from src.schemas.resources import calibration_view, check_view, registration_view
from src.services import cameras, runs
from src.services.audit import record

STATE_ID = 1


def active(db) -> Calibration | None:
    state = db.get(CalibrationState, STATE_ID)
    if state is None or state.active_id is None:
        return None
    return db.get(Calibration, state.active_id)


def lock_state(db) -> CalibrationState:
    """Shared lock: concurrent registrations proceed, a publish waits for them."""
    state = db.get(CalibrationState, STATE_ID, with_for_update={"read": True})
    if state is None or state.active_id is None:
        raise HTTPException(409, "尚无生效的校准，请先定稿一次分流试算。")
    return state


def list_calibrations():
    with Session() as db:
        current = active(db)
        rows = db.scalars(select(Calibration).order_by(Calibration.version.desc()))
        return [calibration_view(calibration, active=current is not None and calibration.id == current.id)
                for calibration in rows]


def details(calibration_id):
    with Session() as db:
        calibration = db.get(Calibration, calibration_id)
        if calibration is None:
            raise HTTPException(404, "校准版本不存在。")
        current = active(db)
        item = calibration_view(calibration, active=current is not None and calibration.id == current.id)
        item["tree"] = calibration.tree
        return item


def _rejudge(calibration: Calibration, registration: Registration):
    camera_tolerance = calibration.tolerances.get(registration.camera)
    if not camera_tolerance:
        return IntervalDecision.RETEST.value, {
            "decision": IntervalDecision.RETEST.value, "measurement": registration.measurement,
            "leaves": [], "tree_signature": calibration.tree.get("signature"),
            "note": f"相机 {registration.camera} 未登记测量误差范围。",
        }
    values = [registration.measurement[key] for key in ERROR_KEYS]
    decision, _, _ = adjudicate(calibration.tree, values, camera_tolerance)
    return decision, basis_of(calibration.tree, values, camera_tolerance)


def _readjudicate(db, calibration: Calibration, actor: str) -> dict:
    """Re-judge photos currently in the manual; suspended ones await a re-test.

    Only rows still marked registered are examined.  A previously suspended photo
    was already pulled for a re-shoot or editor re-test and must not slip back
    into the manual just because the rule changed again.
    """
    summary = {"checked": 0, "released": 0, "suspended": 0}
    registered = select(Registration).where(Registration.status == RegistrationStatus.REGISTERED.value)
    for registration in db.scalars(registered.order_by(Registration.sample_id)):
        decision, basis = _rejudge(calibration, registration)
        summary["checked"] += 1
        if decision == IntervalDecision.USABLE.value:
            registration.basis = basis
            registration.calibration_id = calibration.id
            registration.suspended_at = None
            registration.suspended_reason = None
            action = "rereleased"
            summary["released"] += 1
        else:
            registration.status = RegistrationStatus.SUSPENDED.value
            registration.suspended_at = utcnow()
            registration.suspended_reason = (
                "校准更新后待补拍" if decision == IntervalDecision.RESHOOT.value else "校准更新后待编辑复测"
            )
            action = "suspended"
            summary["suspended"] += 1
        db.add(RegistrationCheck(
            sample_id=registration.sample_id, calibration_id=calibration.id, action=action,
            decision=decision, basis=basis, actor=actor,
        ))
        record(db, actor, f"registration_{action}", registration.sample_id)
    return summary


def publish(run_id, actor):
    with Session.begin() as db:
        run = runs.require(db, run_id)
        if run.status != Stage.SUCCEEDED.value:
            raise HTTPException(409, "计算成功后才能定稿校准。")
        tree = run.result.get("tree")
        if not tree:
            raise HTTPException(409, "该计算单没有可定稿的树，请重新计算。")
        tolerances = cameras.tolerance_map(db)
        if not tolerances:
            raise HTTPException(422, "请先登记各相机的测量误差范围。")
        state = db.get(CalibrationState, STATE_ID, with_for_update=True)
        if state is None:
            state = CalibrationState(id=STATE_ID)
            db.add(state)
            db.flush()
        version = (db.scalar(select(func.max(Calibration.version))) or 0) + 1
        calibration = Calibration(
            version=version, source_run_id=run_id, parameter=run.parameter, tree=tree,
            tolerances=tolerances, created_by=actor,
        )
        db.add(calibration)
        db.flush()
        state.active_id = calibration.id
        state.updated_at = utcnow()
        summary = _readjudicate(db, calibration, actor)
        record(db, actor, "calibration_published", calibration.id)
        db.flush()
        return {**calibration_view(calibration, active=True), "readjudication": summary}


def list_registrations(status: str | None = None, include_basis: bool = False):
    with Session() as db:
        query = select(Registration).order_by(Registration.registered_at.desc(), Registration.id.desc())
        if status:
            query = query.where(Registration.status == status)
        registrations = list(db.scalars(query))
        latest = _latest_decisions(db, [row.sample_id for row in registrations])
        return [registration_view(row, include_basis=include_basis, latest_decision=latest.get(row.sample_id))
                for row in registrations]


def _latest_decisions(db, sample_ids: list[str]) -> dict[str, str]:
    if not sample_ids:
        return {}
    seen = {}
    for check in db.scalars(
        select(RegistrationCheck).where(RegistrationCheck.sample_id.in_(sample_ids))
        .order_by(RegistrationCheck.created_at.desc(), RegistrationCheck.id.desc())
    ):
        seen.setdefault(check.sample_id, check.decision)
    return seen


def registration_details(sample_id):
    with Session() as db:
        registration = db.scalar(select(Registration).where(Registration.sample_id == sample_id))
        if registration is None:
            raise HTTPException(404, "此照片尚未入册。")
        checks = list(db.scalars(
            select(RegistrationCheck).where(RegistrationCheck.sample_id == sample_id)
            .order_by(RegistrationCheck.created_at.desc(), RegistrationCheck.id.desc())
        ))
        item = registration_view(
            registration, include_basis=True,
            latest_decision=checks[0].decision if checks else None,
        )
        item["checks"] = [check_view(check) for check in checks]
        return item
