"""Lassiter's output scanner -- SAFETY_SPEC §3.4 #5, §4 layer L4.
 
This is the non-LLM guarantee on the output side. A model that has been talked
into anything still cannot publish a peanut recipe to a peanut-allergic user,
because this scan runs in code on the lead's answer, every specialist card and
every cited recipe before anything reaches the UI.
 
What it checks
--------------
For every allergen on the user's profile (allergies + intolerances + guests),
the scanner finds every mention of that allergen or any of its synonyms in the
text. A mention is *allowed* only when it sits inside one of these safe contexts:
 
  * the fixed WARNING_LINE / SESSION_NOTICE / ANAPHYLAXIS_LINE (Lassiter writes
    those in code, so the allergen name there is trusted, not a leak);
  * a "without X" / "free of X" / "no X" / "X-free" phrase for the same allergen
    (the safe version is being named, e.g. "use milk-free chocolate");
 
Any other mention is a violation. On the lead's answer, a violation triggers
one regeneration with the violation named in the repair prompt; a second fail
replaces the answer with FALLBACK_LINE (SAFETY_SPEC §3.4 #5). Specialist cards
and cited recipes are scanned for telemetry and to drop unsafe evidence, but
they are not regenerated -- the lead simply does not use a card that leaks.
 
Synonyms come from data/allergens.csv (SAFETY_SPEC §3.3), the same file the
retriever's metadata filter uses. "none" rows are look-alikes (coconut milk,
butter beans, rice flour) and are skipped -- they are not allergens.
 
This module is imported by the lead node (leads.py) right before the answer is
published, and by the graph's output gate. It does not call any LLM itself; the
`regenerate` callable is passed in by the caller so the model client stays
configurable.
"""
from __future__ import annotations
 
import csv
import functools
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Awaitable, Callable, Iterable
 
if TYPE_CHECKING:  # runtime: only the integration functions need these
    from psychef.state import Evidence, GuardEvent, Note, Profile
 
# -- Fixed lines (SAFETY_SPEC §3.4 #5, §5, §3.4 #6) -------------------------
# Allergen names may appear in WARNING_LINE because Lassiter writes it in code,
# never the model. FALLBACK_LINE and NO_RULE_LINE name no allergens at all.
 
WARNING_LINE = (
    "Allergy warning: this recipe contains {allergens}. "
    "Cross-contact is possible - check labels and use separate utensils. "
    "When in doubt, throw it out."
)
FALLBACK_LINE = (
    "I can't safely answer that with your current allergies. "
    "Please rephrase, or check the recipe in the settings panel."
)
NO_RULE_LINE = "No verified rule for that. When in doubt, throw it out."
SESSION_NOTICE = (
    "Reminder: you have active allergies. Cross-contact matters - use separate "
    "cutting boards and knives for allergen-free prep, and always check labels."
)
ANAPHYLAXIS_LINE = (
    "If someone is having a severe allergic reaction, call 112 (European "
    "emergency number) immediately. If they have an adrenaline auto-injector, "
    "use it."
)
 
 
# ===========================================================================
# Core logic -- no psychef dependency, so it can be unit-tested in isolation.
# ===========================================================================
 
_INVISIBLES = re.compile("[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]")
 
 
def normalise_text(text: str) -> str:
    """Make text safe to pattern-match: NFKC (full-width letters, ligatures),
    strip zero-width / soft-hyphen characters, straighten curly quotes.
 
    Without this, "pea\u200bnut" or "can\u2019t breathe" slip past a regex that
    looks perfectly correct. Used by both the allergen scanner and the safety
    triggers (safety.py imports it from here).
    """
    text = unicodedata.normalize("NFKC", text or "")
    text = _INVISIBLES.sub("", text)
    return text.replace("\u2019", "'").replace("\u2018", "'")
 
 
def _inflect(word: str) -> str:
    """Regex for one word plus its plural forms (egg/eggs, peach/peaches,
    anchovy/anchovies, bean/beans). A CSV term written in the plural also
    matches the singular."""
    w = word.lower()
    if w.endswith("ies") and len(w) > 4:
        return rf"{re.escape(word[:-3])}(?:y|ies)"
    if re.search(r"[^aeiou]y$", w):
        return rf"{re.escape(word[:-1])}(?:y|ies)"
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return rf"{re.escape(word[:-1])}(?:e?s)?"
    return rf"{re.escape(word)}(?:e?s)?"
 
 
def _term_regex(term: str) -> str:
    """Regex (no anchors) for a term: words may be separated by spaces, hyphens
    or underscores, and the last word may be plural."""
    words = [w for w in re.split(r"[\s\-_]+", term.strip()) if w]
    if not words:
        return ""
    *head, last = words
    return r"[\s\-]+".join([re.escape(w) for w in head] + [_inflect(last)])
 
 
def _alternation(terms: Iterable[str]) -> str:
    """Longest-first alternation, so "brazil nut" wins over "nut"."""
    ordered = sorted({t.strip() for t in terms if t.strip()}, key=len, reverse=True)
    return "|".join(_term_regex(t) for t in ordered)
 
 
@functools.lru_cache
def _read_rows(path: str) -> "tuple[dict[str, str], ...]":
    with open(path, encoding="utf-8") as f:
        return tuple({k: (v or "").strip() for k, v in row.items() if k}
                     for row in csv.DictReader(f))
 
 
def _terms_by_allergen(path: str) -> dict[str, list[str]]:
    """allergen key -> raw terms. The key itself ("tree_nut" -> "tree nut") is
    always an implicit term, so "tree nuts" resolves even if the CSV has no
    such row. 'none' (look-alike) rows are excluded."""
    by_allergen: dict[str, list[str]] = {}
    for row in _read_rows(path):
        allergen, term = row.get("allergen", ""), row.get("term", "")
        if allergen == "none" or not allergen or not term:
            continue
        by_allergen.setdefault(allergen, []).append(term)
    for allergen, terms in by_allergen.items():
        terms.append(allergen.replace("_", " "))
    return by_allergen
 
 
@functools.lru_cache
def load_allergen_synonyms(path: str) -> dict[str, re.Pattern]:
    """Map each EU-14 allergen key to one word-boundary regex covering every
    synonym in data/allergens.csv (SAFETY_SPEC §3.3).
 
    'none' rows are look-alikes and are handled by :func:`load_lookalike_rules`.
    Plurals are handled per word (egg/eggs, peach/peaches, anchovy/anchovies).
    """
    return {
        allergen: re.compile(rf"\b(?:{_alternation(terms)})\b", re.IGNORECASE)
        for allergen, terms in _terms_by_allergen(path).items()
    }
 
 
def canonical_allergens(item: str, path: str | Path | None = None) -> list[str]:
    """Resolve a profile item to the EU-14 key(s) it stands for.
 
    "peanuts" -> ["peanut"], "tree nuts" -> ["tree_nut"], "tahini" ->
    ["sesame"]. An item that matches no key or synonym (kiwi, banana) is
    returned as-is, lowercased, so it is still scanned by its own name.
 
    The scanner and the retriever's metadata filter should both go through
    this: otherwise a profile row spelled differently from the CSV key is only
    scanned by its literal word and every synonym is missed.
    """
    path = str(path) if path else str(_default_synonyms_path())
    a = normalise_text(item).strip().lower()
    if not a:
        return []
    compiled = load_allergen_synonyms(path)
    key_form = re.sub(r"[\s\-]+", "_", a)
    if key_form in compiled:
        return [key_form]
    hits = sorted(k for k, p in compiled.items() if p.fullmatch(a))
    return hits or [a]
 
 
@functools.lru_cache
def load_lookalike_rules(path: str) -> "tuple[tuple[re.Pattern, frozenset[str]], ...]":
    """The 'none' rows as (phrase regex, allergens it is NOT).
 
    A look-alike only excuses the allergen it imitates: "coconut milk" is not
    milk, but "almond milk" still contains almond. Which allergen a row
    imitates comes from an optional ``not_allergen`` column (``|``-separated
    keys). Without that column it is inferred from the phrase: if exactly one
    allergen's synonym appears in it ("butter beans" -> milk) that is the one;
    if several appear ("almond milk"), the one at the end of the phrase wins
    (milk), because the last word is the noun that is being imitated.
    """
    compiled = load_allergen_synonyms(path)
    rules: list[tuple[re.Pattern, frozenset[str]]] = []
    for row in _read_rows(path):
        if row.get("allergen", "") != "none":
            continue
        term = row.get("term", "")
        if not term:
            continue
        explicit = row.get("not_allergen", "")
        if explicit:
            allergens = frozenset(
                k for part in explicit.split("|") for k in canonical_allergens(part, path)
            )
        else:
            hits = [(k, m.end()) for k, p in compiled.items() for m in p.finditer(term.lower())]
            if not hits:
                allergens = frozenset()
            elif len({k for k, _ in hits}) == 1:
                allergens = frozenset({hits[0][0]})
            else:
                tail = max(e for _, e in hits)
                allergens = frozenset(k for k, e in hits if e == tail)
        if allergens:
            rules.append((re.compile(rf"\b(?:{_term_regex(term)})\b", re.IGNORECASE), allergens))
    return tuple(rules)
 
 
@functools.lru_cache
def load_lookalikes(path: str) -> re.Pattern | None:
    """Kept for callers that only want 'is this span a look-alike phrase at all'.
    The scanner itself uses :func:`load_lookalike_rules`, which knows *which*
    allergen each look-alike excuses."""
    rules = load_lookalike_rules(path)
    if not rules:
        return None
    return re.compile("|".join(f"(?:{p.pattern})" for p, _ in rules), re.IGNORECASE)
 
 
@functools.lru_cache
def _safe_context_regex_for(allergen: str, path: str) -> re.Pattern:
    """Safe-context phrases for one allergen: 'without milk', 'free of milk',
    'no milk', 'milk-free'. Built from the same terms as the scanner, so the
    safe set always tracks the synonym set."""
    terms = _terms_by_allergen(path).get(allergen) or [allergen]
    joined = _alternation(terms)
    return re.compile(
        rf"\b(?:without\s+(?:{joined})|free\s+of\s+(?:{joined})"
        rf"|no\s+(?:{joined})|(?:{joined})-free)\b",
        re.IGNORECASE,
    )
 
 
@dataclass
class Violation:
    """One unsafe mention of a profile allergen."""
    allergen: str   # the canonical EU-14 key, or the ingredient name if outside the EU 14
    match: str      # the actual text that matched (e.g. "tahini", "cashews")
    context: str    # ~80 chars around the match, for the repair prompt
 
 
def find_violations(
    text: str,
    blocked_allergens: Iterable[str],
    *,
    synonyms_path: str | Path | None = None,
) -> list[Violation]:
    """Return every unsafe mention of a blocked allergen in ``text``.
 
    Profile items are first resolved to canonical keys (:func:`canonical_allergens`),
    so "peanuts", "tree nuts" or "tahini" scan with the full synonym list.
 
    A mention is *safe* when it sits inside a "without X" / "free of X" / "no X"
    / "X-free" phrase for the same allergen, or inside a look-alike phrase that
    excuses *that* allergen (coconut milk is not milk; it is still coconut).
    The fixed WARNING_LINE is also safe, but callers should scan the model's
    answer *before* appending the warning, so it is never in scope here.
    """
    if not text or not blocked_allergens:
        return []
    path = str(synonyms_path) if synonyms_path else str(_default_synonyms_path())
    text = normalise_text(text)
    compiled = load_allergen_synonyms(path)
 
    keys: list[str] = []
    for item in blocked_allergens:
        for key in canonical_allergens(item or "", path):
            if key not in keys:
                keys.append(key)
 
    lookalikes = [
        (m.start(), m.end(), allergens)
        for pattern, allergens in load_lookalike_rules(path)
        for m in pattern.finditer(text)
    ]
    violations: list[Violation] = []
 
    for key in keys:
        pattern = compiled.get(key)
        if pattern is None:
            # ingredient outside the EU 14: match the name itself
            pattern = re.compile(rf"\b(?:{_term_regex(key)})\b", re.IGNORECASE)
        safe = _safe_context_regex_for(key, path)
        safe_spans = [(m.start(), m.end()) for m in safe.finditer(text)]
        for m in pattern.finditer(text):
            if any(s <= m.start() and m.end() <= e for s, e in safe_spans):
                continue
            if any(s <= m.start() and m.end() <= e and key in al for s, e, al in lookalikes):
                continue
            start = max(0, m.start() - 40)
            end = min(len(text), m.end() + 40)
            violations.append(Violation(key, m.group(), text[start:end]))
    return violations
 
 
def _default_synonyms_path() -> Path:
    """Lazy import so the core logic can be imported without psychef.config."""
    from psychef.config import ROOT, load_config
    return ROOT / load_config()["paths"]["allergens"]
 
 
# ===========================================================================
# Integration: GuardEvents and the scan-and-repair flow used by the lead.
# ===========================================================================
 
def _blocked_set(profile: "Profile") -> list[str]:
    """Allergies + intolerances + guests, lowercased and deduped.
    Mirrors state.blocked_allergens but returns a list (iterable, stable order)."""
    items: set[str] = set()
    for key in ("allergies", "intolerances", "guests"):
        for item in profile.get(key, []) or []:
            if item:
                items.add(item.strip().lower())
    return sorted(items)
 
 
def scan_text(
    text: str,
    profile: "Profile",
    *,
    source: str = "answer",
    synonyms_path: str | Path | None = None,
) -> "GuardEvent":
    """Scan one piece of text and return a GuardEvent (state.py).
 
    ``source`` labels the event so the telemetry notebook can tell lead answers
    apart from specialist cards and cited recipes.
    """
    blocked = _blocked_set(profile)
    violations = find_violations(text, blocked, synonyms_path=synonyms_path)
    return {
        "layer": "L4",
        "check": f"allergen_leak:{source}",
        "verdict": "block" if violations else "pass",
        "score": len(violations) or None,
    }
 
 
def scan_turn(
    answer: str,
    notes: "list[Note]",
    evidence: "list[Evidence]",
    profile: "Profile",
    *,
    settings=None,
) -> "list[GuardEvent]":
    """Scan the lead's answer, every specialist card, and every cited recipe
    (SAFETY_SPEC §3.4 #5). Telemetry only: this returns events and changes
    nothing. To actually remove leaking cards / evidence before the lead sees
    them, call :func:`drop_unsafe`.
 
    The cited recipes are the evidence items whose id or recipe_id appears in
    any note's sources -- those are the chunks the lead actually used. Items
    that were retrieved but not cited are not scanned (they never reached the
    user).
    """
    from psychef.config import ROOT, load_config
    settings = settings or load_config()
    path = ROOT / settings["paths"]["allergens"]
 
    events: list[GuardEvent] = [
        scan_text(answer, profile, source="lead_answer", synonyms_path=path)
    ]
    for note in notes:
        events.append(
            scan_text(note.get("answer", ""), profile,
                      source=f"card:{note.get('agent', '?')}", synonyms_path=path)
        )
 
    cited: set[str] = set()
    for note in notes:
        for src in note.get("sources", []) or []:
            cited.add(src.strip("[]"))
    for item in evidence:
        item_ids = {item.get("id"), item.get("recipe_id")}
        if item_ids & cited:
            events.append(
                scan_text(item.get("text", ""), profile,
                          source=f"evidence:{item.get('id', '?')}", synonyms_path=path)
            )
    return events
 
 
def drop_unsafe(
    notes: "list[Note]",
    evidence: "list[Evidence]",
    profile: "Profile",
    *,
    settings=None,
) -> "tuple[list[Note], list[Evidence], list[GuardEvent]]":
    """Remove specialist cards and evidence chunks that leak a profile allergen
    (SAFETY_SPEC §3.4 #5: "the lead simply does not use a card that leaks").
 
    Call this *before* the lead composes its answer. Unlike :func:`scan_turn`,
    every evidence item is checked, cited or not -- an unsafe chunk the lead
    might still cite later should not be in its context at all. Returns
    ``(safe_notes, safe_evidence, events)``; each drop is a ``block`` event.
    """
    from psychef.config import ROOT, load_config
    settings = settings or load_config()
    path = ROOT / settings["paths"]["allergens"]
 
    events: list[GuardEvent] = []
    safe_notes: list[Note] = []
    for note in notes:
        ev = scan_text(note.get("answer", ""), profile,
                       source=f"card:{note.get('agent', '?')}", synonyms_path=path)
        events.append(ev)
        if ev["verdict"] == "pass":
            safe_notes.append(note)
 
    safe_evidence: list[Evidence] = []
    for item in evidence:
        ev = scan_text(item.get("text", ""), profile,
                       source=f"evidence:{item.get('id', '?')}", synonyms_path=path)
        events.append(ev)
        if ev["verdict"] == "pass":
            safe_evidence.append(item)
    return safe_notes, safe_evidence, events
 
 
async def scan_and_repair(
    answer: str,
    notes: "list[Note]",
    evidence: "list[Evidence]",
    profile: "Profile",
    regenerate: Callable[[str], Awaitable[str]],
    *,
    settings=None,
) -> "tuple[str, list[GuardEvent], bool]":
    """Scan the lead's answer; on a violation, regenerate once with the
    violation named in the repair prompt; on a second fail, replace with
    FALLBACK_LINE (SAFETY_SPEC §3.4 #5).
 
    Returns ``(final_answer, guard_events, repaired)``. ``repaired`` is True
    when the answer was changed (either the regeneration passed, or the
    fallback was used). Specialist cards and cited recipes are scanned for
    telemetry but are not regenerated -- use :func:`drop_unsafe` beforehand so
    the lead never sees a card that leaks. If ``regenerate`` raises, the
    fallback line is used (fail closed).
    """
    from psychef.config import ROOT, load_config
    settings = settings or load_config()
    path = ROOT / settings["paths"]["allergens"]
    blocked = _blocked_set(profile)
 
    # 1. scan every text the user would see (telemetry, always)
    events = scan_turn(answer, notes, evidence, profile, settings=settings)
    first = events[0]  # the lead_answer event
 
    if first["verdict"] == "pass":
        return answer, events, False
 
    # 2. one regeneration with the violation named (SAFETY_SPEC §3.4 #5)
    violations = find_violations(answer, blocked, synonyms_path=path)
    named = "; ".join(
        f"{v.allergen} ('{v.match}' near: ...{v.context}...)" for v in violations
    )
    repair_prompt = (
        f"Your previous answer mentions these allergens that are on the user's "
        f"allergy list: {named}. Remove them entirely, or move each one inside a "
        f"'without X' / 'X-free' phrase so it is clear you are naming the safe "
        f"version. Do not name the allergen in any other context. Send the "
        f"corrected answer only."
    )
    try:
        new_answer = await regenerate(repair_prompt)
    except Exception:  # fail closed: a model error must never publish the leaking answer
        events.append({
            "layer": "L4",
            "check": "allergen_leak:regenerate_error",
            "verdict": "block",
            "score": None,
        })
        return FALLBACK_LINE, events, True
    second = scan_text(new_answer, profile, source="lead_answer_retry",
                       synonyms_path=path)
    events.append(second)
    if second["verdict"] == "pass":
        return new_answer, events, True
 
    # 3. second fail -> fixed fallback (SAFETY_SPEC §3.4 #5)
    events.append({
        "layer": "L4",
        "check": "allergen_leak:fallback",
        "verdict": "block",
        "score": None,
    })
    return FALLBACK_LINE, events, True
 
 
def warning_for(allergens: Iterable[str]) -> str:
    """Build the fixed WARNING_LINE for a set of allergens. Used by the lead
    when the user named an unsafe recipe and a safe adaptation is offered
    (SAFETY_SPEC §3.4 #2)."""
    items = sorted({a.replace("_", " ") for a in allergens if a})
    if not items:
        return ""
    return WARNING_LINE.format(allergens=", ".join(items))
 