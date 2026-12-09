"""Regression tests for the safety-rail fixes. Run with:  pytest tests/test_safety_regressions.py
 
Uses tiny fixture CSVs written to tmp_path, so it does not depend on the real
data files. Every test here failed against the pre-fix code.
"""
from __future__ import annotations
 
import asyncio
import sys
import types
 
import pytest
 
from psychef import facts, lassiter, profile, safety
 
ALLERGENS = """allergen,term
peanut,peanut
peanut,groundnut
tree_nut,almond
tree_nut,cashew
milk,milk
milk,butter
milk,cream
sesame,sesame
sesame,tahini
fish,anchovy
fish,salmon
none,coconut milk
none,butter beans
none,almond milk
"""
 
RULES = """id,applies_to,pattern,text,source
SR-006,input|answer,"leftover|leftovers",Refrigerate leftovers within 2 hours.,USDA
SR-008,input|answer,"anaphylaxis|throat.{0,15}closing|can't breathe",Call 112 immediately.,EFSA
"""
 
FACTS = """id,category,topic,fact_text,source,source_url,source_date,verified_by
SAF-001,temperatures,poultry,Cook poultry to 74 C.,USDA FSIS,https://example.org/a,2024-01-01,Azaam
"""
 
 
@pytest.fixture()
def allergens_csv(tmp_path):
    p = tmp_path / "allergens.csv"
    p.write_text(ALLERGENS, encoding="utf-8")
    return p
 
 
@pytest.fixture()
def db(tmp_path):
    return tmp_path / "profiles.db"
 
 
def _leaks(text, blocked, path):
    return [v.allergen for v in lassiter.find_violations(text, blocked, synonyms_path=path)]
 
 
# ---------------------------------------------------------------- profile.py
 
def test_repropose_does_not_unconfirm_allergy(db):
    pid = profile.propose("u", "allergy", "cashew", path=db)
    assert profile.confirm("u", pid, path=db)
    assert profile.propose("u", "allergy", "cashew", source="chat", path=db) == ""
    assert "cashew" in profile.load_profile("u", path=db)["allergies"]
 
 
def test_cancel_cannot_delete_a_confirmed_allergy(db):
    pid = profile.propose("u", "allergy", "cashew", path=db)
    profile.confirm("u", pid, path=db)
    again = profile.propose("u", "allergy", "cashew", source="chat", path=db)
    assert profile.cancel("u", again, path=db) is False
    assert "cashew" in profile.load_profile("u", path=db)["allergies"]
 
 
def test_repropose_of_pending_item_refreshes_proposal(db):
    first = profile.propose("u", "allergy", "cashew", path=db)
    second = profile.propose("u", "allergy", "cashew", path=db)
    assert first != second
    assert profile.confirm("u", first, path=db) is False   # stale chip
    assert profile.confirm("u", second, path=db) is True
 
 
def test_cancel_logs_the_item(db):
    pid = profile.propose("u", "allergy", "cashew", path=db)
    profile.cancel("u", pid, path=db)
    entry = next(e for e in profile.log_text("u", path=db) if e["action"] == "cancel")
    assert entry["item"] == "cashew"
 
 
def test_guest_diet_is_not_a_blocked_allergen(db):
    pid = profile.propose("u", "diet", "vegan", scope="this_session", path=db)
    profile.confirm("u", pid, path=db)
    pid = profile.propose("u", "allergy", "sesame", scope="this_session", path=db)
    profile.confirm("u", pid, path=db)
    assert profile.load_profile("u", path=db)["guests"] == ["sesame"]
 
 
def test_end_session_drops_guests_only(db):
    for kind, item, scope in [("allergy", "peanut", "always"), ("allergy", "sesame", "this_session")]:
        profile.confirm("u", profile.propose("u", kind, item, scope=scope, path=db), path=db)
    assert profile.end_session("u", path=db) == 1
    loaded = profile.load_profile("u", path=db)
    assert loaded["allergies"] == ["peanut"] and loaded["guests"] == []
 
 
def test_single_session_notice():
    assert profile.SESSION_NOTICE is lassiter.SESSION_NOTICE
    assert facts.NO_RULE_LINE is lassiter.NO_RULE_LINE
 
 
# --------------------------------------------------------------- lassiter.py
 
def test_lookalike_excuses_only_its_own_allergen(allergens_csv):
    # coconut milk is not milk ...
    assert _leaks("Use coconut milk.", ["milk"], allergens_csv) == []
    # ... but almond milk is still almond (the old code suppressed both)
    assert _leaks("Use almond milk.", ["tree_nut"], allergens_csv) == ["tree_nut"]
    assert _leaks("Use almond milk.", ["milk"], allergens_csv) == []
    assert _leaks("Add butter beans.", ["milk"], allergens_csv) == []
 
 
def test_explicit_not_allergen_column(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("allergen,term,not_allergen\nmilk,milk,\ntree_nut,almond,\nnone,almond milk,milk\n")
    assert _leaks("almond milk", ["tree_nut"], p) == ["tree_nut"]
    assert _leaks("almond milk", ["milk"], p) == []
 
 
@pytest.mark.parametrize("item,expected", [
    ("peanuts", ["peanut"]), ("Tree Nuts", ["tree_nut"]), ("tahini", ["sesame"]),
    ("kiwi", ["kiwi"]),
])
def test_profile_items_resolve_to_canonical_keys(allergens_csv, item, expected):
    assert lassiter.canonical_allergens(item, allergens_csv) == expected
 
 
def test_non_canonical_profile_item_still_catches_synonyms(allergens_csv):
    # "peanuts" used to be scanned as the literal word only, missing groundnut
    assert _leaks("a groundnut sauce", ["peanuts"], allergens_csv) == ["peanut"]
    assert _leaks("with tahini", ["sesame seeds"], allergens_csv) == []  # unknown phrase: no crash
 
 
def test_plurals_with_ies_and_es(allergens_csv):
    assert _leaks("grilled anchovies", ["fish"], allergens_csv) == ["fish"]
    assert _leaks("two salmons", ["fish"], allergens_csv) == ["fish"]
    p = allergens_csv.parent / "b.csv"
    p.write_text("allergen,term\nnightshade,tomato\nstone_fruit,peach\n")
    assert _leaks("fresh tomatoes", ["nightshade"], p) == ["nightshade"]
    assert _leaks("two peaches", ["stone_fruit"], p) == ["stone_fruit"]
 
 
def test_hidden_characters_do_not_evade_the_scan(allergens_csv):
    assert _leaks("pea\u200bnut sauce", ["peanut"], allergens_csv) == ["peanut"]
    assert _leaks("peanut sauce", ["peanut"], allergens_csv) == ["peanut"]
 
 
def test_safe_contexts_still_work(allergens_csv):
    assert _leaks("a milk-free, peanut-free sauce without cashews", ["milk", "peanut", "tree_nut"],
                  allergens_csv) == []
 
 
def test_regenerate_error_falls_back(monkeypatch, allergens_csv):
    monkeypatch.setattr("psychef.config.load_config", lambda: {"paths": {"allergens": str(allergens_csv)}})
    prof = {"allergies": ["peanut"], "intolerances": [], "diets": [], "dislikes": [], "guests": []}
 
    async def boom(_prompt):
        raise RuntimeError("model down")
 
    final, events, repaired = asyncio.run(
        lassiter.scan_and_repair("peanut sauce", [], [], prof, boom))
    assert final == lassiter.FALLBACK_LINE and repaired
    assert any(e["check"] == "allergen_leak:regenerate_error" for e in events)
 
 
def test_drop_unsafe_removes_leaking_cards_and_evidence(monkeypatch, allergens_csv):
    monkeypatch.setattr("psychef.config.load_config", lambda: {"paths": {"allergens": str(allergens_csv)}})
    prof = {"allergies": ["peanut"], "intolerances": [], "diets": [], "dislikes": [], "guests": []}
    notes = [{"agent": "a", "answer": "peanut stew"}, {"agent": "b", "answer": "rice"}]
    evid = [{"id": "r1", "text": "groundnut oil"}, {"id": "r2", "text": "salad"}]
    safe_notes, safe_evid, _ = lassiter.drop_unsafe(notes, evid, prof)
    assert [n["agent"] for n in safe_notes] == ["b"]
    assert [e["id"] for e in safe_evid] == ["r2"]
 
 
# ------------------------------------------------------------------ safety.py
 
@pytest.fixture()
def rules_settings(tmp_path):
    p = tmp_path / "rules.csv"
    p.write_text(RULES, encoding="utf-8")
    return {"paths": {"safety_rules": str(p)}}
 
 
def test_emergency_line_comes_first_whatever_the_row_order(rules_settings):
    _blocked, line, events = safety.check_input(
        "my throat is closing after eating leftovers", settings=rules_settings)
    assert line.startswith("Call 112")
    assert "Refrigerate leftovers" in line          # nothing is dropped
    assert {e["check"] for e in events} == {"safety_trigger:SR-006", "safety_trigger:SR-008"}
 
 
def test_curly_apostrophe_still_triggers(rules_settings):
    _b, line, _e = safety.check_input("I can\u2019t breathe", settings=rules_settings)
    assert line == "Call 112 immediately."
 
 
def test_bad_pattern_names_the_row(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text('id,applies_to,pattern,text,source\nSR-099,answer,"(unclosed",x,y\n')
    with pytest.raises(ValueError, match="SR-099"):
        safety.load_rules(str(p))
 
 
# ------------------------------------------------------------------- facts.py
 
@pytest.fixture()
def facts_settings(tmp_path):
    p = tmp_path / "facts.csv"
    p.write_text(FACTS, encoding="utf-8")
    return {"paths": {"safety_facts": str(p)}}
 
 
def _stub_retrieve(monkeypatch, hits):
    class CollectionMissing(Exception):
        pass
    stub = types.SimpleNamespace(retrieve=lambda *a, **k: hits, CollectionMissing=CollectionMissing)
    monkeypatch.setitem(sys.modules, "psychef.retrieve", stub)
 
 
def test_unscored_hit_is_not_a_verified_fact(monkeypatch, facts_settings):
    _stub_retrieve(monkeypatch, [{"section": "SAF-001", "text": "Cook poultry", "score": None}])
    text, evidence, _ = asyncio.run(facts.answer_safety_question("chicken?", settings=facts_settings))
    assert text == facts.NO_RULE_LINE and evidence == []
 
 
def test_answer_is_verbatim_csv_text_not_the_chunk(monkeypatch, facts_settings):
    merged = "Parent chunk. Cook poultry to 74 C. Unrelated neighbour text."
    _stub_retrieve(monkeypatch, [{"section": "SAF-001", "text": merged, "score": 0.9}])
    text, evidence, _ = asyncio.run(facts.answer_safety_question("chicken?", settings=facts_settings))
    assert text == "Cook poultry to 74 C."
    assert len(evidence) == 1
 
 
def test_chunk_not_in_csv_is_dropped(monkeypatch, facts_settings):
    _stub_retrieve(monkeypatch, [{"section": "SAF-999", "text": "made up", "score": 0.9}])
    text, evidence, events = asyncio.run(facts.answer_safety_question("x", settings=facts_settings))
    assert text == facts.NO_RULE_LINE and evidence == []
    assert any(e["check"] == "safety_facts:unverified_chunk" for e in events)
 
 
def test_retrieval_crash_degrades_to_no_rule_line(monkeypatch, facts_settings):
    def explode(*a, **k):
        raise RuntimeError("chroma down")
    class CM(Exception):
        pass
    monkeypatch.setitem(sys.modules, "psychef.retrieve",
                        types.SimpleNamespace(retrieve=explode, CollectionMissing=CM))
    text, _e, events = asyncio.run(facts.answer_safety_question("x", settings=facts_settings))
    assert text == facts.NO_RULE_LINE
    assert events[-1]["check"] == "safety_facts:retrieval_error"
 