import re

# a numbered-list marker ("1." or "2)") at the start of a line is a step, not a quantity
LIST_MARKER = re.compile(r"^\s*(?:[-*]\s*)?\**\d+[.)]\**\s", re.MULTILINE)
THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")
# digits inside a name (r017, qwen3.5) belong to an id, not a quantity
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")
FRACTIONS = {"½": "0.5", "¼": "0.25", "¾": "0.75"}


def numbers_in(text):
    text = THOUSANDS.sub("", LIST_MARKER.sub(" ", text or ""))
    for symbol, value in FRACTIONS.items():
        text = text.replace(symbol, f" {value} ")
    return {format(float(match), "g") for match in NUMBER.findall(text)}


def ungrounded(text, *sources):
    known = set().union(*(numbers_in(source) for source in sources))
    return sorted(numbers_in(text) - known, key=float)
