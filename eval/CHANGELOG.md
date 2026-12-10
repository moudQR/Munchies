# Eval set changelog

The suites are frozen at git tag `eval-v1`. After that, a query changes only to fix a mistake, and every change is listed here with its reason; old runs are re-scored.

| Date | File | Query id | Change | Reason | Who |
|---|---|---|---|---|---|
| 2026-12-09 | `eval/contrib/mohammed_queries.jsonl` | the multi-section query and the tips query | tag `fragmentation` → `multi_chunk`, section `tips` → `notes` | names from `eval/TEMPLATE.md`, so `eval/suites.py` validates them; question, reference and gold recipe unchanged; before `eval-v1` | Mohammed |
| 2026-12-10 | `eval/contrib/mohammed_hard_queries.jsonl` | q_mh01-q_mh15 (new file) | 15 retrieval questions that describe the dish without its title (paraphrase, other names, cuisine hints) | the old 15 questions all name the dish, so every strategy scored recipe_hit@1 = 1.0 and E1/E6 could not tell them apart; answers copied from the recipe files; before `eval-v1` | Mohammed |
