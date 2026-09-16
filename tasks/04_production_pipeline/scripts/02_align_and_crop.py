#!/usr/bin/env python3
"""POC1 Step 2: align a Model 56 scan and crop the corrected answer regions.

Scope is Model 56 only, matching Step 1. Uses the same reference image and the
same SIFT-based `compute_homography` (not ORB, despite the original PoC
sketch) as `scripts/vote_answer_geometry.py`, because `answer_bbox` values in
`output/answer_region_consensus.jsonl` were computed in that reference's
coordinate space; a different detector would silently shift the crops.
Crops come from `answer_bbox`, never from `printed_question_bbox` (see the
"acquired insights" note in docs/FORM_PROCESSING_PIPELINE_PLAN.md).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import cv2

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.prototype_alignment import compute_homography
DEFAULT_CONSENSUS = REPO_ROOT / "output/answer_region_consensus.jsonl"
DEFAULT_REFERENCE = REPO_ROOT / "data/ground_truth/images/a2478-abeling-j-a-1423039_p0006_D1_page1.png"

MIN_ANSWER_WIDTH = 8
MIN_ANSWER_HEIGHT = 8
CROP_PADDING = 4
USABLE_ACTIONS = {"accept", "review"}


def load_answer_fields(consensus_path: Path) -> list[dict[str, Any]]:
    fields = []
    for line in consensus_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("suggested_action") not in USABLE_ACTIONS:
            continue
        box = record.get("answer_bbox")
        if not box or box["w"] < MIN_ANSWER_WIDTH or box["h"] < MIN_ANSWER_HEIGHT:
            continue
        fields.append(record)
    return fields


def crop_answer(
    warped: Any,
    box: dict[str, int],
    canvas_w: int,
    canvas_h: int,
) -> Any | None:
    x = max(0, box["x"] - CROP_PADDING)
    y = max(0, box["y"] - CROP_PADDING)
    right = min(canvas_w, box["x"] + box["w"] + CROP_PADDING)
    bottom = min(canvas_h, box["y"] + box["h"] + CROP_PADDING)
    if right - x < MIN_ANSWER_WIDTH or bottom - y < MIN_ANSWER_HEIGHT:
        return None
    return warped[y:bottom, x:right]


def process_scan(
    scan_path: Path,
    reference: Any,
    fields: list[dict[str, Any]],
    out_dir: Path,
) -> list[dict[str, Any]]:
    scan = cv2.imread(str(scan_path))
    if scan is None:
        raise FileNotFoundError(scan_path)

    homography, metrics = compute_homography(scan, reference, detector_type="sift")
    records: list[dict[str, Any]] = []
    if not metrics.get("success") or homography is None:
        records.append({
            "source_image": scan_path.name,
            "field_id": None,
            "crop_path": None,
            "alignment_metrics": metrics,
            "status": "alignment_failed",
        })
        return records

    canvas_h, canvas_w = reference.shape[:2]
    warped = cv2.warpPerspective(scan, homography, (canvas_w, canvas_h))
    out_dir.mkdir(parents=True, exist_ok=True)

    for field in fields:
        crop = crop_answer(warped, field["answer_bbox"], canvas_w, canvas_h)
        status = "cropped" if crop is not None else "degenerate_after_padding"
        crop_path = None
        if crop is not None:
            crop_path = out_dir / f"{scan_path.stem}__{field['field_id']}.png"
            cv2.imwrite(str(crop_path), crop)
        records.append({
            "source_image": scan_path.name,
            "field_id": field["field_id"],
            "display_label": field["display_label"],
            "answer_bbox": field["answer_bbox"],
            "crop_path": str(crop_path) if crop_path else None,
            "alignment_metrics": metrics,
            "status": status,
        })
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="+", type=Path, help="Raw, unaligned Model 56 scan paths")
    parser.add_argument("--consensus", type=Path, default=DEFAULT_CONSENSUS)
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--out-dir", type=Path, default=Path("output/poc1_model56_answer_crops"))
    parser.add_argument("--out", type=Path, default=None, help="Manifest JSONL path")
    args = parser.parse_args()

    manifest_path = args.out or args.out_dir / "crops.jsonl"
    reference = cv2.imread(str(args.reference))
    if reference is None:
        raise FileNotFoundError(args.reference)

    fields = load_answer_fields(args.consensus)
    all_records: list[dict[str, Any]] = []
    for image_path in args.images:
        all_records.extend(process_scan(image_path, reference, fields, args.out_dir))

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8") as handle:
        for record in all_records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    cropped = sum(record["status"] == "cropped" for record in all_records)
    print(f"fields_considered={len(fields)}")
    print(f"crops_written={cropped}")
    print(f"wrote={manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
