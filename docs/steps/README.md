# Steps index — Master Template Alignment & HTR Pipeline

Multi-step execution plan for building an automated form alignment, template subtraction, and field-cropping pipeline using OpenCV and `data_io` on Apple Silicon / macOS.

See [docs/wisdom/cost-sensitive-agent-workflow.md](../wisdom/cost-sensitive-agent-workflow.md) for workflow guidelines.

## Steps

| Step | Title | Goal | Done when |
|------|-------|------|-----------|
| [Step 1](STEP1-data-ingestion.md) | Data Ingestion & Selection | Collect scans and select stratified D.1 ground-truth samples | Manifest check passes and 100 sample images exist |
| [Step 2](STEP2-alignment-prototype.md) | Alignment & Subtraction Prototype | SIFT/Homography alignment and template subtraction | 100% sample alignment ($<3\text{px}$ error) and metrics logged |
| [Step 3](STEP3-template-generation.md) | Template Generation from Label Studio | Parse JSON annotations into Master Template JSONs & HTR crops | Master JSONs exist under `data/templates/` |
| [Step 4](STEP4-production-pipeline.md) | Production Pipeline & HTR Extraction | End-to-end batch processing of new form scans | Cropped ink snippets saved with provenance |
