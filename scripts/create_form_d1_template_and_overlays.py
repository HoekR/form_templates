#!/usr/bin/env python3
"""Create a draft Form D.1 template (front+back) and generate overlay images.

The script:
- selects top-N best-aligned examples from a metrics JSONL (lowest reprojection_error_px)
- creates `data/templates/form_d1.json` with pixel bboxes estimated from the first example
- draws semi-transparent field overlays on the selected aligned images and saves them
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np


def read_metrics(metrics_path: Path) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    with metrics_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            items.append(rec)
    return items


def pick_best(items: List[Dict[str, Any]], n: int = 3) -> List[Dict[str, Any]]:
    filtered = [it for it in items if it.get("aligned_path")]
    filtered.sort(key=lambda r: float(r.get("reprojection_error_px", 1e6)))
    return filtered[:n]


def draft_template_from_image(img_path: Path, template_id: str = "form_d1") -> Dict[str, Any]:
    img = cv2.imread(str(img_path))
    if img is None:
        raise RuntimeError(f"Could not read image {img_path}")
    h, w = img.shape[:2]

    # Visually-estimated pixel bboxes for common form fields (front)
    # These are conservative guesses and should be iterated.
    fields = [
        {"field_id": "header", "label": "Header", "bbox": [int(w*0.05), int(h*0.03), int(w*0.9), int(h*0.12)], "order": 0},
        {"field_id": "name", "label": "Name", "bbox": [int(w*0.06), int(h*0.18), int(w*0.5), int(h*0.07)], "order": 1},
        {"field_id": "date", "label": "Date", "bbox": [int(w*0.62), int(h*0.18), int(w*0.32), int(h*0.07)], "order": 2},
        {"field_id": "id_number", "label": "ID number", "bbox": [int(w*0.06), int(h*0.26), int(w*0.4), int(h*0.07)], "order": 3},
        {"field_id": "address", "label": "Address", "bbox": [int(w*0.06), int(h*0.34), int(w*0.9), int(h*0.12)], "order": 4},
        {"field_id": "amount", "label": "Amount", "bbox": [int(w*0.06), int(h*0.48), int(w*0.4), int(h*0.07)], "order": 5},
        {"field_id": "signature", "label": "Signature", "bbox": [int(w*0.58), int(h*0.7), int(w*0.36), int(h*0.12)], "order": 6},
        {"field_id": "remarks", "label": "Remarks", "bbox": [int(w*0.06), int(h*0.62), int(w*0.9), int(h*0.15)], "order": 7},
    ]

    # Back page: reuse same layout as front for now
    template = {
        "template_id": template_id,
        "pages": [
            {"page_index": 0, "reference_image": str(img_path), "fields": fields},
            {"page_index": 1, "reference_image": str(img_path), "fields": fields},
        ],
    }
    return template


def save_template(template: Dict[str, Any], out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(template, fh, indent=2)


def draw_overlay(img_path: Path, template: Dict[str, Any], out_path: Path):
    img = cv2.imread(str(img_path))
    if img is None:
        return False
    overlay = img.copy()
    h, w = img.shape[:2]
    # Use front page fields (page_index 0)
    page = template.get("pages", [])[0]
    for fld in page.get("fields", []):
        x, y, ww, hh = fld.get("bbox", [0, 0, 0, 0])
        # clamp
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(w, int(x + ww))
        y1 = min(h, int(y + hh))
        color = (0, 192, 255)  # teal-ish
        cv2.rectangle(overlay, (x0, y0), (x1, y1), color, -1)
        # label background
        cv2.rectangle(img, (x0, max(0, y0-18)), (x0+200, y0), (0,0,0), -1)
        cv2.putText(img, fld.get("label", ""), (x0+4, y0-4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255,255,255), 1, cv2.LINE_AA)

    # alpha blend
    alpha = 0.25
    cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0, img)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), img)
    return True


def main() -> int:
    p = argparse.ArgumentParser(description="Create Form D.1 template and generate overlays for top-N aligned examples")
    p.add_argument("metrics", help="Metrics JSONL file (alignment metrics)")
    p.add_argument("--n", type=int, default=3, help="Number of examples to pick")
    p.add_argument("--templates", default="data/templates", help="Templates dir")
    p.add_argument("--out-overlays", default="output/template_overlays", help="Overlay images out dir")
    p.add_argument("--template-id", default="form_d1", help="Template id / filename")
    args = p.parse_args()

    metrics_path = Path(args.metrics)
    items = read_metrics(metrics_path)
    chosen = pick_best(items, n=args.n)
    if not chosen:
        print("No suitable aligned records found in metrics.")
        return 2

    # Use first chosen as reference to draft pixel bboxes
    ref = chosen[0]
    aligned_path = Path(ref.get("aligned_path"))
    if not aligned_path.exists():
        print(f"Reference aligned image not found: {aligned_path}")
        return 2

    template = draft_template_from_image(aligned_path, template_id=args.template_id)
    tpl_path = Path(args.templates) / f"{args.template_id}.json"
    save_template(template, tpl_path)
    print(f"Wrote template: {tpl_path}")

    out_dir = Path(args.out_overlays)
    out_dir.mkdir(parents=True, exist_ok=True)
    done = 0
    for rec in chosen:
        lp = Path(rec.get("aligned_path"))
        if not lp.exists():
            continue
        out_path = out_dir / f"{args.template_id}__overlay__{rec.get('logical_id')}.png"
        ok = draw_overlay(lp, template, out_path)
        if ok:
            done += 1
    print(f"Wrote {done} overlays to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
