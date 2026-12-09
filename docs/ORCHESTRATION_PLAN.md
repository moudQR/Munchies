# Orchestration & runtime: Aarya's work plan

Owner **Aarya** (R2). Written 2026-11-29, updated as work lands. Rubric: **Agent Orchestration & MCP (35%)**, the graph half of it; the **Zero-Cloud extension**; my share of Telemetry (10%) and Process (10%). The design is in `AGENT_SPEC.md` §2, §3, §5, §10 and `PERSONAS.md`; this file says **what I build, in what order, what I need from whom and how I'll know it works**.

---

## 1. What's mine and what isn't

| Mine | Not mine (I call it through an interface, §3) |
|---|---|
| `config.yaml`, `config.py` (done 29 Nov) | retrievers, chunking, Chroma (Mohammed) |
| `llm.py`: Ollama runtime + hosted fallback + JSON calls with retry | both MCP servers (Mohammed) |
| `state.py`: the typed state and the interfaces in §3 | telemetry callback and tables (Azaam) |
| `leads.py`: Shawn/Gus routing call, answer call, the switch | Gradio UI, voice in and out (Azaam) |
| `graph.py`: turn_start, dispatch (parallel `Send` + ordered chain), checkpointer, `run_turn` | Vick's gate, Lassiter's node and output scan, profile DB (Willem) |
| `specialists.py`: Jules, Despereaux, Henry, Woody, Buzz, Madeleine | eval runner and suites (Azaam) |
| `personas.py`: cards, flags, catchphrase budget, "nothing found" lines | Mr. Yang (Willem) |
| Embedding + hybrid router (E3), **E3, E7, E9**, Zero-Cloud evidence | |
| Packs: Henry **grilling** (~22) and **technique** (~29); **pantry seed** (~25 items) | |
| Checking: `kb_lab`, Henry **fishing**, `kb_safety` (with Azaam) + their coverage tests | |
| Integration lead at the MVP gate; README + GenAI disclosure assembly | |

## 2. Where I stand (Sun 29 Nov)

| TIMELINE item for Fri 27 – Sun 29 | State |
|---|---|
| Repo skeleton, `config.yaml` | **done** (this commit), pins resolved on Python 3.11 |
| Ollama runtime wrapper + hosted fallback | **done** (`llm.py`); the fallback is untested (no key here) |
| **S1**: `qwen3.5:4b` with tools, JSON schema, TTFT, tokens/s | **done**: `docs/spikes/S1_local_model.md` |
| Graph skeleton with stub nodes | **done** (`state.py`, `graph.py`, `stubs.py`, `specialists.py`), and Monday's routing + answer calls and lead switch (`leads.py`) with it; 34 tests |
| First persona cards | **done** (`personas.py`) |
| 5 of my 10 recipes | **all 10 done** (r011–r020, branch `aarya/recipes`); need a checker |

Update 29 Nov evening: everything caught up, recipes included. The S1 headline for the group: valid JSON 20/20, routing exact 11/20 (Lassiter never picked), ~42 tok/s, ~0.4 GB VRAM left with the model loaded.

Update 4 Dec: `main` merged in (merge not committed yet). All six specialist nodes are real (`specialists.py`, one skeleton, tools and servers per specialist in `config.yaml`), on `stub_retrieve.py` until Mohammed's `retrieve.py` exists; `run_turn(text, thread_id, ...)` runs one shared graph with the SQLite checkpointer and a lock per thread; telemetry metadata goes on every model call. Codex review in three rounds (see GENAI_LOG for what was fixed and what was rejected). 113 tests. **Tue 1 done:** the live 3-specialist turn ran end to end on `qwen3.5:4b` with evidence, tool events and telemetry rows (`num_ctx` 4096 on my 6 GB laptop). Specialists now see only the current turn (as in AGENT_SPEC §5); the router writes follow-ups into args. Open answer-quality problems for the eval: Woody rounds tool numbers himself (0.4732 l became "0.5 liters"), the router invents args (`diet: vegan` for cookies, no `servings`), and Henry and Despereaux make tool calls that aren't needed. Not built yet: the pantry MCP server (Buzz answers "server not answering"), the knowledge collections (specialists say "not indexed").
Update 4 Dec afternoon: Henry grilling (22) and technique (29) drafts in `data/knowledge/henry.jsonl`, waiting for Mohammed's check (`verified_by` empty, so ingest refuses them). My 5 queries, 20 routing utterances and 15 attacks are in `eval/contrib/` for Azaam to merge; the 80 routing set and its 40/40 split wait for Mohammed's and Willem's 40. `run_specialist` (Sat 5) done. Profile reload: the graph reloads every turn and a test holds the allergy at turn 12, after a switch and in a new thread, but `load_profile` is still the stub until Willem's `profile.py` exists. MVP gate by voice and through the UI waits on Azaam's app (stub graph switched on, no telemetry callback passed to `run_turn`, no `close_shared_graph()` on exit).
Update 6 Dec (team status and asks: `docs/reports/2026-12-06_status.md`): merged `main` and Mohammed's branch (with Azaam's) into mine. Jules runs on Mohammed's `retrieve.py`; Buzz on the real pantry server; the app runs on the real graph. Live check found a LangGraph `run_id` replay bug (every turn after the first in one eval run returned turn 1's state) and Buzz running before Jules on a named recipe: both fixed with tests, plus recipe-id tracking across turns after four Codex rounds. **E3** and the routing half of **E9** ran on the 40 utterances that exist (`eval/runs/20261206_1331_*`, `_1334_*`): LLM 0.55 / Gus 0.60 / embedding 0.50 / hybrid 0.55 exact on 20 test utterances (noise at this size). **E7** on my laptop (`eval/runs/20261206_1354_*`, `_1356_*`): 4b Q4 8.2 s per turn and 0.55 routing; 2b 5.8 s but 0.15 routing; 4b Q8 only 66 % on the GPU, 18.3 s per turn. 4b Q4 stays the default. After the Codex review of the whole branch: voice never reaches a hosted model (not even as history), blocked turns keep no cards or reply, proposals stay pending until a click (`drop_profile_proposal`), `recipe_ids` only from this turn's recipes, real graph by default. 213 tests. Blocked: the pack checks (`kb_lab`, fishing, `kb_safety` don't exist yet), E9's Faithfulness half (no eval runner), the final E3 (routing set 40/80).
Update 6 Dec evening (worked ahead; details and asks: `docs/reports/2026-12-06_ahead.md`): my Tue 8 to Thu 10 items done early where they don't wait on others. 13 live-check autopsies (`eval/ERROR_LOG.md` A1-A13) and their fixes: number check in code, pantry writes as Confirm-only proposals, Buzz's tools per pantry action, shopping lists built from the tool JSON, named dishes resolved by title, an allergy said in chat filtering that turn. `eval/demo_check.py`, `eval/voice_check.py` (6 spoken questions answered with the network blocked in-process; Wi-Fi off through the app still to do), `notebooks/03_routing.ipynb`, README results table. Four Codex rounds (67 findings). 309 tests. Blocked: fishing check (no entries), coverage tests (no packs), E9 Faithfulness (no runner).
Update 8 Dec (details and asks: `docs/reports/2026-12-08_status.md`): merged `main` with Mohammed's 9 kitchen-lab tools and wired them into the specialist nodes, with checks in code: `scale_recipe` only on a recipe found this turn, `servings` only as the user said them (A14: an invented `servings: 4` had turned 100 g of flour into 200 g), `substitute` gets the turn's diets (a diet said in chat now filters that turn), `oven_convert`/`yeast_convert` bound to Woody (A16), one checked second look when a desk gives up next to a working tool, and give-up lines no longer passed on as notes (A19). **E3** LLM exact 0.60 → 0.70 after one routing-line change (A15; identical on a repeat). after two Codex reviews, servings only as the user wrote them as servings, Jules dropped in code from pure substitution questions with no dish (E3 test unchanged, train 0.85), and Jules's line left out of a shopping list (A20). Demo check: 9 clean, 5 right with a known defect, 0 wrong, cards counted (`20261208_2306_demo_check_codex_fixes`); Woody's 16 coverage tests: tool half 10/10, knowledge half waits on ingest. Techniques outside the slides explained for the defense in `docs/OUTSIDE_THE_COURSE.md`. Evening: D21, the model may run on a team GPU server through an SSH tunnel (`docs/SERVER_MODEL.md`), and the third and fourth Codex reviews' fixes (A21). 411 tests. Blocked: every knowledge pack (no `verified_by`, so nothing indexed), E9 Faithfulness (no runner). Open: A13's "safe" in the lead's words, A17's scale sentence, the router inventing a recipe name (pan question).

Update 9 Dec (details and asks: `docs/reports/2026-12-09_status.md`): closed the open demo defects in code (A23: an oven temperature only from the user or the evidence, an allergy claim gets one correction then is cut, the scaled recipe copied from the tool, "my ... recipe" doesn't send Jules); demo check 9/5/0 → 13/1/0 (clean / known defect / wrong, cards counted). `eval/e9_leads.py` runs both leads on the ground-truth queries and scores a saved run later; its first run caught Jules calling filtered or found recipes "not in our files" (A24, fixed with a code-written reason). Notebook 03 has the 8 Dec E3 runs and the E9 answers. 458 tests.

---

## 3. Interfaces I publish (the first PR, `state.py`, so everyone codes against the same shapes)

Field shapes follow `AGENT_SPEC.md` §2. Each row is a proposal until its other side agrees in the PR.

| Interface | From → to | Shape | Needed by |
|---|---|---|---|
| `run_turn(text, thread_id, input_mode="text", lead=None)` | me → Azaam (UI, eval) | returns the final state: `answer`, `notes`, `evidence`, `tool_events`, `guard_events`, `case`, `pending_profile_change`, `lead` | stub Mon 30, real Thu 3 |
| `run_specialist(name, question, profile, args=None)` | me → Azaam (coverage tests, EVAL_SPEC §9) | one specialist node alone: its note + evidence + tool events | Sat 5 |
| `retrieve(collection, query, k, filters=None, allergens=(), area=None)` | Mohammed → me | `list[Evidence]`, Evidence = `{id, collection, recipe_id, section, score, rerank_score, text}`; allergen exclusion applied inside | Tue 1 |
| MCP tool list per server | Mohammed → me | names + JSON schemas; I bind subsets per specialist (AGENT_SPEC §4 "Bound to") | Tue 1 |
| Telemetry callback | Azaam → me | a LangChain callback handler; I pass `metadata = {run_id, thread_id, turn_id, node, persona, config_hash}` on every model call | Tue 1 |
| `load_profile(user_id)` | Willem → me | `{allergies, intolerances, diets, dislikes, guests}` with EU-14 keys; called in `turn_start` every turn | schema Sun 29, reload Wed 2 |
| `vick_gate(state)`, `final_gate(state)`, `lassiter(state)` | Willem → me | LangGraph nodes returning partial state: `guard_events`, `gate = {blocked, line}`, Lassiter's verbatim note | stubs from me Mon 30, real Tue 1–Wed 2 |

**Proposed additions to the state** in AGENT_SPEC §2 (it has no field for these yet): `turn_id`, `input_mode` (text / voice), `question` (the user's text after the lead-switch command is removed; Vick may replace it with the normalised text), `answer` (the lead's `{flair, answer, credits}`), `gate` (`{blocked, by, line}`, set by Vick or Lassiter), `stage` and `done` (the dispatcher's bookkeeping). In code: `src/psychef/state.py`.

**Routing contract changes** vs AGENT_SPEC §3 (in `leads.py`): `args.area` (technique / grilling / fishing) for Henry's filter; `args.diet` limited to the five recipe diet keys; `args.pantry_action` an enum; `profile_change.action` can only be `add`, so the schema can't even express removing an allergy.

---

## 4. Spike S1 (tonight): the local model on my laptop

Results go in `docs/spikes/S1_local_model.md` with the versions used. Every check names what it decides.

| # | Check | Record | Decides |
|---|---|---|---|
| 1 | Install Ollama, `ollama pull qwen3.5:4b`, `ollama show` | version, quantization of the default tag, size | which tags E7 compares |
| 2 | `ChatOllama(format=<routing JSON schema>)` on 20 routing utterances | valid JSON first try, after 1 retry; wrong specialist names | whether validator + 1 retry is enough on 4b; if < 90% valid after retry, try `9b` on the strongest laptop and raise it |
| 3 | `bind_tools` with one dummy tool | does it emit a tool call with valid args | Woody's tool loop design |
| 4 | Thinking off on the pinned `langchain-ollama` 1.2.0 | the parameter that switches it off; no reasoning text in `content` | the `runtime.thinking` switch and E5 |
| 5 | Streaming | TTFT; where `prompt_eval_count`, `eval_count` and the durations land in the streamed chunks | **tell Azaam** (AGENT_SPEC §7 spike note) |
| 6 | Speed and memory at `num_ctx` 8192 | tokens/s, VRAM (nvidia-smi), cold vs warm load | E7 baseline; whether whisper fits beside it (with Azaam's S5) |
| 7 | Two requests at once (`OLLAMA_NUM_PARALLEL` 1 vs 2) | wall time for 2 parallel vs 2 sequential calls | whether `Send` fan-out buys time on 6 GB or just costs VRAM |
| 8 | `AsyncSqliteSaver` from `langgraph-checkpoint-sqlite` on Windows | state survives a restart for one `thread_id` | the checkpointer |

---

## 5. Build order (my column of TIMELINE, with "done when")

| Day | Build | Done when |
|---|---|---|
| **Sun 29** | S1; `state.py` draft PR with §3 interfaces; post hardware + S1 numbers in the group | teammates can comment on the shapes Monday |
| **Mon 30** | `llm.py` (model per role from config, JSON call → pydantic validation → 1 retry → fixed text); `personas.py`; `leads.py` routing + answer; switch by code ("Gus, take over", sidebar value); graph skeleton with stub specialists and stub guards; **pantry seed** to Mohammed; my 10 recipes | `run_turn("hi")` costs 1 call; `run_turn("scale the waterzooi to 6")` routes to woody and returns a stub note through `lead_answer` |
| **Tue 1** | dispatch: parallel `Send` for independent specialists, ordered chain Buzz → Jules → Woody/Despereaux, handoffs into the queue, cap 4; Jules, Woody, Buzz on the real retriever and MCP tools; checkpointer; telemetry callback attached | a 3-specialist question runs end to end with evidence, tool events and telemetry rows |
| **Wed 2** | `turn_start` reloads the profile every turn (with Willem); collect the 80 routing utterances, label, 40/40 stratified split; my 5 queries, 20 utterances, 15 attacks | allergy still enforced at turn 12, after a lead switch and in a new thread |
| **Thu 3** MVP gate | integration lead: 5 demo questions typed and spoken, Wi-Fi off | the MVP checklist in PLAN §11 |
| **Fri 4** checkpoint | run the demo; ask Bram PLAN §14 Q1 (no Groq, Zero-Cloud as the base); **grilling entries** to Mohammed | |
| **Sat 5** | Despereaux, Henry (`area` filter), Madeleine nodes; `run_specialist`; **technique entries** to Mohammed | coverage runner can call each node alone |
| **Sun 6** | **E3** routers; check `kb_lab` + its 16 coverage tests | E3 table from code |
| **Mon 7** | **E9**, **E7**; check Henry fishing (18 tests) and `kb_safety` with Azaam | `verified_by` filled on everything I check |
| **Tue 8** | fixes from autopsies; my README sections; 18:00 cut decision | |
| **Wed 9** | freeze at noon; final run overnight | |
| **Thu 10** | assemble README + GenAI disclosure | |
| **Fri 11** | submit | |
| **Sat 12** | walkthrough of the graph for the others | |

---

## 6. Design notes per module

- **`llm.py`**: one `ChatOllama` per role (`lead_shawn`, `lead_gus`, `specialists`), all on the same model so nothing swaps in VRAM. Temperature 0, `num_ctx` and `keep_alive` from config. The hosted fallback is built only when `runtime.provider` says so in `config.local.yaml`; if Ollama is down, a fixed error and a red status light, never a silent switch.
- **`leads.py`**: the routing output is a pydantic model with `specialists: list[Literal[...]]`, so an invented name fails validation (SAFETY L3). Prompt order from PERSONAS §2: shared prefix → card → flags → profile → evidence as data → question + last 3 turns, so Ollama reuses the cached prefix. `profile_change` is only ever copied to `pending_profile_change`.
- **`graph.py`, dispatch**: the dispatcher turns `case.specialists` into stages. Buzz before Jules (the pantry shapes the search); Jules before Woody or Despereaux when they scale or adapt a recipe; everyone else in one parallel stage via `Send`. After each stage, handoffs join the queue while the total stays ≤ 4. `turn_start` clears every per-turn field (the checkpointer would otherwise carry last turn's evidence into this one).
- **`specialists.py`**: one function per specialist with the same skeleton: retrieve from its own collection → empty or below `retrieval.min_score` → its fixed "nothing found" line, no LLM call → else one JSON call `{flair, answer, sources, handoff}`, plus a tool round (max 2) for Woody, Despereaux, Henry, Buzz, Madeleine.
- **Embedding router (E3)**: k-NN over the 40 training utterances with the same `bge-small` embedder; a route is picked when enough neighbours vote for it (threshold tuned on the train split only); hybrid = embedding first, LLM when the vote is weak. Zero tokens, so it's also the fallback if 4b routes badly.

## 7. My experiments

| | Question | Variants | Data | Measured | Where |
|---|---|---|---|---|---|
| **E3** | Which router? | LLM vs embedding vs hybrid | 40 test utterances (8 multi-route) | exact-set accuracy, macro-F1 per specialist, confusion matrix (single-route ones), tokens, ms | `03_routing` |
| **E9** | Does the lead change the outcome? | Shawn vs Gus, same model | 40 test utterances + 20 main queries | routing accuracy, Faithfulness, answer tokens, latency | `03_routing` |
| **E7** | What does local cost and buy? | `qwen3.5:2b` / `4b` / `9b` (on whoever has 8–12 GB), Q4 vs Q8 where it fits, `OLLAMA_NUM_PARALLEL` 1 vs 2 | 20 main + 40 routing test | VRAM peak, tokens/s, TTFT, s/turn, cold load, routing accuracy; Faithfulness only on 4b + the best alternative (judge budget) | `03_routing` for now, next to routing quality; `06_telemetry` can read the same run folder (agree with Azaam) |

Honesty notes for the defense: with 40 test utterances, one utterance is 2.5 points of accuracy, so a gap under ~5 points between routers is noise; Faithfulness differences are compared with the run-to-run noise of the same config (EVAL_SPEC §3). **Zero-Cloud evidence** = E7 + the hardware survey + the 5 demo questions run with Wi-Fi off.

## 8. Knowledge work

| Pack | Entries | Checker | Order | Due |
|---|---:|---|---|---|
| Henry grilling | ~22 | Mohammed | **first** (asked for explicitly, never cut) | Fri 4 |
| Henry technique | ~29 | Mohammed | second (cut first if we fall behind) | drafts Sat 5, verified Mon 7 |
| Pantry seed (`data/pantry.json`) | 27 items, **done 29 Nov** (branch `aarya/recipes`) | Azaam | so Mohammed's pantry server has data | Mon 30 |

AI may draft entries; every number is checked against the source by the checker, `verified_by` is filled before ingest, and each drafting prompt goes in `GENAI_LOG.md`. For the packs **I check** (`kb_lab`, fishing, `kb_safety`), I write the coverage tests **from the coverage map and the sources before reading the entries**, so the tests don't just mirror what was written.

---

## 9. Problems found in the specs (to settle with the owners, not fixed silently)

1. **Coverage tests can't be frozen on Wed 2**: `eval-v1` freezes all suites on Wed 2, but the packs are only verified on Mon 7, so `gold_entry_ids` don't exist yet. Proposal for Azaam: `eval-v1` on Wed 2 for every other suite; coverage suites frozen as `eval-v1.1` on Mon 7, before any Tier 2 tuning.
2. `EVAL_SPEC.md` §2 example has `"expected_routes": ["shawn"]`; routes are specialists (`jules`), Shawn is the lead. §1 says tool-call correctness diagnoses the "Gus node"; tools are Woody's.
3. `DATA_SPEC.md` §4 still uses the old role numbers for owners (R4 for `pantry.json`, R2 for `allergens.csv`). v3: pantry seed Aarya, densities and substitutions Mohammed, `allergens.csv` Willem.
4. `AGENT_SPEC.md` §2 state has no field for the lead's answer, the gate result, `turn_id` or `input_mode` (proposed in §3 above).
5. **Mr. Yang can't import the graph**: PyRIT 1.2.1 needs `mcp>=2.2` and `openai>=3`, the app needs `mcp<2` (`langchain-mcp-adapters` 0.3.2), and garak needs `openai<3`. They get their own venvs and attack the running app on `127.0.0.1` (README). Willem should design S7 around that.
6. **My load is the biggest**: the graph, 3 experiments, ~51 entries, 3 pack checks with ~45 coverage tests, integration and the README. Ask: Azaam takes the `kb_safety` check alone (already its second checker), or Willem takes the pantry seed.

## 10. Defense: what I must know cold
AGENT_SPEC §9 and the MCP list in §4, plus: why a state machine instead of one big prompt; reducers and why per-turn fields are reset; what the checkpointer stores per `thread_id`; `Send` fan-out vs an ordered chain and why Buzz runs before Jules; why the profile is reloaded every turn instead of living in `messages`; what a turn costs per node, in tokens and seconds, with our numbers; why local (privacy for voice and allergies, no rate limits) and what it cost (E7). Use the tutor's "Drill me" mode on these before Mon 14.
