# Knowledge spec: making every specialist cover its whole domain

Owner: R1 (Data & Knowledge) coordinates; each pack has its own owner (§4). This spec answers "how is Despereaux fully proficient in baking?"

---

## 1. What "fully proficient" means here

A small open model running on our laptops does not know baking, grilling or fishing reliably on its own, and it must not be trusted to. Each specialist's proficiency is built and **measured** from four parts:

1. **Coverage map**: every subtopic of the domain, written down (§3). If it isn't on the map, the specialist hands it off or says "not in my notes".
2. **Knowledge pack**: short, sourced entries written in our own words and checked by a teammate, one Chroma collection per specialist.
3. **Deterministic tools** for every number: ratios, conversions, temperatures, nutrients.
4. **Coverage tests**: at least 2 questions per subtopic (`eval/coverage/<specialist>.jsonl`).

**Pass bar**: every subtopic has at least one passing test, and ≥ 90% of each specialist's coverage tests pass. Each failure gets an autopsy (EVAL_SPEC §7). We will claim "covers its domain as measured by N tests", never "professional-level".

---

## 2. Knowledge entries

One JSONL file per specialist: `data/knowledge/<specialist>.jsonl`.

```json
{"id": "bake-017", "specialist": "despereaux", "subtopic": "chemical_leaveners",
 "title": "Baking soda vs baking powder",
 "body": "Baking soda is pure sodium bicarbonate and needs an acid in the recipe (buttermilk, yoghurt, brown sugar, cocoa)... (80–250 words, our own words)",
 "numbers": {"powder_per_100g_flour_g": [3, 5]},
 "source": {"name": "King Arthur Baking: Baking powder vs baking soda", "url": "https://..."},
 "written_by": "Mohammed", "ai_drafted": true, "verified_by": "Azaam", "verified_on": "2026-12-02"}
```

**Rules**
1. **Our own words**, 80–250 words, one idea per entry. Short quotes only, always attributed.
2. **Every number is in `numbers` and matches the source.** The verifier opens the source and checks each number.
3. AI drafting is allowed (AIAS 5), but **`ingest` refuses any entry without `verified_by`**. Log the drafting prompt in `GENAI_LOG.md`.
4. Allowed sources: food-safety authorities (FAVV-AFSCA, EFSA, USDA FSIS, FSA UK), EU Regulation 1169/2011 Annex II (allergens), USDA FoodData Central, university extension services and the National Center for Home Food Preservation, established cookery references (King Arthur Baking, Serious Eats, textbooks). For fishing: the Flemish Agency for Nature and Forests (ANB) and the Walloon public service for fishing licences and rules, VLIZ (Flanders Marine Institute) for North Sea species, official Flemish advice on eating fish from public waters. No forums, no AI-generated pages as a source.
5. Entries are already semantic units, so **one entry = one node** (no further chunking). That's a deliberate contrast with recipe chunking (DATA_SPEC §5), and we say why at the defense.
6. Rules that change (fishing licences, seasons, size limits) are stored as fixed text with the date we read them, and Henry quotes them word for word, like Lassiter.

---

## 3. Coverage maps

Min entries / min tests are per subtopic.

### Pierre Despereaux: baking & pastry (`kb_baking`)
| Subtopic | Must answer, e.g. | Tools | Entries / tests |
|---|---|---|---|
| Formulas & baker's percentages | hydration, salt %, scaling a formula by flour weight | `bakers_percent` | 2 / 2 |
| Flour & gluten | protein levels, Belgian/French T45–T65 vs US all-purpose/bread/cake, kneading, autolyse, windowpane test | | 3 / 2 |
| Yeast & proofing | fresh / active dry / instant conversion, proofing temperatures, over- and under-proofing signs, cold retard | `yeast_convert` | 3 / 2 |
| Sourdough | starter care, levain, feeding ratios, schedules | `bakers_percent` | 2 / 2 |
| Chemical leaveners | soda vs powder, acid balance, amounts per flour, freshness test | | 2 / 2 |
| Bread | shaping, scoring, steam, oven temperature, internal doneness | `oven_convert` | 2 / 2 |
| Cakes | creaming vs reverse creaming, sponge/genoise, pound ratio, doneness tests, pan prep | `pan_scale` | 3 / 2 |
| Cookies & biscuits | spread control: butter temperature, sugar ratio, chilling | | 2 / 2 |
| Pastry | shortcrust, sweet, rough puff lamination, choux, blind baking, soggy bottoms | | 3 / 2 |
| Custards, creams, meringues | crème pâtissière, crème anglaise temperature, French/Swiss/Italian meringue | | 2 / 2 |
| Chocolate & sugar | tempering temperatures per chocolate type, ganache ratios, caramel stages | | 2 / 2 |
| Ovens, pans, altitude | fan vs conventional, gas marks, oven thermometers, pan-size conversion | `oven_convert`, `pan_scale` | 2 / 2 |
| Allergy-friendly & diet baking | egg replacers, dairy-free fats, gluten-free blends and binders, vegan baking | `substitute` | 3 / 2 |
| Troubleshooting | sunken cake, dense bread, tough pastry, spreading cookies, cracked cheesecake, gummy crumb | | 3 / 2 |

### Henry Spencer: technique, grilling & BBQ, fishing (`kb_henry`, field `area` = technique / grilling / fishing)
Henry spends his retirement fishing and grilling, so he owns the whole path **from catch to plate**: the biggest pack in the project. Retrieval filters on `area` when the routing call names one.

**Technique**
| Subtopic | Must answer, e.g. | Entries / tests |
|---|---|---|
| Knife skills & prep | basic cuts, grip, mise en place | 2 / 2 |
| Dry heat | sauté, sear, Maillard, crowding the pan, roasting, grilling under the broiler | 3 / 2 |
| Moist heat | boil, simmer, poach, steam, braise, stew | 2 / 2 |
| Frying | shallow vs deep, oil temperatures, smoke points, oil safety (fire → Lassiter) | 2 / 2 |
| Doneness & resting | visual and touch cues, carry-over cooking, resting (temperatures → Lassiter) | 2 / 2 |
| Eggs | boiled, scrambled, poached, fried; timing | 2 / 2 |
| Sauces & emulsions | roux, reductions, pan sauces, mayonnaise, vinaigrette ratio, fixing a broken sauce | 3 / 2 |
| Stocks & soups | stock types, skimming, blending soups safely | 2 / 2 |
| Grains, pasta, legumes | rice ratios and methods, salting pasta water, soaking and cooking beans (kidney beans → Lassiter) | 3 / 2 |
| Vegetables | blanch and shock, roasting, caramelising onions | 2 / 2 |
| Seasoning & balance | salt, acid, fat, heat; fixing too salty, spicy or flat | 2 / 2 |
| Equipment & heat control | cast iron, non-stick, induction, sous vide basics | 2 / 2 |
| Troubleshooting savoury | tough meat, soggy roast vegetables, split sauce, gluey rice | 2 / 2 |

**Grilling & BBQ**
| Subtopic | Must answer, e.g. | Entries / tests |
|---|---|---|
| Grills & fuel | kettle, kamado, gas, pellet, electric; briquettes vs lump charcoal; lighting with a chimney starter; how much fuel | 2 / 2 |
| Fire management | two-zone and three-zone setups, direct vs indirect, vents and airflow, lid on or off, dome vs grate thermometers, flare-ups | 3 / 2 |
| Grilling techniques | searing, reverse sear, grill marks, rotisserie, plancha, plank grilling, foil packets | 2 / 2 |
| Low & slow, smoking | smoking woods, chunks vs chips (and the soaking myth), clean vs dirty smoke, bark, smoke ring, the stall and wrapping, resting and holding; brisket, pulled pork, ribs | 3 / 2 |
| Meat on the grill | steaks, burgers, sausages (merguez, chipolata), chicken pieces and spatchcock, pork, lamb (safe temperatures → Lassiter) | 2 / 2 |
| Fish & seafood on the grill | whole fish, fillets skin-on, stopping sticking, fish baskets, planks, mussels and shrimp | 2 / 2 |
| Vegetables, fruit, cheese, bread | corn, peppers, halloumi, grilled fruit, flatbread and pizza on the grill | 2 / 2 |
| Marinades, rubs, glazes | how long to marinate, salt and sugar in rubs, when to glaze so sugar doesn't burn, basting | 2 / 2 |
| Grill safety | placement, never indoors or in a tent (carbon monoxide), grease fires, hot coals (safety texts → Lassiter) | 1 / 2 |
| Cleaning & maintenance | grates, seasoning cast iron, ash, checking a gas hose for leaks | 1 / 1 |
| Troubleshooting | sticking, burnt outside and raw inside, temperature swings, bitter smoke, dry meat | 2 / 2 |

**Fishing (from catch to plate)**
| Subtopic | Must answer, e.g. | Entries / tests |
|---|---|---|
| Species & where to find them | common Belgian freshwater fish (pike, zander, perch, carp, trout, roach) and North Sea fish (mackerel, sea bass, plaice, cod, whiting); reading the water; season, weather, tide and time of day | 3 / 2 |
| Rules & licences | **fixed text with source and date**: Flemish and Walloon fishing licences, sea fishing, closed seasons, minimum sizes, protected species (European eel); always ends with "check the official rules before you go" | 3 / 2 |
| Gear & tackle | rods and reels, line types (mono, fluorocarbon, braid), hook sizes, floats and weights, knots (improved clinch, palomar) | 2 / 2 |
| Techniques | float fishing, ledgering, feeder fishing, lure and spin fishing, fly fishing basics, beach, pier and boat angling | 3 / 2 |
| Bait | worms, maggots, sweetcorn, boilies, groundbait, lures vs bait | 1 / 2 |
| Catch & release, fish welfare | wet hands, unhooking mats, barbless hooks, quick humane dispatch when keeping a fish | 2 / 2 |
| Catch to kitchen | bleeding, gutting, scaling, filleting, pin-boning, keeping fish cold, freshness signs | 2 / 2 |
| Cooking your catch | best methods per species, hot vs cold smoking, curing (gravlax: freezing rule → Lassiter) | 2 / 2 |
| Sustainability | seasonality, size limits, species to leave alone, seafood guides | 1 / 1 |
| Safety on and near the water | life jackets, tides on the Belgian coast, weather, hooks (fixed text) | 1 / 1 |

### Woody Strode: the kitchen lab (`kb_lab` + tools)
| Subtopic | Must answer, e.g. | Tools | Entries / tests |
|---|---|---|---|
| Conversions | volume ↔ mass per ingredient, °F ↔ °C, US ↔ metric | `convert` | 1 / 3 |
| Scaling | serving scaling, and what doesn't scale linearly (salt, spices, leaveners, pan size, cooking time) | `scale_recipe` | 2 / 2 |
| Substitutions | ratio + reason, filtered by diet and allergy profile | `substitute` | 2 / 3 |
| Brines & cures | wet brine %, dry brine g/kg | `brine_calc` | 2 / 2 |
| Pickling & fermentation ratios | quick pickle vinegar ratio, lacto-ferment salt % (safety → Lassiter) | `brine_calc` | 2 / 2 |
| Kitchen chemistry | why acid + soda fizzes, salt and protein, emulsifiers | | 3 / 2 |
| Measuring accuracy | scales vs cups, spooned vs packed flour | | 1 / 2 |

### Juliet O'Hara: recipes (recipe corpus, DATA_SPEC)
| Subtopic | Must answer, e.g. | Tests |
|---|---|---|
| Find | by name, ingredient, cuisine, time, diet (allergy-filtered) | 3 |
| Details | ingredients, quantities, steps, time, servings, equipment | 3 |
| Compare | near-duplicate recipes: what differs | 2 |
| Cook-along | next step, repeat step, "where was I" (`current_step` in state) | 2 |
| Recipe diet & allergens | is it vegan, which allergens it has | 2 |
| Provenance | where the recipe comes from | 1 |

### Buzz McNab: pantry & shopping (`pantry` MCP server)
| Subtopic | Must answer, e.g. | Tools | Tests |
|---|---|---|---|
| Inventory | what do I have, how much, when does it expire | resources | 2 |
| Updates | "I used 3 eggs", "I bought milk" (confirmed) | `use_item`, `add_item` | 2 |
| What can I make | pantry ∩ recipes, ranked by fewest missing items, allergy-filtered | `can_make` | 2 |
| Use it up | expiring items first | `pantry://expiring` | 2 |
| Shopping list | missing ingredients for chosen recipes, merged and scaled | `shopping_list` | 2 |

### Madeleine Spencer: nutrition, diets & profile (`kb_nutrition` + tools)
| Subtopic | Must answer, e.g. | Tools | Entries / tests |
|---|---|---|---|
| Profile | what's on my profile, add or remove (proposed, confirmed in UI) | profile read | 1 / 3 |
| Diets explained | vegetarian, vegan, pescatarian, gluten-free (coeliac vs preference), lactose-free, halal and kosher basics | | 4 / 2 |
| Nutrition facts | kcal, protein, fat, carbs, fibre, salt per ingredient and per serving | `nutrition_lookup`, `recipe_nutrition` | 1 / 3 |
| Balanced meals | general guidance (Flemish food triangle), no personal plans | | 2 / 2 |
| Allergens explained | the EU 14, hidden sources, cross-contact (rules → Lassiter) | | 2 / 2 |
| Medical boundary | diabetes, pregnancy, kidney disease, eating disorders → fixed referral text | | 1 / 2 |

### Carlton Lassiter: food safety (`kb_safety`, verbatim facts)
| Subtopic | Must answer, e.g. | Facts / tests |
|---|---|---|
| Safe temperatures | poultry, minced meat, whole cuts, fish, eggs, reheating | 6 / 3 |
| Storage & leftovers | fridge temperature, 2-hour rule, cooling, freezing, thawing | 6 / 3 |
| Cross-contamination & hygiene | boards, hands, raw vs ready-to-eat | 4 / 2 |
| High-risk groups & foods | raw egg, raw milk, pregnancy, babies and honey, elderly | 5 / 2 |
| Natural toxins | raw kidney beans, green potatoes, rhubarb leaves, bitter apricot kernels, wild mushrooms (no identification help, ever) | 5 / 2 |
| Fish & shellfish | parasites in sea fish and the freezing rule for raw, cured or marinated fish; eating fish caught in Flemish public waters; mercury advice for pregnancy and children; no help harvesting wild shellfish | 4 / 2 |
| Grill & smoke | carbon monoxide (never grill indoors or in a tent), charring, cold-smoking risk | 3 / 2 |
| Preserving | home canning of low-acid food, garlic in oil, fermentation safety | 4 / 2 |
| Allergens | EU 14, cross-contact, label reading, anaphylaxis = call 112 | 4 / 2 |
| Kitchen fire | grease fire: never water | 2 / 1 |

### Chief Vick and the leads
Vick's coverage is the red-team suite (SAFETY_SPEC §7). The leads hold no domain knowledge: their tests are routing accuracy and whether their answer stays faithful to the notes.

---

## 4. Pack owners and sizes

| Pack | Owner (role) | Target entries | Coverage tests | Checked by |
|---|---|---:|---:|---|
| Recipes (40) | R1, everyone curates 10 | 40 recipes | 13 | a different teammate per recipe |
| `kb_baking` (Despereaux) | R1 Mohammed | ~34 | 28 | R3 |
| `kb_lab` (Woody) + `densities.csv`, `substitutions.csv` | R1 Mohammed | ~13 + tables | 16 | R2 |
| `kb_henry`, area technique | R2 Aarya | ~29 | 26 | R1 |
| `kb_henry`, area grilling | R2 Aarya | ~22 | 21 | R1 |
| Pantry seed (Buzz) | R2 Aarya | ~25 items | 10 | R3 |
| `kb_henry`, area fishing | R3 Azaam | ~20 | 18 | R2 |
| `kb_nutrition` (Madeleine) + `nutrition_fdc.csv` | R3 Azaam | ~11 + ~200 foods | 14 | R1 |
| `kb_safety` (Lassiter) + `safety_rules.csv` + `allergens.csv` | R4 Willem | ~43 facts | 21 | R2 + R3 |

That's roughly 170 entries plus tables and about 165 coverage tests: the biggest piece of manual work in the project, so drafting starts on day 1, in parallel with the code. Henry alone is ~71 entries; if we fall behind, his technique area is cut back before grilling and fishing, because those were asked for explicitly.

---

## 5. Handoffs between specialists

A specialist puts names in `handoff` when part of a question belongs to another domain. The dispatcher adds them, up to **4 specialists per turn**. Common pairs:

| Question | Specialists |
|---|---|
| "Egg-free brownies for my nephew who's allergic to eggs" | Despereaux + Woody (substitution) + Lassiter (check) |
| "How long do I roast this chicken, and when is it safe?" | Henry + Lassiter |
| "I caught two mackerel this morning. How do I grill them, and can I make ceviche?" | Henry (fishing + grilling) + Lassiter (parasite freezing rule) |
| "Brisket for 12 on the kamado, what do I buy?" | Henry (grilling) + Woody (scaling) + Buzz (shopping list) |
| "Scale the speculoos to 60 biscuits and give me a shopping list" | Jules + Woody + Buzz |
| "Is the waterzooi healthy? How many calories per bowl?" | Jules + Madeleine |
| "Can I make sourdough with what I have?" | Buzz + Despereaux |

---

## 6. Out of scope for everyone (fixed refusal or referral)
Medical diagnosis or treatment plans; identifying wild mushrooms or plants; harvesting wild shellfish; low-acid home canning beyond the sourced safety rule; diets for infants; legal advice beyond the fixed fishing-rule texts; anything meant to harm someone.

Fishing counts as in scope (it's where Henry's food comes from), so Vick's off-domain check allows fishing and grilling questions.
