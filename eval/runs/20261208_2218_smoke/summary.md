# smoke

{"tag": "smoke", "suite": "main", "config_hash": "8e084b6ae1c6", "lead": "shawn", "model": "qwen3.5:4b", "judge": null, "chunking": "c2", "top_k": 5, "files": ["queries.jsonl"], "judge_errors": []}

| metric | value |
|---|---|
| queries | 2 |
| route_exact | 0.5 |
| mean_seconds | 35.9 |
| mean_tokens | 4896.5 |
| section_hit@1 | 0.5 |
| section_hit@3 | 1 |
| section_hit@5 | 1 |
| recipe_mrr | 1.0 |
| section_mrr | 0.75 |
| context_precision | None |
| context_precision_scored | 0 |
| context_recall | None |
| context_recall_scored | 0 |
| faithfulness | None |
| faithfulness_scored | 0 |

| id | route | expected | section rank | CP | CR | F | s | answer |
|---|---|---|---|---|---|---|---|---|
| q_az01 | jules, woody | jules | 1 | - | - | - | 64.24 | The spirits are a bit conflicted on this one. Jules says you need 300 ml of milk, but Woody's kitchen lab scale recipe suggests 600.0 ml. |
| q_az02 | jules | jules | 2 | - | - | - | 7.56 | According to Jules, the ratatouille recipe calls for 2 aubergines. |
