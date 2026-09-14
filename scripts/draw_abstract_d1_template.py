#!/usr/bin/env python3
"""Render the reviewed D1-1 geometry on a blank normalized form canvas."""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

import cv2


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def structural_boxes(candidates: list[dict], width: int, height: int) -> list[tuple[str, dict[str, int]]]:
    names = {"Header", "form type", "Ref nr", "model number"}
    grouped: dict[str, list[dict[str, int]]] = {name: [] for name in names}
    for candidate in candidates:
        labels = set(candidate.get("class_names") or [])
        raw = candidate.get("raw_value") or {}
        label = next(iter(labels & names), None)
        if label is None or not all(key in raw for key in ("x", "y", "width", "height")):
            continue
        grouped[label].append({
            "x": int(round(float(raw["x"]) * width / 100)),
            "y": int(round(float(raw["y"]) * height / 100)),
            "w": int(round(float(raw["width"]) * width / 100)),
            "h": int(round(float(raw["height"]) * height / 100)),
        })
    return [
        (label, {key: int(round(statistics.median(box[key] for box in boxes))) for key in ("x", "y", "w", "h")})
        for label, boxes in grouped.items()
        if boxes
    ]


def printed_question_boxes(records: list[dict], width: int, height: int) -> list[dict[str, int]]:
    boxes = []
    for record in records:
        if record.get("template_id") != "D1_page1":
            continue
        box = record.get("canonical_bbox_px")
        if box and all(key in box for key in ("x", "y", "w", "h")):
            boxes.append({key: int(round(float(box[key]))) for key in ("x", "y", "w", "h")})
    return boxes


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, default=root / "data/templates/form_d1_canonical.json")
    parser.add_argument("--reference", type=Path, default=root / "data/ground_truth/images/a2478-abeling-j-a-1423039_p0006_D1_page1.png")
    parser.add_argument("--out", type=Path, default=root / "output/review_reports/abstract_d1-1_geometry.png")
    parser.add_argument("--candidates", type=Path, default=root / "output/annotation_candidates.jsonl")
    parser.add_argument("--printed-consensus", type=Path, default=root / "output/printed_prompt_consensus_by_template.jsonl")
    args = parser.parse_args()

    reference = cv2.imread(str(args.reference))
    if reference is None:
        raise RuntimeError(f"Could not read reference image: {args.reference}")
    height, width = reference.shape[:2]
    canvas = reference.copy()
    fields = json.loads(args.template.read_text(encoding="utf-8"))["pages"]["D1-1"]
    structural = structural_boxes(load_jsonl(args.candidates), width, height)

    for label, bbox in structural:
        x0, y0 = max(0, bbox["x"]), max(0, bbox["y"])
        x1, y1 = min(width, x0 + bbox["w"]), min(height, y0 + bbox["h"])
        cv2.rectangle(canvas, (x0, y0), (x1, y1), (190, 80, 190), 2)
        cv2.putText(canvas, label, (x0 + 4, max(18, y0 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (130, 40, 130), 1, cv2.LINE_AA)

    for field in fields:
        bbox = field.get("bbox_px") or {}
        if not all(key in bbox for key in ("x", "y", "w", "h")):
            continue
        x0 = max(0, min(width - 1, int(bbox["x"])))
        y0 = max(0, min(height - 1, int(bbox["y"])))
        x1 = max(x0 + 1, min(width, x0 + int(bbox["w"])))
        y1 = max(y0 + 1, min(height, y0 + int(bbox["h"])))
        cv2.rectangle(canvas, (x0, y0), (x1, y1), (210, 190, 80), 2)
        number = field.get("display_label", "?")
        cv2.rectangle(canvas, (x0, max(0, y0 - 22)), (x0 + 38, y0), (45, 45, 45), -1)
        cv2.putText(canvas, str(number), (x0 + 5, max(16, y0 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1, cv2.LINE_AA)

    cv2.putText(canvas, "D1-1 reviewed field geometry", (24, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (40, 40, 40), 2, cv2.LINE_AA)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(args.out), canvas):
        raise RuntimeError(f"Could not write abstract template: {args.out}")
    print(f"fields={len(fields)}")
    print(f"structural_regions={len(structural)}")
    print(f"canvas={width}x{height}")
    print(f"wrote={args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())