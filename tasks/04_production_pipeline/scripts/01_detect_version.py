#!/usr/bin/env python3
"""POC1 Step 1: detect Model 56 D.1 pages from the printed model-number footer.

Scope is deliberately limited to Model 56 for now; Model 51 detection is out of
scope for this PoC step. Reads a footer ROI of a raw, unaligned scan, OCRs it,
and matches literal "Model 56" text or the `'56` suffix rule documented in
docs/wisdom/form-variant-before-alignment.md. Page 2 of a dossier inherits the
variant detected on page 1 when its own ROI does not yield a match.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image

try:
    import pytesseract
except Exception:
    pytesseract = None

REPO_ROOT = Path(__file__).resolve().parents[3]
VARIANTS_PATH = REPO_ROOT / "data/templates/form_d1_variants.json"

# Pre-alignment heuristic ROI on the raw scan, narrowed to the proportion of the
# reviewed post-alignment model_number bbox_px (x:52,y:1690,w:210,h:38 on the
# 1240x1755 canonical canvas), with slack for pre-alignment skew.
ROI_Y_RANGE = (0.94, 1.00)
ROI_X_RANGE = (0.00, 0.25)

PAGE_PATTERN = re.compile(r"^(?P<dossier>.+)_p\d+_D1_page(?P<page>\d)$")
MODEL_56_TEXT_PATTERN = re.compile(r"model\s*56", re.IGNORECASE)
MODEL_56_SUFFIX_PATTERN = re.compile(r"'56\b")


def load_variants(path: Path = VARIANTS_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def crop_roi(image_path: Path) -> Image.Image:
    with Image.open(image_path) as im:
        width, height = im.size
        box = (
            int(ROI_X_RANGE[0] * width),
            int(ROI_Y_RANGE[0] * height),
            int(ROI_X_RANGE[1] * width),
            int(ROI_Y_RANGE[1] * height),
        )
        return im.crop(box).convert("L")


def ocr_roi(crop: Image.Image, tmp_dir: Path, index: int) -> str:
    if pytesseract is not None:
        return pytesseract.image_to_string(crop, lang="eng").strip()
    if shutil.which("tesseract") is not None:
        tmp_path = tmp_dir / f"roi_{index}.png"
        crop.save(tmp_path)
        try:
            result = subprocess.run(
                ["tesseract", str(tmp_path), "stdout", "-l", "eng"],
                check=True,
                capture_output=True,
            )
            return result.stdout.decode("utf-8", errors="ignore").strip()
        finally:
            tmp_path.unlink(missing_ok=True)
    return ""


def dossier_key(image_path: Path) -> tuple[str, int] | None:
    match = PAGE_PATTERN.match(image_path.stem)
    if not match:
        return None
    return match.group("dossier"), int(match.group("page"))


def detect_variant(ocr_text: str, variants: dict[str, Any]) -> str | None:
    """Model 56 only; other variants are left unknown for this PoC step."""
    if "Model 56" not in variants["variants"]:
        return None
    if MODEL_56_TEXT_PATTERN.search(ocr_text) or MODEL_56_SUFFIX_PATTERN.search(ocr_text):
        return "Model 56"
    return None


def route_images(image_paths: list[Path], variants: dict[str, Any], tmp_dir: Path) -> list[dict[str, Any]]:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    by_dossier: dict[str, dict[int, dict[str, Any]]] = {}

    for index, image_path in enumerate(image_paths):
        key = dossier_key(image_path)
        crop = crop_roi(image_path)
        ocr_text = ocr_roi(crop, tmp_dir, index)
        detected = detect_variant(ocr_text, variants)
        record = {
            "image": image_path.name,
            "dossier": key[0] if key else None,
            "page": key[1] if key else None,
            "ocr_text": ocr_text,
            "detected_variant": detected,
            "assigned_variant": detected,
            "assignment_source": "ocr" if detected else None,
        }
        records.append(record)
        if key:
            by_dossier.setdefault(key[0], {})[key[1]] = record

    for pages in by_dossier.values():
        for page in sorted(pages):
            record = pages[page]
            if record["assigned_variant"]:
                continue
            previous = pages.get(page - 1)
            if previous and previous["assigned_variant"]:
                record["assigned_variant"] = previous["assigned_variant"]
                record["assignment_source"] = "inherited_from_page_1"

    for record in records:
        variant = record["assigned_variant"]
        record["assigned_template"] = variants["variants"][variant]["template"] if variant else None

    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="+", type=Path, help="Raw, unaligned scan image paths")
    parser.add_argument("--out", type=Path, default=Path("output/poc1_model_version_routing.jsonl"))
    parser.add_argument(
        "--tmp-dir",
        type=Path,
        default=Path("output/ocr_tmp/poc1_model_version"),
        help="Scratch directory for tesseract-cli crops",
    )
    args = parser.parse_args()

    variants = load_variants()
    records = route_images(args.images, variants, args.tmp_dir)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"{'image':<55} {'variant':<10} {'source':<22} ocr_text")
    for record in records:
        print(
            f"{record['image']:<55} "
            f"{str(record['assigned_variant']):<10} "
            f"{str(record['assignment_source']):<22} "
            f"{record['ocr_text']!r}"
        )
    print(f"\nWrote {len(records)} routing records to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
