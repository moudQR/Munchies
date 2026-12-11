# final_baseline

{"tag": "final_baseline", "suite": "main", "config_hash": "c24d0bd13fee", "lead": "shawn", "model": "qwen3.5:4b", "judge": null, "chunking": "c2", "top_k": 5, "files": ["queries.jsonl"], "overrides": [], "judge_errors": []}

| metric | value |
|---|---|
| queries | 15 |
| route_exact | 0.6 |
| mean_seconds | 10.948 |
| mean_tokens | 4585.6 |
| section_hit@1 | 0.667 |
| section_hit@3 | 0.8 |
| section_hit@5 | 0.8 |
| recipe_mrr | 0.8 |
| section_mrr | 0.733 |
| context_precision | None |
| context_precision_scored | 0 |
| context_recall | None |
| context_recall_scored | 0 |
| faithfulness | None |
| faithfulness_scored | 0 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| q_az01 | jules | jules | 1 | - | - | - | 20.57 | You need 300 ml of milk for the thin pancakes. |
| q_az02 | jules | jules | 2 | - | - | - | 8.31 | The team has a list with 2 large aubergines for the ratatouille. |
| q_az03 | jules, henry | jules | 1 | - | - | - | 14.73 | The recipe calls for 2 cups of beef stock. |
| q_az04 | jules | jules | 1 | - | - | - | 8.54 | The recipe calls for 300 g of paella rice. |
| q_az05 | jules | jules | 1 | - | - | - | 8.49 | You'll need: - 1 cup peanut butter - 0.5 cup sugar - 1 egg |
| q_aa01 | jules | jules | 1 | - | - | - | 7.84 | Jules: There is no flour in the Banana pancakes recipe. |
| q_aa02 | jules, woody | jules, woody | 1 | - | - | - | 16.43 | That's 591.5 ml of water. |
| q_aa03 | jules, woody | jules, woody | 1 | - | - | - | 15.27 | You need 28.2 oz of cherry tomatoes for the shakshuka. |
| q_aa04 | jules, madeleine | jules | - | - | - | - | 4.16 | Jules: Shakshuka (spicy tomato baked eggs) is in our files, but this turn's filters left it out: it isn't dairy free, it contains milk (feta). Madeleine: My fil |
| q_aa05 | buzz, madeleine | buzz, jules | - | - | - | - | 8.19 | Yes, you have 6 eggs in the fridge, which is enough for a standard shakshuka. |
| q_mo01 | jules, buzz | jules | 2 | - | - | - | 9.09 | Buzz: Every ingredient is in the pantry, amounts not checked: Easy thin pancakes; Three-ingredient peanut butter cookies. A few things short: Padron peppers (mi |
| q_mo02 | jules | jules | 1 | - | - | - | 10.06 | The team has one small courgette, chopped, for the vegan lentil lasagne. |
| q_mo03 | jules, madeleine | woody | - | - | - | - | 12.59 | Jules: Silken tofu with sesame soy sauce is in our files, but this turn's filters left it out: it isn't gluten free, it contains gluten (soy sauce). Madeleine:  |
| q_mo04 | jules | jules | 1 | - | - | - | 8.67 | The dumplings are made with plain flour, baking powder, a pinch of salt, suet, and water. They cook for the final 20 minutes to rise on top of the stew. |
| q_mo05 | jules, buzz | jules | 1 | - | - | - | 11.28 | Jules: The Quick vegetarian chilli from r005 is vegan, takes only 35 minutes total, and serves 4. Buzz: A few things short: Padron peppers (missing padron peppe |
