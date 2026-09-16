#!/usr/bin/env python3
"""Compare local OCR engines as a consensus-based quality check."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


ENGINE_KEYS = {
    "tesseract": "tesseract_transcription",
    "trocr": "trocr_transcription",
    "kraken": "kraken_transcription",
}
ENGINE_ORDER = tuple(ENGINE_KEYS)
PAIR_ORDER = (("tesseract", "kraken"), ("tesseract", "trocr"), ("kraken", "trocr"))


def load_jsonl(path: Path) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            rows[row["crop_path"]] = row
    return rows


def normalize(value: Any) -> str:
    text = str(value or "").casefold()
    return re.sub(r"[^a-z0-9]+", "", text)


def similarity(left: str, right: str) -> float:
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


def join_mode(
    tesseract_path: Path,
    other_path: Path,
) -> list[dict[str, Any]]:
    tesseract = load_jsonl(tesseract_path)
    other = load_jsonl(other_path)
    rows: list[dict[str, Any]] = []
    for crop_path in sorted(set(tesseract) & set(other)):
        merged = dict(other[crop_path])
        merged.update({"tesseract_transcription": tesseract[crop_path].get("tesseract_transcription", "")})
        rows.append(merged)
    return rows


def summarize(rows: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summary: dict[str, Any] = {"rows": len(rows), "engines": {}, "pairs": {}}
    for engine, key in ENGINE_KEYS.items():
        values = [normalize(row.get(key)) for row in rows]
        summary["engines"][engine] = {
            "non_empty": sum(bool(value) for value in values),
            "empty": sum(not value for value in values),
        }

    categories = Counter()
    pair_scores: dict[str, list[float]] = {f"{left}-{right}": [] for left, right in PAIR_ORDER}
    disagreements: list[dict[str, Any]] = []
    for row in rows:
        values = {engine: normalize(row.get(key)) for engine, key in ENGINE_KEYS.items()}
        counts = Counter(value for value in values.values() if value)
        if len(counts) == 1 and counts:
            category = "three-way agreement"
        elif max(counts.values(), default=0) >= 2:
            category = "two-way agreement"
        elif not any(values.values()):
            category = "all empty"
        else:
            category = "no agreement"
        categories[category] += 1

        raw_pair_scores = {}
        for left, right in PAIR_ORDER:
            score = similarity(values[left], values[right])
            pair_scores[f"{left}-{right}"].append(score)
            raw_pair_scores[f"{left}-{right}"] = round(score, 3)
        if category in {"no agreement", "two-way agreement"}:
            disagreements.append(
                {
                    "crop_path": row["crop_path"],
                    "source_image": row.get("source_image", ""),
                    "row_idx": row.get("row_idx"),
                    "col_idx": row.get("col_idx"),
                    "ink_fraction": row.get("ink_fraction"),
                    "category": category,
                    "outputs": {engine: row.get(key, "") for engine, key in ENGINE_KEYS.items()},
                    "pair_similarity": raw_pair_scores,
                }
            )

    summary["consensus"] = dict(categories)
    for pair, scores in pair_scores.items():
        summary["pairs"][pair] = {
            "mean_similarity": round(sum(scores) / len(scores), 3) if scores else 0.0,
            "similar_at_0_8": sum(score >= 0.8 for score in scores),
        }
    disagreements.sort(key=lambda row: (row["category"], row["ink_fraction"] or 0))
    return summary, disagreements


def format_output(summaries: dict[str, dict[str, Any]], examples: dict[str, list[dict[str, Any]]]) -> str:
    lines = [
        "# OCR Consensus Comparison",
        "",
        "**Scope:** 106 identical Model 56 dynamic-table crops",
        "",
        "This report treats agreement between Tesseract, TrOCR, and Kraken as a quality "
        "check. It is a confidence proxy, not a measured accuracy score: engines can share "
        "mistakes, and disagreement is not proof that any one output is correct.",
        "",
        "## Summary",
        "",
        "| Preprocessing | Rows | 3-way agreement | 2-way agreement | No agreement | All empty |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode, summary in summaries.items():
        consensus = summary["consensus"]
        lines.append(
            f"| {mode} | {summary['rows']} | {consensus.get('three-way agreement', 0)} "
            f"| {consensus.get('two-way agreement', 0)} | {consensus.get('no agreement', 0)} "
            f"| {consensus.get('all empty', 0)} |"
        )

    lines.extend(
        [
            "",
            "## Engine Coverage",
            "",
            "| Preprocessing | Tesseract | TrOCR | Kraken |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for mode, summary in summaries.items():
        coverage = summary["engines"]
        lines.append(
            f"| {mode} | {coverage['tesseract']['non_empty']}/{summary['rows']} "
            f"| {coverage['trocr']['non_empty']}/{summary['rows']} "
            f"| {coverage['kraken']['non_empty']}/{summary['rows']} |"
        )

    lines.extend(
        [
            "",
            "## Pairwise Similarity",
            "",
            "Similarity is `difflib.SequenceMatcher` after case-folding and removing punctuation. "
            "The `>=0.8` count is a broad similarity indicator, not correctness.",
            "",
            "| Preprocessing | Tesseract/Kraken mean | Tesseract/TrOCR mean | Kraken/TrOCR mean |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for mode, summary in summaries.items():
        pairs = summary["pairs"]
        lines.append(
            f"| {mode} | {pairs['tesseract-kraken']['mean_similarity']:.3f} "
            f"({pairs['tesseract-kraken']['similar_at_0_8']}/{summary['rows']}) "
            f"| {pairs['tesseract-trocr']['mean_similarity']:.3f} "
            f"({pairs['tesseract-trocr']['similar_at_0_8']}/{summary['rows']}) "
            f"| {pairs['kraken-trocr']['mean_similarity']:.3f} "
            f"({pairs['kraken-trocr']['similar_at_0_8']}/{summary['rows']}) |"
        )

    lines.extend(["", "## Representative Disagreements", ""])
    for mode, rows in examples.items():
        lines.extend([f"### {mode}", ""])
        for row in rows[:8]:
            outputs = row["outputs"]
            lines.append(
                f"- `{Path(row['crop_path']).name}` ({row['category']}, "
                f"ink_fraction={row['ink_fraction']!r}): "
                f"Tesseract={outputs['tesseract']!r}; Kraken={outputs['kraken']!r}; "
                f"TrOCR={outputs['trocr']!r}"
            )
        lines.append("")

    lines.extend(
        [
            "## Interpretation",
            "",
            "- Three-way agreement is the strongest available consensus signal in this run.",
            "- Tesseract/Kraken agreement is especially useful for names and numeric values.",
            "- TrOCR frequently produces non-empty text on tiny or faint crops, so non-empty output alone is weak evidence.",
            "- Low-ink crops and complete disagreement should be treated as low-confidence outputs.",
            "- Preprocessing should be preferred only when it preserves or improves consensus, not merely because it produces more text.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    directory = args.directory
    files = {
        "raw": ("htr_tesseract_three_scans.jsonl", "htr_three_scans.jsonl"),
        "grayscale": ("htr_tesseract_three_scans.jsonl", "htr_grayscale_three_scans.jsonl"),
        "clahe": ("htr_tesseract_three_scans.jsonl", "htr_clahe_three_scans.jsonl"),
        "clahe + Otsu": ("htr_tesseract_three_scans.jsonl", "htr_ink_enhanced_three_scans.jsonl"),
    }
    summaries: dict[str, dict[str, Any]] = {}
    examples: dict[str, list[dict[str, Any]]] = {}
    for mode, (tesseract_name, other_name) in files.items():
        rows = join_mode(directory / tesseract_name, directory / other_name)
        summaries[mode], examples[mode] = summarize(rows)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(format_output(summaries, examples), encoding="utf-8")
    print(f"Wrote consensus report for {len(files)} modes to {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())