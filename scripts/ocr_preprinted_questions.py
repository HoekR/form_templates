#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

try:
    from PIL import Image
except Exception:
    Image = None

try:
    import pytesseract
except Exception:
    pytesseract = None


def slugify(s: str) -> str:
    s = s.lower()
    s = re.sub(r"[^a-z0-9\s-]", "", s)
    s = re.sub(r"[\s-]+", " ", s).strip()
    return s.replace(" ", "_")


def load_candidates(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(path)
    items = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            items.append(json.loads(line))
    return items


def crop_image(img_path: Path, px: dict[str, int]) -> 'Image.Image' | None:
    if not Image:
        return None
    try:
        with Image.open(img_path) as im:
            w, h = im.size
            x = max(0, int(px.get("x", 0)))
            y = max(0, int(px.get("y", 0)))
            pw = int(px.get("w", 0))
            ph = int(px.get("h", 0))
            if pw <= 0 or ph <= 0:
                return None
            x2 = min(w, x + pw)
            y2 = min(h, y + ph)
            return im.crop((x, y, x2, y2)).convert("L")
    except Exception:
        return None


def percent_to_px(raw: dict[str, Any], img_path: Path) -> dict[str, int] | None:
    if not Image or not img_path or not img_path.exists():
        return None
    try:
        x = float(raw.get("x"))
        y = float(raw.get("y"))
        w = float(raw.get("width"))
        h = float(raw.get("height"))
    except Exception:
        return None
    try:
        with Image.open(img_path) as im:
            img_w, img_h = im.size
    except Exception:
        return None
    px_w = int(round(w / 100.0 * img_w))
    px_h = int(round(h / 100.0 * img_h))
    px_x = int(round(x / 100.0 * img_w))
    px_y = int(round(y / 100.0 * img_h))
    return {"x": px_x, "y": px_y, "w": px_w, "h": px_h}


def find_best_image(repo: Path, source_image_basename: str) -> Path | None:
    # Try to match labelstudio source image basename to a file under data/ground_truth/images
    imgs_dir = repo / "data" / "ground_truth" / "images"
    if not imgs_dir.exists():
        return None
    stem = os.path.splitext(source_image_basename)[0]
    parts = re.split(r"[_-]", stem)
    best = None
    best_score = 0
    for p in imgs_dir.iterdir():
        name = p.name
        score = 0
        for part in parts:
            if part and part in name:
                score += 1
        if score > best_score:
            best_score = score
            best = p
    return best if best_score > 0 else None


def ocr_with_pytesseract(img: 'Image.Image') -> tuple[str, float]:
    try:
        txt = pytesseract.image_to_string(img, lang='eng')
        # no reliable confidence from image_to_string; leave None
        return txt.strip(), 0.0
    except Exception:
        return "", 0.0


def ocr_with_cli(img_path: Path) -> tuple[str, float]:
    # tesseract <in> stdout -l eng
    try:
        out = subprocess.run(["tesseract", str(img_path), "stdout", "-l", "eng"], check=True, capture_output=True)
        txt = out.stdout.decode("utf-8", errors="ignore")
        return txt.strip(), 0.0
    except Exception:
        return "", 0.0


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    cand_path = repo / "output" / "annotation_candidates.jsonl"
    out = repo / "output"
    out.mkdir(exist_ok=True)
    out_path = out / "preprinted_question_transcriptions.jsonl"

    candidates = load_candidates(cand_path)
    # filter preprinted question candidates
    preprinted = []
    for c in candidates:
        if c.get("source") == "labelstudio":
            classes = c.get("class_names") or []
            if any(("preprinted question" == cn or "preprinted question" in cn) for cn in classes):
                preprinted.append(c)
        elif c.get("source") == "yolo":
            cname = c.get("class_name")
            if cname and "preprinted question" in cname:
                preprinted.append(c)

    engine = None
    tmp_dir = out / "ocr_tmp"
    tmp_dir.mkdir(exist_ok=True)
    use_cli = shutil.which("tesseract") is not None
    use_pyt = pytesseract is not None
    if use_pyt:
        engine = "pytesseract"
    elif use_cli:
        engine = "tesseract-cli"
    else:
        engine = "none"

    written = 0
    with out_path.open("w", encoding="utf-8") as fh:
        for idx, c in enumerate(preprinted):
            img_path = None
            if c.get("image_path"):
                img_path = Path(c.get("image_path"))
            # fallback: try to find a matching image by source_image
            if (not img_path or not img_path.exists()) and c.get("source_image"):
                found = find_best_image(repo, c.get("source_image"))
                if found:
                    img_path = found

            px = c.get("px") or {}
            # if px missing but raw_value has percents, compute using image size
            if (not px or px == {}) and c.get("raw_value") and img_path and img_path.exists():
                maybe = percent_to_px(c.get("raw_value"), img_path)
                if maybe:
                    px = maybe

            crop = None
            text = ""
            conf = 0.0
            engine_used = engine
            if img_path and img_path.exists() and px:
                crop = crop_image(img_path, px)
                if crop is not None:
                    if engine == "pytesseract":
                        txt, conf = ocr_with_pytesseract(crop)
                        text = txt
                    elif engine == "tesseract-cli":
                        tmpfile = tmp_dir / f"ocr_{idx}.png"
                        try:
                            crop.save(tmpfile)
                            txt, conf = ocr_with_cli(tmpfile)
                            text = txt
                        finally:
                            try:
                                tmpfile.unlink()
                            except Exception:
                                pass

            entry = {
                "source": c.get("source"),
                "annotation_id": c.get("annotation_id") or c.get("label_file") or None,
                "image_path": str(img_path) if img_path else None,
                "px": px,
                "ocr_engine": engine_used,
                "ocr_text": text,
                "ocr_confidence": conf,
                "field_slug": slugify(text) if text else None,
                "raw_value": c.get("raw_value") or c.get("raw_line") or None,
            }
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            written += 1

    print(f"Wrote {written} preprinted question transcriptions to {out_path} (engine={engine})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
