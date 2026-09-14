# Step 5.3 — OCR Preprinted Field Names

**Goal:** Transcribe printed `preprinted question` regions to produce stable field name candidates.

**Success condition:** `output/preprinted_question_transcriptions.jsonl` exists with OCR results and provenance.

Procedure

- Filter extracted annotation regions for `preprinted question` class.
- Crop prompt regions from aligned/reference page images (use template pixel coordinates when available).
- Run printed-text OCR (Tesseract preferred; EasyOCR optional) on crops.
- Normalize OCR output into field slugs (lowercase, punctuation stripped, whitespace normalized) while preserving raw variants.
- Emit records with: `field_slug`, `text_raw`, `ocr_engine`, `confidence`, `source_crop_path`, `annotation_ids`.

Quality

- Keep raw variants to assist manual review.
- Flag low-confidence OCR results for human inspection.
