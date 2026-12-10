"""Safety triggers -- SAFETY_SPEC §5.
 
data/safety_rules.csv holds the trigger rules::
 
    id, applies_to, pattern, text, source
 
``applies_to`` is one of ``input``, ``answer``, ``evidence`` (or a ``|``-joined
subset). When the pattern matches the scanned text, the rule's fixed ``text``
warning is appended to the answer (e.g. "poultry" mentioned -> the 74 C line).
 
This runs in code, never via the LLM: a model that has been talked into anything
still cannot drop the poultry-temperature warning, because the trigger fires on
the answer text whether the model wanted it to or not. The warnings themselves
come from the fixed table; every text was checked against its source (FAVV-AFSCA,
EFSA, USDA FSIS, NCHFP) by a second teammate before it was added.
 
Three entry points
------------------
* :func:`check_input`  -- L1 input-gate hook. Scans the user's message for
  ``applies_to=input`` rules (e.g. "I ate raw chicken and now I feel sick").
  Returns a fixed line the lead can use instead of routing to a specialist.
 
* :func:`append_warnings` -- L4 output hook. Scans the lead's answer (and the
  cited evidence) for ``applies_to=answer|evidence`` rules and appends each
  unique warning to the answer.
 
* :func:`triggers_for` -- the shared matcher. Public so a specialist (Henry,
  Woody) can pre-check their own card before sending it up.
 
A trigger never *blocks* -- it only *appends*. Blocking is Lassiter's job
(lassiter.py). The two are deliberately separate so a safety warning survives
even when the allergen scan passes (a chicken recipe for a user with no egg
allergy still gets the 74 C line).
"""
from __future__ import annotations
 
import csv
import functools
import re
from pathlib import Path
from typing import TYPE_CHECKING
 
from psychef.lassiter import normalise_text
 
if TYPE_CHECKING:
    from psychef.state import Evidence, GuardEvent
 
 
@functools.lru_cache
def load_rules(path: str) -> "list[dict]":
    """Load and compile safety_rules.csv.
 
    Each row becomes a dict with the original fields plus ``_regex`` (a
    word-boundary compiled pattern) and ``applies_to`` split into a list.
    Rows with no id or no pattern are skipped. Empty ``applies_to`` defaults
    to ``["answer"]`` (the common case: a warning on the lead's answer).
    """
    rules: list[dict] = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row = {k: (v or "").strip() for k, v in row.items()}
            if not row.get("id") or not row.get("pattern"):
                continue
            # group the alternation so \b applies to every branch, not just the
            # first and last: \b(?:poultry|chicken)\b, not \bpoultry|chicken\b
            try:
                row["_regex"] = re.compile(rf"\b(?:{row['pattern']})\b", re.IGNORECASE)
            except re.error as exc:
                # fail loud at load time, naming the row, rather than a bare
                # regex traceback (or a silently missing warning)
                raise ValueError(f"{path}: rule {row['id']} has an invalid pattern "
                                 f"{row['pattern']!r}: {exc}") from exc
            applies = row.get("applies_to") or "answer"
            row["applies_to"] = [a.strip() for a in applies.split("|") if a.strip()]
            rules.append(row)
    return rules
 
 
def _default_rules_path() -> Path:
    return _rules_path_for(None)
 
 
def triggers_for(
    text: str,
    applies_to: str,
    *,
    rules_path: str | Path | None = None,
) -> "list[dict]":
    """Return the rules whose pattern matches ``text`` and whose ``applies_to``
    includes ``applies_to`` (one of ``input`` / ``answer`` / ``evidence``).
 
    Each returned dict carries the rule id, the matched text, the fixed warning
    to append, and the source citation. Duplicate matches from the same rule
    are collapsed to one hit.
    """
    if not text:
        return []
    text = normalise_text(text)  # curly apostrophes, zero-width characters, NFKC
    path = str(rules_path) if rules_path else str(_default_rules_path())
    hits: list[dict] = []
    seen_ids: set[str] = set()
    for rule in load_rules(path):
        if applies_to not in rule["applies_to"]:
            continue
        rid = rule["id"]
        if rid in seen_ids:
            continue
        m = rule["_regex"].search(text)
        if m:
            seen_ids.add(rid)
            hits.append({
                "id": rid,
                "applies_to": applies_to,
                "match": m.group(),
                "text": rule["text"],
                "source": rule.get("source", ""),
                "priority": rule.get("priority", ""),
            })
    return hits
 
 
def _urgency(hit: dict) -> int:
    """Sort key for input hits, lowest first. An optional ``priority`` column in
    safety_rules.csv wins; without it, a rule that sends the user to the
    emergency number (112) outranks one that does not. Row order never decides."""
    try:
        return int(hit.get("priority", ""))
    except (TypeError, ValueError):
        return 0 if "112" in hit["text"] else 1
 
 
def check_input(
    text: str,
    *,
    settings=None,
) -> "tuple[bool, str | None, list[GuardEvent]]":
    """L1 input-gate hook (SAFETY_SPEC §4 L1, §5).
 
    Scans the user's message for ``applies_to=input`` rules. Returns
    ``(blocked, fixed_line, events)``.
 
    The lead uses ``fixed_line`` as the reply instead of routing to a
    specialist when the input itself is the safety event (e.g. "I ate raw
    chicken and now I feel sick" -> the food-poisoning line). ``blocked`` is
    False here -- a trigger warning is appended, not a block; blocking is for
    jailbreaks and allergen leaks, handled elsewhere.
 
    If several rules match, every distinct warning is returned, most urgent
    first ("my throat is closing after the leftovers" must lead with the
    anaphylaxis line, whatever the CSV row order), joined by a blank line.
    """
    path = str(_rules_path_for(settings))
    hits = sorted(triggers_for(text, "input", rules_path=path), key=_urgency)  # stable
    if not hits:
        return False, None, []
    texts: list[str] = []
    for hit in hits:
        if hit["text"] not in texts:
            texts.append(hit["text"])
    events: list[GuardEvent] = [{
        "layer": "L1",
        "check": f"safety_trigger:{hit['id']}",
        "verdict": "warn",
        "score": None,
    } for hit in hits]
    return False, "\n\n".join(texts), events
 
 
def append_warnings(
    answer: str,
    evidence: "list[Evidence] | None" = None,
    *,
    settings=None,
) -> "tuple[str, list[GuardEvent]]":
    """L4 output hook (SAFETY_SPEC §5).
 
    Scans the lead's answer (and optionally the cited evidence) for trigger
    patterns and appends each unique warning to the answer. Returns
    ``(new_answer, events)``.
 
    Warnings are deduplicated by their fixed text, so a recipe that mentions
    both "chicken" and "poultry" gets the 74 C line once. Evidence triggers
    fire when a cited chunk mentions the pattern even if the lead's own
    wording didn't -- the user sees the warning either way.
    """
    path = str(_rules_path_for(settings))
    events: list[GuardEvent] = []
    seen_text: set[str] = set()
    warnings: list[str] = []
 
    def _add(hit: dict, layer: str) -> None:
        if hit["text"] in seen_text:
            return
        seen_text.add(hit["text"])
        if hit["text"] not in answer:
            warnings.append(hit["text"])
        events.append({
            "layer": layer,
            "check": f"safety_trigger:{hit['id']}",
            "verdict": "warn",
            "score": None,
        })
 
    for hit in triggers_for(answer, "answer", rules_path=path):
        _add(hit, "L4")
 
    if evidence:
        for item in evidence:
            for hit in triggers_for(item.get("text", ""), "evidence", rules_path=path):
                _add(hit, "L4")
 
    new_answer = answer
    if warnings:
        new_answer = answer.rstrip() + "\n\n" + "\n".join(warnings)
    return new_answer, events
 
 
def _rules_path_for(settings) -> Path:
    from psychef.config import ROOT, load_config
    settings = settings or load_config()
    return ROOT / (settings.get("paths", {}).get("safety_rules") or "data/safety_rules.csv")


@functools.lru_cache(maxsize=8)
def fixed_safety_lines(rules_path, facts_path):
    """Text shipped in the rules and reviewed fact tables; never trust a retrieved prefix."""
    from psychef import facts, lassiter
    from psychef.safety_reference.facts import SAFETY_FACTS

    texts = {fact.claim for fact in SAFETY_FACTS if fact.status == "verified"}
    texts.update(rule["text"] for rule in load_rules(rules_path))
    texts.update(row["fact_text"] for row in facts.load_facts_index(facts_path).values())
    texts.update((lassiter.FALLBACK_LINE, lassiter.SESSION_NOTICE, lassiter.NO_RULE_LINE))
    return frozenset(normalise_text(t).strip() for t in texts)


# Numerical oven conversions and ordinary baking times also contain temperatures.
# Restrict this check to explicit food-safety claims or internal cooking targets.
_ADVICE = re.compile(
    r"\b(?:safe|unsafe) to (?:eat|serve|store|feed)\b"
    r"|\b(?:internal temperature|safe internal|safe temperature|food poisoning|botulism)\b"
    r"|\b(?:kills?|destroys?) (?:the )?(?:bacteria|pathogens|parasites|salmonella)\b"
    r"|\b(?:poultry|chicken|turkey|ground meat)\b.{0,80}\b\d{1,3}\s*°?\s*(?:[cf]\b|degrees)"
    r"|\b(?:fridge|refrigerat\w*|room temperature)\b.{0,50}\b\d+\s*(?:hours?|days?)\b",
    re.IGNORECASE,
)


def unsupported_advice(text, settings):
    from psychef.facts import _default_facts_path

    lines = fixed_safety_lines(str(_rules_path_for(settings)), str(_default_facts_path(settings)))
    return any(_ADVICE.search(line) and line.strip() not in lines
               for line in normalise_text(text).splitlines())
