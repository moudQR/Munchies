# e6_easy_c2_base

{"label": "e6_easy_c2_base", "config_hash": "3155132527ea", "embedder": "BAAI/bge-small-en-v1.5", "reranker": null, "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/queries.jsonl", "eval/contrib/aarya_queries.jsonl", "eval/contrib/mohammed_queries.jsonl"], "query_ids": ["q_az01", "q_az02", "q_az03", "q_az04", "q_az05", "q_aa01", "q_aa02", "q_aa03", "q_aa04", "q_aa05", "q_mo01", "q_mo02", "q_mo03", "q_mo04", "q_mo05"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes | ms_per_query |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c2 | 1.0 | 1.0 | 1.0 | 1.0 | 0.867 | 1.0 | 1.0 | 0.933 | 2/2 | 400.1 | 120 | 76 |
