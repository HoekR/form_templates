# Step 5.2 — Extract Annotation Regions

**Goal:** Parse Label Studio and YOLO exports and normalize bounding boxes into pixel coordinates with preserved provenance.

**Success condition:** `output/annotation_candidates.jsonl` exists, containing one record per annotated region with source ids, class name, raw coords, and pixel coords.

Implementation notes

- Convert Label Studio percent boxes to pixel boxes using each task's `original_width` and `original_height`.
- Convert YOLO normalized boxes to pixel boxes using each corresponding image's width and height.
- Preserve: `task_id`, `annotation_id`, `class_id`, `class_name`, `source_image`, `source_coord_system` (`labelstudio_percent` or `yolo_normalized`), `page_index`, `rotation`, and `raw_coords`.
- Include fields for later alignment: `aligned_template_coords` (nullable) and `source_aligned_path` (if available).
- Sort regions top-to-bottom by `y`, then `x` and record `order`.
