# Allergen data: what went wrong and what was fixed

Mohammed (with Claude Code), 2026-12-04. Branch `mohammed/recipe-validator`, for review by Willem (owner of `data/allergens.csv` and the profile DB).

## Summary
After PR #2, `data/allergens.csv` and the recipe pipeline no longer fitted together. Nothing crashed: the allergen check **silently found nothing**. Five problems, all found by running `python -m psychef.validate data/recipes --allergens data/allergens.csv` on Aarya's 10 recipes.

| # | Problem | Whose | Risk | Status |
|---|---|---|---|---|
| 1 | Wrong file format | Willem | allergen recompute found nothing | **Fixed** (proposal, needs Willem's OK) |
| 2 | Validator loaded a wrong file as zero terms, without a word | Mohammed (AI-written code) | same as 1, and hid it | **Fixed** |
| 3 | Allergen keys `soya` / `nuts` instead of `soybeans` / `tree_nuts` | Willem | allergy filter on a key no recipe has | **Fixed** in the CSV and guarded in code; **profile DB still open** |
| 4 | Missing words (flour, cheese names, wine...) | Willem | gluten, milk and sulphites missed in real recipes | **Fixed** (proposal) |
| 5 | Two copies of the same list (`allergens.csv` + `allergen_detection_map.csv`) | Willem | the copies drift apart | **Open**: Willem decides |
| 6 | `soy cream` flagged as milk; 11 missing words | Mohammed (2nd pass) | dairy-free recipe hidden; gluten words missed | **Fixed** |
| ⚠️ | **Decision:** "may contain" notes for vinegar, baking powder, stock, dark chocolate, curry, garam masala (§6) | Mohammed | | **Done in data + code; display not wired; stock/chocolate upgrade open** |

## 1. Wrong file format
DATA_SPEC §5 and SAFETY_SPEC §3.3 define `allergen,term,language,note`, **one row per term**. The file had **one row per allergen** with all words in one cell (`id,name,eu_label,cereals,synonyms,notes`, synonyms joined with `|`). The long format is needed because:
- one term can carry two allergens (`soy sauce` → soybeans **and** gluten: two rows);
- safe look-alikes need their own row (`cocoa butter,none`), so the longest match can hide the shorter allergen word.

**Fix:** the file was converted to the spec format. Every one of Willem's words and notes is kept (rows 2–170); additions come after.

## 2. Silent load (our bug)
`load_allergen_terms` read each row with `row.get("term")`. With Willem's header that is `None`, so every row was skipped and the function returned an **empty list instead of an error**. All 10 recipes then reported "lists gluten/milk/eggs but no ingredient maps to it".
Why it matters: Lassiter's final scan relies on the same kind of list. An empty list passes every answer, including a peanut recipe for a peanut allergy. Safety code must **fail loudly**.

**Fix:** a missing `allergen` or `term` column now raises `ValueError` (`test_wrong_csv_header_is_refused`). Logged in `GENAI_LOG.md` as a caught AI mistake.

## 3. Key names
The recipes, the index and `recipe.py` (`EU14`) use `soybeans` and `tree_nuts`. The CSV and `notebooks/01_profile_db_and_allergens.ipynb` use `soya` and `nuts`. A profile with `nuts` makes the retriever filter on `allergen_nuts`, which no chunk has. Tested in Chroma 1.5.9:

| Filter | Almond cake (`allergen_tree_nuts: 1`) | Plain cake |
|---|---|---|
| `allergen_tree_nuts == 0` (correct key) | removed | returned |
| `allergen_nuts == 0` (wrong key) | removed | **removed**: every recipe disappears |
| `allergen_nuts != 1` (wrong key, other operator) | **returned to a nut-allergic user** | returned |

With our `== 0` the wrong key "only" breaks the app. One operator change away, it becomes dangerous.

**Fix:** the CSV uses the EU-14 keys, and `profile_filters` now **refuses any unknown allergen or diet key** (`test_profile_filters_refuse_unknown_keys`).
**Still open (Willem):** store `soybeans` / `tree_nuts` in `storage/profiles.db` and in notebook 01. Until then the retriever raises an error for those two allergies instead of filtering wrongly.

## 4. Missing words
Found on Aarya's recipes with the converted file:

| Recipe | Ingredient | Missed |
|---|---|---|
| r011, r020 | plain flour | gluten |
| r018 | feta | milk |
| r013 | red wine vinegar | sulphites |
| r019 | white wine | sulphites |
| r015 | peanut butter | flagged as milk ("butter") |

**Added:** flour, bread, breadcrumbs, panko, pasta, spaghetti, noodle, pastry, filo, pitta, naan, beer, malt, soy sauce (+ soybeans), egg noodle, mayo, aioli, custard; cheese names (feta, parmesan, mozzarella, cheddar, ricotta, mascarpone, halloumi, paneer...), yogurt, crème fraîche, kefir; generic `nuts`, marzipan, praline, frangipane, gianduja, nutella, pesto, almond milk/butter/flour; peanut butter; hummus; wine, balsamic vinegar, sherry, cider, dried apricot; common fish (salmon, tuna, cod...); shellfish (both crustaceans and molluscs); a few Dutch and French words (pinda, sesam, boter, moules, beurre...).
**Look-alikes (`none`):** cocoa butter, butter beans, coconut milk/cream, rice milk, cream of tartar, rice/corn/chickpea/gram/buckwheat/coconut/potato/tapioca/gluten-free flour, rice noodle, nutmeg.

**Willem, please check:** `flour` defaults to gluten unless a look-alike row says otherwise (safe direction); `pesto` → tree nuts + milk; `oat milk` → gluten (your note counts oats as gluten); `wine` covers wine vinegar.

## 5. Two copies of the list
`data/allergen_detection_map.csv` repeats the same words as JSON lists, for Lassiter's scan (notebook 05). Two copies will drift apart: a word added to one is missing from the other. Proposal: Lassiter's scan reads `data/allergens.csv` through `load_allergen_terms` + `match_terms` (`src/psychef/validate.py`), and the map is deleted. Not changed here: Willem's call.

## 6. Second pass (2026-12-06): gaps, one bug, and "may contain" notes
- **Bug:** `soy cream` was flagged soybeans **and milk** (`cream` matched on its own). A milk-allergic user would lose a dairy-free recipe. Fixed with rows for `soy cream`, `soya cream`, `oat cream`.
- **Added:** gnocchi, crackers, croutons, tortilla (+ `corn tortilla` as look-alike), pita, shortcrust, `pastries` (irregular plural: s/es never makes "pastries"), raisins and sultanas → sulphites (like dried apricots).

> ### ⚠️ Decision: two levels of allergen information
> | Level | File | What it does | Examples |
> |---|---|---|---|
> | **Contains** (hard) | `data/allergens.csv` | Sets `allergen_*` = 1, the recipe is **filtered out** for that allergy | butter, flour, malt vinegar, peanut butter |
> | **May contain** (note) | `data/allergen_advisories.csv` | **Never filters**; adds a fixed "check the label" note shown to the user | vinegar, baking powder, stock, dark chocolate, curry powder/paste, garam masala |
>
> **Why:** these ingredients are usually safe, but some brands are not. Hard-flagging them would hide most recipes (stock alone is in 5 of 20) from anyone avoiding gluten or celery; saying nothing would hide a real risk. The note keeps the recipe and tells the user what to check.
>
> **Rules:** the note text is fixed in the CSV (never written by the LLM, PERSONAS §1); notes never weaken a hard flag (they are computed separately); look-alikes with an empty `may_contain` (`wine vinegar`, `cider vinegar`, ...) get no note.
>
> **Open:** stock (celery) and dark chocolate (milk) are notes for now. Mohammed recommends upgrading them to hard flags (fail closed); to decide with Willem. Upgrading means moving the row to `allergens.csv` and adding the allergen to the affected recipes' tags.

**Current notes:** r001, r017 chicken stock; r003, r016 beef stock; r019 vegetable stock (celery, gluten) · r003, r012 baking powder (gluten) · r008 vinegar (gluten) · r009 dark chocolate (milk, soybeans) · r014 garam masala (mustard).

**Who shows them:** `validate.recipe_advisories(recipe, terms, advisories)` returns `[{term, may_contain, message, items}]`. Willem (Lassiter / final gate) or Aarya (lead answer) appends the `message` under the answer when the user's profile includes one of `may_contain`. Not wired yet.

## Verification
- `python -m psychef.validate data/recipes --allergens data/allergens.csv`: **10 files, 0 with errors** (warnings: `checked_by` still empty).
- `pytest`: 70 passed. `tests/test_allergens_csv.py` pins every gap above plus the look-alikes, and checks that all 14 allergens have terms.
- Willem's original file is in git history (`90da6ae:data/allergens.csv`).

## Lessons
1. Agree on a file format **in writing before** two people build on it. The spec had it, but the spec wasn't read at the hand-over.
2. Safety code fails loudly on bad input: a wrong header, an unknown key and an empty list are all errors.
3. Run the validator on every data change, before merging.
