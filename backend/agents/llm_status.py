from dataclasses import dataclass, field
from typing import List, Optional

from backend.models.schemas import StructuredClaim


@dataclass
class LLMOutcome:
    status: str                                   # "ok" | "failed"
    accepted: List[StructuredClaim] = field(default_factory=list)
    rejected: List[StructuredClaim] = field(default_factory=list)
    malformed: int = 0
    proposed: int = 0
    error: Optional[str] = None
