"""
drawing.py
----------
OpenCV drawing utilities for annotating frames with face detection results.
"""

from __future__ import annotations

import cv2
import numpy as np

# Colour palette (BGR)
COLOR_KNOWN = (50, 220, 50)       # green — identified face
COLOR_UNKNOWN = (50, 100, 230)    # orange-red — unknown face
COLOR_TEXT_BG = (20, 20, 20)      # near-black background for label
COLOR_TEXT = (255, 255, 255)      # white text

BOX_THICKNESS = 2
FONT = cv2.FONT_HERSHEY_SIMPLEX
FONT_SCALE = 0.6
FONT_THICKNESS = 1
LABEL_PADDING = 4


def draw_faces(frame: np.ndarray, results: list) -> np.ndarray:
    """
    Draw bounding boxes and name labels on a copy of ``frame``.

    Parameters
    ----------
    frame : np.ndarray
        BGR source image.
    results : list[RecognitionResult]
        Output from FaceRecognizer.process_frame().

    Returns
    -------
    np.ndarray
        Annotated BGR image (new array, original not modified).
    """
    if not results:
        return frame

    out = frame.copy()
    for r in results:
        x1, y1, x2, y2 = r.bbox
        color = COLOR_KNOWN if r.person_id is not None else COLOR_UNKNOWN

        # Bounding box
        cv2.rectangle(out, (x1, y1), (x2, y2), color, BOX_THICKNESS)

        # Label text
        if r.person_id is not None:
            label = f"{r.name}  {r.confidence:.0%}"
        else:
            label = "Unknown"

        (text_w, text_h), baseline = cv2.getTextSize(
            label, FONT, FONT_SCALE, FONT_THICKNESS
        )
        label_y = max(y1 - LABEL_PADDING, text_h + LABEL_PADDING * 2)

        # Background rectangle for readability
        cv2.rectangle(
            out,
            (x1, label_y - text_h - LABEL_PADDING),
            (x1 + text_w + LABEL_PADDING * 2, label_y + baseline),
            COLOR_TEXT_BG,
            cv2.FILLED,
        )
        cv2.rectangle(
            out,
            (x1, label_y - text_h - LABEL_PADDING),
            (x1 + text_w + LABEL_PADDING * 2, label_y + baseline),
            color,
            1,
        )
        cv2.putText(
            out,
            label,
            (x1 + LABEL_PADDING, label_y),
            FONT,
            FONT_SCALE,
            COLOR_TEXT,
            FONT_THICKNESS,
            cv2.LINE_AA,
        )

    return out


def draw_landmark_points(frame: np.ndarray, results: list) -> np.ndarray:
    """Optional: draw the 5 facial landmark points for debugging."""
    out = frame.copy()
    for r in results:
        for pt in r.kps:
            cv2.circle(out, (int(pt[0]), int(pt[1])), 2, (0, 255, 255), -1)
    return out
