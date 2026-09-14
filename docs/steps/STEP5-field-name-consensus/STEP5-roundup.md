# Step 5 Temporary Roundup

Status: pause here and continue from this point.

## Completed

- Discovered and parsed Label Studio and YOLO annotation schemas.
- Extracted `3,550` annotation candidates into `output/annotation_candidates.jsonl`.
- OCRed `1,424` preprinted-question regions.
- Built `664` printed-prompt consensus records.
- Created a reviewed CSV workflow with page-scoped merge groups.
- Preserved the `30` reviewed label rows as `29` distinct D1-1 fields.
- Generated `data/templates/form_d1_canonical.json` with 29 reviewed D1-1 fields.
- Added page-local `display_label` values `1` through `29`.
- Generated normalized sample overlays for 3 ground-truth and 3 outside-ground-truth forms.
- Generated an abstract normalized D1-1 representation with the reference form's header,
  form number, preprinted text, structural regions, and reviewed field geometry.
- Derived `559` explicit answer candidates into
  `output/answer_region_consensus.jsonl`; `24` of `29` fields have answer boxes and `5`
  are marked `missing_answer_evidence`.

## Current artifacts

- Canonical reviewed fields: `data/templates/form_d1_canonical.json`
- Reviewed input CSV: `output/review_reports/printed_prompt_review_with_scored_merge_proposals.csv`
- Abstract D1-1 geometry: `output/review_reports/abstract_d1-1_geometry.png`
- Sample overlays and manifest: `output/review_reports/field_samples/`
- Answer consensus: `output/answer_region_consensus.jsonl`

## Important assumptions

- Field numbers are variant-specific observed text, not stable identities across forms.
- `display_label` is page-local and only intended for display and review.
- Unreviewed merge proposals are excluded from the canonical template by default.
- Answer geometry is evidence-based; blank areas are not invented for the five fields with
  no explicit answer evidence.
- The current abstract geometry is useful for review but is not yet a production-ready
  variant-aware template.

## Continue next

1. Review and refine the 29 printed-question geometries against the abstract reference.
2. Review the 5 fields marked `missing_answer_evidence`.
3. Merge answer consensus into the canonical template while preserving prompt and answer
   geometry separately.
4. Integrate `answer_bbox` into HTR crop export.
5. Revisit manifest registration and resolve the existing failing `uv run python -m data_io.check`.