# Step 3 — YOLO Model Training (MPS)

**Goal:** Fine-tune a YOLOv8 or YOLO11 model (e.g. `yolov8n.pt` or `yolov8s.pt`) on Apple Silicon GPU (`mps`) using document-appropriate hyperparameters (`imgsz=1024` or `1280`, mosaic augmentation, rotation/skew handling), storing output weights in the scratch tier.  
**Done when:** Training completes, saving `best.pt` weights and training metrics plots in `output/runs/form_detector/`.

## Prerequisites

- Annotated YOLO dataset and `data.yaml` from [Step 2](STEP2-annotation-dataset.md).
- PyTorch with Apple Silicon MPS support available.

## You do

1. Install Ultralytics:
   ```bash
   uv add ultralytics
   ```
2. Run an MPS hardware smoke test (1 epoch, small batch) to verify VRAM headroom:
   ```bash
   uv run python scripts/train_yolo.py --epochs 1 --batch 2 --smoke-test
   ```
3. Run full training:
   ```bash
   uv run python scripts/train_yolo.py --epochs 100 --batch 8 --imgsz 1024 --device mps
   ```
4. Inspect training curves (`mAP50`, `loss`) in `output/runs/form_detector/train/`.

## Copilot guides

Ask Copilot:
- "Implement `scripts/train_yolo.py` with CLI arguments for epochs, batch size, image size, and device auto-detection (`mps` -> `cuda` -> `cpu`), saving run checkpoints via `data_io` resolved paths."

## Next step

[Step 4 — Validation & Block Cropping](STEP4-validation-cropping.md)
