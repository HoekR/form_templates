# Step 5.8 — Integrate With Crop Export And HTR

**Goal:** Wire consensus templates into `scripts/export_crops_for_htr.py` and downstream HTR pipelines.

**Success condition:** `scripts/export_crops_for_htr.py` accepts `--templates data/templates` and exports answer crops using `answer_bbox`.

Tasks

- Update `scripts/export_crops_for_htr.py` to prefer `answer_bbox` when available for crop geometry.
- Keep `printed_question_bbox` in templates for naming and provenance.
- Ensure `scripts/bbox_crops_trocr.py` consumes crops.jsonl produced by the exporter.

Verification

```bash
uv run python -m data_io.check
uv run pytest tests/
uv run python scripts/export_crops_for_htr.py output/alignment_metrics_norm1.jsonl --templates data/templates --out-dir output/crops_for_htr --min-area 500
uv run python scripts/bbox_crops_trocr.py --limit 5
```
