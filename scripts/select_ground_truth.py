"""Select 100 D.1 form images (50 2-page dossiers) for ground truth annotation.

Stratified sampling:
- 40 high-confidence pairs (80 images)
- 10 edge-case / lower-confidence pairs (20 images)

Outputs:
- Symlinks created in data/ground_truth/images/
- Selection manifest with sidecar provenance saved via data_io to ground_truth_selection.jsonl
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Any

import pandas as pd

from data_io import resolve, save_semi_structured


def select_d1_ground_truth(
    *,
    num_high_conf: int = 40,
    num_low_conf: int = 10,
    conf_threshold: float = 0.98,
    seed: int = 42,
    copy_files: bool = False,
) -> list[dict[str, Any]]:
    random.seed(seed)

    tsv_path = resolve("predictions_tsv")
    source_root = resolve("source_pdf_pages_png")
    out_dir = resolve("ground_truth_images")
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Loading predictions from: {tsv_path}")
    df = pd.read_csv(tsv_path, sep="\t")

    d1 = df[df["predicted_document_type"] == "D.1"].copy()

    # Find valid 2-page segments where both files physically exist on disk
    seg_groups = d1.groupby("predicted_segment_id")
    candidates: list[dict[str, Any]] = []

    for seg_id, group in seg_groups:
        if len(group) != 2:
            continue

        sorted_rows = group.sort_values("page_num").to_dict(orient="records")
        pdf_name = sorted_rows[0]["pdf_name"]
        
        # Check files on disk
        files_exist = True
        img_paths: list[Path] = []
        for row in sorted_rows:
            page_num = int(row["page_num"])
            filename = f"{pdf_name}_page_{page_num:04d}.png"
            p = source_root / pdf_name / filename
            if not p.is_file():
                files_exist = False
                break
            img_paths.append(p)

        if not files_exist:
            continue

        min_conf = min(float(r["document_type_confidence"]) for r in sorted_rows)
        mean_conf = sum(float(r["document_type_confidence"]) for r in sorted_rows) / 2.0

        candidates.append(
            {
                "segment_id": seg_id,
                "pdf_name": pdf_name,
                "min_conf": min_conf,
                "mean_conf": mean_conf,
                "rows": sorted_rows,
                "img_paths": img_paths,
            }
        )

    print(f"Total available 2-page D.1 segments on disk: {len(candidates)}")

    high_conf_pool = [c for c in candidates if c["min_conf"] >= conf_threshold]
    low_conf_pool = [c for c in candidates if c["min_conf"] < conf_threshold]

    print(f"High-confidence pool (>= {conf_threshold}): {len(high_conf_pool)}")
    print(f"Lower-confidence pool (< {conf_threshold}): {len(low_conf_pool)}")

    # Deterministic sampling
    high_conf_sampled = random.sample(high_conf_pool, min(num_high_conf, len(high_conf_pool)))
    low_conf_sampled = random.sample(low_conf_pool, min(num_low_conf, len(low_conf_pool)))

    selected_segments = []
    for s in high_conf_sampled:
        s["sample_stratum"] = "high_confidence"
        selected_segments.append(s)
    for s in low_conf_sampled:
        s["sample_stratum"] = "edge_case_low_confidence"
        selected_segments.append(s)

    # Sort stably by segment_id
    selected_segments.sort(key=lambda s: s["segment_id"])

    records: list[dict[str, Any]] = []
    for seg in selected_segments:
        for idx, (row, src_img) in enumerate(zip(seg["rows"], seg["img_paths"], strict=True), start=1):
            dest_filename = f"{row['pdf_name']}_p{int(row['page_num']):04d}_D1_page{idx}.png"
            dest_path = out_dir / dest_filename

            if dest_path.exists() or dest_path.is_symlink():
                dest_path.unlink()

            if copy_files:
                import shutil
                shutil.copy2(src_img, dest_path)
            else:
                dest_path.symlink_to(src_img)

            record = {
                "logical_id": dest_filename.replace(".png", ""),
                "pdf_name": row["pdf_name"],
                "page_num": int(row["page_num"]),
                "segment_id": seg["segment_id"],
                "segment_page_index": idx,
                "sample_stratum": seg["sample_stratum"],
                "predicted_document_type": row["predicted_document_type"],
                "document_type_confidence": float(row["document_type_confidence"]),
                "predicted_layout_type": row.get("predicted_layout_type", ""),
                "layout_type_confidence": float(row.get("layout_type_confidence", 0.0)),
                "predicted_functional_category": row.get("predicted_functional_category", ""),
                "source_path": str(src_img),
                "destination_path": str(dest_path),
                "link_type": "copy" if copy_files else "symlink",
            }
            records.append(record)

    print(f"\nCreated {len(records)} image references in {out_dir}")

    # Save metadata with sidecar provenance via data_io
    manifest_path = save_semi_structured(
        records,
        logical_name="ground_truth_selection",
        script="scripts/select_ground_truth.py",
        description=f"Selected {len(records)} ground truth D.1 form pages ({num_high_conf} high-conf, {num_low_conf} edge-case pairs)",
    )
    print(f"Saved selection provenance manifest: {manifest_path}")
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description="Select D.1 forms for ground truth annotation")
    parser.add_argument("--high-conf", type=int, default=40, help="Number of high confidence pairs (default: 40)")
    parser.add_argument("--low-conf", type=int, default=10, help="Number of lower confidence pairs (default: 10)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument("--copy", action="store_true", help="Copy files instead of symlinking")
    args = parser.parse_args()

    select_d1_ground_truth(
        num_high_conf=args.high_conf,
        num_low_conf=args.low_conf,
        seed=args.seed,
        copy_files=args.copy,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
