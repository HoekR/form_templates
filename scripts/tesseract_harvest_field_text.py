#!/usr/bin/env python3
"""POC2 Step 1: word-level Tesseract OCR over aligned Model 51 D1-1 scans.

Reuses run_canonical_workflow() from review_model_51_variant.py to align each
scan to master space (bypassing that script's CLI, whose validate_review_checks()
currently asserts an exact 27-field count that is stale relative to the
in-progress Model 51 template edit — an unrelated Step 3 concern, not touched
here). run_canonical_workflow()'s alignment (detect_page_corners + ORB
validation) does not depend on the Hooyer-specific MODEL_NUMBER_ANCHOR constant,
so it generalizes to other confirmed Model 51 scans without modification —
verified 2026-09-16 on all 3 of POC2 Step 0's candidates (de-niet-w, jansen
alongside the original Hooyer baseline; all three report geometry_valid=True).

Output feeds Step 2's fuzzy-match against the reviewed Model 56 vocabulary, and
Step 3's per-field voting, which needs more than one source to be meaningful.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import cv2
import pytesseract

from data_io import save_semi_structured
from review_model_51_variant import run_canonical_workflow

ROOT = Path(__file__).resolve().parents[1]
GT_DIR = ROOT / "data/ground_truth/images"

# POC2 Step 0 (scripts/classify_form_variant.py) confirmed Model 51 candidates.
DEFAULT_SOURCES = [
    GT_DIR / "a2478-hooyer-p-1219190_p0014_D1_page1.png",
    GT_DIR / "a2478-de-niet-w-1476744_p0013_D1_page1.png",
    GT_DIR / "a2478-jansen-j-1428447_p0010_D1_page1.png",
]


def harvest_scan(source_path: Path, master_path: Path, template_path: Path, variant: str) -> list[dict[str, Any]]:
    source = cv2.imread(str(source_path))
    master = cv2.imread(str(master_path))
    if source is None or master is None:
        raise RuntimeError(f"Could not read source or master: {source_path}, {master_path}")
    template = json.loads(template_path.read_text(encoding="utf-8"))
    workflow = run_canonical_workflow(source, master, template, variant)
    aligned = workflow["aligned"]

    data = pytesseract.image_to_data(aligned, config="--psm 11", output_type=pytesseract.Output.DICT)
    records: list[dict[str, Any]] = []
    for i, text in enumerate(data["text"]):
        stripped = text.strip()
        if not stripped:
            continue
        conf = int(float(data["conf"][i])) if data["conf"][i] not in ("-1", -1) else -1
        records.append(
            {
                "source": source_path.name,
                "variant": variant,
                "text": stripped,
                "bbox": {"x": data["left"][i], "y": data["top"][i], "w": data["width"][i], "h": data["height"][i]},
                "confidence": conf,
                "block_num": data["block_num"][i],
                "par_num": data["par_num"][i],
                "line_num": data["line_num"][i],
            }
        )
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, action="append", help="Repeatable. Defaults to all confirmed Model 51 candidates.")
    parser.add_argument("--master", type=Path, default=ROOT / "data/ground_truth/images/a2478-abeling-j-a-1423039_p0006_D1_page1.png")
    parser.add_argument("--template", type=Path, default=ROOT / "data/templates/form_d1_model_51.json")
    parser.add_argument("--variant", default="Model 51")
    args = parser.parse_args()

    sources = args.source or DEFAULT_SOURCES

    all_records: list[dict[str, Any]] = []
    for source in sources:
        records = harvest_scan(source, args.master, args.template, args.variant)
        print(f"Source: {source.name}")
        print(f"Words detected: {len(records)}")
        print("Sample (5):")
        for record in records[:5]:
            print(f"  {record['text']!r} bbox={record['bbox']} conf={record['confidence']}")
        print()
        all_records.extend(records)

    save_semi_structured(
        all_records,
        logical_name="tesseract_field_candidates_raw",
        parent_sources=[str(s) for s in sources] + [str(args.master), str(args.template)],
        description="Word-level Tesseract OCR (text, bbox, confidence) over aligned Model 51 D1-1 scans",
        script=__file__,
    )
    print(f"Wrote {len(all_records)} records across {len(sources)} scans to output/tesseract_field_candidates_raw.jsonl")


if __name__ == "__main__":
    main()
