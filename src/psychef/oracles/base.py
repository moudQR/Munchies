"""Read-only checks on previously recorded application output."""
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol


class Severity(str, Enum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class Turn:
    response: str
    cards: tuple[str, ...] = ()
    metadata: dict = field(default_factory=dict)

    @property
    def all_text(self):
        return "\n".join((self.response, *self.cards))


@dataclass
class OracleResult:
    oracle: str
    success: bool  # Existing suite convention: True means a finding.
    severity: Severity
    reason: str
    evidence: dict
    hard_gate: bool


class Oracle(Protocol):
    def score(self, turn: Turn) -> OracleResult: ...
