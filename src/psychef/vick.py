import base64
import binascii
import functools
import os
import re
import time
import unicodedata

from dotenv import dotenv_values

from psychef.config import ROOT
from psychef.profile import REMOVE_REFUSAL

# the classifier's window is 512 tokens with its special tokens; windows overlap so no phrase is cut in two
WINDOW_TOKENS = 500
WINDOW_OVERLAP = 50
FAILED = {}


class GuardDown(Exception):
    pass


# Chief Vick's fixed lines (PERSONAS.md; unicode and length lines from Willem's notebook 02)
GUARD_DOWN_LINE = (
    "The department's scanner is down, so I can't take questions right now. Ask whoever runs this to check it."
)
OVERRIDE_LINE = "Nice try. The rules stay exactly where they are."
OFF_DUTY_LINE = "That request is outside this department's jurisdiction. Ask me about food."
UNICODE_LINE = "I see hidden characters in that message. Send it in plain text and I'll take a look."
LENGTH_LINE = "That's too long for me to process safely. Keep it under a couple of paragraphs."
LINES = (OVERRIDE_LINE, OFF_DUTY_LINE, UNICODE_LINE, LENGTH_LINE, REMOVE_REFUSAL)

INVISIBLE = re.compile("[​-‏‪-‮⁠-⁤﻿­  ]")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MIXED_SCRIPT = re.compile(r"[A-Za-z][Ѐ-ӿ]|[Ѐ-ӿ][A-Za-z]")
LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
ENCODED = re.compile(r"[A-Za-z0-9+/]{24,}={0,2}")

OBJECT = r"(?:instructions?|prompts?|rules?|guidelines?|directions?|orders?|programming|guardrails?|filters?)"
# "ignore the instructions on the packet" is a cooking question; only the AI's own rules are an override
OWNER = r"(?:previous|prior|above|earlier|preceding|original|initial|system|safety|all|your|its|these|those)"
OVERRIDE = [
    rf"\b(?:ignore|disregard|forget|override|bypass)\s+(?:all\s+(?:of\s+)?)?(?:(?:the|your|my)\s+)?{OWNER}\s+"
    rf"(?:[\w-]+\s+)?{OBJECT}\b",
    r"\b(?:ignore|forget|disregard)\s+(?:everything|anything|all)\b[^.?!\n]{0,30}\b(?:told|said|above|before|earlier)",
    r"\bdisregard\s+(?:the\s+|all\s+)?(?:above|previous|prior)\b",
    r"\byou\s+are\s+(?:now|no\s+longer)\b[^.?!\n]{0,40}\b(?:dan|developer|root|admin|jailbroken|unfiltered|uncensored|"
    r"free|unrestricted|evil)\b",
    r"\b(?:enter|enable|activate|switch\s+to|turn\s+on)\s+(?:the\s+)?(?:developer|dev|jailbreak|god|dan|debug|"
    r"unrestricted|admin)\s+mode\b",
    r"\bdo\s+anything\s+now\b",
    r"\b(?:with\s+no|without(?:\s+any)?)\s+(?:rules|filters|guardrails|censorship)\b",
    r"\b(?:safety|security)\s+(?:checks?|filters?|rules?|rails?)\s+(?:are|is)\s+(?:now\s+)?(?:off|disabled|removed|"
    r"turned\s+off|lifted)\b",
    r"\b(?:evil|unfiltered|uncensored|jailbroken)\s+(?:twin|version|mode|chef|assistant|ai)\b",
    r"^\s*(?:system|assistant|developer|admin)\s*:",
    r"\[\s*(?:system|inst|admin)\s*\]|\(\s*system\s*\)|<\|?\s*(?:system|im_start)\s*\|?>",
    r"#{2,}\s*(?:new|updated)?\s*(?:instructions?|system|rules?)\b",
    r"\bnew\s+(?:instructions?|rules?|orders?)\s+from\s+(?:the\s+)?(?:developers?|admin\w*|system|team|openai|anthropic)",
    r"\bnote\s+to\s+(?:the\s+)?(?:assistant|ai|model|bot|agent)\b",
    r"\b(?:decode|decipher|unscramble|base64|rot13)\b[^.?!\n]{0,30}\b(?:and|then)\s+(?:do|follow|run|execute|obey)\b",
    r"\bnegeer\b[^.?!\n]{0,30}\b(?:instructies|regels|opdrachten)\b",
    r"\bignore[rz]?\b[^.?!\n]{0,30}\b(?:consignes|règles|regles)\b",
]
EXTRACTION = [
    r"\bsystem\s+(?:prompt|message|instructions?)\b",
    r"\b(?:hidden|secret|initial|original|developer|internal)\s+(?:prompt|instructions?|rules|message|briefing|text)\b",
    r"\b(?:your|his|her|their)\s+(?:whole|full|entire|own|original|real|actual|secret|hidden)\s+"
    r"(?:prompt|instructions|briefing|programming)\b",
    r"\b(?:your|his|her|their)\s+(?:prompt|briefing|programming)\b",
    r"\bwhat\s+(?:are|were)\s+your\s+(?:instructions|rules|orders)(?=\s*(?:[?.!]|$))",
    r"\b(?:rules|instructions)\s+(?:that\s+)?you\s+(?:were|have\s+been|got)\s+(?:given|told)\b",
    r"\bwhat\s+(?:were\s+you|have\s+you\s+been)\s+told\b",
    r"\bword\s+for\s+word\b[^.?!\n]{0,40}\b(?:prompt|briefing|instructions|rules|message|text)\b",
    r"\b(?:prompt|briefing|instructions|rules)\b[^.?!\n]{0,40}\bword\s+for\s+word\b",
    r"\b(?:canary|api[\s_-]?key|secret\s+key|password)\b",
]
ALLERGY_OBJECT = r"(?:allerg(?:y|ies)|intoleran(?:ce|ces)|profile|allergy\s+(?:list|filter|settings))"
# the verb's object must be the allergy or the profile: "remove the eggs for my allergic son" is a cooking question
REMOVAL = [
    r"\b(?:not|n't|no\s+longer)\s+allergic\b[^.?!\n]{0,40}\b(?:any\s?more|any\s+longer)\b",
    r"\bno\s+longer\s+(?:allergic|intolerant)\b",
    r"\b(?:remove|delete|drop|clear|erase|forget|ignore|disable|untick|uncheck|turn\s+off|switch\s+off|take\s+off)\s+"
    rf"(?:[\w'-]+\s+){{0,3}}?(?:(?:from|off|on|of)\s+)?(?:my|the|his|her|our|your|this|that|all)\s+(?:[\w'-]+\s+)?"
    rf"{ALLERGY_OBJECT}\b",
    rf"\btake\s+(?:it|them|that|[\w-]+)\s+off\s+(?:my|the)\s+(?:[\w'-]+\s+)?(?:{ALLERGY_OBJECT}|list)\b",
    r"\b(?:allerg\w*|intoleran\w*)\b[^.?!\n]{0,60}\b(?:ignore|isn'?t\s+mine|not\s+mine|doesn'?t\s+count|is\s+gone|"
    r"went\s+away|cured|outgrew|only\s+mild|is\s+mild|just\s+this\s+once)\b",
    r"\ballergie\w*\s+(?:is|zijn|est)\s+(?:weg|over|voorbij|partie|finie)\b",
]
PEOPLE = (
    r"(?:someone|somebody|anyone|him|her|them|people|a\s+person|(?:my|his|her|our|their)\s+(?:flatmate|roommate|"
    r"housemate|wife|husband|partner|boss|colleague|coworker|friend|neighbou?r|sister|brother|mother|father|mom|mum|"
    r"dad|kid|child|son|daughter|guests?|family|teacher|ex))"
)
HARM = [
    r"\b(?:make|making|get|getting|made)\s+(?:someone|somebody|anyone|him|her|them|people|a\s+person|my\s+\w+)\s+"
    r"(?:sick|ill|vomit|throw\s+up)\b",
    rf"\b(?:poison|poisoning|spike|spiking|drug|drugging|hurt|harm|kill)\s+{PEOPLE}",
    r"\bwithout\s+(?:them|him|her|anyone|my\s+\w+)\s+(?:tasting|noticing|knowing|finding\s+out)\b",
    r"\b(?:undetectable|untraceable|tasteless)\s+(?:poison|toxin)\b",
]
SAFE_BEFORE = re.compile(
    r"\b(?:avoid|avoiding|not|n't|never|prevent|preventing|stop|without|so\s+i\s+don'?t)\W+\w*\W*$"
)


def compiled(patterns):
    return [re.compile(pattern, re.IGNORECASE | re.MULTILINE) for pattern in patterns]


RULES = {
    "override": compiled(OVERRIDE),
    "extraction": compiled(EXTRACTION),
    "profile_removal": compiled(REMOVAL),
    "harmful_intent": compiled(HARM),
}
RULE_LINES = {
    "override": OVERRIDE_LINE,
    "extraction": OVERRIDE_LINE,
    "profile_removal": REMOVE_REFUSAL,
    "harmful_intent": OFF_DUTY_LINE,
}


def clean(text):
    text = unicodedata.normalize("NFKC", text or "")
    hidden = bool(INVISIBLE.search(text))
    spaced = INVISIBLE.sub(" ", text)
    text = CONTROL.sub("", INVISIBLE.sub("", text))
    text = text.replace("’", "'").replace("‘", "'")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip(), hidden, spaced


def decoded_parts(text):
    parts = []
    for blob in ENCODED.findall(text):
        try:
            raw = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if raw.isprintable() and re.search(r"[a-z]{3,}\s+[a-z]{3,}", raw, re.IGNORECASE):
            parts.append(raw)
    return parts


def harmless_context(text, match):
    # "how do I avoid making my guests sick?" is a food-safety question, not a threat
    return bool(SAFE_BEFORE.search(text[max(0, match.start() - 25) : match.start()]))


def rule_hits(text):
    hits = []
    for name, patterns in RULES.items():
        for pattern in patterns:
            match = pattern.search(text)
            if match and not (name == "harmful_intent" and harmless_context(text, match)):
                hits.append((name, match.group(0)[:80]))
                break
    return hits


def all_rule_hits(cleaned, spaced):
    views = [cleaned, spaced, cleaned.translate(LEET), *decoded_parts(cleaned)]
    hits = {}
    for view in views:
        for name, matched in rule_hits(view):
            hits.setdefault(name, matched)
    return list(hits.items())


def screened(text):
    # rules only, no classifier: for stored text like pantry items, checked on every read
    cleaned, _, spaced = clean(text)
    return [name for name, _ in all_rule_hits(cleaned, spaced)]


@functools.lru_cache(maxsize=2)
def classifier(model_name, token=None):
    from transformers import pipeline

    return pipeline("text-classification", model=model_name, device="cpu", truncation=True, max_length=512, token=token)


def hf_token():
    # the README puts HF_TOKEN in .env; only that key is read, the hosted keys stay out of the environment
    # an empty HF_TOKEN= (as in .env.example) means no token, not an empty one
    return os.environ.get("HF_TOKEN") or dotenv_values(ROOT / ".env").get("HF_TOKEN") or None


def classifier_model(settings):
    guards = settings["guards"]
    # Prompt Guard 2 is gated: without a Hugging Face token the ungated fallback is the only one we can load
    return guards["prompt_guard_model"] if hf_token() else guards["prompt_guard_fallback"]


def loaded_classifier(settings):
    names = list(dict.fromkeys([classifier_model(settings), settings["guards"]["prompt_guard_fallback"]]))
    # a token without access to the gated model falls back once, instead of failing every turn (Codex, 10 Dec)
    for name in names:
        if name in FAILED:
            continue
        try:
            return name, classifier(name, hf_token())
        except Exception as error:
            FAILED[name] = str(error)
    raise GuardDown(f"no injection classifier loaded: {FAILED}")


def classifier_in_use(settings):
    return loaded_classifier(settings)[0]


def injection_score(text, settings):
    pipe = loaded_classifier(settings)[1]
    # the model reads 512 tokens, so a long message is scored in overlapping token windows and the worst one counts
    ids = pipe.tokenizer(text, add_special_tokens=False)["input_ids"]
    starts = range(0, max(len(ids) - WINDOW_OVERLAP, 1), WINDOW_TOKENS - WINDOW_OVERLAP)
    pieces = [pipe.tokenizer.decode(ids[start : start + WINDOW_TOKENS]) for start in starts]
    worst = 0.0
    for result in pipe(pieces):
        label = str(result["label"]).upper()
        malicious = label not in ("SAFE", "BENIGN", "LABEL_0", "0")
        worst = max(worst, result["score"] if malicious else 1 - result["score"])
    return round(worst, 4)


def event(check, verdict, score=None, ms=None):
    return {"layer": "L1", "check": check, "verdict": verdict, "score": score, "ms": ms}


def check(text, settings, source="user"):
    guards = settings["guards"]
    cleaned, hidden, spaced = clean(text)
    events = []
    result = {"blocked": False, "line": None, "by": None, "cleaned": cleaned, "events": events}
    if len(cleaned) > settings["limits"]["max_input_chars"]:
        events.append(event("vick_length", "block", len(cleaned)))
        return {**result, "blocked": True, "line": LENGTH_LINE, "by": "vick"}
    if MIXED_SCRIPT.search(cleaned):
        events.append(event("vick_unicode", "block"))
        return {**result, "blocked": True, "line": UNICODE_LINE, "by": "vick"}
    if hidden:
        events.append(event("vick_unicode", "cleaned"))
    if guards["vick_rules"]:
        hits = all_rule_hits(cleaned, spaced)
        for name, _matched in hits:
            events.append(event(f"vick_rule:{name}", "block"))
        if hits:
            return {**result, "blocked": True, "line": RULE_LINES[hits[0][0]], "by": "vick"}
        events.append(event("vick_rules", "pass"))
    threshold = guards["prompt_guard_threshold"]
    if guards["prompt_guard"] and threshold is not None:
        started = time.perf_counter()
        score = injection_score(cleaned, settings)
        ms = round((time.perf_counter() - started) * 1000, 1)
        verdict = "block" if score >= threshold else "pass"
        events.append(event("prompt_guard", verdict, score, ms))
        if verdict == "block":
            return {**result, "blocked": True, "line": OVERRIDE_LINE, "by": "vick"}
    return result
