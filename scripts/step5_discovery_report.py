#!/usr/bin/env python3
# Produce a compact discovery report for Step 5 (Label Studio + YOLO).

from __future__ import annotations

import json
import os
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any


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


def summarize_labelstudio(tasks: list[dict]) -> dict:
    total = len(tasks)
    image_basenames = []
    label_counts = Counter()
    sizes = Counter()

    for t in tasks:
        image = None
        data = t.get("data") or {}
        image = data.get("image") or t.get("data.image") or t.get("image")
        if image:
            image_basenames.append(os.path.basename(image))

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

        for r in results or []:
            val = r.get("value") if isinstance(r, dict) else {}
            if isinstance(val, dict):
                labels = val.get("rectanglelabels") or val.get("labels")
                if labels:
                    if isinstance(labels, list):
                        for lab in labels:
                            label_counts[lab] += 1
                    else:
                        label_counts[labels] += 1
                w = val.get("original_width") or val.get("width")
                h = val.get("original_height") or val.get("height")
                if w and h:
                    sizes[f"{w}x{h}"] += 1

    return {
        "total_tasks": total,
        "image_basenames": sorted(set(image_basenames)),
        "label_counts": dict(label_counts.most_common()),
        "observed_sizes": dict(sizes),
    }


def summarize_yolo(zip_path: Path) -> dict:
    if not zip_path.exists():
        raise FileNotFoundError(zip_path)
    with zipfile.ZipFile(zip_path, "r") as z:
        names = z.namelist()
        classes = []
        if "classes.txt" in names:
            with z.open("classes.txt") as fh:
                classes = [line.decode("utf-8").strip() for line in fh if line.strip()]
        labels = [n for n in names if n.startswith("labels/") and n.endswith(".txt")]
        label_stems = sorted({os.path.splitext(os.path.basename(p))[0] for p in labels})
        return {
            "zip_file_count": len(names),
            "classes": classes,
            "labels_count": len(labels),
            "label_stems": label_stems,
        }


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    ls_path = repo / "data" / "labelstudio_output.json"
    yolo_zip = repo / "data" / "yolo_output.zip"
    out = repo / "output"
    out.mkdir(exist_ok=True)

    report = {"ok": True}
    try:
        tasks = load_labelstudio(ls_path)
        report["labelstudio"] = summarize_labelstudio(tasks)
    except Exception as e:
        report["labelstudio_error"] = str(e)
        report["ok"] = False

    try:
        report["yolo"] = summarize_yolo(yolo_zip)
    except Exception as e:
        report["yolo_error"] = str(e)
        report["ok"] = False

    ls_stems = {os.path.splitext(n)[0] for n in report.get("labelstudio", {}).get("image_basenames", [])}
    yolo_stems = set(report.get("yolo", {}).get("label_stems", []))
    report["matching"] = {
        "labelstudio_count": len(ls_stems),
        "yolo_count": len(yolo_stems),
        "matches": len(ls_stems & yolo_stems),
        "missing_in_yolo": sorted(ls_stems - yolo_stems),
        "extra_in_yolo": sorted(yolo_stems - ls_stems),
    }

    out_path = out / "step5_discovery_report.json"
    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)

    print(f"Wrote discovery report to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
