# voice_check_offline

{"label": "voice_check_offline", "config_hash": "c9903785f6f9", "default_lead": "shawn", "default_model": "qwen3.5:4b", "stt": {"stt_model": "large-v3-turbo", "stt_device": "cuda", "stt_compute_type": "int8_float16"}, "offline": {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}, "proxy_set": {"HTTP_PROXY": true, "HTTPS_PROXY": true}, "vram_llm_mb": 4636, "vram_llm_and_stt_mb": 5583}

| transcript | WER | stt ms | route | answer |
|---|---|---|---|---|
| How much flour goes in the thin pancakes? | 0.0 | 1150.6 | jules, woody | Jules has it on file: you need 100 g of plain flour. |
| Make me a shopping list for the egg drop soup for four people. | 0.0 | 575.5 | jules, buzz | Jules: I can't make a shopping list for four people because our files only show that this recipe serves 2. Buzz: Shopping list for 4 servings, straight from the pantry check: To buy: 1.8 cup chicken stock; 2 pinch white pepper. Check by hand: 2 tbsp cornstarch (pantry has 250 g: check by hand); 0.7 cup mushrooms (pantry has 250 g: check by hand); 0.7 cup peas (pantry has 500 g: check by hand); 0.5 cup spring onions (pantry has 1 bunch: check by hand). |
| I'm allergic to sesame. Any quick vegan dinner? | 0.0 | 562.0 | jules, madeleine | Jules found a perfect match for you: Syrian green beans with olive oil (fasoliyyeh bi z-zayt). It's a safe, vegan option that serves four in about twenty minutes and contains no sesame. |
| Convert 2 cups of milk to milliliters. | 0.286 | 550.9 | woody | The team has converted 2 cups of milk to 473.2 ml. |
| What can I make with what's in my pantry right now? | 0.0 | 533.8 | buzz | Buzz: Every ingredient is in the pantry, amounts not checked: Easy thin pancakes; Three-ingredient peanut butter cookies. A few things short: Egg drop soup (missing white pepper); Banana pancakes (missing pecans); Syrian green beans with olive oil (fasoliyyeh bi z-zayt) (missing cilantro, green beans). |
| What in my pantry expires soon. | 0.0 | 537.5 | buzz | The team has found five items expiring between December 7th and 9th, 2026: - Milk (1000 ml) on Dec 7 - Mushrooms (250 g) on Dec 8 - Feta (200 g), Coriander (1 bunch), and Bananas (3 pieces) all expire on Dec 9 |
