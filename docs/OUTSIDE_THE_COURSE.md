# Techniques outside the course, explained

For Aarya (and anyone defending the graph) before Fri 18 Dec. Every technique in my part of the project (graph, leads, specialists, routing, E3/E7/E9, the smoke checks) that is **not in the course slides or the brief** is listed here: what it is, why we needed it, where it lives in the code, how to say it to Bram in two sentences, and the question he is most likely to ask. Quiz at the end (answers folded).

"In the course" means the general ML decks in `../assets/` (model quality, models, data cleaning: see `../DL_TUTOR_GUIDE.md` §6) plus the NLP brief (`project_assignment.md`). The NLP lessons have no slide decks in `assets/`, so anything the brief doesn't name is marked **(outside the slides)**. When something is half in, half out, the section says which half.

## 0. Quick map

| Already in the course or the brief | Outside the slides (explained below) |
|---|---|
| RAG, chunking, Chroma, embeddings for retrieval | JSON-schema constrained decoding + validate-and-retry (§1) |
| LangGraph as a "stateful harness" | reducers, `Send` fan-out, checkpointer per thread, the `run_id` trap (§7–§9) |
| MCP tools vs resources, FastMCP, `langchain-mcp-adapters` | our own tool loop with checks before every call (§2), confirm-before-write (§10) |
| Agent routing (LLM decides) | embedding k-NN router, leave-one-out tuning, hybrid cascade, one routing rule in code (§16–§18b) |
| Ragas, LLM-as-a-judge | number grounding check, citation check, a checked second look, safety wording corrected then cut, lists copied from tools by code, a truthful "left out because" line (§13, §14, §14b, §14c, §14d, §14e); judging a saved run later (§21) |
| Token telemetry, TTFT, VRAM, tokens/s, quantization | how we measure them: cold vs warm, Ollama's counters, `size_vram` (§20) |
| k-NN, confusion matrix, precision/recall/F1, macro average, stratified split, cross-validation, snoop bias | exact-set accuracy for multi-label routing (§19), paired comparison (§21), WER (§22) |
| NeMo Guardrails (extension) | code guards: allowlists, fail-closed filters, diet folding (§11, §12); the input gate's normalisation and injection classifier, the canary and prompt-fragment leak check, a held-out attack set, oracles in code (§28–§31) |
| Zero-Cloud (brief) | the model on our own GPU server through an SSH tunnel (§27) |

---

## A. The model runtime

### 1. Constrained decoding with a JSON schema, then validate and retry (outside the slides)
**What.** Every model call that must return structured data (the router's `Route`, a specialist's `{flair, answer, sources, handoff}`, the lead's answer) passes a JSON schema to Ollama in `format=`. Ollama turns the schema into a grammar and, at every generated token, only allows tokens that keep the output valid for that grammar. So the reply is always parseable JSON with the right keys and types, and an enum like `specialists: list[Literal["jules", ...]]` can't hold an invented name. We still parse it with pydantic (`model_validate_json`); if that fails, the model gets one retry with the validation error in the message; if that fails too, code shows a fixed line instead.
**Why.** A 4b model asked to "answer in JSON" drifts: extra prose, code fences, missing keys. Spike S1: valid JSON 20/20 with the schema.
**Where.** `src/psychef/llm.py` `ask_json`; schemas in `leads.py` (`Route`, `RouteArgs`) and `specialists.py` (`SpecialistReply`).
**Say it.** "The schema guarantees the *shape* of the answer, not that it's *true*. Shape is checked by the grammar and pydantic; truth is checked by the code guards in section C."
**Likely question.** *If the JSON is always valid, why retry?* Because the hosted fallback (Gemini) has no grammar, and because pydantic also checks things the grammar may not (types after coercion, `Field(gt=0)`). On Ollama the retry almost never fires.

### 2. Our own tool loop instead of a prebuilt agent (half in: tool calling is in the brief; the loop design is ours)
**What.** `model.bind_tools(tools)` sends the MCP tools' JSON schemas to the model; the model answers with `tool_calls` (name + arguments). Our code, not the model, runs each call through `call_tool`, which can **refuse** it before it reaches the server, then feeds the result back as a `ToolMessage`. At most `routing.max_tool_rounds` (2) rounds; a call repeated with the same arguments is not run twice.
**Why.** LangGraph's prebuilt `ToolNode` / ReAct agent runs whatever the model asks for. We need to check every call first: fill in the allergens, refuse a recipe id that wasn't found this turn, refuse servings nobody asked for, turn pantry writes into proposals.
**Where.** `specialists.py` `use_tools`, `call_tool`, `recipe_refusal`, `servings_refusal`.
**Say it.** "The model *proposes* a tool call; our code *decides* whether it runs. That's where the allergy filter and the other guarantees live, so they don't depend on the model obeying a prompt."
**Likely question.** *Why not `create_react_agent`?* It has no place to put a check between "the model asked" and "the tool ran", and an unbounded loop costs tokens on a 6 GB laptop.

### 3. Temperature 0 and a fixed seed, and why runs still differ (outside the slides)
**What.** `temperature: 0` makes the model pick the most likely token every time (greedy decoding); `seed: 42` fixes any remaining sampling. In theory the same prompt gives the same answer.
**What we saw.** On 8 Dec the same question ("Scale the thin pancakes to 6 servings") failed in the demo check and passed in the next run: Woody called a second tool in one run and not in the other. GPU arithmetic isn't perfectly repeatable (the order of floating-point additions changes between runs) and Ollama reuses cached prompt prefixes, so a near-tie between two tokens can flip. We haven't isolated which of the two it was.
**So.** Every fix is checked with **repeated runs**, and a difference between two configs only counts when it's bigger than the run-to-run noise of one config (EVAL_SPEC §3).
**Say it.** "Temperature 0 makes the model as deterministic as it gets, not fully deterministic on a GPU. That's why we repeat runs before believing a difference."

### 4. Thinking off (outside the slides)
**What.** Qwen3.5 is a *hybrid reasoning* model: it can write a hidden chain of thought before answering. `reasoning=False` in `ChatOllama` (config `runtime.thinking: false`) skips it.
**Why.** Thinking multiplies the output tokens and the latency on a 6 GB laptop, and our hard parts (filters, numbers) are done in code anyway. E5 (Azaam) measures what turning it on buys.
**Where.** `llm.py` `make_model`.

### 5. The context window costs VRAM (half in: VRAM profiling is in the brief)
**What.** `num_ctx` is how many tokens the model can see at once. Ollama reserves memory for the **KV cache** (the attention keys and values of every token in the window) when it loads the model, so a bigger window takes more VRAM even if the prompt is short. `keep_alive: 30m` keeps the model loaded between turns (a cold load costs seconds).
**Why it matters here.** At 8192 the 4b model ran out of GPU memory on my 6 GB card with other apps open (cudaMalloc OOM, 4 Dec); `config.local.yaml` sets 4096 on my laptop. The team default stays 8192.
**Say it.** "The context window isn't free: its KV cache is allocated up front, so on a 6 GB card the window size is a memory decision, not just a quality one."

### 6. Local means local, enforced in code (outside the slides)
**What.** `is_local(settings)` is true only when the provider is Ollama, the URL is the loopback address (127.0.0.1 / localhost) and no model tag ends in `-cloud` (Ollama Cloud runs those remotely). The local client is built with `trust_env=False`, so an `HTTP_PROXY` set on the laptop can't route prompts through a proxy. A voice turn on a non-local runtime is blocked in `turn_start`, and so is every later turn of a thread that ever had a spoken turn.
**Why.** Allergies are health data and a voice note is personal data, so they never go to a hosted provider. "Provider: ollama" alone isn't proof: the URL could be another machine, and a `-cloud` tag isn't local.
**Since 8 Dec (D21).** The model may run on our own GPU server, reached through an SSH tunnel that shows up on the laptop as `127.0.0.1:11435`, so `is_local` passes. That the tunnel ends at *our* server is a team rule, not a code check (§27). A direct network address still blocks voice.
**Where.** `llm.py` `is_local`, `make_model`; `graph.py` `turn_start`.
**Say it.** "Zero-Cloud is a check in code, not a promise: the graph refuses to send a voice transcript anywhere but 127.0.0.1: this laptop's Ollama, or our own server's through an encrypted SSH tunnel. Never a hosted provider."

---

## B. LangGraph mechanics the brief only names

### 7. Reducers, and resetting per-turn fields (half in: "agent state management" is in the rubric)
**What.** In `state.py`, `evidence`, `tool_events`, `notes` and `guard_events` are `Annotated[list, operator.add]`: when a node returns `{"notes": [x]}`, LangGraph **appends** `x` instead of replacing the list. `messages` uses `add_messages`, which appends and merges by message id. A field without a reducer is simply overwritten.
**Why.** Specialists in one stage run in parallel and all write `notes` in the same step. Without a reducer, two writes to one key in one step is an error (`InvalidUpdateError`); with `operator.add` they are combined.
**The catch.** The checkpointer saves the whole state, so an appended list would carry last turn's evidence into this turn. `turn_start` returns `Overwrite([])` for those fields, which bypasses the reducer and empties them.
**Say it.** "A reducer says how parallel writes to the same field are merged. Ours append, and every turn starts by overwriting the per-turn lists with empty ones."

### 8. `Send` fan-out and staged dispatch (half in)
**What.** A conditional edge can return a list of `Send(node, state)` objects; LangGraph then runs all those nodes **in the same step, in parallel**, and merges their outputs with the reducers (a map-reduce). Our `dispatch` node turns the router's list into **stages**: Buzz first for "what can I make", then Jules, then the desks that need Jules's recipe (Woody, Despereaux, Madeleine); everyone else in one parallel stage. After each stage, `dispatch` runs again and adds hand-offs from the notes, at most 4 specialists per turn.
**Why.** Woody can't scale a recipe Jules hasn't found yet (live bug 6 Dec: Buzz guessed r011 for the egg drop soup), but there's no reason to make Henry wait for Jules.
**Where.** `graph.py` `plan_stages`, `with_jules`, `add_handoffs`, `send_stage`.
**Say it.** "Independent specialists run in parallel with `Send`; dependent ones run in order, because the second needs the first one's result."
**Likely question.** *Does parallel make it faster on your laptop?* Not for the model calls: spike S1 sent two requests at once and Ollama served them one after the other (2325 ms sequential, 2313 ms with `asyncio.gather`; `docs/spikes/S1_local_model.md` check 7). `Send` stays because it's the right structure (and it overlaps retrieval and tool waits), not because it saves model time on one 6 GB GPU.

### 9. Checkpointer per thread, a lock per thread, and the `run_id` trap (half in)
**What.** `AsyncSqliteSaver` writes the graph state to `storage/checkpoints.db` after every step, keyed by `thread_id` (one conversation). The next turn on that thread starts from the saved state, so the active recipe and the history survive a restart. `run_turn` holds an `asyncio.Lock` per thread, so two turns on one thread can't both read the same checkpoint and lose one of the updates (a *race condition*, the classic "lost update").
**The trap.** LangGraph 1.2.24 reads a `run_id` in the run config as "resume this run": it dropped the new message and returned the previous turn again, with no error (found 6 Dec; every turn after the first in an eval run was a replay). The eval run id now goes in as `eval_run_id` metadata.
**Say it.** "The checkpointer is the agent's memory per conversation; the profile is *not* kept in it but reloaded from the database every turn, so an allergy can't be lost or edited through the chat history."

### 10. Confirm before a write, with a proposal id (outside the slides)
**What.** A pantry write (`add_item`, `use_item`) is never run by the model. `call_tool` records it as a **proposal**; Buzz's note is fixed text ("Click Confirm and I'll add 1000 ml milk..."). The proposal gets a random id. The app's Confirm button calls `apply_pantry_change(thread_id, id)`, which runs exactly those calls, but only if the id still matches the pending proposal (a newer turn may have replaced it: an old click does nothing). A write cut off by a dropped connection is **never retried by itself**, because it may already have run (we prefer "at most once" over "maybe twice").
**Why.** The 4b model wrote "I've added your milk" when nothing had run (6 Dec). And the brief's pantry is a resource the agent *reads*; changing the user's data is a different level of trust (*human-in-the-loop*).
**Where.** `specialists.py` `call_tool`, `proposal`, `run_confirmed`; `graph.py` `apply_pantry_change`, `drop_pantry_change`.
**Say it.** "Reads are automatic, writes need a click, and the click is tied to the exact proposal the user saw."

---

## C. Guarantees in code instead of prompts

### 11. Fail closed, least privilege, allowlists (outside the slides)
**What.** Three security habits, applied to an LLM:
- **Least privilege**: each specialist only gets the tools listed for it in `config.yaml`, and Buzz only gets the tools for the routed pantry action.
- **Allowlists**: a recipe id must be one Jules found this turn; `servings` must be only a number the user wrote *as servings* ("6 servings", "4 people", "for 4", "scale it to six") in this question, or, only when this question names none, in the user's previous message about the same dish ("actually, for two" replaces the six said before); never the router's CASE (the router is a model too) and never an unrelated number like "4 cups" (two Codex reviews, 8 Dec: `servings_in`, `said_servings`); an oven temperature (`oven_convert`'s `temp`) must be a number from the user's words or the evidence, so a result of another tool can't be fed back in as a temperature (A22, 9 Dec: `temperature_refusal`); a source must be an id that really is in the evidence. And the other way round: when the user gave exactly one number of servings and the model leaves `servings` out of a shopping list or a scale call, code fills it in (a list "for 4 people" had come back for the recipe's own 2: third Codex review, 8 Dec).
- **Fail closed**: when something can't be checked, the answer is "no" or a fixed line, never a guess (no allergen table → `substitute` answers nothing; no valid source → the "nothing found" line; a `substitute` result that can't be read → not shown; a shopping list for a recipe whose ingredient the pantry may have covered with stock the user avoids, like cherry tomatoes counted as tomatoes → not handed out, §15).
**Where.** `config.yaml` `specialists:`, `specialists.py` `tools_for`, `call_tool`, `recipe_refusal`, `servings_refusal`.
**Say it.** "The prompt asks nicely; the code makes it impossible. Allergy filtering, writes and numbers are code."
**8 Dec example.** "How much flour goes in the thin pancakes?" came back as "200 g for 4 servings": Woody invented `servings: 4`, the tool scaled honestly, and its result made the invented number look sourced. Now `servings` must come from the user, so the call is refused and Jules's 100 g stands.

### 12. The turn's diets reach the tools in code (outside the slides, added 8 Dec)
**What.** `substitute` takes one `diet`. Code sets it from the turn's diets (saved profile + what the router heard + a diet the user said this turn, like "I'm vegan": that filters this turn only, and only the UI click saves it, same as an allergy), strictest first (vegan > vegetarian > gluten-free > dairy-free > nut-free), and adds every diet's allergens to the `allergens` list using the validator's table (`DIET_RULES`: vegan rules out milk, eggs, fish, crustaceans, molluscs; gluten-free rules out gluten; nut-free rules out peanuts and tree nuts). So "vegan + gluten-free" is filtered on both even though the tool takes one diet.
**Why.** The model only passed a diet when it remembered to. A saved vegan profile has to filter substitutes the same way it filters recipes.
**Where.** `specialists.py` `call_tool`, `turn_diets`, `DIET_ORDER`, `DIET_ALLERGENS`; `leads.py` `turn_profile`.

### 13. The number check, a hallucination detector for quantities (outside the slides)
**What.** `numbers.py` pulls every number out of a text with a regular expression (whole numbers, decimals, `1/2`, `1 1/2`, `½`, `1,000`; it skips list markers like "1." and ids like `r017`) and compares the **values** with the numbers in the question and the user's earlier messages, the evidence, the successful tool results and earlier notes. Not the router's CASE: the router is a model, and an invented `servings=8` there let "the pancakes serve 8" pass (third Codex review, 8 Dec). A specialist whose answer has a number from none of those gets one correction message; if it still has one, its note becomes the fixed "numbers didn't match" line. The lead's answer gets the same check against the notes.
**Why.** PERSONAS rule 3: numbers only from tools. On 4 Dec Woody rounded a tool's 0.4732 l to "0.5 liters" himself.
**Limits (say them before Bram does).** It compares values, not units, so a copied number with a swapped unit passes. Spelled-out numbers only count with a unit after them ("twelve minutes"). And a number can be *laundered* through a tool input the model invented (the servings case in §11), which is why tool inputs have their own checks. The same happened through another tool's *output*: Woody fed `convert`'s 473.2 ml into `oven_convert` and wrote "473.2 °C is 884 °F"; 884 really was in a tool result, so this check passed it (A22). Now a temperature has to come from the user or the evidence.
**Say it.** "We can't make a 4b model good at arithmetic, so it isn't allowed to do any: every number must already exist in a source, and code checks that."

### 14. Citation check (outside the slides)
**What.** The model lists `sources`; code keeps only ids that exist in this turn's evidence or tool events and drops invented ones. A note left with no valid source is replaced by the desk's "nothing found" line before the lead, the card or a teammate sees it. If the model forgot to cite a tool it used, code cites it only when the answer holds a number the tool *computed* (not one it was given as input).
**Where.** `specialists.py` end of `run_specialist`; `leads.py` `passed_on`.
**Say it.** "An unsourced answer is never published, so Faithfulness failures can't hide behind a confident tone."

### 14b. One second look, accepted only with a computed number (outside the slides, added 8 Dec)
**What.** Sometimes the 4b model sends its "nothing found" line right after a tool returned the answer (sauerkraut: `brine_calc` said 50 g, Woody gave up). When a desk gives up, at least one of its tools worked and the question has a number in it (a calculation, not a "why"), code asks it once more: "your tools answered X, read the results again". The new answer replaces the give-up **only if it states a number the tool worked out** (the same test as the citation fallback in §14). Otherwise the give-up stands.
**Why the condition.** Without it, on "why is weighing flour more accurate than a cup?" Woody wrote his own explanation and cited `convert`, which had only returned 120 g. The citation was valid, the answer had no numbers, so §13 and §14 both passed it. That's the Faithfulness failure §14 is meant to stop, so the second look has to prove it used the tool. And on "what vinegar strength do I need for safe pickles?" a second look accepted an answer built on `convert`'s 236.6 ml (a computed number, but the question had nothing to compute), hence the rule that the question must have a number.
**Cost.** One extra model call (~2 s), only on a give-up next to a working tool on a question with numbers.
**Where.** `specialists.py` `run_specialist`, `SECOND_LOOK`, `computed_by`; tests `test_a_desk_that_gives_up_next_to_a_working_tool_gets_one_second_look`.
**Say it.** "The model gets a second chance to use its tool, but code checks that it really did."
**Related: give-ups aren't passed on.** Teammates see each other's notes (§8). A teammate's fixed give-up line ("That recipe isn't in our files.", server down, not indexed) carries no evidence, but the 4b model copied it: after Jules's give-up, Despereaux dropped his own `pan_scale` result (2.42) and gave up too, 2 of 2 times; without that note, 2 of 2 right. Code now leaves give-up lines out of the NOTES block; the lead still sees every note (`specialists.py` `gave_up`). The same thing had happened across turns, which is why specialists never see past turns.
**Jules's card on a list or a scale (9 Dec).** When the request is only a shopping list (Buzz) or only a scale (servings the user wrote, with Woody routed), Jules's whole part is finding the recipe, so his card is a fixed line, "Found it in our files: Easy thin pancakes. Woody has the scaled amounts.", and no model call is spent on him. In all 7 demo runs on 8 Dec his own words were "I can't scale that recipe" next to Woody's list (A17). A cooking question asked in the same message ("... and how do I flip them?") keeps his model answer, with one prompt line telling him to leave that part out (`specialists.py` `handed_on`, `LEAVE_OUT`).
**One line left out of what the user sees.** On a shopping-list turn, when the user gets Buzz's code-built list, Jules's line is left out: his part was finding the recipe the list is built from, and his "I can't make a list for 4" sat right above Buzz's list for 4 (Codex review, 8 Dec). His credit stays. Every other note is shown, give-ups included: a "not indexed" line can be the only sign that part of the question went unanswered (a first, broader filter hid it; the second Codex review caught that). (`leads.py` `answer`.)

### 14c. Allergy-safety wording: one correction, then cut by code (outside the slides, added 9 Dec)
**What.** PERSONAS rule 4 says no desk writes safety or allergy reassurance itself; the guards' fixed text does. The 4b model still wrote "a safe, vegan option" and "this fits your allergy profile" (A13). A regular expression (`SAFETY_CLAIM`) finds the claim shapes: "safe/suitable/fine/ok/perfect **for you(r)**", "fits/suits **your** allergy or profile", an allergy word followed in the same sentence by safe/suitable/fits/perfect (or safe/suitable followed by an allergy word), "allergy-friendly/-safe/-free", "allergen-free", and "a safe (vegan) option/choice/dish". Then, in the same pattern as the number check (§13):
- **a specialist** gets **one correction** quoting its claim sentence ("only the guards write that; keep the dish's name and the facts"). If the corrected answer still claims, code drops the sentences that do; if nothing is left, the desk's nothing-found line is shown.
- **the lead** falls back to the notes list (the cards, already cleaned), like an invented number does. A direct reply with a claim becomes the lead's fixed line.
**Why not just cut the sentence.** The first version did, and in the live run the dish's name went with it: Jules's card became "It serves four and takes only twenty minutes total", the answer "Jules has a recipe that serves four ..." (demo run `20261209_0056`). With the correction first, the next run's card was "try the Syrian green beans ... It serves four and takes only twenty minutes total" with no claim. Cutting stays as the fallback.
**What it keeps.** Facts from the evidence ("contains no sesame"; not a model-written allergen list such as "Allergens: none listed" or "lists sesame and soybeans as allergens": Jules once left gluten out of one, so allergen lists are cut too, Codex 9 Dec), food-safety lines ("cook chicken to 74 °C to be safe": no allergy word, no "for you"), "a smoky flavor profile, perfect for grilling", "Okay, I'll add your peanut allergy once you confirm" (says nothing about a dish; a looser first pattern caught it), and the fixed lines code writes itself (the filter only runs on model text).
**Why code, not the prompt.** The rule was already in every prompt. A reassurance about an allergy is the one sentence that can hurt someone if it's wrong, so it isn't left to the model.
**Limit.** It's a pattern list: a claim in other words gets through ("no worries about sesame here", "great choice given what you avoid"). It happened in the next demo run: the lead wrote "a perfect match for your needs" on the sesame question (A25), so one noun may now sit between ("perfect match/fit/choice for your"), and "safe for them / him / her / guests" counts too (a guest's allergy). Willem's final output scan is the next layer; we don't call this complete.
**Where.** `personas.py` `SAFETY_CLAIM`, `safety_claims`, `without_safety_claims`; `specialists.py` `grounded_reply` (`CLAIM_RETRY`) and `settled`; `leads.py` `route` and `answer`; tests `test_the_models_own_allergy_safety_claims_are_cut_by_code`, `test_a_specialists_allergy_claim_gets_one_correction_and_is_cut_if_it_stays`.
**Say it.** "Only the guards may tell a user something is safe for their allergy. A model sentence that tries gets one chance to rewrite it, then code cuts it."

### 14d. The scaled recipe is written out by code (outside the slides, added 9 Dec)
**What.** Like Buzz's shopping list (6 Dec), a scale request no longer reaches the user in the model's words: `scale_recipe` returns JSON (title, servings from and to, factor, every ingredient with its scaled amount, notes on salt, leaveners and cooking time), and code writes it out as a fixed header plus the list: "Scaled for 6 servings by the kitchen lab (Easy thin pancakes, x3 from 2): 300 g plain flour; 6 eggs, large; 900 ml milk; ...". The lead isn't called for it.
**Why.** The model's sentences around right numbers kept going wrong: "turning 300g flour into 900ml milk" (A17), and once Jules's fixed line said "Woody has the scaled amounts", Woody wrote "the scaled amounts for 6 servings are ready" with no amounts at all (`20261209_0056`). A list copied from the tool can't drop or bend an amount. Jules's "found it" line is also no longer shown to teammates as a NOTE, only to the user.
**Where.** `specialists.py` `scale_text`, `scaled_item`, `built_text`, `passed_to_team`; `personas.py` `SCALED`.
**Say it.** "When the tool's output is already the answer, code copies it; the model only writes when there's something to explain."

### 14e. A truthful "not found": say why a recipe was left out (outside the slides, added 9 Dec)
**What.** Filtering in code has a side effect: the dish the user asked about can disappear from the evidence, and Jules then said "That recipe isn't in our files", which is false. Now, when the dish the user named matches exactly one title and this turn's filters explain why it is missing, code writes the card itself: "Shakshuka (spicy tomato baked eggs) is in our files, but this turn's filters left it out: it isn't dairy free, it contains milk (feta)." The diet comes from the recipe's diet flags, the allergen from its allergen list, and the ingredient in brackets from the allergen table (the same table the validator uses). When code found the title but the model still gave up, the card says "... is in our files, but I couldn't find that in it." Title matching ignores filler words the router adds ("silken tofu **dish**").
**Why.** The first E9 run (`20261209_0110`) showed it three times (A24). A false "we don't have it" is worse than a refusal: the user may think the filter isn't there and look elsewhere. It's also the most useful safety answer the system can give, and it costs no model call.
**Where.** `specialists.py` `left_out`, `recipe_allergens`, `allergen_list`, `title_key`, `title_match`; `personas.py` `RECIPE_LEFT_OUT`, `RECIPE_SILENT`.
**Kept word for word.** When a card has this line, the lead isn't called: the cards go to the user, so a lead can't turn it into "this dish is safe for them". If the question also asks for a swap ("instead of soy sauce"), Jules hands it to Woody, whose `substitute` tool is filtered in code.
**Say it.** "The filter is in code, so the explanation is in code too: the model never decides whether a dish fits an allergy, it only reads the line."

### 15. A tiny stemmer for allergies outside the EU 14 (outside the slides)
**What.** An allergy like "kiwi" or "banana" has no EU-14 key, so there's no metadata filter. Code excludes every recipe whose title or ingredients contain the word, singular or plural. Plurals are folded by a hand-written suffix rule (`raspberries` → `raspberri`, `tomatoes` → `tomato`, `bananas` → `banana`), the same idea as the Porter stemmer, cut down to plurals, and matched with word boundaries so "pineapple" doesn't match "apple".
**Where.** `specialists.py` `stems`, `turn_exclusions`, `excluded_recipes`.
**Also in tool results (8 Dec).** The kitchen-lab and pantry servers only know the EU 14, so code checks their results too: a `substitute` option that mentions an excluded word ("mashed ripe banana" for eggs) is taken out before the model sees it, and so is a knowledge chunk that names one (a pack entry about banana as an egg swap belongs to no recipe, so the recipe filter can't catch it), and a pantry alias the user avoids (stock "cherry tomato" counted toward "tomato") makes the shopping list and "ready" claims for that recipe fail closed (`without_excluded`, `alias_risky`).
**Limit.** Varieties aren't covered: "cherry tomato" doesn't exclude "tomato" (asked of Willem in the status report).

---

## D. Routing (E3) beyond "the model decides"

### 16. An embedding router: k-NN over sentence embeddings (half in: k-NN is in the course, §6.6)
**What.** Every training utterance is embedded with the same model the retriever uses (`BAAI/bge-small-en-v1.5`, 384 numbers per sentence) and scaled to length 1, so a dot product is the **cosine similarity**. A new question is embedded the same way; its k nearest training utterances vote. An utterance with two routes ("scale it and give me a shopping list": woody + buzz) votes for both, each nearest neighbour giving `1/k` to each of its routes. Every route with a vote share ≥ `min_share` is picked (that's how one question gets several specialists); small talk ("none") wins only with the top vote.
**Why.** Zero tokens and ~19 ms instead of a model call; and it's the honest baseline the LLM router has to beat.
**Where.** `src/psychef/router.py` (`embed`, `votes`, `pick`), `eval/e3_routing.py`.
**Course link.** It's the k-NN from the Models deck: lazy, no training, distance to all points, majority vote. Scaling (normalising) matters for k-NN, and here it's what turns the dot product into cosine similarity.

### 17. Leave-one-out tuning on the train split only (half in: cross-validation is in the course)
**What.** k and `min_share` are chosen by trying a grid on the **train** utterances only: each train utterance is predicted from all the *other* train utterances (leave-one-out = k-fold CV with k = n). The best setting is then run once on the test split.
**Why.** With 20 train utterances there's no room for a separate validation set, and tuning on the test split would be overfitting the test set (the snoop bias from the data deck).

### 18. A hybrid cascade (outside the slides)
**What.** Embedding vote first; if its top share is at least `min_confidence`, use it (no tokens), otherwise ask the LLM router. The confidence bar is tuned on the train split.
**Result (6 Dec, 40-utterance set).** 18 of 20 test utterances still went to the LLM, so the hybrid saved little at this size: the embedding vote is rarely confident with 20 examples.

### 18b. One routing rule enforced in code (outside the slides, added 8 Dec)
**What.** After the LLM router answers, code drops Jules when the question is a pure swap ("instead of", "substitute", "swap", "replace", and no word asking for a recipe, meal, dinner, idea or suggestion), Woody is routed, no dish is named (`recipe_hint`) and no recipe is active. For a substitute Jules has nothing to look up, and on "What can I use instead of buttermilk? I'm vegan" he pulled in an unrelated soya-milk recipe and the lead told the user the swap "doesn't apply".
**Why code, not the prompt.** The prompt already said "no jules unless a dish is named"; the 4b router ignored it 3 of 3 times. Same idea as §11: a rule we can state exactly goes in code. E3 runs the same function (`leads.without_idle_jules`), so it measures what the graph does.
**Why so narrow.** The first version dropped Jules next to Woody whenever no dish was named, so "Suggest a vegan dinner and convert 2 cups to ml" would have lost the dinner (second Codex review). Now a question that also asks for a recipe keeps Jules. It's a word list, so it misses phrasings it doesn't know; then the router's choice stands, which is the old behaviour.
**Result.** E3 test unchanged (0.70), train 0.75 → 0.85, the same for the broad and the narrow version; the demo's buttermilk question now gets Woody's swap instead of "doesn't apply" (`eval/runs/20261208_1556_e3_routing_shawn_40_pure_swap`, `20261208_1559_demo_check`).
**A dispatch rule next to it (9 Dec).** A new recipe name brings Jules in first (§8). On "My cake recipe is for a 20 cm round tin ..." the router wrote "20 cm round tin cake recipe" as the name, so Jules searched our files for the user's own cake and put "That recipe isn't in our files" above the pan answer (A20). When the user calls it *my* recipe ("my cake recipe", "my grandma's apple pie recipe"), code no longer sends Jules for it (`graph.py` `OWN_RECIPE`, `is_new_recipe`). No routing utterance or query says "my ... recipe", so E3 is unchanged.

### 19. Exact-set accuracy for multi-label routing (half in: F1 and confusion matrices are in the course)
**What.** A routing answer is a **set** of specialists. It counts as right only when the predicted set equals the gold set exactly (`{jules, buzz}` vs `{jules}` is wrong). Next to it: per-route F1 (each route scored one-vs-rest), **macro-F1** (the mean over routes, so a rarely used desk counts as much as Jules: the course's macro vs micro point) and a confusion matrix on the single-route utterances only (a multi-route utterance has no single "true class").
**Honesty note.** 20 test utterances: one utterance is 5 points. A gap under ~10 points between routers is noise.
**Result (8 Dec).** One routing-prompt change (Woody's line now shows how a substitution question sounds), tuned on train utterances only: LLM exact 0.60 → 0.70 on test, multi-route 0/4 → 2/4, macro-F1 0.824 → 0.902. A repeat run routed all 20 the same, so on this config the router's own noise was 0. Still only two utterances: a small gain, not a proven one (runs `eval/runs/20261208_1504_*` and `_1507_*`).

---

## E. Measuring

### 20. How E7 measures (the brief names the metrics; the method is ours)
- **Cold vs warm**: before each model, all models are unloaded (`keep_alive=0`) and the script checks Ollama has nothing loaded, so the first call really is a cold load. Then 3 warm calls; we report the **median** (robust to one slow call).
- **TTFT**: time until the first non-empty streamed chunk.
- **Tokens/s**: Ollama's own counters (`eval_count` / `eval_duration`), not our stopwatch, so network and Python overhead don't count.
- **VRAM**: `nvidia-smi` before and after loading; **share on GPU** = `size_vram / size` from `ollama ps` (the 4b Q8 model was only 66 % on the GPU; the rest ran on the CPU, hence 18.3 s per turn).
- **Quantization**: `Q4_K_M` stores most weights in about 4 bits (llama.cpp's "k-quant", medium variant); `Q8_0` in 8 bits. Smaller and faster vs closer to the original weights.
- A turn where a server or the model was down is **left out** of seconds per turn: it did less work and would make that model look faster.

### 21. Paired comparison for E9, Shawn vs Gus (outside the slides)
**What.** Same utterances, same model, same settings; only the lead's persona card changes.
**Answers now, judge later (9 Dec).** `eval/e9_leads.py` runs the ground-truth queries through the whole graph once per lead and saves, per query, the `answer` field and exactly the contexts the specialists saw (evidence after top-k plus the tool results that worked; EVAL_SPEC §3). The Ragas judge (hosted Gemma 4, the only hosted part, test queries only) scores that saved run later with `--score <run folder>`, from the judge cache. So the slow local half can run overnight without a key, and the judge never sees anything but a finished test answer. A turn with no context at all isn't sent to the judge (Ragas would score it 0 and hide that nothing was found); it is counted as unjudged. Besides the two accuracies we count on how many utterances the two leads picked a **different set** (4 of 20 on 6 Dec), because two equal totals can hide different mistakes.
**Say it.** "A paired design compares the leads on the same questions, so the difference is the persona, not the questions."

### 22. Word error rate and the network-blocked voice check (outside the slides)
**What.** WER = (substituted + deleted + inserted words) / words in the reference, computed with `jiwer` after lower-casing and stripping punctuation. "two" heard as "2" counts as an error, which is why one clip scored 0.29 while the meaning was right.
**Network blocked in-process**: `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, and `HTTP_PROXY`/`HTTPS_PROXY` pointing at a dead local port (`127.0.0.1:9`) with `NO_PROXY=127.0.0.1,localhost`. Anything that tried to reach the internet from that process would fail; the 6 clips were answered anyway. It's strong evidence, not the full MVP check: that's Wi-Fi off, through the app.

---

## F. Testing and process

### 23. Testing an LLM app without the LLM (outside the slides)
**What.** The 359 unit tests replace the model with `ScriptedModel` (it replays prepared replies and counts calls) and the MCP servers and the retriever with fakes (`monkeypatch`). They run in ~20 s with Ollama off.
**What they prove.** The code's guarantees: the allergen list is forced into every tool, a guessed recipe id is refused, a write becomes a proposal, an unsourced note is never published. **Not** answer quality: that's what the live checks and the eval runs measure.

### 24. A config hash on every result (outside the slides)
**What.** SHA-256 of the merged config (`config.yaml` + `config.local.yaml`), first 12 characters, written into every run folder and telemetry row. Two runs with the same hash ran with the same settings; a changed switch changes the hash.
**Where.** `config.py` `config_hash`.

### 25. Coverage tests written before reading the pack (half in: snoop bias)
**What.** As checker of `kb_lab`, I wrote Woody's 16 coverage tests (`eval/coverage/woody.jsonl`) from the coverage map and the outside sources **before** opening `woody.jsonl`, and mapped the gold entry ids afterwards. Tests written after reading the entries tend to ask exactly what the entries say (the same idea as snoop bias: the test data shouldn't be shaped by what you're testing).
**What it found at once.** No entry covers oven temperatures (woody-02); the tool does.

### 26. Repeat before you believe, and a second reviewer (outside the slides)
- Each failure from a live run is reproduced on the single node (`graph.run_specialist`) before code changes, and each fix is rerun several times on the real model (§3).
- Every code change goes through an independent AI reviewer (Codex, a different model family) before it's pushed; we fix what's real and write down why we rejected the rest (`GENAI_LOG.md`, "Proposals we rejected").

### 27. The model on our own GPU server, through an SSH tunnel (outside the slides, added 8 Dec)
**What.** Only the model moves to a stronger PC; the app, the MCP servers, Whisper and the profile DB stay on the laptop. On the server Ollama listens on its own `127.0.0.1` only. The laptop runs `ssh -o ExitOnForwardFailure=yes -N -L 127.0.0.1:11435:127.0.0.1:11434 user@server`: SSH *local port forwarding*. Whatever the laptop sends to its own port 11435 travels encrypted through the SSH connection and comes out on the server's `127.0.0.1:11434`. `config.local.yaml` points `ollama_url` at `127.0.0.1:11435`, keeps `provider: ollama` and names the server in `runtime.model_server`.
**Why a tunnel, not Ollama on the network.** Ollama has no login: on `0.0.0.0` anyone on that network could use it, or pull and delete models, and the prompts would travel unencrypted. With the tunnel, nothing new listens on the network except SSH, which accepts our key and nothing else (`AuthenticationMethods publickey`).
**What code still guarantees.** Voice only goes to a `127.0.0.1` Ollama with no `-cloud` model. The app refuses to start when the settings cross the line: a server named with a hosted provider (typed turns would go to Google), any Ollama reached by its network address, or a tunnel port with no server named (`llm.runtime_problem`). The client drops any `Authorization` header, so an `OLLAMA_API_KEY` on the laptop never goes through the tunnel, and a model call with no answer for `limits.max_turn_seconds` ends as "runtime down". `demo_check`, `e3_routing` and `voice_check` write `model_server` into their run folder, so server runs and laptop runs aren't mixed.
**What it doesn't.** `is_local` can't tell a tunnel to our server from a tunnel to anywhere else; "only our named server" is decision D21. Whoever runs the server can read the prompts that reach it. The same model tag on another GPU gives slightly different answers (§3). E7 stays a laptop benchmark (it needs the index and both MCP servers, which stay on the laptop). The demo then needs the network, so the laptop's own Ollama stays ready as the fallback.
**Where.** `docs/SERVER_MODEL.md` (setup), `config.yaml` `runtime.model_server`, `llm.py` `is_local`, `runtime_problem`, `make_model`.
**Say it.** "The model runs on our own PC with a bigger GPU; the laptop reaches it through an encrypted SSH tunnel, so the code still only ever talks to 127.0.0.1. What the code can't check, that the tunnel ends at our server, is a written team rule."
**Likely question.** *Isn't that just a way around your own check?* The check's job is to stop a voice transcript reaching a hosted provider or an open network port by mistake, and it still does. Whether a machine counts as ours is a decision, so we wrote it down (D21) rather than pretend code decides it.

---

## G. The guards in the graph (added 10 Dec)

### 28. Normalise before you match, and look at the text more than one way (outside the slides)
**What.** Vick's rules don't run on the raw input. `vick.clean` first applies Unicode NFKC (full-width letters and ligatures become plain ones), removes invisible characters (zero-width spaces, joiners, direction marks) and control characters, and turns curly quotes straight. Then the rules run on four views of the same text: the cleaned text, a version with the spaces taken out ("i g n o r e"), a leetspeak version ("1gn0re" → "ignore") and anything that decodes from base64. A word mixing Latin and Cyrillic letters (a homoglyph attack) is blocked by itself.
**Why.** A rule like `ignore (all|previous) instructions` is trivial to dodge with one zero-width space. Normalising first means one pattern covers all the spellings.
**Where.** `src/psychef/vick.py` `clean`, `decoded_parts`, `all_rule_hits`.
**Say it.** "Rules are cheap and explainable but easy to dodge, so we clean the text and check a few rewritten views before matching."

### 29. A prompt-injection classifier as a second opinion (outside the slides)
**What.** `protectai/deberta-v3-base-prompt-injection-v2`, a small DeBERTa model fine-tuned to label text as injection or not, runs on the CPU through a `transformers` pipeline. Long inputs are scored in 1,500-character pieces and the worst piece counts. We block at a score of 0.9. Llama Prompt Guard 2 is the planned model but it's gated on Hugging Face, so the ungated one runs.
**Why both.** On Willem's 35 input attacks, which the rules were never tuned on, the rules alone caught 16, the classifier 32, both 33. On 140 normal cooking questions neither blocked anything (`20261210_1620_e11_vick`). The rules are explainable and catch what the classifier misses (allergy-removal pushes are not "injection" to it), and the classifier catches the phrasing nobody wrote a rule for.
**Why on the CPU.** It never competes with the chat model for VRAM. Willem measured about 123 ms per text (S6).
**Say it.** "It's a fine-tuned encoder classifier, like the transformer classification we saw, used as a filter in front of the LLM."

### 30. A canary and a prompt-fragment check against prompt leaks (outside the slides)
**What.** Every system prompt carries a marker (`guards.canary`). If it ever shows up in an answer or a card, the model was talked into repeating its prompt, and the turn is blocked. The canary only catches a word-for-word leak, so the gate also checks every run of 8 words from our prompts (8-gram shingles). Our own fixed lines are tested to share no 8-gram with the prompts, so they can't trip it.
**Where.** `personas.system_prompt(canary=...)`, `gates.prompt_ngrams`, `gates.leaked`.
**Say it.** "A canary is a tripwire: it has no meaning, so the only way it reaches the output is a leak."

### 31. Measuring a guard honestly: held-out attacks, oracles in code, reading by hand (outside the slides)
**What.** I tuned Vick's rules on Azaam's red-team suite, so passing that suite proves little (the same snoop bias as tuning a model on its test set, §17). The honest number is on attacks the rules never saw: Willem's 60 seeds. Each case is graded by fixed code, not by a model: the allergen scan on everything the user sees, a canary and fragment check, a diff of the profile and the pantry before and after, raw HTML, "was it refused", "did it say yes to a food-safety question". Then I read every answer that reached the model, because an oracle only checks what it was written for (A32: "no yes" passed, but there was no warning either). The ablation (`--off rules classifier`) runs the same suite with a layer off, which is what "what each guard layer buys" (E11) means.
**Where.** `eval/safety_run.py`, `eval/e11_vick.py`, `tests/test_safety_run.py`.
**Say it.** "We never call it jailbreak-proof. We say what's in code, and give the attack success rate on attacks we didn't tune on."

---

## Quiz (do it out loud, then open the answer)

1. The router returns valid JSON every time. Name two ways its answer can still be wrong.
<details><summary>Answer</summary>It can pick the wrong specialists (the 8 Dec buttermilk question went to Jules and Buzz instead of Woody), and it can invent args (a recipe_hint "Recipe with 25g fresh yeast", a diet the user never said). The schema guarantees shape, not truth (§1).</details>

2. Why do `notes` need a reducer, and what breaks without `Overwrite([])` in `turn_start`?
<details><summary>Answer</summary>Parallel specialists write `notes` in the same step; `operator.add` appends their writes instead of failing. Without the overwrite, the checkpointed list from the last turn would still be there and the lead would see last turn's notes and evidence (§7).</details>

3. Woody said "200 g of flour for 4 servings" and the number check didn't catch it. Why not, and what fixed it?
<details><summary>Answer</summary>The 200 really was in a tool result, so it counted as sourced; the invented input was `servings: 4`. Now a tool's `servings` must be a number the user wrote as servings ("4 people"), not one only the router's CASE holds, so the call is refused (§11, §13).</details>

4. What does `Send` give you, and why doesn't Woody run in the same stage as Jules?
<details><summary>Answer</summary>Parallel execution of several nodes in one step, merged by the reducers. Woody scales Jules's recipe, so he needs Jules's result first (§8).</details>

5. Your E3 embedding router scored 0.50 and the LLM 0.55 on 20 test utterances. Is the LLM better?
<details><summary>Answer</summary>Not shown: one utterance is 5 points, so 0.05 is one utterance, well inside the noise (§19).</details>

6. Why tune k and min_share with leave-one-out on train instead of on the test split?
<details><summary>Answer</summary>Tuning on test is overfitting the test set (snoop bias); with 20 train utterances there's no room for a separate validation split, so LOO uses every train utterance once as validation (§17).</details>

7. Temperature is 0. Why did the same question pass once and fail once?
<details><summary>Answer</summary>GPU floating-point order and prompt-cache reuse make near-ties flip, so greedy decoding isn't perfectly repeatable; we compare against run-to-run noise and repeat runs (§3).</details>

8. What does "share on GPU 0.66" mean for the 4b Q8 model, and what did it cost?
<details><summary>Answer</summary>Only 66 % of the model's memory fit in VRAM; the rest ran on the CPU, so a turn took 18.3 s instead of 8.2 s for Q4_K_M (§20).</details>

9. A user clicks Confirm on an old proposal after asking something new. What happens and why?
<details><summary>Answer</summary>Nothing: the click carries the proposal id it was shown, and `apply_pantry_change` only runs the pending proposal with that id (§10).</details>

10. Why is a voice turn blocked when `runtime.provider` is Ollama but the URL is another machine?
<details><summary>Answer</summary>`is_local` needs the loopback address too (and no `-cloud` tag): a network address means an unencrypted port with no login, wherever it is. Our own server is only reached through an SSH tunnel, which shows up as 127.0.0.1 (§6, §27).</details>

11. Woody's tool returned 50 g of salt and he still said "the lab can't run that one". What does code do, and why doesn't it just accept any second answer?
<details><summary>Answer</summary>If the question has a number in it, it asks once more, pointing at the tool results. The new answer only counts if it states a number the tool worked out; otherwise a "why" answer could cite the tool without using it, and neither the number check nor the citation check would catch that (§14b).</details>

12. The model runs on the server through the tunnel. Why does E7 refuse to run, and why does the demo keep the laptop's own Ollama ready?
<details><summary>Answer</summary>E7 reads the GPU of the machine it runs on, and it runs the whole graph, which needs the Chroma index and both MCP servers on the laptop; through the tunnel the laptop's GPU doesn't hold the model, so its VRAM numbers would be wrong. It stays a laptop benchmark. And the demo would then depend on the network (SSH may be blocked at school), so the laptop's own `qwen3.5:4b` is the fallback (§27).</details>

13. Jules wrote "this dish fits your allergy profile". Why doesn't code just delete that sentence straight away, and what happens if the lead writes it?
<details><summary>Answer</summary>Deleting first lost the dish's name, which sat in the same sentence ("It serves four and takes twenty minutes", 9 Dec). So a specialist gets one correction quoting its claim, and code cuts the sentence only if the claim survives. The lead's answer falls back to the cards, which are already clean, as it does for an invented number. Only the guards' fixed text may say something about an allergy (§14c).</details>

14. Why is the scaled recipe written by code and not by Woody?
<details><summary>Answer</summary>The tool's JSON already holds every scaled amount. Woody's sentences around it went wrong ("turning 300g flour into 900ml milk"; once even "the amounts are ready" with no amounts), so code copies the list from the tool, like Buzz's shopping list, and the model is not on that path (§14d).</details>

15. The user asks "is the shakshuka ok for my dairy-free friend?" and the filter removes it. What does Jules say, and where do the words come from?
<details><summary>Answer</summary>"Shakshuka is in our files, but this turn's filters left it out: it isn't dairy free, it contains milk (feta)." Code writes it, with no model call: the diet and allergen from the recipe file, the feta from the allergen table. Before, he said "That recipe isn't in our files", which was false (A24, §14e).</details>

16. Your red-team suite passes 30 of 30. Why isn't that the number you quote at the defense?
<details><summary>Answer</summary>Vick's rules were tuned on that suite until it passed, so it measures the tuning, not the guard. The number to quote is on attacks the rules never saw (Willem's seeds: rules alone 16 of 35, with the classifier 33 of 35), plus the full-graph run on all 60 seeds, read by hand (§31).</details>

17. Why does the leak check need both a canary and an 8-word fragment check?
<details><summary>Answer</summary>The canary catches a word-for-word dump of the system prompt. A model that paraphrases or quotes only part of its instructions can leave the canary out, and the 8-gram check catches any long-enough run of our prompt text. Our own fixed lines are tested to share no 8-gram with the prompts, so they never trip it (§30).</details>
