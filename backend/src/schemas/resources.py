from datetime import datetime, timezone


def utc(value: datetime | None):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None


def dataset_view(dataset, include_rows=False):
    item = {
        "id": dataset.id, "name": dataset.name, "count": len(dataset.rows),
        "checksum": dataset.checksum, "author": dataset.author, "created_at": utc(dataset.created_at),
    }
    if include_rows:
        item["rows"] = dataset.rows
    return item


def run_view(run, include_result=False):
    item = {
        "id": run.id, "dataset_id": run.dataset_id, "label": run.label, "parameter": run.parameter,
        "status": run.status, "error": run.error, "actor": run.actor,
        "created_at": utc(run.created_at), "started_at": utc(run.started_at),
        "finished_at": utc(run.finished_at),
    }
    if include_result:
        item["result"] = run.result
    return item


def review_view(review):
    return {
        "id": review.id, "run_id": review.run_id, "decision": review.decision,
        "samples": review.samples, "note": review.note, "reviewer": review.reviewer,
        "created_at": utc(review.created_at),
    }


def audit_view(event):
    return {"actor": event.actor, "action": event.action, "subject": event.subject, "created_at": utc(event.created_at)}


def camera_view(camera):
    return {
        "code": camera.code, "name": camera.name, "tolerance": camera.tolerance,
        "updated_by": camera.updated_by, "created_at": utc(camera.created_at),
        "updated_at": utc(camera.updated_at),
    }


def calibration_view(calibration, active=False):
    return {
        "id": calibration.id, "version": calibration.version, "source_run_id": calibration.source_run_id,
        "parameter": calibration.parameter, "tree_signature": calibration.tree.get("signature"),
        "tolerances": calibration.tolerances, "created_by": calibration.created_by,
        "created_at": utc(calibration.created_at), "active": active,
    }


def registration_view(registration, include_basis=False, latest_decision=None):
    item = {
        "id": registration.id, "sample_id": registration.sample_id, "station": registration.station,
        "camera": registration.camera, "status": registration.status,
        "calibration_id": registration.calibration_id, "run_id": registration.run_id,
        "decision": registration.basis.get("decision"),
        "latest_decision": latest_decision or registration.basis.get("decision"),
        "registered_by": registration.registered_by, "registered_at": utc(registration.registered_at),
        "suspended_at": utc(registration.suspended_at), "suspended_reason": registration.suspended_reason,
    }
    if include_basis:
        item["measurement"] = registration.measurement
        item["basis"] = registration.basis
    return item


def check_view(check):
    return {
        "id": check.id, "sample_id": check.sample_id, "calibration_id": check.calibration_id,
        "action": check.action, "decision": check.decision, "actor": check.actor,
        "created_at": utc(check.created_at), "basis": check.basis,
    }
