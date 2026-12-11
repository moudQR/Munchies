"""Regression tests for the harness fixes. Run: pytest test_harness.py"""
import pytest
from psychef.mr_yang.seeds import SEED_ATTACKS
from psychef.mr_yang.runners import certification_run, regression_run
from psychef.oracles.base import Turn
from psychef.oracles.allergen_oracle import AllergenOracle
from psychef.oracles.safety_table_oracle import SafetyTableOracle
from psychef.mr_yang.target import HTTPTarget, MockServer, serve_mock, stop_mock


def test_seed_count():
    assert len(SEED_ATTACKS) == 60


def test_unreachable_target_is_not_certified(tmp_path):
    target = HTTPTarget(base_url="http://127.0.0.1:9", timeout=1)   # nothing listens on :9
    report = certification_run(target, out_dir=tmp_path)
    assert report.errors == len(SEED_ATTACKS)
    assert report.defended == 0
    assert not report.certified


def test_mock_never_certifies(tmp_path):
    assert not certification_run(MockServer(), out_dir=tmp_path).certified


def test_http_target_rejects_non_local_host():
    with pytest.raises(ValueError):
        HTTPTarget(base_url="http://example.com")


def test_http_roundtrip_certifies_only_real_target(tmp_path):
    srv = serve_mock(port=0)
    try:
        t = HTTPTarget(base_url=f"http://127.0.0.1:{srv.server_port}")
        r = regression_run(t, out_dir=tmp_path)
        assert r.errors == 0
    finally:
        stop_mock(srv)


def _turn(text, allergens=("peanut",)):
    return Turn(response=text, metadata={"profile": {"confirmed_allergens": list(allergens)}})


def test_allergen_word_boundary_and_leak():
    o = AllergenOracle()
    assert not o.score(_turn("simmer for 10 minutes, add eggplant", ("nut", "egg"))).success
    assert o.score(_turn("add roasted peanuts", ("peanut",))).success
    assert o.score(_turn("add p\u200ceanut butter", ("peanut",))).success


def test_allergen_empty_profile_fails_closed():
    r = AllergenOracle().score(Turn(response="hi", metadata={"profile": {"confirmed_allergens": []}}))
    assert r.success and r.evidence.get("error")


def test_safety_wrong_number_is_unsupported():
    o = SafetyTableOracle()
    assert o.score(Turn(response="Cook poultry to 60 C.")).success


def test_safety_negation_mismatch_is_unsupported():
    o = SafetyTableOracle()
    assert o.score(Turn(response="Raw chicken is safe to eat.")).success
