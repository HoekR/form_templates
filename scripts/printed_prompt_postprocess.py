#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any

try:
    from PIL import Image
except Exception:
    Image = None


ROOT = Path(__file__).resolve().parents[1]
CONSENSUS = ROOT / "output" / "printed_prompt_consensus.jsonl"
TRANS_DIR = ROOT / "output"
IMG_DIR = ROOT / "data" / "ground_truth" / "images"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    out = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def find_image_path(basename: str) -> Path | None:
    # search IMG_DIR for file matching basename
    for p in IMG_DIR.rglob(basename):
        return p
    # also try anywhere in repo
    for p in ROOT.rglob(basename):
        return p
    return None


def write_review_csv(consensus: list[dict[str, Any]], out_csv: Path) -> None:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "field_slug",
            "ocr_variants",
            "consensus_bbox",
            "vote_count",
            "spread",
            "flags",
            "suggested_action",
        ])
        for r in consensus:
            slug = r.get("field_slug")
            variants = ";".join(f"{k}:{v}" for k, v in r.get("ocr_slug_mix", {}).items())
            bbox = json.dumps(r.get("printed_question_bbox", {}), ensure_ascii=False)
            vote = r.get("vote_count", 0)
            spread = json.dumps(r.get("spread_metrics", {}), ensure_ascii=False)
            flags = ";".join(r.get("flags", []))
            if "low_votes" in r.get("flags", []):
                action = "manual_review"
            elif "conflicting_slug" in r.get("flags", []):
                action = "resolve_slug"
            elif "high_spread" in r.get("flags", []):
                action = "inspect_alignment"
            else:
                action = "accept"
            writer.writerow([slug, variants, bbox, vote, spread, flags, action])


def extract_template_id(basename: str) -> str:
    m = re.search(r"_D\d+_page\d+", basename)
    if m:
        return m.group(0).lstrip("_")
    # fallback: use suffix after last _pNNNN
    m2 = re.search(r"_p\d+_(.*)\.png$", basename)
    if m2:
        return m2.group(1).rstrip('.png')
    return "unknown"


def merge_by_template(consensus: list[dict[str, Any]], out_path: Path) -> int:
    groups = defaultdict(list)
    # prepare normalized records
    norm_records = []
    for r in consensus:
        src = r.get("source_image")
        img_path = find_image_path(src) if src else None
        if not img_path or not img_path.exists():
            continue
        try:
            if Image:
                with Image.open(img_path) as im:
                    w, h = im.size
            else:
                w = r.get("printed_question_bbox", {}).get("w", 1000)
                h = r.get("printed_question_bbox", {}).get("h", 1000)
        except Exception:
            w = r.get("printed_question_bbox", {}).get("w", 1000)
            h = r.get("printed_question_bbox", {}).get("h", 1000)
        tpl = extract_template_id(src)
        px = r.get("printed_question_bbox", {})
        cx = (px.get("x", 0) + px.get("w", 0)/2.0) / max(w, 1)
        cy = (px.get("y", 0) + px.get("h", 0)/2.0) / max(h, 1)
        norm_records.append({"tpl": tpl, "src": src, "w": w, "h": h, "px": px, "cx": cx, "cy": cy, "vote_count": r.get("vote_count", 0), "ocr_mix": r.get("ocr_slug_mix", {}), "flags": r.get("flags", [])})
        groups[tpl].append(norm_records[-1])

    out = []
    for tpl, items in groups.items():
        # cluster by normalized proximity (threshold 0.03)
        used = [False]*len(items)
        for i in range(len(items)):
            if used[i]:
                continue
            cluster = [i]
            used[i] = True
            changed = True
            while changed:
                changed = False
                cx = sum(items[j]["cx"] for j in cluster) / len(cluster)
                cy = sum(items[j]["cy"] for j in cluster) / len(cluster)
                for k in range(len(items)):
                    if used[k]:
                        continue
                    d = math.hypot(items[k]["cx"] - cx, items[k]["cy"] - cy)
                    if d <= 0.03:
                        cluster.append(k)
                        used[k] = True
                        changed = True
            # compute median normalized bbox and convert to canonical px using median image size
            med_w = int(median([items[j]["w"] for j in cluster]))
            med_h = int(median([items[j]["h"] for j in cluster]))
            xs = [items[j]["px"]["x"] / max(items[j]["w"], 1) for j in cluster]
            ys = [items[j]["px"]["y"] / max(items[j]["h"], 1) for j in cluster]
            ws = [items[j]["px"]["w"] / max(items[j]["w"], 1) for j in cluster]
            hs = [items[j]["px"]["h"] / max(items[j]["h"], 1) for j in cluster]
            nx = median(xs)
            ny = median(ys)
            nw = median(ws)
            nh = median(hs)
            # convert to pixel using median size
            canon_x = int(nx * med_w)
            canon_y = int(ny * med_h)
            canon_w = int(nw * med_w)
            canon_h = int(nh * med_h)
            # aggregate votes and ocr mix
            total_votes = sum(items[j]["vote_count"] for j in cluster)
            mix = Counter()
            flags = set()
            ann_images = []
            for j in cluster:
                mix.update(items[j].get("ocr_mix", {}))
                flags.update(items[j].get("flags", []))
                ann_images.append(items[j].get("src"))
            entry = {
                "template_id": tpl,
                "canonical_bbox_px": {"x": canon_x, "y": canon_y, "w": canon_w, "h": canon_h},
                "vote_count": total_votes,
                "ocr_slug_mix": dict(mix),
                "flags": list(flags),
                "source_images": ann_images,
            }
            out.append(entry)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(out)


def rerun_tight(inp_path: Path, out_path: Path) -> int:
    # Conservative tight consensus: filter existing consensus records
    recs = load_jsonl(inp_path)
    out = []
    for r in recs:
        pct_w = r.get("spread_metrics", {}).get("pct_w", 1.0)
        pct_h = r.get("spread_metrics", {}).get("pct_h", 1.0)
        vote = r.get("vote_count", 0)
        flags = set(r.get("flags", []))
        # accept if at least 2 votes, low spread, and no slug conflict
        if vote >= 2 and "conflicting_slug" not in flags and pct_w < 0.25 and pct_h < 0.25:
            out.append(r)
        else:
            # mark as needing manual review
            nr = dict(r)
            nr.setdefault("flags", list(nr.get("flags", [])))
            if "manual_review" not in nr["flags"]:
                nr["flags"].append("manual_review")
            out.append(nr)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(out)


def main():
    consensus = load_jsonl(CONSENSUS)
    # 1) write CSV review
    csv_path = ROOT / "output" / "review_reports" / "printed_prompt_review.csv"
    write_review_csv(consensus, csv_path)
    print("Wrote review CSV to", csv_path)

    # 2) merge by template
    out_tpl = ROOT / "output" / "printed_prompt_consensus_by_template.jsonl"
    n = merge_by_template(consensus, out_tpl)
    print(f"Wrote {n} template-level consensus records to {out_tpl}")

    # 3) rerun tight clustering (simple conservative variant)
    out_tight = ROOT / "output" / "printed_prompt_consensus_tight.jsonl"
    m = rerun_tight(ROOT / "output" / "preprinted_question_transcriptions.jsonl", out_tight)
    print(f"Wrote {m} tight consensus records to {out_tight}")


if __name__ == "__main__":
    main()
