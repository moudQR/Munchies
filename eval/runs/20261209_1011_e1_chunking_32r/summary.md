# e1_chunking_32r

{"label": "e1_chunking_32r", "config_hash": "f4b1d989751e", "embedder": "BAAI/bge-small-en-v1.5", "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/queries.jsonl", "eval/contrib/aarya_queries.jsonl", "eval/contrib/mohammed_queries.jsonl"], "query_ids": ["q_az01", "q_az02", "q_az03", "q_az04", "q_az05", "q_aa01", "q_aa02", "q_aa03", "q_aa04", "q_aa05", "q_mo01", "q_mo02", "q_mo03", "q_mo04", "q_mo05"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| c1_128 | 1.0 | 1.0 | 1.0 | 1.0 | 0.4 | 0.667 | 0.733 | 0.539 | 1/2 | 465.6 | 113 |
| c1_256 | 1.0 | 1.0 | 1.0 | 1.0 | 0.867 | 1.0 | 1.0 | 0.933 | 2/2 | 921.2 | 56 |
| c1_512 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 2/2 | 1528.5 | 34 |
| c2 | 1.0 | 1.0 | 1.0 | 1.0 | 0.867 | 1.0 | 1.0 | 0.933 | 2/2 | 400.1 | 123 |
| c3 | 1.0 | 1.0 | 1.0 | 1.0 | 0.467 | 0.867 | 1.0 | 0.671 | 1/2 | 1012.3 | 72 |
| c4 | 0.933 | 1.0 | 1.0 | 0.967 | 0.733 | 0.8 | 0.8 | 0.767 | 1/2 | 461.7 | 129 |
