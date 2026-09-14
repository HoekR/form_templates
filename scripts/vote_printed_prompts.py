#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

try:
    from PIL import Image
except Exception:
    Image = None


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    out = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def center(px: dict[str, int]) -> tuple[float, float]:
    return (px["x"] + px["w"] / 2.0, px["y"] + px["h"] / 2.0)


def dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def median(vals):
    return statistics.median(vals) if vals else 0


def mad(vals, med):
    return statistics.median([abs(v - med) for v in vals]) if vals else 0


def cluster_by_proximity(items: list[dict[str, Any]], thresh: float) -> list[list[dict[str, Any]]]:
    centers = [center(it["px"]) for it in items]
    assigned = [False] * len(items)
    clusters: list[list[dict[str, Any]]] = []
    for i in range(len(items)):
        if assigned[i]:
            continue
        cluster_idx = [i]
        assigned[i] = True
        changed = True
        while changed:
            changed = False
            # compute centroid
            cx = sum(centers[j][0] for j in cluster_idx) / len(cluster_idx)
            cy = sum(centers[j][1] for j in cluster_idx) / len(cluster_idx)
            for k in range(len(items)):
                if assigned[k]:
                    continue
                if dist((cx, cy), centers[k]) <= thresh:
                    cluster_idx.append(k)
                    assigned[k] = True
                    changed = True
        clusters.append([items[j] for j in cluster_idx])
    return clusters


def make_vote_table(trans_path: Path, out_path: Path) -> int:
    records = load_jsonl(trans_path)
    # keep only records with px and image_path
    records = [r for r in records if r.get("px") and r.get("image_path")]
    # group by image basename
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        key = Path(r["image_path"]).name
        groups.setdefault(key, []).append(r)

    out_records: list[dict[str, Any]] = []
    for image_basename, items in groups.items():
        # decide threshold as 2% of image diagonal or min 30 px
        img_path = Path(items[0]["image_path"])
        img_w = img_h = None
        if Image and img_path.exists():
            try:
                with Image.open(img_path) as im:
                    img_w, img_h = im.size
            except Exception:
                img_w = img_h = None
        diag = math.hypot(img_w or 1000, img_h or 1000)
        thresh = max(30.0, 0.02 * diag)

        clusters = cluster_by_proximity(items, thresh)
        for cl in clusters:
            xs = [c["px"]["x"] for c in cl]
            ys = [c["px"]["y"] for c in cl]
            ws = [c["px"]["w"] for c in cl]
            hs = [c["px"]["h"] for c in cl]
            med_x = int(median(xs))
            med_y = int(median(ys))
            med_w = int(median(ws))
            med_h = int(median(hs))

            spread = {
                "mad_x": mad(xs, med_x),
                "mad_y": mad(ys, med_y),
                "mad_w": mad(ws, med_w),
                "mad_h": mad(hs, med_h),
            }
            # normalize spread by median size
            spread_pct = {
                "pct_w": spread["mad_w"] / max(med_w, 1),
                "pct_h": spread["mad_h"] / max(med_h, 1),
            }

            slugs = [c.get("field_slug") or "" for c in cl]
            slug_counts = Counter(slugs)
            top_slug, top_count = slug_counts.most_common(1)[0]
            vote_count = len(cl)
            annotation_ids = [c.get("annotation_id") for c in cl if c.get("annotation_id")]

            flags = []
            if vote_count < 2:
                flags.append("low_votes")
            if spread_pct["pct_w"] > 0.3 or spread_pct["pct_h"] > 0.3:
                flags.append("high_spread")
            if len(slug_counts) > 1 and (top_count / vote_count) < 0.6:
                flags.append("conflicting_slug")

            entry = {
                "source_image": image_basename,
                "field_slug": top_slug if top_slug else None,
                "printed_question_bbox": {"x": med_x, "y": med_y, "w": med_w, "h": med_h},
                "vote_count": vote_count,
                "spread_metrics": {**spread, **spread_pct},
                "ocr_slug_mix": dict(slug_counts),
                "annotation_ids": annotation_ids,
                "flags": flags,
            }
            out_records.append(entry)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for r in out_records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Wrote {len(out_records)} consensus printed prompts to {out_path}")
    return len(out_records)


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    inp = repo / "output" / "preprinted_question_transcriptions.jsonl"
    out = repo / "output" / "printed_prompt_consensus.jsonl"
    make_vote_table(inp, out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
