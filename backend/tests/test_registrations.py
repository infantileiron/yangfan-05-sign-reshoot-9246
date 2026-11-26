"""Service-level flows: publish, release, recalibration and the audit trail."""
import pytest
from fastapi import HTTPException

from src.business.features import ERROR_KEYS
from src.constants.workflow import Decision, RegistrationStatus, Stage
from src.schemas.requests import CalibrationRequest, CameraRequest, RegistrationRequest, ReviewRequest
from src.services import calibrations, cameras, registrations, reviews, runs


def _make_run(dataset_id, rows, parameter=3):
    from src.business.algorithm import analyze
    from src.config.settings import Session
    from src.models.run import Run

    result = analyze(rows, parameter)
    with Session.begin() as db:
        run = Run(dataset_id=dataset_id, label="本班分流", parameter=parameter,
                  actor="analyst@demo.local", status=Stage.SUCCEEDED.value, result=result)
        db.add(run)
        db.flush()
        return run.id, result


def _dataset(seeded):
    from src.config.settings import Session
    from src.models.dataset import Dataset

    with Session() as db:
        dataset = db.query(Dataset).one()
        return dataset.id, dataset.rows


def _publish(run_id):
    return calibrations.publish(run_id, "analyst@demo.local")


def _release_all(run_id, result):
    return registrations.release(
        run_id,
        RegistrationRequest(samples=[row["sample_id"] for row in result["rows"]]),
        "reviewer@demo.local",
    )


def test_publish_requires_succeeded_run_with_tree(seeded):
    dataset_id, rows = _dataset(seeded)
    from src.config.settings import Session
    from src.models.run import Run

    with Session.begin() as db:
        queued = Run(dataset_id=dataset_id, label="排队", parameter=3, actor="a", status=Stage.QUEUED.value)
        db.add(queued)
        db.flush()
        queued_id = queued.id
    with pytest.raises(HTTPException) as exc:
        calibrations.publish(queued_id, "analyst@demo.local")
    assert exc.value.status_code == 409


def test_first_publish_is_version_one_and_active(seeded):
    dataset_id, rows = _dataset(seeded)
    run_id, _ = _make_run(dataset_id, rows)
    published = _publish(run_id)
    assert published["version"] == 1
    assert published["active"] is True
    assert set(published["tolerances"]) == {"OLD-A1", "MID-C3", "NEW-B2"}
    assert sum(published["readjudication"].values()) == 0


def test_release_only_auto_releases_all_usable_boxes(seeded):
    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    _publish(run_id)
    reviews.sign(run_id, ReviewRequest(decision=Decision.APPROVE,
                                       samples=[row["sample_id"] for row in result["rows"]],
                                       note="核过箭头"), "reviewer@demo.local")
    outcome = _release_all(run_id, result)
    by_id = {item["sample_id"]: item for item in outcome["samples"]}
    assert by_id["HP-Q-02"]["released"] is True
    assert by_id["HP-Q-02"]["decision"] == "可用"
    assert by_id["HP-Q-01"]["released"] is False
    assert by_id["HP-Q-01"]["decision"] == "补拍"
    assert by_id["HP-Q-07"]["decision"] == "复测"
    listed = {row["sample_id"] for row in calibrations.list_registrations()}
    assert listed == {"HP-Q-02", "HP-Q-04", "HP-Q-06"}


def test_release_requires_signoff(seeded):
    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    _publish(run_id)
    with pytest.raises(HTTPException) as exc:
        _release_all(run_id, result)
    assert exc.value.status_code == 409


def test_release_rejects_samples_outside_signoff(seeded):
    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    _publish(run_id)
    reviews.sign(run_id, ReviewRequest(decision=Decision.APPROVE, samples=["HP-Q-02"], note="只签这一张"),
                 "reviewer@demo.local")
    with pytest.raises(HTTPException) as exc:
        registrations.release(run_id, RegistrationRequest(samples=["HP-Q-04"]), "reviewer@demo.local")
    assert exc.value.status_code == 422


def test_registration_basis_records_the_active_calibration(seeded):
    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    published = _publish(run_id)
    reviews.sign(run_id, ReviewRequest(decision=Decision.APPROVE, samples=["HP-Q-02"], note="保留"),
                 "reviewer@demo.local")
    registrations.release(run_id, RegistrationRequest(samples=["HP-Q-02"]), "reviewer@demo.local")
    detail = calibrations.registration_details("HP-Q-02")
    assert detail["status"] == RegistrationStatus.REGISTERED.value
    assert detail["calibration_id"] == published["id"]
    assert detail["basis"]["tree_signature"] == published["tree_signature"]
    assert detail["basis"]["decision"] == "可用"
    assert [check["action"] for check in detail["checks"]] == ["registered"]


def test_recalibration_suspends_failing_and_keeps_passing(seeded):
    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    _publish(run_id)
    reviews.sign(run_id, ReviewRequest(decision=Decision.APPROVE,
                                       samples=[row["sample_id"] for row in result["rows"]],
                                       note="核过箭头"), "reviewer@demo.local")
    _release_all(run_id, result)

    # Widen the MID-C3 contrast error so HP-Q-06's box straddles the 0.395 split.
    cameras.put("MID-C3", CameraRequest(name="备用机 C3",
                                        tolerance={"contrast": 0.4, "glare": 2.0, "sharpness": 2.0, "margin": 0.7}),
                "analyst@demo.local")
    second = _publish(run_id)
    assert second["version"] == 2
    assert second["readjudication"] == {"checked": 3, "released": 2, "suspended": 1}

    rows_by_id = {row["sample_id"]: row for row in calibrations.list_registrations(include_basis=True)}
    assert rows_by_id["HP-Q-06"]["status"] == RegistrationStatus.SUSPENDED.value
    assert rows_by_id["HP-Q-06"]["latest_decision"] == "复测"
    assert rows_by_id["HP-Q-06"]["suspended_reason"] == "校准更新后待编辑复测"
    for sample in ("HP-Q-02", "HP-Q-04"):
        assert rows_by_id[sample]["status"] == RegistrationStatus.REGISTERED.value
        assert rows_by_id[sample]["calibration_id"] == second["id"]

    trail = calibrations.registration_details("HP-Q-06")["checks"]
    assert [check["action"] for check in trail] == ["suspended", "registered"]


def test_release_after_recalibration_uses_new_version(seeded):
    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    _publish(run_id)
    reviews.sign(run_id, ReviewRequest(decision=Decision.APPROVE,
                                       samples=[row["sample_id"] for row in result["rows"]],
                                       note="核过箭头"), "reviewer@demo.local")
    cameras.put("MID-C3", CameraRequest(name="备用机 C3",
                                        tolerance={"contrast": 0.4, "glare": 2.0, "sharpness": 2.0, "margin": 0.7}),
                "analyst@demo.local")
    second = _publish(run_id)
    outcome = _release_all(run_id, result)
    # HP-Q-06 now disagrees inside its box, so it must not be released on v2.
    assert {item["sample_id"] for item in outcome["samples"] if item["released"]} == {"HP-Q-02", "HP-Q-04"}
    by_id = {row["sample_id"]: row for row in calibrations.list_registrations()}
    assert set(by_id) == {"HP-Q-02", "HP-Q-04"}
    assert all(row["calibration_id"] == second["id"] for row in by_id.values())


def test_unregistered_camera_blocks_auto_release(seeded):
    from src.config.settings import Session
    from src.models.camera import Camera

    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    # Drop NEW-B2 before publishing: the frozen calibration has no range for it.
    with Session.begin() as db:
        db.delete(db.get(Camera, "NEW-B2"))
    _publish(run_id)
    reviews.sign(run_id, ReviewRequest(decision=Decision.APPROVE, samples=["HP-Q-02"], note="保留"),
                 "reviewer@demo.local")
    outcome = registrations.release(run_id, RegistrationRequest(samples=["HP-Q-02"]), "reviewer@demo.local")
    assert outcome["samples"][0]["released"] is False
    assert outcome["samples"][0]["decision"] == "复测"


def test_frozen_calibration_keeps_camera_range_snapshot(seeded):
    """Deleting a camera after publish must not change the active calibration."""
    from src.config.settings import Session
    from src.models.camera import Camera

    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    published = _publish(run_id)
    with Session.begin() as db:
        db.delete(db.get(Camera, "NEW-B2"))
    reviews.sign(run_id, ReviewRequest(decision=Decision.APPROVE, samples=["HP-Q-02"], note="保留"),
                 "reviewer@demo.local")
    outcome = registrations.release(run_id, RegistrationRequest(samples=["HP-Q-02"]), "reviewer@demo.local")
    assert outcome["samples"][0]["released"] is True
    assert calibrations.details(published["id"])["tolerances"]["NEW-B2"]["contrast"] == 0.02


def test_recalibration_does_not_resurrect_previously_suspended(seeded):
    """A photo pulled for re-test stays out even if a later rule would accept it."""
    from src.config.settings import Session
    from src.models.registration import Registration

    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    _publish(run_id)
    reviews.sign(run_id, ReviewRequest(decision=Decision.APPROVE, samples=["HP-Q-06"], note="保留"),
                 "reviewer@demo.local")
    registrations.release(run_id, RegistrationRequest(samples=["HP-Q-06"]), "reviewer@demo.local")
    with Session.begin() as db:
        row = db.query(Registration).filter_by(sample_id="HP-Q-06").one()
        row.status = RegistrationStatus.SUSPENDED.value  # simulate an earlier pull order
    third = _publish(run_id)
    assert third["readjudication"]["checked"] == 0
    with Session() as db:
        row = db.query(Registration).filter_by(sample_id="HP-Q-06").one()
        assert row.status == RegistrationStatus.SUSPENDED.value


def test_publish_requires_at_least_one_camera(seeded):
    from src.config.settings import Session
    from src.models.camera import Camera

    dataset_id, rows = _dataset(seeded)
    run_id, _ = _make_run(dataset_id, rows)
    with Session.begin() as db:
        for camera in db.query(Camera).all():
            db.delete(camera)
    with pytest.raises(HTTPException) as exc:
        _publish(run_id)
    assert exc.value.status_code == 422


def test_release_before_publish_is_refused(seeded):
    from src.config.settings import Session
    from src.models.calibration import CalibrationState

    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    reviews.sign(run_id, ReviewRequest(decision=Decision.APPROVE,
                                       samples=[row["sample_id"] for row in result["rows"]],
                                       note="核过箭头"), "reviewer@demo.local")
    with Session.begin() as db:
        state = db.get(CalibrationState, 1)
        state.active_id = None
    with pytest.raises(HTTPException) as exc:
        _release_all(run_id, result)
    assert exc.value.status_code == 409
    assert calibrations.list_registrations() == []


def test_registration_ledger_shows_basis_snapshot(seeded):
    """The ledger must expose the exact basis that released each photo."""
    dataset_id, rows = _dataset(seeded)
    run_id, result = _make_run(dataset_id, rows)
    published = _publish(run_id)
    reviews.sign(run_id, ReviewRequest(decision=Decision.APPROVE,
                                       samples=[row["sample_id"] for row in result["rows"]],
                                       note="核过箭头"), "reviewer@demo.local")
    _release_all(run_id, result)
    registered = [row for row in calibrations.list_registrations(include_basis=True)
                  if row["status"] == RegistrationStatus.REGISTERED.value]
    assert registered
    for row in registered:
        assert row["basis"]["decision"] == "可用"
        assert row["basis"]["tree_signature"] == published["tree_signature"]
        assert set(row["basis"]["interval"]) == set(ERROR_KEYS)
        assert all(leaf["decision"] == "可用" for leaf in row["basis"]["leaves"])
        assert row["basis"]["tolerance"] == published["tolerances"][row["camera"]]
