# e6e_holdout_c1_256_vs_c2_rrf

{"label": "e6e_holdout_c1_256_vs_c2_rrf", "config_hash": "711afe69954f", "embedder": "BAAI/bge-small-en-v1.5", "reranker": "BAAI/bge-reranker-base", "reranker_mode": "rrf", "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/holdout.jsonl"], "query_ids": ["h_az05", "h_az06", "h_az07", "h_az08", "h_az09", "h_az10"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes | ms_per_query |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c1_256 | 0.667 | 0.667 | 0.667 | 0.667 | 0.667 | 0.667 | 0.667 | 0.667 | 0/0 | 976.0 | 71 | 21026 |
| c2 | 0.667 | 0.833 | 0.833 | 0.722 | 0.667 | 0.833 | 0.833 | 0.722 | 0/0 | 375.3 | 158 | 13436 |
