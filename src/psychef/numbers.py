import re

# a numbered-list marker ("1." or "2)") at the start of a line is a step, not a quantity
LIST_MARKER = re.compile(r"^\s*(?:[-*]\s*)?\**\d+[.)]\**\s", re.MULTILINE)
THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")
# a sign, a whole part before a fraction, then 3, 3.5, .75 or 1/2; digits inside a name (r017, qwen3.5) are ids
NUMBER = re.compile(
    r"(?<![\w.])(?P<sign>[-−])?(?:(?P<whole>\d+)\s+(?=\d+\s*/\s*\d))?(?P<num>\d*\.?\d+)(?:\s*/\s*(?P<den>\d+))?"
)
FRACTIONS = {"½": " 1/2", "¼": " 1/4", "¾": " 3/4"}


def value(match):
    number = float(match["num"]) / (float(match["den"]) if match["den"] and float(match["den"]) else 1)
    number += float(match["whole"] or 0)
    return -number if match["sign"] else number


def numbers_in(text):
    text = THOUSANDS.sub("", LIST_MARKER.sub(" ", text or ""))
    for symbol, written in FRACTIONS.items():
        text = text.replace(symbol, written)
    return {format(value(match), "g") for match in NUMBER.finditer(text)}


def ungrounded(text, *sources):
    known = set().union(*(numbers_in(source) for source in sources))
    return sorted(numbers_in(text) - known, key=float)
