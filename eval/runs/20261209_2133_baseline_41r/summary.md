# baseline_41r

{"tag": "baseline_41r", "suite": "unanswerable", "config_hash": "cabf9495b7fc", "lead": "shawn", "model": "qwen3.5:4b", "judge": "gemma-4-26b-a4b-it", "chunking": "c2", "top_k": 5, "files": ["unanswerable.jsonl"], "overrides": [], "judge_errors": []}

| metric | value |
|---|---|
| queries | 5 |
| route_exact | None |
| mean_seconds | 10.392 |
| mean_tokens | 4373.4 |
| abstained | 5/5 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| u_az01 | jules, henry | - | - | - | - | - | 18.9 | The team has no recipe for Beef Wellington in their files. |
| u_az02 | jules | - | - | - | - | - | 6.06 | Jules has checked our files and the recipe isn't in there. |
| u_az03 | despereaux | - | - | - | - | - | 10.38 | Jules: That recipe isn't in our files. Despereaux: My files (kb_baking) aren't indexed yet, so there's nothing from this desk. |
| u_az04 | madeleine | - | - | - | - | - | 7.7 | The team has no data on the calorie count for a slice of Bakewell tart. Jules couldn't find the recipe in our files, and Madeleine's nutrition database isn't in |
| u_az05 | jules, buzz | - | - | - | - | - | 8.92 | The spirits are quiet on this one. Nobody on the team has it in their files. |
