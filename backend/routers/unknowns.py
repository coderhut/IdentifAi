import glob
import logging
import os
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Body
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_db
from database.models import Person, Embedding
from engine.gallery import gallery

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/unknowns", tags=["unknowns"])

UNKNOWNS_DIR = "data/unknowns"

class UnknownEnrollRequest(BaseModel):
    name: str


def _safe_unknown_id(unknown_id: str) -> str:
    cleaned = os.path.splitext(os.path.basename(unknown_id))[0]
    if cleaned != unknown_id or not cleaned.startswith("unknown_"):
        raise HTTPException(status_code=400, detail="Invalid unknown id")
    return cleaned


def _unknown_paths(unknown_id: str) -> tuple[str, str]:
    safe_id = _safe_unknown_id(unknown_id)
    return (
        os.path.join(UNKNOWNS_DIR, f"{safe_id}.jpg"),
        os.path.join(UNKNOWNS_DIR, f"{safe_id}.npy"),
    )

@router.get("")
async def list_unknowns():
    """Returns a list of unknown face identifiers (filenames without extension)."""
    if not os.path.exists(UNKNOWNS_DIR):
        return []
    
    # List all .jpg files, sort by time (newest first)
    files = glob.glob(os.path.join(UNKNOWNS_DIR, "*.jpg"))
    files.sort(key=os.path.getmtime, reverse=True)
    
    # Just return the base filename without extension
    unknown_ids = [os.path.splitext(os.path.basename(f))[0] for f in files]
    return unknown_ids

@router.get("/{unknown_id}/image")
async def get_unknown_image(unknown_id: str):
    """Serve the JPEG crop of the unknown face."""
    path, _ = _unknown_paths(unknown_id)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(path, media_type="image/jpeg")

@router.delete("/{unknown_id}")
async def discard_unknown(unknown_id: str):
    """Delete the crop and embedding file."""
    jpg_path, npy_path = _unknown_paths(unknown_id)
    
    if os.path.exists(jpg_path):
        os.remove(jpg_path)
    if os.path.exists(npy_path):
        os.remove(npy_path)
        
    return {"status": "deleted"}

@router.post("/{unknown_id}/enroll")
async def enroll_unknown(unknown_id: str, req: UnknownEnrollRequest, db: AsyncSession = Depends(get_db)):
    """Create a new person from the saved unknown embedding."""
    jpg_path, npy_path = _unknown_paths(unknown_id)
    
    if not os.path.exists(npy_path):
        raise HTTPException(status_code=404, detail="Embedding data not found for this unknown")
        
    # Load embedding
    try:
        embedding_data = np.load(npy_path)
    except Exception as e:
        logger.error(f"Failed to load numpy array {npy_path}: {e}")
        raise HTTPException(status_code=500, detail="Corrupted embedding data")

    # 1. Create Person
    new_person = Person(name=req.name)
    db.add(new_person)
    await db.commit()
    await db.refresh(new_person)

    # 2. Save Embedding
    new_emb = Embedding(
        person_id=new_person.id,
        embedding=embedding_data.tolist()
    )
    db.add(new_emb)
    await db.commit()

    # 3. Add to FAISS Gallery
    await gallery.add(new_person.id, new_person.name, embedding_data.astype(np.float32))
    
    # 4. Cleanup the files since they are enrolled
    if os.path.exists(jpg_path):
        os.remove(jpg_path)
    os.remove(npy_path)

    return {"status": "success", "person_id": new_person.id, "name": new_person.name}
