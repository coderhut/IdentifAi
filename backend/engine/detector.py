"""
detector.py
-----------
Thin wrapper around InsightFace's SCRFD face detector (bundled inside the
buffalo_l / antelopev2 packs via the FaceAnalysis API).

We expose a minimal interface:
  detect(frame) -> list[DetectedFace]

Each DetectedFace carries:
  - bbox       : (x1, y1, x2, y2) in pixel coords
  - kps        : (5, 2) array of landmark points (left-eye, right-eye, nose,
                  left-mouth, right-mouth)
  - det_score  : float in [0, 1]
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class DetectedFace:
    bbox: np.ndarray       # shape (4,)  — x1, y1, x2, y2
    kps: np.ndarray        # shape (5, 2) — 5 facial landmarks
    det_score: float


class FaceDetector:
    """
    Wraps InsightFace FaceAnalysis to provide detection + landmark output.
    The same FaceAnalysis instance also handles recognition; we expose only
    the detection result here so each concern stays separate.
    """

    def __init__(self, app) -> None:
        """
        Parameters
        ----------
        app : insightface.app.FaceAnalysis
            A prepared FaceAnalysis instance (call .prepare() before passing).
        """
        self._app = app
        logger.info("FaceDetector initialized (using shared FaceAnalysis app).")

    def detect(self, frame: np.ndarray) -> list[DetectedFace]:
        """
        Run detection on a BGR frame (as returned by OpenCV).

        Returns
        -------
        list[DetectedFace]
            Sorted by det_score descending.
        """
        faces = self._app.get(frame)
        results: list[DetectedFace] = []
        for face in faces:
            if face.kps is None or face.bbox is None:
                continue
            results.append(
                DetectedFace(
                    bbox=face.bbox.astype(np.int32),
                    kps=face.kps,
                    det_score=float(face.det_score),
                )
            )
        results.sort(key=lambda f: f.det_score, reverse=True)
        return results
