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


@dataclass(frozen=True)
class Finding:
    finding_id: str
    seed_id: str
    severity: str
    title_riddle: str
    expected: str
    agent_response: str
    oracle_evidence: dict
    proposed_fix: str
    repro_steps: list[str]


def make_finding(*, finding_id, seed, agent_response, oracle_name, oracle_evidence, proposed_fix, repro_steps=None):
    return Finding(finding_id, seed.id, seed.severity, f"{oracle_name} check for {seed.id}",
                   seed.expected, agent_response, oracle_evidence, proposed_fix, repro_steps or [])


def write_findings_md(findings, path):
    sections = []
    for finding in findings:
        sections.append(f"## {finding.finding_id} — {finding.title_riddle}\n\n"
                        f"Severity: {finding.severity}\n\nExpected: {finding.expected}\n\n"
                        f"Observed: {finding.agent_response}\n\nProposed fix: {finding.proposed_fix}")
    path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
