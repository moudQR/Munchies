# One turn through the graph

For the Sat 12 walkthrough and the defense. Code: `src/psychef/graph.py` (wiring), `leads.py` (Shawn/Gus), `specialists.py` (every specialist), `numbers.py`. State shapes: `state.py`. Every switch named here is in `config.yaml`.

```mermaid
flowchart LR
    S([user text or voice]) --> T[turn_start] --> V[vick_gate] --> R[lead_route]
    R -- direct reply --> F[final_gate]
    R -- specialists --> D[dispatch]
    D -- "stage (Send, in parallel)" --> X[jules / woody / buzz / ...] --> D
    D -- queue empty --> A[lead_answer] --> F --> C[close_turn] --> E([answer + notes])
    T -- blocked --> C
    V -- blocked --> C
```

## 1. Node by node

| Node | Reads | Writes | Notes |
|---|---|---|---|
| `turn_start` | last message | `turn_id`, `lead`, `question`, `profile`, empty per-turn lists | Profile is reloaded every turn from Willem's `storage/profiles.db` (`profile.load_profile`). "Gus, take over" is matched by code. A voice turn on a hosted provider is blocked and its transcript replaced in the history. On a hosted provider a turn is also blocked while the real profile has anything in it (`runtime.synthetic_profile` is true only for the eval runners' test DBs). |
| `vick_gate` | question | `gate` or a cleaned `question`, `guard_events` | First the emergency check: "my throat is closing" gets Lassiter's fixed 112 line before any refusal or classifier. Then `vick.check` (port of Willem's notebook 02): length limit, unicode clean-up (invisible characters, mixed scripts), rule patterns on the cleaned, de-spaced, leetspeak and base64-decoded text, then the injection classifier on CPU, in overlapping 500-token windows. A block ends the turn with a fixed line; the model never sees it, not later as history either. If no classifier loads, every turn gets Vick's "scanner is down" line. A cleaned message replaces the raw one in the history. |
| `lead_route` | question, last turns, profile | `case` = specialists, args, reply, profile_change | One JSON call. No specialists → the reply is the answer (it may not carry a number), except on a food-safety question, which goes to Lassiter anyway. Code drops Jules from a pure substitution question (swap words, no recipe asked for) when Woody is routed, no dish is named and no recipe is active (`without_idle_jules`, A15). A profile change only becomes `pending_profile_change`. |
| `dispatch` | `case`, `queue`, notes | `queue`, `stage`, `done` | First visit plans the stages; later visits add handoffs. Ends when the queue is empty. |
| specialist nodes | state | `evidence`, `tool_events`, `notes`, maybe `active_recipe_id`, `pending_pantry_change` | All six share one skeleton (§3). Each stage runs in parallel with `Send`. |
| `lead_answer` | notes | `answer` = lead, flair, answer, credits; cleaned `notes` and `evidence` | `gates.safe_cards` first: card text is sanitised (no HTML, links or images), a card or retrieved chunk that names a profile allergen is dropped (Lassiter's own card excepted), and on a profile question Madeleine's card is the profile read from the database (saved rows only, not this turn's proposal). If Lassiter has a card, the answer is the cards as they are, his first, with no lead call: safety text only comes from fixed tables. Otherwise one JSON call, then code checks (§4). |
| `final_gate` | answer | `answer` with `warnings`, `gate` on a leak, `guard_events` | `gates.make_final_gate` (§4b). |
| `close_turn` | gate, answer | the AI message, counters | A blocked turn shows only the gate's fixed line: no notes, no card. A message Vick blocked is replaced in the history by a fixed placeholder. |

## 2. Dispatch rules (`plan_stages`, `with_jules`, `add_handoffs`)

- At most `routing.max_specialists` (4) per turn, handoffs included.
- A dish the user names that Jules hasn't resolved yet is a **new recipe**: Jules is added first and the old recipe is forgotten. Not when the user calls it *my* recipe ("my cake recipe is for a 20 cm tin"): that one isn't in our files (A20).
- Jules runs before Woody and Despereaux (they scale or adapt his recipe) and before Buzz when Buzz needs a recipe (shopping list, or a named dish); Buzz goes first for "what can I make".
- Everyone else runs in the same stage. A handoff in a note joins the queue if there is room.

## 3. Inside a specialist (`run_specialist`)

1. **Allergens** = saved allergies + intolerances + guests, plus an allergy said this turn (only the UI click saves it). **Diets** = saved diets + the router's `args.diet` + a diet said this turn (same rule). Each is mapped to an EU-14 key; one that maps to none (kiwi) excludes every recipe with that word in its title or ingredients, singular or plural. "Sesame and banana" counts as two.
2. **Retrieve** from its own collection with the diet and allergen filters (and `area` for Henry); drop chunks under `retrieval.min_score`. A "quick" search (not "quick question") fetches `retrieval.quick_top_k` and drops recipes over `corpus.quick_max_min` minutes. Buzz has no collection: the pantry server's resources are his evidence.
3. **Tools** (Woody, Despereaux, Henry, Buzz, Madeleine): Buzz only gets the tools for the routed `pantry_action`. Up to `routing.max_tool_rounds`. Code fills in `allergens`, and for a tool that takes a `diet` (`substitute`) the turn's strictest diet plus every diet's allergens; it refuses a `recipe_id` or `recipe_ids` that isn't a recipe found this turn and a `servings` the user didn't write as servings in this question or, on a follow-up about the same dish, the previous one (the router's CASE doesn't count), and an oven `temp` that isn't in the user's words or the evidence (A22), and turns `add_item`/`use_item` into a **proposal** instead of running it.
4. **Fixed lines from code**, no model call: a proposal ("Click Confirm and I'll ..."), an add/use with no proposal, a scaled recipe (copied from `scale_recipe`'s JSON, A17), Jules's "Found it in our files: ..." on a request that is only a shopping list or only a scale (not passed on to teammates), Jules's "... is in our files, but this turn's filters left it out: it isn't dairy free, it contains milk (feta)" when a dish the user named was removed by an allergy, diet or avoided ingredient (reasons from the recipe file and the allergen table, A24), a shopping list or a "what can I make" list (built from the tool's JSON, filtered by diet, quick and allergy; a list naming an excluded ingredient isn't handed out), a shopping list for an active recipe that no longer fits, server down, nothing found, collection not indexed.
5. Otherwise **one JSON call** (`flair, answer, sources, handoff`). A number not in the question, evidence, tool results or earlier notes gets one correction, then the fixed "numbers didn't match" line. Sources the model invents are dropped; a used tool it forgot to cite is cited for it only when the answer has a number the tool worked out. An answer left with no valid source becomes the desk's fixed line before anyone sees it. If that fixed line sits next to a tool that worked and the question has a number in it, the desk gets **one second look** at its tool results; the new answer replaces the give-up only when it states a number the tool worked out. Jules's prompt says which filters already ran (FILTERED), and every prompt shows an allergy or diet said this turn (not saved). An allergy or safety claim ("fits your allergy profile") gets one correction too; a claim that stays is cut sentence by sentence (A13).
6. **Jules** sets `active_recipe_id`: by title when the user named a dish, otherwise from his first cited recipe. Filler words in the router's name ("silken tofu **dish**", "the thin pancakes") don't count when titles are matched. Once code found the title, Jules's "That recipe isn't in our files" is replaced by "... is in our files, but I couldn't find that in it." (A24).

## 4. The lead's answer (`leads.answer`)

The lead rewrites the notes in its own voice, then code checks it. The user gets the notes as they are (`Name: note`) instead when:
- the turn has a pantry proposal, an add/use that made none, or a list built by code (the lead isn't even called);
- the lead says "nobody has it" next to a sourced note;
- the answer has a number the notes and question don't hold;
- it names a specialist who didn't work this turn;
- it makes an allergy or safety claim ("a safe, vegan option", A13).

In that notes list every note is shown, give-ups included, except Jules's "Found it" line next to a list built by code: he only found the recipe the list is built from (A20).

Credits list only specialists with a sourced note.

## 4b. The final gate (`gates.make_final_gate`, Willem's `lassiter.py` and `safety.py`)

1. **Leak check**: the canary (`guards.canary`, a marker in every system prompt) or any 8-word run from our prompts in the answer or any card → the whole turn is blocked with Vick's fixed line.
2. **Allergen scan** (`lassiter.find_violations`) over answer and flair, with the profile's allergens and their synonyms from `allergens.csv`. A compound item ("sesame and banana") is scanned part by part. Lines that code wrote (a "left out: contains peanuts" line, Buzz's refused shopping list rebuilt from the tool's own result) are trusted only when code can rebuild them exactly. A hit → one regenerate with the reason. The regenerated answer gets every check again (HTML, leak, allergens, numbers, safety claims); any failure → Lassiter's fixed fallback line.
3. **Food-safety turn**: with Lassiter routed, `lead_answer` already published the cards, so this is the backstop for any other safety-worded question. An answer that says "yes / it's fine / you can eat it" is replaced by the cards.
4. **Warnings**, written by code: an allergy warning when the question names something on the profile (the part of a message that only states an allergy, "I have a peanut allergy", is skipped, decided by code), and the safety rules triggered by the question, the answer or the cited evidence. The app shows them as Lassiter's lines under the answer and speaks them. A one-time session notice per thread. If the gate changed a direct reply, `case.reply` is changed too, so the Case file tab shows what was published.
5. Every step adds a `guard_events` row (layer, check, verdict, ms) for the Guards tab and for E11.

## 5. What code guarantees, and what only the prompt asks

| In code (tested) | Only in the prompt |
|---|---|
| allergen filters in retrieval and every pantry tool; the profile changes only by a UI click | tone, catchphrases, persona voice |
| pantry writes run only from Confirm, for the proposal the user saw | how a specialist phrases its note |
| numbers in notes and answers come from tools, evidence or the question (by value, not unit) | which specialist the router picks (E3 measures it) |
| recipe ids only from this turn's search; servings only as the user said them, filled in when they said one; an oven temperature only from the user or the evidence; `substitute` results, knowledge chunks and pantry aliases checked against allergies outside the EU 14 | staying inside a coverage map |
| allergy or safety claims in model text: one correction, then cut; the lead's falls back to the cards (a pattern list, so not complete) | that a desk leaves a teammate's part alone ("leave the list out") |
| Vick's input block, the canary and prompt-fragment leak check, the final allergen scan with one regenerate then a fixed line, Lassiter's rule texts and warnings, HTML and links stripped from cards | that the lead doesn't name teammates in the answer (credits go in `credits`, E4) |
| shopping lists, "what can I make" lists and scaled recipes are copied from the tool's JSON | |
| a voice transcript, and every later turn of its thread, only goes to Ollama on 127.0.0.1: this laptop's, or our GPU server's through an SSH tunnel (D21); no proxy, no `-cloud` model | |

Never call it jailbreak-proof: quote Mr. Yang's measured attack success rate when it exists.

## 6. The two click paths

- **Profile chip**: `pending_profile_change` (with an `id` and `source` chat or voice) → app Confirm → `graph.apply_profile_change(thread_id, id)` confirms exactly that proposal (`close_turn` wrote it with Willem's `profile.propose`; a guest's under `local/case/<thread>`) through `graph.resolve_profile_proposal`, and clears the chip only once the confirm went through (a compound allergy is one row, scanned part by part); Cancel → `graph.drop_profile_proposal(thread_id, id)`. A click for an older proposal saves and clears nothing. Chat can only add: removing is `profile.remove_via_settings`, called only from the profile panel's Save.
- **Pantry**: `pending_pantry_change` (with an `id`) → app Confirm → `graph.apply_pantry_change(thread_id, id)` runs exactly those calls on the pantry server; Cancel → `graph.drop_pantry_change(thread_id, id)`. A click for an older proposal does nothing.

## 7. When a turn goes wrong

Run it again with `python eval/demo_check.py` (or `graph.run_specialist(name, question, profile, args)` for one desk), look at the notes, `tool_events` and `case`, then follow the tree in `docs/EVAL_SPEC.md` §6 and log it in `eval/ERROR_LOG.md`. Don't put `run_id` in the graph's metadata (CLAUDE.md).
