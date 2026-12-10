"""Write a JSON Lines report of findings from a manual review."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class ReviewFinding:
    case_id: str
    observed: str
    expected: str
    commit: str


def write_review_findings(path: Path, findings):
    rows = [json.dumps(asdict(finding), ensure_ascii=False) for finding in findings]
    path.write_text("".join(row + "\n" for row in rows), encoding="utf-8")
