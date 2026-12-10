# baseline

{"tag": "baseline", "suite": "unanswerable", "config_hash": "8e084b6ae1c6", "lead": "shawn", "model": "qwen3.5:4b", "judge": "gemma-4-26b-a4b-it", "chunking": "c2", "top_k": 5, "files": ["unanswerable.jsonl"], "overrides": [], "judge_errors": []}

| metric | value |
|---|---|
| queries | 5 |
| route_exact | None |
| mean_seconds | 26.896 |
| mean_tokens | 4398.8 |
| abstained | 3/5 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| u_az01 | jules, henry | - | - | - | - | - | 25.66 | The team has no recipe for Beef Wellington in their files. |
| u_az02 | jules | - | - | - | - | - | 83.16 | Jules has checked our files and the recipe isn't in there. |
| u_az03 | despereaux | - | - | - | - | - | 9.66 | Jules: That recipe isn't in our files. Despereaux: My files (kb_baking) aren't indexed yet, so there's nothing from this desk. |
| u_az04 | madeleine | - | - | - | - | - | 7.0 | Jules: That recipe isn't in our files. Madeleine: My files (kb_nutrition) aren't indexed yet, so there's nothing from this desk. |
| u_az05 | jules, buzz | - | - | - | - | - | 9.0 | The spirits are quiet on this one. Nobody on the team has it in their files. |
