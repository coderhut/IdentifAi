"""
embedder.py
-----------
Extracts L2-normalised 512-dim ArcFace embeddings from aligned 112x112 crops
using the InsightFace FaceAnalysis recognizer model.

We call the internal recognition model directly on pre-aligned crops so that
the detection and recognition steps stay fully decoupled.
"""

from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger(__name__)


class FaceEmbedder:
    """
    Wraps the InsightFace recognition model to produce L2-normalised embeddings.
    """

    def __init__(self, app) -> None:
        """
        Parameters
        ----------
        app : insightface.app.FaceAnalysis
            A prepared FaceAnalysis instance.  We pull the recognition model
            from its ``models`` dict.
        """
        # InsightFace stores sub-models in app.models; the recognition model
        # is typically keyed by its task name.
        self._rec_model = None
        for model in app.models.values():
            task = getattr(model, "taskname", None)
            if task == "recognition":
                self._rec_model = model
                break

        if self._rec_model is None:
            raise RuntimeError(
                "Could not find a recognition model in the FaceAnalysis instance. "
                "Make sure you are using buffalo_l or antelopev2."
            )
        logger.info("FaceEmbedder initialised with model: %s", self._rec_model)

    def embed(self, aligned_crop: np.ndarray) -> np.ndarray:
        """
        Compute an L2-normalised 512-dim embedding for one aligned face crop.

        Parameters
        ----------
        aligned_crop : np.ndarray
            BGR uint8 image of shape (112, 112, 3).

        Returns
        -------
        np.ndarray
            Float32 vector of shape (512,), L2-normalised.
        """
        embedding = self._rec_model.get_feat(aligned_crop)
        embedding = embedding.flatten()
        norm = np.linalg.norm(embedding)
        if norm > 0:
            embedding = embedding / norm
        return embedding.astype(np.float32)

    def embed_batch(self, crops: list[np.ndarray]) -> np.ndarray:
        """
        Embed multiple aligned crops at once.

        Returns
        -------
        np.ndarray
            Shape (N, 512), each row L2-normalised.
        """
        embeddings = np.array([self.embed(crop) for crop in crops], dtype=np.float32)
        return embeddings
