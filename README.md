# Psy-Chef

A cooking assistant that runs entirely on our own laptops. You type or send a voice message to **Shawn** (or **Gus**), who routes the question to six specialists (recipes, baking, technique/grilling/fishing, the kitchen lab, the pantry, nutrition). Two guards, **Chief Vick** and **Lassiter**, check every input and every answer, and **your allergy profile is enforced in code**. Our red-team agent, **Mr. Yang**, attacks all of it.

NLP & Agentic AI challenge, Thomas More, 2026–2027. Team: Aarya, Azaam, Mohammed, Willem. Deadline Fri 11 Dec 2026, defense Fri 18 Dec 2026.

> **Status (8 Dec):** the graph and both MCP servers (9 kitchen-lab tools, pantry) run end to end on `qwen3.5:4b`, the Gradio app runs on the real graph, and spoken questions are answered locally with the network blocked (voice check; Wi-Fi off through the app is still to do). Not yet: the knowledge packs are drafted but unverified, so not indexed; Vick, Lassiter and the profile DB are still stubs in the graph; `eval-v1` isn't frozen and the eval runner isn't written.

**Read first:** [`PLAN.md`](PLAN.md) → [`TIMELINE.md`](TIMELINE.md) → [`PERSONAS.md`](PERSONAS.md) → the spec for your area in [`docs/`](docs/) → [`project_assignment.md`](project_assignment.md). [`CLAUDE.md`](CLAUDE.md) holds the rules every Claude Code session follows; they apply to us too.

**For the defense:** [`docs/GRAPH_WALKTHROUGH.md`](docs/GRAPH_WALKTHROUGH.md) (one turn through the graph) and [`docs/OUTSIDE_THE_COURSE.md`](docs/OUTSIDE_THE_COURSE.md) (every technique we used that isn't in the slides or the brief, explained, with a quiz).

---

## Setup (Windows, Python 3.11)

1. **Python 3.11** (not 3.12: Kokoro needs < 3.13, and we all use one version).
   ```
   py -3.11 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   pip install -e . --no-deps
   python -m pytest
   ```
2. **Ollama** (native Windows installer, NVIDIA driver ≥ 551.61), then pull the model for your laptop:

   | Your machine | `ollama pull` | Note |
   |---|---|---|
   | CPU only | `qwen3.5:2b` | dev only; set the hosted fallback in `config.local.yaml` |
   | 6 GB GPU | **`qwen3.5:4b`** | team default: **every reported number comes from this one** |
   | 8–12 GB | `qwen3.5:9b` | |
   | 24 GB+ | `qwen3.6:27b` | can also be the Ragas judge |

   **Short on space on C:, or is the repo in OneDrive?** Set the user environment variables `OLLAMA_MODELS` (e.g. `D:\ollama\models`) and `HF_HOME` (e.g. `D:\hf-cache`) **before** installing Ollama, and create the venv outside OneDrive (e.g. `py -3.11 -m venv D:\venvs\psychef`), otherwise OneDrive syncs thousands of package files. Measured on 29 Nov: Ollama 3.3 GB, `qwen3.5:4b` 3.1 GB, the venv 2.3 GB, plus the Hugging Face models (embedder, guard, speech) once they're downloaded.
3. **Your laptop's settings**: copy `config.local.example.yaml` to `config.local.yaml` and keep only what you need. Copy `.env.example` to `.env` only if you use the hosted fallback, the Ragas judge or a gated Hugging Face model. Both files are gitignored. Never commit a key.
4. **Windows extras** (spikes S5 and S6 write the exact steps here):
   - Kokoro TTS needs **espeak-ng** (`.msi` from its GitHub releases).
   - faster-whisper on the GPU needs the **cuBLAS 12 and cuDNN 9 DLLs** on `PATH`.
   - Llama Prompt Guard 2 is **gated**: request access on Hugging Face, then put `HF_TOKEN` in `.env`.

### Mr. Yang and garak get their own venvs
PyRIT 1.2.1 needs `mcp>=2.2` and `openai>=3`; `langchain-mcp-adapters` 0.3.2 needs `mcp<2`; garak 0.17.1 needs `openai<3`. They can't share one environment, so the red-team tools attack the **running app on 127.0.0.1** instead of importing the graph:
```
py -3.11 -m venv .venv-yang
.venv-yang\Scripts\pip install -r requirements-yang.txt
py -3.11 -m venv .venv-garak
.venv-garak\Scripts\pip install -r requirements-garak.txt
```

## Run

```
python -m psychef.ingest --strategy all  # recipe collections C1-C4 (~2 min on CPU)
python -m psychef.ingest --knowledge     # kb_* collections; only entries with verified_by (none yet on 8 Dec)
python mcp_servers/kitchen_lab.py        # http://127.0.0.1:8001/mcp
python mcp_servers/pantry.py             # http://127.0.0.1:8002/mcp
python app/gradio_app.py                 # http://127.0.0.1:7860
python -m eval.run --suite main --tag baseline  # answers + retrieval + Ragas; --no-judge to skip Ragas
python -m eval.run --suite unanswerable --tag baseline   # abstention check, no judge
```
The app loads the model and the recipe index at start-up. The eval runner uses the same graph as the app, resets the pantry before every query, caches answers by (config hash, question) and judge scores in `eval/cache/` (gitignored), and needs `GOOGLE_API_KEY` in `.env` for the judge (Gemma 4, `docs/spikes/S4_ragas_judge.md`).
Everything binds to `127.0.0.1`. Every switch is in [`config.yaml`](config.yaml). To run the model on our GPU server instead of the laptop (D21), see [`docs/SERVER_MODEL.md`](docs/SERVER_MODEL.md).

Experiments (each writes a run folder in `eval/runs/`):
```
python eval/e1_chunking.py eval/queries.jsonl                                  # E1 chunking, retrieval only
python eval/e3_routing.py eval/routing.jsonl                                   # E3 LLM vs embedding vs hybrid router
python eval/e3_routing.py eval/routing.jsonl --lead gus --label e9_routing_gus # E9, routing half
python eval/e3_routing.py eval/routing.jsonl --model qwen3.5:2b --label e7_routing_2b
python eval/e7_profile.py qwen3.5:2b qwen3.5:4b --machine "RTX 4050 6 GB, 16 GB RAM"  # E7 Zero-Cloud profile
python -m eval.e9_leads eval/queries.jsonl eval/contrib/aarya_queries.jsonl eval/contrib/mohammed_queries.jsonl  # E9 answers, Shawn and Gus
python -m eval.e9_leads --score eval/runs/<run folder>                           # E9 Ragas, later (judge key in .env)
```
E7's demo turns go through the real graph, so the two MCP servers must be running.

Smoke checks on the real graph (not frozen eval suites; also need both MCP servers):
```
python eval/demo_check.py                       # the demo questions plus the 6 Dec failures, one fresh thread each
python eval/voice_check.py <folder>             # <name>.wav clips + refs.json {name: what was said}, kept OUTSIDE the repo
```
To run the voice check with the network blocked (the Zero-Cloud MVP check), set `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HTTP_PROXY`/`HTTPS_PROXY` to a dead address such as `http://127.0.0.1:9`, and `NO_PROXY=127.0.0.1,localhost` first. Test clips can come from Windows' built-in voice (`System.Speech`); never commit audio.

## Preliminary results (6–8 Dec, before the `eval-v1` freeze)

Every number below is read from a run folder in `eval/runs/` (tables and charts: [`notebooks/03_routing.ipynb`](notebooks/03_routing.ipynb)). All on `qwen3.5:4b`, Aarya's RTX 4050 6 GB laptop, `num_ctx` 4096, thinking off. The routing set has 40 of its 80 utterances (20 train / 20 test), so one test utterance is 5 points: treat routing gaps under ~10 points as noise.

| What | Result | Run folder |
|---|---|---|
| E3 routers, exact match on 20 test utterances | LLM 0.55, embedding 0.50 (0 tokens, ~19 ms), hybrid 0.55 (18 of 20 still sent to the LLM); multi-route 0 of 4 for all three | `20261206_1331_e3_routing_shawn_40` |
| E3 after naming Buzz's pantry actions in the routing prompt | LLM 0.60, +32 tokens per call | `20261206_1919_e3_routing_shawn_40_pantry_action` |
| E3 after showing how substitution questions sound in Woody's routing line (8 Dec) | LLM 0.70, multi-route 2 of 4, macro-F1 0.824 → 0.902, +34 tokens per call; a repeat run routed all 20 the same; train unchanged at 0.75 | `20261208_1504_e3_routing_shawn_40_substitutes`, `20261208_1507_..._repeat` |
| E3 after dropping Jules in code from a pure substitution question with no dish (A15) | test unchanged (0.70, no test utterance routed differently); train 0.75 → 0.85 | `20261208_1556_e3_routing_shawn_40_pure_swap` |
| E9, routing half (Gus vs Shawn) | Gus 0.60 vs Shawn 0.55, same cost per call; but a different set of specialists on 4 of 20 utterances | `20261206_1334_e9_routing_gus_40` |
| E7 local cost per demo turn | `4b` Q4_K_M 8.2 s, 47.8 tok/s, all on GPU; `2b` 5.8 s but routing 0.15 with 5 of 20 empty routes; `4b-q8_0` 18.3 s, 66 % on GPU | `20261206_1354_e7_profile_rtx4050`, `20261206_1356_e7_routing_2b_40` |
| Voice, network blocked in-process | 6 spoken questions (the 5 E7 demo questions + a sesame allergy): WER 0 on 5, 0.29 on one where "two ... millilitres" came back as "2 ... milliliters"; `large-v3-turbo` int8 on GPU, 0.5–1.2 s per clip; all answered by the local graph. Whisper next to the LLM: 5.6 GB of 6 GB VRAM. Not yet done: the same with Wi-Fi off, through the app | `20261206_2053_voice_check_offline` |
| Demo check, 8 questions | all 8 answers right: both "quick" questions get a recipe of 20 min or less (silken tofu, 5 min; with the sesame allergy, Syrian green beans, 20 min), the pantry list doesn't promise amounts, the milk add is a proposal waiting for Confirm. Open: the flour and the plain vegan question route one specialist too many (`eval/ERROR_LOG.md` A9, A10), and the lead calls the green beans "safe" in its own words (A13). 2.6k–7.3k tokens and 3.6–19.3 s per turn | `20261206_2051_demo_check` |
| Demo check, 14 questions (8 Dec: + one per new kitchen-lab tool) | **9 clean, 5 right with a known defect, 0 wrong**, counting the specialist cards the app shows, not only the answer (clean = right facts and nothing contradictory or rule-breaking in what the user sees). The 15:59 run had been reported as 11/3/0 from the answers alone; with its cards it was also 9/5/0 (third Codex review). The shopping list for 4 is now clean: Jules's card only names the recipe he found. Defects: Jules's "fits your allergy profile" in his own words (A13), Jules's refusal card next to Woody's right scale-to-6 list (A17), Jules's "not in our files" card next to the yeast answer and the pan factor 2.42 between two give-up cards (A20: the router's invented recipe names), and Woody chaining `oven_convert` onto the 473.2 ml, which put a nonsense temperature on his card (A22). 2.5k–9.8k tokens and 4.7–64.9 s per turn | `20261208_2306_demo_check_codex_fixes` |
| Demo check, same 14 questions (9 Dec, after closing A13, A17, A20's pan case and A22) | **13 clean, 1 right with a known defect, 0 wrong**, cards counted. The scale question is Woody's list copied from the tool by code (300 g flour, 6 eggs, 900 ml milk), Jules's card only says he found the recipe; the sesame question names the green beans with no allergy claim; the pan question has no Jules card; Woody's chained oven call was refused in the first of three runs. Left: Jules's "not in our files" card under the yeast answer (the router's invented recipe name, A23). An honest "not indexed" card (Madeleine, Woody) is shown on 2 questions and not counted as a defect. 2.5k–8.6k tokens and 3.9–19.7 s per turn | `20261209_0105_demo_check_final_claim_filter` (and `_0056_`, `_0102_` before it) |
| Demo check after A24 and A25 (9 Dec) | **13 clean, 1 right with a known defect, 0 wrong**, cards counted. The run before it (`_0132_`) showed the lead writing "a perfect match for your needs" on the sesame question; the claim pattern now catches it and the answer falls back to the clean card. 2.5k–8.6k tokens, 4.3–20.9 s per turn | `20261209_0136_demo_check_a24_claim_shapes`; regraded 12/2/0 by the fifth Codex review (A26: Q6's allergen list left out gluten); after its fixes `20261209_0158_demo_check_codex_round5`: 13 / 1 / 0 |
| E9 answers, Shawn vs Gus, 15 ground-truth queries (9 Dec, judge not run yet) | route exact Shawn 0.60, Gus 0.47; gold recipe in the evidence 0.80 for both; Gus 24.0 words and 4,679 tokens per turn, Shawn 19.5 and 3,897; about 9 s per turn for both. The first run caught Jules calling a filtered or found recipe "not in our files" (A24), fixed in code; route and gold didn't move. Faithfulness waits for the judge key (`--score`) | `20261209_0110_e9_leads_15` (before), `_0130_e9_leads_15_a24_full` (after); `notebooks/03_routing.ipynb` |
| Woody's coverage tests, node alone (8 Dec) | `kb_lab` isn't indexed (no entry has `verified_by`), so no test can find its gold entry yet. Tool half: 10 of 10 right numbers from the expected tool. Knowledge half: 5 of 6 honest give-ups | `20261208_1522_coverage_woody_node` |

### Main suite with the Ragas judge (9 Dec, still before the freeze)

15 main queries and 5 unanswerable ones, `qwen3.5:4b` on Azaam's RTX 4050 6 GB laptop, `num_ctx` 8192, thinking off unless said. Judge: Ragas 0.4.4 with `gemma-4-26b-a4b-it` (Google AI Studio free tier, a different family than the generator), scoring the `answer` field only. The free tier often returns 500/503 or times out; a row it couldn't score is left blank, not counted as 0, so "scored" says how many of the 15 a mean is over. Tables and per-query detail: [`notebooks/04_ragas_eval.ipynb`](notebooks/04_ragas_eval.ipynb); timings: [`notebooks/06_telemetry.ipynb`](notebooks/06_telemetry.ipynb).

| Run | Route exact | Section hit@3 | Context precision | Context recall | Faithfulness (scored) | Seconds per turn, median / mean | Run folder |
|---|---|---|---|---|---|---|---|
| Baseline, 30 recipes | 0.400 | 0.867 | 0.671 | 0.833 | 0.369 (15) | 13.1 / 19.0 | `20261209_1333_baseline` |
| Baseline, 41 recipes | 0.400 | 0.867 | 0.654 | 0.773 | 0.311 (11) | 10.9 / 91.4 | `20261209_1401_baseline_41r` |
| E4 persona cards off, 41 recipes | 0.333 | 0.800 | 0.659 | 0.818 | 0.485 (11) | 11.3 / 11.9 | `20261209_1921_e4_cards_off_41r` |
| E5 thinking on, 30 recipes (no judge) | 0.133 | 0.133 | – | – | – | 331.8 / 374.8 | `20261209_1147_e5_thinking_on_answers` |
| Unanswerable, 30 and 41 recipes | declined 5 of 5 on both | | | | | | `20261209_1349_baseline`, `20261209_2133_baseline_41r` |

- The 41-recipe baseline's mean is pulled up by one GPU stall (q_aa02, 1,045 s for 78 tokens); the median is the usual turn.
- E4: on the 9 queries scored in both runs, faithfulness is 0.157 with the cards and 0.426 without, with the same retrieval. The cards make the lead write credits ("confirmed by Woody") into the answer, and no evidence backs those. Without the cards routing drops and one answer is wrong but scores higher (A28), so the plan is to keep the cards and move the credits out of `answer`.
- E5 is dropped: the router's thinking fills the context before it writes the JSON (A27).
- Two misses come from one cause: a diet the user asks about ("is the shakshuka OK for someone off dairy?") becomes a filter that removes the recipe they named (A29); Aarya's A24 fix on main now says the recipe is in our files but filtered out, and why.

### Voice (E10, 10 Dec, synthetic voices)

No teammate recordings yet, so E10 ran on 240 synthetic clips: 4 Kokoro voices (none of them a persona's) and the 2 Windows voices saying the 15 main queries and 5 allergy statements, each also with white noise at 10 dB SNR. Synthetic speech is cleaner than a person on a laptop mic, so these are lower bounds. Detail: [`notebooks/07_voice.ipynb`](notebooks/07_voice.ipynb), run folder `20261210_1258_e10_voice_synthetic`.

| What | Clean | Noisy |
|---|---|---|
| WER, `large-v3-turbo` GPU + vocabulary prompt (the app) | 0.020 (95 of 120 exact) | 0.025 |
| WER, same without the prompt | 0.023 | 0.028 |
| WER, `small` on CPU + prompt | 0.026 | 0.033 |
| Seconds per clip (median, ~3.2 s of audio) | GPU 1.2, CPU 7.6 | |
| Route exact / section hit@3 from the transcripts (typed: 0.400 / 0.867) | 0.311 / 0.789 | 0.311 / 0.733 |
| Allergy proposed correctly (typed: 5 of 5) | 30 of 30 | 29 of 30 ("shellfish" heard as "selfish") |

Most mishearings are dish names ("shakshuka", "stoemp"); when the transcript has the typed question's words, section hit@3 stays at 0.833.

### Coverage tests (10 Dec)

14 tests for Woody's pack (`eval/coverage/woody_azaam.jsonl`, run with `python -m eval.coverage_run`): **0 of 14 pass**, because no knowledge pack is in the index yet. Every entry still has an empty `verified_by`, and ingest refuses unverified entries (KNOWLEDGE_SPEC rule 3). The router sent 10 of 14 to Woody. Run folder `20261210_1259_coverage`; re-run after the packs are checked and ingested.

Autopsies of every live failure so far: [`eval/ERROR_LOG.md`](eval/ERROR_LOG.md) (A1–A30). Not measured yet: Faithfulness and the context scores for E9 (its answers are saved; they need the judge's key, then `python -m eval.e9_leads --score <run folder>`), coverage tests with the packs indexed, Mr. Yang's attack success rate, the holdout set (after the `eval-v1` tag).

## Data

How the files get from `data/` to an answer, with both diagrams: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Rules for every file: `docs/DATA_SPEC.md` and `docs/KNOWLEDGE_SPEC.md`.

| File | Rows | Source | Terms / licence | Checked |
|---|---|---|---|---|
| `recipes/r*.json` | 41 once all branches are merged (r001–r030, r041–r051) | TheMealDB API; the original publisher is in each file's `source.note` | API terms allow copying and changing API content (test key "1": development and educational use). Ingredients kept as listed, steps retyped in our own words, no images stored | `validate.py`: 0 errors, quotas met; `checked_by` still empty on most |
| `knowledge/henry.jsonl` | 51 | America's Test Kitchen (34), LibreTexts textbooks (7), US university extension services (6), Weber (2), Texas A&M (2) | Facts paraphrased in our own words, one source per entry. The 7 LibreTexts entries adapt **CC BY-NC-SA 4.0** text: authors credited, non-commercial, same licence | Source check 9 Dec (`docs/reports/2026-12-09_henry_source_check.md`); `verified_by` still empty |
| `knowledge/despereaux.jsonl`, `woody.jsonl` | 35, 13 | source names only, no URLs yet | the same paraphrasing rule | not verified |
| `knowledge/safety_facts.csv` | 8 | USDA FSIS, EFSA, FAVV-AFSCA | public-sector guidance, quoted with source and date | not verified |
| `allergens.csv`, `allergen_advisories.csv` | 320, 15 | EU Regulation 1169/2011 Annex II (the 14 allergens); the word lists are ours | — | tested (`tests/test_allergens_csv.py`) |
| `densities.csv`, `substitutions.csv` | 33, 50 | King Arthur Baking, BBC Good Food | facts (weights, swaps), our wording | not verified |
| `pantry.json` | 27 | test seed (Aarya) | ours | — |

**Two gates.** `validate.py` recomputes every recipe's allergen and diet tags and refuses a mismatch, and `ingest --knowledge` refuses any entry without `verified_by`. AI may draft an entry; only the teammate who opened the source fills `verified_by`.

**Licence for the repo itself:** there's no `LICENSE` file yet. Because of the CC BY-NC-SA entries, the code licence must not cover `data/knowledge/` (team decision).

## Repo layout and owners

| Path | What | Owner |
|---|---|---|
| `config.yaml`, `src/psychef/config.py` | every switch; config hash for telemetry and runs | Aarya |
| `src/psychef/` `llm.py` `state.py` `graph.py` `leads.py` `specialists.py` `personas.py` | model runtime, graph, Shawn/Gus, routing, specialist nodes | Aarya |
| `src/psychef/` `validate.py` `ingest.py` `retrieve.py`, `mcp_servers/` | recipe validator, chunking, Chroma, retrievers, kitchen-lab and pantry servers | Mohammed |
| `src/psychef/` `telemetry.py` `voice.py`, `app/`, `eval/` | telemetry, speech-to-text and TTS, Gradio UI, eval suites and runner | Azaam |
| `src/psychef/` `guards.py` `allergy.py` `profile.py`, `security/` | Vick, Lassiter, allergy profile and enforcement, Mr. Yang | Willem |
| `data/` | recipes, knowledge packs, tables | Mohammed coordinates; pack owners in `docs/KNOWLEDGE_SPEC.md` §4 |
| `notebooks/` | `01_corpus_check` … `08_safety`, numbered in run order | per experiment |
| `docs/` | specs, plus `docs/spikes/` with each spike's results | everyone |
| `storage/` | indexes and databases, built locally | gitignored |

## How we work

- **Never push to `main`.** Work on a branch (`aarya/graph-skeleton`, `mohammed/validator`, ...), open a pull request, and **someone else reviews and merges**.
- Don't rewrite a teammate's module: comment on their PR or tell them.
- Notebooks run top to bottom on a fresh kernel before they're committed; outputs stay in (the README's numbers come from them).
- After any AI-assisted work, add a row to [`GENAI_LOG.md`](GENAI_LOG.md) with the **real** prompt and what you checked.
- A task that slips by a day is said in the group chat that evening.

## GenAI disclosure
Written at submission from [`GENAI_LOG.md`](GENAI_LOG.md): 3–5 real prompts, the AI mistakes we caught, and every AI-drafted knowledge entry with who verified it.
