#!/usr/bin/env python3
"""Report OCR checks against canonical printed field labels and Model 56 headers."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.root

    headers = load_jsonl(root / "output/form_variant_classification.jsonl")
    field_matches = load_jsonl(root / "output/tesseract_field_matches.jsonl")
    header_hits = [row for row in headers if "model 56" in row.get("roi_text_normalized", "").lower()]
    scores = [float(row.get("score", 0)) for row in field_matches]
    accepted = [row for row in field_matches if float(row.get("score", 0)) >= 45]
    strong = [row for row in field_matches if float(row.get("score", 0)) >= 60]
    low_matches = sorted(field_matches, key=lambda row: float(row.get("score", 0)))[:12]

    lines = [
        "# Printed Reference OCR Checks",
        "",
        "These checks use text that is printed on the forms as a weak reference. They are "
        "separate from the TrOCR/Kraken/Tesseract handwriting consensus: the stored "
        "printed-field matches are Tesseract-derived and the field IDs are the canonical "
        "vocabulary used for fuzzy matching.",
        "",
        "## Header",
        "",
        "Expected header marker: `Model 56`.",
        "",
        f"- Records checked: {len(headers)}",
        f"- Records containing normalized `Model 56`: {len(header_hits)}",
        f"- Header detection rate: {len(header_hits) / len(headers):.1%}" if headers else "- Header detection rate: n/a",
        "",
        "The header check is useful for confirming model routing, but it is not a complete "
        "page-level OCR score because some records have a missing or mislocated footer ROI.",
        "",
        "## Printed Field Names",
        "",
        "The existing Tesseract field matcher compares printed-question OCR paragraphs with "
        "canonical field IDs using fuzzy token similarity.",
        "",
        f"- OCR paragraphs checked: {len(field_matches)}",
        f"- Score median: {sorted(scores)[len(scores) // 2]:.1f}" if scores else "- Score median: n/a",
        f"- Score range: {min(scores):.1f}-{max(scores):.1f}" if scores else "- Score range: n/a",
        f"- Matches at the existing acceptance threshold (45): {len(accepted)}",
        f"- Stronger matches at score 60: {len(strong)}",
        "",
        "These results support using printed labels as alignment and routing evidence, but "
        "the low median and OCR-derived slugs mean they should not be treated as exact "
        "transcription ground truth.",
        "",
        "## Lowest-scoring Examples",
        "",
    ]
    for row in low_matches:
        text = " ".join(str(row.get("text", "")).split())
        lines.append(
            f"- score={float(row.get('score', 0)):.1f}: "
            f"`{text[:100]}` -> `{row.get('field_id', '')}`"
        )
    lines.extend(
        [
            "",
            "## Use in POC1",
            "",
            "Use the header marker and high-scoring printed-label matches as structural "
            "quality checks. Keep the three-engine consensus report for crop-level OCR "
            "confidence. Neither check establishes handwritten transcription accuracy, "
            "but together they distinguish routing/label failures from uncertain ink reads.",
            "",
        ]
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote printed-reference report to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())