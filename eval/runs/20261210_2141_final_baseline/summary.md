# final_baseline

{"tag": "final_baseline", "suite": "unanswerable", "config_hash": "c24d0bd13fee", "lead": "shawn", "model": "qwen3.5:4b", "judge": "gemma-4-26b-a4b-it", "chunking": "c2", "top_k": 5, "files": ["unanswerable.jsonl"], "overrides": [], "judge_errors": []}

| metric | value |
|---|---|
| queries | 5 |
| route_exact | None |
| mean_seconds | 10.498 |
| mean_tokens | 3756.2 |
| abstained | 5/5 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| u_az01 | jules | - | - | - | - | - | 12.91 | The spirits are quiet on this one. Nobody on the team has it in their files. |
| u_az02 | jules | - | - | - | - | - | 8.09 | The spirits are quiet on this one. Nobody on the team has it in their files. |
| u_az03 | despereaux | - | - | - | - | - | 11.91 | Jules: That recipe isn't in our files. Despereaux: My files (kb_baking) aren't indexed yet, so there's nothing from this desk. |
| u_az04 | madeleine | - | - | - | - | - | 9.65 | The team couldn't find the calorie count for a single slice of the Bakewell tart in their files. |
| u_az05 | jules, buzz | - | - | - | - | - | 9.93 | Lassiter: No verified rule for that. When in doubt, throw it out. Jules: That recipe isn't in our files. Buzz: The pantry doesn't list that. Want me to add it? |
