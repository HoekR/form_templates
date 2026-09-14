import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tasks/01_template_builder/scripts/01_build_canonical_master.py"
SPEC = importlib.util.spec_from_file_location("build_canonical_master", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def test_step1_builds_29_reviewed_master_fields(tmp_path):
    output = tmp_path / "form_d1.json"
    result = MODULE.build_template(
        ROOT / "output/review_reports/printed_prompt_review_with_scored_merge_proposals.csv",
        ROOT / "data/ground_truth/images",
        ROOT / "data/ground_truth/images/a2478-abeling-j-a-1423039_p0006_D1_page1.png",
        output,
    )

    fields = result["pages"]["D1-1"]
    assert len(fields) == 29
    assert len({field["merge_group"] for field in fields}) == 29
    assert len({field["field_id"] for field in fields}) == 29
    assert all(field["derived_label"] for field in fields)
    assert all(set(field["bbox_px"]) == {"x", "y", "w", "h"} for field in fields)
    assert all(set(field["bbox_spread"]) == {"x", "y", "w", "h"} for field in fields)
    assert all(field["alignment"]["min_inliers"] >= 6 for field in fields)
    assert any(field["merge_group"] == "D1-1_MERGE_259" for field in fields)
    assert output.is_file()


def test_normalize_source_and_bbox_scales_both_coordinate_spaces():
    import numpy as np

    source = np.zeros((100, 200, 3), dtype=np.uint8)
    normalized, bbox, scale = MODULE.normalize_source_and_bbox(
        source,
        {"x": 20, "y": 10, "w": 40, "h": 20},
        (200, 400, 3),
    )

    assert normalized.shape[:2] == (200, 400)
    assert bbox == {"x": 40, "y": 20, "w": 80, "h": 40}
    assert scale == (2.0, 2.0)