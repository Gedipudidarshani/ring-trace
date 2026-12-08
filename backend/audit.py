"""
RingTrace: Tamper-evident audit trail.
Every event stores the SHA-256 of its predecessor, so editing, deleting or reordering
any past event breaks verification. (Previously the trail was only *described* as immutable.)
"""

import hashlib
import json
from typing import List
from backend.models.schemas import AuditEvent


def _digest(event: AuditEvent, prev_hash: str) -> str:
    body = json.dumps(
        {
            "event_id": event.event_id, "case_id": event.case_id, "timestamp": event.timestamp,
            "actor": event.actor, "action": event.action, "details": event.details,
            "prev_hash": prev_hash,
        },
        sort_keys=True, default=str,
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def append_event(trail: List[AuditEvent], event: AuditEvent) -> AuditEvent:
    """Seals `event` onto the end of `trail` and returns it."""
    prev = trail[-1].event_hash if trail else "GENESIS"
    event.prev_hash = prev
    event.event_hash = _digest(event, prev)
    trail.append(event)
    return event


def verify_chain(trail: List[AuditEvent]) -> bool:
    """True iff every event's hash and back-link are intact."""
    prev = "GENESIS"
    for ev in trail:
        if ev.prev_hash != prev or ev.event_hash != _digest(ev, prev):
            return False
        prev = ev.event_hash
    return True
