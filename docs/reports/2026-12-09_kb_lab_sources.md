# Source leads for `data/knowledge/woody.jsonl` (lab-001 .. lab-013), 9 Dec

Research aid for Aarya's check as `kb_lab` checker, found by an AI research subagent (GENAI_LOG row 25). Nothing here is verified: a person opens every URL, reads the quote in context, decides, and only then fills `verified_by`.

How to read this:
- Quotes from HTML pages came back through the fetch tool's summariser, so re-read them on the live page; they can be a word or two off. Quotes marked (PDF) were pulled straight from the PDF text with pdftotext.
- "match?" means: yes = the page states this value; no = the page states a different value; not stated = the page doesn't give this number (it may follow by arithmetic, said where it does).
- Could not be reached by this agent: **seriouseats.com** (refused for both search and fetch), fsis.usda.gov (403), extension.umn.edu (403), opentextbc.ca (403, LibreTexts mirror used), app.ckbk.com (403). The five Serious Eats entries (lab-003, 006, 007, 011, 012) therefore have an allowed replacement, and the original Serious Eats article is still unchecked: a person can open it in a browser.
- Rough percentages marked "my estimate" use assumed salt densities and are not from any page.

---

## lab-001 Volume, weight and why a cup of flour is not a cup of sugar
Named source: NIST Handbook 44 Appendix C. It exists (2026 edition, PDF). It states the kitchen units **rounded**, and the entry's 236.6 / 14.8 / 4.9 only follow by arithmetic.

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| us_cup_ml | 236.6 | https://www.nist.gov/document/2026-nist-handbook-44-appendix-c (p. C-25) | (PDF, table cells) "1 cup, measuring" … "8 fluid ounces (exactly)" … "237 milliliters" | no (237 stated; 8 x 29.573 53 = 236.59 by arithmetic) |
| us_cup_ml | 236.6 | same PDF, conversion table | (PDF) "1 fluid ounce (fl oz) = … 29.573 53" [milliliters] | not stated (basis for the derivation) |
| us_cup_ml | 236.6 | https://www.nist.gov/pml/owm/metric-si/metric-kitchen/metric-kitchen-cooking-measurement-equivalencies | "240 mL" = "1 cup" (page note: "*Approximately") | no (240) |
| tbsp_ml | 14.8 | HB44 App. C (above) | (PDF) "1 tablespoon, measuring" … "3 teaspoons (exactly)" … "15 milliliters" … "1/2 fluid ounce (exactly)" | no (15 stated; 29.5735/2 = 14.79 by arithmetic) |
| tsp_ml | 4.9 | HB44 App. C (above) | (PDF) "1 teaspoon, measuring" … "1/3 tablespoon (exactly)" … "5 milliliters"; and "The equivalents of the imprecise units "tablespoon" and "teaspoon" are rounded to the nearest milliliter." | no (5 stated; 4.93 by arithmetic) |
| tsp_per_tbsp | 3 | HB44 App. C (above) | (PDF) "1 tablespoon, measuring" … "3 teaspoons (exactly)" | yes |
| tsp_per_tbsp | 3 | https://www.ars.usda.gov/northeast-area/beltsville-md-bhnrc/beltsville-human-nutrition-research-center/methods-and-application-of-food-composition-laboratory/mafcl-site-pages/measurement-conversion-tables/ | "1 tablespoon (tbsp) = 3 teaspoons (tsp)" | yes |
| tbsp_per_cup | 16 | USDA ARS measurement conversion tables (above) | "1 cup= 16 tablespoons" | yes |
| oz_g | 28.35 | HB44 App. C (above) | (PDF) "1 ounce, avoirdupois (oz)" … "437.5 grains (exactly)" … "28.350 grams" | yes |
| oz_g | 28.35 | USDA ARS tables (above) | "Ounces (dry)" x "28.35" = "grams" | yes |
| lb_g | 453.6 | HB44 App. C (above) | (PDF) "1 pound, avoirdupois (lb)" … "453.592 37 grams (exactly)" | yes (rounds to 453.6) |
| lb_g | 453.6 | USDA ARS tables (above) | "Pounds" x "453.6" = "grams" | yes |

Body sentences to check:
- "Celsius is Fahrenheit minus 32, times five ninths": HB44 App. C has a table "Conversion Equations for Units of Temperature (Exact)" giving (t°F − 32)/1.8; the symbols were garbled in the text extract, so read it on the PDF. Consistent.
- Density point: NIST Metric Kitchen tips (https://www.nist.gov/pml/owm/metric-kitchen-culinary-measurement-tips): "Because much of metric cooking uses mass (weight), the density of different ingredients can be important." Supports the body.
- "Fluid ounces … and ordinary ounces … are only the same for water-like liquids": approximately only. By HB44, 1 fl oz of water is about 29.6 g, an ounce is 28.35 g (about 4 % apart).

---

## lab-002 Scaling a recipe by servings
Named source "King Arthur Baking: How to scale a recipe up or down": **no King Arthur page with that title found.** The closest one is "How to reduce a recipe" (Rossi Anastopoulo, 23 Nov 2020). Proposed replacement for the formula: an open culinary textbook.

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| example_factor | 1.5 | https://workforce.libretexts.org/Bookshelves/Food_Production_Service_and_Culinary_Arts/Basic_Kitchen_and_Food_Service_Management_(BC_Campus)/01%3A_Trade_Math/1.05%3A_Converting_and_Adjusting_Recipes_and_Formulas (BCcampus, *Basic Kitchen and Food Service Management*, CC BY 4.0) | "conversion factor = (required yield)/(recipe yield)"; "multiply the amount of each ingredient in the original recipe by the conversion factor." | not stated (formula yes; 6/4 = 1.5 is arithmetic) |
| max_scale_factor | 10 | same textbook | closest: "Substantially increasing the yield of small home cook recipes can be problematic." | not stated (it's a kitchen-lab design rule, no source gives 10) |

Body sentences to check:
- Weights: textbook "Before converting a recipe, express the original ingredients by weight whenever possible." KA reduce (https://www.kingarthurbaking.com/blog/2020/11/23/reducing-a-recipe): "weight makes dividing easier by eliminating the need for complicated math." Supports.
- Eggs: KA reduce: "Lightly whisk the egg, then weigh out as much whisked egg as you need for your recipe." Supports beating; "round up to the nearest half" is not stated.
- "Scaling changes the amounts, not the method": partly contradicted. KA reduce: "you'll need to adjust the baking time accordingly"; textbook: "Cooking and mixing times can be affected by recipe adjustment". The body doesn't claim the time stays the same, but a checker may want that said.

---

## lab-003 What doesn't scale linearly
Named source "Serious Eats: The rules of scaling recipes": **not reachable** (seriouseats.com blocked for this agent). No search hit for that title on other sites either. Proposed replacements: the same BCcampus textbook and the KA reduce article.

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| (body: salt and spices) | — | BCcampus textbook (lab-002 URL) | "Spices and seasonings must be increased with caution."; "If possible, it is best to under-season and then adjust just before serving." | yes |
| (body: cooking time) | — | BCcampus textbook (lab-002 URL) | "Cooking and mixing times can be affected by recipe adjustment" | yes (general) |
| (body: pan size and baking) | — | https://www.kingarthurbaking.com/blog/2020/11/23/reducing-a-recipe | "You can't simply cut a recipe in half and then bake it in any pan smaller than the original"; "you'll need to adjust the baking time accordingly." | yes (general) |

Not found on any fetched allowed page: leaveners tied to batter depth, "two chickens side by side need about the same time as one", "one chicken twice as heavy needs much longer", reductions slower in a fuller pot.

---

## lab-004 How to judge a substitute
Named source "King Arthur Baking: Ingredient substitutions": **no KA page with that title found.** KA's own oil-for-butter guidance contradicts the entry's ratio.

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| butter_fat_fraction | 0.8 | https://fdc.nal.usda.gov/food-details/173410/nutrients (USDA FDC, "Butter, salted", SR Legacy 173410; read via the FDC API) | "Total lipid (fat): 81.11 g" [per 100 g]; "Water: 16.17 g" | yes (0.81) |
| butter_fat_fraction | 0.8 | https://www.kingarthurbaking.com/blog/2022/06/28/oil-for-moist-rich-cake-like-boxed-mix (Susan Reid, 28 Jun 2022) | "Butter is 18% water, so when the batter is baked, some of its liquid evaporates." | not stated (fat % not given; consistent) |
| oil_per_butter_weight | 0.75 | same KA article | "try substituting vegetable oil for 25% of the butter amount by volume."; "Be aware oil weighs less than butter, so weight will be different." | no |
| oil_per_butter_weight | 0.75 | no allowed source found | the common "3/4 of the butter" rule only turned up on non-allowed sites (Bob's Red Mill, Ricardo, Oetker), and there it is **by volume**, not weight. Iowa State AnswerLine page on olive oil returned 404. | not stated |

Body sentences to check:
- "oil replaces it at roughly three quarters of the weight in muffins": contradicted in kind by KA (KA replaces only part of the butter, by volume, and warns weights differ). Neither the 3/4-volume rule nor fat-matching (0.81 x weight) gives 0.75 x weight.
- "cannot be creamed with sugar to trap air": not stated on the fetched page.
- Buttermilk / lemon juice: the KA buttermilk page (https://www.kingarthurbaking.com/blog/2019/01/28/buttermilk-substitute) only appeared in search results and was not fetched.

---

## lab-005 Allergy-friendly swaps: binders and dairy
Named source "King Arthur Baking: Egg substitutes in baking": closest real page is "No eggs? Here's your guide for substituting" (Rossi Anastopoulo, 21 Jan 2021). **Its aquafaba amount differs from the entry.**

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| flax_tbsp_per_egg | 1 | https://www.kingarthurbaking.com/blog/2021/01/21/guide-for-substituting-eggs-best-egg-replacers | "Combine 1 tablespoon flax meal or whole chia seeds with 3 tablespoons (42g) water" | yes |
| flax_tbsp_per_egg | 1 | https://extension.illinois.edu/blogs/live-well-eat-well/2023-02-10-egg-substitutes-when-baking (Kristin Bogdonas, 10 Feb 2023) | "1 Tablespoon flax or chia seed + 3 Tablespoons water (combine and let sit for 5 minutes)." | yes |
| water_tbsp_per_flax_egg | 3 | KA egg guide (above) | same quote as above | yes |
| fruit_puree_g_per_egg | 60 | KA egg guide (above) | "1/4 cup (57g) mashed banana, pumpkin purée (57g), or applesauce (64g)." | no (57 g banana / 64 g applesauce; 60 is a rounding) |
| fruit_puree_g_per_egg | 60 | https://brunswick.ces.ncsu.edu/news/baking-with-egg-substitutes (NC State Extension, Cheryle Syracuse, Dec 2025) | "¼ cup mashed ripe banana"; "¼ cup unsweetened applesauce or fruit puree" | not stated in grams |
| aquafaba_ml_per_egg | 45 | KA egg guide (above) | "1/4 cup (57g) aquafaba." | **no** (about 59 ml) |
| aquafaba_ml_per_egg | 45 | NC State Extension (above) | "Three tablespoons of aquafaba equals one egg." | yes (3 tbsp = about 44 ml) |

Body sentences to check:
- "60 g of applesauce or mashed banana does the same in moist cakes and brownies": KA lists purées for quick breads, hearty muffins, snacking cakes, pound cakes and pancakes; brownies are listed for aquafaba and flax/chia, not purées. KA: purées "can give cakes or muffins a denser texture" (supports "denser").
- "None of these work where eggs are the structure, as in a souffle or custard": KA "any egg-heavy recipe will be nearly impossible to pull off" (soufflés, quiches); "it can be tricky substituting for the eggs in custard pies". Supports. NC State adds "Pound cakes, sponge cakes, angel food cakes and churros do not turn out well with egg substitutes" (KA says purées suit pound cakes, so the two sources disagree here).
- Milk sentence (soy closest in protein, rice milk free of main allergens): no fetched page covers it; needs its own source. "oat milk counts as gluten in our allergen table" is a system rule.

---

## lab-006 Wet brines
Named source "Serious Eats: The food lab's complete guide to brining": **not reachable.** No fetched allowed page states a brine **percentage**. Extension pages give volume recipes.

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| example_percent | 5 | — | definition example; no page states it | not stated (arithmetic) |
| example_salt_g_per_l | 50 | — | 5 % of 1000 g water = 50 g | not stated (arithmetic) |
| typical_percent | [3, 6] | McGee, *On Food and Cooking* (2004), section "Brining" (book; online copy at app.ckbk.com returned 403) | search-engine summary only: brining at "3 to 6% salt by weight" for a few hours to two days. **Not fetched; check in the book.** | not stated (lead only) |
| typical_percent | [3, 6] | https://extension.illinois.edu/turkey/brine-method | "dissolve 4 cups kosher salt or 2 cups table salt in 2 gallons cold water." | not stated (my estimate: about 7-8 % with table salt) |
| typical_percent | [3, 6] | https://hgic.clemson.edu/how-to-brine-a-turkey-wet-and-dry-brining/ (Kimberly Baker, 18 Nov 2021) | 2 cups kosher salt, 2 quarts water, 2 quarts cider, topped to about 2 gallons; "No percentage is given." | not stated (my estimate: about 3.5-6.5 % depending on kosher brand) |

Body sentences to check:
- Mechanism: https://dunn.extension.wisc.edu/files/2020/11/Brining-Tips.pdf (USDA FSIS article by Archie Magoulas, hosted by UW Extension): (PDF) "the salt in the brine dissolves a bit of the protein in the muscle fibers, and allows the meat to absorb the brine and retain moisture during cooking." Supports.
- Fridge and container: same PDF: "do not brine any longer than two days and always keep the turkey and brine refrigerated (at 40°F or less)"; "a large container made of food-grade plastic, stainless steel or glass, or a brining bag". Supports.
- "rinse or pat the meat dry afterwards": Illinois says "rinse inside and out under cold running water. Pat dry with paper towels."; Clemson only blots; the USDA FSIS article says "No need to scrub or rinse the rest of the turkey". Checker may prefer "pat dry".
- "Lean meats … benefit most": not stated on fetched pages.
- Note: entry says 3-6 %, config says 3-10 %; the Illinois recipe works out above 6 %.

---

## lab-007 Dry brines
Named source "Serious Eats: The food lab's complete guide to dry-brining": **not reachable.** No allowed page found that states 1 %, 10 g/kg or a 1-hour reabsorption time.

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| example_percent | 1 | https://hgic.clemson.edu/how-to-brine-a-turkey-wet-and-dry-brining/ | dry brine uses "¼ cup kosher salt" for one turkey; no per-pound amount | not stated |
| example_salt_g_per_kg | 10 | — | — | not stated |
| min_rest_h | 1 | Clemson (above) | "Cover with plastic wrap and refrigerate for 24 to 48 hours." | not stated (Clemson's minimum is 24 h for a whole turkey) |

Body sentences to check:
- Mechanism: Clemson says salt first draws moisture out, which then redistributes (summary, re-read on page). Supports.
- Skin: Clemson: dry brining "results in browner and crispier skin". Supports.
- "meat left uncovered on a rack": Clemson **covers** the bird with plastic wrap during the dry brine. Mild conflict.
- "less watery gravy": not stated.

---

## lab-008 Quick fridge pickles

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| min_vinegar_acidity_percent | 5 | https://nchfp.uga.edu/how/pickle/general-information-pickling/general-information-on-pickling/ | "White distilled and cider vinegars of 5 percent acidity (50 grain) are recommended." | yes |
| min_vinegar_acidity_percent | 5 | https://4h.extension.wisc.edu/files/2026/01/Homemade-Pickles-and-Relishes.pdf (UW-Madison Extension B2267, Barbara Ingham) | (PDF) "Some pickle recipes that call for enough vinegar (5 percent acetic acid) can be stored safely in the refrigerator at 40° F or colder for up to 1 month." | yes |

Body sentences to check:
- Don't water down: NCHFP "Do not alter vinegar, food, or water proportions in a recipe or use a vinegar with unknown acidity." Supports.
- Sugar adjustable, vinegar not: B2267 (PDF) "If you want a less sour product, add sugar rather than using less vinegar." Supports.
- Not shelf-stable: B2267 (PDF) "These pickles do not require heat processing, but they must be kept refrigerated. Do not decrease the amount of vinegar in these recipes" Supports; "within a few weeks" fits "up to 1 month".
- "Thin slices are ready within a day": not stated.
- Named NCHFP page has no "refrigerator pickles" recipe; its "Refrigerator dills are fermented for about 1 week" is a fermented product, not this vinegar pickle. B2267 is the better source for the fridge claims.

---

## lab-009 Lacto-fermentation salt
The named NCHFP page gives salt **by volume** (3 tbsp per 5 lb), not as a percentage. Colorado State Extension states the percentage.

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| salt_percent_of_vegetables | [2, 2.5] | https://nchfp.uga.edu/how/ferment/recipes/sauerkraut/ | "3 tablespoons for every 5 pounds of cabbage; about 1 cup total" | not stated (my estimate: about 2.4 %, assuming ~18 g per tbsp of pickling salt) |
| salt_percent_of_vegetables | [2, 2.5] | https://extension.colostate.edu/resource/understanding-and-making-sauerkraut/ | "2—2.5% salt by weight"; "approximately 3 Tbsp. of salt per 5 pounds of shredded cabbage." | yes |
| salt_g_per_kg | [20, 25] | CSU (above) | follows from 2-2.5 % by weight | not stated (arithmetic) |

Body sentences to check:
- Salt makes the brine: NCHFP "Pack firmly until salt draws juices from cabbage."; CSU "Salt helps form the brine and acts as a preservative." Supports.
- Spoilage organisms: https://nchfp.uga.edu/how/ferment/general-information-on-fermenting "In fermented foods, salt favors the growth of desirable bacteria while inhibiting the growth of others."; also "Do not attempt to make sauerkraut or fermented pickles by cutting back on the salt required." Supports.
- Salt type: CSU "non—iodized salt with no added anti—caking agents for best quality"; NCHFP "Use canning or pickling salt." Supports.
- "Too little salt … soften and spoil; too much slows the fermentation": not stated on fetched pages. NCHFP Guide 6 (https://nchfp.uga.edu/papers/guide/GUIDE06_HomeCan_rev0715.pdf) ties softness to heat: (PDF) "Above 75°F, kraut may become soft."
- "cool room temperature": NCHFP "70º to 75ºF while fermenting", CSU "68—72°F". Close enough; checker may want the numbers.

---

## lab-010 Why acid and baking soda fizz (no numbers)
Named source exists as "What's the difference between baking soda and baking powder?" (Justine Lee, KA, 10 Sep 2021).

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| (body: soda is a base, reacts with acid) | — | https://www.kingarthurbaking.com/blog/2021/09/10/difference-between-baking-soda-and-baking-powder-substitutions | "Baking soda (or sodium bicarbonate) is a base compound with a pH level of 8."; "Once paired and mixed, baking soda instantly starts to react with that acid." | yes |
| (body: acidic ingredients) | — | same | "a wet ingredient like sour cream, buttermilk, yogurt, lemon juice"; "a dry ingredient like brown sugar or natural cocoa powder" | yes |
| (body: bake soon) | — | same | "it's better to get batters and doughs in the oven straightaway" | yes |
| (body: powder = soda + acid; double-acting) | — | same | "a complete mixture of baking soda and cream of tartar"; double-acting powder "reacts twice" | yes ("most powders" not confirmed) |
| (body: soda + cream of tartar for powder) | — | same | "Combine 1/4 teaspoon baking soda + 1/2 teaspoon cream of tartar + 1/4 teaspoon cornstarch or tapioca starch." [= 1 tsp baking powder] | yes |

Not on this page: soapy or metallic taste from too much soda, yellow-brown crumb.

---

## lab-011 Salt and protein (no numbers)
Named source "Serious Eats: How salt affects meat (The Food Lab)": **not reachable.** Proposed replacements below; the AMSA paper is academic conference proceedings, not on the allowed list, so the checker decides.

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| (body: salt dissolves muscle protein, holds water) | — | https://dunn.extension.wisc.edu/files/2020/11/Brining-Tips.pdf (USDA FSIS article) | (PDF) "the salt in the brine dissolves a bit of the protein in the muscle fibers, and allows the meat to absorb the brine and retain moisture during cooking." | yes |
| (body: same, mechanism) | — | https://meatscience.org/docs/default-source/publications-resources/rmc/2004/brining-and-marination---functional-ingredients(3).pdf (S. McKee, AMSA Reciprocal Meat Conference 2004) | (PDF) "Salts function by unfolding myofibrillar proteins and solubilizing them in salt-water solutions." | yes |
| (body: binding in sausages) | — | AMSA paper (above) | (PDF) tumbling helps "extract the essential salt soluble proteins that are necessary for binding meat sections together." | yes (binding; not sausages or burgers by name) |
| (body: osmosis draws water from surfaces) | — | AMSA paper (above) | (PDF) "at high concentrations, salt applied to the surface of meat dehydrates the meat and serves as a preservative" | yes (general) |

Not found on fetched pages: salt in scrambled eggs giving a softer curd, burgers salted early turning springy, "salt well ahead or right before, not in between".

---

## lab-012 Emulsions and emulsifiers (no numbers)
Named source "Serious Eats: The science of emulsions": **not reachable.** Proposed replacements: two open culinary textbooks on LibreTexts.

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| (body: oil and water separate) | — | https://workforce.libretexts.org/Bookshelves/Food_Production_Service_and_Culinary_Arts/Fruits_Vegetables_and_Farinaceous_Products_(Bienvenu_and_Thibodeaux)/08:_Oils_Vinegars_and_Salads/8.03:_Purchasing_and_Storing_Salads | "Oil and vinegar repel each other and will separate almost immediately when mixed." | yes |
| (body: emulsifier has a water end and a fat end) | — | https://workforce.libretexts.org/Bookshelves/Food_Production_Service_and_Culinary_Arts/Flavors_of_the_Saucier:_Stocks_Sauces_and_Soups_(Zeringue_and_Thibodeaux)/01:_Chapters/1.03:_Sauces_and_Thickening_Agents | "Egg yolks contain several emulsifiers - among them, cholesterol and lecithin"; "Half of the molecule is soluble in fat, the other half in water." | yes |
| (body: add oil slowly at first) | — | salads textbook (above) | "begin to add the oil very slowly until an emulsion forms." | yes |
| (body: too hot breaks a butter sauce) | — | saucier textbook (above) | "boiling a butter-enriched sauce for any length of time will cause it to break and become oily" | yes |
| (body: rescue broken mayonnaise) | — | salads textbook (above) | "Often mayonnaise that has broken can be repaired by beating the broken mayonnaise into additional egg yolks." | yes (yolk; the "spoon of water" rescue is not stated) |

Not found: mustard stabilising vinaigrette (the textbook lists mustard only as a flavouring). EU allergen line (egg, mustard on the EU 14): not fetched; FSA UK list at https://www.food.gov.uk/business-guidance/allergen-guidance-for-food-businesses is a candidate. Note the salads textbook calls lecithin "a protein"; it is a phospholipid, so don't copy that wording.

---

## lab-013 Scales beat cups
Named source exists as "How to measure flour the right way" (Rossi Anastopoulo, KA, 13 Oct 2023).

| number key | value in entry | URL | exact quote | match? |
|---|---|---|---|---|
| flour_g_per_cup_spoon_and_level | 120 | https://www.kingarthurbaking.com/learn/ingredient-weight-chart | "All-Purpose Flour \| 1 cup \| 4 1/4 \| 120" | yes |
| flour_g_per_cup_spoon_and_level | 120 | https://www.kingarthurbaking.com/blog/2023/10/13/how-to-measure-flour | "If you fluff, scoop, and level, as we recommend, a cup will hold around 120 grams." (method named "Fluff, Sprinkle, and Scrape"; re-read wording on page) | yes |

Body sentences to check:
- Scooped cup holds more: KA flour article "a cup can hold up to 160 grams of all-purpose flour" (when the flour is more condensed). Supports.
- Scale is most accurate: "With a scale, your measurements are always accurate." Supports.
- "King Arthur's weight chart uses the spoon-and-level method": the chart page itself doesn't say how it was measured; only the blog ties 120 g to KA's method.
- Brown sugar packed: chart "Brown sugar (dark or light, packed) \| 1 cup \| 7 1/2 \| 213". Supports.
- Liquids at eye level, oiled spoon for honey, "a heaped teaspoon can be close to double": not stated on fetched pages.

---

## Mismatches a checker must decide
1. **lab-001** cup/tbsp/tsp in ml: HB44 App. C states 237 / 15 / 5 ml (rounded), and NIST Metric Kitchen says 240 / 15 / 5. The entry's 236.6 / 14.8 / 4.9 only follow from 29.573 ml per fl oz. Either keep them and say "derived from 1 fl oz = 29.573 ml", or change them.
2. **lab-001** "fluid ounces and ounces are the same for water-like liquids": about 4 % apart (29.6 g vs 28.35 g).
3. **lab-002** named KA title doesn't exist (closest: "How to reduce a recipe"). `max_scale_factor` 10 has no source: it's a design rule. Label it as one or drop it from `numbers`.
4. **lab-003** Serious Eats title unverified. The claims about the chicken and the reduction have no allowed source.
5. **lab-004** `oil_per_butter_weight` 0.75: KA says replace 25 % of the butter **by volume** and warns that oil weighs less. The common 3/4 rule is by volume, and only non-allowed sites state it. No KA "Ingredient substitutions" page found. `butter_fat_fraction` 0.8 is backed by USDA FDC (81.11 g/100 g).
6. **lab-005** `aquafaba_ml_per_egg` 45: KA (the named source) says 1/4 cup (57 g), and only NC State Extension says 3 tbsp. `fruit_puree_g_per_egg` 60: KA says 57 g banana / 64 g applesauce. Brownies are listed for purées in the entry but not by KA. The milk sentence has no source.
7. **lab-006** `typical_percent` [3, 6]: no fetched allowed page gives a percentage. McGee (book) is the lead. The Illinois Extension recipe works out to about 7-8 %. The config says 3-10 %, so decide which range the team stands behind. The rinsing advice conflicts with USDA's "no need to rinse".
8. **lab-007** 1 % / 10 g/kg / 1 h: no allowed source found. Clemson covers the bird and brines 24-48 h, while the entry says uncovered on a rack.
9. **lab-008** The number is fine (NCHFP). The fridge-storage claims rest on UW B2267, not NCHFP, so consider citing both. NCHFP's "refrigerator dills" are fermented and shouldn't be used as the source here.
10. **lab-009** The named NCHFP page has no percentage. Cite CSU for 2-2.5 %. "Too much salt slows fermentation" and "too little softens" have no source (NCHFP links softness to temperatures above 75°F).
11. **lab-010** The soapy/metallic taste and yellow-brown crumb have no source.
12. **lab-011** The egg-curd, springy-burger and salt-timing claims have no source. The AMSA paper is outside the allowed source types, so accept or reject it.
13. **lab-012** Mustard in vinaigrette and the water rescue have no source. The EU allergen line still needs the FSA/EU page opened.
14. **lab-013** The chart page doesn't state its measuring method. The eye-level, oiled-spoon and heaped-teaspoon lines have no source.
