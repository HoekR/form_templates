#!/usr/bin/env python3
"""POC1 Step 3: dynamic dependants-table extraction (grid removal + centroid matching).

Scope is Model 56 only. Aligns a raw scan with the same SIFT reference used in
Step 2, crops the already-reviewed `15_dependants_table` region (fixed/table
geometry from data/templates/form_d1_model_56.json), removes the printed grid,
and groups ink blobs into columns by detecting the table's own vertical rule
lines. Rows are grouped by clustering word y-centers (the table's horizontal
rules do not span the full table width, so line-based row detection is not
reliable here); the row-gap threshold is derived from the median word height
per scan rather than a fixed constant.

The printed column-header text spans a variable number of the topmost rows
(observed: 2 rows on the Boesten scan), so header rows are classified from
row-wide OCR (matching a generic table-header vocabulary) rather than by
excluding a fixed row count. Header text is also OCR'd per column to derive a
human-readable column label instead of a bare index.
"""
from __future__ import annotations

import argparse
import json
import shutil
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.prototype_alignment import compute_homography

DEFAULT_REFERENCE = REPO_ROOT / "data/ground_truth/images/a2478-abeling-j-a-1423039_p0006_D1_page1.png"
DEFAULT_TEMPLATE = REPO_ROOT / "data/templates/form_d1_model_56.json"
TABLE_FIELD_ID = "15_dependants_table"

MIN_BLOB_WIDTH = 8
MIN_BLOB_HEIGHT = 8
CROP_PADDING = 4
LINE_MIN_FRACTION = 0.5  # fraction of table height a column must cover to count as a grid rule
ROW_GAP_FACTOR = 0.7  # row-gap threshold as a multiple of the median word height
WORD_DILATE_KERNEL = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 5))
# Master-aligned boundaries used when faint scan lines prevent reliable detection.
REFERENCE_COLUMN_BOUNDARIES = (0, 155, 528, 608, 759, 912, 1138)
MIN_DETECTED_INTERNAL_BOUNDARIES = 4
HEADER_KEYWORDS = {
    "name", "date", "birth", "sex", "relationship", "occupation",
    "accompanying", "remarks", "age", "marital", "status", "dependant",
    "dependants", "particulars", "naam", "geboorte", "geslacht",
    "betrekking", "beroep", "meisjesnaam", "begeleiden",
}


def load_table_bbox(template_path: Path) -> dict[str, int]:
    template = json.loads(template_path.read_text(encoding="utf-8"))
    for region in template["regions"]["D1-1"]:
        if region["field_id"] == TABLE_FIELD_ID:
            return region["bbox_px"]
    raise KeyError(f"{TABLE_FIELD_ID} not found in {template_path}")


def remove_table_grid(table_crop: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Returns (ink_only_mask, vertical_grid_mask, horizontal_grid_mask)."""
    gray = cv2.cvtColor(table_crop, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    kernel_h = cv2.getStructuringElement(cv2.MORPH_RECT, (30, 1))
    kernel_v = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 30))
    horizontal = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel_h)
    vertical = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel_v)
    grid = cv2.add(horizontal, vertical)

    grid_mask = cv2.dilate(grid, np.ones((3, 3), np.uint8), iterations=1)
    ink_only = thresh.copy()
    ink_only[grid_mask > 0] = 0
    return ink_only, vertical, horizontal


def detect_column_boundaries(vertical_mask: np.ndarray, min_fraction: float = LINE_MIN_FRACTION) -> list[int]:
    height, width = vertical_mask.shape
    col_ink = (vertical_mask > 0).sum(axis=0)
    threshold = min_fraction * height
    line_cols = np.where(col_ink >= threshold)[0]
    if line_cols.size == 0:
        return [0, width]

    clusters: list[list[int]] = [[int(line_cols[0])]]
    for col in line_cols[1:]:
        if col - clusters[-1][-1] <= 3:
            clusters[-1].append(int(col))
        else:
            clusters.append([int(col)])
    centers = [int(np.mean(cluster)) for cluster in clusters]

    boundaries = sorted({0, width, *centers})
    return boundaries


def choose_column_boundaries(vertical_mask: np.ndarray) -> list[int]:
    detected = detect_column_boundaries(vertical_mask)
    internal_count = len(detected) - 2
    if internal_count >= MIN_DETECTED_INTERNAL_BOUNDARIES:
        return detected
    width = vertical_mask.shape[1]
    scale = width / REFERENCE_COLUMN_BOUNDARIES[-1]
    return [round(boundary * scale) for boundary in REFERENCE_COLUMN_BOUNDARIES]


def boundary_index(center: float, boundaries: list[int]) -> int:
    for idx in range(len(boundaries) - 1):
        if boundaries[idx] <= center < boundaries[idx + 1]:
            return idx
    return len(boundaries) - 2


def cluster_rows(words: list[dict[str, Any]]) -> float:
    """Assigns row_idx in place by y-center gaps; returns the gap threshold used."""
    if not words:
        return 0.0
    ordered = sorted(words, key=lambda word: word["y"] + word["h"] / 2.0)
    median_height = statistics.median(word["h"] for word in ordered)
    gap_threshold = max(6.0, ROW_GAP_FACTOR * median_height)

    row_idx = 0
    prev_y_center: float | None = None
    for word in ordered:
        y_center = word["y"] + word["h"] / 2.0
        if prev_y_center is not None and (y_center - prev_y_center) > gap_threshold:
            row_idx += 1
        word["row_idx"] = row_idx
        prev_y_center = y_center
    return gap_threshold


def extract_words(
    table_crop: np.ndarray,
    ink_mask: np.ndarray,
    col_boundaries: list[int],
) -> tuple[list[dict[str, Any]], float]:
    merged = cv2.dilate(ink_mask, WORD_DILATE_KERNEL, iterations=1)
    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    words: list[dict[str, Any]] = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if w < MIN_BLOB_WIDTH or h < MIN_BLOB_HEIGHT:
            continue
        x_center = x + w / 2.0
        col_idx = boundary_index(x_center, col_boundaries)
        crop_x1 = max(0, x - CROP_PADDING)
        crop_y1 = max(0, y - CROP_PADDING)
        crop_x2 = min(table_crop.shape[1], x + w + CROP_PADDING)
        crop_y2 = min(table_crop.shape[0], y + h + CROP_PADDING)
        words.append({
            "col_idx": col_idx,
            "x": int(x),
            "y": int(y),
            "w": int(w),
            "h": int(h),
            "crop": table_crop[crop_y1:crop_y2, crop_x1:crop_x2],
        })
    gap_threshold = cluster_rows(words)
    return sorted(words, key=lambda word: (word["row_idx"], word["col_idx"])), gap_threshold


def ocr_image(image: np.ndarray, tmp_dir: Path, tag: str, psm: int = 6) -> str:
    if shutil.which("tesseract") is None:
        return ""
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = tmp_dir / f"ocr_{tag}.png"
    cv2.imwrite(str(tmp_path), image)
    try:
        result = subprocess.run(
            ["tesseract", str(tmp_path), "stdout", "-l", "eng", "--psm", str(psm)],
            check=True,
            capture_output=True,
        )
        return result.stdout.decode("utf-8", errors="ignore").strip()
    finally:
        tmp_path.unlink(missing_ok=True)


def row_matches_header_vocabulary(ocr_text: str) -> bool:
    normalized = ocr_text.lower()
    return bool(normalized.strip()) and any(keyword in normalized for keyword in HEADER_KEYWORDS)


def classify_header_rows(rows: list[dict[str, Any]]) -> set[int]:
    """Find the contiguous header run after any empty leading contour rows."""
    header_rows: set[int] = set()
    started = False
    for row in rows:
        matches = row_matches_header_vocabulary(row["row_wide_ocr"])
        if matches:
            started = True
            header_rows.add(row["row_idx"])
        elif started or row["row_wide_ocr"].strip():
            break
    return header_rows


def derive_column_labels(
    table_crop: np.ndarray,
    rows: list[dict[str, Any]],
    header_rows: set[int],
    boundaries: list[int],
    tmp_dir: Path,
    tag: str,
) -> dict[int, str]:
    if not header_rows:
        return {idx: "" for idx in range(len(boundaries) - 1)}
    header = [row for row in rows if row["row_idx"] in header_rows]
    y1 = max(0, min(row["y"] for row in header) - CROP_PADDING)
    y2 = min(table_crop.shape[0], max(row["y"] + row["h"] for row in header) + CROP_PADDING)
    labels: dict[int, str] = {}
    for col_idx, (x1, x2) in enumerate(zip(boundaries, boundaries[1:])):
        column_crop = table_crop[y1:y2, max(0, x1 - CROP_PADDING):min(table_crop.shape[1], x2 + CROP_PADDING)]
        labels[col_idx] = ocr_image(column_crop, tmp_dir, f"{tag}_header_col{col_idx}").replace("\n", " ").strip()
    return labels


def process_scan(
    scan_path: Path,
    reference: np.ndarray,
    table_bbox: dict[str, int],
    out_dir: Path,
    tmp_dir: Path,
) -> list[dict[str, Any]]:
    scan = cv2.imread(str(scan_path))
    if scan is None:
        raise FileNotFoundError(scan_path)

    homography, metrics = compute_homography(scan, reference, detector_type="sift")
    if not metrics.get("success") or homography is None:
        return [{"source_image": scan_path.name, "status": "alignment_failed", "alignment_metrics": metrics}]

    canvas_h, canvas_w = reference.shape[:2]
    warped = cv2.warpPerspective(scan, homography, (canvas_w, canvas_h))

    x, y, w, h = table_bbox["x"], table_bbox["y"], table_bbox["w"], table_bbox["h"]
    table_crop = warped[y:y + h, x:x + w]

    ink_mask, vertical_mask, _horizontal_mask = remove_table_grid(table_crop)
    col_boundaries = choose_column_boundaries(vertical_mask)
    words, row_gap_threshold = extract_words(table_crop, ink_mask, col_boundaries)

    by_row: dict[int, list[dict[str, Any]]] = {}
    for word in words:
        by_row.setdefault(word["row_idx"], []).append(word)
    rows: list[dict[str, Any]] = []
    for row_idx in sorted(by_row):
        row_words = by_row[row_idx]
        y1 = max(0, min(word["y"] for word in row_words) - CROP_PADDING)
        y2 = min(table_crop.shape[0], max(word["y"] + word["h"] for word in row_words) + CROP_PADDING)
        row_crop = table_crop[y1:y2, :]
        rows.append({
            "row_idx": row_idx,
            "x": 0,
            "y": y1,
            "w": table_crop.shape[1],
            "h": y2 - y1,
            "row_wide_ocr": ocr_image(row_crop, tmp_dir, f"{scan_path.stem}_row{row_idx}"),
        })

    header_rows = classify_header_rows(rows)
    column_labels = derive_column_labels(
        table_crop, rows, header_rows, col_boundaries, tmp_dir, scan_path.stem,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = [{
        "source_image": scan_path.name,
        "status": "column_labels",
        "column_boundaries": col_boundaries,
        "column_labels": column_labels,
        "header_rows": sorted(header_rows),
        "row_wide_ocr": rows,
    }]
    for index, word in enumerate(words):
        is_header = word["row_idx"] in header_rows
        headers_before = sum(header_row < word["row_idx"] for header_row in header_rows)
        row_idx = word["row_idx"] if is_header else word["row_idx"] - headers_before
        row = next(row for row in rows if row["row_idx"] == word["row_idx"])
        crop_path = out_dir / f"{scan_path.stem}__row{row_idx:03d}_col{word['col_idx']}_{index:03d}.png"
        cv2.imwrite(str(crop_path), word["crop"])
        records.append({
            "source_image": scan_path.name,
            "status": "printed_header" if is_header else "extracted",
            "row_idx": row_idx,
            "col_idx": word["col_idx"],
            "ocr_text": row["row_wide_ocr"],
            "row_wide_ocr": row["row_wide_ocr"],
            "row_bbox_in_table": {"x": row["x"], "y": row["y"], "w": row["w"], "h": row["h"]},
            "bbox_in_table": {"x": word["x"], "y": word["y"], "w": word["w"], "h": word["h"]},
            "crop_path": str(crop_path),
            "column_boundaries": col_boundaries,
            "row_gap_threshold_px": row_gap_threshold,
            "alignment_metrics": metrics,
        })
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="+", type=Path, help="Raw, unaligned Model 56 scan paths")
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--out-dir", type=Path, default=Path("output/poc1_model56_dependants_table"))
    parser.add_argument("--out", type=Path, default=None, help="Manifest JSONL path")
    parser.add_argument(
        "--tmp-dir", type=Path, default=Path("output/ocr_tmp/poc1_table_header"),
        help="Scratch directory for tesseract-cli row and column crops",
    )
    args = parser.parse_args()

    manifest_path = args.out or args.out_dir / "table_words.jsonl"
    reference = cv2.imread(str(args.reference))
    if reference is None:
        raise FileNotFoundError(args.reference)
    table_bbox = load_table_bbox(args.template)

    all_records: list[dict[str, Any]] = []
    for image_path in args.images:
        all_records.extend(process_scan(image_path, reference, table_bbox, args.out_dir, args.tmp_dir))

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8") as handle:
        for record in all_records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    extracted = [r for r in all_records if r["status"] == "extracted"]
    labels = [r for r in all_records if r["status"] == "column_labels"]
    print(f"words_extracted={len(extracted)}")
    for record in labels:
        print(f"{record['source_image']} column_labels={record['column_labels']}")
    print(f"{'source_image':<45} {'row':>4} {'col':>4} {'ocr_text':<20} crop_path")
    for record in extracted:
        print(f"{record['source_image']:<45} {record['row_idx']:>4} {record['col_idx']:>4} {record['ocr_text']:<20} {record['crop_path']}")
    print(f"\nWrote {len(all_records)} records to {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
