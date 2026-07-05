"""
persons.py
----------
CRUD endpoints for enrolled persons.

GET  /persons          → list all persons
GET  /persons/{id}     → get one person
DELETE /persons/{id}   → remove person + their embeddings from DB and FAISS
"""

from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_db
from database.models import Embedding, Person
from engine.gallery import gallery

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/persons", tags=["persons"])


# --- Schemas ---

class PersonOut(BaseModel):
    id: int
    name: str
    created_at: datetime
    embedding_count: int

    model_config = {"from_attributes": True}


# --- Endpoints ---

@router.get("/", response_model=list[PersonOut], summary="List all enrolled persons")
async def list_persons(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Person).order_by(Person.created_at.desc()))
    persons = result.scalars().all()

    out = []
    for p in persons:
        emb_result = await db.execute(
            select(Embedding).where(Embedding.person_id == p.id)
        )
        emb_count = len(emb_result.scalars().all())
        out.append(
            PersonOut(
                id=p.id,
                name=p.name,
                created_at=p.created_at,
                embedding_count=emb_count,
            )
        )
    return out


@router.get("/{person_id}", response_model=PersonOut, summary="Get a single person")
async def get_person(person_id: int, db: AsyncSession = Depends(get_db)):
    person = await db.get(Person, person_id)
    if not person:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Person not found")

    emb_result = await db.execute(
        select(Embedding).where(Embedding.person_id == person_id)
    )
    emb_count = len(emb_result.scalars().all())
    return PersonOut(
        id=person.id,
        name=person.name,
        created_at=person.created_at,
        embedding_count=emb_count,
    )


@router.delete("/{person_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a person")
async def delete_person(person_id: int, db: AsyncSession = Depends(get_db)):
    person = await db.get(Person, person_id)
    if not person:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Person not found")

    # Remove from FAISS gallery first
    removed = await gallery.remove_person(person_id)
    logger.info("Removed %d embeddings from FAISS for person_id=%d", removed, person_id)

    # Remove from database (cascade deletes embeddings)
    await db.delete(person)
    await db.commit()
    logger.info("Deleted person_id=%d (%s) from database.", person_id, person.name)
