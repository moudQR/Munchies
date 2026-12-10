# e4_cards_off_answers

{"tag": "e4_cards_off_answers", "suite": "main", "config_hash": "7031d2f52ce8", "lead": "shawn", "model": "qwen3.5:4b", "judge": null, "chunking": "c2", "top_k": 5, "files": ["queries.jsonl"], "overrides": ["personas.cards=false"], "judge_errors": []}

| metric | value |
|---|---|
| queries | 15 |
| route_exact | 0.333 |
| mean_seconds | 12.619 |
| mean_tokens | 5093.6 |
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
| q_az01 | jules, woody | jules | 1 | - | - | - | 41.85 | You need 150 ml of milk for the thin pancakes, according to Woody. |
| q_az02 | jules | jules | 2 | - | - | - | 7.09 | Jules found that there are 2 aubergines needed for the ratatouille. |
| q_az03 | jules, woody | jules | 1 | - | - | - | 13.57 | Jules has it in their files: 2 cups of beef stock. |
| q_az04 | jules | jules | 1 | - | - | - | 6.88 | The recipe calls for 300 g of paella rice. |
| q_az05 | jules, buzz | jules | 1 | - | - | - | 9.47 | You'll need 1 cup peanut butter, 0.5 cup sugar, and 1 egg. |
| q_aa01 | jules, woody | jules | 1 | - | - | - | 13.94 | The spirits are quiet on this one. Nobody on the team has it in their files. |
| q_aa02 | jules, woody | jules, woody | 1 | - | - | - | 12.16 | 236.6 ml of water is required for the dal fry recipe, according to Woody's conversion. |
| q_aa03 | jules, woody | jules, woody | 1 | - | - | - | 13.0 | The recipe calls for 800 g of cherry tomatoes, which converts to 28.2 oz. |
| q_aa04 | jules, madeleine | jules | - | - | - | - | 13.29 | Jules: That recipe isn't in our files. Madeleine: My files (kb_nutrition) aren't indexed yet, so there's nothing from this desk. Despereaux: My files (kb_baking |
| q_aa05 | buzz, madeleine | buzz, jules | - | - | - | - | 8.23 | Yes, you have 6 eggs in your pantry, which is sufficient for making shakshuka. (found by buzz) |
| q_mo01 | jules, buzz | jules | 2 | - | - | - | 8.16 | Buzz: Every ingredient is in the pantry, amounts not checked: Easy thin pancakes; Three-ingredient peanut butter cookies. A few things short: Egg drop soup (mis |
| q_mo02 | jules, woody | jules | 1 | - | - | - | 11.27 | The vegan lentil lasagne uses 1 courgette, which is equivalent to 1 zucchini. |
| q_mo03 | jules, madeleine | woody | - | - | - | - | 8.07 | Jules: That recipe isn't in our files. Madeleine: My files (kb_nutrition) aren't indexed yet, so there's nothing from this desk. |
| q_mo04 | jules | jules | 1 | - | - | - | 8.08 | The dumplings are made with plain flour, baking powder, suet, and water. They cook for an additional 20 minutes after being placed on top of the stew. |
| q_mo05 | jules, buzz | jules | 1 | - | - | - | 14.22 | The Quick vegetarian chilli is vegan and takes only 35 minutes total. |
