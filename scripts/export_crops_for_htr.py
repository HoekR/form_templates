#!/usr/bin/env python3
"""Export HTR crops using hybrid template/full-page fallback.

Writes crops to `output/crops_for_htr/` and metadata JSONL `crops.jsonl`.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np


def load_templates(templates_dir: Path) -> List[Dict[str, Any]]:
    templates: List[Dict[str, Any]] = []
    if not templates_dir.exists():
        return templates
    for p in templates_dir.glob("*.json"):
        try:
            with p.open("r", encoding="utf-8") as fh:
                templates.append(json.load(fh))
        except Exception:
            continue
    return templates


def bbox_valid(bbox: List[int], min_area: int = 500, ar_min: float = 0.2, ar_max: float = 5.0) -> bool:
    if not bbox or len(bbox) != 4:
        return False
    x, y, w, h = bbox
    if w <= 0 or h <= 0:
        return False
    area = w * h
    if area < min_area:
        return False
    ar = float(w) / float(h)
    if ar < ar_min or ar > ar_max:
        return False
    return True


def find_template_for_record(templates: List[Dict[str, Any]], rec: Dict[str, Any]):
    # Prefer matching by page_index; if template_id available, match by that
    pid = int(rec.get("page_index") or 1)
    master_name = rec.get("master_template") or ""
    master_stem = Path(master_name).stem

    # First try exact template_id match and the matching page inside it
    for t in templates:
        if t.get("template_id") and t.get("template_id") == master_stem:
            pages = t.get("pages", []) or []
            for p in pages:
                # Template pages may be 0-based while records use 1-based page_index
                try:
                    p_idx = int(p.get("page_index", 0))
                except Exception:
                    p_idx = 0
                if p_idx + 1 == pid:
                    # return a page-scoped template dict with fields at top-level for compatibility
                    return {"template_id": t.get("template_id"), "page_index": pid, "fields": p.get("fields", [])}
            # no page-specific match, but template id matched — return template-level fields if present
            return {"template_id": t.get("template_id"), "page_index": pid, "fields": t.get("fields", [])}

    # Fallback: search all templates' pages for a matching page_index
    for t in templates:
        for p in t.get("pages", []) or []:
            try:
                p_idx = int(p.get("page_index", 0))
            except Exception:
                p_idx = 0
            if p_idx + 1 == pid:
                return {"template_id": t.get("template_id"), "page_index": pid, "fields": p.get("fields", [])}

    return None


def crop_and_save(img_path: Path, out_path: Path, bbox: List[int]):
    img = cv2.imread(str(img_path))
    if img is None:
        return False
    x, y, w, h = bbox
    h_img, w_img = img.shape[:2]
    # clamp
    x0 = max(0, int(x))
    y0 = max(0, int(y))
    x1 = min(w_img, int(x + w))
    y1 = min(h_img, int(y + h))
    if x1 <= x0 or y1 <= y0:
        return False
    crop = img[y0:y1, x0:x1]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), crop)
    return True


def main() -> int:
    p = argparse.ArgumentParser(description="Export HTR crops (hybrid template/full-page fallback)")
    p.add_argument("metrics", help="JSONL metrics file (alignment metrics)")
    p.add_argument("--templates", default="data/templates", help="Templates dir")
    p.add_argument("--out-dir", default="output/crops_for_htr", help="Output crops dir")
    p.add_argument("--min-area", type=int, default=500, help="Min bbox area to consider valid")
    args = p.parse_args()

    metrics_path = Path(args.metrics)
    templates = load_templates(Path(args.templates))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    meta_path = out_dir / "crops.jsonl"
    written = 0
    with metrics_path.open("r", encoding="utf-8") as mh, meta_path.open("w", encoding="utf-8") as mh_out:
        for line in mh:
            try:
                rec = json.loads(line)
            except Exception:
                continue
            logical_id = rec.get("logical_id")
            routing = rec.get("routing_action")
            if routing == "skip":
                continue

            # determine aligned image path
            aligned_path = rec.get("aligned_path")
            if not aligned_path:
                # try fallback naming
                possible = list(Path("output/aligned").glob(f"{logical_id}_aligned*.png"))
                aligned_path = str(possible[0]) if possible else None
            if not aligned_path:
                continue

            tpl = find_template_for_record(templates, rec)
            normalized = "norm" in str(aligned_path)

            if tpl and tpl.get("fields"):
                # export per-field crops when valid
                for field in tpl["fields"]:
                    fid = field.get("field_id")
                    bbox = field.get("bbox")
                    notes = None
                    if not bbox_valid(bbox, min_area=args.min_area):
                        # skip invalid field
                        notes = "template_bbox_invalid"
                        # fallback to exporting full page below (per record)
                        continue
                    crop_name = f"{logical_id}__{fid}{'__norm' if normalized else ''}.png"
                    crop_path = out_dir / crop_name
                    ok = crop_and_save(Path(aligned_path), crop_path, bbox)
                    if not ok:
                        continue
                    meta = {
                        "logical_id": logical_id,
                        "page_index": rec.get("page_index"),
                        "field_id": fid,
                        "bbox": bbox,
                        "crop_path": str(crop_path),
                        "normalized": bool(normalized),
                        "routing_action": routing,
                        "source_aligned_path": aligned_path,
                        "master_template": rec.get("master_template"),
                        "notes": notes,
                    }
                    mh_out.write(json.dumps(meta) + "\n")
                    written += 1
            else:
                # fallback: export full aligned page crop
                crop_name = f"{logical_id}__fullpage{'__norm' if normalized else ''}.png"
                crop_path = out_dir / crop_name
                # copy aligned image (write as-is)
                img = cv2.imread(str(aligned_path))
                if img is None:
                    continue
                cv2.imwrite(str(crop_path), img)
                meta = {
                    "logical_id": logical_id,
                    "page_index": rec.get("page_index"),
                    "field_id": None,
                    "bbox": [0, 0, img.shape[1], img.shape[0]],
                    "crop_path": str(crop_path),
                    "normalized": bool(normalized),
                    "routing_action": routing,
                    "source_aligned_path": aligned_path,
                    "master_template": rec.get("master_template"),
                    "notes": "template_missing_or_invalid",
                }
                mh_out.write(json.dumps(meta) + "\n")
                written += 1

    print(f"Wrote {written} crop metadata records to {meta_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
