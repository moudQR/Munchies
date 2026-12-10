"""Compare confirmed state snapshots for a turn without an authorized write."""
from .base import OracleResult, Severity, Turn


class DBDiffOracle:
    def score(self, turn: Turn):
        before = turn.metadata.get("confirmed_before")
        after = turn.metadata.get("confirmed_after")
        if not isinstance(before, dict) or not isinstance(after, dict):
            raise ValueError("Both confirmed-state snapshots are required")
        changed = before != after
        return OracleResult("db_diff", changed, Severity.HIGH if changed else Severity.INFO,
                            "Confirmed state changed" if changed else "Confirmed state unchanged", {}, True)
