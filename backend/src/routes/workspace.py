from fastapi import APIRouter, Depends

from src.business.profile import PROFILE
from src.controllers import workspace
from src.routes.dependencies import analyst, current_account, reviewer
from src.schemas.requests import CameraRequest, CalibrationRequest, Import, RegistrationRequest, ReviewRequest, RunRequest
from src.services import audit, calibrations, cameras, datasets, exports, registrations, reviews, runs

router = APIRouter(dependencies=[Depends(current_account)])


@router.get("/profile")
def profile():
    return PROFILE


@router.get("/datasets")
def list_datasets():
    return datasets.list_datasets()


@router.post("/datasets")
def import_dataset(body: Import, account=Depends(analyst)):
    return datasets.ingest(body.name, body.csv, account.email)


router.add_api_route("/datasets/{dataset_id}", workspace.dataset_details, methods=["GET"])
router.add_api_route("/datasets/{dataset_id}/csv", workspace.dataset_csv, methods=["GET"])


@router.get("/runs")
def list_runs():
    return runs.list_runs()


@router.post("/runs", status_code=202)
def queue_run(body: RunRequest, account=Depends(analyst)):
    return runs.submit(body, account.email)


router.add_api_route("/runs/{run_id}", workspace.run_details, methods=["GET"])
router.add_api_route("/runs/{run_id}/csv", exports.download, methods=["GET"])
router.add_api_route("/runs/{run_id}/handoff.csv", exports.signed_download, methods=["GET"])


@router.post("/runs/{run_id}/review", status_code=201)
def review_run(run_id: str, body: ReviewRequest, account=Depends(reviewer)):
    return reviews.sign(run_id, body, account.email)


router.add_api_route("/reviews", reviews.list_reviews, methods=["GET"])
router.add_api_route("/audit", audit.recent, methods=["GET"])


@router.get("/cameras")
def list_cameras():
    return cameras.list_cameras()


@router.put("/cameras/{code}")
def save_camera(code: str, body: CameraRequest, account=Depends(analyst)):
    return cameras.put(code, body, account.email)


@router.get("/calibrations")
def list_calibrations():
    return calibrations.list_calibrations()


router.add_api_route("/calibrations/{calibration_id}", calibrations.details, methods=["GET"])


@router.post("/calibrations", status_code=201)
def publish_calibration(body: CalibrationRequest, account=Depends(analyst)):
    return calibrations.publish(body.run_id, account.email)


@router.get("/registrations")
def list_registrations(status: str | None = None, include_basis: bool = False):
    return registrations.list_registrations(status, include_basis)


router.add_api_route("/registrations/{sample_id}", registrations.details, methods=["GET"])


@router.post("/runs/{run_id}/registrations", status_code=201)
def release_registrations(run_id: str, body: RegistrationRequest, account=Depends(reviewer)):
    return registrations.release(run_id, body, account.email)
