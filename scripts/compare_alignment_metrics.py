#!/usr/bin/env python3
"""Compare alignment metrics JSONL files and produce a CSV summary of deltas.

Usage:
  python scripts/compare_alignment_metrics.py baseline.jsonl comp1.jsonl [comp2.jsonl ...] --out output/comparison_summary.csv
"""
from __future__ import annotations

import argparse
import json
import csv
from pathlib import Path
from typing import Dict, Any


def load_jsonl(path: Path) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            out[rec["logical_id"]] = rec
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="Compare alignment metrics JSONL files.")
    p.add_argument("files", nargs="+", help="JSONL metric files (baseline first)")
    p.add_argument("--out", type=str, default="output/comparison_summary.csv", help="CSV output path")
    args = p.parse_args()

    paths = [Path(p) for p in args.files]
    if len(paths) < 2:
        print("Need at least two files to compare")
        return 2

    baseline = load_jsonl(paths[0])
    comps = [load_jsonl(p) for p in paths[1:]]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    headers = [
        "logical_id",
        "baseline_inliers",
        "comp_inliers",
        "delta_inliers",
        "baseline_reproj",
        "comp_reproj",
        "delta_reproj",
        "baseline_ink_pct",
        "comp_ink_pct",
        "delta_ink_pct",
        "flag_severe",
    ]

    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for lid, base_rec in baseline.items():
            for i, comp in enumerate(comps, start=1):
                comp_rec = comp.get(lid)
                if comp_rec is None:
                    continue
                base_in = int(base_rec.get("inliers", 0) or 0)
                comp_in = int(comp_rec.get("inliers", 0) or 0)
                delta_in = comp_in - base_in

                base_reproj = float(base_rec.get("reprojection_error_px") or 0.0)
                comp_reproj = float(comp_rec.get("reprojection_error_px") or 0.0)
                delta_reproj = comp_reproj - base_reproj

                base_ink = float(base_rec.get("ink_retention_pct") or 0.0)
                comp_ink = float(comp_rec.get("ink_retention_pct") or 0.0)
                delta_ink = comp_ink - base_ink

                flag = abs(delta_ink) > 5.0 or abs(delta_reproj) > 2.0 or abs(delta_in) > 5

                writer.writerow([
                    lid,
                    base_in,
                    comp_in,
                    delta_in,
                    round(base_reproj, 3),
                    round(comp_reproj, 3),
                    round(delta_reproj, 3),
                    round(base_ink, 3),
                    round(comp_ink, 3),
                    round(delta_ink, 3),
                    int(flag),
                ])

    print(f"Wrote comparison CSV to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
