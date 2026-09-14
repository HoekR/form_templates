# Step 5.5 — Vote Or Derive Answer Geometry

**Goal:** Cluster answer-like boxes and compute consensus `answer_bbox` for each field.

**Success condition:** `output/answer_region_consensus.jsonl` exists with consensus answer boxes and vote metrics.

Algorithm

- Use explicit answer labels first: `handwritten answer`, `typed answer`, `signature`, `stamp`.
- Group by `page_index` and relate to `printed_question` clusters when possible.
- Cluster by IoU / center-distance and compute median `x, y, w, h` with `vote_count` and spread metrics.
- Flag weak clusters and provide `suggested_action` (review, merge, split).

Implementation note

- `scripts/vote_answer_geometry.py` consumes explicit answer annotations, converts
	Label Studio percentage coordinates to pixels, maps them to the normalized D1-1
	reference canvas, and assigns them to the nearest reviewed field.
- The current artifact contains `29` reviewed fields; `24` have an answer bbox and
	`5` are marked `missing_answer_evidence` for later review.
