"""Unit tests for alignment and template subtraction functions."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from scripts.prototype_alignment import align_image, compute_homography, subtract_template


def test_synthetic_homography_and_alignment() -> None:
    # Create synthetic master form image (white background with black rectangle border and text line)
    master = np.full((500, 400), 255, dtype=np.uint8)
    cv2.rectangle(master, (50, 50), (350, 450), 0, 2)
    cv2.putText(master, "QUESTION 1: NAAM", (60, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 0, 2)
    cv2.putText(master, "QUESTION 2: DATUM", (60, 200), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 0, 2)

    # Create target image with known affine translation + slight rotation + handwriting ink
    M = cv2.getRotationMatrix2D((200, 250), 1.5, 1.0)
    M[0, 2] += 10.0
    M[1, 2] += 5.0
    target = cv2.warpAffine(master, M, (400, 500), borderValue=255)

    # Add synthetic "handwriting" only in target
    cv2.putText(target, "Jan Jansen", (100, 150), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 0.8, 0, 2)

    H, metrics = compute_homography(target, master, detector_type="sift", ransac_thresh=3.0)

    assert H is not None
    assert metrics["success"] is True
    assert metrics["inliers"] >= 6
    assert metrics["mean_reproj_error_px"] is not None
    assert metrics["mean_reproj_error_px"] < 3.0

    aligned = align_image(target, master, H)
    assert aligned.shape == master.shape

    ink_only, sub_stats = subtract_template(aligned, master, dilation_kernel_size=3)
    assert ink_only.shape == master.shape
    assert sub_stats["isolated_ink_pixels"] > 0
    # Printed lines should be largely removed while handwriting remains
    assert sub_stats["isolated_ink_pixels"] < sub_stats["aligned_total_ink_pixels"]
