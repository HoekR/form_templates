#!/usr/bin/env python3
"""POC2 Step 1: OCR the model-number footer on every D1-1 ground-truth scan and
record the raw text, so the Model 51 vs Model 56 corpus split can be tallied by a
human before any field-geometry OCR-voting is attempted.

Each scan is first perspective-corrected onto a standard 1240x1755 canvas using
detect_page_corners() (reused from review_model_51_variant.py, which finds each
scan's own paper edges and does not need to know the variant).

A fixed-fraction crop of the footer area is not reliable: measured across the
corpus, the footer's vertical position varies from ~80% to ~98% of page height
(scan framing/contour-detection jitter, and forms with more questions push the
footer lower), and a wide-enough band to catch it all also captures fields
16-18's question text and the pale "National Archives of Australia" stamp that
sometimes overlaps the footer line. So this locates the footer line adaptively:
word-level OCR over a generous bottom band finds the line containing "Model" or
a plausible serial number, excludes lines containing watermark words, and crops
tightly around just that line (rejecting the seal/emblem glyph's own bounding
box as a height outlier first — Tesseract measures it far taller than the text,
which previously dragged the crop down into the watermark line beneath it).

Does not assign a variant label itself — see data/templates/form_d1_variants.json
for the known model_number strings ("27940-'51" for Model 51, no "Model" prefix,
versus "Model 56 [seal] NNNNNN-NN"). Surfaces `has_model_keyword` and the raw
text length as weak decision-support signals for a human/downstream matching
step, since Model 51's bare-number footer is much shorter than Model 56's.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytesseract

from data_io import resolve, save_semi_structured
from review_model_51_variant import detect_page_corners, validate_quad

STANDARD_CANVAS_SIZE = (1240, 1755)  # (width, height), matches the ground-truth scan size

FOOTER_BAND_Y_START_FRAC = 0.75  # generous locate-pass band; the tight crop is derived from this
FOOTER_BAND_X_END_FRAC = 0.35
WATERMARK_WORDS = {"national", "archives", "australia", "naa"}
NUMERIC_TOKEN_RE = re.compile(r"\d{3,6}")
LINE_CROP_PAD_X, LINE_CROP_PAD_Y = 20, 6
LINE_CROP_UPSCALE = 2.5


def normalize_page(image: np.ndarray, target_size: tuple[int, int] = STANDARD_CANVAS_SIZE) -> tuple[np.ndarray, dict[str, Any]]:
    """Perspective-correct this scan's own detected paper edges onto a standard canvas.

    When detect_page_corners() finds no reliable border (already cropped tight to the page —
    about 13% of the ground-truth corpus), this is a no-op resize rather than a failure.
    """
    target_width, target_height = target_size
    source_corners, border_detected = detect_page_corners(image)
    target_corners = np.float32(
        [[0, 0], [target_width - 1, 0], [target_width - 1, target_height - 1], [0, target_height - 1]]
    )
    validate_quad(source_corners)
    validate_quad(target_corners)
    matrix = cv2.getPerspectiveTransform(source_corners, target_corners)
    normalized = cv2.warpPerspective(image, matrix, (target_width, target_height))
    return normalized, {
        "source_size": [int(image.shape[1]), int(image.shape[0])],
        "target_size": [target_width, target_height],
        "source_corners": source_corners.round(2).tolist(),
        "border_detected": border_detected,
    }


def _group_words_by_line(data: dict[str, list]) -> dict[tuple[int, int, int], list[dict[str, Any]]]:
    lines: dict[tuple[int, int, int], list[dict[str, Any]]] = {}
    for i, text in enumerate(data["text"]):
        stripped = text.strip()
        if not stripped:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(
            {
                "text": stripped,
                "left": data["left"][i],
                "top": data["top"][i],
                "width": data["width"][i],
                "height": data["height"][i],
            }
        )
    return lines


def locate_footer_line(normalized: np.ndarray) -> tuple[np.ndarray | None, dict[str, Any]]:
    """Find the footer line via word-level OCR on a generous band, then crop tightly
    around just that line. Returns (tight_crop_or_None, band_info)."""
    height, width = normalized.shape[:2]
    band_top = int(FOOTER_BAND_Y_START_FRAC * height)
    band = normalized[band_top:height, 0 : int(FOOTER_BAND_X_END_FRAC * width)]
    data = pytesseract.image_to_data(band, config="--psm 6", output_type=pytesseract.Output.DICT)
    lines = _group_words_by_line(data)

    candidates: list[tuple[tuple[int, float], list[dict[str, Any]]]] = []
    for words in lines.values():
        texts_lower = [w["text"].strip(".,:;'’").lower() for w in words]
        if any(t in WATERMARK_WORDS for t in texts_lower):
            continue
        has_model = any(t == "model" for t in texts_lower)
        has_numeric = any(NUMERIC_TOKEN_RE.search(t) for t in texts_lower)
        if not (has_model or has_numeric):
            continue
        # Reject outlier-height tokens (e.g. the seal/emblem glyph, which Tesseract
        # sometimes measures far taller than the surrounding text) before computing
        # the box, so a mis-measured icon bbox can't drag the crop into a line below it.
        heights = sorted(w["height"] for w in words)
        median_height = heights[len(heights) // 2]
        core_words = [w for w in words if w["height"] <= 2.0 * median_height] or words
        avg_height = sum(w["height"] for w in core_words) / len(core_words)
        candidates.append(((2 if has_model else 1, -avg_height), core_words))

    band_info = {"band_top": band_top, "band_size": [band.shape[1], band.shape[0]]}
    if not candidates:
        return None, band_info

    words = max(candidates, key=lambda c: c[0])[1]
    left = max(0, min(w["left"] for w in words) - LINE_CROP_PAD_X)
    top = max(0, min(w["top"] for w in words) - LINE_CROP_PAD_Y) + band_top
    right = min(band.shape[1], max(w["left"] + w["width"] for w in words) + LINE_CROP_PAD_X)
    bottom = min(band.shape[0], max(w["top"] + w["height"] for w in words) + LINE_CROP_PAD_Y) + band_top
    return normalized[top:bottom, left:right], {**band_info, "line_bbox": {"x": left, "y": top, "w": right - left, "h": bottom - top}}


def normalize_text(raw: str) -> str:
    return re.sub(r"\s+", " ", raw).strip()


def classify_scans(image_paths: list[Path], crop_dir: Path | None) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in image_paths:
        image = cv2.imread(str(path))
        normalized, dewarp_info = normalize_page(image)
        tight_crop, locate_info = locate_footer_line(normalized)

        footer_line_located = tight_crop is not None
        if footer_line_located:
            upscaled = cv2.resize(tight_crop, None, fx=LINE_CROP_UPSCALE, fy=LINE_CROP_UPSCALE, interpolation=cv2.INTER_CUBIC)
            raw_text = pytesseract.image_to_string(upscaled, config="--psm 7")
            crop_to_save = tight_crop
        else:
            # Safe fallback: OCR the whole generous band so the scan isn't silently dropped,
            # flagged with footer_line_located=False for lower-confidence downstream handling.
            band_top = locate_info["band_top"]
            band = normalized[band_top:, 0 : int(FOOTER_BAND_X_END_FRAC * normalized.shape[1])]
            raw_text = pytesseract.image_to_string(band, config="--psm 6")
            crop_to_save = band

        crop_path = None
        if crop_dir is not None:
            crop_dir.mkdir(parents=True, exist_ok=True)
            crop_path = crop_dir / f"{path.stem}_model_number_roi.png"
            cv2.imwrite(str(crop_path), crop_to_save)

        text_normalized = normalize_text(raw_text)
        records.append(
            {
                "source": path.name,
                "border_detected": dewarp_info["border_detected"],
                "dewarp": dewarp_info,
                "footer_line_located": footer_line_located,
                "locate_info": locate_info,
                "roi_text_raw": raw_text,
                "roi_text_normalized": text_normalized,
                "roi_text_length": len(text_normalized),
                "has_model_keyword": bool(re.search(r"\bmodel\b", text_normalized, re.IGNORECASE)),
                "roi_crop_path": str(crop_path) if crop_path else None,
            }
        )
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--save-crops",
        action="store_true",
        help="Also save each footer crop under output/review_reports/model_number_crops/ for visual spot-checking.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only process the first N D1-1 scans (for a quick smoke test).",
    )
    args = parser.parse_args()

    gt_dir = resolve("ground_truth_images")
    image_paths = sorted(gt_dir.glob("*_D1_page1.png"))
    if args.limit:
        image_paths = image_paths[: args.limit]

    crop_dir = Path("output/review_reports/model_number_crops") if args.save_crops else None
    records = classify_scans(image_paths, crop_dir)

    not_located = 0
    for record in records:
        if not record["footer_line_located"]:
            not_located += 1
        print(
            f"{record['source']} (located={record['footer_line_located']}, "
            f"has_model={record['has_model_keyword']}, len={record['roi_text_length']}): "
            f"{record['roi_text_normalized']!r}"
        )

    save_semi_structured(
        records,
        logical_name="form_variant_classification",
        parent_sources=[str(p) for p in image_paths],
        description="Adaptively-located, watermark-excluded OCR text from each D1-1 ground-truth scan's model-number footer line",
        script=__file__,
    )
    print(f"\nWrote {len(records)} records to output/form_variant_classification.jsonl ({not_located} scans had no footer line located; used the wide-band fallback crop)")


if __name__ == "__main__":
    main()
