# Step 4 — Validation & Block Cropping

**Goal:** Evaluate detection accuracy (target `mAP50 >= 0.85`), run inference on new/unseen scans, extract bounding box coordinates (`xyxy`), and crop question-block snippets for downstream OCR or parsing.  
**Done when:** Running inference on test scans outputs cropped question-block image files (`<doc_id>_p<page>_block<idx>.png`) and sidecar metadata with `data_io` provenance.

## Prerequisites

- Trained model weights (`best.pt`) from [Step 3](STEP3-yolo-training.md).
- Test scan images.

## You do

1. Run model evaluation on the validation split:
   ```bash
   uv run python scripts/evaluate_model.py
   ```
2. Run block prediction and cropping pipeline on new scans:
   ```bash
   uv run python scripts/predict_blocks.py --input-dir path/to/scans --conf 0.25
   ```
3. Inspect cropped block outputs and coordinate metadata in the scratch tier.

## Copilot guides

Ask Copilot:
- "Implement `scripts/predict_blocks.py` to load `best.pt`, detect question blocks, save cropped block images, and write coordinate metadata using `data_io.save_semi_structured`."

## Next step

Pipeline complete. Downstream steps (e.g. OCR text extraction, field parsing) can build upon the cropped question blocks.
