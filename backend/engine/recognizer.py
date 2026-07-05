"""
recognizer.py
-------------
Full face recognition pipeline:
  frame → detect → align → embed → gallery search → RecognitionResult

This module is the single entry point used by the streaming router.
It wires together the detector, aligner, embedder, and gallery.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np

from engine.aligner import align_face
from engine.detector import DetectedFace, FaceDetector
from engine.embedder import FaceEmbedder
from engine.gallery import FaceGallery

logger = logging.getLogger(__name__)


@dataclass
class RecognitionResult:
    """Result for a single detected face in a frame."""
    bbox: np.ndarray          # (x1, y1, x2, y2)
    kps: np.ndarray           # (5, 2)
    det_score: float
    person_id: int | None     # None = unknown
    name: str                 # "Unknown" if not matched
    confidence: float         # cosine similarity score (0.0–1.0)
    aligned_crop: np.ndarray  # 112x112 BGR for enrollment preview
    embedding: np.ndarray


class FaceRecognizer:
    """
    Orchestrates the full pipeline from a raw BGR frame to identity results.
    """

    def __init__(
        self,
        detector: FaceDetector,
        embedder: FaceEmbedder,
        gallery: FaceGallery,
    ) -> None:
        self.detector = detector
        self.embedder = embedder
        self.gallery = gallery

    async def process_frame(self, frame: np.ndarray) -> list[RecognitionResult]:
        """
        Detect all faces in ``frame`` and return recognition results.

        Parameters
        ----------
        frame : np.ndarray
            BGR image from OpenCV capture.

        Returns
        -------
        list[RecognitionResult]
            One entry per detected face, sorted by detection confidence desc.
        """
        detected: list[DetectedFace] = self.detector.detect(frame)
        if not detected:
            return []

        results: list[RecognitionResult] = []
        for face in detected:
            # 1. Align to 112x112 canonical crop
            crop = align_face(frame, face.kps)

            # 2. Extract embedding
            embedding = self.embedder.embed(crop)

            # 3. Search gallery
            matches = await self.gallery.search(embedding, top_k=1)

            if matches:
                best = matches[0]
                results.append(
                    RecognitionResult(
                        bbox=face.bbox,
                        kps=face.kps,
                        det_score=face.det_score,
                        person_id=best["person_id"],
                        name=best["name"],
                        confidence=best["score"],
                        aligned_crop=crop,
                        embedding=embedding,
                    )
                )
            else:
                results.append(
                    RecognitionResult(
                        bbox=face.bbox,
                        kps=face.kps,
                        det_score=face.det_score,
                        person_id=None,
                        name="Unknown",
                        confidence=0.0,
                        aligned_crop=crop,
                        embedding=embedding,
                    )
                )

        return results

    async def get_embedding_for_frame(self, frame: np.ndarray) -> tuple[np.ndarray | None, np.ndarray | None]:
        """
        Detect the primary (highest-scoring) face and return its embedding + crop.
        Used during enrollment to extract a single face from the enrollment frame.

        Returns
        -------
        (embedding, aligned_crop) or (None, None) if no face found.
        """
        detected = self.detector.detect(frame)
        if not detected:
            return None, None

        primary = detected[0]
        crop = align_face(frame, primary.kps)
        embedding = self.embedder.embed(crop)
        return embedding, crop
