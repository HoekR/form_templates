#!/usr/bin/env python3
"""Project reviewed D1 bboxes into master space and consolidate their medians."""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

import cv2
import numpy as np


def parse_bbox(value: str) -> dict[str, int] | None:
    try:
        raw = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(raw, dict) or not all(key in raw for key in ("x", "y", "w", "h")):
        return None
    return {key: int(round(float(raw[key]))) for key in ("x", "y", "w", "h")}


def normalize_source_and_bbox(
    source: np.ndarray,
    bbox: dict[str, int],
    master_shape: tuple[int, ...],
) -> tuple[np.ndarray, dict[str, int], tuple[float, float]]:
    source_height, source_width = source.shape[:2]
    master_height, master_width = master_shape[:2]
    scale_x = master_width / source_width
    scale_y = master_height / source_height
    if scale_x == 1.0 and scale_y == 1.0:
        return source, bbox, (scale_x, scale_y)
    resized = cv2.resize(source, (master_width, master_height), interpolation=cv2.INTER_AREA)
    scaled_bbox = {
        "x": int(round(bbox["x"] * scale_x)),
        "y": int(round(bbox["y"] * scale_y)),
        "w": int(round(bbox["w"] * scale_x)),
        "h": int(round(bbox["h"] * scale_y)),
    }
    return resized, scaled_bbox, (scale_x, scale_y)


def snake_case(value: str, fallback: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")
    normalized = normalized or fallback
    return f"field_{normalized}" if normalized[0].isdigit() else normalized


def bbox_corners(box: dict[str, int]) -> np.ndarray:
    return np.float32(
        [
            [box["x"], box["y"]],
            [box["x"] + box["w"], box["y"]],
            [box["x"] + box["w"], box["y"] + box["h"]],
            [box["x"], box["y"] + box["h"]],
        ]
    ).reshape(-1, 1, 2)


def project_bbox(box: dict[str, int], homography: np.ndarray) -> dict[str, int]:
    points = cv2.perspectiveTransform(bbox_corners(box), homography).reshape(-1, 2)
    return {
        "x": int(round(float(points[:, 0].min()))),
        "y": int(round(float(points[:, 1].min()))),
        "w": int(round(float(points[:, 0].max() - points[:, 0].min()))),
        "h": int(round(float(points[:, 1].max() - points[:, 1].min()))),
    }


def median_bbox(boxes: list[dict[str, int]]) -> dict[str, int]:
    return {key: int(round(statistics.median(box[key] for box in boxes))) for key in ("x", "y", "w", "h")}


def bbox_spread(boxes: list[dict[str, int]]) -> dict[str, dict[str, float]]:
    return {
        key: {
            "min": min(float(box[key]) for box in boxes),
            "max": max(float(box[key]) for box in boxes),
            "pstdev": round(statistics.pstdev(float(box[key]) for box in boxes), 2),
        }
        for key in ("x", "y", "w", "h")
    }


def draw_overlay(master: np.ndarray, fields: list[dict[str, Any]], output_path: Path) -> None:
    overlay = master.copy()
    for field in fields:
        box = field["bbox_px"]
        top_left = (box["x"], box["y"])
        bottom_right = (box["x"] + box["w"], box["y"] + box["h"])
        cv2.rectangle(overlay, top_left, bottom_right, (0, 0, 255), 2)
        cv2.putText(
            overlay,
            field["merge_group"].rsplit("_", 1)[-1],
            (box["x"], max(15, box["y"] - 4)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (0, 0, 255),
            1,
            cv2.LINE_AA,
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(output_path), overlay):
        raise RuntimeError(f"Could not write overlay: {output_path}")


def compute_orb_homography(source: np.ndarray, master: np.ndarray) -> tuple[np.ndarray | None, dict[str, Any]]:
    source_gray = cv2.cvtColor(source, cv2.COLOR_BGR2GRAY)
    master_gray = cv2.cvtColor(master, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    source_gray = clahe.apply(source_gray)
    master_gray = clahe.apply(master_gray)
    detector = cv2.ORB_create(nfeatures=8000)
    source_keypoints, source_descriptors = detector.detectAndCompute(source_gray, None)
    master_keypoints, master_descriptors = detector.detectAndCompute(master_gray, None)
    metrics = {
        "detector": "orb",
        "source_keypoints": len(source_keypoints or []),
        "master_keypoints": len(master_keypoints or []),
        "good_matches": 0,
        "inliers": 0,
        "success": False,
    }
    if source_descriptors is None or master_descriptors is None:
        return None, metrics
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    matches = matcher.knnMatch(source_descriptors, master_descriptors, k=2)
    good = [first for first, second in matches if first.distance < 0.8 * second.distance]
    metrics["good_matches"] = len(good)
    if len(good) < 6:
        return None, metrics
    source_points = np.float32([source_keypoints[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    master_points = np.float32([master_keypoints[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    homography, mask = cv2.findHomography(source_points, master_points, cv2.RANSAC, 4.0)
    if homography is not None and mask is not None:
        metrics["inliers"] = int(mask.sum())
        metrics["success"] = metrics["inliers"] >= 6
    if metrics["success"]:
        return homography, metrics

    sift = cv2.SIFT_create(nfeatures=8000, contrastThreshold=0.02, edgeThreshold=12)
    source_keypoints, source_descriptors = sift.detectAndCompute(source_gray, None)
    master_keypoints, master_descriptors = sift.detectAndCompute(master_gray, None)
    if source_descriptors is None or master_descriptors is None:
        return None, metrics
    matcher = cv2.FlannBasedMatcher(dict(algorithm=1, trees=5), dict(checks=50))
    matches = matcher.knnMatch(source_descriptors, master_descriptors, k=2)
    good = [first for first, second in matches if first.distance < 0.75 * second.distance]
    if len(good) < 6:
        return None, metrics
    source_points = np.float32([source_keypoints[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    master_points = np.float32([master_keypoints[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    homography, mask = cv2.findHomography(source_points, master_points, cv2.RANSAC, 4.0)
    if homography is None or mask is None:
        return None, metrics
    metrics["detector"] = "sift_fallback"
    metrics["good_matches"] = len(good)
    metrics["inliers"] = int(mask.sum())
    metrics["success"] = metrics["inliers"] >= 6
    return (homography if metrics["success"] else None), metrics


def valid_homography(homography: np.ndarray, source_shape: tuple[int, ...], master_shape: tuple[int, ...]) -> bool:
    source_height, source_width = source_shape[:2]
    master_height, master_width = master_shape[:2]
    corners = np.float32(
        [[0, 0], [source_width - 1, 0], [source_width - 1, source_height - 1], [0, source_height - 1]]
    ).reshape(-1, 1, 2)
    try:
        mapped = cv2.perspectiveTransform(corners, homography).reshape(-1, 2)
    except cv2.error:
        return False
    if not np.isfinite(mapped).all():
        return False
    margin = 0.2
    if (
        mapped[:, 0].min() < -margin * master_width
        or mapped[:, 0].max() > (1 + margin) * master_width
        or mapped[:, 1].min() < -margin * master_height
        or mapped[:, 1].max() > (1 + margin) * master_height
    ):
        return False
    mapped_width = mapped[:, 0].max() - mapped[:, 0].min()
    mapped_height = mapped[:, 1].max() - mapped[:, 1].min()
    width_ratio = mapped_width / master_width
    height_ratio = mapped_height / master_height
    return bool(0.6 <= width_ratio <= 1.6 and 0.6 <= height_ratio <= 1.6)


def valid_projected_bbox(box: dict[str, int], master_shape: tuple[int, ...]) -> bool:
    height, width = master_shape[:2]
    margin = 0.2
    return (
        box["w"] > 0
        and box["h"] > 0
        and box["x"] >= -margin * width
        and box["y"] >= -margin * height
        and box["x"] + box["w"] <= (1 + margin) * width
        and box["y"] + box["h"] <= (1 + margin) * height
    )


def realign_to_master_canvas(
    homography: np.ndarray,
    source_shape: tuple[int, ...],
    master_shape: tuple[int, ...],
) -> tuple[np.ndarray, dict[str, Any]]:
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
        "realigned_corners": cv2.perspectiveTransform(mapped_corners, canvas_homography)
        .reshape(-1, 2)
        .round(2)
        .tolist(),
    }


def resolve_source(source_name: str, source_dir: Path) -> Path:
    path = source_dir / source_name
    if not path.is_file():
        raise FileNotFoundError(f"Source image not found: {path}")
    return path


def project_single_scan(
    source_path: Path,
    master_path: Path,
    template_path: Path,
    aligned_path: Path,
    overlay_path: Path,
    metrics_path: Path,
) -> dict[str, Any]:
    source = cv2.imread(str(source_path))
    master = cv2.imread(str(master_path))
    if source is None:
        raise RuntimeError(f"Could not read source image: {source_path}")
    if master is None:
        raise RuntimeError(f"Could not read master reference: {master_path}")
    normalized_source, _, scale = normalize_source_and_bbox(
        source,
        {"x": 0, "y": 0, "w": source.shape[1], "h": source.shape[0]},
        master.shape,
    )
    homography, alignment = compute_orb_homography(normalized_source, master)
    if homography is None:
        raise RuntimeError(f"Could not align {source_path.name}: {alignment}")
    initial_geometry_valid = valid_homography(homography, normalized_source.shape, master.shape)
    homography, realignment = realign_to_master_canvas(homography, normalized_source.shape, master.shape)
    geometry_valid = valid_homography(homography, normalized_source.shape, master.shape)
    aligned = cv2.warpPerspective(normalized_source, homography, (master.shape[1], master.shape[0]))
    template = json.loads(template_path.read_text(encoding="utf-8"))
    fields = template["pages"]["D1-1"]
    aligned_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(aligned_path), aligned):
        raise RuntimeError(f"Could not write aligned scan: {aligned_path}")
    draw_overlay(aligned, fields, overlay_path)
    result = {
        "source_image": str(source_path),
        "master_reference": str(master_path),
        "template": str(template_path),
        "scale": {"x": scale[0], "y": scale[1]},
        "alignment": alignment,
        "initial_geometry_valid": initial_geometry_valid,
        "realignment": realignment,
        "geometry_valid": geometry_valid,
        "fields_drawn": len(fields),
        "aligned": str(aligned_path),
        "overlay": str(overlay_path),
    }
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def build_template(
    review_csv: Path,
    source_dir: Path,
    master_path: Path,
    output_path: Path,
) -> dict[str, Any]:
    master = cv2.imread(str(master_path))
    if master is None:
        raise RuntimeError(f"Could not read master reference: {master_path}")

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    homographies: dict[str, tuple[np.ndarray | None, dict[str, Any], tuple[float, float]]] = {}
    with review_csv.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            page = row.get("form_page", "").strip()
            if page != "D1-1":
                continue
            merge_group = row.get("merge_group", "").strip()
            label = row.get("derived_label", "").strip()
            bbox = parse_bbox(row.get("bbox_px", ""))
            if not page or not merge_group or bbox is None:
                continue
            source_name = row.get("source_image", "").strip()
            if not re.search(r"_D1_page1\.png$", source_name):
                continue
            if source_name not in homographies:
                source = cv2.imread(str(resolve_source(source_name, source_dir)))
                if source is None:
                    raise RuntimeError(f"Could not read source image: {source_name}")
                normalized, _, scale = normalize_source_and_bbox(source, bbox, master.shape)
                homographies[source_name] = (*compute_orb_homography(normalized, master), scale)
            homography, metrics, scale = homographies[source_name]
            if homography is None:
                raise RuntimeError(f"ORB homography failed for {source_name}: {metrics}")
            source = cv2.imread(str(resolve_source(source_name, source_dir)))
            if source is None:
                raise RuntimeError(f"Could not read source image: {source_name}")
            _, normalized_bbox, _ = normalize_source_and_bbox(source, bbox, master.shape)
            projected = project_bbox(normalized_bbox, homography)
            if not valid_projected_bbox(projected, master.shape):
                print(f"skipping invalid projected bbox: {source_name} {merge_group} {projected}")
                continue
            grouped[(page, merge_group)].append(
                {
                    "bbox": projected,
                    "label": label,
                    "source": source_name,
                    "metrics": metrics,
                    "scale": scale,
                }
            )

    pages: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for (page, merge_group), records in grouped.items():
        labels = [record["label"] for record in records if record["label"]]
        if not labels:
            continue
        label = labels[0]
        pages[page].append(
            {
                "field_id": f"{snake_case(label, merge_group.lower())}_{merge_group.lower()}",
                "derived_label": label,
                "merge_group": merge_group,
                "bbox_px": median_bbox([record["bbox"] for record in records]),
                "sample_count": len(records),
                "source_images": sorted({record["source"] for record in records}),
                "bbox_spread": bbox_spread([record["bbox"] for record in records]),
                "alignment": {
                    "detector": ",".join(sorted({record["metrics"]["detector"] for record in records})),
                    "successful_scans": len({record["source"] for record in records}),
                    "min_inliers": min(record["metrics"]["inliers"] for record in records),
                    "min_good_matches": min(record["metrics"]["good_matches"] for record in records),
                },
            }
        )
    for fields in pages.values():
        fields.sort(key=lambda field: (field["bbox_px"]["y"], field["bbox_px"]["x"]))
        for order, field in enumerate(fields, start=1):
            field["order"] = order

    result = {
        "template_id": "form_d1",
        "version": "1.0_step1_projected_median",
        "master_reference": str(master_path),
        "pages": dict(sorted(pages.items())),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main() -> int:
    root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser()
    parser.add_argument("--review-csv", type=Path, default=root / "output/review_reports/printed_prompt_review_with_scored_merge_proposals.csv")
    parser.add_argument("--source-dir", type=Path, default=root / "data/ground_truth/images")
    parser.add_argument("--master-ref", type=Path, default=root / "data/ground_truth/images/a2478-abeling-j-a-1423039_p0006_D1_page1.png")
    parser.add_argument("--output", type=Path, default=root / "data/templates/form_d1.json")
    parser.add_argument("--overlay", type=Path)
    parser.add_argument("--project-source", type=Path)
    parser.add_argument("--project-aligned", type=Path)
    parser.add_argument("--project-overlay", type=Path)
    parser.add_argument("--project-metrics", type=Path)
    args = parser.parse_args()
    if args.project_source:
        project_aligned = args.project_aligned or root / "output/review_reports/projected_scan_aligned.png"
        project_overlay = args.project_overlay or root / "output/review_reports/projected_scan_overlay.png"
        project_metrics = args.project_metrics or root / "output/review_reports/projected_scan_metrics.json"
        result = project_single_scan(
            args.project_source,
            args.master_ref,
            args.output,
            project_aligned,
            project_overlay,
            project_metrics,
        )
        print(json.dumps(result, indent=2))
        return 0
    result = build_template(args.review_csv, args.source_dir, args.master_ref, args.output)
    if args.overlay:
        master = cv2.imread(str(args.master_ref))
        if master is None:
            raise RuntimeError(f"Could not read master reference: {args.master_ref}")
        draw_overlay(master, [field for fields in result["pages"].values() for field in fields], args.overlay)
    for page, fields in result["pages"].items():
        print(f"{page}: {len(fields)} fields")
        for field in fields:
            spread = field["bbox_spread"]
            print(
                f"{field['merge_group']}\t{field['field_id']}\t"
                f"{json.dumps(field['bbox_px'], sort_keys=True)}\t"
                f"spread_x={spread['x']['pstdev']:.2f}\tspread_y={spread['y']['pstdev']:.2f}"
            )
    print(f"wrote={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())