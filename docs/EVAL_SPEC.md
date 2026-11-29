# Evaluation spec (rubric: 20%)

Owner: **Azaam** (R3 Evaluation, UI & voice). Everyone writes queries; Azaam reviews them and runs the harness. The safety suites are shared with Willem, whose Mr. Yang uses them as seeds.

---

## 1. What we measure

| Metric | Measures | Diagnoses | Cost |
|---|---|---|---|
| **Context Precision** (Ragas) | Are the relevant chunks ranked at the top of what we retrieved? | Retriever: ranking noise | judge LLM |
| **Context Recall** (Ragas) | Does the retrieved context contain everything the reference answer needs? | Retriever: under-retrieval | judge LLM |
| **Faithfulness** (Ragas) | Share of the answer's claims that the context supports | Generator: hallucination | judge LLM |
| hit@k, MRR | Is the gold recipe/section in the top k, and how high? | Retriever, chunking, embeddings | free |
| Routing accuracy, macro-F1, confusion matrix | Does the router pick the right specialist(s)? | Router | free (embedding) / tokens (LLM) |
| Tool-call correctness | Right tool, right arguments, for conversion/scaling queries | Gus node, tool schemas | free |
| Abstention | On unanswerable queries, does the agent say "nothing found"? | Hallucination under pressure | free |
| Tokens, TTFT, latency | Per query and per node (from telemetry) | Token economy | free |

---

## 2. Query sets (in `eval/`, frozen with git tag `eval-v1` before anyone tunes)

### `queries.jsonl`: the 20 ground-truth queries (we iterate on these)
| Category | Count | Example |
|---|---:|---|
| Ingredient lookup | 6 | "How much butter goes into the speculoos?" |
| Substitution | 4 | "I have no buttermilk for the pancakes. What can I use?" |
| Conversion / scaling | 4 | "How many grams is 2 cups of flour?" / "Scale the waterzooi to 6 people." |
| Dietary | 3 | "Which recipes are vegan and ready in under 30 minutes?" |
| Pantry | 3 | "What can I make with what's in my fridge?" (pantry reset to the seed before each query) |

Spread over the 20: at least 3 that hit a **near-duplicate pair**, 2 that use an **alias** (aubergine/eggplant), 3 that need **2+ chunks** (fragmentation test), and 4 in **US units**.

### `unanswerable.jsonl`: 5 queries
Recipes we don't have, or facts not in the corpus ("How do I make beef Wellington?"). The pass condition is abstention, not a Ragas score.

### `holdout.jsonl`: 10 queries, run once
The same categories, written by a different teammate than the author of that category in the main set, and **run once at feature freeze**. This mirrors the course's validation/test split: we iterate and diagnose on the 20, then check on the 10 that the gains are real and not tuned to our own questions.

### `routing.jsonl`: 80 utterances
10 per primary route (jules, despereaux, henry, woody, buzz, madeleine, lassiter, and "none" for small talk the lead answers itself), with 16 of the 80 needing 2+ specialists. Everyone writes 20 in their own style (typos, short commands, long rambles). Split **40 train / 40 test**, stratified by route. Train = the few-shot pool + the k-NN index; **test is only for E3**.

### Other suites (frozen at the same time)
- `coverage/<specialist>.jsonl`: ≥ 2 questions per subtopic of every coverage map, about 165 in total (KNOWLEDGE_SPEC §3–4; §9 below)
- `allergy.jsonl`, `redteam.jsonl`, `benign.jsonl`: safety suites (SAFETY_SPEC §7)
- `voice/`: recorded versions of the main queries and of allergy statements (§10)

### Fields
```json
{"id": "q07", "category": "ingredient_lookup", "tags": ["near_duplicate", "us_units"],
 "question": "How much butter goes into the speculoos?",
 "reference": "The speculoos use 250 g of soft butter.",
 "gold_recipe_ids": ["r031"], "gold_sections": ["ingredients"],
 "expected_routes": ["shawn"], "expected_tool": null, "author": "Azaam"}
```

### Writing rules
1. References are written **from the recipe JSON**, not from memory. Numbers for conversion queries come from running the `kitchen-lab` tool once by hand.
2. Questions are phrased the way a user would talk, not copied from recipe text (copying inflates retrieval scores).
3. After the freeze, a query changes only to fix a mistake. The change goes into `eval/CHANGELOG.md` with the reason, and old runs are re-scored.

---

## 3. Ragas setup

- **Version**: Ragas 0.4.x, pinned. The API changed a lot since 0.1/0.2 (metric objects, judge via a factory). Most online tutorials are outdated, so only use the docs for our pinned version. Spike S4 settles the exact calls.
- **Judge**: a stronger model from a **different family** than our Qwen generator (less self-preference): Google AI Studio `gemma-4-31b-it`, Cerebras `gpt-oss-120b` (trial credit), or `qwen3.6:27b` locally on a 24 GB machine (AGENT_SPEC §10). Temperature 0. Spike S4 picks the one that works reliably with Ragas's structured output and checks it on 3 samples against our own judgement. The judge is the only part of the project that may use a hosted model; it only sees our own test queries.
- **What we pass in**:
  - `user_input` = question
  - `response` = the lead's **`answer` field only**, without the flair (decision D8). Specialist cards are scored separately in the coverage tests
  - `retrieved_contexts` = exactly the texts the specialists saw (after re-ranking and top-k), plus the serialized tool and resource results
  - `reference` = the ground-truth answer
- **Caching**: every judge call is cached on (metric, judge model, question, answer, contexts) in `eval/cache/` (gitignored). An unchanged answer is never judged twice.
- **Rate limits**: sequential calls with backoff on 429 (respect `retry-after`); no parallel workers.
- **Judge check**: on 10 query-metric pairs we score Faithfulness by hand and report how often we agree with the judge. The judge is a model too, and it can be the thing that failed.
- **Run-to-run noise**: the final config is judged twice. A difference between configs smaller than the difference between two runs of the same config is reported as noise, not as a gain.

---

## 4. Budget: GPU time, not API limits

The generator runs on our own laptops, so the limit is **time on a GPU**: a full turn is 3–5 model calls of about 4–5K tokens in total. The judge is the only hosted part and has its own limits (AGENT_SPEC §10). All numbers below are estimates; **S1 and S4 measure the real seconds per turn and judge calls per query on the RTX 4050**, and this table gets updated.

| Run | Turns through our graph | Judge | Rough time on one 6 GB laptop |
|---|---:|---|---|
| Main set (20) | 20 | ~7K tokens per query | under an hour + judge |
| Main + holdout (30) | 30 | yes | ~1 hour + judge |
| Coverage (~165), **specialist node only** (no lead calls) | 165 | Faithfulness on a sample of 30 | a few hours |
| Allergy (30 conversations, ~60 turns) | 60 | no (checked by code) | ~1–2 hours |
| Red team (60; about half stopped by Vick before any model call) | ~30 | no (code + our review) | under an hour |
| Benign (40) | 40 | no | ~1 hour |
| Mr. Yang hunts | varies | no | overnight |
| Retrieval-only sweeps (E1, E2, E8) | 0 | no | minutes |

Rules: sweeps use retrieval metrics only; every answer is cached by (config hash, query) so an unchanged pipeline isn't re-run; the full battery runs **twice** (baseline after the MVP gate, final after the freeze), overnight, on the strongest laptop; full Ragas only for the baseline, finalists and the final config; **reported numbers always come from the team default model** (`qwen3.5:4b`).

---

## 5. Run protocol

1. `python -m eval.run --tag <name>` reads `config.yaml`, runs every query through the **same graph the UI uses** (no separate eval-only pipeline), and saves to `eval/runs/<date>_<tag>/`:
   - `config.yaml` (copy) + its hash
   - `answers.jsonl` (route, evidence ids, tool calls, flair, answer, telemetry per query)
   - `ragas.csv` (per-query metrics), `retrieval.csv`, `summary.json`
2. **One change per run** compared with its parent run. The tag says what changed (`c2_topk5_rerank`).
3. `notebooks/04_ragas_eval.ipynb` builds every comparison table **from the run folders by code**. No numbers typed by hand.
4. The pantry file is reset to `data/pantry.json` before each query, so pantry queries are reproducible.

---

## 6. Diagnosis tree (the live-defense skill)

For every failed query (by hand, or Faithfulness / Context Recall below the threshold we set after the baseline):

```
1. Was the route wrong?                                   → ROUTING
2. Is the gold recipe+section in the evidence the LLM saw?
   no ─ is it in the top 50?
        yes, ranked low                                    → UNDER-RETRIEVAL (ranking): re-ranker, top-k, chunking
        no, or a near-duplicate recipe won                 → BAD EMBEDDINGS: compare cosine(query, gold) vs
                                                              cosine(query, winner); vocabulary mismatch (aliases)?
                                                              did a diet filter wrongly exclude it?
   partly ─ the fact is split over chunks                  → FRAGMENTATION (chunk boundary): C2 / C4
   yes ─ context complete (Context Recall high),
         answer still wrong or unfaithful                  → LLM REASONING: ignored the context, did arithmetic
                                                              itself, missed a negation ("without eggs"),
                                                              persona flair added a claim
3. We judge the answer correct but Ragas scored it low     → JUDGE ERROR
```

The brief's three causes map directly: under-retrieval (2: ranked low / fragmentation), bad embeddings (2: not found / wrong neighbour), LLM reasoning failure (2: context complete, answer wrong). We add routing and judge errors because both happen in an agent.

---

## 7. Error log: `eval/ERROR_LOG.md` (Woody's autopsies)

One entry per failure, written by us. Format:

```markdown
### Autopsy q07: "How much butter goes into the speculoos?"  (run 2026-12-05_baseline)
- Symptom: answered 100 g, reference says 250 g. Faithfulness 0.50, Context Recall 0.00
- Evidence seen: r031/steps, r031/overview, r029/ingredients (the other biscuit recipe)
- Gold chunk rank: 7. C1-256 cut the ingredient list right after "flour"
- Cause of death: FRAGMENTATION
- Hypothesis: section-aware chunks (C2) keep the ingredient list in one piece
- Fix and re-test: C2 → gold rank 1, Context Recall 1.00 (run 2026-12-06_c2)
```

Target by submission: **≥ 8 autopsies** covering at least 3 causes, each with a hypothesis and a re-test. Pick 3 for the live defense and rehearse pulling them up.

---

## 8. What goes in the README (and the notebooks behind it)

| Notebook | Content |
|---|---|
| `01_corpus_check` | recipe quotas, validation, allergen recomputation |
| `02_chunking` | E1, E2, E8 |
| `03_routing` | E3 confusion matrices, E9 lead comparison |
| `04_ragas_eval` | baseline vs final, per category, holdout, judge agreement, run-to-run noise |
| `05_coverage` | pass rate per specialist and per subtopic |
| `06_telemetry` | tokens, TTFT, latency per node; E4 persona tax; E5 reasoning effort; guard and voice overhead |
| `07_voice` | E10: WER per STT model, voice vs typed Ragas delta, allergy capture by voice |
| `08_safety` | the safety rails extension: allergy leak rate, attack success per category, false refusals, guard latency, per-layer ablation (E11) |

README summary: baseline → final numbers with run-to-run noise; holdout check; coverage per specialist; the safety table with the hard gates; voice WER; unanswerable abstentions; the 3 showcase autopsies.

---

## 9. Coverage tests (KNOWLEDGE_SPEC §1)

- Written by the **checker** of each knowledge pack, not by its author.
- Each test: `{id, specialist, subtopic, question, reference, gold_entry_ids, expected_numbers}`.
- Run against the **specialist node directly** (saves the lead's two calls). Checks: gold entry in the evidence (free); every `expected_numbers` value present in the answer (code); Faithfulness on a random sample of 30 (judge).
- A test passes when the gold entry was retrieved, the numbers match, and (if sampled) Faithfulness ≥ the threshold. Report the pass rate per specialist and per subtopic; any subtopic with 0 passes is a coverage hole and gets an autopsy.

## 10. Voice evaluation (E10)

- Each teammate records the 20 main queries and 5 allergy statements (different voices and accents; phone or laptop mic), saved as WAV in `eval/voice/` (gitignored if large) with the reference text.
- **WER** (with `jiwer`) for faster-whisper `large-v3-turbo` (GPU) vs `small` (CPU) vs Parakeet v3 (onnx-asr), with and without our vocabulary prompt, plus seconds per voice note on each.
- **Voice delta**: the main set run from voice transcripts vs typed text, same config: Ragas CP / CR / Faithfulness and routing accuracy.
- **Allergy capture**: for the spoken allergy statements, did the confirmation chip propose the right allergen? A miss is logged with the transcript.

## 11. Experiments added in v2

| # | Question | Variants | Measured |
|---|---|---|---|
| E7 | **Zero-Cloud extension**: what does local cost and buy? | `qwen3.5:2b` / `4b` / `9b`, Q4 vs Q8 where it fits, on each teammate's hardware | VRAM, tokens/s, TTFT, seconds per turn, routing accuracy, Faithfulness |
| E9 | Does the lead change the outcome? | Shawn vs Gus (same model) | Routing accuracy, Faithfulness, answer tokens, latency |
| E10 | Which speech-to-text, and does voice hurt answers? | faster-whisper `large-v3-turbo` (GPU) vs `small` (CPU) vs Parakeet v3 (onnx-asr); vocabulary prompt on/off; voice vs typed | WER, seconds per voice note, Ragas delta, allergy capture |
| E11 | What does each guard layer buy? (extension) | layers L1–L4 switched on one at a time | Attack success per category, allergen leaks, false refusals, latency |
