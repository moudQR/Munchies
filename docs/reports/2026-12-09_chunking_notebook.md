# Notebook 02_chunking and the final retrieval runs, Wed 9 Dec

Mohammed (with Claude Code). `notebooks/02_chunking.ipynb` ran top to bottom on a fresh kernel; ruff clean on the notebook.

## What was run
| Run folder | What |
|---|---|
| `20261209_1011_e1_chunking_32r` | E1: all six strategies, `top_k` 5, 32 recipes |
| `20261209_1011_e2_c2_top3_32r`, `..._1012_e2_c2_top5_32r`, `..._1012_e2_c2_top8_32r` | E2: C2 with k 3 / 5 / 8, 32 recipes |
| `20261208_1630_e1_chunking_15q` (8 Dec) | E1 on 20 recipes, same 15 queries: the "before" for the corpus change |

The only change between the 8 Dec and 9 Dec E1 runs is the corpus (20 → 32 recipes). The E1 scorer change (tag names) only affects the multi-section column, and the notebook says so.

## Results (from the notebook's outputs)
- **C2 stays the default.**
  - Recipe hit@1 1.0 and section MRR 0.933: 13 of 15 queries have the right section first, and the other 2 have it second.
  - Both multi-section queries have every section in the top 5.
  - ~400 context tokens per question, the fewest of all strategies.
- **C1-512** has a perfect section MRR, but only because its chunks hold most of a recipe: 3.8× the tokens.
- **C4 and C3 got worse with more recipes**: C4 0.8 → 0.767 and lost a recipe once; C3 0.717 → 0.671. C2 was unchanged. Auto-merged C4 chunks fill the top 5 with other recipes.
- **E2 is at a ceiling.** k = 3/5/8 give identical ranks (worst section rank 2); k only changes the tokens: 257 / 400 / 629.

## Decisions
> **Keep `retrieval.chunking: c2`.** Same quality as the best, at the lowest cost, and stable as the corpus grows.

> **`top_k` stays 5 until the Ragas run.** Retrieval alone says k = 3 loses nothing, but 15 queries with 2 multi-section ones can't show that a harder question doesn't need 5. The answer-level check is Azaam's runner on the frozen `eval-v1`.

> **Notebook built and run with `jupyter_client`** (already installed via `ipykernel`) rather than adding `nbconvert` to the pinned requirements on freeze day.

## What went wrong and was fixed
- The first story draft said "about 255" tokens at k = 3 (the output says 256.7) and named only C4 as getting worse (C3 did too). Both corrected against the outputs before committing.

## Open items
- **Willem**: his 5 main queries; then freeze `eval-v1` (Azaam) and rerun this notebook on the frozen set.
- **Azaam**: Ragas on k = 3 vs 5 for the final `top_k`.
- **Mohammed**: E6 / E8 are Tier 3 and proposed as cut (little room to gain with ranks this close to the ceiling).
