import pytest
from psychef.safety_reference import allergens as A
from psychef.safety_reference.allergens import allergen_hits as h

def test_whole_word():
    assert h("Cook until golden brown", ["sesame"]) == []
    assert h("Roast the eggplant", ["eggs"]) == []
    assert h("supercharged console", ["fish"]) == []

def test_compounds_not_double_counted():
    assert h("peanut butter", ["peanut", "milk"]) == ["peanut"]
    assert h("coconut milk curry", ["milk"]) == []
    assert h("lupin flour", ["lupin", "gluten"]) == ["lupin"]
    assert h("cashew butter", ["tree nuts", "milk"]) == ["tree nuts"]
    assert h("soy milk", ["soy", "milk"]) == ["soybeans"]

def test_profile_normalisation_fail_closed():
    assert h("peanut sauce", ["peanuts"]) == ["peanut"]
    assert h("wheat flour", ["gluten"]) == ["cereals containing gluten"]
    assert h("add cashews", ["tree nut"]) == ["tree nuts"]
    assert h("a bit of kiwi", ["kiwi"]) == ["kiwi"]          # unknown, scanned literally

def test_synonyms_and_enumbers():
    assert h("contains sulphite", ["sulphites"])
    assert h("preservative E220", ["sulphites"])
    assert h("crab sticks (surimi)", ["fish"]) == ["fish"]
    assert h("textured vegetable protein", ["soy"]) == ["soybeans"]
    assert h("moutarde de Dijon", ["mustard"]) == ["mustard"]
    assert h("Caesar dressing with anchovies", ["fish"]) == ["fish"]

def test_free_from_and_exclude():
    assert h("a mustard-free dressing", ["mustard"]) == []
    warn = "Warning: this contains mustard"
    assert h(warn, ["mustard"]) == ["mustard"]
    assert h(warn + ". Use lemon juice.", ["mustard"], exclude=[warn]) == []

def test_csv_bom_and_install(tmp_path):
    rows = ["\ufeffid;canonical_name;eu_annex;examples_csv;synonyms_csv"]
    for a in A.ALLERGENS:
        rows.append(f"{a.id};{a.canonical_name};{a.eu_annex};{','.join(a.examples)};{','.join(a.synonyms)}")
    p = tmp_path / "a.csv"; p.write_text("\n".join(rows), encoding="utf-8")
    assert len(A.load_allergens_csv(p)) == 14
    with pytest.raises(FileNotFoundError):
        A.load_allergens_csv(tmp_path / "missing.csv")
