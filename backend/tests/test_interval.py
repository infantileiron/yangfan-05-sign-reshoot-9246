"""Pure interval logic: reachable leaves, clamping, and the three-way outcome."""
import pytest

from src.business.demo import demo_cameras
from src.business.features import ERROR_KEYS
from src.business.interval import adjudicate, basis, normalize_tolerance, reachable_leaves, tolerance_box


def _tree():
    """A tiny frozen tree: split glare at 10, split sharpness at 50, three leaves."""
    return {
        "signature": "test-tree",
        "features": list(ERROR_KEYS),
        "nodes": [
            {"id": 0, "feature": 1, "threshold": 10.0, "left": 1, "right": 4,
             "decision": None, "risk": None, "counts": None},
            {"id": 1, "feature": 2, "threshold": 50.0, "left": 2, "right": 3,
             "decision": None, "risk": None, "counts": None},
            {"id": 2, "feature": None, "threshold": None, "left": None, "right": None,
             "decision": "补拍", "risk": 90.0, "counts": {"可用": 1, "补拍": 9}},
            {"id": 3, "feature": None, "threshold": None, "left": None, "right": None,
             "decision": "可用", "risk": 0.0, "counts": {"可用": 9, "补拍": 0}},
            {"id": 4, "feature": None, "threshold": None, "left": None, "right": None,
             "decision": "可用", "risk": 10.0, "counts": {"可用": 8, "补拍": 1}},
        ],
    }


ZERO = {"contrast": 0.0, "glare": 0.0, "sharpness": 0.0, "margin": 0.0}


def test_point_reading_inside_one_leaf_is_conclusive():
    decision, leaves, _ = adjudicate(_tree(), [0.5, 5.0, 80.0, 10.0], ZERO)
    assert decision == "可用"
    assert [leaf["id"] for leaf in leaves] == [3]


def test_error_box_crossing_a_split_disagrees():
    # glare 10 ± 2 -> [8, 12] straddles the glare split at 10; the left leaf is
    # 补拍 and the right leaf is 可用, so the box resolves to 复测.
    decision, leaves, _ = adjudicate(_tree(), [0.5, 10.0, 20.0, 10.0], {"glare": 2.0, "contrast": 0, "sharpness": 0, "margin": 0})
    assert decision == "复测"
    assert {leaf["decision"] for leaf in leaves} == {"可用", "补拍"}


def test_all_reshoot_leaves_stay_reshoot():
    decision, leaves, _ = adjudicate(_tree(), [0.5, 5.0, 20.0, 10.0], {"sharpness": 5.0, "glare": 0, "contrast": 0, "margin": 0})
    assert decision == "补拍"
    assert {leaf["id"] for leaf in leaves} == {2}


def test_boundary_touching_left_only_does_not_reach_right():
    # Exactly on the threshold: readings <= threshold use the left branch, so a
    # zero-width error box must only reach the left subtree.
    decision, leaves, _ = adjudicate(_tree(), [0.5, 10.0, 80.0, 10.0], ZERO)
    assert [leaf["id"] for leaf in leaves] == [3]


def test_tolerance_box_clamps_to_domain():
    box = tolerance_box([0.0, 2.0, 50.0, 0.0], {"contrast": 0.5, "glare": 5.0, "sharpness": 5.0, "margin": 0.0})
    assert box["contrast"] == (0.0, 0.5)
    assert box["glare"] == (0.0, 7.0)
    assert box["sharpness"] == (45.0, 55.0)


def test_basis_records_the_full_evidence():
    item = basis(_tree(), [0.5, 10.0, 20.0, 10.0], {"glare": 2.0, "contrast": 0, "sharpness": 0, "margin": 0})
    assert item["decision"] == "复测"
    assert item["tree_signature"] == "test-tree"
    assert len(item["leaves"]) == 2
    assert set(item["interval"]) == set(ERROR_KEYS)


@pytest.mark.parametrize("raw", [
    {"contrast": 0.0, "glare": 0.0, "sharpness": 0.0},
    {"contrast": 0.0, "glare": 0.0, "sharpness": 0.0, "margin": -1.0},
    {"contrast": 0.0, "glare": 0.0, "sharpness": 0.0, "margin": 999.0},
    {"contrast": 0.0, "glare": 0.0, "sharpness": 0.0, "margin": "x"},
    {"contrast": 0.0, "glare": 0.0, "sharpness": 0.0, "margin": 0.0, "bogus": 1},
])
def test_normalize_tolerance_rejects_bad_ranges(raw):
    with pytest.raises(ValueError):
        normalize_tolerance(raw)


def test_demo_camera_ranges_are_valid():
    for camera in demo_cameras():
        assert normalize_tolerance(camera["tolerance"]) == camera["tolerance"]
