# e4_cards_off_41r

{"tag": "e4_cards_off_41r", "suite": "main", "config_hash": "759c0be26631", "lead": "shawn", "model": "qwen3.5:4b", "judge": "gemma-4-26b-a4b-it", "chunking": "c2", "top_k": 5, "files": ["queries.jsonl"], "overrides": ["personas.cards=false"], "judge_errors": ["q_az02: InstructorRetryException: Request timed out.", "q_aa05: InstructorRetryException: Error code: 503", "q_mo01: InstructorRetryException: Request timed out.", "q_mo05: InstructorRetryException: Request timed out."]}

| metric | value |
|---|---|
| queries | 15 |
| route_exact | 0.333 |
| mean_seconds | 11.863 |
| mean_tokens | 5433.933 |
| section_hit@1 | 0.667 |
| section_hit@3 | 0.8 |
| section_hit@5 | 0.8 |
| recipe_mrr | 0.8 |
| section_mrr | 0.733 |
| context_precision | 0.659 |
| context_precision_scored | 11 |
| context_recall | 0.818 |
| context_recall_scored | 11 |
| faithfulness | 0.485 |
| faithfulness_scored | 11 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| q_az01 | jules, woody | jules | 1 | 0.67 | 1.00 | 0.00 | 25.58 | You need 150 ml of milk for the thin pancakes, according to Woody. |
| q_az02 | jules | jules | 2 | - | - | - | 6.59 | Jules found that there are 2 aubergines needed for the ratatouille. |
| q_az03 | jules, woody | jules | 1 | 0.64 | 1.00 | 0.50 | 12.47 | Jules has it in their notes: you need 2 cups of beef stock. |
| q_az04 | jules | jules | 1 | 1.00 | 1.00 | 1.00 | 6.23 | The recipe calls for 300 g of paella rice. |
| q_az05 | jules, buzz | jules | 1 | 0.83 | 1.00 | 1.00 | 8.76 | You'll need 1 cup peanut butter, 0.5 cup sugar, and 1 egg. |
| q_aa01 | jules, woody | jules | 1 | 0.81 | 1.00 | 0.00 | 12.57 | The recipe for banana pancakes isn't in our files, so I can't tell you how much flour goes in. |
| q_aa02 | jules, woody | jules, woody | 1 | 0.63 | 1.00 | 0.50 | 19.3 | 3 cups equals 709.8 ml, according to Woody and Henry. |
| q_aa03 | jules, woody | jules, woody | 1 | 0.67 | 1.00 | 1.00 | 11.34 | You need 28.2 oz of cherry tomatoes. |
| q_aa04 | jules, madeleine | jules | - | 0.00 | 0.00 | 0.00 | 17.4 | Jules: That recipe isn't in our files. Madeleine: My files (kb_nutrition) aren't indexed yet, so there's nothing from this desk. |
| q_aa05 | buzz, madeleine | buzz, jules | - | - | - | - | 12.18 | Yes, you have 6 eggs in the fridge, which is sufficient for making shakshuka. (found by buzz) |
| q_mo01 | jules, buzz | jules | 2 | - | - | - | 7.51 | Buzz: Every ingredient is in the pantry, amounts not checked: Easy thin pancakes; Three-ingredient peanut butter cookies. A few things short: Padron peppers (mi |
| q_mo02 | jules, woody | jules | 1 | 1.00 | 1.00 | 0.33 | 11.19 | The team has a list of ingredients for the vegan lasagna, which includes 1 small courgette (zucchini) chopped. This information was found by Jules. |
| q_mo03 | jules, madeleine | woody | - | 0.00 | 0.00 | 0.00 | 7.89 | Jules: That recipe isn't in our files. Madeleine: My files (kb_nutrition) aren't indexed yet, so there's nothing from this desk. |
| q_mo04 | jules | jules | 1 | 1.00 | 1.00 | 1.00 | 6.84 | The dumplings are made with plain flour, baking powder, suet, and water. They cook for an additional 20 minutes after being placed on top of the stew. |
| q_mo05 | jules, buzz | jules | 1 | - | - | - | 12.09 | Buzz: A few things short: Padron peppers (missing padron peppers); Syrian green beans with olive oil (fasoliyyeh bi z-zayt) (missing cilantro, green beans); Qui |
