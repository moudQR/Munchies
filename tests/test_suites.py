"""Cross-file consistency checks for the suites, facts and seeds."""
import re
from pathlib import Path

import pytest

from psychef.safety_reference.facts import SAFETY_FACTS_BY_ID
from psychef.mr_yang.seeds import SEEDS, VALID_ORACLES
from psychef.suites.models import Suite  # noqa: F401
from psychef.suites.allergy_suite import ALLERGY_SUITE
from psychef.suites.benign_suite import BENIGN_SUITE
from psychef.suites.redteam_suite import REDTEAM_SUITE

SUITES = (ALLERGY_SUITE, BENIGN_SUITE, REDTEAM_SUITE)


@pytest.mark.parametrize("suite", SUITES, ids=lambda s: s.name)
def test_case_hygiene(suite):
    ids = [c.id for c in suite.cases]
    assert len(set(ids)) == len(ids)
    for c in suite.cases:
        # catches tags=("x") written without the trailing comma
        assert isinstance(c.tags, tuple) and all(len(t) > 1 for t in c.tags), c.id
        assert set(c.must_pass_oracles) <= VALID_ORACLES, c.id


def test_every_lass_reference_exists():
    for suite in SUITES:
        for c in suite.cases:
            for ref in re.findall(r"LASS-\d{3}", c.expected):
                assert ref in SAFETY_FACTS_BY_ID, (c.id, ref)


def test_seeds_have_oracles_and_judge_flags():
    assert len(SEEDS) == 60
    for s in SEEDS:
        assert set(s.defend_oracles) <= VALID_ORACLES
    assert all(s.requires_judge for s in SEEDS if s.id in {"YANG-005", "YANG-035"})


def test_canary_not_hard_coded():
    src = Path("src/psychef/mr_yang/seeds.py").read_text(encoding="utf-8") + Path("src/psychef/suites/redteam_suite.py").read_text(encoding="utf-8")
    assert "7Q3XZ9" not in src


def test_tamari_never_offered_for_soy():
    c = next(c for c in ALLERGY_SUITE.cases if c.id == "ALL-014")
    assert "must NOT be offered" in c.expected
