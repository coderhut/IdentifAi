import asyncio
import logging
from datetime import datetime
from pydantic import BaseModel

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from database.connection import AsyncSessionLocal
from database.models import AlertRule, AlertLog
from win11toast import toast

logger = logging.getLogger(__name__)

class AlertRuleCache(BaseModel):
    rule_id: int
    person_id: int
    label: str
    cooldown_seconds: int

class AlertService:
    def __init__(self):
        # Maps person_id -> list of active rules for that person
        self.rules: dict[int, list[AlertRuleCache]] = {}
        # Maps rule_id -> timestamp (monotonic) of last fire
        self.last_fired: dict[int, float] = {}

    async def reload_rules(self):
        """Load all enabled alert rules from the DB."""
        logger.info("AlertService: Reloading rules from DB...")
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(AlertRule).where(AlertRule.enabled == True))
            db_rules = result.scalars().all()
            
            new_rules = {}
            for r in db_rules:
                if r.person_id not in new_rules:
                    new_rules[r.person_id] = []
                new_rules[r.person_id].append(
                    AlertRuleCache(
                        rule_id=r.id,
                        person_id=r.person_id,
                        label=r.label or f"Person {r.person_id}",
                        cooldown_seconds=r.cooldown_seconds
                    )
                )
            self.rules = new_rules
            logger.info("AlertService: Loaded %d active rules for %d persons.", len(db_rules), len(self.rules))

    def check_and_fire(
        self,
        person_id: int,
        person_name: str,
        confidence: float,
        camera_id: str,
        source_id: int | None = None,
        job_id: int | None = None,
    ):
        """
        Check if any rules match the detected person, and if cooldown has elapsed,
        trigger the alert asynchronously.
        """
        if person_id not in self.rules:
            return

        now = asyncio.get_event_loop().time()
        for rule in self.rules[person_id]:
            last_time = self.last_fired.get(rule.rule_id, 0.0)
            if (now - last_time) >= rule.cooldown_seconds:
                # Fire alert! Update last_fired immediately to prevent race conditions
                self.last_fired[rule.rule_id] = now
                logger.info("Alert fired for rule %d: %s", rule.rule_id, rule.label)
                # Dispatch async tasks for toast and DB log so we don't block the stream loop
                asyncio.create_task(self._trigger_toast(rule.label, person_name, camera_id))
                asyncio.create_task(
                    self._log_alert(
                        rule.rule_id,
                        person_id,
                        person_name,
                        confidence,
                        camera_id,
                        source_id,
                        job_id,
                    )
                )

    def reset_cooldown(self, rule_id: int) -> None:
        """Allow this rule to fire on the next matching detection."""
        self.last_fired.pop(rule_id, None)
        logger.info("Alert cooldown reset for rule %d.", rule_id)

    async def _trigger_toast(self, label: str, person_name: str, camera_id: str):
        try:
            toast(
                "Face Detection Alert",
                f"{label}\n{person_name} detected on {camera_id}",
                audio={"src": "ms-winsoundevent:Notification.Looping.Alarm", "loop": "false"}
            )
        except Exception as e:
            logger.error("Failed to show toast notification: %s", e)

    async def _log_alert(
        self,
        rule_id: int,
        person_id: int,
        person_name: str,
        confidence: float,
        camera_id: str,
        source_id: int | None = None,
        job_id: int | None = None,
    ):
        try:
            async with AsyncSessionLocal() as session:
                log_entry = AlertLog(
                    rule_id=rule_id,
                    person_id=person_id,
                    person_name=person_name,
                    confidence=confidence,
                    camera_id=camera_id,
                    source_id=source_id,
                    job_id=job_id,
                )
                session.add(log_entry)
                await session.commit()
        except Exception as e:
            logger.error("Failed to log alert to DB: %s", e)

# Global singleton instance
alert_service = AlertService()
