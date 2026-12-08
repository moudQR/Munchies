# e1_chunking_15q

{"label": "e1_chunking_15q", "config_hash": "1a45c2f9c2f6", "embedder": "BAAI/bge-small-en-v1.5", "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/queries.jsonl", "eval/contrib/aarya_queries.jsonl", "eval/contrib/mohammed_queries.jsonl"], "query_ids": ["q_az01", "q_az02", "q_az03", "q_az04", "q_az05", "q_aa01", "q_aa02", "q_aa03", "q_aa04", "q_aa05", "q_mo01", "q_mo02", "q_mo03", "q_mo04", "q_mo05"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | fragmentation_all_sections | mean_context_tokens | nodes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| c1_128 | 1.0 | 1.0 | 1.0 | 1.0 | 0.4 | 0.667 | 0.733 | 0.539 | 1/1 | 466.1 | 79 |
| c1_256 | 1.0 | 1.0 | 1.0 | 1.0 | 0.867 | 1.0 | 1.0 | 0.933 | 1/1 | 912.3 | 40 |
| c1_512 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1/1 | 1687.7 | 22 |
| c2 | 1.0 | 1.0 | 1.0 | 1.0 | 0.867 | 1.0 | 1.0 | 0.933 | 1/1 | 411.6 | 85 |
| c3 | 1.0 | 1.0 | 1.0 | 1.0 | 0.533 | 0.933 | 1.0 | 0.717 | 1/1 | 1061.0 | 48 |
| c4 | 1.0 | 1.0 | 1.0 | 1.0 | 0.8 | 0.8 | 0.8 | 0.8 | 1/1 | 459.6 | 92 |
