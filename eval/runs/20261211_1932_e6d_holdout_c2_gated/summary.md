# e6d_holdout_c2_gated

{"label": "e6d_holdout_c2_gated", "config_hash": "d226ffb6e510", "embedder": "BAAI/bge-small-en-v1.5", "reranker": "BAAI/bge-reranker-base", "reranker_mode": "gated", "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/holdout.jsonl"], "query_ids": ["h_az05", "h_az06", "h_az07", "h_az08", "h_az09", "h_az10"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes | ms_per_query |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c2 | 0.667 | 0.833 | 0.833 | 0.722 | 0.667 | 0.833 | 0.833 | 0.722 | 0/0 | 375.3 | 158 | 6148 |
