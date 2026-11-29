# Curation log

What each curator picked, dropped or changed, and why (DATA_SPEC §3 rule 6). Notebook `01_corpus_check` summarises it.

## Ids
Proposed blocks so nobody collides: Mohammed r001–r010 (keeps the stoofvlees example as r001), Aarya r011–r020, Azaam r021–r030, Willem r031–r040.

## Aarya, r011–r020 (2026-11-29)
All ten come from the **TheMealDB API** (test key "1", allowed "for educational use"; their terms allow copying and changing API content as long as the official endpoints are used, not the website). Steps were retyped in our own words with Claude Code. TheMealDB has **no servings and no times**, so both are the curator's estimates and need checking against the original source in each file's `source.note`.

| Recipe | Decision | Why |
|---|---|---|
| r011, r012 | cuisine British, not TheMealDB's "United States" | both are BBC Good Food recipes; r011 is the thin British pancake |
| r011 + r012 | kept as a **near-duplicate pair** | same dish, one key difference: r012 has no flour and no milk (gluten-free, dairy-free) |
| r011, r018 | left out the source's freezing times | storage advice comes only from Lassiter's verified facts |
| r014 | vegetarian but **not vegan** | the ghee; TheMealDB also tags it "Cake" |
| r017 | **vegetarian = false** although TheMealDB files it under Vegetarian | chicken stock |
| r017 | added the egg | it's in the source's steps but missing from its ingredient list |
| r018 | feta added at serving | in the source's ingredients but not its steps |
| r019 | no oven temperature | the source doesn't give one: the checker should look at the original page |
| r020 | TheMealDB tags it "Alcoholic" | ignored: almond extract only |
| Spanish tortilla (52872) | **dropped** | swapped for a vegan recipe (r019): egg dishes were already covered, vegan wasn't |
| Vegan chocolate cake (52794) | **dropped** | method too thin: no pan size, one-line steps |
| Lamb tagine (52843) | **dropped** | the quotas didn't need it; the Bakewell tart adds baking and a long recipe |
| Three Cookpad shakshuka variants | **dropped** | picked the BBC Good Food version |

**Quotas from these ten**: 7 cuisines, 8 vegetarian, 2 vegan, 8 gluten-free, 2 baking (r015, r020), 3 quick ≤ 20 min, 3 long ≥ 90 min, 4 with US units (+ °F in r020), 1 near-duplicate pair, 10 using seed-pantry staples. Allergens covered: gluten, eggs, milk, peanuts, tree nuts, mustard, sesame, sulphites.

**For Mohammed (`validate.py`)**: `to_taste` items have `qty: null` (DATA_SPEC says `qty` is a number); is null fine for `to_taste` only?

**For Willem (`allergens.csv`, Lassiter's scan)**, cases these recipes contain:
- "peanut butter" is peanuts, **not milk**, though "butter" alone is milk (also: almond butter, cocoa butter). Multi-word terms must win over single words.
- wine vinegar and white wine → sulphites; mustard seeds → mustard; ghee and feta → milk; pecans and ground or flaked almonds → tree nuts; sesame oil → sesame.
- Serving suggestions inside steps mention naan (r014) and crusty bread (r018): both gluten, though the recipes themselves are gluten-free.
- Shop-bought stock (r016, r017, r019) often contains celery; the recipes don't say. Decide whether stock maps to celery.

**Aliases these recipes exercise** (for `aliases.csv`): aubergine/eggplant, courgette/zucchini (r013, r019), cilantro (r014) vs coriander (r018), cornstarch/cornflour (r017), spring onions/scallions (r017), plain flour/all-purpose flour (r011, r020), caster sugar/superfine sugar (r018, r020).
