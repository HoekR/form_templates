#!/usr/bin/env python3
"""Create side-by-side montages for flagged logical_ids in comparison CSV.

Saves montages into output/flagged_montages/ as <logical_id>_montage.png
"""
from __future__ import annotations

import csv
from pathlib import Path
import cv2
import numpy as np


def load_image_safe(p: Path):
    if not p.exists():
        return None
    img = cv2.imread(str(p))
    return img


def make_montage(images: list, height: int = 600):
    # Resize images to same height and stack horizontally; use blank if None
    resized = []
    for img in images:
        if img is None:
            resized.append(np.full((height, height, 3), 255, dtype=np.uint8))
            continue
        h, w = img.shape[:2]
        scale = height / h
        new_w = int(w * scale)
        resized.append(cv2.resize(img, (new_w, height)))
    return np.hstack(resized) if resized else None


def main():
    csv_path = Path('output/comparison_summary_norm1.csv')
    out_dir = Path('output/flagged_montages')
    out_dir.mkdir(parents=True, exist_ok=True)

    flagged = []
    with csv_path.open('r', encoding='utf-8') as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            try:
                if int(row.get('flag_severe', '0')) == 1:
                    flagged.append(row['logical_id'])
            except Exception:
                continue

    unique = list(dict.fromkeys(flagged))
    for lid in unique:
        base = Path('output/subtracted') / f"{lid}_comparison.png"
        gray = Path('output/subtracted') / f"{lid}_comparison_gray.png"
        norm = Path('output/subtracted') / f"{lid}_comparison_norm.png"
        imgs = [load_image_safe(base), load_image_safe(gray), load_image_safe(norm)]
        montage = make_montage(imgs, height=600)
        if montage is None:
            continue
        out_path = out_dir / f"{lid}_montage.png"
        cv2.imwrite(str(out_path), montage)
        print('Wrote', out_path)

if __name__ == '__main__':
    main()
