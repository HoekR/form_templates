"""Prototype alignment and template subtraction pipeline for Form D.1 scans.

Implements:
1. Feature-based image registration (SIFT / ORB + RANSAC Homography).
2. Warping incoming scans onto the Master Template coordinate space.
3. Template subtraction to remove pre-printed form lines, boxes, and text.
4. Metrics logging and visual comparison generation with data_io provenance.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import tomllib
import csv
from typing import Any
import json

import cv2
import numpy as np

from data_io import resolve, save_semi_structured
from data_io.manifest import DatasetNotFoundError


def load_predictions_map(manifest_path: Path | None = None) -> dict[str, str]:
    """Load predictions TSV path from data_manifest.toml and return filename->predicted_type map.

    The loader is tolerant to column name variations. If no predictions file is found,
    an empty dict is returned.
    """
    try:
        if manifest_path is None:
            manifest_path = Path.cwd() / "data_manifest.toml"
        if not manifest_path.is_file():
            return {}
        with manifest_path.open("rb") as fh:
            manifest = tomllib.load(fh)
        pred_info = manifest.get("datasets", {}).get("predictions_tsv")
        if not pred_info:
            return {}
        pred_path = Path(pred_info.get("path", "")).expanduser()
        if not pred_path.is_file():
            return {}

        mapping: dict[str, str] = {}
        with pred_path.open("r", encoding="utf-8") as fh:
            reader = csv.DictReader(fh, delimiter="\t")
            fieldnames = [f.lower() for f in reader.fieldnames or []]
            # Heuristics for column names
            file_field = next((f for f in reader.fieldnames if "file" in f.lower() or "name" in f.lower() or "path" in f.lower()), None)
            pred_field = next((f for f in reader.fieldnames if "pred" in f.lower() or "type" in f.lower() or "label" in f.lower()), None)
            if file_field is None and reader.fieldnames:
                file_field = reader.fieldnames[0]
            if pred_field is None and len(reader.fieldnames) > 1:
                pred_field = reader.fieldnames[1]

            for row in reader:
                if not file_field or not pred_field:
                    continue
                fname = Path(row.get(file_field, "")).name
                label = (row.get(pred_field, "") or "").strip()
                if fname:
                    mapping[fname] = label
                    mapping[Path(fname).stem] = label
        return mapping
    except Exception:
        return {}


def compute_homography(
    target_img: np.ndarray,
    master_img: np.ndarray,
    detector_type: str = "sift",
    max_features: int = 8000,
    ratio_thresh: float = 0.75,
    ransac_thresh: float = 4.0,
    use_clahe: bool = True,
) -> tuple[np.ndarray | None, dict[str, Any]]:
    """Compute Homography matrix mapping target_img coordinates to master_img coordinates."""
    if len(target_img.shape) == 3:
        target_gray = cv2.cvtColor(target_img, cv2.COLOR_BGR2GRAY)
    else:
        target_gray = target_img.copy()

    if len(master_img.shape) == 3:
        master_gray = cv2.cvtColor(master_img, cv2.COLOR_BGR2GRAY)
    else:
        master_gray = master_img.copy()

    if use_clahe:
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        target_proc = clahe.apply(target_gray)
        master_proc = clahe.apply(master_gray)
    else:
        target_proc = target_gray
        master_proc = master_gray

    if detector_type.lower() == "sift":
        detector = cv2.SIFT_create(
            nfeatures=max_features,
            contrastThreshold=0.02,
            edgeThreshold=12,
        )
        norm_type = cv2.NORM_L2
    elif detector_type.lower() == "orb":
        detector = cv2.ORB_create(nfeatures=max_features)
        norm_type = cv2.NORM_HAMMING
    else:
        raise ValueError(f"Unsupported detector_type: {detector_type}. Choose 'sift' or 'orb'.")

    kp_target, des_target = detector.detectAndCompute(target_proc, None)
    kp_master, des_master = detector.detectAndCompute(master_proc, None)

    metrics: dict[str, Any] = {
        "detector": detector_type,
        "kp_target": len(kp_target) if kp_target is not None else 0,
        "kp_master": len(kp_master) if kp_master is not None else 0,
        "good_matches": 0,
        "inliers": 0,
        "inlier_ratio": 0.0,
        "mean_reproj_error_px": None,
        "success": False,
    }

    if des_target is None or des_master is None or len(kp_target) < 4 or len(kp_master) < 4:
        return None, metrics

    if norm_type == cv2.NORM_L2:
        matcher = cv2.FlannBasedMatcher(dict(algorithm=1, trees=5), dict(checks=50))
    else:
        matcher = cv2.BFMatcher(norm_type, crossCheck=False)

    raw_matches = matcher.knnMatch(des_target, des_master, k=2)

    good_matches = []
    for pair in raw_matches:
        if len(pair) == 2:
            m, n = pair
            if m.distance < ratio_thresh * n.distance:
                good_matches.append(m)

    metrics["good_matches"] = len(good_matches)

    if len(good_matches) < 6:
        return None, metrics

    src_pts = np.float32([kp_target[m.queryIdx].pt for m in good_matches]).reshape(-1, 1, 2)
    dst_pts = np.float32([kp_master[m.trainIdx].pt for m in good_matches]).reshape(-1, 1, 2)

    H, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, ransac_thresh)
    if H is None or mask is None:
        return None, metrics

    inlier_mask = mask.ravel() == 1
    inlier_count = int(np.sum(inlier_mask))
    metrics["inliers"] = inlier_count
    metrics["inlier_ratio"] = float(inlier_count / len(good_matches)) if good_matches else 0.0

    if inlier_count >= 6:
        # Calculate mean reprojection error of inliers
        inlier_src = src_pts[inlier_mask]
        inlier_dst = dst_pts[inlier_mask]
        projected = cv2.perspectiveTransform(inlier_src, H)
        errors = np.linalg.norm(projected - inlier_dst, axis=2).ravel()
        metrics["mean_reproj_error_px"] = float(np.mean(errors))
        metrics["success"] = True
        return H, metrics

    return None, metrics


def align_image(
    target_img: np.ndarray,
    master_img: np.ndarray,
    H: np.ndarray,
) -> np.ndarray:
    """Warp target_img onto master_img dimensions using Homography matrix H."""
    h, w = master_img.shape[:2]
    border_val = (255, 255, 255) if len(target_img.shape) == 3 else 255
    aligned = cv2.warpPerspective(
        target_img,
        H,
        (w, h),
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border_val,
    )
    return aligned


def validate_homography(H: np.ndarray, master_img: np.ndarray, margin: float = 0.2) -> bool:
    """Validate a homography by mapping source corners and checking reasonable bounds.

    Ensures transformed corners fall within an expanded master image box and that
    the resulting scale is within reasonable limits to avoid extreme projective warps.
    """
    h, w = master_img.shape[:2]
    corners = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float32).reshape(-1, 1, 2)
    try:
        mapped = cv2.perspectiveTransform(corners, H)
    except Exception:
        return False

    xs = mapped[:, 0, 0]
    ys = mapped[:, 0, 1]
    min_x, max_x = xs.min(), xs.max()
    min_y, max_y = ys.min(), ys.max()

    # Allow some margin outside master bounds (e.g. 20%) but reject extreme warps
    if min_x < -margin * w or max_x > (1 + margin) * w or min_y < -margin * h or max_y > (1 + margin) * h:
        return False

    mapped_w = max_x - min_x
    mapped_h = max_y - min_y
    # Scale ratio relative to master
    if mapped_w <= 0 or mapped_h <= 0:
        return False
    ratio_w = mapped_w / w
    ratio_h = mapped_h / h
    if ratio_w < 0.6 or ratio_w > 1.6 or ratio_h < 0.6 or ratio_h > 1.6:
        return False

    return True


def compute_affine(
    target_img: np.ndarray,
    master_img: np.ndarray,
    detector_type: str = "sift",
    max_features: int = 8000,
    ratio_thresh: float = 0.75,
    ransac_thresh: float = 3.0,
) -> tuple[np.ndarray | None, dict[str, Any]]:
    """Estimate a robust affine transform from target to master using feature matches.

    Returns a 3x3 matrix (or None) and metrics similar to compute_homography.
    """
    # Reuse same matching pipeline as compute_homography but estimate affine
    if len(target_img.shape) == 3:
        target_gray = cv2.cvtColor(target_img, cv2.COLOR_BGR2GRAY)
    else:
        target_gray = target_img.copy()

    if len(master_img.shape) == 3:
        master_gray = cv2.cvtColor(master_img, cv2.COLOR_BGR2GRAY)
    else:
        master_gray = master_img.copy()

    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    t_proc = clahe.apply(target_gray)
    m_proc = clahe.apply(master_gray)

    if detector_type.lower() == "sift":
        detector = cv2.SIFT_create(nfeatures=max_features, contrastThreshold=0.02, edgeThreshold=12)
        norm_type = cv2.NORM_L2
    else:
        detector = cv2.ORB_create(nfeatures=max_features)
        norm_type = cv2.NORM_HAMMING

    kp_t, des_t = detector.detectAndCompute(t_proc, None)
    kp_m, des_m = detector.detectAndCompute(m_proc, None)

    metrics: dict[str, Any] = {"detector": detector_type, "kp_target": len(kp_t) if kp_t is not None else 0, "kp_master": len(kp_m) if kp_m is not None else 0, "good_matches": 0, "inliers": 0, "mean_reproj_error_px": None, "success": False}

    if des_t is None or des_m is None:
        return None, metrics

    if norm_type == cv2.NORM_L2:
        matcher = cv2.FlannBasedMatcher(dict(algorithm=1, trees=5), dict(checks=50))
    else:
        matcher = cv2.BFMatcher(norm_type, crossCheck=False)

    raw_matches = matcher.knnMatch(des_t, des_m, k=2)
    good = []
    for pair in raw_matches:
        if len(pair) == 2:
            m, n = pair
            if m.distance < ratio_thresh * n.distance:
                good.append(m)

    metrics["good_matches"] = len(good)
    if len(good) < 4:
        return None, metrics

    src_pts = np.float32([kp_t[m.queryIdx].pt for m in good]).reshape(-1, 2)
    dst_pts = np.float32([kp_m[m.trainIdx].pt for m in good]).reshape(-1, 2)

    A, inliers = cv2.estimateAffinePartial2D(src_pts, dst_pts, method=cv2.RANSAC, ransacReprojThreshold=ransac_thresh)
    if A is None or inliers is None:
        return None, metrics

    inlier_mask = inliers.ravel() == 1
    inlier_count = int(np.sum(inlier_mask))
    metrics["inliers"] = inlier_count

    if inlier_count >= 3:
        # convert 2x3 affine to 3x3
        H_aff = np.eye(3, dtype=np.float64)
        H_aff[:2, :] = A
        # reproj error
        inlier_src = src_pts[inlier_mask].reshape(-1, 1, 2)
        projected = cv2.transform(inlier_src, A)
        inlier_dst = dst_pts[inlier_mask].reshape(-1, 1, 2)
        errors = np.linalg.norm(projected - inlier_dst, axis=2).ravel()
        metrics["mean_reproj_error_px"] = float(np.mean(errors))
        metrics["success"] = True
        return H_aff, metrics

    return None, metrics


def normalize_archive_image(
    img: np.ndarray,
    method: str = "morph",
    background_kernel: int = 101,
    clahe: bool = True,
) -> np.ndarray:
    """Normalize archived scan: approximate background (morphological open or gaussian blur), divide, rescale, and optional CLAHE.

    Accepts a single-channel image and returns uint8 normalized image.
    """
    if img is None:
        return img

    # ensure single channel
    if img.ndim == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    else:
        gray = img.copy()

    gray_f = gray.astype(np.float32)

    try:
        k = max(3, int(background_kernel))
        if k % 2 == 0:
            k += 1
        if method == "morph":
            se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
            bg = cv2.morphologyEx(gray_f, cv2.MORPH_OPEN, se)
        else:
            bg = cv2.GaussianBlur(gray_f, (k, k), 0)

        # avoid divide by zero
        bg = bg + 1.0
        norm = cv2.divide(gray_f, bg, scale=255.0)
        norm = np.clip(norm, 0, 255).astype(np.uint8)

        if clahe:
            cla = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            norm = cla.apply(norm)

        return norm
    except Exception:
        return gray


def subtract_template(
    aligned_img: np.ndarray,
    master_img: np.ndarray,
    dilation_kernel_size: int = 3,
    dilation_iterations: int = 1,
    min_component_size: int = 4,
    normalize: bool = False,
    empty_threshold_pct: float = 1.0,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Subtract master form lines and text from aligned scan to isolate handwritten/filled ink."""
    if len(aligned_img.shape) == 3:
        aligned_gray = cv2.cvtColor(aligned_img, cv2.COLOR_BGR2GRAY)
    else:
        aligned_gray = aligned_img.copy()

    if len(master_img.shape) == 3:
        master_gray = cv2.cvtColor(master_img, cv2.COLOR_BGR2GRAY)
    else:
        master_gray = master_img.copy()

    # Optional normalization (flat-field / background removal + CLAHE)
    if normalize:
        master_gray = normalize_archive_image(master_gray)

    # Binarize master template to find printed ink lines (foreground = 255)
    _, master_bin = cv2.threshold(master_gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Dilate master lines slightly to cover printing and micro-misalignment tolerances
    if dilation_kernel_size > 0:
        kernel = cv2.getStructuringElement(
            cv2.MORPH_RECT, (dilation_kernel_size, dilation_kernel_size)
        )
        master_mask = cv2.dilate(master_bin, kernel, iterations=dilation_iterations)
    else:
        master_mask = master_bin

    # Optional normalization for aligned scan
    if normalize:
        aligned_gray = normalize_archive_image(aligned_gray)

    # Binarize aligned scan (foreground ink = 255)
    _, aligned_bin = cv2.threshold(aligned_gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Subtraction: remove dilated master mask pixels from aligned image
    ink_bin = cv2.bitwise_and(aligned_bin, cv2.bitwise_not(master_mask))

    # Remove small isolated speckle noise (connected components)
    if min_component_size > 1:
        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(ink_bin, connectivity=8)
        cleaned_bin = np.zeros_like(ink_bin)
        for i in range(1, num_labels):
            if stats[i, cv2.CC_STAT_AREA] >= min_component_size:
                cleaned_bin[labels == i] = 255
        ink_bin = cleaned_bin

    # Morphological opening to reduce thin ghosting artifacts
    try:
        open_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        ink_bin = cv2.morphologyEx(ink_bin, cv2.MORPH_OPEN, open_kernel, iterations=1)
    except Exception:
        pass

    # Convert binary ink (white on black) to standard document image (black ink on white)
    ink_only_img = 255 - ink_bin

    stats_dict = {
        "master_printed_pixels": int(np.sum(master_bin > 0)),
        "aligned_total_ink_pixels": int(np.sum(aligned_bin > 0)),
        "isolated_ink_pixels": int(np.sum(ink_bin > 0)),
        "ink_retention_pct": float(
            (np.sum(ink_bin > 0) / max(np.sum(aligned_bin > 0), 1)) * 100.0
        ),
    }

    # Routing decision following Plan B (mask-guided crop):
    # - If the subtracted mask within the region is nearly empty (<= empty_threshold_pct), mark as 'skip'.
    # - If ink is present (> empty_threshold_pct), route the ORIGINAL (or lightly normalized) crop to HTR.
    ink_pct = stats_dict["ink_retention_pct"]
    if ink_pct <= float(empty_threshold_pct):
        stats_dict["routing_action"] = "skip"
    else:
        stats_dict["routing_action"] = "send_original"

    return ink_only_img, stats_dict


def run_alignment_prototype(
    *,
    num_samples: int = 10,
    detector: str = "sift",
    save_visuals: bool = True,
    grayscale: bool = False,
    metrics_suffix: str = "",
    normalize: bool = False,
    empty_threshold_pct: float = 1.0,
) -> list[dict[str, Any]]:
    """Run alignment and subtraction prototype across sample form scans."""
    gt_dir = resolve("ground_truth_images")
    aligned_out_dir = resolve("aligned_images")
    subtracted_out_dir = resolve("subtracted_images")

    aligned_out_dir.mkdir(parents=True, exist_ok=True)
    subtracted_out_dir.mkdir(parents=True, exist_ok=True)

    # Reference Master Templates for Page 1 and Page 2
    master_p1_path = gt_dir / "a2478-abeling-j-a-1423039_p0006_D1_page1.png"
    master_p2_path = gt_dir / "a2478-abeling-j-a-1423039_p0007_D1_page2.png"

    if not master_p1_path.is_file() or not master_p2_path.is_file():
        raise FileNotFoundError(
            f"Master template images not found in {gt_dir}. Ensure ground_truth_images is populated."
        )

    master_p1 = cv2.imread(str(master_p1_path))
    master_p2 = cv2.imread(str(master_p2_path))

    # Collect sample candidates (stratified mix of high confidence and edge cases)
    p1_files = sorted(gt_dir.glob("*_D1_page1.png"))
    p2_files = sorted(gt_dir.glob("*_D1_page2.png"))

    per_page_count = max(1, num_samples // 2)
    selected_p1 = [f for f in p1_files if f.name != master_p1_path.name][:per_page_count]
    selected_p2 = [f for f in p2_files if f.name != master_p2_path.name][:per_page_count]

    test_queue = [(f, 1, master_p1, master_p1_path.name) for f in selected_p1] + [
        (f, 2, master_p2, master_p2_path.name) for f in selected_p2
    ]

    print(f"Running Alignment & Subtraction Prototype on {len(test_queue)} scans...")
    print(f"Master P1: {master_p1_path.name} ({master_p1.shape[1]}x{master_p1.shape[0]})")
    print(f"Master P2: {master_p2_path.name} ({master_p2.shape[1]}x{master_p2.shape[0]})")
    print("-" * 75)

    results: list[dict[str, Any]] = []

    # Load predictions map (filename -> predicted type) if available
    pred_map = load_predictions_map()

    for img_path, page_idx, master_img, master_name in test_queue:
        logical_id = img_path.stem
        target_img = cv2.imread(str(img_path))
        if target_img is None:
            print(f"[WARN] Failed to read image: {img_path}")
            continue

        # Determine initial master using predictions (if available)
        predicted_label = pred_map.get(img_path.name) or pred_map.get(img_path.stem)
        if predicted_label:
            pl = predicted_label.lower()
            if "page2" in pl or "p2" in pl or "page 2" in pl or pl.strip().endswith("2"):
                master_img = master_p2
                master_name = master_p2_path.name
                page_idx = 2
            elif "page1" in pl or "p1" in pl or "page 1" in pl or pl.strip().endswith("1"):
                master_img = master_p1
                master_name = master_p1_path.name
                page_idx = 1

        # Prepare grayscale copies for matching/subtraction when requested
        if grayscale:
            proc_target = cv2.cvtColor(target_img, cv2.COLOR_BGR2GRAY) if target_img.ndim == 3 else target_img.copy()
            proc_master = cv2.cvtColor(master_img, cv2.COLOR_BGR2GRAY) if master_img.ndim == 3 else master_img.copy()
        else:
            proc_target = target_img
            proc_master = master_img

        # Attempt registration against the selected master (use proc_* for matching)
        H, align_metrics = compute_homography(proc_target, proc_master, detector_type=detector)

        # If homography exists but fails validation, or has low inliers, try affine fallback
        valid_h = False
        if H is not None and align_metrics.get("success"):
            valid_h = validate_homography(H, master_img)

        if not valid_h:
            # Try affine fallback
            H_aff, aff_metrics = compute_affine(proc_target, proc_master, detector_type=detector)
            if H_aff is not None and aff_metrics.get("success"):
                H = H_aff
                align_metrics = aff_metrics
                align_metrics["method"] = "affine"
            else:
                align_metrics["method"] = "homography" if H is not None else "none"

        record: dict[str, Any] = {
            "logical_id": logical_id,
            "filename": img_path.name,
            "page_index": page_idx,
            "master_template": master_name,
            "predicted_type": predicted_label,
            "alignment_success": align_metrics["success"],
            "detector": detector,
            "good_matches": align_metrics.get("good_matches", 0),
            "inliers": align_metrics.get("inliers", 0),
            "inlier_ratio": round(align_metrics.get("inlier_ratio", 0.0), 4),
            "reprojection_error_px": (
                round(align_metrics.get("mean_reproj_error_px"), 2)
                if align_metrics.get("mean_reproj_error_px") is not None
                else None
            ),
        }

        if align_metrics.get("success") and H is not None:
            # Align the original (color) image for visuals, but perform subtraction on grayscale if requested
            aligned_img = align_image(target_img, master_img, H)
            aligned_for_sub = (
                cv2.cvtColor(aligned_img, cv2.COLOR_BGR2GRAY) if grayscale and aligned_img.ndim == 3 else aligned_img
            )
            master_for_sub = proc_master if grayscale else master_img
            ink_only_img, sub_stats = subtract_template(
                aligned_for_sub, master_for_sub, normalize=normalize, empty_threshold_pct=empty_threshold_pct
            )

            record.update(sub_stats)

            # Save aligned and subtracted images (build suffix from options)
            suffix_parts = []
            if grayscale:
                suffix_parts.append("gray")
            if normalize:
                suffix_parts.append("norm")
            suffix = ("_" + "_".join(suffix_parts)) if suffix_parts else ""
            aligned_save_path = aligned_out_dir / f"{logical_id}_aligned{suffix}.png"
            subtracted_save_path = subtracted_out_dir / f"{logical_id}_subtracted{suffix}.png"

            cv2.imwrite(str(aligned_save_path), aligned_img)
            cv2.imwrite(str(subtracted_save_path), ink_only_img)

            record["aligned_path"] = str(aligned_save_path)
            record["subtracted_path"] = str(subtracted_save_path)

            if save_visuals:
                # Save side-by-side comparison (Thumbnail scale to save space)
                thumb_h = 600
                thumb_w = int(master_img.shape[1] * (thumb_h / master_img.shape[0]))
                t_orig = cv2.resize(target_img, (thumb_w, thumb_h))
                t_align = cv2.resize(aligned_img, (thumb_w, thumb_h))
                t_sub = cv2.resize(
                    cv2.cvtColor(ink_only_img, cv2.COLOR_GRAY2BGR), (thumb_w, thumb_h)
                )

                comparison = np.hstack([t_orig, t_align, t_sub])
                cv2.putText(
                    comparison,
                    f"Original: {logical_id}",
                    (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 0, 255),
                    2,
                )
                cv2.putText(
                    comparison,
                    "Aligned to Master",
                    (thumb_w + 10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 150, 0),
                    2,
                )
                cv2.putText(
                    comparison,
                    "Subtracted (Ink-Only)",
                    (thumb_w * 2 + 10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 0, 0),
                    2,
                )

                cmp_path = subtracted_out_dir / f"{logical_id}_comparison{suffix}.png"
                cv2.imwrite(str(cmp_path), comparison)
                record["comparison_path"] = str(cmp_path)

            status_str = f"OK (inliers={record['inliers']}, reproj={record['reprojection_error_px']}px, ink_kept={record.get('ink_retention_pct', 0):.1f}%)"
        else:
            status_str = f"FAILED (matches={record['good_matches']}, inliers={record['inliers']})"

        print(f"[{'✓' if record['alignment_success'] else '✗'}] {img_path.name[:45]:<45} -> {status_str}")
        results.append(record)

    # Save summary manifest with provenance (allow suffix to keep runs separate)
    logical_name = "alignment_metrics" + ("_" + metrics_suffix if metrics_suffix else "")
    # If a suffixed logical_name is registered, use it; otherwise write a suffixed file beside the base dataset
    try:
        if metrics_suffix:
            # prefer registered suffixed dataset when present
            save_semi_structured(
                results,
                logical_name=logical_name,
                script=str(Path(__file__).relative_to(Path.cwd())),
            )
        else:
            save_semi_structured(
                results,
                logical_name=logical_name,
                script=str(Path(__file__).relative_to(Path.cwd())),
            )
    except DatasetNotFoundError:
        # fallback: resolve base dataset and write suffixed filename next to it
        try:
            base_path = resolve("alignment_metrics")
            out_path = base_path.parent / f"{base_path.stem}_{metrics_suffix}.jsonl"
        except Exception:
            out_path = Path("output") / f"{logical_name}.jsonl"
        save_semi_structured(
            results,
            logical_name=None,
            out_path=out_path,
            script=str(Path(__file__).relative_to(Path.cwd())),
        )

    successes = sum(1 for r in results if r["alignment_success"])
    print("-" * 75)
    print(f"Completed prototype run: {successes}/{len(results)} alignments succeeded ({successes/len(results)*100:.1f}%)")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Run form alignment and subtraction prototype.")
    parser.add_argument(
        "--samples",
        type=int,
        default=10,
        help="Total number of sample scans to test (split across page 1 and page 2).",
    )
    parser.add_argument(
        "--detector",
        type=str,
        default="sift",
        choices=["sift", "orb"],
        help="Feature detector type ('sift' or 'orb').",
    )
    parser.add_argument(
        "--no-visuals",
        action="store_true",
        help="Skip generating side-by-side comparison images.",
    )
    parser.add_argument(
        "--grayscale",
        action="store_true",
        help="Process alignment/subtraction using grayscale images (save suffixed outputs).",
    )
    parser.add_argument(
        "--normalize",
        action="store_true",
        help="Apply normalization (flat-field correction + CLAHE) before subtraction.",
    )
    parser.add_argument(
        "--empty-threshold",
        type=float,
        default=1.0,
        help="Percent threshold below which a subtracted field is considered empty (Plan B).",
    )
    parser.add_argument(
        "--metrics-suffix",
        type=str,
        default="",
        help="Suffix appended to saved metrics logical name (e.g. 'gray1').",
    )
    args = parser.parse_args()

    run_alignment_prototype(
        num_samples=args.samples,
        detector=args.detector,
        save_visuals=not args.no_visuals,
        grayscale=args.grayscale,
        metrics_suffix=args.metrics_suffix,
        normalize=args.normalize,
        empty_threshold_pct=args.empty_threshold,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
