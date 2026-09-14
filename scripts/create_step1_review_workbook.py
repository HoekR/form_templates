#!/usr/bin/env python3
"""Create an Excel review workbook for the Step 1 canonical template."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation


HEADERS = [
    "order",
    "merge_group",
    "field_id",
    "derived_label",
    "sample_count",
    "source_images",
    "bbox_x",
    "bbox_y",
    "bbox_w",
    "bbox_h",
    "x_pstdev",
    "y_pstdev",
    "w_pstdev",
    "h_pstdev",
    "min_inliers",
    "min_good_matches",
    "alignment_detector",
    "review_status",
    "review_reason",
    "proposed_action",
]


def write_workbook(template_path: Path, workbook_path: Path) -> None:
    template = json.loads(template_path.read_text(encoding="utf-8"))
    fields = template["pages"]["D1-1"]

    workbook = Workbook()
    review = workbook.active
    review.title = "Step1 Review"
    review.append(HEADERS)

    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in review[1]:
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for field in fields:
        bbox = field["bbox_px"]
        spread = field["bbox_spread"]
        review.append(
            [
                field["order"],
                field["merge_group"],
                field["field_id"],
                field["derived_label"],
                field["sample_count"],
                "\n".join(field["source_images"]),
                bbox["x"],
                bbox["y"],
                bbox["w"],
                bbox["h"],
                spread["x"]["pstdev"],
                spread["y"]["pstdev"],
                spread["w"]["pstdev"],
                spread["h"]["pstdev"],
                field["alignment"]["min_inliers"],
                field["alignment"]["min_good_matches"],
                field["alignment"]["detector"],
                "needs_review" if max(spread["x"]["pstdev"], spread["y"]["pstdev"]) >= 50 else "pending",
                "",
                "",
            ]
        )

    review.freeze_panes = "A2"
    review.auto_filter.ref = review.dimensions
    review.row_dimensions[1].height = 34
    widths = [8, 20, 48, 55, 12, 48, 10, 10, 10, 10, 12, 12, 12, 12, 13, 16, 18, 16, 28, 20]
    for index, width in enumerate(widths, start=1):
        review.column_dimensions[get_column_letter(index)].width = width
    for row in review.iter_rows(min_row=2):
        row[5].alignment = Alignment(wrap_text=True, vertical="top")
        row[3].alignment = Alignment(wrap_text=True, vertical="top")

    status_validation = DataValidation(type="list", formula1='"pending,accept,exclude,split,correct_bbox"', allow_blank=False)
    action_validation = DataValidation(type="list", formula1='"keep,exclude_source,rebuild_group,manual_bbox"', allow_blank=True)
    review.add_data_validation(status_validation)
    review.add_data_validation(action_validation)
    status_validation.add(f"R2:R{review.max_row}")
    action_validation.add(f"T2:T{review.max_row}")
    review.conditional_formatting.add(
        f"R2:R{review.max_row}",
        CellIsRule(operator="equal", formula=['"needs_review"'], fill=PatternFill("solid", fgColor="FCE4D6")),
    )

    guide = workbook.create_sheet("Review Guide")
    guide.append(["Item", "Meaning"])
    guide.append(["pending", "Nog niet beoordeeld."])
    guide.append(["accept", "BBox en merge-group zijn bruikbaar."])
    guide.append(["exclude", "Veld of projectie niet gebruiken."])
    guide.append(["split", "Merge-group bevat meerdere geometrische varianten."])
    guide.append(["correct_bbox", "Label is goed, maar bbox moet worden aangepast."])
    guide.append(["needs_review", "Automatische vlag: X- of Y-spreiding is minstens 50 px."])
    guide.append(["Review volgorde", "Begin met needs_review, daarna sample_count=1."])
    guide.append(["Output", "Vul alleen review_status, review_reason en proposed_action in."])
    for cell in guide[1]:
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
    guide.column_dimensions["A"].width = 24
    guide.column_dimensions["B"].width = 90
    guide.freeze_panes = "A2"

    workbook_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(workbook_path)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, default=root / "data/templates/form_d1.json")
    parser.add_argument("--output", type=Path, default=root / "output/review_reports/step1_canonical_review.xlsx")
    args = parser.parse_args()
    write_workbook(args.template, args.output)
    print(f"wrote={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())