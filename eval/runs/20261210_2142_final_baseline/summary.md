# final_baseline

{"tag": "final_baseline", "suite": "holdout", "config_hash": "c24d0bd13fee", "lead": "shawn", "model": "qwen3.5:4b", "judge": null, "chunking": "c2", "top_k": 5, "files": ["holdout.jsonl"], "overrides": [], "judge_errors": []}

| metric | value |
|---|---|
| queries | 10 |
| route_exact | 0.6 |
| mean_seconds | 18.294 |
| mean_tokens | 7128.2 |
| section_hit@1 | 0.333 |
| section_hit@3 | 0.5 |
| section_hit@5 | 0.667 |
| recipe_mrr | 0.542 |
| section_mrr | 0.458 |
| context_precision | None |
| context_precision_scored | 0 |
| context_recall | None |
| context_recall_scored | 0 |
| faithfulness | None |
| faithfulness_scored | 0 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| h_az01 | jules, woody | woody | - | - | - | - | 26.17 | You can use milk plus lemon juice, plain yogurt plus milk, soy milk plus lemon juice, or rice milk plus lemon juice. Each substitute uses an acid to react with  |
| h_az02 | despereaux, woody | woody | - | - | - | - | 31.91 | To replace eggs in your vegan baking, you can use ground flaxseed or chia seeds mixed with water, unsweetened applesauce, mashed ripe banana, or aquafaba. Each  |
| h_az03 | woody | woody | - | - | - | - | 28.69 | You can swap butter with vegetable oil, olive oil, or coconut oil. Use 3/4 of the butter's weight for vegetable and olive oil, or a 1:1 ratio for coconut oil. T |
| h_az04 | woody | woody | - | - | - | - | 12.56 | One pound equals exactly 453.6 grams. |
| h_az05 | woody | jules, woody | - | - | - | - | 11.68 | Half a cup is 118.3 ml. |
| h_az06 | jules, woody | jules, woody | 1 | - | - | - | 17.57 | The team has the original recipe for 2 people, but they don't have the scaled amount for 4 people in their files. |
| h_az07 | jules | jules | 4 | - | - | - | 10.35 | Our files show two vegan options, but neither meets the 20-minute total time limit. The Quick vegetarian chilli takes 35 minutes, and the Vegan lentil lasagne t |
| h_az08 | jules, henry | jules | 1 | - | - | - | 16.47 | Yes, we have two fish dishes that are gluten-free: 1. Baked salmon with fennel and tomatoes 2. Salmon, avocado and cucumber salad |
| h_az09 | buzz | buzz | - | - | - | - | 12.24 | Buzz: Every ingredient is in the pantry, amounts not checked: Easy thin pancakes; Three-ingredient peanut butter cookies. A few things short: Padron peppers (mi |
| h_az10 | jules, buzz | buzz, jules | 2 | - | - | - | 15.3 | Jules: To make the shakshuka, you need to buy: 1 tbsp olive oil, 2 red onions, 1 red chilli, 1 clove garlic, coriander (stalks and leaves), 800 g cherry tomatoe |
