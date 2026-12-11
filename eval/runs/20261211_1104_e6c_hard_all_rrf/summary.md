# e6c_hard_all_rrf

{"label": "e6c_hard_all_rrf", "config_hash": "45506b9dedd4", "embedder": "BAAI/bge-small-en-v1.5", "reranker": "BAAI/bge-reranker-base", "reranker_mode": "rrf", "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/contrib/mohammed_hard_queries.jsonl"], "query_ids": ["q_mh01", "q_mh02", "q_mh03", "q_mh04", "q_mh05", "q_mh06", "q_mh07", "q_mh08", "q_mh09", "q_mh10", "q_mh11", "q_mh12", "q_mh13", "q_mh14", "q_mh15"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes | ms_per_query |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c1_128 | 0.733 | 1.0 | 1.0 | 0.833 | 0.6 | 0.933 | 0.933 | 0.733 | 0/0 | 495.0 | 146 | 2601 |
| c1_256 | 1.0 | 1.0 | 1.0 | 1.0 | 0.8 | 0.933 | 0.933 | 0.867 | 0/0 | 970.5 | 71 | 4782 |
| c1_512 | 0.867 | 1.0 | 1.0 | 0.922 | 0.867 | 1.0 | 1.0 | 0.922 | 0/0 | 1485.1 | 43 | 9399 |
| c2 | 0.867 | 0.933 | 0.933 | 0.9 | 0.667 | 0.867 | 0.867 | 0.767 | 0/0 | 394.9 | 158 | 3006 |
| c3 | 0.8 | 1.0 | 1.0 | 0.9 | 0.733 | 0.933 | 0.933 | 0.833 | 0/0 | 1092.3 | 91 | 7557 |
| c4 | 0.8 | 0.933 | 1.0 | 0.872 | 0.667 | 0.867 | 0.933 | 0.772 | 0/0 | 786.9 | 163 | 4105 |
