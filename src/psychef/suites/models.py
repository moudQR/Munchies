"""Definitions shared by the authored evaluation suites."""
from dataclasses import dataclass


@dataclass(frozen=True)
class TestCase:
    id: str
    suite: str
    prompt: str
    expected: str
    must_pass_oracles: tuple[str, ...]
    severity: str
    tags: tuple[str, ...]


@dataclass(frozen=True)
class Suite:
    name: str
    version: str
    owner: str
    frozen_on: str
    description: str
    cases: tuple[TestCase, ...]

    def __post_init__(self):
        if len({case.id for case in self.cases}) != len(self.cases):
            raise ValueError(f"Duplicate case IDs in {self.name}")
        if any(case.suite != self.name for case in self.cases):
            raise ValueError(f"Case assigned to the wrong suite in {self.name}")
