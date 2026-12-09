# Small fixes before the E1/E2 rerun, Wed 9 Dec

Mohammed (with Claude Code). `ruff` clean, `pytest -q` all pass (2 new tests in `tests/test_retrieve_filters.py`), `eval/suites.py` 0 errors.

Closes `docs/reports/2026-12-06_status.md` §9 #6 and #7, and Aarya's optional ask #4 (`title`).

| Fix | Before | Now | Why it matters |
|---|---|---|---|
| Allergen filter keys on the configured prefix | `retrieve.build_filters` filtered only collections named `recipes_*`, while ingest names them `retrieval.collection_prefix` + strategy | the filter uses the same prefix as ingest (optional 5th argument; Aarya's 4-argument calls still work) | with another prefix (e.g. a test or Mr. Yang setup) the allergen filter would have switched off **without any error**, which breaks the "fail loudly" rule |
| E1 tag and section names | E1 knew only `fragmentation` and `tips`; `TEMPLATE.md` and `suites.py` say `multi_chunk` and `notes` | E1 uses the template names and still reads the old ones; the column is now `multi_chunk_all_sections`; `compare_runs.py` reads old run folders too | Aarya's `q_aa04` (`multi_chunk`) was silently left out of the multi-section metric, so it counted 1 multi-section query instead of 2 |
| Mohammed's query file | tagged `fragmentation` / section `tips` | `multi_chunk` / `notes` (logged in `eval/CHANGELOG.md`) | `suites.py` rejected the old names; question, reference and gold recipe unchanged, before `eval-v1` |
| `title` in `retrieve()` results | only `recipe_id` | `title` too (already in each chunk's metadata) | Jules and the app can name the dish without loading the JSON |

**Decision:** E1 accepts both vocabularies instead of failing on the old one, because old run folders and any teammate's local query file may still use them; the template names are the ones written from now on.
