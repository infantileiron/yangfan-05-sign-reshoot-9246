from fastapi import Response

from src.business.features import ERROR_KEYS
from src.business.interval import adjudicate
from src.business.profile import PROFILE
from src.config.settings import Session
from src.models.dataset import Dataset
from src.schemas.resources import dataset_view, review_view, run_view
from src.services import calibrations, datasets, reviews, runs
from src.services.cameras import tolerance_map
from src.utils.csv_data import render_csv

REASONS = {
    "可用": "误差范围内全部叶子均判可用，可自动放行入册。",
    "补拍": "误差范围内全部叶子均判补拍，退回巡拍。",
    "复测": "误差范围内叶子判定不一致，交编辑复测。",
}


def dataset_details(dataset_id):
    with Session() as db:
        return dataset_view(datasets.require(db, dataset_id), include_rows=True)


def dataset_csv(dataset_id):
    with Session() as db:
        dataset = datasets.require(db, dataset_id)
        contents = render_csv(dataset.rows, [field["key"] for field in PROFILE["columns"]])
        return Response(contents, media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="{dataset_id}-input.csv"',
        })


def _interval_preview(db, run):
    """Show, for each queued photo, every leaf its error box can reach.

    The check runs against the frozen active calibration (its finalized tree and
    captured camera ranges); before the first publish it falls back to this run's
    own tree with the currently registered ranges and says so.
    """
    calibration = calibrations.active(db)
    if calibration is not None:
        tree, tolerances = calibration.tree, calibration.tolerances
        source = f"生效校准 v{calibration.version}"
    else:
        tree = (run.result or {}).get("tree")
        tolerances = tolerance_map(db)
        source = "本次计算树（尚未定稿）"
    if not tree:
        return None
    dataset = db.get(Dataset, run.dataset_id)
    rows = {row["sample_id"]: row for row in dataset.rows}
    preview = []
    for item in run.result["rows"]:
        row = rows.get(item["sample_id"], {})
        camera = row.get("camera") or ""
        camera_tolerance = tolerances.get(camera)
        if not camera_tolerance:
            preview.append({
                "sample_id": item["sample_id"], "station": item["station"], "camera": camera,
                "decision": "复测", "leaf_count": 0, "leaves": "—",
                "reason": f"相机 {camera or '未标注'} 未登记误差范围，不能自动放行。",
            })
            continue
        values = [float(row[key]) for key in ERROR_KEYS]
        decision, leaves, _ = adjudicate(tree, values, camera_tolerance)
        preview.append({
            "sample_id": item["sample_id"], "station": item["station"], "camera": camera,
            "decision": decision, "leaf_count": len(leaves),
            "leaves": "；".join(f"{leaf['decision']} {leaf['risk']}%" for leaf in leaves),
            "reason": REASONS[decision],
        })
    preview.sort(key=lambda row: (row["decision"] == "可用", row["sample_id"]))
    return {"source": source, "rows": preview}


def run_details(run_id):
    with Session() as db:
        run = runs.require(db, run_id)
        result = run_view(run, include_result=True)
        review = reviews.lookup(db, run_id)
        result["review"] = review_view(review) if review else None
        result["interval_preview"] = _interval_preview(db, run)
        return result
