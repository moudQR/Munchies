# e6d_easy_c2_gated

{"label": "e6d_easy_c2_gated", "config_hash": "d226ffb6e510", "embedder": "BAAI/bge-small-en-v1.5", "reranker": "BAAI/bge-reranker-base", "reranker_mode": "gated", "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/queries.jsonl"], "query_ids": ["q_az01", "q_az02", "q_az03", "q_az04", "q_az05", "q_aa01", "q_aa02", "q_aa03", "q_aa04", "q_aa05", "q_mo01", "q_mo02", "q_mo03", "q_mo04", "q_mo05"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes | ms_per_query |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c2 | 1.0 | 1.0 | 1.0 | 1.0 | 0.867 | 1.0 | 1.0 | 0.922 | 2/2 | 410.7 | 158 | 2171 |
