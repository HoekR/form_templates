# Step 5.4 — Vote Printed-Prompt Geometry

**Goal:** Cluster repeated printed-prompt boxes and compute a median consensus `printed_question_bbox` per field.

**Success condition:** `output/printed_prompt_consensus.jsonl` exists with consensus boxes, vote counts, and spread metrics.

Algorithm

- Group prompt boxes by `page_index` and `field_slug`.
- Cluster boxes using IoU thresholding and/or center-distance linkage.
- For each cluster, compute median `x, y, w, h` in template pixel coordinates and report `vote_count`, `pct_spread` (e.g., median absolute deviation normalized by size), and `ocr_slug_mix`.
- Flag clusters with low votes, high spread, or conflicting slug variants.

Output

- Fields: `field_id`, `field_slug`, `printed_question_bbox`, `vote_count`, `spread_metrics`, `annotation_ids`, `flags`.
