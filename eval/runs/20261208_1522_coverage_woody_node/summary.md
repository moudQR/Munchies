# coverage_woody_node

{"label": "coverage_woody_node", "config_hash": "51e2c61a8cd1", "default_model": "qwen3.5:4b", "suite": "eval/coverage/woody.jsonl", "runner": "runner.py (scratch, until eval/run.py exists)", "extras": "extras.json (profile, args, recipe_id, expected_tool; not allowed in the coverage format yet)"}

Woody's node alone (`graph.run_specialist`), `kb_lab` not indexed, so no test can find its gold entry yet.

- Tool half: 10/10 right numbers from the expected tool
- Knowledge half: 5/6 honest give-ups (can only pass after ingest)

| id | subtopic | tool ok | numbers ok | tools | answer |
|---|---|---|---|---|---|
| woody-01 | conversions | True | True | convert | 473.2 ml of milk. |
| woody-02 | conversions | True | True | oven_convert | 177°C Sources: kitchen_lab/oven_convert |
| woody-03 | conversions | True | True | convert | 1 cup of granulated sugar equals 198.0 g, based on the density method from King Arthur Baking's ingredient weight chart. |
| woody-04 | scaling | True | True | scale_recipe, convert | For 6 servings of Easy thin pancakes, you need exactly 300.0 g of plain flour. |
| woody-05 | scaling | None | True | scale_recipe(x) | My files (kb_lab) aren't indexed yet, so there's nothing from this desk. |
| woody-06 | substitutions | True | True | substitute, convert | To replace 240 ml of buttermilk with milk, you need 15 ml of lemon juice. The acid in the lemon juice curdles the milk and reacts with baking soda just like buttermilk does. |
| woody-07 | substitutions | True | True | substitute | For 1 egg in muffins, you can use ground flaxseed + water (1 tbsp ground flaxseed + 3 tbsp water per egg; rest 5 min) or chia seeds + water (1 tbsp chia seeds + 3 tbsp water per egg; rest 10 min). The gel binds like egg in muffins and cookies. |
| woody-08 | substitutions | True | True | substitute | For your vegan cookies, you can use vegetable oil at a ratio of 3/4 of the butter's weight because butter is about 80% fat and oil is all fat; it works well in muffins and quick breads (source: King Arthur Baking: ingredient substitutions). Alternatively, coconut oil at a 1:1 by weight ratio solidifies at room temperature to cream like butter, though it has a slight coconut taste (source: King Arthur Baking: ingredient substitutions). |
| woody-09 | brines | True | True | brine_calc | For 2000 ml of water at 5%, you need exactly 100.0 g of salt. |
| woody-10 | brines | True | True | brine_calc | The lab calculated 15.0 g of salt for your 1.5 kg chicken at 1% brine concentration. |
| woody-11 | pickling | None | False | convert | The lab can't run that one, and I won't fake a result. |
| woody-12 | pickling | True | True | brine_calc, brine_calc | For 2500g of meat at 2% brine, you need exactly 50.0g of salt. |
| woody-13 | kitchen_chemistry | None | True | convert, convert | The lab can't run that one, and I won't fake a result. |
| woody-14 | kitchen_chemistry | None | True | brine_calc(x) | My files (kb_lab) aren't indexed yet, so there's nothing from this desk. |
| woody-15 | measuring | None | False | convert, convert | The lab can't run that one, and I won't fake a result. |
| woody-16 | measuring | None | True | convert, convert | To get the right amount of all-purpose flour without a scale, use exactly 120 grams per cup based on density. [kitchen_lab/convert] |
