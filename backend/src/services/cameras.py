from fastapi import HTTPException
from sqlalchemy import select

from src.business.interval import normalize_tolerance
from src.config.settings import Session
from src.models.camera import Camera
from src.models.base import utcnow
from src.schemas.resources import camera_view
from src.services.audit import record


def list_cameras():
    with Session() as db:
        return [camera_view(camera) for camera in db.scalars(select(Camera).order_by(Camera.code))]


def tolerance_map(db) -> dict[str, dict]:
    return {camera.code: dict(camera.tolerance) for camera in db.scalars(select(Camera))}


def put(code, body, actor):
    code = (code or "").strip()
    if not code or len(code) > 40:
        raise HTTPException(422, "相机编号须为 1 到 40 个字符。")
    try:
        tolerance = normalize_tolerance(body.tolerance)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    with Session.begin() as db:
        camera = db.get(Camera, code)
        created = camera is None
        if created:
            camera = Camera(code=code, name=body.name, tolerance=tolerance, updated_by=actor)
            db.add(camera)
        else:
            camera.name = body.name
            camera.tolerance = tolerance
            camera.updated_by = actor
            camera.updated_at = utcnow()
        record(db, actor, "camera_saved", code)
        db.flush()
        return {**camera_view(camera), "created": created}
