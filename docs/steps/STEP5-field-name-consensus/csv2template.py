#!/usr/bin/env python3
"""Convert reviewed printed-prompt CSV rows into a canonical template."""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any


def parse_bbox(value: str) -> dict[str, int] | None:
    try:
        raw = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(raw, dict):
        return None
    keys = ("x", "y", "w", "h")
    if not all(key in raw for key in keys):
        return None
    return {key: int(round(float(raw[key]))) for key in keys}


def median_bbox(rows: list[dict[str, str]]) -> dict[str, int] | None:
    boxes = [parse_bbox(row.get("bbox_px", "")) for row in rows]
    boxes = [box for box in boxes if box is not None]
    if not boxes:
        return None
    return {key: int(round(statistics.median(box[key] for box in boxes))) for key in ("x", "y", "w", "h")}


def unique_flags(rows: list[dict[str, str]]) -> list[str]:
    flags: set[str] = set()
    for row in rows:
        flags.update(flag.strip() for flag in row.get("flags", "").split(",") if flag.strip())
    return sorted(flags)


def choose_label(rows: list[dict[str, str]], merge_id: str) -> str:
    labels = [row.get("derived_label", "").strip() for row in rows]
    labels = [label for label in labels if label]
    if labels:
        return labels[0]
    slugs = [row.get("field_slug", "").strip() for row in rows]
    slugs = [slug for slug in slugs if slug]
    return max(slugs, key=len) if slugs else f"field_{merge_id}"


def convert(
    review_csv_path: Path,
    output_json_path: Path,
    min_score: float = 0.0,
    include_unreviewed: bool = False,
) -> dict[str, Any]:
    with review_csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    valid_rows = []
    for row in rows:
        merge_id = row.get("merge_group", "").strip()
        label = row.get("derived_label", "").strip()
        if not merge_id or (not include_unreviewed and not label):
            continue
        try:
            score = float(row.get("merge_score", "0") or 0)
        except ValueError:
            score = 0.0
        # Keep manually labeled rows even when their score is zero.
        if include_unreviewed and score < min_score:
            continue
        if label or include_unreviewed:
            valid_rows.append(row)

    by_page_group: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in valid_rows:
        by_page_group[(row.get("form_page", "").strip(), row["merge_group"])].append(row)

    pages: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for (page_id, merge_id), group in by_page_group.items():
        positions = [float(row.get("position_order", 0) or 0) for row in group]
        scores = [float(row.get("merge_score", 0) or 0) for row in group]
        ious = [float(row.get("bbox_iou", 0) or 0) for row in group]
        field = {
            "field_id": choose_label(group, merge_id),
            "label": choose_label(group, merge_id),
            "bbox_px": median_bbox(group),
            "merge_group": merge_id,
            "position_order": round(statistics.median(positions), 1) if positions else None,
            "confidence_metrics": {
                "sample_count": len(group),
                "mean_merge_score": round(statistics.mean(scores), 4) if scores else 0.0,
                "mean_iou": round(statistics.mean(ious), 4) if ious else 0.0,
                "flags": unique_flags(group),
            },
        }
        pages[page_id].append(field)

    for fields in pages.values():
        fields.sort(key=lambda field: (field["position_order"] is None, field["position_order"] or 0))
        for display_number, field in enumerate(fields, start=1):
            field["display_label"] = str(display_number)

    result = {
        "template_id": "form_d1_canonical",
        "version": "1.0_step5_reviewed",
        "pages": dict(sorted(pages.items())),
    }
    output_json_path.parent.mkdir(parents=True, exist_ok=True)
    with output_json_path.open("w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print(f"Wrote canonical template to {output_json_path}")
    for page, fields in result["pages"].items():
        print(f"{page}: {len(fields)} fields")
    return result


def main() -> int:
    root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser()
    parser.add_argument("review_csv", type=Path, default=root / "output/review_reports/printed_prompt_review_with_scored_merge_proposals.csv", nargs="?")
    parser.add_argument("output_json", type=Path, default=root / "data/templates/form_d1_canonical.json", nargs="?")
    parser.add_argument(
        "--include-unreviewed",
        action="store_true",
        help="Include unlabeled proposal groups, subject to --min-score.",
    )
    parser.add_argument("--min-score", type=float, default=0.0)
    args = parser.parse_args()
    convert(
        args.review_csv,
        args.output_json,
        min_score=args.min_score,
        include_unreviewed=args.include_unreviewed,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
