import json

import pytest

from psychef.config import ROOT, load_config
from psychef.ingest import knowledge_node, load_checked_recipes, load_knowledge

CONFIG = load_config()
BODY = " ".join(["word"] * 100)


def entry(entry_id, verified_by="Willem", **changes):
    base = {
        "id": entry_id,
        "specialist": "woody",
        "subtopic": "brines",
        "title": "Wet brine",
        "body": BODY,
        "numbers": {},
        "source": {"name": "Serious Eats", "url": None},
        "written_by": "Mohammed",
        "ai_drafted": True,
        "verified_by": verified_by,
    }
    return {**base, **changes}


def write_pack(folder, *entries):
    (folder / "pack.jsonl").write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")
    return folder


def test_only_verified_entries_reach_their_specialists_collection(tmp_path):
    write_pack(tmp_path, entry("lab-001"), entry("lab-002", verified_by=""), entry("bake-001", specialist="despereaux"))
    verified, refused, errors = load_knowledge(tmp_path, CONFIG)
    assert errors == [] and refused == ["lab-002"]
    assert {c: [e["id"] for e in es] for c, es in verified.items()} == {
        "kb_lab": ["lab-001"],
        "kb_baking": ["bake-001"],
    }


def test_bad_entries_are_reported(tmp_path):
    write_pack(
        tmp_path,
        entry("lab-001"),
        entry("lab-001"),
        entry("lab-003", specialist="gordon"),
        entry("lab-004", body="too short"),
        entry("lab-005", title=""),
    )
    _, _, errors = load_knowledge(tmp_path, CONFIG)
    text = "\n".join(errors)
    assert "duplicate id lab-001" in text and "unknown specialist 'gordon'" in text
    assert "body has 2 words" in text and "missing ['title']" in text


def test_node_is_the_whole_entry_with_its_area():
    node = knowledge_node(entry("grill-001", specialist="henry", area="grilling"))
    assert node.node_id == "grill-001" and node.text.startswith("Wet brine\n")
    assert node.metadata["area"] == "grilling" and node.metadata["section"] == "brines"


def test_every_pack_in_the_repo_parses():
    _, _, errors = load_knowledge(ROOT / CONFIG["paths"]["knowledge"], CONFIG)
    assert errors == []


def test_recipe_ingest_refuses_an_empty_folder(tmp_path):
    with pytest.raises(SystemExit, match="no recipe files"):
        load_checked_recipes(CONFIG, recipes_folder=tmp_path / "typo")
