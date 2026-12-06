# e7_profile_rtx4050

{"label": "e7_profile_rtx4050", "machine": "RTX 4050 Laptop 6 GB, 16 GB RAM, Windows 11, num_ctx 4096, other apps open", "config_hash": "58796503dda8", "num_ctx": 4096, "thinking": false, "prompt": "In about 120 words, explain how to keep a roast chicken juicy.", "retrieval_warmup_ms": 12556.3, "turns": ["How much flour goes in the thin pancakes?", "Convert 2 cups of milk to ml", "What in my pantry expires soon?", "how do i get a good crust on a steak in a pan", "thanks, that was helpful!"]}

| model | quantization | size_mb | on_gpu_share | vram_loaded_mb | vram_after_turns_mb | cold_load_ms | warm_tokens_per_s | warm_prompt_tokens_per_s | warm_ttft_ms | seconds_per_turn | tokens_per_turn |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen3.5:2b | Q8_0 | 2255 | 1.0 | 4383 | 4458 | 6628.8 | 60.4 | 719.6 | 52.8 | 5.8 | 3698 |
| qwen3.5:4b | Q4_K_M | 2995 | 1.0 | 5138 | 5120 | 5733.6 | 47.8 | 404.5 | 80.2 | 8.2 | 4528 |
| qwen3.5:4b-q8_0 | Q8_0 | 5462 | 0.66 | 5696 | 5658 | 11635.5 | 14.7 | 164.5 | 202.9 | 18.3 | 3831 |
