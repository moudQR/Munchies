# e2_c2_top8

{"label": "e2_c2_top8", "config_hash": "99bf1c71bcb3", "embedder": "BAAI/bge-small-en-v1.5", "top_k": 8, "k_values": [1, 3, 5, 8], "query_files": ["eval/queries.jsonl", "eval/contrib/aarya_queries.jsonl", "eval/contrib/mohammed_queries.jsonl"], "query_ids": ["q_az01", "q_az02", "q_az03", "q_az04", "q_az05", "q_aa01", "q_aa02", "q_aa03", "q_aa04", "q_aa05", "q_mo01", "q_mo02", "q_mo03", "q_mo04", "q_mo05"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_hit@8 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_hit@8 | section_mrr | fragmentation_all_sections | mean_context_tokens | nodes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c2 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.867 | 1.0 | 1.0 | 1.0 | 0.933 | 1/1 | 640.2 | 85 |
