"""
aligner.py
----------
Five-point similarity-transform alignment to produce a canonical 112x112 crop.

InsightFace internally does this alignment as part of its recognition step,
but we expose it explicitly so that:
  1. Enrollment can extract and store the aligned crop for visual confirmation.
  2. The pipeline is transparent and swappable.

Reference landmarks (standard ArcFace 112x112 template):
  [38.2946, 51.6963]  — left eye
  [73.5318, 51.5014]  — right eye
  [56.0252, 71.7366]  — nose tip
  [41.5493, 92.3655]  — left mouth corner
  [70.7299, 92.2041]  — right mouth corner
"""

from __future__ import annotations

import cv2
import numpy as np

# Canonical 5-point template for 112x112 aligned crops (ArcFace standard)
ARCFACE_DST = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)

ALIGNED_SIZE = (112, 112)


def align_face(frame: np.ndarray, kps: np.ndarray) -> np.ndarray:
    """
    Apply similarity transform to align a face to the 112x112 ArcFace template.

    Parameters
    ----------
    frame : np.ndarray
        Full BGR image (H x W x 3).
    kps : np.ndarray
        Five facial landmarks, shape (5, 2), in pixel coordinates relative to
        the full frame.

    Returns
    -------
    np.ndarray
        Aligned face crop, shape (112, 112, 3), BGR uint8.
    """
    src = kps.astype(np.float32)
    transform = cv2.estimateAffinePartial2D(src, ARCFACE_DST, method=cv2.LMEDS)[0]
    aligned = cv2.warpAffine(frame, transform, ALIGNED_SIZE, flags=cv2.INTER_LINEAR)
    return aligned
