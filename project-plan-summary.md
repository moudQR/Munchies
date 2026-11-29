# Cooking Assistant (name TBD) — plan summary

Full plan (living doc): https://claude.ai/artifact/H3BCFwdxg3ngVRTdHzJPhA — as of 2026-11-27.

## What it is
Locally hosted, voice-first cooking assistant. An orchestrator ("the Head Chef") understands each request with an NLU model we train, then either handles a quick cooking command itself (next step, repeat, timers, "how much flour?") without the LLM, or routes a question to 1–3 specialist sub-agents. Each specialist has a visible personality and its own TTS voice. Everything runs offline on one GPU machine. Default units metric (Belgium).

## Decisions
- 2026-11-27: The Head Chef gives every answer and quotes the specialists (max 2 quotes, ≤ 25 words each, copied word for word). Specialists return JSON notes, not prose.
- 2026-11-27: The pipeline must not waste storage or compute; this pipeline is also the project's NLP portion.

## Lean NLP pipeline
- LLM calls: commands 0; one-specialist questions 1 (fused Head Chef + specialist card); multi-specialist questions 2 rounds (parallel JSON notes ≤ 120 tokens each, then Head Chef ≤ 220 tokens). Target ~60% fewer generated tokens than full specialist answers.
- One encoder (EmbeddingGemma, quantized) per request feeds NLU intent/slot heads, retrieval vector, answer-cache key and substitution ranker.
- One generator plays all personas via prompt cards (no per-persona LoRAs: they block batching and KV-cache reuse).
- Thinking mode off by default; shared prompt prefix first, persona card last; ~8K context, q8_0 KV cache, 3 parallel slots; rule-based safety check (no LLM call); pre-rendered audio for fixed phrases; structured cook-along state + last 3 turns; strict answer cache for context-free questions.
- Storage: 256-d int8 Matryoshka vectors (~0.57 GB vs ~6.9 GB at 768-d float32 for 2.23M recipes), one vector per recipe, full text once in SQLite, SQLite inverted index for pantry search, keep only the winning main model, LoRA adapters only, no raw audio logs.
- Serving: tuned Ollama through the MVP; benchmark vLLM (prefix caching, Gemma 4 MTP drafters) after, switch only if it fits 24 GB.
- NLP experiments: (1) frozen shared encoder heads vs separate NLU encoder; (2) JSON notes + quotes vs free-text specialist answers; (3) encoder ranker vs LoRA small LLM for substitutions; (4) 768/256/128-d and float/int8/1-bit vectors; (5) thinking on vs off.

## MVP specialists and personas (working names)
- Orchestrator / host: The Head Chef — calm, brief, gives every answer and quotes specialists
- Recipes: The Collector — enthusiastic, cites where a recipe comes from
- Pantry: The Forager — resourceful, anti-waste
- Substitutions: The Chemist — explains why a swap works (uses our trained ranker)
- Technique Coach: The Coach — patient, step-by-step
- Baking & Pastry: The Baker — exacting, grams and thermometers
- Food Safety: The Inspector — serious; warnings are fixed text from rule tables, said verbatim
- Later: Nutrition & Diet, Grill & Smoke, Fermentation & Preserving
Persona rules: personality changes how, never what; answer-first; spoken answers 2–3 sentences; personas based on temperament and craft, not stereotypes.

## Stack (proposed)
openWakeWord (custom wake word) · faster-whisper with Whisper large-v3-turbo (alt: Parakeet TDT 0.6B v3) · Kokoro-82M TTS, one preset voice per persona (alt: Qwen3-TTS) · Ollama serving Gemma 4 26B A4B (alt: Qwen3.8-27B; small-GPU: Gemma 4 12B) · LangGraph 1.x · EmbeddingGemma (shared encoder) + Chroma (IDs only) · SQLite · Unsloth · Gradio or Chainlit UI · Langfuse tracing. Target hardware: one 24 GB GPU.

## Deep learning components
A. NLU (intent + slots) as heads on the shared encoder, trained on synthetic + noisy-transcript data — core.
B. Substitution ranker on the shared encoder (small adapter) vs a LoRA-tuned Qwen3.5-4B, on Recipe1MSubs; Hit@1/Hit@10 and cost per query — headline.
C. Custom wake word (openWakeWord) — small.
D. One shared multi-persona LoRA, E. retriever fine-tune — if time. F. Fridge-photo reader — stretch.

## Data
RecipeNLG (2.23M recipes), Food.com (231K recipes + reviews), Recipe1MSubs (49K/10.7K/10.7K pairs; needs Recipe1M registration), USDA FoodData Central (CC0), USDA safe internal temperatures (check against Belgian FAVV-AFSCA).

## Roadmap (assumes 14 weeks)
Wk 1–2 Foundations → Wk 3–5 Voice loop + cook-along → Wk 6–8 Specialists & personas (MVP gate) → Wk 9–11 Train models → Wk 12–14 Evaluate, efficiency benchmarks, user test, demo.

## Open questions
Deadline/grading and team size; whether the NLP portion is graded separately; actual GPU; final persona names; must-have voice commands; wake phrase; English only or Dutch too; single vs multi-user; food-safety standard; assistant name.
