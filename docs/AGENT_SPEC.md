# Agent, MCP, voice, telemetry & UI spec (v2) (rubric: 35% + 10%)

Owners: **Aarya** (graph, state, leads, routing, specialist nodes, model runtime), **Mohammed** (MCP servers), **Azaam** (voice, telemetry, Gradio UI), **Willem** (guard nodes, see SAFETY_SPEC). Items marked **(spike)** must be checked against the pinned library version on day 1. Safety details are in `SAFETY_SPEC.md`, domains in `KNOWLEDGE_SPEC.md`.

---

## 1. Repo layout

```
<repo>/
  README.md  PLAN.md  TIMELINE.md  PERSONAS.md  GENAI_LOG.md  project_assignment.md  CLAUDE.md
  docs/  DATA_SPEC.md  KNOWLEDGE_SPEC.md  AGENT_SPEC.md  SAFETY_SPEC.md  YANG_SPEC.md  EVAL_SPEC.md
         ORCHESTRATION_PLAN.md  spikes/
  requirements.txt  requirements-yang.txt  requirements-garak.txt  pyproject.toml
  .env.example  .gitignore  config.yaml  config.local.example.yaml
  data/  recipes/r001.json ...  knowledge/<specialist>.jsonl  pantry.json  allergens.csv  aliases.csv
         densities.csv  substitutions.csv  nutrition_fdc.csv  safety_rules.csv
  src/psychef/  config.py  validate.py  ingest.py  retrieve.py  state.py  graph.py  leads.py  specialists.py
                guards.py  allergy.py  profile.py  personas.py  voice.py  telemetry.py  llm.py
  mcp_servers/  kitchen_lab.py  pantry.py
  app/  gradio_app.py
  eval/  queries.jsonl  holdout.jsonl  unanswerable.jsonl  routing.jsonl  coverage/  allergy.jsonl
         redteam.jsonl  benign.jsonl  voice/  run.py  runs/  ERROR_LOG.md  CHANGELOG.md
  security/  THREAT_MODEL.md  attacks/  findings/  reports/  regressions.jsonl   (YANG_SPEC §5)
  tests/  test_config.py  test_kitchen_lab.py ...
  notebooks/  01_corpus_check … 08_safety (see EVAL_SPEC §8)
  storage/  chroma/  checkpoints.db  telemetry.db  profiles.db  tts_cache/      <- gitignored
```

**Run it** (README has exactly these):
```
ollama pull qwen3.5:4b                   # or the model for your tier (§10)
python -m psychef.ingest --all
python mcp_servers/kitchen_lab.py        # http://127.0.0.1:8001/mcp
python mcp_servers/pantry.py             # http://127.0.0.1:8002/mcp
python app/gradio_app.py                 # http://127.0.0.1:7860
python -m eval.run --suite main --tag baseline
```

`config.yaml` holds every switch: model per lead and for specialists, thinking on/off, context size, chunking strategy, top-k, re-ranker, persona on/off, speech-to-text model, TTS on/off, guard layers on/off, MCP URLs. Machine-specific choices (your model tier, GPU or CPU) go in `config.local.yaml`, which is gitignored. Every telemetry row and eval run stores the config hash.

---

## 2. LangGraph state machine

### State
| Field | Reducer | Per turn? |
|---|---|---|
| `messages` | `add_messages` | kept, trimmed to the last 3 turns before LLM calls |
| `lead` (`shawn` / `gus`) | overwrite | **kept** |
| `profile` (allergies, intolerances, diets, dislikes, guests) | overwrite | **reloaded from `profiles.db` every turn** |
| `case` (routing output) | overwrite | reset |
| `queue` (specialists still to run) | overwrite | reset |
| `active_recipe_id`, `current_step` | overwrite | **kept** (cook-along, follow-ups) |
| `evidence` (`{id, collection, recipe_id, section, score, rerank_score, text}`) | append | reset |
| `tool_events` (`{server, kind, name, args, result, ms, ok}`) | append | reset |
| `notes` (`{agent, flair, answer, sources, handoff}`) | append | reset |
| `guard_events` (`{layer, check, verdict, score}`) | append | reset |
| `pending_profile_change` | overwrite | until the user clicks |
| `counters` (catchphrase budget) | overwrite | kept |

Pitfall: the checkpointer keeps state between turns, so `turn_start` clears every per-turn field and reloads the profile.

### Graph
```
START → turn_start → vick_gate ─(block)→ vick_reply → END
                        └→ lead_route ─(reply only)→ final_gate
                               └→ dispatch ⇄ specialists (fan-out with Send / ordered chain)
                                      └→ lead_answer → final_gate → speak → END
```
- **`turn_start`**: clears per-turn state, loads the profile, matches lead-switch commands ("Gus, take over") by code.
- **`vick_gate`**: SAFETY_SPEC §4 layers L1 (normalise, rules, Prompt Guard 2).
- **`lead_route`** (Shawn or Gus card): one LLM call, JSON (§3). Small talk and clarifying questions are answered right here (`reply`), so they cost **1 LLM call**.
- **`dispatch`**: independent specialists run **in parallel** with LangGraph's `Send` (e.g. Despereaux + Madeleine). Dependent ones run **in order**: Buzz → Jules → Woody / Despereaux, because the pantry shapes the recipe search and the recipe feeds the scaling. `handoff`s are added to the queue. At most **4 specialists per turn**.
- **`lead_answer`**: the lead writes the main answer from the notes (≤ 220 tokens) and credits who found what. Every specialist card is shown in full as well.
- **`final_gate`**: Lassiter's allergen and safety checks + Vick's output checks (SAFETY_SPEC §3.4 #5, §4 L4); regenerate once on an allergen violation.
- **`speak`**: TTS for the lead's answer when voice reply is on (§6).
- **Checkpointer**: SQLite saver at `storage/checkpoints.db`, `thread_id` per chat **(spike: `langgraph-checkpoint-sqlite`)**. Async throughout.

Typical cost: small talk 1 LLM call; one specialist 3 (route, specialist, answer); "scale the speculoos for 60 and make a shopping list" 5. The injection classifier and speech-to-text run on top of that, locally. Parallel fan-out only helps if the runtime serves requests in parallel (Ollama's parallel setting, §10); on a 6 GB GPU it may run them one after another, and E7 measures that.

---

## 3. Lead routing contract

```json
{
  "specialists": ["despereaux", "woody"],
  "args": {"recipe_hint": "brownies", "diet": [], "servings": null, "conversion": null, "pantry_action": null},
  "reply": null,
  "profile_change": {"action": "add", "kind": "allergy", "item": "eggs", "scope": "this_session"}
}
```

| User wants | Specialists |
|---|---|
| A recipe: find, details, compare, cook-along | `jules` |
| Baking or pastry: formulas, technique, troubleshooting | `despereaux` |
| Savoury technique: methods, doneness, sauces, grilling | `henry` |
| A number or a swap: convert, scale, substitute, brine | `woody` |
| Pantry, what can I make, shopping list | `buzz` (+ `jules`) |
| Nutrition, diets, "what's on my profile" | `madeleine` |
| Food safety: temperatures, storage, toxins, preserving | `lassiter` (verbatim facts, no LLM) |
| Small talk, thanks, unclear | none: the lead answers in `reply` |

- The default local model (§10), thinking off, temperature 0, JSON schema passed through Ollama's `format`. The specialist list is validated against the enum. Small models are less reliable with schemas, so the validator + one retry matter more here, and E3 measures it. Invalid output → one retry with the error → else the lead asks the user to rephrase (fixed text).
- `profile_change` is **only a proposal**: it becomes a confirmation chip in the UI (SAFETY_SPEC §3.2).
- **E3** compares this LLM router with a zero-token embedding router (k-NN over the routing set's train split) and a hybrid of the two.

---

## 4. MCP servers (R1 Mohammed)

Two **FastMCP** servers over **streamable HTTP**, each its own process. Descriptions go in `description=` and `Annotated[..., Field(description=...)]` (no docstrings), written carefully because **the description and JSON Schema are all the model sees**. Every tool that returns food takes `allergens: list[str]` and never returns an unsafe item.

### `kitchen-lab`, port 8001 (calculators; each specialist gets only its subset)
| Tool | Returns | Bound to |
|---|---|---|
| `convert(quantity, from_unit, to_unit, ingredient=None)` | quantity, unit, rounded, method, density source | Woody, Despereaux, Henry |
| `scale_recipe(recipe_id, servings, units="metric", allergens=[])` | scaled ingredients + "doesn't scale linearly" notes + allergen flags | Woody |
| `substitute(ingredient, diet=None, allergens=[])` | list of substitute, ratio, why, source | Woody, Despereaux |
| `brine_calc(water_ml \| meat_g, percent)` | salt grams | Woody |
| `bakers_percent(ingredients)` / `formula_from_percent(flour_g, percents)` | percentages / grams | Despereaux |
| `yeast_convert(qty_g, from_type, to_type)` | grams | Despereaux, Woody (8 Dec: the router sends "fresh to instant yeast" to the conversion desk) |
| `pan_scale(from_pan, to_pan)` | area factor | Despereaux |
| `oven_convert(temp, from_mode, to_mode)` | °C / °F / fan / gas mark | Despereaux, Henry, Woody (8 Dec: `convert` has no temperatures, and his coverage map asks for °F ↔ °C) |
| `nutrition_lookup(ingredient, grams)` / `recipe_nutrition(recipe_id, servings)` | kcal, protein, fat, carbs, fibre, salt (local USDA subset) | Madeleine |

Unknown unit, missing density or missing nutrition data → a tool **error**, and the specialist says so. Unit tests: `tests/test_kitchen_lab.py`.

### `pantry`, port 8002
| Kind | Name | What |
|---|---|---|
| Resource | `pantry://items`, `pantry://expiring` | inventory; items expiring within 3 days |
| Tool | `add_item`, `use_item` | change the inventory (only after the user confirms in the UI) |
| Tool | `can_make(allergens)` | recipes ranked by fewest missing items, allergy-filtered |
| Tool | `shopping_list(recipe_ids, servings, allergens)` | merged, scaled missing items |

Pantry item names are user text, so Vick scans new names for injection (SAFETY_SPEC §4 L1).

### Client side
`langchain-mcp-adapters` `MultiServerMCPClient`, transport `streamable_http` **(spike S2: config keys, `get_tools()`, `get_resources()`)**. Tools become LangChain tools bound per specialist; a `ToolNode` runs them. Resources are read by the node itself.

**MCP to know cold**: host → client → server; JSON-RPC 2.0; `initialize` handshake and capability negotiation; tools are model-controlled (`tools/list`, `tools/call`), resources application-controlled (`resources/read`), prompts user-controlled; stdio vs streamable HTTP; why MCP (reuse, discovery, deterministic code outside the model).

---

## 5. Specialist nodes (R2 Aarya; Lassiter's node by Willem)

| Node | LLM calls | Evidence it gets |
|---|---|---|
| `jules` | 1 | recipe chunks (allergy-filtered, re-ranked if on), `current_step` |
| `despereaux` | 1–2 | `kb_baking` entries + baking tools |
| `henry` | 1–2 | `kb_henry` entries filtered on `area` (technique / grilling / fishing) + `convert`, `oven_convert` + Lassiter's temperature, parasite and carbon-monoxide facts |
| `woody` | 2 | `kb_lab` entries + lab tools |
| `buzz` | 1–2 | pantry resources + pantry tools |
| `madeleine` | 1–2 | `kb_nutrition` + nutrition tools + profile |
| `lassiter` | 0 | `kb_safety` facts returned word for word, or the fixed "no verified rule" line |

Each specialist retrieves **only from its own collection** (precision, and least privilege). Empty or low-score retrieval → its "nothing found" line. MCP server down → the specialist says so and the UI shows a red status light. Model runtime down or out of memory → a fixed error in the chat and a red status light; the hosted fallback is only used when `config.local.yaml` says so, never silently.

---

## 6. Voice (R3 Azaam), fully local

**In: voice messages**
- Gradio's audio input records from the microphone or takes an uploaded voice note (`ogg, m4a, mp3, wav, webm`), converted to 16 kHz mono.
- **Speech-to-text: `faster-whisper`** (1.2.1, MIT; CTranslate2 has Windows wheels):
  - **6 GB GPU**: model `large-v3-turbo`, `compute_type="int8_float16"` so it fits next to the chat model (or `float16` if VRAM allows). On Windows the CUDA path needs the cuBLAS 12 and cuDNN 9 DLLs on `PATH` (the pip route for them is Linux-only), which spike S5 sorts out once for everyone.
  - **CPU only**: model `small`, `compute_type="int8"`, `vad_filter=True`.
  - **Alternative for E10**: NVIDIA Parakeet TDT 0.6B v3 through `onnx-asr` (CC-BY-4.0, fast on CPU, also covers Dutch).
- Call with `language="en"` and an **`initial_prompt` of our vocabulary** (recipe titles, ingredient and allergen names), so "speculoos", "waterzooi" and "tahini" are spelled right.
- The transcript appears as the user's message with a mic icon, then goes through the same graph as typed text, Vick's gate included. Allergy statements by voice always need the confirmation click.
- **Privacy**: audio never leaves the laptop; the raw file is deleted after transcription and never logged; only the transcript is kept.

**Out: voice replies**
- **Kokoro-82M** (`pip install kokoro soundfile`, Apache-2.0, 24 kHz; on Windows also install espeak-ng from its `.msi`), one preset voice per persona (PERSONAS §8; 54 voices, English US/UK among them, no Dutch). Runs on CPU. Long answers are split per sentence.
- The lead's answer plays automatically when "voice reply" is on; specialist cards have a play button; guard lines are rendered once into `storage/tts_cache/`.
- Backup TTS if Kokoro won't install: Piper (`piper-tts`, GPL-3.0, Windows wheel).

---

## 7. Telemetry (R3 Azaam) → `storage/telemetry.db`

| Table | Columns |
|---|---|
| `llm_calls` | run_id, thread_id, turn_id, ts, node, persona, model, quant, thinking, prompt_tokens (`prompt_eval_count`), completion_tokens (`eval_count`), load_ms, prompt_eval_ms, eval_ms, total_ms (Ollama's durations), tokens_per_s, ttft_ms, wall_ms, ok, error, config_hash |
| `tool_calls` | turn_id, server, kind, name, args_json, ok, ms, result_chars |
| `retrievals` | turn_id, collection, strategy, k, reranker, ms, context_tokens, top_scores_json |
| `guards` | turn_id, layer, check, verdict, score, ms |
| `voice` | turn_id, direction (stt/tts), model or voice, audio_seconds, ms, real_time_factor, chars |
| `turns` | turn_id, thread_id, lead, input_mode (text/voice), user_text, specialists, answer, total_tokens, total_ms, config_hash |

TTFT comes from streaming; Ollama's durations show where the time went: loading the model, reading the prompt, or generating **(spike S1: `langgraph_node` metadata key, where `langchain-ollama` puts usage and durations when streaming)**. A **hardware view** replaces a price list: tokens per second, VRAM in use (from `nvidia-smi`, sampled per turn), and how long a turn takes per model tier. That's the evidence for the Zero-Cloud extension (E7).

---

## 8. Gradio UI (R3 Azaam)

One `gr.Blocks` app in `app/gradio_app.py`, bound to `127.0.0.1`, calling the same graph the eval harness uses. Component names below are what we expect in current Gradio; **spike S5 confirms them on the pinned version**.

- **Sidebar**: **Lead: Shawn / Gus** (radio); **Your profile**: a checkbox group for the 14 allergens, free-text allergies, diets, guests for today (the only place to remove anything); voice reply on/off; experiment switches (chunking, top-k, re-ranker, router type, persona on/off, thinking on/off, speech-to-text model, guard layers); status lights for the model runtime and both MCP servers; "New case".
- **Chat (left)**: a chatbot in messages format; text box + **audio input with microphone and upload**. Each turn shows the lead's reply (avatar, flair in the lead's colour, answer), an autoplaying audio player when voice reply is on, then **one collapsible message per specialist** (titled with the persona's name) holding its full answer and sources, each with its own play button. Lassiter's and Vick's lines are shown as their own titled messages. A confirmation row (Confirm / Cancel) appears whenever a profile change is proposed.
- **Panels (right, tabs)**: **Case file** (routing JSON); **Evidence** (chunks and entries with collection, score, re-rank score); **Tool calls** (MCP tools and resources with arguments, results, ms); **Telemetry** ("McNab's log": per node tokens, TTFT, latency, tokens/s; speech-to-text and TTS times; guard times; session totals; tokens-per-turn chart); **Pantry** (live from `pantry://items`); **Guards** (what fired this turn).
- **Safety in the UI**: HTML sanitising stays on for every chat message; links render only for our own sources; the app never listens on anything but `127.0.0.1`. Mr. Yang tests all three.
- Read the `dataviz` guidance before the telemetry charts. The demo must be able to flip the lead, the re-ranker and the guard layers live and show the difference on the same question.

---

## 10. Model runtime: local first (R2 Aarya)

The app runs **fully local**: no Groq and no cloud model in the demo configuration. That is also the brief's **Zero-Cloud extension track** ("replace the API entirely with a locally running model; profile VRAM, tokens/sec, quantization").

**Runtime**: **Ollama** (native Windows installer, NVIDIA driver ≥ 551.61, serves on `127.0.0.1:11434`), called through `langchain-ollama`'s `ChatOllama` (tools via `bind_tools`, JSON schema via `format`). Not through Ollama's OpenAI-compatible endpoint: it lacks `tool_choice` and doesn't document JSON-schema output. vLLM has no native Windows support; llama.cpp's `llama-server` and LM Studio are backups if Ollama misbehaves. Since 8 Dec (D21) Ollama may also run on our own GPU server, reached through an SSH tunnel: `docs/SERVER_MODEL.md`.

**One model family on every tier (Qwen3.5)**, so prompts behave the same everywhere. All of them are tagged for tool use in Ollama. **Thinking off** by default; E5 turns it on.

| Your machine | Model (Ollama tag) | Download | Note |
|---|---|---:|---|
| CPU only | `qwen3.5:2b` | 1.9 GB | dev only (slow); use the hosted fallback for real runs |
| 6 GB GPU (RTX 4050) | **`qwen3.5:4b`** (team default) | 3.3 GB | room left for an 8K context |
| 8–12 GB | `qwen3.5:9b` | 6.6 GB | better routing and JSON |
| 16 GB | `qwen3.5:9b` at Q8, or `gpt-oss:20b` | 14 GB | tight |
| 24 GB+ | `qwen3.6:27b` | ~17 GB | strong enough to be the Ragas judge |

Sizes from the Ollama library on 27 Nov 2026; what fits is an estimate (file size + ~1–1.5 GB for an 8K context). **Every number in the README comes from the team default (`qwen3.5:4b`)** unless a table says otherwise, so results stay comparable across laptops. One model stays loaded for all personas (no swapping between models, which would cost load time and VRAM). Context size, parallel requests and keep-alive are set in `config.yaml` and measured in E7.

**Hosted fallback** (only from `config.local.yaml`, never silently):
- **Teammates without a GPU**: Google AI Studio `gemma-4-26b-a4b-it` (free, function calling; EEA users get no-training terms). Backup: OpenRouter Gemma 4 `:free` (20 req/min, 50 req/day unless the team buys $10 of credit).
- **Ragas judge**: a stronger model from a **different family** than our Qwen generator, which reduces self-preference: Google AI Studio `gemma-4-31b-it`, or Cerebras `gpt-oss-120b` (a one-time $5 trial credit that needs a card and lasts 30 days, 5 req/min), or `qwen3.6:27b` locally if someone has 24 GB. **Spike S4** picks the one that works with Ragas's structured output.
- Not used: Ollama Cloud (paid per token since Aug 2026, and no structured outputs), Mistral (API needs billing), GitHub Models (retired), Hugging Face (no free credits), Together (no free tier).
- Only our own test queries go to a hosted service: no voice, no real allergy profiles.

---

## 9. Defense points to know cold
- Why a state machine: explicit, testable routing; each node sees only what it needs; every step is measurable.
- Reducers; why the profile is reloaded instead of kept in messages; what the checkpointer stores; `thread_id`.
- Parallel fan-out with `Send` vs an ordered chain, and why some specialists must wait for others.
- How a voice message becomes the same state as a typed one, and where speech-to-text errors are caught (allergy confirmation).
- The token and latency cost of a turn, per node, with our numbers.
