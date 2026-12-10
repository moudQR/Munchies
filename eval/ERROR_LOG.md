# Error log (Woody's autopsies)

One entry per failed query, diagnosed with the tree in `docs/EVAL_SPEC.md` §6. Target by submission: ≥ 8 autopsies covering at least 3 causes.

<!-- Template:
### Autopsy q07: "How much butter goes into the speculoos?"  (run 2026-12-05_baseline)
- Symptom:
- Evidence seen:
- Gold chunk rank:
- Cause of death: ROUTING | UNDER-RETRIEVAL | BAD EMBEDDINGS | FRAGMENTATION | LLM REASONING | JUDGE ERROR
- Hypothesis:
- Fix and re-test:
-->

## Live-check autopsies, 6 Dec (before `eval-v1`)

These come from running the demo questions on the real graph (`qwen3.5:4b`, `num_ctx` 4096, Aarya's RTX 4050), not from a frozen-suite run, so they carry no Ragas scores. Each fix was re-tested on the same question; the closing runs are `eval/runs/20261206_2051_demo_check` (typed) and `eval/runs/20261206_2053_voice_check_offline` (spoken, network blocked in-process). A1 to A3, A5 to A8 and A11 to A13 are fixed (A13's wording waits for Lassiter), A4 is partly open, A9 and A10 are open.

### A1: "Make me a shopping list for the egg drop soup for 4 people" (live check 6 Dec, morning)
- Symptom: Buzz listed pancake ingredients.
- Evidence seen: Buzz ran in the same stage as Jules, so no recipe had been found yet; he guessed `r011`.
- Gold chunk rank: n/a (orchestration).
- Cause of death: ROUTING (stage order).
- Hypothesis: Buzz needs Jules's recipe id when a recipe is named, so he must wait for Jules.
- Fix and re-test: `plan_stages` makes Buzz wait when there is a `recipe_hint`; tools that take `recipe_ids` only accept recipes found this turn. Re-test: Buzz called `shopping_list(["r017"])`.

### A2: same question, Buzz doubled the tool's numbers
- Symptom: "3.6 cups of chicken stock, 4 tbsp cornstarch, 4 pinches of white pepper", and the lead repeated it.
- Evidence seen: `pantry/shopping_list` with `servings: 4` returned 1.8 cup, 2 tbsp, 2 pinch, already for 4 servings.
- Gold chunk rank: n/a (tool result complete).
- Cause of death: LLM REASONING (arithmetic on a tool result; breaks PERSONAS rule 3).
- Hypothesis: the model saw "serves 2" and "for 4" and scaled again.
- Fix and re-test: `numbers.py`: a number in a note or the lead's answer that isn't in the evidence, tool results, notes or question gets one correction, then a fixed line; the lead falls back to the notes. Re-test: 1.8 cup, 2 pinch.

### A3: same question, Buzz kept 1 of 6 items
- Symptom: after the number fix Buzz listed only white pepper, and the lead said everything else was in stock.
- Evidence seen: the tool listed 2 items to buy and 4 to check by hand.
- Gold chunk rank: n/a.
- Cause of death: LLM REASONING (lossy summary of a structured result).
- Hypothesis: a list the tool already made doesn't need the model.
- Fix and re-test: for `pantry_action: shopping_list` Buzz's note is built in code from the tool's JSON (`shopping_text`); the lead is told to copy lists whole. Re-test: all 6 items with the tool's numbers, in the main answer.

### A4: same question, Jules refused or only handed off
- Symptom: "I can't make a shopping list for 4 people because our files only show this recipe serves 2", later just "Woody, I need you to scale...", with no source, so no recipe id reached Buzz.
- Evidence seen: `r017` chunks ranked 1 to 4.
- Gold chunk rank: 1.
- Cause of death: LLM REASONING (answered a teammate's part; a line break in the prompt flipped the behaviour at temperature 0).
- Hypothesis: Jules reads `servings=4` in the CASE; and the recipe id should not depend on his wording.
- Fix and re-test: each desk sees only its own CASE fields (`case_args` in `config.yaml`); a `recipe_hint` that matches exactly one title among Jules's evidence sets the recipe in code (`named_recipe`). Re-test: Buzz gets `r017` every time.
- Still open: Jules again adds "I can't make a shopping list for 4 people because our files only show this recipe serves 2", typed and spoken. Since list turns show the notes as they are (no lead rewrite), the line is now visible next to Buzz's list; the list itself is right and whole, so it's a confusing line, not a wrong number.

### A5: "Convert 2 cups of milk to ml"
- Symptom: right number (473.2 ml) but the lead credited Jules.
- Evidence seen: only Woody's note, sourced `kitchen_lab/convert`.
- Gold chunk rank: n/a.
- Cause of death: LLM REASONING (credits).
- Hypothesis: credits are a fact about the notes, so code can check them.
- Fix and re-test: only specialists with a sourced note can be credited; if the model credits nobody valid, the sourced ones are. Re-test: credits `["woody"]`.

### A6: "What in my pantry expires soon?"
- Symptom: right answer, but Buzz called `can_make` and `shopping_list` too (8,943 tokens in E7 for this turn).
- Evidence seen: `pantry://expiring` already held the answer.
- Gold chunk rank: 1 (the resource).
- Cause of death: ROUTING (the router left `pantry_action` empty), then tool choice.
- Hypothesis: told which pantry action to set, Buzz needs only that action's tool.
- Fix and re-test: the routing prompt names the `pantry_action` values; Buzz gets only that action's tools (`by_action`). Re-test: no tool call, 3,684 tokens. E3 after the prompt change: LLM router 0.60 exact (was 0.55; 1 utterance = 5 points, so noise).

### A7: "I'm allergic to sesame, any quick vegan dinner?"
- Symptom: Jules: "That recipe isn't in our files."
- Evidence seen: `r006` (Silken tofu with sesame soy sauce, allergens: sesame) ranked 1 at 0.80; `r005`, `r008`, `r007` (vegan, no sesame) at 0.74 to 0.76.
- Gold chunk rank: 2 (`r005:overview`).
- Cause of death: LLM REASONING (abstained though safe options were in the context), set up by the query: the word "sesame" pulled the sesame recipe to rank 1 (vocabulary in the query, BAD EMBEDDINGS side).
- Hypothesis: the allergy is only a proposal until the click, so retrieval didn't filter it yet.
- Fix and re-test: an allergy or intolerance proposed this turn (an EU-14 key) filters retrieval and tools at once; only the click saves it (`turn_allergens`). Re-test: Jules recommends `r005`, typed and spoken (a Windows TTS clip through faster-whisper, then the graph). A later review fix: only this turn's routing counts, so a proposal the user cancels stops filtering, and wording such as "sesame seeds" maps to the EU-14 key.

### A8: "I just bought a litre of milk, add it to the pantry"
- Symptom: "The team has added 1000 ml of milk to your pantry. This update is now live." Nothing had run.
- Evidence seen: the tool call became a proposal ("runs only after they click Confirm").
- Gold chunk rank: n/a.
- Cause of death: LLM REASONING (claimed an action that didn't happen).
- Hypothesis: a proposal must be fixed text, like a safety line.
- Fix and re-test: Buzz's note is `PANTRY_PROPOSED` from code, and a turn with a proposal skips the lead call and shows the notes as they are. Re-test: "Click Confirm and I'll add 1000 ml milk to the fridge. Nothing in the pantry changes until you do." (4.5 s, was 6.4 s).

### A9 (open): "How much flour goes in the thin pancakes?"
- Symptom: right answer (100 g, Jules), but the router also sent Woody, who called `convert` g to ml (no density for flour) and failed.
- Cause of death: ROUTING (an extra specialist; costs ~20 s on this laptop).
- Next: count it in E3 (multi-route errors) before changing the prompt again.

### A10 (open): "Any quick vegan dinner?"
- Symptom: right answer (Jules, `r005`), but the router added Buzz since the `pantry_action` line, and Buzz answered "The pantry doesn't list that. Want me to add it?"
- Cause of death: ROUTING.
- Next: check against the routing suite; a pantry question names the pantry, this one doesn't.

### A11: "What can I make with what's in my pantry right now?"
- Symptom: Buzz listed egg drop soup, banana pancakes and Syrian green beans as "can make right now", then said each needs something (white pepper, pecans, green beans).
- Evidence seen: `can_make` returns `have` and `missing` per recipe; three had something missing.
- Gold chunk rank: n/a (tool result complete).
- Cause of death: LLM REASONING (lost the ready / short split of a structured result). Found by the Codex review of the saved run, not by us: our check only looked at the answer's facts, not its claim.
- Hypothesis: like the shopping list, a list the tool already made doesn't need the model.
- Fix and re-test: the `can_make` note is built in code ("Every ingredient is in the pantry, amounts not checked ...", "A few things short ..."), filtered by the asked diet and any ingredient allergy, and shown without a lead rewrite. Re-test: two ready, three short with what's missing; 3.5 s, was 13 s. On the vegan question (A10's extra route) Buzz now lists only the vegan recipe.

### A12: "Any quick vegan dinner?" (with and without "I'm allergic to sesame")
- Symptom: both answers recommended the quick vegetarian chilli (r005) and said "35 minutes total". DATA_SPEC's quick is 20 minutes or less, and two vegan recipes fit: silken tofu (r006, 5 min) and Syrian green beans (r007, 20 min).
- Evidence seen: the top 5 vegan chunks, with r005 among them.
- Gold chunk rank: not measured; retrieval had no time filter, so a quick recipe in the top 5 was luck.
- Cause of death: UNDER-RETRIEVAL (a constraint the user stated that no filter used). Found by the Codex review of the saved run: our "all 8 right" didn't compare "quick" with the time.
- Hypothesis: "quick" is a fact in the recipe files (`total_min`), so code can filter it like a diet.
- Fix and re-test: a question with "quick" (not "quick question") makes Jules fetch `retrieval.quick_top_k` (20) chunks, drop recipes over `corpus.quick_max_min` and keep `top_k`; Buzz's "what can I make" list drops them too. Re-test: the plain question gets the silken tofu (5 min). The sesame one failed differently: A13.

### A13: "I'm allergic to sesame. Any quick vegan dinner?" after the A12 fix
- Symptom: Jules had only the Syrian green beans and answered "Our files don't list any quick vegan dinners that are safe for your sesame allergy". Once that was fixed, the lead wrote "Since you have no sesame allergies, this dish fits perfectly".
- Evidence seen: r007's overview, ingredients and steps ("total 20 min", "Allergens: none listed").
- Gold chunk rank: 1 (0.736).
- Cause of death: LLM REASONING. The prompts showed the saved profile (no sesame) next to a user saying sesame, and nothing said the evidence was already filtered. With sesame saved in the profile, the same question went right.
- Hypothesis: say in the prompt what code already did.
- Fix and re-test: Jules's prompt gets a FILTERED block naming what code removed (this turn's allergens and ingredients, diet, quick), and every prompt shows an allergy said this turn (`leads.turn_profile`; display only, nothing saved). Re-test, typed and spoken: r007 cited, "contains no sesame". Still open: the lead calls it "a safe, vegan option" in its own words; PERSONAS keeps allergy wording to Lassiter's fixed table, and the final gate is still a stub (Willem).

## Experiment autopsies, 9 Dec

### A14: E5, thinking on, all 15 main queries  (run `20261209_1147_e5_thinking_on_answers`, 30 recipes, no judge)
- Symptom: 12 of 15 queries got no route; 7 of those answered with a fallback line ("The vision's blurry on that one") and 5 claimed the recipe wasn't in our files, which is wrong. Route exact 0.133 (baseline 0.40), section hit@3 0.133 (baseline 0.867), 375 s per answer (baseline 19 s), 13,533 tokens per answer (baseline 5,199). q_mo01 took 2,005 s.
- Evidence seen: none for the 12; retrieval never ran because nothing was routed.
- Gold chunk rank: not reached.
- Cause of death: ROUTING. 7 of the 12 used exactly 16,384 tokens: the router's reasoning filled the 8,192-token context, the JSON never came, and the one retry filled it again. The Ollama log shows router calls of 2–3 min and one of 30 min.
- Hypothesis: on `qwen3.5:4b` with `num_ctx` 8192, thinking spends the whole budget before the structured output.
- Fix and re-test: keep `runtime.thinking: false` (the default). Not re-run on the 41-recipe corpus: more recipes can't fix a router that never answers, and it costs ~2.5 h. Related, for Aarya: `ask_json` has no `num_predict` cap, so with thinking on a JSON call runs until the context is full (about 7,450 output tokens on a 720-token prompt). With thinking off that doesn't happen: the 17-min call of 9 Dec (run `20261209_1401_baseline_41r`, q_aa02) wrote only 78 tokens at 0.07 tokens/s (normal is about 40), a GPU stall on the laptop rather than a runaway.

### A15: E4, persona cards off, all 15 main queries  (runs `20261209_1401_baseline_41r` vs `20261209_1921_e4_cards_off_41r`, 41 recipes)
- Symptom: faithfulness 0.311 with cards, 0.485 without (11 of 15 judged in each run; Google 503s and timeouts left 4 blank, not the same 4). On the 9 queries judged in both runs: faithfulness 0.157 vs 0.426, context precision 0.627 vs 0.623, context recall 0.778 vs 0.778. Route exact 0.400 vs 0.333 and section hit@3 0.867 vs 0.800: the cards also go into the router's and the specialists' prompts (`leads.py`, `specialists.py`), so routing moved on q_aa05 and q_mo05.
- Evidence seen: retrieval is the same in both runs on the 9 shared queries; the answers differ. With cards, 14 of 15 answers name the team or a specialist ("converted ... and confirmed by [Woody]", "as noted by Jules"); without cards, 11 of 15 (count in `notebooks/04_ragas_eval.ipynb`), and they are shorter. q_aa03 went from 0.0 to 1.0: "The team has converted ... confirmed by [Woody]" vs "You need 28.2 oz of cherry tomatoes." q_mo04 0.66 vs 1.0: the card answer added "a pinch of salt".
- Gold chunk rank: unchanged between the runs (same retrieval).
- Cause of death: LLM REASONING (persona wording adds claims the evidence doesn't hold: who did what, small extra details). Faithfulness counts each one as unsupported.
- Catch: higher faithfulness isn't a better answer. Without cards, q_aa02 ("dal fry water in ml") is wrong: Jules said the recipe wasn't in our files, Woody and Henry converted 3 cups (the recipe says 2.5) to 709.8 ml, and the answer still scored 0.5 because the tool result supports 709.8. With cards it was right (591.5 ml) and scored 0.0 because of the credit line. Henry (grilling and fishing) answering a dal question is the coverage map going missing with the cards.
- Next: keep the cards on (coverage and routing need them) and stop the lead writing credits into `answer`; credits already have their own field and the scorer reads `answer` only. One change, one run: re-run E4's pair after that change, not before.

### A16: q_aa04 and q_mo03, a diet the user asks about becomes a filter  (run `20261209_1401_baseline_41r`; same on 30 recipes)
- Symptom: both answer "That recipe isn't in our files", and Madeleine adds that her pack isn't indexed. q_aa04: "A friend of mine can't have dairy. Is the shakshuka ok for them, and if not, what's the dairy in it?" (gold r018, the shakshuka). q_mo03: "I'm off gluten, what can I put on the silken tofu instead of soy sauce?" (gold r006 tips, expected route Woody). Both score 0 on all three Ragas metrics, and the gold section isn't in the top 5.
- Evidence seen: the router set `diet: ["dairy_free"]` and `diet: ["gluten_free"]`, and `turn_diets` passes the diet to `retrieve` as a hard filter (`specialists.py`). The shakshuka isn't dairy-free (feta) and the silken tofu isn't gluten-free (soy sauce), so the recipe the user named is the one the filter removes. The top 5 are other recipes' overviews (r042, r051, r046, ...; r044, r016, r017, ...).
- Gold chunk rank: not retrieved (filtered out before ranking).
- Cause of death: UNDER-RETRIEVAL, caused by ROUTING. A diet in a question about a named recipe is the thing to check, not a filter on what to look for; the filter is right for "any vegan dinner?" and wrong for "is the shakshuka OK for a vegan?". q_mo03 also goes to Madeleine (nutrition) instead of Woody's `substitute` tool.
- Hypothesis: when `recipe_hint` names a recipe, fetch it without the diet filter and let the overview's diet and allergen lines answer the question; keep the filter for open searches. Allergen filtering from the saved profile stays as it is (safety rule: code, never weakened).
- Fix and re-test: not done; `specialists.py` and the router are Aarya's. Re-test on q_aa04 and q_mo03, then the whole main suite (one change, one run).

### A17: coverage, Woody's pack, 0 of 14  (run `20261210_1259_coverage`)
- Symptom: no test passes; every subtopic is a hole. The router sent 10 of 14 to Woody (others went to Jules, Despereaux or Henry, and the emulsion question got no route).
- Evidence seen: recipe chunks only; no `lab-*` entry in any test's evidence.
- Gold chunk rank: not retrieved; the entries aren't in the index.
- Cause of death: MISSING KNOWLEDGE (process, not retrieval): all 122 pack entries have an empty `verified_by`, and `psychef.ingest` refuses unverified entries, so the knowledge collections are empty.
- Fix and re-test: a teammate checks each pack against its sources and fills `verified_by` / `verified_on` (not the author, not the AI), then `python -m psychef.ingest --strategy all` and `python -m eval.coverage_run`.
