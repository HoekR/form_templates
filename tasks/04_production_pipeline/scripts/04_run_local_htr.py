#!/usr/bin/env python3
"""POC1 Step 4: compare TrOCR and Kraken on extracted table crops."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import cv2

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data_io import save_semi_structured
from scripts.bbox_crops_trocr import crop_ink_fraction, load_trocr_model, transcribe_crop


def load_records(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def resolve_crop_path(crop_path: str, manifest_path: Path) -> Path:
    candidate = Path(crop_path)
    candidates = (
        candidate,
        manifest_path.parent / candidate,
        REPO_ROOT / candidate,
    )
    return next((path for path in candidates if path.exists()), candidate)


def run_kraken(crop_path: Path, model_path: Path, device: str, temp_dir: Path) -> str:
    kraken = shutil.which("kraken")
    if kraken is None:
        raise FileNotFoundError("kraken executable is not on PATH")
    output_path = temp_dir / f"{crop_path.stem}.txt"
    subprocess.run(
        [
            kraken, "-d", device, "-i", str(crop_path), str(output_path),
            "ocr", "-m", str(model_path), "--no-segmentation",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return output_path.read_text(encoding="utf-8").strip()


def run_tesseract(crop_path: Path) -> str:
    tesseract = shutil.which("tesseract")
    if tesseract is None:
        raise FileNotFoundError("tesseract executable is not on PATH")
    result = subprocess.run(
        [tesseract, str(crop_path), "stdout", "-l", "eng", "--psm", "7"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def preprocess_ink(crop: Any, mode: str) -> Any:
    """Apply one named preprocessing mode without changing crop geometry."""
    if len(crop.shape) == 3:
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    else:
        gray = crop
    if mode == "raw":
        return crop
    if mode == "grayscale":
        return gray
    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8))
    contrast = clahe.apply(gray)
    if mode == "clahe":
        return contrast
    if mode == "clahe_otsu":
        return cv2.threshold(contrast, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    raise ValueError(f"Unknown preprocessing mode: {mode}")


def process_manifest(
    manifest_path: Path,
    out_path: Path,
    *,
    kraken_model: Path,
    trocr_model: str,
    trocr_device: str,
    kraken_device: str,
    preprocessing: str = "raw",
    ink_enhance: bool | None = None,
    limit: int | None = None,
    min_ink_fraction: float = 0.002,
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    if ink_enhance is not None:
        preprocessing = "clahe_otsu" if ink_enhance else "raw"
    records = [record for record in load_records(manifest_path) if record.get("status") == "extracted"]
    if limit is not None:
        records = records[:limit]

    processor = model = model_device = None
    if not dry_run:
        processor, model, model_device = load_trocr_model(trocr_model, trocr_device)

    outputs: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="poc1_kraken_") as temp_dir_name:
        temp_dir = Path(temp_dir_name)
        for index, record in enumerate(records, start=1):
            output = dict(record)
            crop_path = resolve_crop_path(record["crop_path"], manifest_path)
            crop = cv2.imread(str(crop_path))
            output["crop_path"] = str(crop_path)
            output["trocr_transcription"] = ""
            output["kraken_transcription"] = ""
            output["tesseract_transcription"] = ""
            output["trocr_model"] = trocr_model
            output["trocr_device"] = trocr_device or "auto"
            output["kraken_model"] = str(kraken_model)
            output["kraken_device"] = kraken_device
            output["preprocessing"] = preprocessing
            output["tesseract_language"] = "eng"
            output["tesseract_psm"] = 7
            output["tesseract_runtime_seconds"] = None
            output["trocr_runtime_seconds"] = None
            output["kraken_runtime_seconds"] = None
            output["htr_status"] = "pending"

            if crop is None or crop.size == 0:
                output["htr_status"] = "unreadable_crop"
            else:
                output["ink_fraction"] = crop_ink_fraction(crop)
                if crop.shape[1] < 8 or crop.shape[0] < 8:
                    output["htr_status"] = "invalid_crop"
                elif output["ink_fraction"] < min_ink_fraction:
                    output["htr_status"] = "empty_crop"
                elif dry_run:
                    output["htr_status"] = "would_transcribe"
                else:
                    engine_crop = preprocess_ink(crop, preprocessing)
                    engine_crop_path = crop_path
                    if preprocessing != "raw":
                        engine_crop_path = temp_dir / f"enhanced_{index:04d}_{crop_path.name}"
                        cv2.imwrite(str(engine_crop_path), engine_crop)
                    started = time.perf_counter()
                    output["tesseract_transcription"] = run_tesseract(engine_crop_path)
                    output["tesseract_runtime_seconds"] = time.perf_counter() - started

                    started = time.perf_counter()
                    output["trocr_transcription"] = transcribe_crop(
                        engine_crop, processor, model, model_device,
                    )
                    output["trocr_runtime_seconds"] = time.perf_counter() - started

                    started = time.perf_counter()
                    output["kraken_transcription"] = run_kraken(
                        engine_crop_path, kraken_model, kraken_device, temp_dir,
                    )
                    output["kraken_runtime_seconds"] = time.perf_counter() - started
                    output["htr_status"] = "transcribed"
            outputs.append(output)
            print(f"[{index}/{len(records)}] {output['htr_status']} {crop_path.name}")

    save_semi_structured(
        outputs,
        logical_name=None,
        out_path=out_path,
        parent_sources=[str(manifest_path), str(kraken_model)],
        description="Tesseract, TrOCR, and Kraken comparison on dynamic-table answer crops",
        script=__file__,
    )
    print(f"Wrote {len(outputs)} HTR records to {out_path}")
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--kraken-model", type=Path, required=True)
    parser.add_argument("--trocr-model", default="microsoft/trocr-base-handwritten")
    parser.add_argument("--trocr-device", default=None)
    parser.add_argument("--kraken-device", default="cpu")
    parser.add_argument(
        "--preprocessing",
        choices=("raw", "grayscale", "clahe", "clahe_otsu"),
        default="raw",
        help="Crop preprocessing mode shared by the three engines.",
    )
    parser.add_argument(
        "--ink-enhance",
        action="store_true",
        help="Deprecated alias for --preprocessing clahe_otsu.",
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--min-ink-fraction", type=float, default=0.002)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    process_manifest(
        args.manifest,
        args.out,
        kraken_model=args.kraken_model,
        trocr_model=args.trocr_model,
        trocr_device=args.trocr_device,
        kraken_device=args.kraken_device,
        preprocessing="clahe_otsu" if args.ink_enhance else args.preprocessing,
        limit=args.limit,
        min_ink_fraction=args.min_ink_fraction,
        dry_run=args.dry_run,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())