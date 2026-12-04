# Spike S1: the local model on a 6 GB laptop

Aarya, 2026-11-29. Script: `docs/spikes/s1_local_model.py`; every number below is in `docs/spikes/s1_results.json`.

**Machine**: RTX 4050 Laptop GPU (6141 MiB), 15.7 GB RAM, Windows 11, models on an NVMe SSD. Ollama **0.40.19** (127.0.0.1:11434, CUDA found). `qwen3.5:4b` = 4.2B parameters, **Q4_K_M**, capabilities completion, vision, tools, thinking. Python 3.11.9, `langchain-ollama` 1.2.0, `langgraph` 1.2.24, `langchain-core` 1.8.5. `num_ctx` 8192, temperature 0, thinking off. Other apps were open (Discord, a game recorder, a game), as they will be on a normal evening.

## Results

| # | Check | Result | Decision |
|---|---|---|---|
| 1 | Model tag | default `qwen3.5:4b` is Q4_K_M | E7 compares it with a Q8 tag, if one exists for 4b |
| 2 | Routing JSON (20 spike-only utterances, our real `leads.route`) | **20/20 valid on the first try**; **11/20 exact route**; median 1983 ms per routing call | The JSON schema via `format` is enough: no need for `9b` for valid JSON. **Routing accuracy is the weak point** (below) |
| 3 | `bind_tools` | called `convert` with `{quantity: 2, from_unit: "cups", to_unit: "grams", ingredient: "flour"}` | Woody's tool loop works as designed |
| 4 | Thinking | off: 2 tokens ("Yes"). **Default: 428 tokens, with nothing in `content` or `reasoning_content`**. On: 428 tokens, 1287 characters of reasoning | Always build models with `llm.make_model` (it sets `reasoning=False`). The default thinks silently: same answer, ~200× the tokens |
| 5 | Streaming | TTFT **110 ms** (warm, 26 prompt tokens); 147 tokens in 3438 ms; 44.2 tok/s generation, 276.2 tok/s prompt | The final chunk carries `usage_metadata` (input/output/total tokens) and `response_metadata` with `prompt_eval_count`, `eval_count`, `load_duration`, `prompt_eval_duration`, `eval_duration`, `total_duration`: **for Azaam's telemetry callback** |
| 6 | Speed and memory | loaded: Ollama reports 3209 MiB on the GPU; nvidia-smi goes from ~1.7–1.8 GB (other apps) to ~5.7–5.8 GB of 6.1 GB. Cold load **5.7–6.6 s** (4 runs), warm generation **41–44 tok/s** | `keep_alive: 30m` is right; warm the model up before a demo. **Only ~0.4 GB of VRAM is left**, so faster-whisper on the GPU next to the 4b model looks unlikely on this laptop: S5 measures it, CPU `small` int8 is the fallback |
| 7 | Two requests at once | sequential 2325 ms, `asyncio.gather` 2313 ms | Ollama served them one after the other. `Send` fan-out stays (it's the right structure), but it **buys no time here**. E7 tries `OLLAMA_NUM_PARALLEL=2` |
| 8 | Graph + `AsyncSqliteSaver` on Windows | "hi there": 1 call, 2085 ms. "Scale the waterzooi to 6 people": routed to jules + woody (stub notes), 2 calls, 5274 ms. **4 messages read back after reopening the database** | The checkpointer works on Windows |

The first cold load measured 95 s at 0.3 prompt tok/s, but it ran while pip was installing the venv onto the same drive. It was re-measured afterwards (`6_memory_rerun`) and isn't used.

## Routing misses (11/20 exact)

| Utterance | Expected | Got |
|---|---|---|
| How much butter goes into the speculoos? | jules | jules, woody |
| give me something vegan for dinner, under 30 min | jules | buzz, jules |
| how long should a steak rest after the pan | henry | jules, madeleine |
| I have no buttermilk, what can I use instead | woody | jules, woody |
| what can I cook with what I have | buzz, jules | buzz |
| how many calories in a bowl of waterzooi | jules, madeleine | madeleine |
| is rice that sat out overnight still safe to eat | lassiter | jules, madeleine |
| I caught two mackerel, how do I grill them and can I make ceviche | henry, lassiter | buzz, henry |
| im allergic to sesame btw, any hummus-free dips? | jules | jules, madeleine |

Patterns: **Lassiter was never picked (0/2)**, Jules is added when nobody asked for a recipe (3×), and one plain technique question went to the wrong desk. Some misses are defensible (Madeleine for an allergy statement). The sesame statement did produce the right proposal: `profile_change = add allergy sesame (always)`.

What follows:
- **Safety must not depend on routing.** Lassiter's `safety_rules.csv` triggers have to run on every input, whatever the route (SAFETY_SPEC §5 already plans this). Tell Willem.
- These 20 utterances are spike-only; they are not tuning data. The planned fix is few-shot examples from the routing **train** split (Wed 2), measured in E3 against the embedding router.

## Bugs this spike found (fixed)

1. **Catchphrase leak**: with `catchphrase_allowed=no`, the 4b model still wrote "I've heard it both ways." into the *answer*. Now the catchphrase line is only in the prompt when code allows it, and code strips it from the answer (and from the flair when not allowed). Tests: `test_catchphrase_*`.
2. **Free-text diet tags**: routing returned `diet: ["allergen_free"]`. `args.diet` is now limited to the five recipe diet keys (`vegetarian, vegan, gluten_free, dairy_free, nut_free`), so the retriever's filters map one-to-one.

## Not covered yet
- The hosted fallback (Google AI Studio, OpenRouter) is written but untested: no key on this laptop. Whoever has no GPU tests it.
- Q4 vs Q8 and `OLLAMA_NUM_PARALLEL=2`: E7.
- Multiple system messages: we send one system message (prefix → card → task → flags → profile), so it doesn't matter yet.
