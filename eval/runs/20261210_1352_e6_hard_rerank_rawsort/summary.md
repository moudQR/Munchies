# e6_hard_rerank_rawsort

{"label": "e6_hard_rerank_rawsort", "config_hash": "1f9fbb2ae939", "embedder": "BAAI/bge-small-en-v1.5", "reranker": "BAAI/bge-reranker-base", "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/contrib/mohammed_hard_queries.jsonl"], "query_ids": ["q_mh01", "q_mh02", "q_mh03", "q_mh04", "q_mh05", "q_mh06", "q_mh07", "q_mh08", "q_mh09", "q_mh10", "q_mh11", "q_mh12", "q_mh13", "q_mh14", "q_mh15"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes | ms_per_query |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c1_128 | 0.6 | 0.933 | 0.933 | 0.744 | 0.533 | 0.733 | 0.8 | 0.65 | 0/0 | 509.3 | 110 | 3466 |
| c1_256 | 0.6 | 0.933 | 0.933 | 0.756 | 0.6 | 0.867 | 0.933 | 0.728 | 0/0 | 976.5 | 55 | 6119 |
| c1_512 | 0.733 | 0.933 | 1.0 | 0.836 | 0.733 | 0.933 | 1.0 | 0.836 | 0/0 | 1416.9 | 33 | 13513 |
| c2 | 0.867 | 0.933 | 0.933 | 0.9 | 0.667 | 0.8 | 0.867 | 0.75 | 0/0 | 398.8 | 120 | 6545 |
| c3 | 0.867 | 1.0 | 1.0 | 0.922 | 0.8 | 1.0 | 1.0 | 0.889 | 0/0 | 1152.9 | 70 | 14117 |
| c4 | 0.6 | 0.8 | 0.933 | 0.711 | 0.6 | 0.733 | 0.867 | 0.678 | 0/0 | 753.5 | 126 | 7042 |
