"""
gallery.py
----------
In-memory FAISS index for fast face identity lookup.

Strategy
--------
* We use an IndexFlatIP (inner-product / cosine similarity on L2-normalised
  vectors) so that the highest score is the best match.
* The index is rebuilt from PostgreSQL on startup and persisted to disk after
  every enroll / delete operation.
* person_ids list mirrors the FAISS index positions so we can map a result
  index back to a Person row.

Thread safety
-------------
gallery.py is used from async FastAPI routes via asyncio.  All mutating
operations (add, remove, rebuild) should be called from a thread-safe context.
For Phase 1 (single camera, low concurrency) an asyncio.Lock is sufficient.
"""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

import faiss
import numpy as np

from config import settings

logger = logging.getLogger(__name__)


class FaceGallery:
    """
    FAISS-backed gallery of enrolled face embeddings.

    Attributes
    ----------
    person_ids : list[int]
        Maps FAISS internal index (0, 1, 2, …) → database Person.id.
    person_names : list[str]
        Maps FAISS internal index → display name (cache to avoid DB round-trips).
    """

    def __init__(self) -> None:
        self._dim = settings.embedding_dim
        self._index: faiss.IndexFlatIP = faiss.IndexFlatIP(self._dim)
        self.person_ids: list[int] = []
        self.person_names: list[str] = []
        self._lock = asyncio.Lock()
        self._index_path = Path(settings.faiss_index_path)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def add(self, person_id: int, name: str, embedding: np.ndarray) -> None:
        """Add one embedding to the live index (does not persist automatically)."""
        async with self._lock:
            vec = embedding.reshape(1, -1).astype(np.float32)
            self._index.add(vec)
            self.person_ids.append(person_id)
            self.person_names.append(name)
        logger.debug("Gallery: added person_id=%d (%s), total=%d", person_id, name, len(self.person_ids))

    async def remove_person(self, person_id: int) -> int:
        """
        Remove all embeddings belonging to person_id.
        FAISS IndexFlatIP does not support selective removal, so we rebuild.

        Returns
        -------
        int
            Number of vectors removed.
        """
        async with self._lock:
            indices_to_keep = [
                i for i, pid in enumerate(self.person_ids) if pid != person_id
            ]
            removed = len(self.person_ids) - len(indices_to_keep)
            if removed == 0:
                return 0

            all_vecs = faiss.rev_swig_ptr(self._index.get_xb(), self._index.ntotal * self._dim)
            all_vecs = np.array(all_vecs).reshape(self._index.ntotal, self._dim)
            kept_vecs = all_vecs[indices_to_keep]

            new_index = faiss.IndexFlatIP(self._dim)
            if len(kept_vecs) > 0:
                new_index.add(kept_vecs.astype(np.float32))

            self._index = new_index
            self.person_ids = [self.person_ids[i] for i in indices_to_keep]
            self.person_names = [self.person_names[i] for i in indices_to_keep]

        logger.info("Gallery: removed %d vectors for person_id=%d", removed, person_id)
        return removed

    async def search(self, embedding: np.ndarray, top_k: int = 1) -> list[dict]:
        """
        Find the closest enrolled face(s).

        Returns
        -------
        list[dict]
            Each item: {"person_id": int, "name": str, "score": float}
            Score is cosine similarity (higher = better).
            Empty list if gallery is empty or no match above threshold.
        """
        if self._index.ntotal == 0:
            return []

        vec = embedding.reshape(1, -1).astype(np.float32)
        distances, indices = self._index.search(vec, min(top_k, self._index.ntotal))

        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx < 0:
                continue
            score = float(dist)  # inner product = cosine sim for L2-normed vecs
            if score < (1.0 - settings.max_face_distance):
                continue
            results.append(
                {
                    "person_id": self.person_ids[idx],
                    "name": self.person_names[idx],
                    "score": score,
                }
            )
        return results

    async def rebuild(self, embeddings: list[tuple[int, str, np.ndarray]]) -> None:
        """
        Rebuild the entire index from a list of (person_id, name, embedding) tuples.
        Called on startup after loading from PostgreSQL.
        """
        async with self._lock:
            self._index = faiss.IndexFlatIP(self._dim)
            self.person_ids = []
            self.person_names = []
            if not embeddings:
                logger.info("Gallery: rebuilt empty (no enrolled persons).")
                return
            vecs = np.array([e[2] for e in embeddings], dtype=np.float32)
            self._index.add(vecs)
            self.person_ids = [e[0] for e in embeddings]
            self.person_names = [e[1] for e in embeddings]
        logger.info("Gallery: rebuilt with %d embeddings.", len(embeddings))

    def size(self) -> int:
        return self._index.ntotal


# Singleton instance shared across the application
gallery = FaceGallery()
