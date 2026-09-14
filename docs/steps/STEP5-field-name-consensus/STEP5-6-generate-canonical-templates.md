# Step 5.6 — Generate Canonical Templates

**Goal:** Emit reviewed template JSONs with accepted fields, slugs, printed and answer bboxes, and provenance.

**Success condition:** `data/templates/D1_page1_template.json` and `data/templates/D1_page2_template.json` exist with reviewed fields.

Fields to include

- `field_id`
- `field_slug`
- `question_text_raw_variants`
- `printed_question_bbox`
- `answer_bbox`
- `page_index`
- `order`
- `quality_flags`
- `source_annotation_ids`

Notes

- Preserve provenance: include `derived_from` entries linking to Label Studio task/annotation ids and YOLO label files.
- Treat prompt numbers as variant-specific text. Slight form revisions may add, remove,
	reorder, or renumber fields, so correspondence must use page-local geometry and
	reviewed labels rather than field number alone.
- Keep variant-specific fields separate until their equivalence is confirmed by review;
	do not pad or renumber a canonical page to force a shared sequence.
- Do not hardcode absolute paths.
