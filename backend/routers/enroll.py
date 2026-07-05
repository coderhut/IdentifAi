"""
enroll.py
---------
Enrollment endpoint: capture a face from the latest camera frame,
extract its embedding, persist to PostgreSQL, and add to the FAISS gallery.

POST /enroll
  Body: { "name": "Alice" }
  Captures the primary face from the current live frame.

POST /enroll/upload
  Body: multipart form with name + image file.
  Allows enrolling from an uploaded image (useful for offline enrollment).
"""

from __future__ import annotations

import logging

import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_db
from database.models import Embedding, Person
from engine.gallery import gallery

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/enroll", tags=["enroll"])


class EnrollResponse(BaseModel):
    person_id: int
    name: str
    message: str


def _get_recognizer():
    from routers.stream import recognizer

    if recognizer is None:
        raise HTTPException(status_code=503, detail="Recognizer not initialised.")
    return recognizer


async def _decode_upload(image: UploadFile) -> np.ndarray:
    contents = await image.read()
    arr = np.frombuffer(contents, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="Could not decode uploaded image.")
    return frame


async def _save_person_and_embedding(
    name: str,
    embedding: np.ndarray,
    db: AsyncSession,
) -> Person:
    """Persist a new Person + Embedding row and update the FAISS gallery."""
    person = Person(name=name)
    db.add(person)
    await db.flush()  # get person.id without committing

    emb_row = Embedding(
        person_id=person.id,
        embedding=embedding.tolist(),
    )
    db.add(emb_row)
    await db.commit()
    await db.refresh(person)

    # Update live gallery
    await gallery.add(person.id, person.name, embedding)
    logger.info("Enrolled '%s' (person_id=%d).", person.name, person.id)
    return person


@router.post("/", response_model=EnrollResponse, status_code=status.HTTP_201_CREATED,
             summary="Enroll a person from the live camera frame")
async def enroll_from_camera(
    name: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Capture the primary face from the current live camera frame and enroll it
    under the given name.  Requires the camera stream to be running.
    """
    raise HTTPException(
        status_code=410,
        detail="Backend-owned camera capture is disabled. Use /enroll/frame with a frontend camera capture.",
    )


@router.post("/frame", response_model=EnrollResponse, status_code=status.HTTP_201_CREATED,
             summary="Enroll a person from a frontend camera capture")
async def enroll_from_frame(
    name: str = Form(...),
    image: UploadFile = File(..., description="JPG/PNG camera frame containing one face"),
    db: AsyncSession = Depends(get_db),
):
    frame = await _decode_upload(image)
    active_recognizer = _get_recognizer()
    embedding, crop = await active_recognizer.get_embedding_for_frame(frame)

    if embedding is None:
        raise HTTPException(status_code=422, detail="No face detected in the captured frame. Please position your face in front of the camera.")

    person = await _save_person_and_embedding(name.strip(), embedding, db)
    return EnrollResponse(
        person_id=person.id,
        name=person.name,
        message=f"Successfully enrolled '{person.name}'.",
    )


@router.post("/upload", response_model=EnrollResponse, status_code=status.HTTP_201_CREATED,
             summary="Enroll a person from an uploaded image")
async def enroll_from_upload(
    name: str = Form(...),
    image: UploadFile = File(..., description="JPG/PNG image containing one face"),
    db: AsyncSession = Depends(get_db),
):
    """
    Enroll a person from a static image file rather than the live camera.
    Useful for bulk enrollment from ID photos.
    """
    frame = await _decode_upload(image)
    active_recognizer = _get_recognizer()
    embedding, _ = await active_recognizer.get_embedding_for_frame(frame)

    if embedding is None:
        raise HTTPException(status_code=422, detail="No face detected in the uploaded image.")

    person = await _save_person_and_embedding(name.strip(), embedding, db)
    return EnrollResponse(
        person_id=person.id,
        name=person.name,
        message=f"Successfully enrolled '{person.name}' from uploaded image.",
    )


@router.post("/{person_id}/add-angle", response_model=EnrollResponse, status_code=status.HTTP_201_CREATED,
             summary="Add an additional face angle for an existing person")
async def add_angle_from_camera(
    person_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Capture the primary face from the current live camera frame and save it
    as an additional embedding for an already enrolled person.
    """
    person = await db.get(Person, person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    raise HTTPException(
        status_code=410,
        detail="Backend-owned camera capture is disabled. Use a frontend camera capture endpoint for additional angles.",
    )


@router.post("/{person_id}/add-angle/frame", response_model=EnrollResponse, status_code=status.HTTP_201_CREATED,
             summary="Add an additional face angle from a frontend camera capture")
async def add_angle_from_frame(
    person_id: int,
    image: UploadFile = File(..., description="JPG/PNG camera frame containing one face"),
    db: AsyncSession = Depends(get_db),
):
    person = await db.get(Person, person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    frame = await _decode_upload(image)
    active_recognizer = _get_recognizer()
    embedding, _ = await active_recognizer.get_embedding_for_frame(frame)

    if embedding is None:
        raise HTTPException(status_code=422, detail="No face detected in the captured frame.")

    emb_row = Embedding(
        person_id=person.id,
        embedding=embedding.tolist(),
    )
    db.add(emb_row)
    await db.commit()

    # Update live gallery
    await gallery.add(person.id, person.name, embedding)
    logger.info("Added new angle for '%s' (person_id=%d).", person.name, person.id)

    return EnrollResponse(
        person_id=person.id,
        name=person.name,
        message=f"Successfully added new angle for '{person.name}'.",
    )
