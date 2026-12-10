# e6_hard_base

{"label": "e6_hard_base", "config_hash": "3155132527ea", "embedder": "BAAI/bge-small-en-v1.5", "reranker": null, "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/contrib/mohammed_hard_queries.jsonl"], "query_ids": ["q_mh01", "q_mh02", "q_mh03", "q_mh04", "q_mh05", "q_mh06", "q_mh07", "q_mh08", "q_mh09", "q_mh10", "q_mh11", "q_mh12", "q_mh13", "q_mh14", "q_mh15"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes | ms_per_query |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c1_128 | 0.8 | 1.0 | 1.0 | 0.878 | 0.333 | 0.8 | 0.933 | 0.567 | 0/0 | 476.9 | 110 | 58 |
| c1_256 | 0.867 | 1.0 | 1.0 | 0.933 | 0.733 | 0.933 | 0.933 | 0.833 | 0/0 | 972.0 | 55 | 76 |
| c1_512 | 0.867 | 0.933 | 0.933 | 0.9 | 0.867 | 0.933 | 0.933 | 0.9 | 0/0 | 1516.5 | 33 | 158 |
| c2 | 0.867 | 0.867 | 0.933 | 0.883 | 0.533 | 0.8 | 0.867 | 0.683 | 0/0 | 373.0 | 120 | 208 |
| c3 | 0.867 | 1.0 | 1.0 | 0.933 | 0.6 | 0.933 | 0.933 | 0.767 | 0/0 | 1046.5 | 70 | 110 |
| c4 | 0.733 | 1.0 | 1.0 | 0.856 | 0.667 | 0.933 | 0.933 | 0.778 | 0/0 | 458.9 | 126 | 103 |
