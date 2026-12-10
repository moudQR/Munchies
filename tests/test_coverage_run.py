from eval import coverage_run


def test_a_coverage_test_needs_the_gold_entry_and_every_number():
    test = {"specialist": "woody", "gold_entry_ids": ["lab-006"], "expected_numbers": [50]}
    good = {"route": ["woody"], "answer": "Use 50 g of salt per litre.", "notes": [],
            "evidence": [{"id": "lab-006"}]}
    no_gold = {**good, "evidence": [{"id": "r001:overview"}]}
    wrong_number = {**good, "answer": "Use 40 g of salt per litre."}
    assert coverage_run.check(test, good)["passed"] == 1
    assert coverage_run.check(test, no_gold)["passed"] == 0
    assert coverage_run.check(test, wrong_number)["numbers_missing"] == ["50"]
