# Psy-Chef: who does what, day by day

Fri 27 Nov → Fri 18 Dec 2026. Deadline **Fri 11 Dec**, defense **Fri 18 Dec** (confirm both on Canvas). Roles, tiers and the cut order are in `PLAN.md`; everything here is a proposal until we agree on it this weekend.

## Roles

| Who | Role | Owns | Knowledge packs | Rubric |
|---|---|---|---|---|
| **Aarya** | Orchestration & runtime | LangGraph graph, Shawn/Gus leads and the switch, routing, all specialist nodes and persona cards, the local model runtime (Ollama + hosted fallback), experiments E3, E7, E9 | Henry: technique + grilling (~51); pantry seed | Agent 35%, Zero-Cloud extension |
| **Mohammed** | Data, knowledge & MCP | Recipe schema and validator, the 40-recipe corpus, chunking, Chroma and ingest for every collection, both MCP servers (kitchen-lab, pantry) and their tables, experiments E1, E2, E6, E8 | Despereaux: baking (~34); Woody: lab (~13 + tables) | Data 25%, MCP part of 35% |
| **Azaam** | Evaluation, UI & voice | All eval suites and the Ragas/coverage runner, autopsies, Gradio UI, telemetry, voice in (speech-to-text) and out (Kokoro), experiments E4, E5, E10 | Henry: fishing (~20); Madeleine: nutrition (~11 + food table) | Eval 20%, UI 10% |
| **Willem** | Security, with Mr. Yang | Mr. Yang (red-team agent), Chief Vick's gates, Lassiter's checks, allergy profile and enforcement, red-team / allergy / benign suites, threat model, NeMo rails, experiment E11 | Lassiter: safety facts (~43) + allergen map | Safety Rails extension |

**Everyone**: curates 10 recipes and checks 10 of someone else's; checks one other knowledge pack and writes its coverage tests; writes 5 main queries, 20 routing utterances and 15 attacks; records voice samples; logs every AI-assisted step in `GENAI_LOG.md`; reviews someone else's PR before it merges.

---

## Day by day

| When | Aarya | Mohammed | Azaam | Willem |
|---|---|---|---|---|
| **Fri 27 – Sun 29 Nov**<br>Kick-off + spikes | Repo skeleton, `config.yaml`, Ollama runtime wrapper + hosted fallback; **S1**: `qwen3.5:4b` with tool calling, JSON schema, TTFT and tokens/s; graph skeleton with stub nodes; first persona cards | Recipe schema + `validate.py`; **S2**: FastMCP server over HTTP called from a LangGraph node on Windows; **S3**: LlamaIndex + Chroma on 3 recipes | **S4**: Ragas on one query, pick the judge (Gemma 4 31B / gpt-oss-120b / local 27B); **S5**: Gradio mic → faster-whisper (CUDA DLLs sorted) → Kokoro speaks a line; eval query template | **Request Prompt Guard 2 access on day 1**; **S6**: classifier on CPU + fallback + NeMo install on Windows; **S7**: smallest PyRIT loop (seed → graph → oracle → finding); profile DB schema; `allergens.csv` |
| | **Everyone**: agree name, roles, tiers; install Ollama and pull `qwen3.5:4b` (or your tier's model); Python 3.11 venv; **hardware survey** (GPU, VRAM, RAM) posted in the group; 5 of your 10 recipes in | | | |
| **Mon 30 Nov** | Lead routing + answer calls; Shawn/Gus switch | All 40 recipes in, validated, allergens recomputed | Gradio v0: chat, lead toggle, mic and upload, specialist cards | Vick's input gate (clean-up, rules, classifier) |
| **Tue 1 Dec** | Dispatch (parallel and ordered), Jules, Woody, Buzz nodes; checkpointer | Chunkers C1–C4, Chroma collections; kitchen-lab server + unit tests | Telemetry callback → SQLite, Telemetry/Evidence/Tool tabs; voice wired end to end | Lassiter's output scanner + safety triggers + facts retrieval; profile DB + confirm flow (with Azaam) |
| **Wed 2 Dec** | Profile reload every turn (with Willem); routing set (80) collected | Pantry server + unit tests; allergen filters in retriever and tools (with Willem); **E1** retrieval-only run | Collect and **freeze all suites** (`eval-v1`); Profile panel + confirm chip | Safety facts verified; allergy, red-team and benign suites written; Mr. Yang running the seeds |
| **Thu 3 Dec**<br>**MVP gate** | Integration lead: 5 demo questions typed and spoken | Fix data/retrieval blockers | Fix UI/voice blockers; first baseline numbers | Allergy check at turn 12; **Mr. Yang hunt 1** starts in the evening |
| **Fri 4 Dec**<br>**Checkpoint with Bram** | Runs the demo | Presents E1 chunking | Presents first Ragas numbers | Presents hunt-1 findings; asks the safety-track question |
| **Sat 5 Dec** | Despereaux, Henry (with area filter), Madeleine nodes | Baking pack drafted; ingest Tier 2 packs | **Baseline battery**: main + coverage + voice | Fix hunt-1 findings with each owner |
| **Sun 6 Dec** | Technique + grilling packs verified; **E3** routers | Lab entries verified; **E2** top-k | Autopsies from the baseline; fishing + nutrition packs; Kokoro voice per persona | NeMo rails (if S6 passed); Mr. Yang converters + spoken attacks |
| **Mon 7 Dec** | **E9** Shawn vs Gus; **E7** local profiling (VRAM, tokens/s, Q4 vs Q8) | Baking pack verified; coverage tests for the packs he checks; E8 if ahead | **E4**, **E5**, **E10** (word error rate) | **E11** layer ablation (with Azaam); **hunt 2** |
| **Tue 8 Dec** | Fixes from autopsies; README sections | Fixes; README sections | Re-run affected suites; README sections | Hunt-2 fixes re-tested; regression suite green |
| | **18:00: cut decision** if we are behind: Tier 3 → specialist voices → NeMo wrapper → Henry's technique area and other Tier 2 packs reduced (fishing and grilling stay). Never cut: the brief's MVP, allergy enforcement, Vick's gates, Mr. Yang's regression run, the eval suites | | | |
| **Wed 9 Dec**<br>**Freeze** (noon) | Final run on the frozen build (model runs overnight) | Final retrieval and coverage numbers | Final battery + holdout check | **Certification run**: hard gates must be 0 |
| **Thu 10 Dec** | Assembles README + GenAI disclosure | Architecture diagram; data section | Fresh-clone test on a second laptop | Backup demo video; security section + threat model |
| **Fri 11 Dec**<br>**Deadline** | Submits (time to confirm) | Final check of data folder and licences | Final check of notebooks | Final regression run on the submitted commit |
| **Sat 12 – Sun 13 Dec** | Walkthrough of the graph to the others | Walkthrough of data, chunking, MCP | Walkthrough of eval, UI, voice | Walkthrough of the guards and Mr. Yang |
| **Mon 14 – Tue 15 Dec** | | **Drill**: everyone answers questions on every module | | |
| **Wed 16 – Thu 17 Dec** | | **2 demo rehearsals**; 3 autopsies and 2 blocked attacks ready to show live | | |
| **Fri 18 Dec** | | **Defense** | | |

---

## Who needs what from whom

| By | From | To | What |
|---|---|---|---|
| Sun 29 Nov | Mohammed | everyone | recipe schema + validator, so recipes can go in |
| Sun 29 Nov | Willem | Aarya, Mohammed | profile schema + `allergens.csv`, so filters can be built |
| Mon 30 Nov | everyone | Mohammed | your 10 recipes |
| Tue 1 Dec | Mohammed | Aarya | retriever function per collection + MCP tool list |
| Tue 1 Dec | Azaam | Aarya | telemetry callback to attach to every model call |
| Wed 2 Dec | everyone | Azaam / Willem | your 5 main queries, 20 routing utterances, 15 attacks |
| Wed 2 Dec | Willem | Azaam | profile API for the confirm chip |
| Fri 4 Dec | pack owners | Mohammed | Tier 2 knowledge entries ready to ingest (drafts can be refined until Mon 7) |
| Mon 7 Dec | pack checkers | pack owners | every entry verified (`verified_by` filled) |
| Wed 9 Dec | everyone | Aarya | README section with numbers taken from the run folders |

## Rules that keep this on time
- A task that slips by a day is said in the group chat the same evening, not at the deadline.
- Nobody merges their own PR.
- Nothing new gets added after the MVP gate unless it's in Tier 2.
- Friday walkthroughs aren't optional: at the defense, anyone can be asked about any part.
