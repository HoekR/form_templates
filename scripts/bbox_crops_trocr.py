from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from data_io import save_semi_structured


def load_trocr_model(model_name: str, device_name: str | None = None):
    import torch
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel

    if device_name is None:
        device_name = "mps" if torch.backends.mps.is_available() else "cpu"
    device = torch.device(device_name)

    print(f"Loading TrOCR model on {device}...")
    processor = TrOCRProcessor.from_pretrained(model_name)
    model: Any = VisionEncoderDecoderModel.from_pretrained(model_name)
    model.to(device)
    model.eval()
    return processor, model, device


def preprocess_crop_for_trocr(cv2_crop: np.ndarray) -> Image.Image:
    """Convert an OpenCV crop to lightly enhanced RGB PIL.Image for TrOCR."""
    if len(cv2_crop.shape) == 3:
        gray = cv2.cvtColor(cv2_crop, cv2.COLOR_BGR2GRAY)
    else:
        gray = cv2_crop

    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)

    rgb_crop = cv2.cvtColor(enhanced, cv2.COLOR_GRAY2RGB)
    return Image.fromarray(rgb_crop)


def crop_ink_fraction(cv2_crop: np.ndarray) -> float:
    if len(cv2_crop.shape) == 3:
        gray = cv2.cvtColor(cv2_crop, cv2.COLOR_BGR2GRAY)
    else:
        gray = cv2_crop
    _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return float(np.count_nonzero(ink) / max(ink.size, 1))


def transcribe_crop(cv2_crop: np.ndarray, processor: Any, model: Any, device: Any) -> str:
    import torch

    pil_crop = preprocess_crop_for_trocr(cv2_crop)
    pixel_values = processor(images=pil_crop, return_tensors="pt").pixel_values.to(device)

    with torch.inference_mode():
        generated_ids = model.generate(pixel_values)

    return processor.batch_decode(generated_ids, skip_special_tokens=True)[0]


def load_crop_records(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def process_crop_manifest(
    crops_jsonl: Path,
    *,
    out_path: Path,
    model_name: str = "microsoft/trocr-base-handwritten",
    device_name: str | None = None,
    limit: int | None = None,
    min_ink_fraction: float = 0.002,
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    records = load_crop_records(crops_jsonl)
    if limit is not None:
        records = records[:limit]

    processor = model = device = None
    if not dry_run:
        processor, model, device = load_trocr_model(model_name, device_name)

    outputs: list[dict[str, Any]] = []
    for idx, record in enumerate(records, start=1):
        crop_path = Path(record["crop_path"])
        if not crop_path.is_absolute():
            crop_path = crops_jsonl.parent.parent.parent / crop_path

        crop = cv2.imread(str(crop_path))
        output = dict(record)
        output["ocr_model"] = model_name
        output["ocr_status"] = "pending"
        output["transcription"] = ""

        if crop is None or crop.size == 0:
            output["ocr_status"] = "unreadable_crop"
            outputs.append(output)
            continue

        ink_fraction = crop_ink_fraction(crop)
        output["crop_width_px"] = int(crop.shape[1])
        output["crop_height_px"] = int(crop.shape[0])
        output["ink_fraction"] = ink_fraction

        if ink_fraction < min_ink_fraction:
            output["ocr_status"] = "empty_crop"
            outputs.append(output)
            print(f"[{idx}/{len(records)}] empty {record.get('logical_id')}::{record.get('field_id')} ink={ink_fraction:.4f}")
            continue

        if dry_run:
            output["ocr_status"] = "would_transcribe"
        else:
            output["transcription"] = transcribe_crop(crop, processor, model, device)
            output["ocr_status"] = "transcribed"
        outputs.append(output)
        print(f"[{idx}/{len(records)}] {output['ocr_status']} {record.get('logical_id')}::{record.get('field_id')} -> {output['transcription']}")

    save_semi_structured(
        outputs,
        logical_name=None,
        out_path=out_path,
        parent_sources=[str(crops_jsonl)],
        description="TrOCR transcriptions for template field crops",
        script="scripts/bbox_crops_trocr.py",
    )
    print(f"Wrote {len(outputs)} OCR records to {out_path}")
    return outputs


def process_aligned_form(aligned_image_path: str, template_json_path: str) -> dict[str, str]:
    processor, model, device = load_trocr_model("microsoft/trocr-base-handwritten")
    img = cv2.imread(aligned_image_path)
    if img is None:
        raise FileNotFoundError(f"Could not read aligned image: {aligned_image_path}")
    img_h, img_w = img.shape[:2]

    with open(template_json_path, "r", encoding="utf-8") as f:
        template = json.load(f)

    results: dict[str, str] = {}

    for field in template["fields"]:
        field_name = field.get("name") or field.get("field_id")
        x, y, w, h = field.get("bbox_px") or field.get("bbox")

        pad = 4
        x1 = max(0, x - pad)
        y1 = max(0, y - pad)
        x2 = min(img_w, x + w + pad)
        y2 = min(img_h, y + h + pad)

        crop = img[y1:y2, x1:x2]

        if crop.size == 0:
            continue

        transcription = transcribe_crop(crop, processor, model, device)

        question = field.get("question_text", field_name)
        results[question] = transcription
        print(f"[{question}] -> {transcription}")

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Run TrOCR on exported field crops.")
    parser.add_argument("--crops-jsonl", default="output/crops_for_htr/crops.jsonl")
    parser.add_argument("--out", default="output/crops_for_htr/trocr_transcriptions.jsonl")
    parser.add_argument("--model", default="microsoft/trocr-base-handwritten")
    parser.add_argument("--device", default=None, help="Override device, e.g. mps or cpu")
    parser.add_argument("--limit", type=int, default=None, help="Limit records for smoke testing")
    parser.add_argument("--min-ink-fraction", type=float, default=0.002)
    parser.add_argument("--dry-run", action="store_true", help="Classify empty crops without loading TrOCR")
    args = parser.parse_args()

    process_crop_manifest(
        Path(args.crops_jsonl),
        out_path=Path(args.out),
        model_name=args.model,
        device_name=args.device,
        limit=args.limit,
        min_ink_fraction=args.min_ink_fraction,
        dry_run=args.dry_run,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())