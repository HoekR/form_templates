# Step 1 — Data Ingestion & Conversion

**Goal:** Collect 100–500 diverse form scans (clean, skewed, degraded), convert multi-page PDFs to standardized high-DPI images (PNG @ 300 DPI), and register the input datasets in [data_manifest.toml](../../data_manifest.toml).  
**Done when:** All raw scans are converted to standardized PNG images, registered in [data_manifest.toml](../../data_manifest.toml), and `uv run python -m data_io.check` succeeds.

## Prerequisites

- Python environment managed with `uv`.
- Access to raw form scans (PDF or image files).

## You do

1. Add conversion and image dependencies:
   ```bash
   uv add pillow pypdfium2 pdf2image
   ```
2. Place raw scan PDFs/images in your configured tier input path (e.g. `data/raw_scans/` or external volume).
3. Verify manifest registration:
   ```bash
   uv run python -m data_io.check
   ```
4. Run the PDF conversion script:
   ```bash
   uv run python scripts/convert_pdfs_to_images.py
   ```

## Copilot guides

Ask Copilot:
- "Implement `scripts/convert_pdfs_to_images.py` using `data_io.resolve` to read `raw_scans` and write 300 DPI PNGs to `form_images` with `<doc_id>_p<page>.png` naming."

## Next step

[Step 2 — Annotation & YOLO Dataset Assembly](STEP2-annotation-dataset.md)
