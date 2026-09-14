# Step 2 — Master Template Alignment & Subtraction Prototype

**Goal:** Implement and evaluate OpenCV SIFT/ORB feature matching, Homography warping, and background template subtraction across Form D.1 sample scans to isolate handwritten ink.  
**Done when:** Scans are aligned onto master template dimensions with mean reprojection error $< 3.0\text{px}$, printed form borders and questions are eliminated, and evaluation metrics are saved via `data_io` provenance.

## Prerequisites

- Ground truth sample scans in `data/ground_truth/images/` from [Step 1](STEP1-data-ingestion.md).
- Registered datasets in [data_manifest.toml](../../data_manifest.toml): `ground_truth_images`, `aligned_images`, `subtracted_images`, `alignment_metrics`.

## Reference Master Images

- **Form D.1 Page 1 Master:** `a2478-abeling-j-a-1423039_p0006_D1_page1.png`
- **Form D.1 Page 2 Master:** `a2478-abeling-j-a-1423039_p0007_D1_page2.png`

## How it works

1. **Feature Registration**: SIFT with CLAHE contrast enhancement extracts keypoints across incoming scans and master template images.
2. **Homography Warping**: FLANN-based matching with Lowe's ratio test and RANSAC estimates perspective matrix $H$ and warps the target scan to master coordinate dimensions.
3. **Template Subtraction**: 
   - Otsu binarization creates a dilated mask of master printed lines/text.
   - Bitwise AND with inverted master mask strips printed form boxes and questions.
   - Connected component filtering removes single-pixel residual noise.
4. **Provenance Output**: Aligned scans are written to `output/aligned/`, ink-only scans to `output/subtracted/`, and metrics with sidecar provenance to `output/alignment_metrics.jsonl`.

## Robustification: automatic page selection & affine fallback

- **Try both masters:** For each incoming scan, compute registration against both Page 1 and Page 2 masters and select the result with the highest inlier count / lowest reprojection error. This prevents attempting to align the back of a form to the front master.
- **Validate geometry:** Reject homographies with extreme perspective by checking mapped corner bounding boxes and scale ratios. If the transformation implies unrealistic perspective (large projective terms or excessive corner displacement), treat the homography as invalid.
- **Affine fallback:** If the homography is invalid or inlier counts are low, fall back to a 6-DOF affine estimate using `cv2.estimateAffine2D` / `cv2.estimateAffinePartial2D` with RANSAC. Affine solutions are safer for slight skew/rotation and avoid pathological 8-DOF warps.
- **Orientation checks:** If alignment fails, try simple pre-flips/rotations (180°) and re-attempt matching before reporting failure; many scan archives contain occasional page-order or rotation inconsistencies.

These rules are implemented in `scripts/prototype_alignment.py` and exercised by the prototype runner.

## Running the prototype

```bash
uv run python scripts/prototype_alignment.py --samples 10
```

## Next step

[Step 3 — Master Template Generation from Label Studio](STEP3-template-generation.md)
