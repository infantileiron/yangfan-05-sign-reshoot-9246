"""Adjudicate a photo against the frozen tree over a measurement error box.

A down-scaled sign photo only yields readings to within the shooting camera's
error range.  Instead of trusting the point reading, walk the finalized tree
over the full box ``[value - error, value + error]`` and collect every leaf the
true reading could land in.

* all reachable leaves say 可用  -> the photo may be auto-released (入册)
* all reachable leaves say 补拍  -> a definite reshoot
* the leaves disagree            -> hand the photo to an editor for re-test
"""

import math

from .features import DISPOSITION, ERROR_KEYS, FEATURES, LIMITS

USABLE = DISPOSITION[0]
RESHOOT = DISPOSITION[1]
RETEST = "复测"


def normalize_tolerance(raw: dict) -> dict[str, float]:
    """Validate a camera's per-feature measurement error half-widths."""
    if not isinstance(raw, dict):
        raise ValueError("测量误差范围须按字段填写。")
    unknown = set(raw) - set(ERROR_KEYS)
    if unknown:
        raise ValueError(f"未知的误差字段：{', '.join(sorted(unknown))}。")
    cleaned = {}
    for key, label, high, _ in FEATURES:
        if key not in raw:
            raise ValueError(f"缺少「{label}」的测量误差范围。")
        try:
            value = float(raw[key])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"「{label}」的测量误差范围应为数字。") from exc
        if not math.isfinite(value) or value < 0 or value > high:
            raise ValueError(f"「{label}」的测量误差范围须介于 0 和 {high:g}。")
        cleaned[key] = value
    return cleaned


def _readings(values: list[float]) -> dict[str, float]:
    return dict(zip(ERROR_KEYS, values))


def tolerance_box(values: list[float], tolerance: dict[str, float]) -> dict[str, tuple[float, float]]:
    """Clamp each reading's error range to the feature's physical domain."""
    box = {}
    for key, value in _readings(values).items():
        error = max(0.0, float(tolerance[key]))
        box[key] = (max(0.0, value - error), min(float(LIMITS[key]), value + error))
    return box


def reachable_leaves(snapshot: dict, box: dict[str, tuple[float, float]]) -> list[dict]:
    """Return every leaf reachable by any reading inside ``box``."""
    nodes = {node["id"]: node for node in snapshot["nodes"]}
    leaves: list[dict] = []

    def walk(node_id: int, bounds: dict[str, tuple[float, float]], conditions: tuple[str, ...]):
        node = nodes[node_id]
        if node["feature"] is None:
            leaves.append({
                "id": node["id"],
                "decision": node["decision"],
                "risk": node["risk"],
                "counts": node["counts"],
                "path": " → ".join(conditions) or "根节点规则",
            })
            return
        key, label = ERROR_KEYS[node["feature"]], FEATURES[node["feature"]][1]
        threshold = node["threshold"]
        low, high = bounds[key]
        if low <= threshold:
            narrowed = dict(bounds)
            narrowed[key] = (low, min(high, threshold))
            walk(node["left"], narrowed, conditions + (f"{label} ≤ {threshold:.4g}",))
        if high > threshold:
            narrowed = dict(bounds)
            narrowed[key] = (max(low, threshold), high)
            walk(node["right"], narrowed, conditions + (f"{label} > {threshold:.4g}",))

    walk(snapshot["nodes"][0]["id"], box, ())
    return leaves


def adjudicate(snapshot: dict, values: list[float], tolerance: dict[str, float]):
    """Return ``(decision, leaves, box)`` for one photo.

    ``decision`` is 可用 / 补拍 / 复测.  Only an all-可用 leaf set is safe to
    auto-release; a disagreement between leaves is an editor re-test.
    """
    box = tolerance_box(values, tolerance)
    leaves = reachable_leaves(snapshot, box)
    outcomes = {leaf["decision"] for leaf in leaves}
    if outcomes == {USABLE}:
        decision = USABLE
    elif outcomes == {RESHOOT}:
        decision = RESHOOT
    else:
        decision = RETEST
    return decision, leaves, box


def basis(snapshot: dict, values: list[float], tolerance: dict[str, float]) -> dict:
    """A JSON-safe record of how one photo was adjudicated, for the workbench."""
    decision, leaves, box = adjudicate(snapshot, values, tolerance)
    return {
        "decision": decision,
        "measurement": _readings(values),
        "tolerance": {key: max(0.0, float(tolerance[key])) for key in ERROR_KEYS},
        "interval": {key: [round(low, 6), round(high, 6)] for key, (low, high) in box.items()},
        "leaves": leaves,
        "tree_signature": snapshot["signature"],
    }
