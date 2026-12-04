# e1_chunking

{"label": "e1_chunking", "config_hash": "b4c4bcb93b58", "embedder": "BAAI/bge-small-en-v1.5", "top_k": 5, "query_files": ["eval/contrib/mohammed_queries.jsonl", "C:/Users/ALamiah/AppData/Local/Temp/claude/aa4f65c13b4a679f/815cc3a1-70ec-42ee-ad1d-f506d6d9ffef/scratchpad/azaam_queries.jsonl"], "query_ids": ["q_mo01", "q_mo02", "q_mo03", "q_mo04", "q_mo05", "q_az01", "q_az02", "q_az03", "q_az04", "q_az05"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | fragmentation_all_sections | mean_context_tokens | nodes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| c1_128 | 1.0 | 1.0 | 1.0 | 1.0 | 0.4 | 0.7 | 0.8 | 0.558 | 1/1 | 471.0 | 79 |
| c1_256 | 1.0 | 1.0 | 1.0 | 1.0 | 0.8 | 1.0 | 1.0 | 0.9 | 1/1 | 885.1 | 40 |
| c1_512 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1/1 | 1697.2 | 22 |
| c2 | 1.0 | 1.0 | 1.0 | 1.0 | 0.9 | 1.0 | 1.0 | 0.95 | 1/1 | 420.7 | 85 |
| c3 | 1.0 | 1.0 | 1.0 | 1.0 | 0.5 | 0.9 | 1.0 | 0.708 | 1/1 | 1090.2 | 48 |
| c4 | 1.0 | 1.0 | 1.0 | 1.0 | 0.9 | 0.9 | 0.9 | 0.9 | 1/1 | 470.5 | 92 |
