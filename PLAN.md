# Project plan

## Goal

Build an automated Master Template Alignment, Subtraction, and Field-Cropping pipeline for historical bureaucratic forms (NAMA a2478 D.1 forms) using OpenCV, integrated with `data_io` and [data_manifest.toml](data_manifest.toml). 

Instead of training complex layout object detection models, the pipeline:
1. Uses Master Template JSONs derived from Label Studio annotations.
2. Aligns incoming scans to master template coordinates via OpenCV (ORB / Homography / ECC).
3. Subtracts pre-printed background lines and questions to isolate pure handwriting ink.
4. Extracts clean ink crops from fixed coordinates for downstream HTR (TrOCR / PyLaia).

Detailed step guides live in [docs/steps/README.md](docs/steps/README.md).

## Data paths

Logical names live in [data_manifest.toml](data_manifest.toml). Verify with `uv run python -m data_io.check`.

| Logical name | Tier | Phase | Notes |
|--------------|------|-------|-------|
| `source_pdf_pages_png` | warm | explore | Harvested PNG pages of NAMA a2478 dossiers |
| `predictions_tsv` | hot | explore | Sequence multimodal layout predictions TSV |
| `ground_truth_selection` | scratch | semi | Selection manifest for annotated ground truth D.1 form samples |
| `ground_truth_images` | hot | explore | 100 symlinked D.1 form images for annotation/reference |
| `labelstudio_output` | hot | explore | Exported Label Studio annotations JSON (`data/labelstudio_output.json`) |
| `yolo_output_zip` | hot | explore | Derived YOLO-format annotation export (`data/yolo_output.zip`) |
| `master_templates` | hot | explore | Canonical Master Template JSON definitions (`data/templates/*.json`) |
| `aligned_images` | scratch | semi | Scans aligned/warped onto master template canvas |
| `subtracted_images` | scratch | semi | Scans after template line/text subtraction (ink-only) |
| `cropped_fields` | scratch | semi | Cleanly cropped handwriting snippets for HTR ground truth / inference |

## Stepped Checklist

Detailed step guides:

- [x] [Step 1 — Data Ingestion & Selection](docs/steps/STEP1-data-ingestion.md)
  - [x] Sample 100 D.1 form scans (50 dossiers x 2 pages; 80 high-confidence + 20 edge-case/lower-confidence)
  - [x] Register `predictions_tsv`, `source_pdf_pages_png`, `ground_truth_selection`, and `ground_truth_images` in [data_manifest.toml](data_manifest.toml)
  - [x] Create deterministic symlinks in `data/ground_truth/images/` via `scripts/select_ground_truth.py`
  - [x] Save selection manifest with provenance to `output/ground_truth_selection.jsonl`
  - [x] Verify registry with `uv run python -m data_io.check`

- [x] [Step 2 — Alignment & Subtraction Prototype](docs/steps/STEP2-alignment-prototype.md)
  - [x] Select reference master images for Form D.1 (`a2478-abeling-j-a-1423039_p0006_D1_page1.png` and `a2478-abeling-j-a-1423039_p0007_D1_page2.png`)
  - [x] Implement `scripts/prototype_alignment.py` (CLAHE + SIFT/ORB feature matching, RANSAC Homography warping)
  - [x] Implement template subtraction and Otsu/adaptive binarization to isolate pure ink
  - [x] Evaluate alignment accuracy on 10 sample scans (100% success rate, mean reprojection error 0.53px – 1.73px)
  - [x] Save aligned and ink-isolated images plus `output/alignment_metrics.jsonl` with provenance

- [ ] [Step 3 — Master Template Generation from Label Studio](docs/steps/STEP3-template-generation.md)
  - [ ] Implement `scripts/convert_labelstudio_to_template.py`
  - [ ] Parse `data/labelstudio_output.json` and convert percentages to pixel bboxes $(X, Y, W, H)$
  - [ ] Sort fields top-to-bottom ($Y$ primary, $X$ secondary) and assign canonical field IDs
  - [ ] Output `data/templates/D1_page1_template.json` and `data/templates/D1_page2_template.json`
  - [ ] Extract annotated handwriting crops as initial HTR training ground truth

- [ ] [Step 4 — Production Pipeline & HTR Extraction](docs/steps/STEP4-production-pipeline.md)
  - [ ] Implement batch processor `scripts/process_forms.py`
  - [ ] End-to-end flow: Classification $\rightarrow$ Homography Alignment $\rightarrow$ Subtraction $\rightarrow$ Field Cropping
  - [ ] Save cropped snippets and manifest with provenance via `data_io.save_semi_structured`
  - [ ] Export clean ink snippets for TrOCR / PyLaia fine-tuning
  - [x] Implement `scripts/bbox_crops_trocr.py` as a crop-manifest TrOCR runner with empty-crop filtering and JSONL provenance

- [ ] [Step 5 — Field-Name OCR & Consensus Geometry](docs/steps/STEP5-field-name-consensus.md)
  - [x] Discover Label Studio and YOLO annotation schemas
  - [x] Transcribe `preprinted question` regions into candidate field names (`1,424` records)
  - [x] Vote consensus `printed_question_bbox` locations (`664` consensus records)
  - [x] Vote or derive consensus `answer_bbox` locations (`559` explicit answer candidates; `24` of `29` reviewed fields with answer boxes)
  - [x] Generate reviewed D.1 prompt template from edited CSV (`29` reviewed D1-1 fields)
  - [ ] Generate reviewed D.1 page templates with prompt and answer geometry

  Current Step 5 validation: `uv run python docs/steps/STEP5-field-name-consensus/csv2template.py`
  writes `data/templates/form_d1_canonical.json` from reviewed rows only. The source CSV has
  `30` reviewed rows representing `29` distinct merge groups; all fields have pixel bboxes.
  Form variants may contain slight additions, omissions, reorderings, or renumberings;
  field numbers are not used as cross-variant identities.
  Sample overlays: `uv run python scripts/draw_reviewed_field_samples.py --n 3`
  writes three ground-truth and three outside-ground-truth D1-1 images under
  `output/review_reports/field_samples/`, with `samples.jsonl` recording the inputs.
  Samples are normalized to the first ground-truth D1-1 canvas using SIFT homography
  before field boxes are drawn.
  Abstract geometry: `uv run python scripts/draw_abstract_d1_template.py` writes
  `output/review_reports/abstract_d1-1_geometry.png`, a blank 1240x1755 reference
  reference canvas with the 29 page-local field geometries and display labels.
  Temporary roundup and continuation point: [STEP5-roundup.md](docs/steps/STEP5-field-name-consensus/STEP5-roundup.md).

## Outputs

| Artifact | Logical name | Path (via manifest) |
|----------|--------------|---------------------|
| Master Template JSONs | `master_templates` | `data/templates/` |
| Aligned Form Scans | `aligned_images` | `output/aligned/` |
| Subtracted Ink Scans | `subtracted_images` | `output/subtracted/` |
| Cropped Handwriting Snippets | `cropped_fields` | `output/cropped_fields/` |
| TrOCR Crop Transcriptions | ad hoc semi-structured output | `output/crops_for_htr/trocr_transcriptions.jsonl` |
