#!/usr/bin/env python3
"""Retag POC1's 106-crop dependants-table benchmark (output/poc1_model56_dependants_table_extra/
htr_three_scans.jsonl) by content type.

All 3 source scans (boesten, de-graaf-a, de-graaf-a-j-m) are confirmed typewritten forms
by direct visual review of the full pages — dependants tables filled by typewriter, not by
hand. Spot-checking 7 individual crops across all 3 sources and multiple columns confirmed
this at the crop level too (e.g. "Maria G.G.", "Eindhoven" — both typed). So this benchmark
never actually measured handwriting recognition: it measured typed-table-text recognition,
using microsoft/trocr-base-handwritten (a model trained only on cursive handwriting) on
typed input. That mismatch plausibly explains a meaningful share of the reported
hallucinations and cross-engine disagreement.

The remaining question this script answers is typed vs blank/border-artifact, since the
existing `ink_fraction` field includes the ruled table border and can't distinguish a real
text cell from an empty one (both land around 0.04-0.15). Insetting past the border before
computing a dark-pixel fraction separates them cleanly: a genuinely blank cell reads ~0.00,
a border-only sliver ~0.02, real typed text 0.25-0.50+.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2

from data_io import save_semi_structured

ROOT = Path(__file__).resolve().parents[1]
INSET_FRAC_Y = 0.15
INSET_FRAC_X = 0.08
DARK_THRESHOLD = 150
BLANK_DARK_FRAC_CUTOFF = 0.05


def inset_dark_fraction(image_path: Path) -> float:
    image = cv2.imread(str(image_path))
    height, width = image.shape[:2]
    inset_y = max(1, int(INSET_FRAC_Y * height))
    inset_x = max(1, int(INSET_FRAC_X * width))
    if height - 2 * inset_y > 2 and width - 2 * inset_x > 2:
        image = image[inset_y : height - inset_y, inset_x : width - inset_x]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return float((gray < DARK_THRESHOLD).sum()) / gray.size


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=ROOT / "output/poc1_model56_dependants_table_extra/htr_tesseract_three_scans.jsonl",
    )
    args = parser.parse_args()

    records = [json.loads(line) for line in args.source.read_text(encoding="utf-8").splitlines() if line.strip()]

    tagged = []
    for record in records:
        crop_path = ROOT / record["crop_path"]
        dark_frac = inset_dark_fraction(crop_path)
        content_type = "blank_or_border" if dark_frac < BLANK_DARK_FRAC_CUTOFF else "typed"
        tagged.append(
            {
                "source_image": record["source_image"],
                "crop_path": record["crop_path"],
                "row_idx": record["row_idx"],
                "col_idx": record["col_idx"],
                "content_type": content_type,
                "inset_dark_fraction": round(dark_frac, 4),
                "original_ink_fraction": record.get("ink_fraction"),
                "trocr_transcription": record.get("trocr_transcription"),
                "kraken_transcription": record.get("kraken_transcription"),
                "tesseract_transcription": record.get("tesseract_transcription"),
            }
        )

    typed_count = sum(1 for t in tagged if t["content_type"] == "typed")
    blank_count = len(tagged) - typed_count

    print(f"Total crops: {len(tagged)}")
    print(f"  typed:           {typed_count}")
    print(f"  blank_or_border: {blank_count}")
    print(f"  handwritten:     0 (all 3 source scans confirmed typewritten by visual review)")
    print()
    print("By source scan:")
    for source in sorted({t["source_image"] for t in tagged}):
        subset = [t for t in tagged if t["source_image"] == source]
        typed = sum(1 for t in subset if t["content_type"] == "typed")
        print(f"  {source}: {typed}/{len(subset)} typed")

    save_semi_structured(
        tagged,
        logical_name="poc1_content_type_tags",
        parent_sources=[str(args.source)],
        description="Content-type retag (typed vs blank/border-artifact) of the POC1 106-crop dependants-table benchmark",
        script=__file__,
    )
    print(f"\nWrote {len(tagged)} records to output/poc1_content_type_tags.jsonl")


if __name__ == "__main__":
    main()
