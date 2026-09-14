#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import zipfile
from pathlib import Path
from typing import Any

try:
    from PIL import Image
except Exception:
    Image = None


def load_labelstudio(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list):
                return v
        return [data]
    return data


def find_image_for_stem(repo: Path, stem: str) -> Path | None:
    # Search common data folders for an image matching the stem
    candidates = list(repo.glob(f"data/**/{stem}.*"))
    return candidates[0] if candidates else None


def ls_results_from_task(t: dict[str, Any]) -> list[dict[str, Any]]:
    results = []
    if t.get("annotations"):
        for ann in t["annotations"]:
            if isinstance(ann, dict) and ann.get("result"):
                results.extend(ann.get("result", []))
    if not results and t.get("predictions"):
        for p in t["predictions"]:
            if isinstance(p, dict) and p.get("result"):
                results.extend(p.get("result", []))
    if not results and t.get("result"):
        results = t.get("result")
    if not results and t.get("results"):
        results = t.get("results")
    return results or []


def ls_rect_to_pixels(val: dict[str, Any], img_path: Path | None) -> dict[str, int] | None:
    # Label Studio rectangle values are usually percentages (x,y,width,height)
    try:
        x = float(val.get("x") or val.get("left"))
        y = float(val.get("y") or val.get("top"))
        w = float(val.get("width"))
        h = float(val.get("height"))
    except Exception:
        return None

    ow = val.get("original_width") or val.get("image_width") or None
    oh = val.get("original_height") or val.get("image_height") or None
    if ow and oh:
        try:
            img_w = int(ow)
            img_h = int(oh)
        except Exception:
            img_w = None
            img_h = None
    else:
        img_w = img_h = None

    if (not img_w or not img_h) and img_path and Image:
        try:
            with Image.open(img_path) as im:
                img_w, img_h = im.size
        except Exception:
            img_w = img_h = None

    if not img_w or not img_h:
        return None

    px_w = int(round(w / 100.0 * img_w))
    px_h = int(round(h / 100.0 * img_h))
    px_x = int(round(x / 100.0 * img_w))
    px_y = int(round(y / 100.0 * img_h))
    return {"x": px_x, "y": px_y, "w": px_w, "h": px_h}


def yolo_line_to_pixels(parts: list[str], img_w: int, img_h: int) -> dict[str, int]:
    # YOLO line: class x_center y_center width height (normalized 0..1)
    cls, xc, yc, w, h = parts
    xc = float(xc)
    yc = float(yc)
    w = float(w)
    h = float(h)
    px_w = int(round(w * img_w))
    px_h = int(round(h * img_h))
    cx = int(round(xc * img_w))
    cy = int(round(yc * img_h))
    x = cx - px_w // 2
    y = cy - px_h // 2
    return {"x": int(x), "y": int(y), "w": int(px_w), "h": int(px_h)}


def summarize_labelstudio_to_candidates(repo: Path, tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for t in tasks:
        task_id = t.get("id") or t.get("task_id") or None
        data = t.get("data") or {}
        image = data.get("image") or t.get("data.image") or t.get("image")
        stem = os.path.splitext(os.path.basename(image or ""))[0]
        img_path = find_image_for_stem(repo, stem) if stem else None

        results = ls_results_from_task(t)
        for i, r in enumerate(results):
            val = r.get("value") if isinstance(r, dict) else r
            if not isinstance(val, dict):
                continue
            # rectangle-like
            px = ls_rect_to_pixels(val, img_path)
            annotation_id = r.get("id") or f"ann-{i}"
            labels = val.get("rectanglelabels") or val.get("labels") or val.get("label")
            if isinstance(labels, list):
                label_names = labels
            elif labels:
                label_names = [labels]
            else:
                label_names = []

            entry = {
                "source": "labelstudio",
                "task_id": task_id,
                "annotation_id": annotation_id,
                "source_image": os.path.basename(image) if image else None,
                "image_path": str(img_path) if img_path else None,
                "class_names": label_names,
                "raw_value": val,
                "px": px,
            }
            candidates.append(entry)
    return candidates


def summarize_yolo_to_candidates(repo: Path, zip_path: Path) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    if not zip_path.exists():
        return candidates
    with zipfile.ZipFile(zip_path, "r") as z:
        names = z.namelist()
        classes = []
        if "classes.txt" in names:
            with z.open("classes.txt") as fh:
                classes = [line.decode("utf-8").strip() for line in fh if line.strip()]

        labels = [n for n in names if n.startswith("labels/") and n.endswith(".txt")]
        for lab in labels:
            stem = os.path.splitext(os.path.basename(lab))[0]
            img_path = find_image_for_stem(repo, stem)
            img_w = img_h = None
            if img_path and Image:
                try:
                    with Image.open(img_path) as im:
                        img_w, img_h = im.size
                except Exception:
                    img_w = img_h = None

            with z.open(lab) as fh:
                for idx, raw in enumerate(fh):
                    line = raw.decode("utf-8").strip()
                    if not line:
                        continue
                    parts = line.split()
                    if len(parts) < 5:
                        continue
                    class_id = int(parts[0])
                    cls_name = classes[class_id] if classes and 0 <= class_id < len(classes) else None
                    px = None
                    if img_w and img_h:
                        px = yolo_line_to_pixels(parts, img_w, img_h)
                    entry = {
                        "source": "yolo",
                        "label_file": lab,
                        "label_index": idx,
                        "label_stem": stem,
                        "class_id": class_id,
                        "class_name": cls_name,
                        "image_path": str(img_path) if img_path else None,
                        "raw_line": line,
                        "px": px,
                    }
                    candidates.append(entry)
    return candidates


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    ls_path = repo / "data" / "labelstudio_output.json"
    yolo_zip = repo / "data" / "yolo_output.zip"
    out = repo / "output"
    out.mkdir(exist_ok=True)

    tasks = []
    try:
        tasks = load_labelstudio(ls_path)
    except Exception as e:
        print("Label Studio load error:", e)

    candidates = []
    if tasks:
        candidates.extend(summarize_labelstudio_to_candidates(repo, tasks))

    candidates.extend(summarize_yolo_to_candidates(repo, yolo_zip))

    out_path = out / "annotation_candidates.jsonl"
    with out_path.open("w", encoding="utf-8") as fh:
        for c in candidates:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")

    print(f"Wrote {len(candidates)} annotation candidates to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
