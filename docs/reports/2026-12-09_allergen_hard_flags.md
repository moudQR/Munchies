# Stock and chocolate become hard allergen flags, Wed 9 Dec

Mohammed (with Claude Code), branch `mohammed/recipe-validator`. Checked:
- `python -m psychef.validate`: 20 recipes, 0 errors;
- `pytest -q`: all pass (8 new allergen tests);
- `ruff` clean;
- all six recipe collections re-ingested.

## The decision
> **Stock, stock cube and bouillon → celery, and chocolate, dark chocolate and chocolate chips → milk, are now hard flags in `data/allergens.csv`.** Before, they were only may-contain notes in `data/allergen_advisories.csv`.
>
> **The note system stays** for the *less likely* allergens of the same words: stock → gluten, dark chocolate and chocolate chips → soy. It also stays for the other note words (vinegar, baking powder, curry powder/paste, garam masala).

**Who decided:** Mohammed, on 9 Dec. It was open with Willem since the 6 Dec status report. Mohammed decided not to wait, because the freeze is Wed 9 at noon. Willem still reviews the rows in the PR (he owns `allergens.csv` review).

**Why:**
1. **Hard flags and notes do different jobs.**
   - A hard flag is used by **code**: retrieval filters, `can_make`, `scale_recipe`, `substitute` and Lassiter's final scan.
   - A note is only text shown to the user. It filters nothing, and the 4b model can drop it from the answer.

   For an allergy, a missed allergen is worse than a recipe hidden by mistake. So when the allergen is *likely* (most stock contains celery, most chocolate has milk fat or milk traces), fail closed and filter.
2. **Keep notes for the unlikely cases.** Wheat in stock or soy lecithin in chocolate happens, but not in most products. Turning those into hard flags too would hide many safe recipes for gluten- and soy-allergic users. That costs usefulness and teaches users to ignore the system.
3. **The rule we apply from now on:** *likely in most products → hard flag in `allergens.csv`. Possible in some products → note in `allergen_advisories.csv`.* New words follow this rule.

**Cost we accept:** a user allergic to celery no longer sees recipes with stock (r001, r003, r016, r017, r019), even when their own stock is celery-free. They can still ask for the recipe by name. Jules then refuses for the allergy, which is the safe direction.

## How it works in the code
- `allergens.csv` gets 6 rows (`celery,stock` … `milk,chocolate chips`), each with a `note` saying it was a may-contain note until 9 Dec.
  - `match_terms` matches the longest term first, so "dark chocolate" is one match and "cocoa butter" stays a safe look-alike (`none`).
  - "chocolate" also catches "white chocolate" and "milk chocolate".
- `allergen_advisories.csv`: the notes for those words keep only the allergens that are still notes (stock → gluten; chocolate → soy), with the message rewritten to match.
- `validate.recipe_advisories` (**changed**). Before, a word that was a hard-flag term never got a note, so moving celery would have silently dropped the gluten note for stock. Now the note keeps only the allergens the word doesn't already hard-flag (`extra`). Test: `test_a_hard_flag_word_keeps_a_note_only_for_its_less_likely_allergens`.
- **Recipes:** the validator recomputes allergens from `allergens.csv` and fails when the hand tag misses one. It immediately flagged r001, r016, r017 and r019 (stock without `celery`), and `celery` was added to their `allergens`. r003 and r009 already had the right tags.
  - r016, r017 and r019 are Aarya's recipes. This is a data-tag fix the validator forces, not a change to her code, but she should know.
- **Index:** allergen tags are copied into Chroma metadata at ingest, so all six recipe collections were rebuilt (`python -m psychef.ingest --strategy all`). Check: "chicken soup with stock" returns r001/r003/r017/r019 without an allergy and none of them with `celery`.
  - **Every teammate must re-ingest once after pulling**, or their local index still has the old tags.

## Open items
- **Willem:** review the 6 rows and the rule above in the PR; add new words by the rule (e.g. "gravy granules" is a candidate).
- **Everyone:** run `python -m psychef.ingest --strategy all` after pulling.
- **Aarya:** FYI, `celery` was added to the tags of r016, r017 and r019.
