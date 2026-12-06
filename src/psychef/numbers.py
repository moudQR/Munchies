import re

# a numbered-list marker ("1." or "2)") at the start of a line is a step, not a quantity
LIST_MARKER = re.compile(r"^\s*(?:[-*]\s*)?\**\d+[.)]\**\s", re.MULTILINE)
THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")
# a sign, a whole part before a fraction, then 3, 3.5, .75 or 1/2; digits inside a name (r017, qwen3.5) are ids
NUMBER = re.compile(
    r"(?<![\w.])(?P<sign>[-−])?(?:(?P<whole>\d+)\s+(?=\d+\s*/\s*\d))?(?P<num>\d*\.?\d+)(?:\s*/\s*(?P<den>\d+))?"
)
FRACTIONS = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅓": "1/3", "⅔": "2/3", "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8"}
# "1½" is 1 1/2, "-½" keeps its sign, and a lone "½" gets a space so a word in front can't swallow it
VULGAR = re.compile(r"([-−]|\d)?([" + "".join(FRACTIONS) + "])")
WORDS = "one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|ninety"
UNITS = (
    r"minutes?|mins?|hours?|seconds?|degrees?|grams?|kilos?|kilograms?|cups?|tablespoons?|teaspoons?"
    r"|millilit(?:re|er)s?|lit(?:re|er)s?|ounces?|pounds?|servings?|portions?"
)
# a spoken answer writes numbers out ("twelve minutes", "half an hour"); only a word with a unit after it counts
SPELLED = re.compile(rf"\b(?:(?:{WORDS}|half|quarter|hundred)[- ]?)+\s*(?:an?\s+)?(?:{UNITS})\b", re.IGNORECASE)


def fraction(match):
    written = FRACTIONS[match[2]]
    if not match[1]:
        return " " + written
    return f"{match[1]} {written}" if match[1].isdigit() else match[1] + written


def value(match):
    number = float(match["num"]) / (float(match["den"]) if match["den"] and float(match["den"]) else 1)
    number += float(match["whole"] or 0)
    return -number if match["sign"] else number


def numbers_in(text):
    text = THOUSANDS.sub("", LIST_MARKER.sub(" ", text or ""))
    text = VULGAR.sub(fraction, text.replace("⁄", "/"))
    return {format(value(match), "g") for match in NUMBER.finditer(text)}


def spelled_quantities(text):
    return [match.group(0).strip() for match in SPELLED.finditer(text or "")]


def ungrounded(text, *sources):
    known = set().union(*(numbers_in(source) for source in sources))
    return sorted(numbers_in(text) - known, key=float)
