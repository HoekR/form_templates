#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    out = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def tesseract_ocr(img_path: Path) -> str:
    try:
        res = subprocess.run(["tesseract", str(img_path), "stdout", "-l", "eng"], check=True, capture_output=True)
        return res.stdout.decode("utf-8", errors="ignore").strip()
    except Exception:
        return ""


def norm(s: str) -> str:
    return "" if s is None else "".join(s.lower().split())


def edit_distance(a: str, b: str) -> int:
    # classic DP
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    dp = list(range(lb + 1))
    for i in range(1, la + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, lb + 1):
            cur = dp[j]
            if a[i - 1] == b[j - 1]:
                dp[j] = prev
            else:
                dp[j] = 1 + min(prev, dp[j - 1], dp[j])
            prev = cur
    return dp[lb]


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    trocr_path = repo / "output" / "crops_for_htr" / "trocr_transcriptions.jsonl"
    out_dir = repo / "output" / "crops_for_htr"
    out_dir.mkdir(parents=True, exist_ok=True)
    tesseract_out = out_dir / "tesseract_transcriptions.jsonl"
    compare_out = out_dir / "trocr_vs_tesseract_comparison.jsonl"

    trocr = load_jsonl(trocr_path)
    # map by crop_path
    trocr_map = {r.get("crop_path"): r for r in trocr}

    written_t = 0
    with tesseract_out.open("w", encoding="utf-8") as fh_t, compare_out.open("w", encoding="utf-8") as fh_c:
        for crop_path, rec in trocr_map.items():
            img = repo / crop_path
            txt = tesseract_ocr(img) if img.exists() else ""
            t_entry = {"crop_path": crop_path, "tesseract_text": txt}
            fh_t.write(json.dumps(t_entry, ensure_ascii=False) + "\n")
            written_t += 1

            tro_text = rec.get("transcription") or ""
            n_tro = norm(tro_text)
            n_txt = norm(txt)
            ed = edit_distance(n_tro, n_txt)
            maxlen = max(len(n_tro), len(n_txt), 1)
            entry = {
                "crop_path": crop_path,
                "trocr": tro_text,
                "tesseract": txt,
                "exact_match": tro_text == txt,
                "norm_exact": n_tro == n_txt,
                "edit_distance": ed,
                "norm_edit_ratio": ed / maxlen,
            }
            fh_c.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # compute summary
    comp = load_jsonl(compare_out)
    total = len(comp)
    exact = sum(1 for r in comp if r.get("exact_match"))
    norm_exact = sum(1 for r in comp if r.get("norm_exact"))
    avg_norm_ed = sum(r.get("norm_edit_ratio", 0.0) for r in comp) / max(total, 1)
    summary = {
        "total_crops": total,
        "exact_matches": exact,
        "norm_exact_matches": norm_exact,
        "avg_norm_edit_ratio": avg_norm_ed,
    }
    summary_path = out_dir / "trocr_vs_tesseract_summary.json"
    with summary_path.open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)

    print(f"Wrote {written_t} tesseract records to {tesseract_out}")
    print(f"Wrote comparison records to {compare_out} and summary to {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
