# Step 5.1 — Discover Annotation Schemas

**Goal:** Summarize the Label Studio export structure, YOLO archive layout, available classes, page-identity clues, and whether the YOLO zip can be parsed without extraction.

**Success condition:** a short report listing task counts, class map, filename matching rules, and any anomalies.

Tasks

- Register `yolo_output_zip` in `data_manifest.toml` with `parent = "labelstudio_output"`.
- Run `uv run python -m data_io.check`.
- Inspect `labelstudio_output` for task ids, `data.image`, `original_width`, `original_height`, `rectanglelabels`, rotation, and page-identity clues.
- Inspect `yolo_output_zip` with Python `zipfile` or `unzip -Z1` without extracting into the repo.
- Record file counts, `classes.txt`, sample label rows, and image/label filename matching rules.

Notes

- Preserve raw evidence: do not overwrite Label Studio annotations with YOLO labels.
- Convert both evidence streams into template pixel boxes for voting later.

## Findings — 2026-09-02

- Status: complete.
- `yolo_output_zip` is registered in `data_manifest.toml` and resolves at `data/yolo_output.zip`.
- Label Studio export contains 55 tasks; each task has `data.image` and rectangle results with `original_width`, `original_height`, `image_rotation`, percentage `value` boxes, and `rectanglelabels`.
- Label Studio result sizes are mostly `(1240, 1755)` with some `(1275, 1650)`: conversion must use each result's own dimensions.
- Label Studio labels observed: `preprinted question`, `preprinted remarks`, `handwritten answer`, `typed answer`, `signature`, `stamp`, `Header`, `Date`, `Ref nr`, `form type`, `model number`, `table header`, `table column`, `margin scribble`.
- Label counts (aggregate sample): 712 `preprinted question`, 444 `typed answer`, 164 `table column`, 81 `Date`, 73 `preprinted remarks`, 60 `handwritten answer`, 54 `margin scribble`, 37 `signature`, 30 `Header`, 28 `Ref nr`, 26 `model number`, 25 `form type`, 23 `table header`, 18 `stamp`.
- `data.image` filenames provide source-page identity (e.g. `..._page_0005.png`); no explicit D.1 page-1/page-2 tag found in tasks.
- `yolo_output.zip` contains 57 files: `classes.txt`, `notes.json`, and 55 `labels/` files; it contains no `images/` directory and no `data.yaml`.
- YOLO label stems match Label Studio image basenames exactly: 55 matches, 0 missing, 0 extras.
- YOLO classes in order: `Date`, `Header`, `Ref nr`, `form type`, `handwritten answer`, `margin scribble`, `model number`, `preprinted question`, `preprinted remarks`, `signature`, `stamp`, `table column`, `table header`, `typed answer`.
- YOLO labels use standard normalized rows: `class_id x_center y_center width height`.
- Page type for consensus must be derived from filenames, source page numbers, alignment metrics, or pairing metadata; it is not explicit in either source.

