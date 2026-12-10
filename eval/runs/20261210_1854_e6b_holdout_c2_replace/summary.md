# e6b_holdout_c2_replace

{"label": "e6b_holdout_c2_replace", "config_hash": "49c2fad2bfeb", "embedder": "BAAI/bge-small-en-v1.5", "reranker": "BAAI/bge-reranker-base", "reranker_mode": "replace", "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/holdout.jsonl"], "query_ids": ["h_az05", "h_az06", "h_az07", "h_az08", "h_az09", "h_az10"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes | ms_per_query |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c2 | 0.5 | 1.0 | 1.0 | 0.722 | 0.5 | 1.0 | 1.0 | 0.722 | 0/0 | 399.7 | 158 | 2450 |
