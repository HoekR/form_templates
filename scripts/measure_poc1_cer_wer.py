#!/usr/bin/env python3
"""CER/WER baseline for POC1's 46 real-content crops (output/poc1_content_type_tags.jsonl,
content_type == "typed").

Ground truth is a single-pass visual transcription done by Claude reading each crop
upscaled 400px-tall via cv2.INTER_CUBIC, cross-checked against crop pixel dimensions to
catch multi-line/mis-segmented crops. It is NOT independently human-reviewed -- treat this
as a first-pass baseline, not a validated ground-truth set. Do not use it to train a model
(same caution as the deferred CRNN track in docs/FORM_PROCESSING_PIPELINE_PLAN.md: training
on unreviewed transcripts would bake in whatever mistranscriptions exist here).

Two separate metrics, because they answer different questions:
  - "content" crops (32/46): have real legible text. CER/WER here measures recognition
    accuracy against the OCR engines' actual job.
  - "blank_or_illegible" crops (14/46): ground truth is empty (ruled border only) or the
    crop is too small/ambiguous to transcribe confidently. CER/WER doesn't apply; instead
    this reports each engine's false-positive rate -- how often it emits non-empty text
    where there is nothing to recognize. This is the hallucination behaviour already
    flagged in docs/state.json's POC1 notes (TrOCR 60/60 on blank cells).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from rapidfuzz.distance import Levenshtein

from data_io import load, save_semi_structured

ROOT = Path(__file__).resolve().parents[1]

# (crop basename, ground_truth_text, category)
# category: "content" (legible word/phrase), "glyph_fragment" (single printed character,
# recurring at the same table column across rows -- looks like a static printed symbol,
# not transcribed content that varies), "blank_border" (ruled line only, no ink),
# "illegible" (crop too small/ambiguous to confidently transcribe).
GROUND_TRUTH: list[tuple[str, str, str]] = [
    ("a2478-boesten-j-h-j-1408052_p0006_D1_page1__row001_col0_021.png", "wife", "content"),
    ("a2478-boesten-j-h-j-1408052_p0006_D1_page1__row001_col1_023.png", "Maria G.G.", "content"),
    ("a2478-boesten-j-h-j-1408052_p0006_D1_page1__row001_col1_024.png", "LOUSBERG,", "content"),
    ("a2478-boesten-j-h-j-1408052_p0006_D1_page1__row001_col2_026.png", "f", "glyph_fragment"),
    # Handwritten despite the "typed" content-type tag (inset-dark-fraction heuristic
    # detects ink density, not typed-vs-handwritten) -- flagged, not corrected, since
    # correcting it would require re-deriving the retag rather than measuring CER/WER.
    ("a2478-boesten-j-h-j-1408052_p0006_D1_page1__row001_col3_028.png", "31.3.34", "content"),
    ("a2478-boesten-j-h-j-1408052_p0006_D1_page1__row001_col4_029.png", "Munstergeleen", "content"),
    ("a2478-boesten-j-h-j-1408052_p0006_D1_page1__row003_col4_033.png", "", "blank_border"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row000_col0_014.png", "", "blank_border"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row001_col0_015.png", "wife", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row001_col1_016.png", "Basten", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row001_col1_017.png", "J.", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row001_col1_018.png", "Gerdina", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row001_col2_019.png", "f", "glyph_fragment"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row002_col0_020.png", "dau.", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row002_col1_021.png", "V.H.", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row002_col2_022.png", "", "blank_border"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row002_col2_023.png", "f", "glyph_fragment"),
    # Struck-through correction: "son" crossed out, "dau." written below/after it.
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col0_024.png", "son dau.", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col0_025.png", "son", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col0_026.png", "dau", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col1_027.png", "van der", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col1_028.png", "Gouw", "content"),
    # Mis-segmented: this crop spans 5 table rows, not one cell (207x126px vs ~30px tall
    # for a single-line crop elsewhere in this set) -- a real example of the crop-boundary
    # problem, kept as-is since the engines were run on this exact crop.
    (
        "a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col1_029.png",
        "Johanna V.H. Petronella van Matheus P.Fr. Petrus M.J. Theresia J.C.",
        "content",
    ),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col2_030.png", "f", "glyph_fragment"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col2_031.png", "m", "glyph_fragment"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col2_032.png", "m", "glyph_fragment"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col2_033.png", "", "blank_border"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col2_034.png", "f", "glyph_fragment"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col2_035.png", "", "blank_border"),
    # Also mis-segmented (309x152px, 6 rows of dates+places); "Rotterdam" repeats 3x with
    # a strikethrough/cancellation mark in the source.
    (
        "a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col3_036.png",
        "29.10.1921 Eindhoven 6.3.1940 Waalre 19.5.1941 Rotterdam 6.4.1949 Rotterdam "
        "31.7.1952 Rotterdam 17.5.1953 Rotterdam",
        "content",
    ),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col4_037.png", "", "illegible"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col4_038.png", "Rotterdam", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col4_039.png", "Rotterdam", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col4_040.png", "", "illegible"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col4_041.png", "Rotterdam", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col4_042.png", "Waalre Rotterdam", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col5_043.png", "", "illegible"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col5_044.png", "", "illegible"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row003_col5_045.png", "Eindhoven", "content"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row004_col4_046.png", "", "blank_border"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row005_col1_047.png", "", "illegible"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row008_col4_050.png", "", "blank_border"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row009_col4_051.png", "", "blank_border"),
    ("a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row010_col4_052.png", "", "illegible"),
    ("a2478-de-graaf-a-1456621_p0071_D1_page1__row000_col1_015.png", "Margaretha", "content"),
    ("a2478-de-graaf-a-1456621_p0071_D1_page1__row000_col2_024.png", "f", "glyph_fragment"),
]


def cer(reference: str, hypothesis: str) -> float | None:
    if not reference:
        return None
    return Levenshtein.normalized_distance(reference, hypothesis)


def wer(reference: str, hypothesis: str) -> float | None:
    if not reference:
        return None
    ref_words = reference.split()
    hyp_words = hypothesis.split()
    if not ref_words:
        return None
    return Levenshtein.normalized_distance(ref_words, hyp_words)


def load_trocr_printed(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {Path(r["crop_path"]).name: r.get("transcription", "") for r in records}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="poc1_content_type_tags")
    parser.add_argument(
        "--trocr-printed",
        type=Path,
        default=ROOT / "output/poc1_typed_crops_trocr_printed.jsonl",
        help="Sidecar output from bbox_crops_trocr.py --model microsoft/trocr-base-printed",
    )
    args = parser.parse_args()

    tags_by_basename = {
        Path(rec["crop_path"]).name: rec for rec in load(args.source)
    }
    trocr_printed_by_basename = load_trocr_printed(args.trocr_printed)

    engines = ["trocr", "trocr_printed", "kraken", "tesseract"]

    results = []
    for basename, ground_truth, category in GROUND_TRUTH:
        rec = tags_by_basename.get(basename)
        if rec is None:
            raise SystemExit(f"crop {basename} not found in {args.source}")
        rec = dict(rec)
        rec["trocr_printed_transcription"] = trocr_printed_by_basename.get(basename, "")
        row = {
            "crop_path": rec["crop_path"],
            "source_image": rec["source_image"],
            "gt_category": category,
            "ground_truth_text": ground_truth,
        }
        for engine in engines:
            hyp = rec.get(f"{engine}_transcription") or ""
            row[f"{engine}_transcription"] = hyp
            row[f"{engine}_cer"] = cer(ground_truth, hyp)
            row[f"{engine}_wer"] = wer(ground_truth, hyp)
            row[f"{engine}_cer_ci"] = cer(ground_truth.lower(), hyp.lower())
            row[f"{engine}_nonempty_on_blank"] = bool(ground_truth == "" and hyp.strip())
        results.append(row)

    content_rows = [r for r in results if r["ground_truth_text"]]
    blank_rows = [r for r in results if not r["ground_truth_text"]]

    def mean(values: list[float]) -> float:
        return sum(values) / len(values) if values else float("nan")

    print(f"Content crops (real ground-truth text): {len(content_rows)}/{len(results)}")
    for engine in engines:
        cer_mean = mean([r[f"{engine}_cer"] for r in content_rows])
        wer_mean = mean([r[f"{engine}_wer"] for r in content_rows])
        cer_ci_mean = mean([r[f"{engine}_cer_ci"] for r in content_rows])
        print(
            f"  {engine:14s} mean CER: {cer_mean:.3f}  mean WER: {wer_mean:.3f}  "
            f"(case-insensitive CER: {cer_ci_mean:.3f})"
        )
    print()
    print(f"Blank/illegible crops (no ground-truth text): {len(blank_rows)}/{len(results)}")
    for engine in engines:
        fp = sum(r[f"{engine}_nonempty_on_blank"] for r in blank_rows)
        print(f"  {engine:14s} false-positive (non-empty output) rate: {fp}/{len(blank_rows)}")

    save_semi_structured(
        results,
        logical_name="poc1_cer_wer_baseline",
        parent_sources=[f"output/{args.source}.jsonl"],
        description="Per-crop CER/WER (content crops) and false-positive-on-blank (blank/illegible crops) for TrOCR (base-handwritten), TrOCR (base-printed), Kraken, and Tesseract against a single-pass visual ground-truth transcription of POC1's 46 typed dependants-table crops",
        script=__file__,
    )
    print("\nWrote output/poc1_cer_wer_baseline.jsonl")


if __name__ == "__main__":
    main()
