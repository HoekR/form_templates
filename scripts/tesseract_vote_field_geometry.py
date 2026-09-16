#!/usr/bin/env python3
"""POC2 Step 3: vote Step 2's accepted OCR-to-field matches into per-field consensus
printed_question_bbox geometry for Model 51.

Reuses scripts/vote_answer_geometry.py's conventions: the same MIN_WIDTH/MIN_HEIGHT
degenerate-box filter, and a median-box consensus per field. Unlike that voter, no
homography projection is needed here — Step 1 already OCR'd the aligned (master-space)
image, so every candidate box is already in the same coordinate frame. Every field in
the canonical Model 56 template is listed, including ones with zero Model 51 candidates,
matching the Step 5 consensus output's shape.

This produces candidate geometry only, for Step 3 (master_template_builder.md) human
review — it does not write to data/templates/form_d1_model_51.json.
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from data_io import load, save_semi_structured

ROOT = Path(__file__).resolve().parents[1]
MIN_WIDTH = 8
MIN_HEIGHT = 8


def median_box(boxes: list[dict[str, int]]) -> dict[str, int]:
    return {key: int(round(statistics.median(box[key] for box in boxes))) for key in ("x", "y", "w", "h")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, default=ROOT / "data/templates/form_d1_canonical.json")
    args = parser.parse_args()

    matches = load("tesseract_field_matches")
    template = json.loads(args.template.read_text(encoding="utf-8"))
    fields = template["pages"]["D1-1"]

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    degenerate_count = 0
    for match in matches:
        if not match["accepted"]:
            continue
        box = match["bbox"]
        if box["w"] < MIN_WIDTH or box["h"] < MIN_HEIGHT:
            degenerate_count += 1
            continue
        grouped[match["merge_group"]].append(match)

    records = []
    for field in fields:
        candidates = grouped.get(field["merge_group"], [])
        boxes = [c["bbox"] for c in candidates]
        record = {
            "form_page": "D1-1",
            "variant": "Model 51",
            "field_id": field["field_id"],
            "merge_group": field["merge_group"],
            "model_56_bbox_px": field["bbox_px"],
            "model_51_printed_question_bbox": median_box(boxes) if boxes else None,
            "vote_count": len(boxes),
            "source_scans": sorted({c["source"] for c in candidates}),
            "mean_match_score": round(statistics.mean(c["score"] for c in candidates), 1) if candidates else None,
            "suggested_action": "accept" if len(boxes) >= 2 else "review" if boxes else "no_candidate",
        }
        records.append(record)

    accept_count = sum(1 for r in records if r["suggested_action"] == "accept")
    review_count = sum(1 for r in records if r["suggested_action"] == "review")
    no_candidate_count = sum(1 for r in records if r["suggested_action"] == "no_candidate")

    print(f"Fields: {len(records)}  |  degenerate candidates rejected: {degenerate_count}\n")
    for r in records:
        box_str = f"x={r['model_51_printed_question_bbox']['x']} y={r['model_51_printed_question_bbox']['y']} w={r['model_51_printed_question_bbox']['w']} h={r['model_51_printed_question_bbox']['h']}" if r["model_51_printed_question_bbox"] else "—"
        print(f"  [{r['suggested_action']:12s}] votes={r['vote_count']}  {r['merge_group']:16s}  {box_str}  ({r['field_id'][:50]})")

    print(f"\naccept={accept_count}  review={review_count}  no_candidate={no_candidate_count}")

    save_semi_structured(
        records,
        logical_name="tesseract_field_geometry_consensus",
        parent_sources=["tesseract_field_matches", str(args.template)],
        description="Per-field median printed_question_bbox voted from accepted OCR-to-field matches for Model 51",
        script=__file__,
    )
    print(f"\nWrote {len(records)} records to output/tesseract_field_geometry_consensus.jsonl")


if __name__ == "__main__":
    main()
