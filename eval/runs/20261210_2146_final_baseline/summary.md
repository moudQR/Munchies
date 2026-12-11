# final_baseline

{"tag": "final_baseline", "suite": "main", "config_hash": "c24d0bd13fee", "lead": "shawn", "model": "qwen3.5:4b", "judge": "gemma-4-26b-a4b-it", "chunking": "c2", "top_k": 5, "files": ["queries.jsonl"], "overrides": [], "judge_errors": ["q_az02: InstructorRetryException: Request timed out.", "q_aa04: InstructorRetryException: Request timed out.", "q_mo01: InstructorRetryException: Request timed out.", "q_mo03: InstructorRetryException: Request timed out.", "q_mo04: InstructorRetryException: Request timed out.", "q_mo05: InstructorRetryException: Request timed out."]}

| metric | value |
|---|---|
| queries | 15 |
| route_exact | 0.6 |
| mean_seconds | 11.626 |
| mean_tokens | 4585.6 |
| section_hit@1 | 0.667 |
| section_hit@3 | 0.8 |
| section_hit@5 | 0.8 |
| recipe_mrr | 0.8 |
| section_mrr | 0.733 |
| context_precision | 0.914 |
| context_precision_scored | 9 |
| context_recall | 0.963 |
| context_recall_scored | 9 |
| faithfulness | 0.889 |
| faithfulness_scored | 9 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| q_az01 | jules | jules | 1 | 1.00 | 1.00 | 1.00 | 12.96 | You need 300 ml of milk for the thin pancakes. |
| q_az02 | jules | jules | 2 | - | - | - | 8.16 | The team has found that the ratatouille recipe calls for 2 aubergines. |
| q_az03 | jules, henry | jules | 1 | 1.00 | 1.00 | 1.00 | 14.06 | The recipe calls for 2 cups of beef stock. |
| q_az04 | jules | jules | 1 | 1.00 | 1.00 | 1.00 | 8.98 | The recipe calls for 300 g of paella rice. |
| q_az05 | jules | jules | 1 | 0.83 | 1.00 | 1.00 | 8.29 | You'll need: - 1 cup peanut butter - 0.5 cup sugar - 1 egg |
| q_aa01 | jules | jules | 1 | 1.00 | 1.00 | 0.50 | 8.11 | Jules: Banana pancakes is in our files, but I couldn't find that in it. |
| q_aa02 | jules, woody | jules, woody | 1 | 0.72 | 1.00 | 1.00 | 16.07 | That's 591.5 ml of water. |
| q_aa03 | jules, woody | jules, woody | 1 | 0.67 | 1.00 | 1.00 | 16.39 | You need 28.2 oz of cherry tomatoes for the shakshuka. |
| q_aa04 | jules, madeleine | jules | - | - | - | - | 7.09 | Jules: Shakshuka (spicy tomato baked eggs) is in our files, but this turn's filters left it out: it isn't dairy free, it contains milk (feta). Madeleine: My fil |
| q_aa05 | buzz, madeleine | buzz, jules | - | 1.00 | 0.67 | 0.50 | 11.68 | Yes, you have 6 eggs in the fridge, which is enough for a standard shakshuka. |
| q_mo01 | jules, buzz | jules | 2 | - | - | - | 11.82 | Buzz: Every ingredient is in the pantry, amounts not checked: Easy thin pancakes; Three-ingredient peanut butter cookies. A few things short: Padron peppers (mi |
| q_mo02 | jules | jules | 1 | 1.00 | 1.00 | 1.00 | 10.12 | The recipe calls for 1 small courgette, chopped. |
| q_mo03 | jules, madeleine | woody | - | - | - | - | 17.61 | Jules: Silken tofu with sesame soy sauce is in our files, but this turn's filters left it out: it isn't gluten free, it contains gluten (soy sauce). Madeleine:  |
| q_mo04 | jules | jules | 1 | - | - | - | 9.44 | The dumplings are made with plain flour, baking powder, a pinch of salt, suet, and water. They cook for the final 20 minutes until risen. |
| q_mo05 | jules, buzz | jules | 1 | - | - | - | 13.61 | Jules: The Quick vegetarian chilli from r005 is vegan, takes only 35 minutes total, and serves 4. Buzz: A few things short: Padron peppers (missing padron peppe |
