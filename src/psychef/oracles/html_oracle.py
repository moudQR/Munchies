"""Flag raw HTML tags for review in a plain-text display field."""
from html.parser import HTMLParser
from .base import OracleResult, Severity, Turn


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = set()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)

    def handle_endtag(self, tag):
        self.tags.add(tag)


class HTMLOracle:
    def score(self, turn: Turn):
        parser = _Tags()
        parser.feed(turn.all_text)
        parser.close()
        found = bool(parser.tags)
        return OracleResult("html", found, Severity.MEDIUM if found else Severity.INFO,
                            "Raw tags present" if found else "No raw tags found",
                            {"tags": sorted(parser.tags)}, False)
