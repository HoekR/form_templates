#!/usr/bin/env python3
"""POC2 Step 4: overlay the Step 3 Tesseract consensus against the existing Model 51
baseline in data/templates/form_d1_model_51.json, and flag disagreement fields.

That baseline is not a simple "inherited from Model 56" placeholder — 27/28 fields
already carry per-field voted geometry sourced from 23 scans. Cross-checking those
23 source filenames against POC2 Step 0's footer-OCR classification
(output/form_variant_classification.jsonl) found 8 of them are confirmed Model 56
scans (explicit "Model 56" footer text), not Model 51 — so a chunk of that baseline's
own voting pool is wrong-variant. This script flags that per field alongside the
geometric disagreement, so a reviewer can distinguish "my 3-scan consensus disagrees
with a clean baseline" from "disagrees with a contaminated one" — it does not decide
which source is right, and does not write to data/templates/form_d1_model_51.json.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import cv2

from data_io import load, save_semi_structured

ROOT = Path(__file__).resolve().parents[1]

# Confirmed via POC2 Step 0 (output/form_variant_classification.jsonl): explicit
# "Model 56" footer text, i.e. definitely not Model 51, despite being used as a
# Model 51 voting source in the existing baseline template.
CONFIRMED_MODEL_56_CONTAMINANTS = {
    "a2478-de-groot-l-1408210_p0052_D1_page1.png",
    "a2478-de-kroon-f-1431594_p0006_D1_page1.png",
    "a2478-docen-j-c-b-1234389_p0012_D1_page1.png",
    "a2478-docen-j-c-b-1234389_p0014_D1_page1.png",
    "a2478-gosen-j-t-1456338_p0008_D1_page1.png",
    "a2478-hanen-j-t-1234700_p0004_D1_page1.png",
    "a2478-heemskerk-c-1430121_p0004_D1_page1.png",
    "a2478-huis-h-1420935_p0032_D1_page1.png",
}


def bbox_center(box: dict[str, int]) -> tuple[float, float]:
    return box["x"] + box["w"] / 2, box["y"] + box["h"] / 2


def bbox_distance(a: dict[str, int], b: dict[str, int]) -> float:
    ax, ay = bbox_center(a)
    bx, by = bbox_center(b)
    return math.hypot(ax - bx, ay - by)


def bbox_iou(a: dict[str, int], b: dict[str, int]) -> float:
    ax0, ay0, ax1, ay1 = a["x"], a["y"], a["x"] + a["w"], a["y"] + a["h"]
    bx0, by0, bx1, by1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    intersection = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    union = a["w"] * a["h"] + b["w"] * b["h"] - intersection
    return intersection / union if union > 0 else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=ROOT / "data/templates/form_d1_model_51.json")
    parser.add_argument("--master", type=Path, default=ROOT / "data/ground_truth/images/a2478-abeling-j-a-1423039_p0006_D1_page1.png")
    parser.add_argument("--overlay-out", type=Path, default=ROOT / "output/review_reports/poc2_tesseract_vs_baseline_overlay.png")
    args = parser.parse_args()

    consensus = load("tesseract_field_geometry_consensus")
    baseline_template = json.loads(args.baseline.read_text(encoding="utf-8"))
    baseline_by_group = {f["merge_group"]: f for f in baseline_template["pages"]["D1-1"] if f.get("merge_group")}

    records = []
    for field in consensus:
        merge_group = field["merge_group"]
        baseline_field = baseline_by_group.get(merge_group)
        tesseract_box = field["model_51_printed_question_bbox"]

        record = {
            "merge_group": merge_group,
            "field_id": field["field_id"],
            "tesseract_vote_count": field["vote_count"],
            "tesseract_box": tesseract_box,
            "baseline_box": None,
            "baseline_source_count": 0,
            "baseline_contaminated_count": 0,
            "baseline_contaminated_sources": [],
            "distance_px": None,
            "iou": None,
        }
        if baseline_field is not None:
            baseline_box = baseline_field["bbox_px"]
            baseline_sources = baseline_field.get("source_images", [])
            contaminated = sorted(set(baseline_sources) & CONFIRMED_MODEL_56_CONTAMINANTS)
            record.update(
                {
                    "baseline_box": baseline_box,
                    "baseline_source_count": len(baseline_sources),
                    "baseline_contaminated_count": len(contaminated),
                    "baseline_contaminated_sources": contaminated,
                }
            )
            if tesseract_box is not None:
                record["distance_px"] = round(bbox_distance(tesseract_box, baseline_box), 1)
                record["iou"] = round(bbox_iou(tesseract_box, baseline_box), 3)
        records.append(record)

    comparable = [r for r in records if r["distance_px"] is not None]
    comparable.sort(key=lambda r: -r["distance_px"])

    print(f"Fields with both a Tesseract vote and a baseline box: {len(comparable)}/{len(records)}\n")
    print("Disagreement, worst first (distance_px, IoU, contaminated/total baseline sources):")
    for r in comparable:
        flag = f"CONTAMINATED {r['baseline_contaminated_count']}/{r['baseline_source_count']}" if r["baseline_contaminated_count"] else f"clean {r['baseline_source_count']}"
        print(f"  {r['distance_px']:7.1f}px  IoU={r['iou']:.3f}  [{flag:20s}]  {r['merge_group']:16s}  {r['field_id'][:45]}")

    no_baseline = [r for r in records if r["baseline_box"] is None]
    no_tesseract = [r for r in records if r["baseline_box"] is not None and r["tesseract_box"] is None]
    print(f"\nNo baseline box to compare against: {len(no_baseline)}")
    print(f"No Tesseract vote to compare against: {len(no_tesseract)}")

    # Overlay: baseline in red, Tesseract consensus in green, drawn on the master canvas.
    master = cv2.imread(str(args.master))
    if master is not None:
        canvas = master.copy()
        for r in records:
            if r["baseline_box"]:
                b = r["baseline_box"]
                cv2.rectangle(canvas, (b["x"], b["y"]), (b["x"] + b["w"], b["y"] + b["h"]), (40, 40, 220), 2)
            if r["tesseract_box"]:
                t = r["tesseract_box"]
                cv2.rectangle(canvas, (t["x"], t["y"]), (t["x"] + t["w"], t["y"] + t["h"]), (60, 200, 60), 2)
        cv2.putText(canvas, "red=existing baseline  green=Tesseract consensus (POC2)", (20, 1740), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
        args.overlay_out.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(args.overlay_out), canvas)
        print(f"\nWrote overlay image: {args.overlay_out}")

    save_semi_structured(
        records,
        logical_name="tesseract_baseline_comparison",
        parent_sources=["tesseract_field_geometry_consensus", str(args.baseline), "form_variant_classification"],
        description="Per-field distance between the Step 3 Tesseract consensus and the existing Model 51 baseline, flagged for baseline source contamination",
        script=__file__,
    )
    print(f"Wrote {len(records)} records to output/tesseract_baseline_comparison.jsonl")


if __name__ == "__main__":
    main()
