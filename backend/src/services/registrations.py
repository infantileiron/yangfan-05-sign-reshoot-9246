"""Release editor-approved photos into the volunteer manual under the active rule.

Concurrency contract: releasing takes a shared lock on the calibration state, so
the active version is pinned for the whole transaction.  A concurrent publish
must wait for in-flight releases and then re-applies its rule to every row, while
a release that starts after a publish uses the new version.  Either way a photo
is released by the calibration that was active at the moment of release.
"""

from fastapi import HTTPException
from sqlalchemy import select

from src.business.features import ERROR_KEYS
from src.business.interval import RETEST, USABLE, adjudicate, basis as basis_of
from src.config.settings import Session
from src.constants.workflow import Decision, RegistrationStatus, Stage
from src.models.calibration import Calibration
from src.models.dataset import Dataset
from src.models.registration import Registration, RegistrationCheck
from src.models.review import Review
from src.services import calibrations, runs
from src.services.audit import record


def _approved_samples(db, run_id) -> set[str]:
    review = db.scalar(select(Review).where(Review.run_id == run_id))
    if review is None or review.decision != Decision.APPROVE.value:
        raise HTTPException(409, "该计算单尚未签发，不能入册。")
    return set(review.samples)


def release(run_id, body, actor):
    requested = list(dict.fromkeys(body.samples))
    with Session.begin() as db:
        run = runs.require(db, run_id)
        if run.status != Stage.SUCCEEDED.value or not run.result:
            raise HTTPException(409, "计算成功后才能入册。")
        approved = _approved_samples(db, run_id)
        unknown = set(requested) - approved
        if unknown:
            raise HTTPException(422, f"以下照片未签发给该计算单：{', '.join(sorted(unknown))}。")
        state = calibrations.lock_state(db)
        calibration = db.get(Calibration, state.active_id)
        dataset = db.get(Dataset, run.dataset_id)
        rows = {row["sample_id"]: row for row in dataset.rows}

        results = []
        for sample_id in requested:
            row = rows.get(sample_id)
            if row is None:
                raise HTTPException(409, f"数据版本中找不到照片 {sample_id}。")
            camera = row.get("camera") or ""
            camera_tolerance = calibration.tolerances.get(camera)
            measurement = {key: float(row[key]) for key in ERROR_KEYS}
            if not camera_tolerance:
                results.append({"sample_id": sample_id, "released": False,
                                "decision": RETEST, "reason": f"相机 {camera or '未标注'} 未登记误差范围。"})
                continue
            values = [measurement[key] for key in ERROR_KEYS]
            decision, _, _ = adjudicate(calibration.tree, values, camera_tolerance)
            if decision != USABLE:
                reason = "误差范围内可能落入补拍叶，需编辑复测。" if decision == RETEST else "误差范围内均为补拍，退回巡拍。"
                results.append({"sample_id": sample_id, "released": False, "decision": decision, "reason": reason})
                continue
            basis = basis_of(calibration.tree, values, camera_tolerance)
            existing = db.scalar(select(Registration).where(Registration.sample_id == sample_id))
            if existing is None:
                existing = Registration(
                    sample_id=sample_id, station=row.get("station", ""), camera=camera,
                    measurement=measurement, status=RegistrationStatus.REGISTERED.value,
                    calibration_id=calibration.id, basis=basis, run_id=run_id, registered_by=actor,
                )
                db.add(existing)
            else:
                existing.measurement = measurement
                existing.camera = camera
                existing.status = RegistrationStatus.REGISTERED.value
                existing.calibration_id = calibration.id
                existing.basis = basis
                existing.run_id = run_id
                existing.registered_by = actor
                existing.suspended_at = None
                existing.suspended_reason = None
            db.add(RegistrationCheck(
                sample_id=sample_id, calibration_id=calibration.id, action="registered",
                decision=decision, basis=basis, actor=actor,
            ))
            record(db, actor, "registration_registered", sample_id)
            results.append({"sample_id": sample_id, "released": True, "decision": decision,
                            "reason": "误差范围内全部叶子均判可用，自动放行。"})
        db.flush()
        return {"run_id": run_id, "calibration_id": calibration.id,
                "released": sum(item["released"] for item in results), "samples": results}


def list_registrations(status: str | None = None, include_basis: bool = False):
    return calibrations.list_registrations(status, include_basis)


def details(sample_id):
    return calibrations.registration_details(sample_id)
