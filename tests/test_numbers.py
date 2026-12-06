from psychef.numbers import numbers_in, spelled_quantities, ungrounded


def test_numbers_are_compared_by_value():
    assert numbers_in("100 g flour, 1.0 tbsp oil, 1,000 ml milk, ½ cup") == {"100", "1", "1000", "0.5"}


def test_list_markers_are_steps_not_quantities():
    assert numbers_in("1. Pat the steak dry.\n2) Sear it 3 minutes.\n- **3.** Rest it.") == {"3"}


def test_a_rescaled_number_is_caught():
    tool = '{"items": [{"item": "chicken stock", "qty": 1.8, "unit": "cup"}]}'
    assert ungrounded("You need 3.6 cups of chicken stock for 4 people.", tool, "soup for 4 people") == ["3.6"]


def test_numbers_copied_from_any_source_pass():
    assert ungrounded("2 cups is 473.2 ml.", "Convert 2 cups of milk", '{"result": 473.2}') == []


def test_digits_inside_an_id_are_not_quantities():
    assert numbers_in("Egg drop soup (r017:overview), run by qwen3.5") == set()
    assert ungrounded("Egg drop soup (r017) needs 17 eggs.", "Egg drop soup (r017)") == ["17"]


def test_signs_fractions_and_leading_decimals_keep_their_value():
    assert numbers_in("Freeze at -18 C for 1/2 day, then .75 cup and 1½ cups; 20-25 cm") == {
        "-18",
        "0.5",
        "0.75",
        "1.5",
        "20",
        "25",
    }
    assert ungrounded("+18 C", "-18 C") == ["18"]
    assert ungrounded("2 cups", "1/2 cup") == ["2"]


def test_unicode_fractions_keep_their_sign_and_value():
    assert numbers_in("-½ C") == {"-0.5"}
    assert numbers_in("⅓ cup") != numbers_in("⅔ cup")
    assert numbers_in("1½ cups, 10½ g, 1⁄4 tsp, add½") == {"1.5", "10.5", "0.25", "0.5"}


def test_numbers_written_out_count_only_with_a_unit():
    assert spelled_quantities("Yes, twelve minutes is enough, half an hour at most.") == [
        "twelve minutes",
        "half an hour",
    ]
    assert spelled_quantities("Rest it twenty-five minutes.") == ["twenty-five minutes"]
    assert spelled_quantities("Gus and I are the two of us.") == []
