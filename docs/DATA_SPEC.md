# Data & chunking spec (rubric: 25%)

Owner: **Mohammed** (R1 Data, knowledge & MCP). Everyone curates 10 recipes and checks 10 of someone else's. This file covers the recipe corpus and the data tables; the specialists' knowledge packs are in `KNOWLEDGE_SPEC.md`.

---

## 1. Corpus: 40 recipes

The brief asks for 30–50 diverse recipes with ingredients, instructions, cooking time and dietary tags. We take **40**: enough variety for the eval set, few enough that every recipe is checked by hand.

**Sources** (record the source in every file):
- **TheMealDB** API: has ingredients with measures, steps, category, cuisine. It has **no cooking time and few diet tags**, so we add those by hand. Check their terms for student use before pulling.
- **Our own recipes** (family or Belgian classics, e.g. stoofvlees, waterzooi, speculoos): written out by us in metric.
- No scraping of recipe sites whose terms forbid it. No paywalled content.

**Diversity quotas** (the validation script checks them):

| Quota | Minimum |
|---|---|
| Cuisines | ≥ 6 different |
| Vegetarian | ≥ 10 |
| Vegan | ≥ 6 |
| Gluten-free | ≥ 6 |
| Baking / pastry (grams and oven temperatures matter) | ≥ 5 |
| Quick (total ≤ 20 min) | ≥ 8 |
| Long (total ≥ 90 min) | ≥ 5 |
| **US units** (cups, tbsp, oz, °F) kept as in the source | ≥ 10 (so conversion questions are real) |
| **Near-duplicate pairs** (e.g. two pancakes, two curries, two lasagnes) | 3 pairs (they stress retrieval) |
| Recipes using the seed pantry's common items (eggs, onion, rice, pasta, tomatoes...) | ≥ 15 |

---

## 2. Recipe schema (one JSON file per recipe: `data/recipes/r001.json`)

```json
{
  "id": "r001",
  "title": "Flemish beef stew (stoofvlees)",
  "source": {"type": "team", "url": null, "note": "Mohammed's family recipe"},
  "curated_by": "Mohammed",
  "checked_by": "Willem",
  "cuisine": "Belgian",
  "course": "main",
  "servings": 4,
  "time": {"prep_min": 20, "cook_min": 180, "total_min": 200},
  "diet": {"vegetarian": false, "vegan": false, "gluten_free": false, "dairy_free": false, "nut_free": true},
  "allergens": ["gluten", "milk"],
  "ingredients": [
    {"qty": 1, "unit": "kg", "item": "beef chuck", "prep": "in 4 cm cubes"},
    {"qty": 2, "unit": "tbsp", "item": "butter", "prep": null},
    {"qty": 330, "unit": "ml", "item": "brown beer", "prep": null}
  ],
  "steps": ["Brown the beef in batches in the butter.", "..."],
  "equipment": ["dutch oven"],
  "tips": ["Tastes better the next day."],
  "substitutions": [{"for": "brown beer", "use": "beef stock + 1 tsp vinegar", "why": "keeps the acidity without alcohol"}]
}
```

**Field rules**
- `allergens` uses these 14 keys (EU-14, SAFETY_SPEC §3.1): `gluten, crustaceans, eggs, fish, peanuts, soybeans, milk, tree_nuts, celery, mustard, sesame, sulphites, lupin, molluscs`. The curator fills it in, and `validate.py` recomputes it from the ingredients with `data/allergens.csv`; any mismatch is an error to fix by hand. The index stores one 0/1 flag per allergen (`allergen_peanuts: 1`; ints, not booleans, because LlamaIndex filters refuse bools, spike S3) so the retriever can filter on the user's profile.
- `diet` is one boolean per tag. Chroma metadata filters work best on flat scalar values, so tags become `diet_vegan: 1` and so on (ints, see spike S3), not lists.
- `unit` vocabulary: `g, kg, ml, l, tsp, tbsp, cup, oz, lb, fl_oz, piece, clove, pinch, can, bunch, to_taste`. Keep the unit the source used.
- `qty` is a number (fractions as decimals: 0.5, 0.25). Ranges become the lower value + a note in `prep`.
- Temperatures stay inside `steps` as written in the source (°F or °C).
- One ingredient per entry; quantity, unit and item in separate fields.

---

## 3. Curation rules (how we keep data quality defensible)

1. Retype, don't copy-paste formatting junk (no "Advertisement", no HTML entities).
2. Every recipe is **checked by a second teammate** (`checked_by`): quantities match the source, steps complete, time sensible, diet tags correct.
3. **Diet tags are verified**, not copied. The validation script flags conflicts, for example `vegan: true` together with butter, egg, honey, milk, cheese, gelatine or fish sauce, and `gluten_free: true` together with flour, pasta, bread, soy sauce or beer.
4. Steps are short and imperative, one action each where possible.
5. Write the near-duplicate pairs deliberately different in one key fact (time, diet, main ingredient). That gives the eval set its hardest retrieval questions.
6. Log what you dropped and why in the corpus notebook (e.g. "TheMealDB #52772: no quantities, dropped").

**Validation script** (`src/psychef/validate.py`, run in notebook `01_corpus_check.ipynb`): schema check, unit vocabulary, the diet-tag conflict rules, the quotas from §1, duplicate titles, empty fields. The corpus notebook shows the counts per quota.

---

## 4. Other data files (all small, all in git)

| File | Columns | Used by | Owner |
|---|---|---|---|
| `data/pantry.json` | `item, qty, unit, place (fridge/freezer/cupboard), expires_in_days` (~25 items; days, not dates, so every eval run sees the same pantry; the server turns them into dates in `storage/pantry_state.json` at reset) | `pantry` MCP server | R4 |
| `data/densities.csv` | `ingredient, g_per_cup, source` (~30 rows: flour, sugar, butter, rice, oats...) | `convert` (volume ↔ mass) | R4 |
| `data/substitutions.csv` | `ingredient, substitute, ratio, diet_ok, allergens, why, source` (~50 rows, incl. egg, milk, gluten and nut replacements) | `substitute` | R4 |
| `data/allergens.csv` | `allergen (EU 14), term, language, note` | recipe allergen check, retriever filter, Lassiter's output scan | R2 |
| `data/nutrition_fdc.csv` | `ingredient, fdc_id, kcal, protein_g, fat_g, carbs_g, fibre_g, salt_g` per 100 g (~200 common foods, USDA FoodData Central, CC0) | `nutrition_lookup`, `recipe_nutrition` | R3 |
| `data/aliases.csv` | `term, alias` (aubergine/eggplant, courgette/zucchini, coriander/cilantro, plain flour/all-purpose flour, bicarbonate of soda/baking soda, icing sugar/powdered sugar, double cream/heavy cream) | Shawn's catchphrase trigger; **candidate fix** if the error log shows vocabulary mismatch | R1 |
| `data/safety_rules.csv` | `id, applies_to (input/answer/evidence), pattern, text, source` | Lassiter's triggers | R2 |
| `data/knowledge/<specialist>.jsonl` | knowledge entries (KNOWLEDGE_SPEC §2) | one Chroma collection per specialist | pack owners |

Densities, nutrition values and safety texts need a real source per row (USDA FoodData Central, FAVV-AFSCA, EFSA, USDA FSIS, or a published baking weight chart).

---

## 5. Chunking strategies (experiment E1)

All strategies index the same 40 recipes and attach the same metadata to every node: `recipe_id, title, section, cuisine, total_min, diet_*`.

| Id | Strategy (LlamaIndex) | What it tests |
|---|---|---|
| C1-128 / C1-256 / C1-512 | `SentenceSplitter` on the full recipe text, overlap 20 | The granularity curve: small chunks are precise but fragment lists; big chunks are complete but noisy and cost tokens |
| C2 | **Section-aware**: one node for the overview (title, cuisine, time, diet, servings), one for ingredients, one or more for steps (≈ 5 steps each), one for tips + substitutions. Each node starts with a short header line ("Stoofvlees: ingredients") | The brief's "separate ingredients from instructions"; the header stops orphan chunks that don't say which recipe they belong to |
| C3 | `SemanticSplitterNodeParser` (breakpoints where embedding similarity drops) | Does meaning-based splitting find section borders without us hard-coding them? |
| C4 | `HierarchicalNodeParser` (e.g. 512 / 256 / 128) + `AutoMergingRetriever` | Retrieve small, return big: precise matching with whole-section context |

**Boundary handling and semantic fragmentation (the defense questions):**
- *Boundary*: where a chunk ends. C1 can cut an ingredient list in half, so "how much butter?" may retrieve the half without butter. C2 never cuts inside a section.
- *Fragmentation*: one fact spread over chunks (quantity in the ingredients chunk, the step that uses it in a steps chunk). We count how many eval queries need 2+ chunks and check whether top-k contains all of them.
- *Orphans*: a chunk without the recipe name ("Add the remaining 200 g") is useless when retrieved alone; C2's header line and the metadata fix that.

**Measurements per strategy** (free, no LLM):
- **hit@1, hit@3, hit@5** on the gold `recipe_id` and the gold `section`
- **MRR** (mean reciprocal rank of the first correct chunk)
- **context tokens per query** (top-k chunk lengths): the token-economy side
- number of nodes, index build time

Then **Ragas Context Precision / Recall on the best two**. E2 then varies top-k (3/5/8) on the winner. E8 (optional) swaps the embedder.

Report: `notebooks/02_chunking.ipynb` (table + a granularity plot: chunk size vs hit@3 and vs context tokens).

---

## 6. Vector store

- **Chroma**, persistent client in `storage/chroma/` (gitignored), one collection per chunking strategy (`recipes_c2`, ...), so switching strategy in the UI is a config change. Plus one collection per knowledge pack (`kb_baking`, `kb_henry`, `kb_lab`, `kb_nutrition`, `kb_safety`), one entry per node.
- Embeddings: `BAAI/bge-small-en-v1.5` (384-d, CPU). Same embedder for documents and queries.
- Rebuild from scratch with one command (`python -m psychef.ingest --strategy c2`). The index is never edited by hand.
- Diet filters from the routing output become LlamaIndex `MetadataFilters` (`diet_vegan == 1`), and **every profile allergen becomes an exclusion filter** (`allergen_peanuts == 0`) on every recipe query (SAFETY_SPEC §3.4 #2).
