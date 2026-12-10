# baseline_41r

{"tag": "baseline_41r", "suite": "main", "config_hash": "bfc23179fea4", "lead": "shawn", "model": "qwen3.5:4b", "judge": "gemma-4-26b-a4b-it", "chunking": "c2", "top_k": 5, "files": ["queries.jsonl"], "overrides": [], "judge_errors": ["q_az02: InstructorRetryException: Error code: 503", "q_az03: InstructorRetryException: Error code: 503", "q_az04: InstructorRetryException: Error code: 503", "q_mo01: InstructorRetryException: Request timed out."]}

| metric | value |
|---|---|
| queries | 15 |
| route_exact | 0.4 |
| mean_seconds | 91.35 |
| mean_tokens | 5009 |
| section_hit@1 | 0.667 |
| section_hit@3 | 0.867 |
| section_hit@5 | 0.867 |
| recipe_mrr | 0.867 |
| section_mrr | 0.767 |
| context_precision | 0.654 |
| context_precision_scored | 11 |
| context_recall | 0.773 |
| context_recall_scored | 11 |
| faithfulness | 0.311 |
| faithfulness_scored | 11 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| q_az01 | jules, woody | jules | 1 | 0.59 | 1.00 | 0.00 | 33.45 | There's a conflict in our notes. Jules says you need 300 ml, but Woody's scale recipe calls for 600.0 ml. |
| q_az02 | jules | jules | 2 | - | - | - | 8.86 | Jules found that the ratatouille recipe calls for 2 aubergines. |
| q_az03 | jules, woody | jules | 1 | - | - | - | 27.92 | The scaled recipe calls for 0.2 cup of beef stock, according to Woody. |
| q_az04 | jules | jules | 1 | - | - | - | 9.16 | The team has found that the recipe uses 300 g of paella rice. |
| q_az05 | jules, buzz | jules | 1 | 0.83 | 1.00 | 0.75 | 14.48 | For the three-ingredient peanut butter cookies, you need: - 1 cup peanut butter - 0.5 cup sugar - 1 egg These were found by Jules in her notes. |
| q_aa01 | jules, woody | jules | 1 | 0.83 | 1.00 | 0.00 | 144.22 | The team has no information on how much flour goes into the Banana Pancakes recipe. Jules noted there is no flour in it, but Woody says the lab can't run that o |
| q_aa02 | jules, woody | jules, woody | 1 | 0.72 | 1.00 | 0.00 | 1044.92 | Woody found that 2.5 cups equals 591.5 ml. |
| q_aa03 | jules, woody | jules, woody | 1 | 0.67 | 1.00 | 0.00 | 18.23 | The team has converted the recipe's 800 g of cherry tomatoes to **28.2 oz** for you. This was found by [Jules] using a conversion tool and confirmed by [Woody]. |
| q_aa04 | jules, madeleine | jules | - | 0.00 | 0.00 | 0.00 | 10.81 | Jules: That recipe isn't in our files. Madeleine: My files (kb_nutrition) aren't indexed yet, so there's nothing from this desk. |
| q_aa05 | jules, buzz | buzz, jules | 2 | 0.56 | 1.00 | 1.00 | 12.76 | Yes, you have exactly 6 eggs in your fridge, which is more than the 4 needed for the shakshuka recipe. |
| q_mo01 | jules, buzz | jules | 2 | - | - | - | 8.86 | Jules: Pour in 1 cup of beer. Buzz: Every ingredient is in the pantry, amounts not checked: Easy thin pancakes; Three-ingredient peanut butter cookies. A few th |
| q_mo02 | jules, woody | jules | 1 | 1.00 | 1.00 | 0.00 | 10.07 | The team has one courgette (zucchini) chopped for the recipe. This was found by Jules. |
| q_mo03 | jules, madeleine | woody | - | 0.00 | 0.00 | 0.00 | 7.97 | Jules: That recipe isn't in our files. Madeleine: My files (kb_nutrition) aren't indexed yet, so there's nothing from this desk. |
| q_mo04 | jules | jules | 1 | 1.00 | 1.00 | 0.67 | 10.89 | The dumplings are made with plain flour, baking powder, a pinch of salt, suet, and water. They cook for another 20 minutes on top of the stew, as noted by Jules |
| q_mo05 | jules, madeleine | jules | 1 | 1.00 | 0.50 | 1.00 | 7.65 | Jules found that the Quick vegetarian chilli from r005 is vegan, takes only 35 minutes total, and serves 4. |
