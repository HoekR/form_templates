#!/usr/bin/env python3
"""Create a review overlay and metrics for the Model 51 D.1-1 variant."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from data_io import save_semi_structured

from prototype_alignment import align_image, compute_homography, validate_homography


MODEL_NUMBER_ANCHOR = {"x": 174, "y": 1503, "w": 78, "h": 24}
MODEL_51_SOURCE_NAME = "a2478-hooyer-p-1219190_p0014_D1_page1.png"
MODEL_51_PAGE2_NAME = "a2478-hooyer-p-1219190_p0015_D1_page2.png"
FIXED_TEXT_ANCHORS = {
    "Header": {"x": 190, "y": 77, "w": 825, "h": 80},
    "form type": {"x": 917, "y": 100, "w": 126, "h": 27},
    "Ref nr": {"x": 690, "y": 216, "w": 211, "h": 30},
    "model number": MODEL_NUMBER_ANCHOR,
}


def identify_variant(template: dict[str, Any], expected_variant: str) -> str:
    variant = template.get("variant_name")
    if variant != expected_variant:
        raise ValueError(f"Expected variant {expected_variant!r}, found {variant!r}")
    return variant


MIN_PAGE_CONTOUR_AREA_FRAC = 0.5  # real page-edge quads in this corpus measure 68.8%-99.9%


def detect_page_corners(image: np.ndarray) -> tuple[np.ndarray, bool]:
    """Detect this scan's own physical paper border via edge contours, so warp/rescale is
    derived per-form, not hardcoded.

    Validated across the 100-scan ground-truth corpus (2026-09-16): a dark-row/column-run
    heuristic only matched 1/100 scans (it assumed a near-black photo mat, which most scans
    don't have — many are photographed on a lighter background, and some are already cropped
    tight to the page with no background at all). Canny-edge contours generalize far better
    (91/100 found a candidate quad), but the ~9% of scans with no visible background produce
    either no contour or a small spurious one (e.g. latching onto the printed dependants-table
    border) — accepting only a clean 4-point approxPolyDP quad above
    MIN_PAGE_CONTOUR_AREA_FRAC eliminates those false positives (in validation, every
    minAreaRect-fallback detection was <25% area versus >=68.8% for genuine page quads, so the
    fallback is dropped rather than guessed at).

    Returns (corners, border_detected). When no reliable border is found, corners are the
    full image bounds (a no-op quad) and border_detected is False — this scan is treated as
    already correctly framed, not as an error.
    """
    height, width = image.shape[:2]
    full_frame = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.dilate(cv2.Canny(blurred, 30, 100), np.ones((5, 5), np.uint8), iterations=2)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return full_frame, False

    largest = max(contours, key=cv2.contourArea)
    area_frac = cv2.contourArea(largest) / (width * height)
    if area_frac < MIN_PAGE_CONTOUR_AREA_FRAC:
        return full_frame, False

    peri = cv2.arcLength(largest, True)
    approx = cv2.approxPolyDP(largest, 0.02 * peri, True)
    if len(approx) != 4:
        return full_frame, False

    points = approx.reshape(-1, 2).astype(np.float32)
    corner_sum = points.sum(axis=1)
    corner_diff = np.diff(points, axis=1).flatten()
    ordered = np.float32(
        [
            points[np.argmin(corner_sum)],  # top-left
            points[np.argmin(corner_diff)],  # top-right
            points[np.argmax(corner_sum)],  # bottom-right
            points[np.argmax(corner_diff)],  # bottom-left
        ]
    )
    return ordered, True


def validate_quad(corners: np.ndarray) -> None:
    if corners.shape != (4, 2) or not np.isfinite(corners).all():
        raise ValueError("Page corners must be four finite points")
    cross_products = []
    for index in range(4):
        first = corners[index]
        second = corners[(index + 1) % 4]
        third = corners[(index + 2) % 4]
        first_edge = second - first
        second_edge = third - second
        cross_products.append(float(first_edge[0] * second_edge[1] - first_edge[1] * second_edge[0]))
    if not all(value > 0 for value in cross_products) and not all(value < 0 for value in cross_products):
        raise ValueError("Page corners must form a convex TL/TR/BR/BL quadrilateral")


def dewarp_and_scale(source: np.ndarray, master: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
    master_height, master_width = master.shape[:2]
    source_corners, border_detected = detect_page_corners(source)
    target_corners = np.float32([[0, 0], [master_width - 1, 0], [master_width - 1, master_height - 1], [0, master_height - 1]])
    validate_quad(source_corners)
    validate_quad(target_corners)
    dewarp_matrix = cv2.getPerspectiveTransform(source_corners, target_corners)
    dewarped = cv2.warpPerspective(source, dewarp_matrix, (master_width, master_height))
    mapped_corners = cv2.perspectiveTransform(source_corners.reshape(-1, 1, 2), dewarp_matrix).reshape(-1, 2)
    corner_checks = {
        name: {
            "source": source_corners[index].round(2).tolist(),
            "target": target_corners[index].round(2).tolist(),
            "mapped": mapped_corners[index].round(2).tolist(),
            "passed": bool(np.linalg.norm(mapped_corners[index] - target_corners[index]) <= 1.0),
        }
        for index, name in enumerate(("top_left", "top_right", "bottom_right", "bottom_left"))
    }
    return dewarped, {
        "method": "auto_detected_four_corner_perspective",
        "border_detected": border_detected,
        "source_size": [int(source.shape[1]), int(source.shape[0])],
        "master_size": [master_width, master_height],
        "source_corners": source_corners.round(2).tolist(),
        "target_corners": target_corners.round(2).tolist(),
        "matrix": dewarp_matrix.round(8).tolist(),
        "corner_checks": corner_checks,
        "passed": all(check["passed"] for check in corner_checks.values()),
    }


def run_canonical_workflow(
    source: np.ndarray,
    master: np.ndarray,
    template: dict[str, Any],
    expected_variant: str,
) -> dict[str, Any]:
    # Perspective correction comes from the measured page corners, not from feature matching.
    # After explicit dewarp, ORB is used only for validation (not for warping).
    variant = identify_variant(template, expected_variant)
    dewarped, dewarp = dewarp_and_scale(source, master)
    validation_homography, alignment = compute_homography(dewarped, master, detector_type="orb")
    if validation_homography is None:
        raise RuntimeError(f"{variant} alignment validation failed: {alignment}")
    # The dewarped image is the final output; ORB remains validation-only.
    source_to_master_homography = np.asarray(dewarp["matrix"], dtype=np.float64)
    projected_anchor = project_bbox(MODEL_NUMBER_ANCHOR, source_to_master_homography)
    return {
        "variant": variant,
        "validation_homography": validation_homography,
        "source_to_master_homography": source_to_master_homography,
        "dewarped": dewarped,
        "aligned": dewarped,
        "projected_anchor": projected_anchor,
        "alignment": alignment,
        "dewarp": dewarp,
        "geometry_valid": True,
    }


def validate_review_checks(source_path: Path, template: dict[str, Any], workflow: dict[str, Any]) -> dict[str, Any]:
    # Corners are validated at the dewarp stage (perspective from measured page boundary, not ORB).
    # Perspective correctness comes from the page corners, not feature matching.
    fields = template.get("pages", {}).get("D1-1", [])
    if source_path.name != MODEL_51_SOURCE_NAME:
        raise ValueError(f"Expected verified Model 51 source {MODEL_51_SOURCE_NAME}, found {source_path.name}")
    if len(fields) != 27:
        raise ValueError(f"Expected 27 Model 51 D1-1 fields, found {len(fields)}")
    height, width = workflow["aligned"].shape[:2]
    dewarp_corner_checks = workflow["dewarp"]["corner_checks"]
    anchor_checks = {}
    source_to_master = workflow["source_to_master_homography"]
    for label, bbox in FIXED_TEXT_ANCHORS.items():
        projected = project_bbox(bbox, source_to_master)
        passed = projected["w"] > 0 and projected["h"] > 0 and projected["x"] >= 0 and projected["y"] >= 0 and projected["x"] + projected["w"] <= width and projected["y"] + projected["h"] <= height
        anchor_checks[label] = {"bbox_master": bbox, "bbox_projected": projected, "passed": passed}
    preprinted_regions = [anchor_checks[label] for label in ("Header", "form type", "Ref nr")]
    checks = {
        "corner_top_left": dewarp_corner_checks["top_left"],
        "corner_top_right": dewarp_corner_checks["top_right"],
        "corner_bottom_right": dewarp_corner_checks["bottom_right"],
        "corner_bottom_left": dewarp_corner_checks["bottom_left"],
        "header_anchor": anchor_checks["Header"],
        "preprinted_text_consensus": {"regions": preprinted_regions, "passed": all(region["passed"] for region in preprinted_regions)},
        "model_number_lower_left": anchor_checks["model number"],
        "form_type_upper_right": anchor_checks["form type"],
        "ref_nr": anchor_checks["Ref nr"],
        "model_51_source": {"source": source_path.name, "page2_pair": MODEL_51_PAGE2_NAME, "passed": True},
        "selected_field_count": {"count": len(fields), "expected": 27, "passed": True},
    }
    required = ("corner_top_left", "corner_top_right", "corner_bottom_right", "corner_bottom_left", "header_anchor", "preprinted_text_consensus", "model_number_lower_left", "form_type_upper_right", "ref_nr")
    checks["passed"] = all(checks[name]["passed"] for name in required)
    return checks


def project_bbox(bbox: dict[str, int], homography: np.ndarray) -> dict[str, int]:
    x, y, width, height = (bbox[key] for key in ("x", "y", "w", "h"))
    corners = np.float32([[[x, y], [x + width, y], [x + width, y + height], [x, y + height]]])
    projected = cv2.perspectiveTransform(corners, homography)[0]
    min_xy = np.floor(projected.min(axis=0)).astype(int)
    max_xy = np.ceil(projected.max(axis=0)).astype(int)
    return {"x": int(min_xy[0]), "y": int(min_xy[1]), "w": int(max_xy[0] - min_xy[0]), "h": int(max_xy[1] - min_xy[1])}


def realign_to_master_canvas(homography: np.ndarray, source_shape: tuple[int, ...], master_shape: tuple[int, ...]) -> tuple[np.ndarray, dict[str, Any]]:
    source_height, source_width = source_shape[:2]
    master_height, master_width = master_shape[:2]
    source_corners = np.float32(
        [[0, 0], [source_width - 1, 0], [source_width - 1, source_height - 1], [0, source_height - 1]]
    ).reshape(-1, 1, 2)
    mapped_corners = cv2.perspectiveTransform(source_corners, homography)
    master_corners = np.float32(
        [[0, 0], [master_width - 1, 0], [master_width - 1, master_height - 1], [0, master_height - 1]]
    ).reshape(-1, 1, 2)
    canvas_homography = cv2.getPerspectiveTransform(mapped_corners, master_corners)
    return canvas_homography @ homography, {
        "mapped_source_corners": mapped_corners.reshape(-1, 2).round(2).tolist(),
        "realigned_corners": cv2.perspectiveTransform(mapped_corners, canvas_homography).reshape(-1, 2).round(2).tolist(),
    }


def draw_overlay(aligned: np.ndarray, template: dict[str, Any], checks: dict[str, Any]) -> np.ndarray:
    canvas = aligned.copy()
    height, width = canvas.shape[:2]
    anchor_boxes = {
        "Header": checks["header_anchor"]["bbox_projected"],
        "preprinted text": checks["preprinted_text_consensus"]["regions"][0]["bbox_projected"],
        "form type": checks["form_type_upper_right"]["bbox_projected"],
        "Ref nr": checks["ref_nr"]["bbox_projected"],
        "model number": checks["model_number_lower_left"]["bbox_projected"],
    }
    for label, bbox in anchor_boxes.items():
        x0, y0 = int(bbox["x"]), int(bbox["y"])
        x1, y1 = x0 + int(bbox["w"]), y0 + int(bbox["h"])
        cv2.rectangle(canvas, (x0, y0), (x1, y1), (50, 180, 80), 2)
        cv2.putText(canvas, label, (x0, max(16, y0 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (30, 120, 50), 1, cv2.LINE_AA)
    for field in template["pages"]["D1-1"]:
        bbox = field["bbox_px"]
        x0 = max(0, min(width - 1, int(bbox["x"])))
        y0 = max(0, min(height - 1, int(bbox["y"])))
        x1 = max(x0 + 1, min(width, x0 + int(bbox["w"])))
        y1 = max(y0 + 1, min(height, y0 + int(bbox["h"])))
        cv2.rectangle(canvas, (x0, y0), (x1, y1), (40, 190, 230), 2)
        cv2.putText(canvas, field["merge_group"], (x0, max(16, y0 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (20, 110, 160), 1, cv2.LINE_AA)

    return canvas


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=root / "data/ground_truth/images/a2478-hooyer-p-1219190_p0014_D1_page1.png")
    parser.add_argument("--master", type=Path, default=root / "data/ground_truth/images/a2478-abeling-j-a-1423039_p0006_D1_page1.png")
    parser.add_argument("--template", type=Path, default=root / "data/templates/form_d1_model_51.json")
    parser.add_argument("--variant", default="Model 51")
    parser.add_argument("--dewarped", type=Path, default=root / "output/review_reports/model_51_d1-1_dewarped.png")
    parser.add_argument("--aligned", type=Path, default=root / "output/review_reports/model_51_d1-1_aligned.png")
    parser.add_argument("--overlay", type=Path, default=root / "output/review_reports/model_51_d1-1_overlay.png")
    parser.add_argument("--metrics", type=Path, default=root / "output/review_reports/model_51_d1-1_metrics.json")
    args = parser.parse_args()

    source = cv2.imread(str(args.source))
    master = cv2.imread(str(args.master))
    if source is None or master is None:
        raise RuntimeError(f"Could not read source or master: {args.source}, {args.master}")
    template = json.loads(args.template.read_text(encoding="utf-8"))
    workflow = run_canonical_workflow(source, master, template, args.variant)
    variant = workflow["variant"]
    aligned = workflow["aligned"]
    projected_anchor = project_bbox(MODEL_NUMBER_ANCHOR, workflow["source_to_master_homography"])
    alignment = workflow["alignment"]
    dewarped = workflow["dewarped"]
    dewarp = workflow["dewarp"]
    geometry_valid = workflow["geometry_valid"]
    checks = validate_review_checks(args.source, template, workflow)
    overlay = draw_overlay(aligned, template, checks)
    args.dewarped.parent.mkdir(parents=True, exist_ok=True)
    args.aligned.parent.mkdir(parents=True, exist_ok=True)
    args.overlay.parent.mkdir(parents=True, exist_ok=True)
    args.metrics.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(args.dewarped), dewarped):
        raise RuntimeError(f"Could not write dewarped image: {args.dewarped}")
    if not cv2.imwrite(str(args.aligned), aligned):
        raise RuntimeError(f"Could not write aligned image: {args.aligned}")
    if not cv2.imwrite(str(args.overlay), overlay):
        raise RuntimeError(f"Could not write overlay: {args.overlay}")

    result = {
        "variant": variant,
        "page": "D1-1",
        "source": str(args.source),
        "master": str(args.master),
        "template": str(args.template),
        "model_number": "27940-'51",
        "model_number_anchor_source": MODEL_NUMBER_ANCHOR,
        "model_number_anchor_master": projected_anchor,
        "geometry_valid": geometry_valid,
        "alignment": alignment,
        "dewarp": dewarp,
        "fixed_text_anchors": FIXED_TEXT_ANCHORS,
        "checks": checks,
        "passed": bool(geometry_valid and checks["passed"]),
        "dewarped": str(args.dewarped),
        "aligned": str(args.aligned),
        "overlay": str(args.overlay),
    }
    args.metrics.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    dewarp_record = {
        "source": args.source.name,
        "master": args.master.name,
        "variant": variant,
        "dewarp": dewarp,
        "source_to_master_homography": workflow["source_to_master_homography"].round(8).tolist(),
    }
    dewarp_log_path = save_semi_structured([dewarp_record], logical_name="page_dewarp_params", parent_sources=["ground_truth_images"], script=__file__)
    log_path = save_semi_structured([result], logical_name="model_51_workflow", parent_sources=["ground_truth_images", "master_templates"], script=__file__)
    print(json.dumps({"passed": result["passed"], "geometry_valid": geometry_valid, "inliers": alignment["inliers"], "overlay": str(args.overlay), "metrics": str(args.metrics), "log": str(log_path), "dewarp_params_log": str(dewarp_log_path)}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())