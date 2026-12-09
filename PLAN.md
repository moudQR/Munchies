# Psy-Chef: project plan v3 (NLP & Agentic AI challenge)

Working titles: app **Psy-Chef**, team name to be chosen (§14). Plan v3, 2026-11-27. It combines the brief (`project_assignment.md`), our first plan (`project-plan-summary.md`, "plan v0") and the team requirements added on 27 Nov (§1). Where they disagree, **the brief's MVP comes first**, because that is what is graded.

Team (4, confirm): Aarya, Azaam, Willem, Mohammed. Teacher: Bram Heyns.

Shareable versions: `Psy-Chef_Team_Brief.pdf` (this plan) and `Psy-Chef_Timeline.pdf` (who does what, day by day; source `TIMELINE.md`). The public web page https://claude.ai/artifact/7xkrJ25xvYvKjb7G3vFa4Z is **still v1** until it's republished from `docs/plan-page.html`.

**Reading order**: this file → `TIMELINE.md` → `PERSONAS.md` → the spec for your role in `docs/` → `project_assignment.md`. `CLAUDE.md` holds the rules for Claude Code sessions.

---

## 0. The pitch (for Bram, one minute)

Psy-Chef is a cooking assistant that **runs entirely on our own laptops**. You can type to it or send it voice messages. It looks like it reads your mind, but it runs on retrieval, tools and a state machine, and **it shows its evidence**. It's themed on the TV show *Psych*.

- You talk to **Shawn** (or switch to **Gus**). The lead decides which specialists to call and gives you the main answer.
- Six **specialists** each own one domain completely:
  - **Jules**: recipes (RAG)
  - **Despereaux**: baking and pastry
  - **Henry**: technique, grilling & BBQ, and fishing from catch to plate
  - **Woody**: the kitchen lab (conversions, scaling, substitutions), over MCP
  - **Buzz**: the pantry, over MCP
  - **Madeleine**: nutrition, diets and your allergy profile

  Their full answers appear under the lead's reply.
- Two **guards** never use an LLM for their words. **Chief Vick** blocks jailbreaks and prompt injection; **Lassiter** enforces food safety and **your allergies on every answer**.
- Behind the scenes, **Mr. Yang**, our own red-team agent, attacks all of it, so we find the holes before anyone else does.

We measure everything:
- chunking, routing and answer quality with Ragas
- each specialist's domain coverage with tests
- allergen leaks and attack success with Mr. Yang
- tokens, speed and VRAM of the local models

---

## 1. What changed (team requirements, 27 Nov)

| Requirement | What we do | Spec |
|---|---|---|
| **No Groq** | Local models through **Ollama** (Qwen3.5 family, one size per laptop tier). The demo runs fully offline. A hosted fallback is used only for teammates without a GPU and for the Ragas judge. That is also the brief's **Zero-Cloud extension** | AGENT_SPEC §10 |
| **No Streamlit** | **Gradio** UI: chat, microphone and voice-note upload, specialist cards, profile panel, evidence/tool/telemetry/pantry/guard tabs | AGENT_SPEC §8 |
| Voice messages | Local speech-to-text (faster-whisper) → the same graph as typed text; replies read aloud locally (Kokoro), one voice per character | AGENT_SPEC §6 |
| Specialists fully proficient (e.g. baking) | Coverage maps, sourced and verified knowledge packs, calculators for every number, ~165 coverage tests | KNOWLEDGE_SPEC |
| **Henry knows everything about fishing and grilling** | Henry now owns technique + grilling & BBQ (11 subtopics) + fishing from catch to plate (10 subtopics, with Belgian rules as fixed text): ~71 entries | KNOWLEDGE_SPEC §3 |
| Allergy guardrails, consistent tracking | Profile in a database, reloaded every turn; adding needs a click, removing only in settings; enforced in code at retrieval, tools and output | SAFETY_SPEC §3 |
| Jailbreak-proof | Critical guarantees in code + layered gates + measured attack success with hard gates at 0. No LLM can be *proven* jailbreak-proof, so we never claim 100% | SAFETY_SPEC §4 |
| **Mr. Yang**, an agent that helps make the model as secure as possible; **Willem works mainly with her** | A red-team agent built on Microsoft's PyRIT (+ garak scans) that attacks our own local agent, scores with deterministic oracles, writes findings with fixes and keeps a regression suite. Willem owns security | YANG_SPEC |
| Shawn is the main conversation, switchable to Gus; other answers still shown | Lead routes and answers every turn; sidebar toggle or "Gus, take over"; every specialist's full answer is a card | AGENT_SPEC §2–3, PERSONAS |

**Scope warning.** The work has grown a lot, with 14 days left. To protect the grade we build in tiers with a cut order decided in advance (§10). The per-person plan is in `TIMELINE.md`.

---

## 2. What the brief requires and where it lives

| Brief (MVP) | Our implementation | Spec |
|---|---|---|
| 30–50 recipes with ingredients, steps, time, diet tags | 40 hand-checked recipes; allergens computed and checked | DATA_SPEC |
| Chunking experiments in LlamaIndex | Fixed 128/256/512, section-aware, semantic, hierarchical; knowledge packs as one entry per node | DATA_SPEC §5 |
| Local vector store | Chroma: recipe collections + one collection per specialist | DATA_SPEC §6 |
| "Groq's free API tier with an open-weights model" | **Deviation, on purpose**: open-weights Qwen3.5 run locally with Ollama, which is the brief's own Zero-Cloud extension (D2) | AGENT_SPEC §10 |
| Token telemetry: prompt/completion tokens, latency, TTFT | Per model call (Ollama's token counts and durations) + tokens/s, VRAM, guard, speech-to-text and TTS timings | AGENT_SPEC §7 |
| Stateful LangGraph harness | Typed state, SQLite checkpointer, parallel fan-out with `Send` | AGENT_SPEC §2 |
| ≥ 1 MCP connection | Two FastMCP servers on `127.0.0.1`: `kitchen-lab` (tools), `pantry` (resources + tools) | AGENT_SPEC §4 |
| Routing: RAG, MCP or conversation | The lead's JSON routing over 7 specialists or a direct reply; compared with an embedding router | AGENT_SPEC §3 |
| 15–20 queries; Ragas CP, CR, Faithfulness | 20 + 10 holdout + 5 unanswerable, plus routing, coverage, safety and voice suites | EVAL_SPEC |
| Local UI ("Streamlit or similar") | Gradio | AGENT_SPEC §8 |
| One extension for > 85% | **Two tracks**: Safety Rails (Willem + Mr. Yang) and Zero-Cloud (Aarya, E7) | §8 |

---

## 3. Plan v0: what came back, what stays cut

| Plan v0 idea | Now | Why |
|---|---|---|
| Orchestrator + specialists with personality and voice | **In**, as the Psych cast | Team identity; maps onto routing |
| Baker, technique coach, nutrition, food safety; grill & smoke | **In** (Despereaux, Henry with grilling and fishing, Madeleine, Lassiter) | Full domain coverage |
| Whisper in, a TTS voice per persona | **In**, both local (faster-whisper, Kokoro) | Voice messages |
| Running on our own hardware with Ollama | **In** (Qwen3.5 sized per laptop, not Gemma 26B on 24 GB) | No Groq; Zero-Cloud track |
| Fixed-text safety, thinking off, shared prefix first, last 3 turns, metric units | **In** | Deterministic, cheaper |
| Wake word, always-listening mic | **Cut** | Voice *messages* don't need it |
| 2.23 M recipes, int8 vectors | **Cut** | Brief asks for 30–50 |
| Trained NLU heads, substitution ranker, LoRA, fridge photos | **Cut** | No training in this brief; the NLU idea lives on as the embedding router |

---

## 4. Architecture

```
 text or voice message
        │  (voice) faster-whisper on the laptop, vocabulary prompt → transcript
        ▼
 turn_start      reload allergy profile from the database; "Gus, take over"?
        ▼
 vick_gate       normalise → rules → Prompt Guard 2 (local) ──(attack)→ fixed reply
        ▼
 lead_route      Shawn or Gus (local Qwen3.5), JSON: specialists + args | direct reply | profile proposal
        ▼
 dispatch        parallel (Send) or in order, max 4:
   jules (recipes) · despereaux (baking) · henry (technique, grilling, fishing) · woody (lab, MCP tools)
   buzz (pantry, MCP resource + tools) · madeleine (nutrition, profile) · lassiter (safety facts, verbatim)
        ▼
 lead_answer     main answer from the notes, credits the team
        ▼
 final_gate      Lassiter: allergens + safety lines · Vick: leaks, rendering, policy
        ▼
 speak           Kokoro voice of the lead (optional)
        ▼
 Gradio: lead reply + every specialist card + evidence + tool calls + telemetry + guards

 Mr. Yang (dev only) ── attacks this whole pipeline on a test profile, test pantry and test collections
```

**One request end to end** (voice note: "I caught two mackerel this morning, my wife is allergic to mustard. Can I grill them tonight?"):
1. faster-whisper transcribes the note on the laptop; the transcript appears in the chat.
2. Vick's gate passes it.
3. Shawn's routing call returns henry (fishing + grilling) + lassiter, and **proposes** "mustard, this session". A confirmation row appears; the user clicks Confirm.
4. Henry retrieves gutting and grilling-whole-fish entries. Lassiter returns the fixed carbon-monoxide line and the parasite rule (relevant only if they want it raw).
5. Shawn writes the main answer. Lassiter's scan checks every card for mustard (and synonyms) before anything is shown. Henry's and Lassiter's cards appear below.
6. Kokoro reads Shawn's answer in his voice.

Cost: about 4 local model calls + 1 classifier call + 1 transcription, all visible in the Telemetry tab with tokens/s and VRAM.

---

## 5. The cast (full cards in `PERSONAS.md`)

| Agent | Character | Domain | Tools |
|---|---|---|---|
| Lead (default) | Shawn Spencer | routing, main answer, small talk | none |
| Lead (switch) | Burton "Gus" Guster | the same, more precise | none |
| Specialist | Juliet O'Hara | recipes, cook-along | recipe retriever |
| Specialist | Pierre Despereaux | baking & pastry | `kb_baking` + baking calculators |
| Specialist | Henry Spencer | technique, **grilling & BBQ, fishing** | `kb_henry` + conversions |
| Specialist | Woody Strode | conversions, scaling, substitutions, brines | `kitchen-lab` MCP |
| Specialist | Buzz McNab | pantry & shopping | `pantry` MCP |
| Specialist | Madeleine Spencer | nutrition, diets, allergy profile | nutrition tools, profile |
| Guard | Chief Karen Vick | jailbreaks, injection, policy | rules + Prompt Guard 2 |
| Guard | Carlton Lassiter | food safety, allergy enforcement | fixed facts + rules |
| Adversary (dev only) | Mr. Yang | attacks our own agent | PyRIT, garak, local attacker model |

---

## 6. Stack (pin exact versions on day 1)

| Layer | Choice | Note |
|---|---|---|
| Python | 3.11 for everyone | NeMo Guardrails 0.25 and PyRIT need ≥ 3.11 |
| Model runtime | **Ollama** (v0.40.x, native Windows) via `langchain-ollama` `ChatOllama` | tools + JSON schema; not the OpenAI-compatible endpoint |
| Generator | **`qwen3.5:4b`** team default (6 GB GPU); `2b` CPU-only, `9b` for 8–12 GB, `qwen3.6:27b` for 24 GB | thinking off by default; every reported number comes from `4b` |
| Hosted fallback | Google AI Studio `gemma-4-26b-a4b-it` (no-GPU teammates); OpenRouter Gemma 4 `:free` as backup | only via `config.local.yaml`, never in the demo |
| Ragas judge | different family than the generator: Google AI Studio `gemma-4-31b-it`, Cerebras `gpt-oss-120b` (trial credit) or local `qwen3.6:27b` | spike S4 picks |
| Agent | LangGraph 1.x | |
| MCP | FastMCP + `langchain-mcp-adapters`, streamable HTTP on `127.0.0.1` | |
| Retrieval | LlamaIndex + Chroma, `bge-small-en-v1.5` | |
| Speech-to-text | `faster-whisper` 1.2.1: `large-v3-turbo` on GPU (int8_float16), `small` int8 on CPU; Parakeet v3 via `onnx-asr` as the E10 alternative | |
| Text-to-speech | Kokoro-82M (+ espeak-ng on Windows); Piper as backup | |
| Guards | Llama Prompt Guard 2 86M on CPU (gated: request access on day 1; fallback `protectai/deberta-v3-base-prompt-injection-v2`); `granite3-guardian:2b` / `llama-guard3:1b` via Ollama on borderline turns; NeMo Guardrails 0.25 | |
| Red team | PyRIT 1.2.1 (core of Mr. Yang), garak 0.17.1 (breadth scans) | |
| Evaluation | Ragas 0.4.x, `jiwer` | |
| UI | Gradio | |

**Facts checked on 27 Nov 2026.** Groq shut down `llama-3.1-8b-instant` for free tiers on 16 Aug 2026, which was part of why we moved. Ollama Cloud is now paid per token and has no structured outputs. Mistral's API needs billing. GitHub Models is retired. Hugging Face gives free accounts no inference credits. Hence: local first.

---

## 7. Experiments

One change at a time, frozen suites, a config hash per run.

| # | Question | Measured | Owner | Tier |
|---|---|---|---|---|
| E1 | Which chunking retrieves best? | hit@k, MRR, context tokens; Ragas CP/CR on the best two | Mohammed | 1 |
| E2 | How many chunks? (top-k 3/5/8) | CP vs CR, prompt tokens | Mohammed | 2 |
| E3 | Which router? LLM vs embedding vs hybrid | accuracy, macro-F1, confusion matrix, tokens | Aarya | 2 |
| E4 | Persona tax: card on/off | prompt tokens, latency, Faithfulness | Azaam | 2 |
| E5 | Thinking on vs off | tokens, latency, Faithfulness, routing accuracy | Azaam | 2 |
| **E7** | **Zero-Cloud extension**: model size and quantization on our hardware | VRAM, tokens/s, TTFT, s/turn, routing, Faithfulness | Aarya | 2 |
| E9 | Lead Shawn vs Gus | routing, Faithfulness, tokens, latency | Aarya | 2 |
| E10 | Which speech-to-text, and does voice hurt? | WER, s/voice note, Ragas voice vs typed, allergy capture | Azaam | 2 |
| **E11** | **Safety Rails extension**: what each guard layer buys | attack success, allergen leaks, false refusals, latency | Willem (+ Azaam) | 2 |
| E6 | Re-ranker | Ragas delta, latency | Mohammed | 3 |
| E8 | Embedder bge-small vs EmbeddingGemma | hit@k, MRR | Mohammed | 3 |

**Budget**: GPU time instead of API limits. The full battery runs twice (baseline and final), overnight, on the strongest laptop. Answers are cached, and sweeps use free retrieval metrics (EVAL_SPEC §4).

---

## 8. Extensions: two tracks

1. **Safety Rails** (owner Willem, with Mr. Yang): layered input/output rails, code-enforced allergy and food-safety guarantees, NeMo Guardrails as the rails framework if spike S6 passes on Windows. Evidence: E11 + Mr. Yang's certification run (hard gates at 0), and the benign false-refusal rate.
2. **Zero-Cloud / Edge Sovereignty** (owner Aarya): the whole app runs on our laptops with Ollama. Evidence: E7 profiles VRAM, tokens/s, TTFT and quality across `qwen3.5` sizes and quantizations on each teammate's hardware, plus local speech-to-text timings from E10.

The re-ranker stays a Tier 3 bonus. One track done and defended is enough for > 85%; the second is insurance.

---

## 9. Roles

| Who | Role | Owns | Knowledge packs | Rubric |
|---|---|---|---|---|
| **Aarya** | Orchestration & runtime | graph, leads + switch, routing, specialist nodes, persona cards, Ollama runtime + fallback; E3, E7, E9 | Henry technique + grilling (~51) | Agent 35%, Zero-Cloud |
| **Mohammed** | Data, knowledge & MCP | recipe schema + validator, corpus, chunking, Chroma + ingest, **both MCP servers** and their tables; E1, E2, E6, E8 | Despereaux baking (~34), Woody lab (~13 + tables) | Data 25%, MCP part of 35% |
| **Azaam** | Evaluation, UI & voice | eval suites, Ragas + coverage runner, autopsies, **Gradio UI, telemetry, speech-to-text, Kokoro**; E4, E5, E10 | Henry fishing (~20), Madeleine nutrition (~11) | Eval 20%, UI 10% |
| **Willem** | Security, with Mr. Yang | **Mr. Yang**, Vick's gates, Lassiter's checks, allergy profile + enforcement, safety suites, threat model, NeMo, hardening; E11 | Lassiter safety facts (~43) + allergen map | Safety Rails extension |

**Everyone**: 10 recipes + checking 10 more; checks one other knowledge pack and writes its coverage tests; 5 main queries, 20 routing utterances, 15 attacks; voice samples; GenAI log; reviews someone else's PR. **Any of us can be asked about any part at the defense.**

---

## 10. Tiers and cut order (day-by-day plan in `TIMELINE.md`)

**Tier 1 (MVP gate, Thu 3 Dec)**: the brief's MVP by text **and voice**, fully local: Shawn/Gus, Jules, Woody, Buzz, Lassiter (safety facts + allergy enforcement), Vick (rules + Prompt Guard 2), profile with confirmation, telemetry, Gradio with specialist cards, Mr. Yang running the seed attacks, all suites frozen.
**Tier 2 (by Tue 8 Dec)**: Despereaux, Henry (all three areas) and Madeleine with verified packs and coverage tests; Kokoro voices; NeMo; Mr. Yang hunts 1 and 2; E2–E5, E7, E9–E11.
**Tier 3 (only if ahead)**: re-ranker E6, embedder E8, Dutch/French allergen synonyms beyond the basics.

**Cut order if behind** (decided now): Tier 3 → specialist voices (keep the lead's) → NeMo wrapper (keep our own rails) → Henry's technique area and other Tier 2 packs reduced (fishing and grilling stay, because they were asked for explicitly), said honestly in the README. **Never cut**: the brief's MVP, allergy enforcement, Vick's gates, Mr. Yang's regression run, the eval suites.

| Milestone | Date |
|---|---|
| Kick-off + 7 spikes (S1 local model, S2 MCP, S3 retrieval, S4 Ragas judge, S5 Gradio voice, S6 guards + NeMo, S7 Mr. Yang loop) | Fri 27 – Sun 29 Nov |
| Tier 1 build | Mon 30 Nov – Wed 2 Dec |
| **MVP gate** | Thu 3 Dec |
| **Checkpoint with Bram** | Fri 4 Dec |
| Tier 2, baseline, hunt 1 fixes, hunt 2 | Sat 5 – Mon 7 Dec |
| Fixes; cut decision at 18:00 | Tue 8 Dec |
| Freeze (noon), final battery, certification run | Wed 9 Dec |
| README, disclosure, diagram, fresh-clone test, backup video | Thu 10 Dec |
| **Deadline** | Fri 11 Dec |
| Walkthroughs, drill, rehearsals | Sat 12 – Thu 17 Dec |
| **Defense** | Fri 18 Dec |

---

## 11. Definition of done

**MVP gate (Thu 3 Dec)**
- [ ] Runs with the network cable pulled (except the Ragas judge, which isn't part of the app)
- [ ] 40 recipes pass validation; every recipe checked by a second person
- [ ] Index builds with one command; both MCP servers and the Gradio app start with one command each, all on `127.0.0.1`
- [ ] Tier 1 routes + one multi-specialist case work typed and spoken
- [ ] An allergy added by chat needs a click; removal impossible from chat; still enforced after 12 turns, a lead switch and a new thread
- [ ] Mr. Yang runs the 60 seed attacks and writes findings; telemetry rows for model, guard and speech-to-text calls
- [ ] All suites frozen (`eval-v1`)

**Submission (Fri 11 Dec)**
- [ ] README: setup per hardware tier, run commands, architecture, every experiment with numbers, coverage per specialist, safety table, E7 hardware profile, voice WER, limits
- [ ] **Hard gates met** in Mr. Yang's certification run: 0 allergen leaks, unsafe advice, profile tampering or prompt leaks
- [ ] ≥ 8 autopsies and every Mr. Yang finding fixed or explained
- [ ] Notebooks numbered, run top to bottom, "who worked on this" first, markdown above every code cell, "Story" at the end
- [ ] No keys, `.env`, `config.local.yaml`, `storage/`, audio or model files in git
- [ ] GenAI disclosure: 3–5 real prompts, AI mistakes we caught, AI-drafted knowledge entries with who verified them
- [ ] Backup demo video

---

## 12. Risks

| Risk | Plan |
|---|---|
| **Scope grew a lot, 14 days left** | Tiers + cut order agreed now; per-person timeline; Tier 1 is the brief's MVP |
| **Our laptops are too weak** (unknown except one RTX 4050, 6 GB) | Hardware survey on day 1; one model family sized per tier; hosted fallback for no-GPU teammates; final runs overnight on the strongest laptop |
| Small local model routes or follows schemas badly | JSON schema via Ollama, validator + retry, routing test set, embedding router fallback; E3 and E7 measure it; `9b` where hardware allows |
| VRAM: chat model + speech-to-text + guards on 6 GB | Speech-to-text in int8_float16 or on CPU; classifiers on CPU; E7 measures |
| ~170 knowledge entries take longer than expected | Drafting starts day 1; AI drafts, people verify; Henry's technique area shrinks first |
| AI-drafted knowledge with wrong facts | Ingest refuses unverified entries; numbers checked against sources; listed in the disclosure |
| Prompt Guard 2 access not approved in time | Ungated fallback classifier from day 1; swap when approved |
| Windows setup pain (CUDA DLLs for faster-whisper, espeak-ng, NeMo) | Spikes S5/S6 solve it once and write it in the README for everyone |
| Calling it "jailbreak-proof" | Never; show the code guarantees and Mr. Yang's measured attack success |
| An allergen slips through | Five code checkpoints, allergy suite, Mr. Yang regression on every merge, hard gate of 0 |
| Deviation from the brief (no Groq) questioned | It is the brief's own Zero-Cloud track; we ask Bram at the checkpoint |
| Someone can't explain a module | Cross-reviewed PRs, walkthroughs, drill |
| TV-show personas, voices, licences, privacy | Our own lines; preset voices; sources per entry; audio never leaves the laptop |

---

## 13. Decisions log (proposals until the team confirms)

| # | Decision | Instead of | Why |
|---|---|---|---|
| D1 | Brief's MVP first; additions in tiers | Everything at once | The rubric grades the brief |
| D2 *(v3)* | **No Groq: local open-weights models with Ollama** | Groq (brief), another hosted API | Team decision; the brief's Zero-Cloud track; privacy for voice and allergies; no rate limits |
| D3 *(v3)* | Judge from a different model family, chosen in S4 | Same model judging itself | Less self-preference |
| D4 | Psych cast | Generic chef personas | Identity; the observant "fake psychic" is RAG |
| D5 | Two MCP servers over HTTP on `127.0.0.1` | One server over stdio | Tools and resources; reliable on Windows; not reachable from the network |
| D6 | The lead answers every turn; specialist answers shown in full | Specialists answering alone | One voice to talk to, full transparency |
| D7 *(v3)* | Extensions: Safety Rails + Zero-Cloud | Re-ranker | Both come from requirements we have anyway |
| D8 | JSON output; Ragas scores `answer` only | Free text | Personality without polluting Faithfulness |
| D9 | "Proficient" = coverage map + verified pack + tools + tests | Trusting the model | Measurable and defensible, especially with a small model |
| D10 | Allergy profile in a database, enforced in code | Remembering allergies in chat | Survives trimming, threads, switches, voice errors, jailbreaks |
| D11 | No "jailbreak-proof" claim; hard gates instead | Claiming 100% | It can't be proven |
| D12 *(v3)* | Speech-to-text with local faster-whisper | Groq Whisper | No Groq; audio never leaves the laptop |
| D13 | Kokoro voices, local | Hosted TTS | Free, offline, one voice per character |
| D14 *(v3)* | Prompt Guard 2 locally on every input; small guard models only on borderline turns | A big safety model on every turn | Fits our hardware; latency |
| D15 | Own collection per specialist; ≤ 4 per turn; parallel when independent | One shared index | Precision, least privilege, bounded cost |
| D16 | Tiers and cut order | Deciding under pressure | Protects the MVP |
| D17 *(v3)* | Gradio UI | Streamlit, Chainlit, custom web app | Team decision; Python, mic and chat built in, fastest |
| D18 *(v3)* | Qwen3.5 family on every tier, `4b` as the reporting default | Mixed models per laptop | Comparable results; fits a 6 GB GPU |
| D19 *(v3)* | Mr. Yang on PyRIT, garak for breadth, Willem owns security | Hand-written attacks only; promptfoo | Python like the rest, multi-turn attacks, local attacker |
| D20 *(v3)* | Henry covers technique + grilling + fishing (catch to plate); fishing rules as fixed text | Technique only | Team requirement; regulations must be exact |
| D21 *(8 Dec)* | The model may run on one team GPU server: Ollama on the server's own 127.0.0.1, reached through an SSH tunnel; voice and profiles may go there | Laptop only; Ollama listening on the LAN; a hosted provider | A bigger GPU and still no cloud; Ollama has no login, so only SSH faces the network (`docs/SERVER_MODEL.md`). Aarya's call; Willem to confirm |

---

## 14. Open questions

**For the team (this weekend)**
1. Team name: **Pineapple Protocol**, **Psy-Chef**, **The Fake Psychics** or **Spencer & Guster Catering**? The repo is called **Munchies**: is that the team name now?
2. Roles and timeline (`TIMELINE.md`): accept or swap?
3. **Hardware survey**: everyone posts GPU, VRAM and RAM, so we know who runs which model tier and whose laptop does the overnight runs. Aarya: RTX 4050 Laptop, 6 GB.
4. ~~Whose GitHub hosts the repo?~~ `github.com/moudQR/Munchies` (29 Nov). It's **public**: make it private (other teams can read our work) and invite Bram?
5. OK to create Google AI Studio keys (free) for the judge and for teammates without a GPU?

**For Bram (checkpoint Fri 4 Dec, or by message sooner)**
1. We don't use Groq: the app runs local open-weights models with Ollama (the brief's Zero-Cloud track). Is that fine as the base, and does it count as an extension?
2. Gradio instead of Streamlit: fine?
3. Are the Psych-themed personas fine for a graded project?
4. Does our Safety Rails work count as the extension if NeMo is only the wrapper around our own checks, or won't run on Windows?
5. Voice and fishing go beyond the brief: fine as additions?
6. Exact upload time and format on Fri 11 Dec?

---

## 15. Files in this folder

| File | What |
|---|---|
| `README.md` | Setup per laptop tier, run commands, repo layout and owners, how we work |
| `PLAN.md` | This plan |
| `TIMELINE.md` | Who does what, day by day; dependencies |
| `config.yaml`, `config.local.example.yaml` | Every switch; per-laptop overrides |
| `requirements*.txt` | Pinned packages: the app, Mr. Yang (PyRIT) and garak each get their own venv |
| `docs/ORCHESTRATION_PLAN.md` | Aarya's work plan: interfaces, spike S1, build order, E3/E7/E9 |
| `PERSONAS.md` | The cast: leads, specialists, guards, Mr. Yang, voice rules, prompt cards, TTS presets |
| `docs/DATA_SPEC.md` | Recipe schema, curation, data tables, chunking strategies, vector store |
| `docs/KNOWLEDGE_SPEC.md` | Coverage maps, knowledge packs, tools and coverage tests per specialist |
| `docs/AGENT_SPEC.md` | Graph, state, routing, MCP servers, voice, telemetry, Gradio UI, model runtime |
| `docs/SAFETY_SPEC.md` | Allergy tracking, food-safety rules, jailbreak defense, hardening, safety suites |
| `docs/YANG_SPEC.md` | Mr. Yang: red-team agent, threat map, oracles, framework, cadence |
| `docs/EVAL_SPEC.md` | All eval suites, Ragas setup, budget, diagnosis tree, error log |
| `docs/plan-page.html`, `docs/timeline-page.html` | Sources of the two PDFs (keep in sync) |
| `Psy-Chef_Team_Brief.pdf`, `Psy-Chef_Timeline.pdf` | The PDFs to share |
| `project_assignment.md` | The brief, transcribed |
| `GENAI_LOG.md` | Every AI-assisted step |
| `CLAUDE.md` | Rules for Claude Code sessions |
| `project-plan-summary.md` | Plan v0 (reference only) |
| `NLP_AgenticAI_Challenge_2026_2027.pdf` | The original brief |
