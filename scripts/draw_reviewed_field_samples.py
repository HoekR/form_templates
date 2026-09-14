#!/usr/bin/env python3
"""Draw reviewed canonical fields on ground-truth and held-out D.1 scans."""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from data_io import resolve
from prototype_alignment import align_image, compute_homography


PAGE_PATTERN = re.compile(r"_D1_page(?P<page>[12])(?:_|\.)")


def page_id(path: Path) -> str | None:
    match = PAGE_PATTERN.search(path.name)
    return f"D1-{match.group('page')}" if match else None


def image_files(root: Path, page: str) -> list[Path]:
    return sorted(path for path in root.rglob("*.png") if page_id(path) == page)


def outside_page_one_files(source_root: Path, predictions_path: Path, excluded: set[Path]) -> list[Path]:
    segments: dict[str, tuple[str, int]] = {}
    with predictions_path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            if row.get("predicted_document_type", "").strip() != "D.1":
                continue
            segment_id = row.get("predicted_segment_id", "").strip()
            pdf_name = row.get("pdf_name", "").strip()
            try:
                page_number = int(row.get("page_num", ""))
            except ValueError:
                continue
            if not segment_id or not pdf_name:
                continue
            current = segments.get(segment_id)
            if current is None or page_number < current[1]:
                segments[segment_id] = (pdf_name, page_number)

    candidates = []
    for pdf_name, page_number in sorted(segments.values()):
        image_path = source_root / pdf_name / f"{pdf_name}_page_{page_number:04d}.png"
        if image_path.exists() and image_path.resolve() not in excluded:
            candidates.append(image_path)
    return candidates


def normalize_image(image_path: Path, reference: np.ndarray) -> tuple[np.ndarray, str]:
    image = cv2.imread(str(image_path))
    if image is None:
        raise RuntimeError(f"Could not read image: {image_path}")
    homography, metrics = compute_homography(image, reference)
    if homography is not None and metrics.get("success"):
        return align_image(image, reference, homography), "sift_homography"
    height, width = reference.shape[:2]
    return cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA), "resize_fallback"


def draw_fields(image: np.ndarray, fields: list[dict[str, Any]], output_path: Path) -> int:
    height, width = image.shape[:2]
    overlay = image.copy()
    drawn = 0
    for index, field in enumerate(fields, start=1):
        bbox = field.get("bbox_px") or {}
        if not all(key in bbox for key in ("x", "y", "w", "h")):
            continue
        x0 = max(0, min(width - 1, int(bbox["x"])))
        y0 = max(0, min(height - 1, int(bbox["y"])))
        x1 = max(x0 + 1, min(width, x0 + int(bbox["w"])))
        y1 = max(y0 + 1, min(height, y0 + int(bbox["h"])))
        color = (0, 180, 255)
        cv2.rectangle(overlay, (x0, y0), (x1, y1), color, -1)
        label = f"{index:02d}"
        baseline_y = max(18, y0)
        text_width = min(width - x0, 34)
        cv2.rectangle(image, (x0, baseline_y - 18), (x0 + text_width, baseline_y), (30, 30, 30), -1)
        cv2.putText(
            image,
            label,
            (x0 + 4, baseline_y - 4),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        drawn += 1
    cv2.addWeighted(overlay, 0.22, image, 0.78, 0, image)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(output_path), image):
        raise RuntimeError(f"Could not write overlay: {output_path}")
    return drawn


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, default=root / "data/templates/form_d1_canonical.json")
    parser.add_argument("--ground-truth", type=Path, default=root / "data/ground_truth/images")
    parser.add_argument("--outside", type=Path, default=None, help="Source image root; defaults to source_pdf_pages_png.")
    parser.add_argument("--predictions", type=Path, default=None, help="D.1 classification TSV; defaults to predictions_tsv.")
    parser.add_argument("--reference", type=Path, default=None, help="Master D1-1 image; defaults to the first ground-truth image.")
    parser.add_argument("--out", type=Path, default=root / "output/review_reports/field_samples")
    parser.add_argument("--n", type=int, default=3, help="Number of page-one images from each pool.")
    args = parser.parse_args()

    outside_root = args.outside or Path(resolve("source_pdf_pages_png"))
    template = json.loads(args.template.read_text(encoding="utf-8"))
    fields = template["pages"].get("D1-1", [])
    ground_truth_paths = image_files(args.ground_truth, "D1-1")[: args.n]
    reference_path = args.reference or (ground_truth_paths[0] if ground_truth_paths else None)
    if reference_path is None:
        raise RuntimeError("No ground-truth D1-1 image available for the normalization reference")
    reference = cv2.imread(str(reference_path))
    if reference is None:
        raise RuntimeError(f"Could not read normalization reference: {reference_path}")
    excluded = {path.resolve() for path in image_files(args.ground_truth, "D1-1")}
    predictions_path = args.predictions or Path(resolve("predictions_tsv"))
    outside_paths = outside_page_one_files(outside_root, predictions_path, excluded)[: args.n]

    records: list[dict[str, Any]] = []
    for sample_type, paths in (("ground_truth", ground_truth_paths), ("outside_ground_truth", outside_paths)):
        for path in paths:
            output_path = args.out / sample_type / f"{path.stem}__fields.png"
            normalized_image, normalization_method = normalize_image(path, reference)
            field_count = draw_fields(normalized_image, fields, output_path)
            records.append({
                "sample_type": sample_type,
                "source_image": str(path),
                "output_image": str(output_path),
                "form_page": "D1-1",
                "field_count": field_count,
                "normalization_method": normalization_method,
                "reference_image": str(reference_path),
            })

    args.out.mkdir(parents=True, exist_ok=True)
    manifest_path = args.out / "samples.jsonl"
    with manifest_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"ground_truth_samples={len(ground_truth_paths)}")
    print(f"outside_samples={len(outside_paths)}")
    print(f"fields_per_sample={len(fields)}")
    print(f"wrote={args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())