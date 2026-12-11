# Psy-Chef (NLP & Agentic AI challenge): rules for Claude Code

Shared with the whole team; anyone's Claude Code session in this folder follows it.

## Read first
1. `PLAN.md`: scope, tiers and cut order (§10), roles, decisions (§13), open questions (§14). `TIMELINE.md` for who does what by when.
2. The spec for the area you touch: `docs/DATA_SPEC.md`, `docs/KNOWLEDGE_SPEC.md`, `docs/AGENT_SPEC.md`, `docs/SAFETY_SPEC.md`, `docs/YANG_SPEC.md`, `docs/EVAL_SPEC.md`.
3. `PERSONAS.md` before writing any prompt, persona line or UI text.
4. `project_assignment.md` for the exact brief and rubric. **The brief beats `project-plan-summary.md` (plan v0)** wherever they disagree; PLAN.md §3 lists what was cut. Two deliberate deviations from the brief: **no Groq** (local models, D2) and **Gradio instead of Streamlit** (D17).

## Facts that are easy to get wrong
- Deadline **Fri 11 Dec 2026**, defense **Fri 18 Dec 2026** (from the planning slide; confirm on Canvas).
- **No Groq anywhere.** Models run locally with **Ollama** through `langchain-ollama` `ChatOllama` (tools via `bind_tools`, JSON schema via `format`), not through Ollama's OpenAI-compatible endpoint (no `tool_choice`).
- Team default model **`qwen3.5:4b`** (fits a 6 GB GPU); `qwen3.5:2b` CPU-only, `qwen3.5:9b` for 8–12 GB, `qwen3.6:27b` for 24 GB. Thinking off by default. **Every reported number comes from `qwen3.5:4b`.** Machine-specific settings go in the gitignored `config.local.yaml`.
- The hosted fallback (Google AI Studio Gemma 4, OpenRouter Gemma 4 `:free`) is only for teammates without a GPU and for the Ragas judge, never in the demo, never with voice or real allergy profiles. Ollama Cloud is paid and has no structured outputs; Mistral's API needs billing; GitHub Models is retired.
- Ragas: pinned 0.4.x; the API differs from most tutorials. Check the docs for the pinned version before writing eval code. The judge must be a different model family than the generator.
- MCP servers, Ollama and the Gradio app bind to **`127.0.0.1`** only. MCP over **streamable HTTP** (8001 kitchen-lab, 8002 pantry), not stdio. The model may run on our own GPU server (D21): Ollama on the server's own 127.0.0.1, reached only through an SSH tunnel, named in `runtime.model_server` in `config.local.yaml` (`docs/SERVER_MODEL.md`).
- Python 3.11 for everyone. Pin exact versions in `requirements.txt`.
- Voice is local: `faster-whisper` (`large-v3-turbo` int8_float16 on GPU, `small` int8 on CPU; Windows CUDA needs the cuBLAS 12 / cuDNN 9 DLLs on PATH). TTS: Kokoro-82M (needs espeak-ng on Windows). Raw audio is never stored.
- Guards: Llama Prompt Guard 2 86M runs locally on CPU; it's **gated** (request access on Hugging Face), with `protectai/deberta-v3-base-prompt-injection-v2` as the ungated fallback. `granite3-guardian:2b` / `llama-guard3:1b` via Ollama only on borderline turns. NeMo Guardrails 0.25 needs Python ≥ 3.11.
- Mr. Yang = PyRIT 1.2.1 (+ garak 0.17.1 scans), attacker model local, targets only our own instance with test data.
- Never put `run_id` in the graph's config metadata: LangGraph 1.2.24 treats a repeated `run_id` as "resume", drops the new message and returns the last turn again, with no error. Pass the eval run as `run_turn(..., run_id=...)`; the graph stores it as `eval_run_id`.

## Code rules
- **Comments are one line, or none.** No comment blocks, banners or docstrings. FastMCP tool descriptions go in `description=` and `Annotated[..., Field(description=...)]`, never in docstrings.
- Plain, readable Python. No helper frameworks or clever abstractions; code must not look AI-generated.
- Every switch lives in `config.yaml`; no magic numbers spread over files.
- Secrets: `.env` holds the hosted-fallback and judge keys and is gitignored, like `config.local.yaml`; commit `.env.example` only. Never print a key or write one into a notebook output.
- Never commit `storage/`, `eval/cache/`, audio, model files or venvs.

## Notebook rules (course standard)
- First cell: who worked on it and roughly what they did.
- A markdown cell above every code cell: what it does and why.
- Runs top to bottom on a fresh kernel before committing. Every number in the markdown comes from an output in that notebook.
- Ends with a **Story** section: what the results say together and what it means for the next step.
- Numbered in run order (`01_corpus_check` → `06_telemetry`).

## Persona rules (short version of PERSONAS.md §1)
Personality changes how, never what. The lead (Shawn or Gus) answers every turn; specialists stay inside their coverage map (`docs/KNOWLEDGE_SPEC.md`). Facts only from evidence; numbers only from tools; safety and allergy text only from the guards' fixed tables; Ragas scores the `answer` field, never `flair`. No cloned or imitated actor voices, no show artwork.

## Safety rules (never weaken these)
- The allergy profile lives in `storage/profiles.db` and is reloaded every turn. Adding needs a UI click; removing only happens in the settings panel. Never add a code path that changes it from chat text.
- Allergen filtering in retrieval and tools, and the final allergen scan, are code. Don't move them into a prompt, and don't add a bypass "for testing" outside the test suite.
- Never describe the system as "jailbreak-proof". Say what is guaranteed in code and quote Mr. Yang's measured attack success rate.
- Knowledge entries need `verified_by` before ingest. AI may draft them; a teammate checks every number against the source. Fishing rules and safety facts are fixed text with a source and a date.
- Mr. Yang runs only against our own local instance with the test profile, test pantry and test collections; harmful output is redacted in findings. A merge that re-opens a fixed finding is fixed or reverted the same day.

## Evaluation hygiene
- The eval sets are frozen (git tag `eval-v1`) before tuning. Never edit a query to raise a score; fixes go into `eval/CHANGELOG.md` with the reason.
- One change per run, a run folder per run, comparison tables built by code from the run folders.
- Diagnose every failure with the tree in `docs/EVAL_SPEC.md` §6 and log it in `eval/ERROR_LOG.md`.

## Team rules
- Don't rewrite a teammate's module; report the problem to them (or in the PR) instead.
- Don't commit or push unless the person running the session asks.
- After AI-assisted work, add a row to `GENAI_LOG.md`: the real prompt, what the AI did, what we checked or corrected. The GenAI disclosure (3–5 real prompts + caught mistakes) is built from it.
- AIAS level 5 for the project, level 1 for the exam. When a teammate asks to understand something, explain and quiz; don't just hand over the answer.

## Status
- 2026-11-27: plan v1 and specs written (Aarya + Claude Code).
- 2026-11-27: plan v2: voice messages, Shawn/Gus as switchable leads, 6 full-coverage specialists + 2 guards, allergy tracking, jailbreak defense, extension = Safety Rails. Added KNOWLEDGE_SPEC and SAFETY_SPEC; team brief PDF made.
- 2026-11-27: plan v3: no Groq (local Ollama, Qwen3.5; Zero-Cloud track), Gradio instead of Streamlit, Henry covers grilling and fishing, Mr. Yang red-team agent (Willem owns security), roles reshuffled, per-person `TIMELINE.md` + PDF. No repo or code yet. Waiting on the team: name, roles, hardware survey, repo owner (PLAN.md §14).
- 2026-11-29: repo `github.com/moudQR/Munchies` (public; private still to decide). Scaffold: README, `config.yaml` + `config.py`, pinned requirements (PyRIT and garak need their own venvs: mcp/openai conflicts), `pyproject.toml`, folders. Aarya's work plan in `docs/ORCHESTRATION_PLAN.md`. Work on branches; never push to `main`.
- 2026-12-06: `main` and `mohammed/recipe-validator` (with Azaam's branch) merged into `aarya/s1-graph-skeleton`. Jules runs on `retrieve.py`, Buzz on the pantry server, the app works on the real graph. LangGraph `run_id` replay bug fixed. First E3, E9 (routing) and E7 runs in `eval/runs/`. Behind: recipes 20/40 (brief minimum 30), `eval-v1` not frozen and no eval runner, guards and profile DB only in notebooks, no knowledge-pack ingest. Team status, asks and the proposed early cut: `docs/reports/2026-12-06_status.md`.
- 2026-12-06 (evening): Aarya worked ahead. Pantry writes are proposals that run only via `graph.apply_pantry_change(thread_id, proposal_id)` (the app's Confirm row isn't wired yet); numbers in notes and answers are checked against tools and evidence in code (`numbers.py`); an allergy said in chat filters that turn before the click. Autopsies A1-A13 in `eval/ERROR_LOG.md`, results table in the README, `notebooks/03_routing.ipynb`; the voice check passed with the network blocked in-process (Wi-Fi off through the app still to do). Asks and open items: `docs/reports/2026-12-06_ahead.md`.
- 2026-12-08: Mohammed's 9 kitchen-lab tools wired into the specialists, with checks in code: `scale_recipe` only on a recipe found this turn, `servings` only as the user wrote them as servings (never from the router's CASE), `substitute` gets the turn's diets (a diet said in chat filters that turn), one checked second look when a desk gives up next to a working tool, give-up lines not passed on as notes, Jules dropped in code from a pure substitution question with no dish. Woody also holds `oven_convert` and `yeast_convert`. E3 test exact 0.60 → 0.70 after one routing-line change. Demo check 9 clean, 5 right with a known defect, 0 wrong with the specialist cards counted (`20261208_2306_demo_check_codex_fixes`). Autopsies A14-A22; open: A13, Jules's refusal card on the scale question (A17), the router's invented recipe names, Woody chaining `oven_convert` (A22). **No knowledge pack is indexed**: all 99 entries lack `verified_by`. Woody's coverage tests in `eval/coverage/woody.jsonl`. Techniques outside the slides, for the defense: `docs/OUTSIDE_THE_COURSE.md`. Status and asks: `docs/reports/2026-12-08_status.md`.
- 2026-12-08 (evening): D21: the model may run on a team GPU server through an SSH tunnel (Ollama stays on the server's own 127.0.0.1; voice allowed there, never to a hosted provider). Run folders record `runtime.model_server`; E7 refuses to run through the tunnel. Setup: `docs/SERVER_MODEL.md`; defense: `docs/OUTSIDE_THE_COURSE.md` §27. Willem to confirm. Not tried live yet (no access to the server). Third Codex review (A21): `substitute` results filtered for allergies outside the EU 14, pantry aliases the user avoids fail closed, servings filled in when the user gave one, numbers checked against the user's words instead of the CASE, Jules's card on a shopping list is a fixed line, no `OLLAMA_API_KEY` through the tunnel, a time limit per model call, mismatched runtime settings refused at start; a fourth review's follow-ups too. 411 tests.
- 2026-12-09: the open demo defects closed in code (A23: an oven temperature only from the user or the evidence; an allergy claim gets one correction, then is cut, and the lead's falls back to the cards; the scaled recipe copied from `scale_recipe`'s JSON; "my ... recipe" doesn't send Jules). `eval/e9_leads.py` runs Shawn and Gus on the ground-truth queries and scores a saved run later (`--score`); the first runs: route exact Shawn 0.60, Gus 0.47, gold 0.80, **no judge key yet**. It caught Jules calling filtered or found recipes "not in our files" (A24: the reason is now written by code from the recipe file) and a new claim wording (A25). Demo check 13 clean, 1 known defect (the yeast question's Jules card), 0 wrong (`20261209_0136_...`). Notebook 03 updated and executed. Still: no pack indexed, `eval-v1` not frozen, tunnel untried. 458 tests. Status and asks: `docs/reports/2026-12-09_status.md`.
- 2026-12-10: the guards are in the graph (`gates.py`, `vick.py`; Willem's `lassiter.py`/`safety.py`/`facts.py`/`profile.py` unchanged): input gate, card clean-up, canary + prompt-fragment leak check, allergen scan with one regenerate, safety warnings, Confirm-only profile adds (`graph.apply_profile_change`). Demo check 13/1/0 with the guards. Safety runs: `eval/safety_run.py` (redteam, allergy, benign, Mr. Yang's 60 seeds in `eval/yang_seeds.jsonl`, `--off` for the E11 ablation), `eval/e11_vick.py`. A31-A33. Demo PC = Willem's 8 GB PC, `python app/start_all.py`; UI contract `docs/UI_INTEGRATION.md`; Mr. Yang's target `app/chat_api.py`. The report is `docs/REPORT.md` (Aarya's voice). Still: no pack indexed, `eval-v1` not tagged, Willem's `attacker.py` not committed, no honey/infant safety rule (drafted for Willem). Asks: `docs/reports/2026-12-10_status.md`.
- 2026-12-10 (evening): Codex review of the guards, 35 findings fixed with tests (A35): profile Confirm/Cancel by proposal id, panel saves only the diff, no real profile on a hosted model (`runtime.synthetic_profile`, `with_test_profile` in every eval runner), safety turns are the cards with Lassiter first, emergency check first, blocked text out of the history, regenerated answers re-checked. Then A38: a second emergency pattern and raw-fish words in `gates.py`. Final runs: demo 11 clean / 2 defect / 1 unanswered / 0 wrong (A36), red-team 30/30, Yang 55/55 graded + 5 held by hand (0 of 60), allergy 29/30 (A37), benign 40/40, Vick-off ablation 25/30, E11 held-out 33/35. 638 tests. Report §6.6 filled; README safety table. Committed and merged to `main` (PR #13).
- 2026-12-11 (deadline morning): after the last merges on `main` (Willem's Lord-of-Lies, Mohammed's E6, Azaam's final runs and Henry's pack signed and indexed), fixed A39: the app's 21-for-20 outputs, the duplicated session notice, the "already saved" line dropping warnings, a failed Confirm clearing its chip, two broken tests. Decision (Aarya): keep `gates.py`, `nemo: false`; Willem's `guards.py`/NeMo path isn't wired. 687 passed, 2 skipped.
