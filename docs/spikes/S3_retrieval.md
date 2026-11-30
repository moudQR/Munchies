# Spike S3: LlamaIndex + Chroma on 3 recipes

Mohammed (with Claude Code), 2026-11-30. Script: `docs/spikes/s3_retrieval.py`; every number below is in `docs/spikes/s3_results.json`.

**Setup**: Aarya's r011 (thin pancakes), r012 (banana pancakes, the near-duplicate) and r015 (peanut butter cookies), read from her branch without merging. `llama-index-core` 0.14.26, `chromadb` 1.5.9, embedder `BAAI/bge-small-en-v1.5` on CPU, cosine distance, top-k 5. Code: `src/psychef/ingest.py` (metadata, C2 and C1 chunkers, `build_index`, `open_index`, `profile_filters`). The five questions are spike-only, not eval data.

## Results

| # | Check | Result | Decision |
|---|---|---|---|
| 1 | Embedder load | 12.4 s (first run includes the download) | Load it once at app start |
| 2 | C2 section-aware | 13 nodes, 23–113 embedder tokens (mean 62); build 2.0 s | Every node starts with "Title: section", so a chunk retrieved alone still names its recipe |
| 3 | C1 256 | 4 nodes, 77–238 tokens (mean 188); build 0.45 s | Each recipe is 1–2 chunks at this size: C1-128 is where fragmentation will show (E1) |
| 4 | Retrieval | **C2: 4/5 hit@1 on recipe *and* section, 5/5 hit@3**. C1: 4/5 hit@1 on the recipe only | C2 gives the exact section ~3× smaller: fewer context tokens for the same hit |
| 5 | The miss (both) | "pancakes **without** flour that are gluten-free" → r011, which *has* flour, ranks first; r012 is 3rd | **Embeddings don't understand negation.** Diet wishes must become metadata filters (`diet_gluten_free == 1`) from the routing JSON, not words in the query |
| 6 | Scores | all top scores between 0.76 and 0.85 | Little spread: a fixed `min_score` will be hard to set; decide from the E1 baseline |
| 7 | Allergen filters | peanuts → r015 gone; milk → r011 gone; eggs → **nothing** (all three have eggs); gluten-free → r012, r015 | The filters work in Chroma; an empty result must be handled (Jules says nothing fits the profile) |
| 8 | Persistence | reopened collection → same top 3 | `storage/chroma` survives restarts |

## Bugs this spike found (fixed)
1. **LlamaIndex's `MetadataFilter` refuses `bool` values** (pydantic: value must be int, float, str or a list). DATA_SPEC §2/§6 said `allergen_peanuts: true`. If the index stored booleans and the filter compared with `0`, the types could differ and the **allergen filter could silently match nothing**. All `diet_*` and `allergen_*` flags are now ints 0/1, in the index and in the filters (`test_profile_filters_*`). DATA_SPEC §6 needs the same edit (Mohammed's file).

## Not covered yet
- Allergens came from the curator's tag only: `data/allergens.csv` (Willem) doesn't exist yet. `recipe_metadata` already takes the union of tag and recompute once it does.
- C3 (semantic), C4 (hierarchical + auto-merging), knowledge-pack collections, `python -m psychef.ingest` CLI: Tier 1, Tue 1 Dec.
- bge's query instruction ("Represent this sentence for searching relevant passages: ") was not used; try it in E1/E8.
