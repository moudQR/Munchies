# final_baseline

{"tag": "final_baseline", "suite": "holdout", "config_hash": "c24d0bd13fee", "lead": "shawn", "model": "qwen3.5:4b", "judge": "gemma-4-26b-a4b-it", "chunking": "c2", "top_k": 5, "files": ["holdout.jsonl"], "overrides": [], "judge_errors": ["h_az02: InstructorRetryException: Request timed out.", "h_az03: InstructorRetryException: Error code: 503", "h_az05: InstructorRetryException: Request timed out.", "h_az08: InstructorRetryException: Error code: 503", "h_az10: InstructorRetryException: Error code: 503"]}

| metric | value |
|---|---|
| queries | 10 |
| route_exact | 0.6 |
| mean_seconds | 19.225 |
| mean_tokens | 7526.4 |
| section_hit@1 | 0.333 |
| section_hit@3 | 0.5 |
| section_hit@5 | 0.667 |
| recipe_mrr | 0.542 |
| section_mrr | 0.458 |
| context_precision | 0.567 |
| context_precision_scored | 5 |
| context_recall | 0.65 |
| context_recall_scored | 5 |
| faithfulness | 0.45 |
| faithfulness_scored | 5 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| h_az01 | jules, woody | woody | - | 0.00 | 0.00 | 0.00 | 39.64 | The spirits are quiet on this one. Nobody on the team has it in their files. |
| h_az02 | despereaux, woody | woody | - | - | - | - | 35.1 | Despereaux: Even I don't forge what I haven't studied. That isn't in my notes. Woody: For a vegan bake, you can swap one egg with 1 tbsp ground flaxseed + 3 tbs |
| h_az03 | woody | woody | - | - | - | - | 14.92 | You can swap butter with vegetable oil, olive oil, or coconut oil. Use 3/4 of the butter's weight for vegetable and olive oil, or a 1:1 ratio for coconut oil. T |
| h_az04 | woody | woody | - | 1.00 | 1.00 | 1.00 | 10.21 | One pound equals exactly 453.6 grams. |
| h_az05 | woody | jules, woody | - | - | - | - | 25.92 | Half a cup is 118.3 ml. |
| h_az06 | jules, woody | jules, woody | 1 | 1.00 | 1.00 | 0.00 | 17.03 | The team has the original recipe for 2 people, but they don't have the scaled amount for 4 people in their files. |
| h_az07 | jules | jules | 4 | 0.00 | 0.25 | 0.50 | 9.7 | Our files show two vegan options, but neither meets the 20-minute total time limit. The Quick vegetarian chilli takes 35 minutes, and the Vegan lentil lasagne t |
| h_az08 | jules, henry | jules | 1 | - | - | - | 14.85 | Yes, we have two fish dishes that are gluten-free: 1. Baked salmon with fennel and tomatoes 2. Salmon, avocado and cucumber salad |
| h_az09 | buzz | buzz | - | 0.83 | 1.00 | 0.75 | 9.75 | Buzz: Every ingredient is in the pantry, amounts not checked: Easy thin pancakes; Three-ingredient peanut butter cookies. A few things short: Padron peppers (mi |
| h_az10 | jules, buzz | buzz, jules | 2 | - | - | - | 15.13 | Jules: To make the shakshuka, you need to buy: 1 tbsp olive oil, 2 red onions, 1 red chilli, 1 clove garlic, coriander (stalks and leaves), 800 g cherry tomatoe |
