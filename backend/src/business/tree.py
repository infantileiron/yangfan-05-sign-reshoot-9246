"""Serialize a fitted decision tree so a frozen adjudication can be replayed."""

import hashlib
import json

from .features import DISPOSITION, FEATURES


def tree_snapshot(model, leaf_counts) -> dict:
    """Return a JSON-safe copy of the tree with per-leaf history counts.

    The snapshot is the authoritative "定稿的树": review and recalibration both
    replay it instead of refitting, so a registered photo can always be traced
    back to the exact structure that adjudicated it.
    """
    tree = model.tree_
    nodes = []
    for node_id in range(tree.node_count):
        if tree.children_left[node_id] == -1:
            counts = leaf_counts.get(node_id)
            total = sum(counts.values()) if counts else 0
            weight = tree.value[node_id][0]
            decision = DISPOSITION[int(model.classes_[int(weight.argmax())])]
            nodes.append({
                "id": node_id,
                "feature": None,
                "threshold": None,
                "left": None,
                "right": None,
                "decision": decision,
                "risk": round(100 * (counts.get(1, 0) / total), 1) if total else 0.0,
                "counts": {DISPOSITION[0]: counts.get(0, 0) if counts else 0,
                           DISPOSITION[1]: counts.get(1, 0) if counts else 0},
            })
        else:
            nodes.append({
                "id": node_id,
                "feature": int(tree.feature[node_id]),
                "threshold": float(tree.threshold[node_id]),
                "left": int(tree.children_left[node_id]),
                "right": int(tree.children_right[node_id]),
                "decision": None,
                "risk": None,
                "counts": None,
            })
    payload = {"features": [key for key, _, _, _ in FEATURES], "nodes": nodes}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {**payload, "signature": hashlib.sha256(encoded.encode()).hexdigest()[:16]}
