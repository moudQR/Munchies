# e6c_easy_all_rrf

{"label": "e6c_easy_all_rrf", "config_hash": "45506b9dedd4", "embedder": "BAAI/bge-small-en-v1.5", "reranker": "BAAI/bge-reranker-base", "reranker_mode": "rrf", "top_k": 5, "k_values": [1, 3, 5], "query_files": ["eval/queries.jsonl"], "query_ids": ["q_az01", "q_az02", "q_az03", "q_az04", "q_az05", "q_aa01", "q_aa02", "q_aa03", "q_aa04", "q_aa05", "q_mo01", "q_mo02", "q_mo03", "q_mo04", "q_mo05"]}

| strategy | recipe_hit@1 | recipe_hit@3 | recipe_hit@5 | recipe_mrr | section_hit@1 | section_hit@3 | section_hit@5 | section_mrr | multi_chunk_all_sections | mean_context_tokens | nodes | ms_per_query |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c1_128 | 1.0 | 1.0 | 1.0 | 1.0 | 0.533 | 0.667 | 0.8 | 0.616 | 1/2 | 472.9 | 146 | 2560 |
| c1_256 | 1.0 | 1.0 | 1.0 | 1.0 | 0.867 | 1.0 | 1.0 | 0.933 | 2/2 | 957.5 | 71 | 4769 |
| c1_512 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 2/2 | 1548.5 | 43 | 8996 |
| c2 | 1.0 | 1.0 | 1.0 | 1.0 | 0.867 | 1.0 | 1.0 | 0.922 | 2/2 | 411.3 | 158 | 2920 |
| c3 | 0.933 | 1.0 | 1.0 | 0.967 | 0.6 | 0.867 | 0.933 | 0.739 | 1/2 | 1043.5 | 91 | 7831 |
| c4 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1/2 | 864.3 | 163 | 4441 |
