# e3_routing_shawn_40_pantry_action

{"label": "e3_routing_shawn_40_pantry_action", "config_hash": "fbd8ba32083a", "lead": "shawn", "model": "qwen3.5:4b", "embedder": "BAAI/bge-small-en-v1.5", "files": ["eval/routing.jsonl", "eval/contrib/aarya_routing.jsonl"], "train": 20, "test": 20, "tuned_on_train": {"train_loo_exact": 0.35, "k": 3, "min_share": 0.4, "train_exact": 0.8, "min_confidence": 0.7}, "llm_train_exact": 0.75}

| router | exact | exact_single | exact_multi | macro_f1 | mean_tokens | mean_ms | model_calls |
|---|---|---|---|---|---|---|---|
| llm | 0.6 | 12/16 | 0/4 | 0.824 | 799.1 | 2067.6 | 20 |
| embedding | 0.5 | 10/16 | 0/4 | 0.615 | 0 | 17.9 | 0 |
| hybrid | 0.6 | 12/16 | 0/4 | 0.842 | 720.8 | 1922.9 | 18 |

F1 per route (test split):

| router | jules | despereaux | henry | woody | buzz | madeleine | lassiter | none |
|---|---|---|---|---|---|---|---|---|
| llm | 0.444 | 0.8 | 1.0 | 0.8 | 0.889 | 0.857 | 0.8 | 1.0 |
| embedding | 0.571 | 0.667 | 0.571 | 0.286 | 0.571 | 0.4 | 0.857 | 1.0 |
| hybrid | 0.444 | 0.8 | 0.8 | 0.8 | 0.889 | 1.0 | 1.0 | 1.0 |

Confusion, single-route utterances (llm): gold -> predicted

- buzz: {'buzz': 2}
- despereaux: {'despereaux': 2}
- henry: {'henry': 1, 'multi': 1}
- jules: {'multi': 1, 'despereaux': 1}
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
- jules: {'multi': 1, 'despereaux': 1}
- lassiter: {'lassiter': 2}
- madeleine: {'madeleine': 2}
- none: {'none': 2}
- woody: {'woody': 1, 'multi': 1}
