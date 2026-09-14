#!/usr/bin/env python3
"""Derive reviewed-field answer boxes from explicit answer annotations."""
from __future__ import annotations

import json
import re
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from prototype_alignment import compute_homography
from data_io import resolve


ANSWER_CLASSES = {"handwritten answer", "typed answer", "signature", "stamp"}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def box_corners(box: dict[str, Any]) -> np.ndarray:
    return np.float32([
        [box["x"], box["y"]],
        [box["x"] + box["w"], box["y"]],
        [box["x"] + box["w"], box["y"] + box["h"]],
        [box["x"], box["y"] + box["h"]],
    ]).reshape(-1, 1, 2)


def transformed_box(box: dict[str, Any], homography: np.ndarray | None) -> dict[str, int] | None:
    if not all(key in box for key in ("x", "y", "w", "h")):
        return None
    corners = box_corners(box)
    if homography is not None:
        corners = cv2.perspectiveTransform(corners, homography)
    points = corners.reshape(-1, 2)
    return {
        "x": int(round(float(points[:, 0].min()))),
        "y": int(round(float(points[:, 1].min()))),
        "w": int(round(float(points[:, 0].max() - points[:, 0].min()))),
        "h": int(round(float(points[:, 1].max() - points[:, 1].min()))),
    }


def center(box: dict[str, int]) -> tuple[float, float]:
    return box["x"] + box["w"] / 2, box["y"] + box["h"] / 2


def distance(left: dict[str, int], right: dict[str, int]) -> float:
    lx, ly = center(left)
    rx, ry = center(right)
    return ((lx - rx) ** 2 + (ly - ry) ** 2) ** 0.5


def median_box(boxes: list[dict[str, int]]) -> dict[str, int]:
    return {key: int(round(statistics.median(box[key] for box in boxes))) for key in ("x", "y", "w", "h")}


def source_path_for_name(source_root: Path, source_name: str) -> Path | None:
    match = re.search(r"(a2478-.+)_page_(\d+)\.png$", source_name)
    if not match:
        return None
    pdf_name, page_number = match.groups()
    path = source_root / pdf_name / f"{pdf_name}_page_{int(page_number):04d}.png"
    return path if path.exists() else None


def pixel_box(row: dict[str, Any], source: np.ndarray) -> dict[str, int] | None:
    if row.get("px"):
        return row["px"]
    raw = row.get("raw_value") or {}
    if not all(key in raw for key in ("x", "y", "width", "height")):
        return None
    height, width = source.shape[:2]
    return {
        "x": int(round(float(raw["x"]) * width / 100)),
        "y": int(round(float(raw["y"]) * height / 100)),
        "w": int(round(float(raw["width"]) * width / 100)),
        "h": int(round(float(raw["height"]) * height / 100)),
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    candidates_path = root / "output/annotation_candidates.jsonl"
    template_path = root / "data/templates/form_d1_canonical.json"
    output_path = root / "output/answer_region_consensus.jsonl"
    ground_truth_dir = root / "data/ground_truth/images"
    source_root = Path(resolve("source_pdf_pages_png"))
    reference_path = ground_truth_dir / "a2478-abeling-j-a-1423039_p0006_D1_page1.png"

    template = json.loads(template_path.read_text(encoding="utf-8"))
    fields = template["pages"].get("D1-1", [])
    reference = cv2.imread(str(reference_path))
    if reference is None:
        raise RuntimeError(f"Could not read reference image: {reference_path}")

    answer_rows: list[dict[str, Any]] = []
    for row in read_jsonl(candidates_path):
        classes = set(row.get("class_names") or [])
        if not classes.intersection(ANSWER_CLASSES):
            continue
        source_name = row.get("source_image") or Path(row.get("image_path") or "").name
        source_path_value = row.get("image_path") or ""
        source_path = Path(source_path_value) if source_path_value else Path("__missing_image__")
        if not source_path.is_file():
            source_path = ground_truth_dir / source_name
        if not source_path.is_file():
            source_path = source_path_for_name(source_root, source_name) or Path("")
        source = cv2.imread(str(source_path))
        if source is None:
            continue
        box = pixel_box(row, source)
        if not box:
            continue
        homography, metrics = compute_homography(source, reference)
        refined_box = transformed_box(box, homography if metrics.get("success") else None)
        if refined_box is None:
            continue
        answer_rows.append({"box": refined_box, "classes": sorted(classes.intersection(ANSWER_CLASSES)), "source_image": source_name})

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for answer in answer_rows:
        field = min(fields, key=lambda item: distance(answer["box"], item["bbox_px"]))
        grouped[field["display_label"]].append(answer)

    records = []
    for field in fields:
        answers = grouped.get(field["display_label"], [])
        boxes = [answer["box"] for answer in answers]
        record = {
            "form_page": "D1-1",
            "display_label": field["display_label"],
            "field_id": field["field_id"],
            "printed_question_bbox": field["bbox_px"],
            "answer_bbox": median_box(boxes) if boxes else None,
            "vote_count": len(boxes),
            "answer_classes": sorted({name for answer in answers for name in answer["classes"]}),
            "source_images": sorted({answer["source_image"] for answer in answers}),
            "suggested_action": "accept" if len(boxes) >= 2 else "review" if boxes else "missing_answer_evidence",
        }
        records.append(record)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"answer_candidates={len(answer_rows)}")
    print(f"fields={len(records)}")
    print(f"fields_with_answer_bbox={sum(record['answer_bbox'] is not None for record in records)}")
    print(f"wrote={output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())