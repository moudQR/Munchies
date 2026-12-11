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

## Mohammed, r001–r010 (2026-12-04)
All ten from the **TheMealDB API** (same terms as above); steps retyped in our own words with Claude Code; servings and times are the curator's estimates. Picked to fill the gaps Aarya's ten left: vegan (+4), baking (+3), US units (+6), long (+3), two near-duplicate pairs.

| Recipe | Decision | Why |
|---|---|---|
| r001 | **replaces the stoofvlees example** from DATA_SPEC | the example was a 2-step stub with no source; the hutsepot is a real Belgian recipe with a source. The stoofvlees stays as the test fixture |
| r001 + r002 | **near-duplicate pair** (Belgian sausage and mash) | r001: mustard and stock; r002: beer and milk |
| r004 + r005 | **near-duplicate pair** (bean/lentil chilli) | r004 slow and smoky with a cashew topping; r005 the quick shop-bought version, vegan |
| r001, r002 | `gluten_free: false` and allergens gluten + sulphites from the **sausages** | sausages usually contain rusk and sulphite preservative; check the label |
| r003, r004 | added **Worcestershire sauce** | in the source's steps but missing from its ingredient list |
| r004 | **vegetarian = false** | Worcestershire sauce contains anchovies, though the source files the dish as vegetarian |
| r003 | suet → gluten | shredded suet is coated in wheat flour |
| r005 | mixed grain pouch → gluten | ready pouches usually contain spelt or wheat |
| r006 | left out the source's fridge-storage advice | storage advice comes only from Lassiter's verified facts |
| r008 | left out the optional stock cube | often contains celery, and it isn't in the ingredient list |
| r009, r010 | cuisine American | American dishes, though the recipes are from BBC Good Food |
| r010 | total time 230 min | includes at least 3 hours of chilling |
| Vegan chocolate cake, chocolate avocado mousse | dropped | the mousse has honey (not vegan) |

**Quotas with all 20**: 10 cuisines, 14 vegetarian, 6 vegan, 9 gluten-free, 5 baking, **5 quick (need 8: Azaam and Willem, please add 3 quick ones)**, 6 long, 11 US units, 19 using pantry items, 3 near-duplicate pairs (r011/r012, r001/r002, r004/r005).

**Allergen words these recipes needed** (added to `data/allergens.csv`): sausage, suet, mixed grain, lasagne, biscuit, soya milk, vegan butter (look-alike), Worcestershire sauce → gluten as well as fish.

## Pantry seed: `data/pantry.json` (Aarya, 2026-11-29; checker: Azaam)
27 items, all metric: 9 fridge, 2 freezer, 16 cupboard. Includes the DATA_SPEC staples (eggs, onions, rice, pasta, tomatoes) and items carrying allergens (eggs; milk, butter and feta for milk; plain flour for gluten; peanut butter; sesame oil), so allergy filtering changes the results.

**Two field changes vs DATA_SPEC §4 (`item, qty, unit, expires`), for Mohammed to accept or reject:**
- `expires_in_days` instead of a date. The pantry is reset to the seed before every eval query (EVAL_SPEC §5); with fixed dates, "what expires soon?" would give a different answer each day and everything would be expired by the final run. The server turns the offsets into dates at reset. `null` = doesn't expire (salt).
- `place` (`fridge` / `freezer` / `cupboard`), because the eval set asks "what can I make with what's in my fridge?".

**Expiring** (taking "within 3 days" as `expires_in_days <= 3`): milk (1), mushrooms (2), feta (3), coriander (3), banana (3). Spring onions (4) sit just outside, to pin the boundary.

**Cases it sets up for Buzz's coverage tests** (checked with exact item names, then with plurals normalised):

| Case | Expected |
|---|---|
| Makeable, nothing missing | r011 pancakes (exact names); r015 peanut butter cookies once "egg" = "eggs" |
| Missing exactly one thing | r017 egg drop soup: white pepper (once "egg" = "eggs") |
| Allergy filter | peanuts removes r015; milk removes r011; eggs removes r011, r015, r017 |
| Shopping list with a partial quantity | r018 shakshuka needs 800 g cherry tomatoes, the pantry has 400 g, so buy 400 g; plus caster sugar, red chilli, red onions |
| Use it up | milk → r011; mushrooms → r017; feta and coriander → r018; banana → r012 |
| Updates | "I used 3 eggs": 6 → 3; "I bought milk": milk goes up (both need the confirmation click) |
| Units that don't line up | potatoes 1 kg vs r016's "4 piece"; peanut butter 340 g vs r015's "1 cup" (needs `densities.csv`) |

**Name matching `can_make` has to handle** (found by the exact-name check): singular/plural (egg/eggs, onion/onions), aliases (cilantro in r014 vs coriander in the pantry), and generic vs specific (r012's "oil" vs sunflower/olive oil, "tomatoes" vs cherry or canned chopped tomatoes, "paella rice" vs rice). Lowercase + singular + `aliases.csv` covers the first two; whether a generic recipe item is satisfied by a specific pantry item is a decision for Mohammed.

## Azaam, r021–r030 (2026-12-08)
All ten from the **TheMealDB API** (same terms as above); steps retyped in our own words with Claude Code; servings and times are the curator's estimates and need checking against the original page in each file's `source.note`. Picked to close the **quick** gap (5 of 8 before): r021, r022, r023, r025, r026 and r027 take 20 minutes or less.

| Recipe | Decision | Why |
|---|---|---|
| r026 + r027 | kept as a **near-duplicate pair** | same dish, one key difference: r026 is US cups with heavy cream (Delish), r027 grams with clotted cream and cornflour (BBC Good Food) |
| r026, r027 | vegetarian = false | traditional parmesan uses animal rennet |
| r024 | vegetarian = false, gluten_free = false | chicken bouillon powder; stock powders often contain wheat |
| r024 | white pepper | the steps say white pepper, the ingredient list only "pepper" |
| r024 | total 30 min, not quick | the jasmine rice is cooked for serving |
| r029 | total 740 min (long) | the yoghurt strains for at least 12 hours |
| r029 | 0.5 tsp salt | TheMealDB shows a garbled character ("? tsp"); checker: compare with the BBC page |
| r025, r026, r027 | items named "linguine pasta", "fettuccine pasta" | `allergens.csv` has no row for linguine or fettuccine, so the bare word maps to no gluten (told Willem) |
| Bread omelette (53076) | **dropped** | the method is "Make and enjoy" |
| Spaghetti carbonara (52982) | **dropped** | ingredient list contradicts the steps (6 yolks vs 3 eggs, 150 g bacon vs 100 g pancetta) |
| Hete bliksem (53389) | **dropped** | bacon, cheese and sesame-coated fried cheese in one side dish: hard to check, adds nothing the quotas need |

**Quotas from these ten**: 8 cuisines (3 new: Polish, Turkish, Mexican), 5 vegetarian, 2 vegan, 6 gluten-free, 6 quick, 1 long, 3 with US units (r024, r026), 1 near-duplicate pair. Allergens covered: gluten, crustaceans, eggs, fish, milk, sesame, sulphites.
## Mohammed, r041–r051 (2026-12-09)
Azaam's block (r021–r030) and Willem's (r031–r040) looked empty on Mohammed's branch on 9 Dec, and the corpus was at 20, under the brief's minimum of 30. So Mohammed drafted twelve recipes as r021–r032. Azaam's r021–r030 turned out to be on his own branch already, so the same day Mohammed's were renumbered to **r041–r051** (outside both blocks). His Fettuccine Alfredo was dropped because it was the same TheMealDB meal (53064) as Azaam's r026 (decision in `docs/reports/2026-12-09_recipes.md`). All eleven from the **TheMealDB API** (same terms as above). Claude Code drafted the JSON from the API data and retyped the steps; servings and times are estimates. **Mohammed checks each one against its source page; a second teammate still fills `checked_by`.**

Picked from 401 TheMealDB meals (Breakfast, Starter, Pasta, Vegan, Seafood, Side, Chicken, Vegetarian) to fill what the first 20 lacked: quick recipes (5 of 8), and **no fish, crustacean or mollusc recipe at all**, so Henry's fish knowledge and a shellfish allergy had nothing to act on.

| Recipe | Decision | Why |
|---|---|---|
| r041, r046, r050 | prawn recipes | crustaceans in the corpus for the first time; r041 adds sulphites (sherry) |
| r042, r047 | salmon recipes | fish in the corpus for the first time; r042 adds soy and sesame |
| r042 | ingredient list kept although the title says "honey" | TheMealDB's list has no honey; the checker decides against the original |
| r043 | vegetarian but **not vegan** | Greek yogurt: hummus looks vegan, a useful trap for the diet filter |
| r049 | **vegetarian = false** although TheMealDB files r049 under Vegetarian | Parmigiano-Reggiano is made with animal rennet |
| r050 | kept as a **near-duplicate pair** with r019 | both Spanish one-pot rice with tomato and peppers; r050 has prawns and chorizo, r019 fennel and aubergine (4th pair) |
| r045 | cuisine Bulgarian | TheMealDB gives none; from the source's title |
| quick picks | r041, r042, r043, r044, r045, r047, r049, r051 | ≤ 20 min by the source's own step times |
| Falafel (53266) | **dropped** | 12 drafts were enough; r043 already covers chickpeas and tahini |
| Seafood rice (53167) | **dropped** | overlaps r050 (Spanish rice with chorizo) |
| Grits (53450), Bread omelette (53076) | **dropped** | too thin: 3 ingredients each, and Bread omelette's method is one line |

**Allergen words these recipes needed** (in `data/allergens.csv`): pasta shapes were not gluten terms, so "fettuccine" and "penne" passed as gluten-free; fettuccine, tagliatelle, linguine, penne, rigatoni, fusilli, farfalle, macaroni, orzo, ravioli and tortellini are now gluten, with "gluten-free pasta" as a look-alike.

## Henry's knowledge pack signed (Azaam, 2026-12-10, indexed 2026-12-11)
All 51 entries in `data/knowledge/henry.jsonl` got `verified_by: "Azaam"`, `verified_on: "2026-12-10"`; nothing else in the file changed. What the signature covers: Mohammed's AI-assisted source check of 9 Dec (`docs/reports/2026-12-09_henry_source_check.md`, every number compared with its page, 54 wording fixes), an automated check that 49 of 51 links answer, and Azaam opening the entries' pages (grill-021 and grill-022 refuse scripts and were opened in a browser). The numbers were not re-worked by hand against the pages; `docs/reports/2026-12-10_henry_check.md` leaves those boxes unticked. grill-015, tech-017 and tech-002 were flagged on 9 Dec for a check by hand.
