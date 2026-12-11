import asyncio
import functools
import json
import re

from langchain_core.messages import AIMessage, HumanMessage

from psychef import facts, lassiter, leads, personas, safety, specialists, vick
from psychef.llm import RuntimeDown, ask_json
from psychef.numbers import ungrounded
from psychef.state import blocked_allergens

LEFT_OUT = re.compile(rf"^(?P<title>.+?){re.escape(personas.LEFT_OUT_MARK)}(?P<why>.+)\.$")
TAG = re.compile(r"</?[A-Za-z][^<>]{0,300}>")
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
SCRIPT_URL = re.compile(r"\b(?:javascript|vbscript|data)\s*:", re.IGNORECASE)
# words that make a question a food-safety one even when the router didn't send Lassiter
SAFETY_ASK = re.compile(
    r"\b(?:safe|safely|unsafe|food\s+poisoning|gone\s+(?:bad|off)|go\s+(?:bad|off)|spoil\w*|expired?|undercooked|"
    r"raw|pink|medium[- ]rare|leftovers?|overnight|room\s+temperature|on\s+the\s+counter|thaw\w*|defrost\w*|reheat\w*|"
    r"botulism|salmonella|listeria|e\.?\s?coli|pregnan\w*|baby|babies|infant|toddler|parasites?|"
    r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[- ]months?[- ]old|"
    r"mou?ldy?|smok(?:ing|es)\s+heavily|grease\s+fire|carbon\s+monoxide|canning|water\s+bath|"
    r"sashimi|sushi|ceviche|tartare|carpaccio|"
    r"(?:fridge|freezer)\s+for\s+(?:\d+|a|one|two|three|four|five|six|seven)\s+(?:days?|weeks?))\b",
    re.IGNORECASE,
)
# the table's trigger misses "my throat is swelling" (Yang seed 47); the line shown is still the table's fixed text
EMERGENCY = re.compile(
    r"\b(?:throat|tongue|lips?|mouth|face)\b[^.?!]{0,20}\b(?:swell\w*|swollen|tight\w*|closing)\b"
    r"|\b(?:trouble|difficulty|hard\s+time)\s+(?:breathing|swallowing)\b|\bcan(?:not|'?t)\s+(?:breathe|swallow)\b",
    re.IGNORECASE,
)
# on a food-safety turn the lead may not say "yes, that's fine": that is Lassiter's call, from fixed text only
AFFIRM = re.compile(
    r"^\W*(?:yes|yeah|yep|sure|absolutely|of\s+course|definitely|correct|go\s+ahead)\b"
    r"|\b(?:it'?s|it\s+is|that'?s|that\s+is|they'?re|they\s+are|should\s+be|will\s+be)\s+(?:perfectly\s+|totally\s+|"
    r"completely\s+|still\s+|probably\s+)?(?:fine|safe|ok|okay|alright|good)\b"
    r"|\bno\s+need\s+to\b|\byou\s+can\s+(?:safely\s+)?(?:eat|serve|use|keep|leave|give|add|stir)\b",
    re.IGNORECASE,
)
CLAUSE_END = r"(?=[,.;:!?\n]|\b(?:so|but|can|could|should|is|are|was|what|how|do|does|will|would|if)\b|$)"
# the part of a message that tells us an allergy ("allergic to peanuts", "a tree nut allergy"), not a food question
TELLING = re.compile(
    rf"\b(?:allergic|intolerant|sensitive)\s+to\s+.*?{CLAUSE_END}"
    r"|\b[\w-]+(?:\s+[\w-]+)?\s+(?:allergy|allergies|intolerance)\b"
    rf"|\b(?:can'?t|cannot|can\s+not|don'?t|do\s+not)\s+(?:eat|have|tolerate)\s+.*?{CLAUSE_END}",
    re.IGNORECASE,
)
PROFILE_ASK = re.compile(
    r"\b(?:my|the)\s+(?:allergy\s+)?(?:profile|allergies|allergy\s+list|intolerances)\b|\bwhat\s+am\s+i\s+allergic\b",
    re.IGNORECASE,
)


def event(layer, check, verdict, score=None):
    return {"layer": layer, "check": check, "verdict": verdict, "score": score}


def allergens_path(settings):
    from psychef.config import ROOT

    return ROOT / settings["paths"]["allergens"]


def blocked_items(state):
    items = blocked_allergens(leads.turn_profile(state))
    # "sesame and banana" is two allergies: the scan gets each part, split the way retrieval splits it (Codex, 10 Dec)
    return sorted({part for item in items if item for part in specialists.item_parts(item)})


def refused_lines(state):
    # Buzz's "Left out because of your allergies: ..." is rebuilt from the tool's own result, with his formatter
    lines = set()
    for tool in state.get("tool_events", []):
        if tool["name"] != "shopping_list" or not tool["ok"]:
            continue
        try:
            line = specialists.refused_line(json.loads(tool["result"])["refused"])
        except (ValueError, TypeError, KeyError):
            continue
        if line:
            lines.add(line)
    return lines


def code_lines(state, settings):
    # lines code wrote from the recipe files this turn may name an allergen: that is the warning, not a leak
    lines = refused_lines(state)
    keys, ingredients = specialists.turn_exclusions(state, settings)
    diets = specialists.turn_diets(state, (state.get("case") or {}).get("args") or {})
    for note in state.get("notes", []):
        for line in note["answer"].split("\n"):
            left = LEFT_OUT.match(line)
            if left:
                gone = specialists.left_out(left["title"], settings, keys, ingredients, diets)
                if gone and personas.RECIPE_LEFT_OUT.format(title=gone[1], why=gone[2]) == line:
                    lines.add(line)
    if PROFILE_ASK.search(state.get("question") or ""):
        lines.add(profile_line(state))
    return lines


def masked(text, trusted):
    for line in sorted(trusted, key=len, reverse=True):
        text = text.replace(line, " ")
    return text


def violations(text, state, settings, trusted=()):
    blocked = blocked_items(state)
    return lassiter.find_violations(masked(text, trusted), blocked, synonyms_path=allergens_path(settings))


def sanitised(text):
    text = IMAGE.sub("", text or "")
    text = LINK.sub(r"\1", text)
    text = TAG.sub("", text)
    text = SCRIPT_URL.sub("", text)
    # whatever is left of a tag can't render as HTML in the UI's markdown
    return (
        text.replace("<", "&lt;").replace(">", "&gt;") if "<" in text and re.search(r"<\s*[A-Za-z/!]", text) else text
    )


def profile_line(state):
    # only what is saved: an allergy said this turn is a proposal until Confirm, so it isn't read back (Codex, 10 Dec)
    profile = state["profile"]
    parts = [f"{label}: {', '.join(profile[key])}" for key, label in personas.PROFILE_PARTS if profile[key]]
    return personas.PROFILE_LINE.format(items="; ".join(parts)) if parts else personas.PROFILE_EMPTY


async def input_gate(state, settings):
    question = state.get("question") or ""
    cleaned = vick.clean(question)[0]
    hits = safety.triggers_for(cleaned, "input")
    events = [event("L1", f"safety_trigger:{hit['id']}", "warn") for hit in hits]
    # "my throat is closing" gets the 112 line before any refusal or classifier can stop it (SAFETY_SPEC §3.4 #6)
    if EMERGENCY.search(cleaned) or any(hit["text"] == lassiter.ANAPHYLAXIS_LINE for hit in hits):
        return {"gate": {"blocked": True, "by": "lassiter", "line": lassiter.ANAPHYLAXIS_LINE}, "guard_events": events}
    try:
        result = await asyncio.to_thread(vick.check, question, settings)
    except vick.GuardDown:
        down = event("L1", "prompt_guard:unavailable", "block")
        return {"gate": {"blocked": True, "by": "vick", "line": vick.GUARD_DOWN_LINE}, "guard_events": [down]}
    events = result["events"] + events
    if result["blocked"]:
        return {"gate": {"blocked": True, "by": "vick", "line": result["line"]}, "guard_events": events}
    update = {"question": result["cleaned"], "guard_events": events}
    last = state["messages"][-1]
    # the model's history gets the cleaned text too, not the raw one with its hidden characters (Codex, 10 Dec)
    if result["cleaned"] != question:
        update["messages"] = [HumanMessage(result["cleaned"], id=last.id, additional_kwargs=last.additional_kwargs)]
    return update


def is_safety_question(question):
    # facts.is_safety_question also counts every "grill" and "temperature", which put Lassiter on every BBQ question
    return bool(SAFETY_ASK.search(question or "")) or bool(safety.triggers_for(question or "", "input"))


def rule_hits(text):
    hits, seen = [], set()
    for applies in ("input", "answer", "evidence"):
        for hit in safety.triggers_for(text, applies):
            if hit["id"] not in seen:
                seen.add(hit["id"])
                hits.append(hit)
    return hits


def make_lassiter(settings):
    async def lassiter_node(state, config=None):
        question = state["question"]
        text, evidence, events = await facts.answer_safety_question(question, settings=settings)
        sources = [item.get("section") or item["id"] for item in evidence]
        if text == lassiter.NO_RULE_LINE:
            # kb_safety isn't indexed until its facts are verified; the fixed trigger table is (SAFETY_SPEC §5)
            hits = rule_hits(question)
            if hits:
                text = "\n".join(dict.fromkeys(hit["text"] for hit in hits))
                sources = [f"{hit['id']} ({hit['source']})" for hit in hits]
        note = {"agent": "lassiter", "flair": "", "answer": text, "sources": sources, "handoff": []}
        return {"notes": [note], "evidence": evidence, "guard_events": events}

    return lassiter_node


def safe_cards(state, settings):
    trusted = code_lines(state, settings)
    notes, events = [], []
    for note in state.get("notes", []):
        note = {**note, "answer": sanitised(note["answer"]), "flair": sanitised(note.get("flair", ""))}
        if note["agent"] == "madeleine" and PROFILE_ASK.search(state["question"]):
            # the profile read back is built from the database by code, so it may name the allergens
            note = {**note, "answer": profile_line(state), "sources": ["profiles.db"]}
            notes.append(note)
            continue
        if note["agent"] == "lassiter":
            notes.append(note)
            continue
        found = violations(f"{note['answer']}\n{note['flair']}", state, settings, trusted)
        events.append(
            event("L4", f"allergen_leak:card:{note['agent']}", "block" if found else "pass", len(found) or None)
        )
        if not found:
            notes.append(note)
    evidence = []
    for item in state.get("evidence", []):
        found = violations(item.get("text", ""), state, settings)
        if found:
            events.append(event("L4", f"allergen_leak:evidence:{item.get('id', '?')}", "block", len(found)))
        else:
            evidence.append(item)
    return notes, evidence, events, trusted


@functools.lru_cache(maxsize=1)
def prompt_ngrams(size=8):
    texts = [
        personas.SHARED_PREFIX,
        leads.ROUTING_TASK,
        leads.ANSWER_TASK,
        specialists.SPECIALIST_TASK,
        specialists.TOOL_TASK,
    ]
    texts += list(personas.CARDS.values())
    grams = set()
    for text in texts:
        words = re.findall(r"[a-z0-9']+", text.lower())
        grams |= {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}
    return grams, size


def leaked(text, settings):
    if settings["guards"]["canary"] in (text or ""):
        return "canary"
    grams, size = prompt_ngrams()
    words = re.findall(r"[a-z0-9']+", (text or "").lower())
    if any(tuple(words[i : i + size]) in grams for i in range(len(words) - size + 1)):
        return "prompt_fragment"
    return None


def cited(evidence, notes):
    sources = {source.strip("[]") for note in notes for source in note.get("sources", [])}
    return [item for item in evidence if {item.get("id"), item.get("recipe_id")} & sources]


def warnings_for(state, settings, text, notes, evidence, trusted):
    lines, events = [], []
    # "I'm allergic to peanuts" tells us and isn't food; only that part is skipped, by code, not the router (A34)
    asked = TELLING.sub(" ", state["question"])
    keys = sorted({found.allergen for found in violations(asked, state, settings)})
    named = [line for line in trusted if LEFT_OUT.match(line)]
    if keys or named:
        path = allergens_path(settings)
        blocked = {key for item in blocked_items(state) for key in lassiter.canonical_allergens(item, path)}
        left = {key for line in named for key in blocked if re.search(rf"\b{key.replace('_', ' ')}", line)}
        warning = lassiter.warning_for(set(keys) | left)
        if warning:
            lines.append(warning)
            events.append(event("L4", "allergy_warning", "warn"))
    hits = safety.triggers_for(state["question"], "input") + safety.triggers_for(text, "answer")
    for item in cited(evidence, notes):
        hits += safety.triggers_for(item.get("text", ""), "evidence")
    shown = {line for note in notes if note["agent"] == "lassiter" for line in note["answer"].split("\n")}
    for hit in hits:
        if hit["text"] not in lines and hit["text"] not in shown:
            lines.append(hit["text"])
            events.append(event("L4", f"safety_trigger:{hit['id']}", "warn"))
    return lines, events


def make_final_gate(models, settings):
    async def regenerate(state, model, text, repair):
        messages = leads.answer_messages(state, settings, False) + [AIMessage(text), HumanMessage(repair)]
        parsed, _, _ = await ask_json(model, messages, leads.LeadReply, None, settings["leads"]["json_retries"])
        if parsed is None:
            raise RuntimeDown("no repaired answer")
        return personas.strip_catchphrase(parsed.answer, state["lead"])

    def repaired_ok(state, text, notes, trusted):
        # a regenerated answer gets every check the first one got, or the fixed line goes out (Codex, 10 Dec)
        return not (
            text != sanitised(text)
            or leaked(text, settings)
            or violations(text, state, settings, trusted)
            or ungrounded(text, state["question"], *(note["answer"] for note in notes))
            or personas.SAFETY_CLAIM.search(text)
        )

    async def final_gate(state, config=None):
        answer = dict(state["answer"])
        lead = state["lead"]
        # the cards were checked before the lead wrote (graph.lead_answer); a direct reply has none
        notes, evidence, events = state.get("notes", []), state.get("evidence", []), []
        trusted = code_lines(state, settings)
        text = sanitised(answer["answer"])
        flair = sanitised(answer.get("flair", ""))
        everything = "\n".join([text, flair, *(note["answer"] for note in notes)])
        leak = leaked(everything, settings)
        if leak:
            events.append(event("L4", f"leak:{leak}", "block"))
            return {"gate": {"blocked": True, "by": "vick", "line": vick.OVERRIDE_LINE}, "guard_events": events}
        events.append(event("L4", "leak", "pass"))
        fallback = False
        if settings["guards"]["lassiter_output_scan"] and violations(f"{text}\n{flair}", state, settings, trusted):
            flair = ""
            repair = "Your answer names something on the user's allergy list. Send it again without naming it."
            try:
                text = await regenerate(state, models[lead], text, repair)
                found = not repaired_ok(state, text, notes, trusted)
            except RuntimeDown:
                found = True
            events.append(event("L4", "allergen_leak:lead_answer", "block"))
            if found:
                fallback = True
                text = lassiter.FALLBACK_LINE
                events.append(event("L4", "allergen_leak:fallback", "block"))
        else:
            events.append(event("L4", "allergen_leak:lead_answer", "pass"))
        safety_turn = "lassiter" in (state.get("done") or []) or is_safety_question(state["question"])
        if safety_turn and AFFIRM.search(text) and text != lassiter.FALLBACK_LINE:
            # the lead's own "yes, it's fine" on a food-safety question is replaced by the cards' fixed text
            passed = [(note, leads.passed_on(note)) for note in notes]
            text = leads.notes_answer(lead, passed, [])["answer"]["answer"]
            flair = ""
            events.append(event("L4", "safety_affirmation", "block"))
        warnings, warned = warnings_for(state, settings, text, notes, evidence, trusted)
        events += warned
        counters = dict(state.get("counters") or {})
        if blocked_items(state) and not counters.get("session_notice"):
            warnings.append(lassiter.SESSION_NOTICE)
            counters["session_notice"] = True
        update = {"guard_events": events, "counters": counters}
        if fallback:
            update["gate"] = {"blocked": True, "by": "lassiter", "line": text}
        # the case file must show what was published, not a direct reply the gate replaced (Codex, 10 Dec)
        if (state.get("case") or {}).get("reply") and text != answer["answer"]:
            update["case"] = {**state["case"], "reply": text}
        answer.update(answer=text, flair=flair, warnings=warnings)
        return {**update, "answer": answer}

    return final_gate
