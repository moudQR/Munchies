"""Safety facts retrieval -- SAFETY_SPEC §5.
 
Lassiter's knowledge pack lives in the ``kb_safety`` Chroma collection. When the
user asks a safety question ("is it safe to eat chicken that's still pink?",
"how long do leftovers keep?"), Lassiter retrieves verified facts that answer
it *word for word* -- not a paraphrase, not a summary, the exact text from
``data/safety_facts.csv``.
 
Below the retrieval threshold, the fixed :data:`NO_RULE_LINE` is used instead
("No verified rule for that. When in doubt, throw it out."). This is the
safety-critical counterpart of a "nothing found" note: Lassiter never guesses
on food safety, and the LLM never writes its own safety advice.
 
The verified facts
------------------
Each fact in ``data/safety_facts.csv`` has::
 
    id, category, topic, fact_text, source, source_url, source_date, verified_by
 
``verified_by`` is the second teammate who checked the text against the source
(FAVV-AFSCA, EFSA, USDA FSIS, NCHFP). The ingest step (psychef.ingest) turns
each row into one Chroma node in ``kb_safety`` with metadata
``{section: <fact_id>, category, topic}``, so a retrieved chunk can be joined
back to its full source citation.
 
How it fits with the rest of the safety stack
---------------------------------------------
* :mod:`psychef.safety`  appends *trigger* warnings (regex, fixed text).
* :mod:`psychef.lassiter` scans the answer for *allergen* leaks.
* This module retrieves *verified facts* -- the actual safety answer.
 
A safety question typically goes: route to Lassiter -> retrieve facts -> if
above threshold, answer word-for-word with citations; if below, NO_RULE_LINE;
either way, the safety triggers and the session notice may still append.
"""
from __future__ import annotations
 
import asyncio
import csv
import functools
import logging
from pathlib import Path
from typing import TYPE_CHECKING
 
from psychef.lassiter import NO_RULE_LINE  # single definition; re-exported here
 
if TYPE_CHECKING:
    from psychef.state import Evidence, GuardEvent
 
log = logging.getLogger(__name__)
 
#: The Chroma collection holding the verified safety facts (DATA_SPEC §6).
COLLECTION = "kb_safety"
 
#: SAFETY_SPEC §5: below this score, treat as "no verified rule". Overridable
#: via settings["retrieval"]["safety_min_score"].
DEFAULT_THRESHOLD = 0.45
 
# NO_RULE_LINE ("No verified rule for that. When in doubt, throw it out.") is
# the fixed line when no verified fact clears the threshold. It is defined once
# in lassiter.py and never paraphrased by the LLM.
 
 
@functools.lru_cache
def load_facts_index(path: str) -> "dict[str, dict]":
    """Index safety_facts.csv by fact id, for source/verified_by lookup once a
    chunk has been retrieved.
 
    Each row is stripped and stored whole. The ingest step writes the fact id
    into the node's ``section`` metadata, so a retrieved Evidence item carries
    ``section = "SAF-001"`` and this lookup returns the full source row.
    """
    by_id: dict[str, dict] = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row = {k: (v or "").strip() for k, v in row.items()}
            if row.get("id") and row.get("verified_by"):
                by_id[row["id"]] = row
    return by_id
 
 
def _default_facts_path(settings=None) -> Path:
    from psychef.config import ROOT, load_config
    settings = settings or load_config()
    return ROOT / (settings.get("paths", {}).get("safety_facts") or "data/knowledge/safety_facts.csv")
 
 
async def find_safety_facts(
    query: str,
    *,
    k: int = 3,
    threshold: float | None = None,
    settings=None,
) -> "tuple[list[Evidence], list[GuardEvent]]":
    """Retrieve verified safety facts for a query.
 
    Returns ``(evidence, events)``. Evidence items whose score is below the
    threshold are dropped (SAFETY_SPEC §5). If none survive, the caller uses
    :data:`NO_RULE_LINE` instead of an LLM answer.
 
    The retrieval itself goes through :func:`psychef.retrieve.retrieve`, so the
    same embedder, the same AutoMergingRetriever and the same Chroma client
    apply as for recipe retrieval -- only the collection differs.
    """
    from psychef.retrieve import CollectionMissing, retrieve
    from psychef.config import load_config
 
    settings = settings or load_config()
    if threshold is None:
        threshold = settings.get("retrieval", {}).get(
            "safety_min_score", DEFAULT_THRESHOLD
        )
 
    events: list[GuardEvent] = []
    try:
        hits = await asyncio.to_thread(
            retrieve, COLLECTION, query, k, settings=settings
        )
    except CollectionMissing:
        # the kb_safety collection hasn't been built yet -> degrade to NO_RULE_LINE
        events.append({
            "layer": "L1",
            "check": "safety_facts:collection_missing",
            "verdict": "block",
            "score": None,
        })
        return [], events
    except Exception:
        # any other retrieval failure also degrades to NO_RULE_LINE: on this
        # path the answer is either a verified fact or the fixed line
        log.exception("safety_facts retrieval failed")
        events.append({
            "layer": "L1",
            "check": "safety_facts:retrieval_error",
            "verdict": "block",
            "score": None,
        })
        return [], events
 
    def _score(h) -> float:
        s = h.get("score")
        return float(s) if s is not None else 0.0  # unscored is NOT verified
 
    strong = [h for h in hits if _score(h) >= threshold]
    top_score = max((_score(h) for h in hits), default=None)
    events.append({
        "layer": "L1",
        "check": "safety_facts:retrieval",
        "verdict": "pass" if strong else "below_threshold",
        "score": round(top_score, 4) if top_score is not None else None,
    })
    return strong, events
 
 
async def answer_safety_question(
    query: str,
    *,
    k: int = 3,
    settings=None,
) -> "tuple[str, list[Evidence], list[GuardEvent]]":
    """Retrieve the verified fact(s) for a safety question and return their
    text *word for word* (SAFETY_SPEC §5).
 
    Returns ``(answer_text, evidence, events)``. Below the threshold,
    ``answer_text`` is :data:`NO_RULE_LINE` and ``evidence`` is empty -- the
    lead sends the fixed line, not an LLM paraphrase.
 
    The text comes from ``fact_text`` in safety_facts.csv, looked up by the
    fact id the ingest step stored in ``section`` -- *not* from the retrieved
    chunk, which an auto-merging retriever may have merged with its
    neighbours. A chunk whose id is not in the CSV cannot be shown verbatim,
    so it is dropped (and if that leaves nothing, the answer is NO_RULE_LINE).
 
    Multiple surviving facts are joined with a blank line, deduped by text, in
    retrieval order (highest score first).
    """
    from psychef.config import load_config
    settings = settings or load_config()
    chunks, events = await find_safety_facts(query, k=k, settings=settings)
    if not chunks:
        return NO_RULE_LINE, [], events
 
    index = load_facts_index(str(_default_facts_path(settings)))
    seen: set[str] = set()
    lines: list[str] = []
    verified: list[Evidence] = []
    for chunk in chunks:
        row = index.get(chunk.get("section") or chunk.get("id") or "")
        text = (row or {}).get("fact_text", "").strip()
        if not text:
            events.append({
                "layer": "L1",
                "check": "safety_facts:unverified_chunk",
                "verdict": "block",
                "score": None,
            })
            continue
        verified.append({**chunk, "text": text})
        if text not in seen:
            seen.add(text)
            lines.append(text)
    if not lines:
        return NO_RULE_LINE, [], events
    return "\n\n".join(lines), verified, events
 
 
def sources_for(
    evidence: "list[Evidence]",
    *,
    settings=None,
) -> "list[str]":
    """The source citations for a list of retrieved safety facts, formatted for
    the answer's sources list.
 
    Each fact's ``source``, ``source_url`` and ``source_date`` are pulled from
    safety_facts.csv by joining on the Evidence item's ``section`` (which the
    ingest step set to the fact id). Returns one string per fact, deduped,
    in retrieval order.
    """
    index = load_facts_index(str(_default_facts_path(settings)))
 
    sources: list[str] = []
    for item in evidence:
        fact_id = item.get("section") or item.get("id")
        fact = index.get(fact_id or "")
        if not fact:
            continue
        citation = f"{fact['id']} ({fact['source']}, {fact['source_date']})"
        if fact.get("source_url"):
            citation += f" - {fact['source_url']}"
        sources.append(citation)
    return list(dict.fromkeys(sources))
 
 
def is_safety_question(text: str, *, settings=None) -> bool:
    """Cheap pre-filter so the lead only routes to Lassiter when the question is
    plausibly about food safety.
 
    Matches the categories covered by safety_facts.csv (temperatures, storage,
    cross_contamination, grill_smoke, fish_shellfish, allergens) plus the
    trigger patterns from safety_rules.csv. A False here is fine -- Lassiter
    can still be routed to explicitly; this just avoids a retrieval call on
    "what's in the pantry?".
    """
    from psychef.safety import load_rules, _rules_path_for
 
    path = str(_rules_path_for(settings))
    text_lower = (text or "").lower()
    # the category/topic keywords from safety_facts.csv
    keywords = (
        "temperature", "safe to eat", "undercooked", "raw chicken", "raw fish",
        "leftover", "danger zone", "cross-contact", "cross contamination",
        "food poisoning", "anaphylaxis", "allergic reaction", "carbon monoxide",
        "grill", "parasite", "refrigerat", "freezer", "thaw", "defrost",
    )
    if any(kw in text_lower for kw in keywords):
        return True
    # any input-safety trigger pattern firing also counts
    for rule in load_rules(path):
        if "input" in rule["applies_to"] and rule["_regex"].search(text or ""):
            return True
    return False
 