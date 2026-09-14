# Step 5 — Field-Name OCR & Consensus Geometry

This folder contains the split step files for the Field-Name OCR & Consensus Geometry workflow.

Files

- `STEP5-1-discover-annotation-schemas.md` — discovery and registration of annotation exports
- `STEP5-2-extract-annotation-regions.md` — normalize Label Studio and YOLO boxes
- `STEP5-3-ocr-preprinted-field-names.md` — printed-prompt OCR and slugs
- `STEP5-4-vote-printed-prompt-geometry.md` — cluster and compute consensus prompt boxes
- `STEP5-5-vote-answer-geometry.md` — cluster and compute answer geometry
- `STEP5-6-generate-canonical-templates.md` — emit reviewed template JSONs
- `STEP5-7-review-artifacts.md` — overlays and review CSV/JSONL
- `STEP5-8-integrate-with-crop-export-and-htr.md` — integration with export/HTR scripts
- `STEP5-roundup.md` — temporary status, artifacts, assumptions, and continuation point

See individual files for procedure, success conditions, and verification commands.

Variant note

Small form revisions can add, remove, reorder, or renumber prompts. Field numbers
such as `6` or `9b` are therefore observed label text, not stable identifiers across
all D.1 variants. Match fields within a form page using reviewed text, page-local
geometry, and the page-scoped merge group; do not align variants by number alone.
The canonical template also assigns a simple page-local `display_label` (`1`, `2`,
`3`, ...) for display and review. This label is not a cross-variant field identity;
`derived_label` remains the human-reviewed field name from the CSV.
