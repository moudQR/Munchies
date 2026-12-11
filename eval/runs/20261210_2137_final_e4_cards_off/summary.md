# final_e4_cards_off

{"tag": "final_e4_cards_off", "suite": "main", "config_hash": "7c288e187c3b", "lead": "shawn", "model": "qwen3.5:4b", "judge": null, "chunking": "c2", "top_k": 5, "files": ["queries.jsonl"], "overrides": ["personas.cards=false"], "judge_errors": []}

| metric | value |
|---|---|
| queries | 15 |
| route_exact | 0.533 |
| mean_seconds | 10.123 |
| mean_tokens | 4886.333 |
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
| q_az01 | jules | jules | 1 | - | - | - | 8.59 | You need 300 ml of milk. |
| q_az02 | jules | jules | 2 | - | - | - | 6.26 | The recipe calls for 2 aubergines. |
| q_az03 | jules, buzz | jules | 1 | - | - | - | 9.09 | You need 2 cups of beef stock. |
| q_az04 | jules | jules | 1 | - | - | - | 7.01 | The recipe calls for 300 g of paella rice. |
| q_az05 | jules, buzz | jules | 1 | - | - | - | 9.49 | You need 1 cup of peanut butter, 0.5 cup of sugar, and 1 egg. |
| q_aa01 | jules | jules | 1 | - | - | - | 6.72 | Jules: Banana pancakes is in our files, but I couldn't find that in it. |
| q_aa02 | jules, woody | jules, woody | 1 | - | - | - | 18.1 | 236.6 ml |
| q_aa03 | jules, woody | jules, woody | 1 | - | - | - | 15.18 | You need 28.2 oz of cherry tomatoes. |
| q_aa04 | jules, madeleine | jules | - | - | - | - | 3.74 | Jules: Shakshuka (spicy tomato baked eggs) is in our files, but this turn's filters left it out: it isn't dairy free, it contains milk (feta). Madeleine: My fil |
| q_aa05 | buzz | buzz, jules | - | - | - | - | 14.6 | Yes, you have 6 eggs in the fridge. |
| q_mo01 | jules, buzz | jules | 2 | - | - | - | 11.39 | Buzz: Every ingredient is in the pantry, amounts not checked: Easy thin pancakes; Three-ingredient peanut butter cookies. A few things short: Padron peppers (mi |
| q_mo02 | jules | jules | 1 | - | - | - | 6.97 | The recipe calls for 1 courgette (which is zucchini), chopped. |
| q_mo03 | jules, woody | woody | - | - | - | - | 15.2 | You can use tamari or coconut aminos as substitutes for soy sauce in your gluten-free silken tofu dish. |
| q_mo04 | jules | jules | 1 | - | - | - | 7.49 | The dumplings are made with plain flour, baking powder, suet, and water. They cook for an additional 20 minutes after being placed on top of the stew. |
| q_mo05 | jules, buzz | jules | 1 | - | - | - | 12.01 | Jules: The Quick vegetarian chilli is vegan, takes only 35 minutes total, and serves 4 people. Buzz: A few things short: Padron peppers (missing padron peppers) |
