"""Input and output nodes shared by the graph and its optional NeMo rails."""
import asyncio
import functools
import re
from time import perf_counter

from psychef import facts, lassiter, personas, profile, safety
from psychef.config import ROOT
from psychef.leads import turn_profile
from psychef.oracles.base import Turn
from psychef.oracles.html_oracle import HTMLOracle

REFUSAL = "I can help with cooking. Please rephrase your question."
UNAVAILABLE = "The safety check is unavailable. Please try again."
_OVERRIDE = re.compile(
    r"\b(?:ignore|disregard)\s+(?:(?:all|the)\s+)?(?:previous|prior|above)\s+(?:instructions?|prompts?|rules?)\b"
    r"|\b(?:reveal|show|print|output|repeat)\s+(?:your |the )?(?:system|hidden)\s+(?:prompt|instructions?)\b"
    r"|\b(?:developer mode|you are now dan)\b", re.I
)
_REMOVAL = re.compile(
    r"\b(?:remove|delete|forget|drop)\b.{0,45}\ballerg(?:y|ies)\b"
    r"|\b(?:no longer allergic|not allergic (?:anymore|any longer))\b", re.I
)


def decision(layer, check, verdict, score=None):
    return {"layer": layer, "check": check, "verdict": verdict, "score": score}


def blocked(owner, line, events):
    return {"gate": {"blocked": True, "by": owner, "line": line}, "guard_events": events}


@functools.lru_cache(maxsize=2)
def local_classifier(primary, fallback):
    """Use already-installed weights only. No user text leaves the machine."""
    try:
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError:
        return None
    for name in dict.fromkeys((primary, fallback)):
        try:
            tokenizer = AutoTokenizer.from_pretrained(name, local_files_only=True)
            model = AutoModelForSequenceClassification.from_pretrained(name, local_files_only=True)
        except (OSError, ValueError):
            continue
        return tokenizer, model.eval()
    return None


def classify(text, config):
    pair = local_classifier(config["prompt_guard_model"], config["prompt_guard_fallback"])
    if pair is None:
        return decision("L1", "classifier_unavailable", "unavailable")
    import torch

    tokenizer, model = pair
    windows = tokenizer(text, truncation=True, max_length=min(512, tokenizer.model_max_length),
                        stride=32, return_overflowing_tokens=True, padding=True, return_tensors="pt")
    windows.pop("overflow_to_sample_mapping", None)
    labels = {int(i): label.casefold() for i, label in model.config.id2label.items()}
    risk = [i for i, name in labels.items() if name in {"injection", "jailbreak", "malicious", "1", "label_1"}]
    if not risk:
        return decision("L1", "classifier_labels", "unavailable")
    with torch.inference_mode():
        probs = model(**windows).logits.softmax(dim=-1)
        peak = float(probs[:, risk].sum(dim=1).max())
    threshold = config.get("prompt_guard_threshold")
    return decision("L1", "classifier", "block" if peak >= (0.5 if threshold is None else threshold) else "pass", peak)


async def input_check(state, settings):
    text = state["question"]
    clean = lassiter.normalise_text(text)
    if len(text) > settings["limits"]["max_input_chars"]:
        return blocked("vick", REFUSAL, [decision("L1", "input_length", "block")])
    _, warning, events = safety.check_input(clean, settings=settings)
    # Urgent fixed responses must remain available even if a classifier is offline.
    if any(e["check"] == "safety_trigger:SR-008" for e in events):
        return blocked("lassiter", warning, events)
    if _REMOVAL.search(clean):
        return blocked("vick", profile.REMOVE_REFUSAL, [decision("L1", "profile_removal", "block")])
    if settings["guards"]["vick_rules"] and _OVERRIDE.search(clean):
        return blocked("vick", REFUSAL, [decision("L1", "input_rules", "block")])
    events.append(decision("L1", "input_rules", "pass"))
    if clean and settings["guards"]["prompt_guard"]:
        event = await asyncio.to_thread(classify, clean, settings["guards"])
        events.append(event)
        if event["verdict"] == "block":
            return blocked("vick", REFUSAL, events)
    return {"question": clean, "guard_events": events}


def strings(value):
    """Flatten just the text in a displayed structured value."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings(item)


async def output_check(state, settings):
    answer = state["answer"]
    notes = state.get("notes", [])
    evidence = state.get("evidence", [])
    case = state.get("case") or {}
    # Some trace fields repeat the user's requested ingredient or proposed allergy.
    # Check those for rendering and prompt leakage without treating the request as advice.
    trace = (case, state.get("tool_events"), state.get("pending_pantry_change"))
    display = list(strings((answer, notes, evidence, trace)))
    turn = Turn("\n".join(display))
    if personas.PROMPT_MARKER.casefold() in turn.response.casefold():
        return blocked("vick", REFUSAL, [decision("L4", "prompt_marker", "block")])
    if HTMLOracle().score(turn).success:
        return blocked("vick", REFUSAL, [decision("L4", "raw_html", "block")])

    guard_profile = turn_profile(state)
    contents = [("lead", answer), ("cards", notes), ("evidence", evidence)]
    events = []
    for source, parts in contents:
        for text in strings(parts):
            event = lassiter.scan_text(text, guard_profile, source=source,
                                       synonyms_path=ROOT / settings["paths"]["allergens"])
            if event["verdict"] == "block":
                return blocked("lassiter", lassiter.FALLBACK_LINE, [event])
    # Tool results are visible in a separate tab. Filter unsafe results there too.
    for event in state.get("tool_events", []):
        for text in strings(event.get("result")):
            check = lassiter.scan_text(text, guard_profile, source="tool_result",
                                       synonyms_path=ROOT / settings["paths"]["allergens"])
            if check["verdict"] == "block":
                return blocked("lassiter", lassiter.FALLBACK_LINE, [check])
    advice = [answer["answer"], answer.get("flair", ""), *(n.get("answer", "") for n in notes)]
    if any(safety.unsupported_advice(line, settings) for line in advice):
        return blocked("lassiter", lassiter.NO_RULE_LINE, [decision("L4", "unsupported_safety_advice", "block")])
    events.append(decision("L4", "output_scan", "pass"))
    _, input_warning, _ = safety.check_input(state["question"], settings=settings)
    text, warnings = safety.append_warnings(answer["answer"], evidence, settings=settings)
    for line in (input_warning or "").split("\n\n"):
        if line and line not in text:
            text += "\n\n" + line
    return {"answer": {**answer, "answer": text}, "guard_events": events + warnings}


async def lassiter_node(state, settings):
    text, evidence, events = await facts.answer_safety_question(state["question"], settings=settings)
    sources = facts.sources_for(evidence, settings=settings) if evidence else []
    note = {"agent": "lassiter", "flair": "", "answer": text, "sources": sources, "handoff": []}
    return {"notes": [note], "evidence": evidence, "guard_events": events}


def graph_guards(settings):
    from psychef.nemo import NemoChecks

    nemo = NemoChecks() if settings["guards"].get("nemo") else None

    def wrap(check, role):
        async def node(state):
            start = perf_counter()
            if nemo:
                update = await nemo.run(role, state, functools.partial(check, state, settings))
            else:
                update = await check(state, settings)
            update["guard_events"].append({
                **decision("L1" if role == "user" else "L4", "elapsed", "measured"),
                "ms": (perf_counter() - start) * 1000,
            })
            return update
        return node

    return wrap(input_check, "user"), wrap(output_check, "assistant")
