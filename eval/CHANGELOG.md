# Eval set changelog

The suites are frozen at git tag `eval-v1`. After that, a query changes only to fix a mistake, and every change is listed here with its reason; old runs are re-scored.

| Date | File | Query id | Change | Reason | Who |
|---|---|---|---|---|---|
| 2026-12-09 | config.yaml (`eval.abstain_phrases`) | u_az01, u_az02 | Added "has no recipe" and "isn't in there" | Scorer fix, no query changed: both answers declined correctly but the phrase list missed the wording, so abstention read 3/5 instead of 5/5 | Azaam |
| 2026-12-09 | `eval/contrib/mohammed_queries.jsonl` | the multi-section query and the tips query | tag `fragmentation` → `multi_chunk`, section `tips` → `notes` | names from `eval/TEMPLATE.md`, so `eval/suites.py` validates them; question, reference and gold recipe unchanged; before `eval-v1` | Mohammed |
| 2026-12-10 | `eval/voice_allergy.jsonl` (new) | va_01–va_05 | New set: 5 spoken allergy statements for E10's allergy capture | EVAL_SPEC §10 asks for 5; none existed. Before `eval-v1` | Azaam |
| 2026-12-10 | `eval/coverage/woody_azaam.jsonl` (new) | cov_wo01–cov_wo14 | New set: 14 coverage tests for Woody's pack (Mohammed's), next to Aarya's 16 in `woody.jsonl` | EVAL_SPEC §9: the checker writes them; a second checker's set, different questions. Before `eval-v1` | Azaam |
| 2026-12-10 | `eval/contrib/mohammed_hard_queries.jsonl` | q_mh01-q_mh15 (new file) | 15 retrieval questions that describe the dish without its title (paraphrase, other names, cuisine hints) | the old 15 questions all name the dish, so every strategy scored recipe_hit@1 = 1.0 and E1/E6 could not tell them apart; answers copied from the recipe files; before `eval-v1` | Mohammed |
