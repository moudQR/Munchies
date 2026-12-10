# baseline

{"tag": "baseline", "suite": "main", "config_hash": "8e084b6ae1c6", "lead": "shawn", "model": "qwen3.5:4b", "judge": "gemma-4-26b-a4b-it", "chunking": "c2", "top_k": 5, "files": ["queries.jsonl"], "overrides": [], "judge_errors": ["q_aa04: IncompleteOutputException: The output is incomplete due to a max_tokens length limit.", "q_mo03: IncompleteOutputException: The output is incomplete due to a max_tokens length limit.", "q_mo05: IncompleteOutputException: The output is incomplete due to a max_tokens length limit."]}

| metric | value |
|---|---|
| queries | 15 |
| route_exact | 0.4 |
| mean_seconds | 19.044 |
| mean_tokens | 5198.533 |
| section_hit@1 | 0.667 |
| section_hit@3 | 0.867 |
| section_hit@5 | 0.867 |
| recipe_mrr | 0.867 |
| section_mrr | 0.767 |
| context_precision | 0.755 |
| context_precision_scored | 12 |
| context_recall | 1.0 |
| context_recall_scored | 12 |
| faithfulness | 0.377 |
| faithfulness_scored | 12 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| q_az01 | jules, woody | jules | 1 | 0.59 | 1.00 | 0.00 | 64.24 | The spirits are a bit conflicted on this one. Jules says you need 300 ml of milk, but Woody's kitchen lab scale recipe suggests 600.0 ml. |
| q_az02 | jules | jules | 2 | 0.50 | 1.00 | 0.00 | 7.56 | According to Jules, the ratatouille recipe calls for 2 aubergines. |
| q_az03 | jules, woody | jules | 1 | 1.00 | 1.00 | 0.50 | 66.97 | The scaled recipe calls for 0.2 cup of beef stock, according to Woody. |
| q_az04 | jules | jules | 1 | 1.00 | 1.00 | 0.50 | 8.65 | The recipe calls for 300 g of paella rice. (found by Jules) |
| q_az05 | jules, buzz | jules | 1 | 0.83 | 1.00 | 0.75 | 13.57 | According to Jules from r015, you need: - 1 cup peanut butter - 0.5 cup sugar - 1 egg |
| q_aa01 | jules, woody | jules | 1 | 0.81 | 1.00 | 0.00 | 14.19 | The spirits are quiet on this one. Nobody on the team has it in their files. |
| q_aa02 | jules, woody | jules, woody | 1 | 0.68 | 1.00 | 0.67 | 17.83 | Jules: That recipe isn't in our files. Woody: That's 591.5 ml of water for cooking, plus about 3 cups for soaking. |
| q_aa03 | jules, woody | jules, woody | 1 | 0.59 | 1.00 | 0.50 | 17.03 | For the shakshuka, you need exactly 28.2 oz of cherry tomatoes. Woody found that conversion for you. |
| q_aa04 | jules, madeleine | jules | - | - | - | - | 10.45 | Jules: That recipe isn't in our files. Madeleine: My files (kb_nutrition) aren't indexed yet, so there's nothing from this desk. |
| q_aa05 | jules, buzz | buzz, jules | 2 | 0.56 | 1.00 | 0.50 | 13.08 | Yes, you have enough. Buzz checked your pantry and found 6 eggs, which covers the 4 required by the recipe. |
| q_mo01 | jules, buzz | jules | 2 | 0.50 | 1.00 | 0.44 | 11.08 | Jules: Pour in 1 cup of beer. Buzz: Every ingredient is in the pantry, amounts not checked: Easy thin pancakes; Three-ingredient peanut butter cookies. A few th |
| q_mo02 | jules, woody | jules | 1 | 1.00 | 1.00 | 0.00 | 13.52 | The team has one small courgette for the vegan lasagna, found by Jules. |
| q_mo03 | jules, madeleine | woody | - | - | - | - | 9.34 | Jules: That recipe isn't in our files. Madeleine: My files (kb_nutrition) aren't indexed yet, so there's nothing from this desk. |
| q_mo04 | jules | jules | 1 | 1.00 | 1.00 | 0.67 | 8.77 | The dumplings are made with plain flour, baking powder, a pinch of salt, suet, and water. They cook for another 20 minutes on top of the stew, as noted by Jules |
| q_mo05 | jules, madeleine | jules | 1 | - | - | - | 9.38 | Jules found that the Quick vegetarian chilli from r005 is vegan, takes only 35 minutes total, and serves 4. |
