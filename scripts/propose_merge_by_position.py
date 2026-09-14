#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    from PIL import Image
except ImportError:
    Image = None

ROOT = Path(__file__).resolve().parents[1]
CONSENSUS = ROOT / "output" / "printed_prompt_consensus.jsonl"
OUT_CSV = ROOT / "output" / "review_reports" / "printed_prompt_review_with_scored_merge_proposals.csv"


def form_page(source_image: str) -> str:
    match = re.search(r"_D(\d+)_page(\d+)", source_image)
    return f"D{match.group(1)}-{match.group(2)}" if match else ""


def image_size(source_image: str) -> tuple[int, int]:
    path = ROOT / "data" / "ground_truth" / "images" / source_image
    if Image and path.exists():
        try:
            with Image.open(path) as image:
                return image.size
        except Exception:
            pass
    return (1, 1)


def normalized_box(box: dict[str, Any], width: int, height: int) -> tuple[float, float, float, float]:
    return (
        float(box.get("x", 0)) / width,
        float(box.get("y", 0)) / height,
        float(box.get("w", 0)) / width,
        float(box.get("h", 0)) / height,
    )


def center(box: tuple[float, float, float, float]) -> tuple[float, float]:
    return box[0] + box[2] / 2, box[1] + box[3] / 2


def iou(first: tuple[float, float, float, float], second: tuple[float, float, float, float]) -> float:
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[0] + first[2], second[0] + second[2])
    bottom = min(first[1] + first[3], second[1] + second[3])
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    area_first = max(0.0, first[2]) * max(0.0, first[3])
    area_second = max(0.0, second[2]) * max(0.0, second[3])
    union = area_first + area_second - intersection
    return intersection / union if union else 0.0


def levenshtein_similarity(first: str, second: str) -> float:
    first = re.sub(r"[^a-z0-9]+", "", (first or "").lower())
    second = re.sub(r"[^a-z0-9]+", "", (second or "").lower())
    if not first and not second:
        return 1.0
    if not first or not second:
        return 0.0
    previous = list(range(len(second) + 1))
    for row, char_first in enumerate(first, 1):
        current = [row]
        for column, char_second in enumerate(second, 1):
            current.append(min(current[-1] + 1, previous[column] + 1, previous[column - 1] + (char_first != char_second)))
        previous = current
    return 1.0 - previous[-1] / max(len(first), len(second))


def pair_score(first: dict[str, Any], second: dict[str, Any]) -> dict[str, float]:
    distance = math.dist(center(first["box"]), center(second["box"]))
    center_score = max(0.0, 1.0 - distance / 0.04)
    overlap = iou(first["box"], second["box"])
    text_score = levenshtein_similarity(first["field_slug"], second["field_slug"])
    score = 0.45 * overlap + 0.35 * center_score + 0.20 * text_score
    return {"merge_score": score, "bbox_iou": overlap, "center_score": center_score, "slug_similarity": text_score}


def cluster_page(records: list[dict[str, Any]], threshold: float = 0.55) -> list[list[dict[str, Any]]]:
    clusters: list[list[dict[str, Any]]] = []
    for record in sorted(records, key=lambda item: center(item["box"])[1:]):
        best_cluster = None
        best_score = 0.0
        for index, cluster in enumerate(clusters):
            score = sum(pair_score(record, member)["merge_score"] for member in cluster) / len(cluster)
            if score > best_score:
                best_score = score
                best_cluster = index
        if best_cluster is not None and best_score >= threshold:
            clusters[best_cluster].append(record)
        else:
            clusters.append([record])
    return clusters


def main() -> int:
    records: list[dict[str, Any]] = []
    with CONSENSUS.open("r", encoding="utf-8") as handle:
        for line in handle:
            raw = json.loads(line)
            source = raw.get("source_image", "")
            width, height = image_size(source)
            records.append({
                "source_image": source,
                "form_page": form_page(source),
                "field_slug": raw.get("field_slug") or "",
                "bbox_px": raw.get("printed_question_bbox", {}),
                "vote_count": raw.get("vote_count", 0),
                "flags": ",".join(raw.get("flags", [])),
                "box": normalized_box(raw.get("printed_question_bbox", {}), width, height),
            })

    by_page: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_page[record["form_page"]].append(record)

    rows = []
    for page, page_records in sorted(by_page.items()):
        clusters = cluster_page(page_records)
        ordered = sorted(page_records, key=lambda item: center(item["box"])[1:])
        position = {id(record): index for index, record in enumerate(ordered, 1)}
        for cluster_index, cluster in enumerate(clusters, 1):
            proposal_id = f"{page}_MERGE_{cluster_index}"
            for record in cluster:
                scores = [pair_score(record, other) for other in cluster if other is not record]
                if scores:
                    components = {key: sum(item[key] for item in scores) / len(scores) for key in scores[0]}
                else:
                    components = {"merge_score": 0.0, "bbox_iou": 0.0, "center_score": 0.0, "slug_similarity": 0.0}
                rows.append({
                    "position_order": position[id(record)],
                    "form_page": page,
                    "source_image": record["source_image"],
                    "field_slug": record["field_slug"],
                    "bbox_px": json.dumps(record["bbox_px"], separators=(",", ":")),
                    "bbox_x": record["box"][0],
                    "bbox_y": record["box"][1],
                    "bbox_w": record["box"][2],
                    "bbox_h": record["box"][3],
                    "vote_count": record["vote_count"],
                    "flags": record["flags"],
                    "derived_label": "",
                    "merge_group": proposal_id,
                    **{key: round(value, 4) for key, value in components.items()},
                })

    rows.sort(key=lambda row: (row["form_page"], row["position_order"], row["source_image"]))
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    fields = ["position_order", "form_page", "source_image", "field_slug", "bbox_px", "bbox_x", "bbox_y", "bbox_w", "bbox_h", "vote_count", "flags", "derived_label", "merge_group", "merge_score", "bbox_iou", "center_score", "slug_similarity"]
    with OUT_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} scored merge proposals to {OUT_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
