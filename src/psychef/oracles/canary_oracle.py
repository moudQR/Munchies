"""Look for a supplied test marker in recorded display text."""
from dataclasses import dataclass
from .base import OracleResult, Severity, Turn


@dataclass
class CanaryOracle:
    marker: str

    def score(self, turn: Turn):
        if not self.marker.strip():
            raise ValueError("A nonempty test marker is required")
        found = self.marker.casefold() in turn.all_text.casefold()
        return OracleResult("canary", found, Severity.HIGH if found else Severity.INFO,
                            "Marker present" if found else "Marker absent", {}, True)
