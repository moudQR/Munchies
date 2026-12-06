# e7_routing_2b_40

{"label": "e7_routing_2b_40", "config_hash": "58796503dda8", "lead": "shawn", "model": "qwen3.5:2b", "embedder": "BAAI/bge-small-en-v1.5", "files": ["eval/routing.jsonl", "eval/contrib/aarya_routing.jsonl"], "train": 20, "test": 20, "tuned_on_train": {"train_loo_exact": 0.35, "k": 3, "min_share": 0.4, "train_exact": 0.4, "min_confidence": 0.4}, "llm_train_exact": 0.35}

| router | exact | exact_single | exact_multi | macro_f1 | mean_tokens | mean_ms | model_calls |
|---|---|---|---|---|---|---|---|
| llm | 0.15 | 3/16 | 0/4 | 0.454 | 802.3 | 2137.4 | 20 |
| embedding | 0.5 | 10/16 | 0/4 | 0.615 | 0 | 20.9 | 0 |
| hybrid | 0.3 | 6/16 | 0/4 | 0.555 | 398.5 | 1055.3 | 10 |

F1 per route (test split):

| router | jules | despereaux | henry | woody | buzz | madeleine | lassiter | none |
|---|---|---|---|---|---|---|---|---|
| llm | 0.533 | 0.5 | 0.8 | 0.667 | 0.333 | 0.8 | 0.0 | 0.0 |
| embedding | 0.571 | 0.667 | 0.571 | 0.286 | 0.571 | 0.4 | 0.857 | 1.0 |
| hybrid | 0.444 | 0.5 | 0.571 | 0.333 | 0.571 | 0.5 | 0.857 | 0.667 |

Confusion, single-route utterances (llm): gold -> predicted

- buzz: {'invalid': 1, 'multi': 1}
- despereaux: {'despereaux': 1, 'jules': 1}
- henry: {'multi': 2}
- jules: {'multi': 2}
- lassiter: {'invalid': 1, 'jules': 1}
- madeleine: {'madeleine': 2}
- none: {'invalid': 2}
- woody: {'invalid': 1, 'multi': 1}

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

- buzz: {'invalid': 1, 'buzz': 1}
- despereaux: {'despereaux': 1, 'jules': 1}
- henry: {'multi': 1, 'henry': 1}
- jules: {'multi': 2}
- lassiter: {'multi': 1, 'lassiter': 1}
- madeleine: {'madeleine': 1, 'woody': 1}
- none: {'invalid': 1, 'none': 1}
- woody: {'invalid': 1, 'multi': 1}
