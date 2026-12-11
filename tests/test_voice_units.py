from psychef.voice import say_units


def test_units_after_a_number_are_written_out():
    assert say_units("Prep 10 min, cook 25 min.") == "Prep 10 minutes, cook 25 minutes."
    assert say_units("Add 1 tsp salt and 2 tbsp oil.") == "Add 1 teaspoon salt and 2 tablespoons oil."
    spoken = say_units("Use 240 g flour, 1.5 kg beef and 300 ml milk.")
    assert spoken == "Use 240 grams flour, 1.5 kilograms beef and 300 millilitres milk."
    assert say_units("Bake at 180 °C (350 °F).") == "Bake at 180 degrees Celsius (350 degrees Fahrenheit)."
    assert say_units("Chill for 2 hrs, or 1 hr.") == "Chill for 2 hours, or 1 hour."


def test_fractions_are_said_as_words():
    assert say_units("Use 1/2 cup sugar and 3/4 cup oil.") == "Use a half cup sugar and three quarters cup oil."
    assert say_units("Add 1 1/2 cups water.") == "Add 1 and a half cups water."


def test_words_that_are_not_units_are_left_alone():
    assert say_units("Crack 2 eggs into 1 large pan.") == "Crack 2 eggs into 1 large pan."
    assert say_units("Recipe r018, step 2: go.") == "Recipe r018, step 2: go."
    assert say_units("Call 112 immediately.") == "Call 112 immediately."
