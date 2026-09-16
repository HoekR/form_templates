#!/usr/bin/env python3
"""POC2 Step 2: fuzzy-match OCR'd printed text against the reviewed Model 56 field
vocabulary.

Groups the word-level OCR records from Step 1 (scripts/tesseract_harvest_field_text.py)
into paragraph-level chunks (English question + its Dutch translation typically share
the same Tesseract par_num, one line each), then scores each chunk against every known
D1-1 field's field_id (de-slugified back into a phrase, e.g.
"1_name_in_full_in_block_capitals_naam_voluit_in_hoofdletters" ->
"1 name in full in block capitals naam voluit in hoofdletters") from
data/templates/form_d1_canonical.json.

Does NOT assign a similarity threshold — that's a human decision per the plan's own
rule. Reports the full score distribution and every OCR chunk's best match so a
threshold can be chosen by inspection, then applied in a follow-up pass.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

from data_io import load, save_semi_structured

ROOT = Path(__file__).resolve().parents[1]


def load_vocabulary(template_path: Path) -> list[dict[str, Any]]:
    template = json.loads(template_path.read_text(encoding="utf-8"))
    vocabulary = []
    for field in template["pages"]["D1-1"]:
        phrase = field["field_id"].replace("_", " ")
        vocabulary.append({"field_id": field["field_id"], "merge_group": field["merge_group"], "phrase": phrase})
    return vocabulary


def group_into_paragraphs(ocr_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Keyed by source too: block_num/par_num are local to each scan's own Tesseract
    # pass, so grouping by (block_num, par_num) alone would merge unrelated paragraphs
    # from different scans once more than one source is harvested.
    groups: dict[tuple[str, int, int], list[dict[str, Any]]] = {}
    for record in ocr_records:
        key = (record["source"], record["block_num"], record["par_num"])
        groups.setdefault(key, []).append(record)

    paragraphs = []
    for (source, block_num, par_num), words in groups.items():
        words_sorted = sorted(words, key=lambda w: (w["line_num"], w["bbox"]["x"]))
        text = " ".join(w["text"] for w in words_sorted)
        left = min(w["bbox"]["x"] for w in words)
        top = min(w["bbox"]["y"] for w in words)
        right = max(w["bbox"]["x"] + w["bbox"]["w"] for w in words)
        bottom = max(w["bbox"]["y"] + w["bbox"]["h"] for w in words)
        paragraphs.append(
            {
                "source": source,
                "block_num": block_num,
                "par_num": par_num,
                "text": text,
                "bbox": {"x": left, "y": top, "w": right - left, "h": bottom - top},
                "word_count": len(words),
            }
        )
    return paragraphs


def best_match(text: str, vocabulary: list[dict[str, Any]]) -> dict[str, Any]:
    best_entry = None
    best_score = -1.0
    for entry in vocabulary:
        score = fuzz.token_sort_ratio(text.lower(), entry["phrase"])
        if score > best_score:
            best_score = score
            best_entry = entry
    return {"field_id": best_entry["field_id"], "merge_group": best_entry["merge_group"], "score": round(best_score, 1)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, default=ROOT / "data/templates/form_d1_canonical.json")
    parser.add_argument(
        "--threshold",
        type=float,
        default=45.0,
        help="Human-chosen fuzzy-score cutoff for accepting an OCR-to-field assignment (2026-09-16 decision: 45).",
    )
    args = parser.parse_args()

    ocr_records = load("tesseract_field_candidates_raw")
    vocabulary = load_vocabulary(args.template)
    paragraphs = group_into_paragraphs(ocr_records)

    matches = []
    for paragraph in paragraphs:
        match = best_match(paragraph["text"], vocabulary)
        matches.append({**paragraph, **match, "accepted": match["score"] >= args.threshold})

    matches.sort(key=lambda m: -m["score"])

    accepted = [m for m in matches if m["accepted"]]
    orphans = [m for m in matches if not m["accepted"]]

    print(f"OCR paragraphs: {len(matches)}  |  vocabulary size: {len(vocabulary)}  |  threshold: {args.threshold}\n")
    print(f"Accepted ({len(accepted)}):")
    for m in accepted:
        print(f"  {m['score']:5.1f}  {m['text'][:70]!r:73}  -> {m['field_id']}")
    print(f"\nOrphans ({len(orphans)}, below threshold):")
    for m in orphans[:15]:
        print(f"  {m['score']:5.1f}  {m['text'][:70]!r:73}  -> {m['field_id']} (rejected)")
    if len(orphans) > 15:
        print(f"  ... and {len(orphans) - 15} more")

    scores = [m["score"] for m in matches]
    if scores:
        scores_sorted = sorted(scores, reverse=True)
        print(f"\nmax={scores_sorted[0]} p25={scores_sorted[len(scores)//4]} median={scores_sorted[len(scores)//2]} min={scores_sorted[-1]}")

    save_semi_structured(
        matches,
        logical_name="tesseract_field_matches",
        parent_sources=["tesseract_field_candidates_raw", str(args.template)],
        description="OCR paragraph -> best-matching D1-1 field_id with fuzzy score, no threshold applied (human decision pending)",
        script=__file__,
    )
    print(f"\nWrote {len(matches)} records to output/tesseract_field_matches.jsonl")


if __name__ == "__main__":
    main()
