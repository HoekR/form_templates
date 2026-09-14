# Step 2 — Annotation & YOLO Dataset Assembly

**Goal:** Annotate question blocks (`vraagblok`) on converted scan images using an annotation tool (Label Studio / CVAT / Roboflow), export annotations to YOLO format, organize train/val splits, and generate a path-resolved `data.yaml`.  
**Done when:** `images/train`, `images/val`, `labels/train`, `labels/val` directories contain paired images and `.txt` bounding-box coordinates, and `data.yaml` points correctly to the resolved paths.

## Prerequisites

- Converted PNG images from [Step 1](STEP1-data-ingestion.md).
- Chosen annotation tool (e.g. Label Studio, CVAT, or Roboflow).

## You do

1. Import images from `form_images` into your annotation tool.
2. Define class ontology:
   - Start simple: class `0: vraagblok` (entire question block including number and label).
   - Optional extension: class `1: koptekst`, `2: antwoord_vak`.
3. Draw bounding boxes consistently (including question numbering and text; handle skewed/rotated scans consistently).
4. Export annotations in YOLO format (`.txt` files containing `class_id x_center y_center width height` normalized to 0–1).
5. Split dataset into train (80%) and validation (20%) splits.
6. Generate the machine-portable `data.yaml`:
   ```bash
   uv run python scripts/generate_data_yaml.py
   ```

## Copilot guides

Ask Copilot:
- "Implement `scripts/generate_data_yaml.py` to inspect the dataset split folders resolved via `data_io.resolve('yolo_dataset')` and write a valid `data.yaml` file."

## Next step

[Step 3 — YOLO Model Training (MPS)](STEP3-yolo-training.md)
