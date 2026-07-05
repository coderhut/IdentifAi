import logging
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import joinedload
from typing import List, Optional

from database.connection import get_db
from database.models import AlertRule, AlertLog, Person
from services.alert_service import alert_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/alerts", tags=["alerts"])

class AlertRuleCreate(BaseModel):
    person_id: int
    label: Optional[str] = None
    cooldown_seconds: int = 300
    enabled: bool = True

class AlertRuleResponse(BaseModel):
    id: int
    person_id: int
    person_name: str
    label: Optional[str]
    cooldown_seconds: int
    enabled: bool

    model_config = {"from_attributes": True}

class AlertLogResponse(BaseModel):
    id: int
    rule_id: int
    person_name: str
    camera_id: Optional[str]
    source_id: Optional[int] = None
    job_id: Optional[int] = None
    confidence: Optional[float]
    fired_at: str

    model_config = {"from_attributes": True}

@router.get("/rules", response_model=List[AlertRuleResponse])
async def list_rules(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AlertRule).options(joinedload(AlertRule.person)))
    rules = result.scalars().all()
    
    return [
        AlertRuleResponse(
            id=r.id,
            person_id=r.person_id,
            person_name=r.person.name if r.person else "Unknown",
            label=r.label,
            cooldown_seconds=r.cooldown_seconds,
            enabled=r.enabled
        ) for r in rules
    ]

@router.post("/rules", response_model=AlertRuleResponse)
async def create_rule(rule_in: AlertRuleCreate, db: AsyncSession = Depends(get_db)):
    person = await db.get(Person, rule_in.person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    new_rule = AlertRule(
        person_id=rule_in.person_id,
        label=rule_in.label or f"Alert for {person.name}",
        cooldown_seconds=rule_in.cooldown_seconds,
        enabled=rule_in.enabled
    )
    db.add(new_rule)
    await db.commit()
    await db.refresh(new_rule)
    
    # Reload service cache
    await alert_service.reload_rules()
    
    return AlertRuleResponse(
        id=new_rule.id,
        person_id=new_rule.person_id,
        person_name=person.name,
        label=new_rule.label,
        cooldown_seconds=new_rule.cooldown_seconds,
        enabled=new_rule.enabled
    )

@router.delete("/rules/{rule_id}")
async def delete_rule(rule_id: int, db: AsyncSession = Depends(get_db)):
    rule = await db.get(AlertRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
        
    await db.delete(rule)
    await db.commit()
    
    # Reload service cache
    await alert_service.reload_rules()
    return {"status": "deleted"}

@router.patch("/rules/{rule_id}/toggle")
async def toggle_rule(rule_id: int, enabled: bool, db: AsyncSession = Depends(get_db)):
    rule = await db.get(AlertRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
        
    rule.enabled = enabled
    await db.commit()
    
    await alert_service.reload_rules()
    return {"status": "updated", "enabled": rule.enabled}

@router.post("/rules/{rule_id}/reset-cooldown")
async def reset_rule_cooldown(rule_id: int, db: AsyncSession = Depends(get_db)):
    rule = await db.get(AlertRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    if not rule.enabled:
        raise HTTPException(status_code=400, detail="Rule is paused. Enable it before arming the next alert.")

    alert_service.reset_cooldown(rule_id)
    return {"status": "armed", "rule_id": rule_id}

@router.get("/log", response_model=List[AlertLogResponse])
async def get_alert_log(limit: int = 50, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(AlertLog).order_by(AlertLog.fired_at.desc()).limit(limit)
    )
    logs = result.scalars().all()
    
    return [
        AlertLogResponse(
            id=l.id,
            rule_id=l.rule_id,
            person_name=l.person_name or "Unknown",
            camera_id=l.camera_id,
            source_id=l.source_id,
            job_id=l.job_id,
            confidence=l.confidence,
            fired_at=l.fired_at.isoformat()
        ) for l in logs
    ]
