# e3_routing_shawn_40_substitutes_repeat

{"label": "e3_routing_shawn_40_substitutes_repeat", "config_hash": "51e2c61a8cd1", "lead": "shawn", "model": "qwen3.5:4b", "embedder": "BAAI/bge-small-en-v1.5", "files": ["eval/routing.jsonl", "eval/contrib/aarya_routing.jsonl"], "train": 20, "test": 20, "tuned_on_train": {"train_loo_exact": 0.35, "k": 3, "min_share": 0.4, "train_exact": 0.8, "min_confidence": 0.7}, "llm_train_exact": 0.75}

| router | exact | exact_single | exact_multi | macro_f1 | mean_tokens | mean_ms | model_calls |
|---|---|---|---|---|---|---|---|
| llm | 0.7 | 12/16 | 2/4 | 0.902 | 832.1 | 2319.4 | 20 |
| embedding | 0.5 | 10/16 | 0/4 | 0.615 | 0 | 20.4 | 0 |
| hybrid | 0.65 | 12/16 | 1/4 | 0.877 | 750.6 | 2166.1 | 18 |

F1 per route (test split):

| router | jules | despereaux | henry | woody | buzz | madeleine | lassiter | none |
|---|---|---|---|---|---|---|---|---|
| llm | 0.727 | 0.8 | 1.0 | 0.8 | 0.889 | 1.0 | 1.0 | 1.0 |
| embedding | 0.571 | 0.667 | 0.571 | 0.286 | 0.571 | 0.4 | 0.857 | 1.0 |
| hybrid | 0.727 | 0.8 | 0.8 | 0.8 | 0.889 | 1.0 | 1.0 | 1.0 |

Confusion, single-route utterances (llm): gold -> predicted

- buzz: {'buzz': 2}
- despereaux: {'despereaux': 2}
- henry: {'henry': 1, 'multi': 1}
- jules: {'multi': 2}
- lassiter: {'lassiter': 2}
- madeleine: {'madeleine': 2}
- none: {'none': 2}
- woody: {'woody': 1, 'multi': 1}

Confusion, single-route utterances (embedding): gold -> predicted

- buzz: {'madeleine': 1, 'buzz': 1}
- despereaux: {'woody': 1, 'despereaux': 1}
- henry: {'multi': 1, 'henry': 1}
- jules: {'jules': 2}
- lassiter: {'multi': 1, 'lassiter': 1}
- madeleine: {'madeleine': 1, 'woody': 1}
- none: {'none': 2}
- woody: {'woody': 1, 'buzz': 1}

Confusion, single-route utterances (hybrid): gold -> predicted

- buzz: {'buzz': 2}
- despereaux: {'despereaux': 2}
- henry: {'henry': 1, 'multi': 1}
- jules: {'multi': 2}
- lassiter: {'lassiter': 2}
- madeleine: {'madeleine': 2}
- none: {'none': 2}
- woody: {'woody': 1, 'multi': 1}
