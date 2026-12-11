# e6c_hard_all_replace

{"label": "e6c_hard_all_replace", "config_hash": "49c2fad2bfeb", "embedder": "BAAI/bge-small-en-v1.5", "reranker": "BAAI/bge-reranker-base", "reranker_mode": "replace", "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/contrib/mohammed_hard_queries.jsonl"], "query_ids": ["q_mh01", "q_mh02", "q_mh03", "q_mh04", "q_mh05", "q_mh06", "q_mh07", "q_mh08", "q_mh09", "q_mh10", "q_mh11", "q_mh12", "q_mh13", "q_mh14", "q_mh15"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes | ms_per_query |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c1_128 | 0.6 | 0.867 | 0.933 | 0.736 | 0.533 | 0.733 | 0.733 | 0.633 | 0/0 | 506.7 | 146 | 2559 |
| c1_256 | 0.6 | 0.933 | 0.933 | 0.767 | 0.6 | 0.867 | 0.933 | 0.739 | 0/0 | 968.4 | 71 | 4792 |
| c1_512 | 0.733 | 0.933 | 0.933 | 0.822 | 0.733 | 0.933 | 0.933 | 0.822 | 0/0 | 1464.5 | 43 | 9104 |
| c2 | 0.8 | 0.867 | 0.867 | 0.833 | 0.533 | 0.8 | 0.8 | 0.656 | 0/0 | 413.5 | 158 | 2880 |
| c3 | 0.867 | 0.933 | 1.0 | 0.917 | 0.8 | 0.933 | 1.0 | 0.883 | 0/0 | 1159.9 | 91 | 6839 |
| c4 | 0.6 | 0.867 | 0.933 | 0.717 | 0.533 | 0.733 | 0.867 | 0.644 | 0/0 | 759.1 | 163 | 3983 |
