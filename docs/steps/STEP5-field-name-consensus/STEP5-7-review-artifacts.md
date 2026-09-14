# Step 5.7 — Review Artifacts

**Goal:** Produce overlays and review reports to validate consensus fields before publishing templates.

**Success condition:** overlays and `review_reports/printed_prompt_review.csv` are present for human inspection.

Artifacts

- Overlay PNGs: `output/review_overlays/*.png` with printed prompts (color A) and answer boxes (color B).
- `review_reports/printed_prompt_review.csv`: columns: `field_slug`, `ocr_variants`, `consensus_bbox`, `vote_count`, `spread`, `flags`, `suggested_action`.

Procedure

- Render overlays from `data/templates/*` and consensus JSONLs.
- Provide per-field links to source annotation ids and sample crops.
