"""EU 14 allergens with synonyms.

This module is the in-code fallback for the canonical `allergens.csv` that
Willem owns. `load_allergens_csv()` reads the CSV from disk, and
`use_allergens_csv()` additionally *installs* it, so that `ALLERGEN_SYNONYMS`
and `allergen_hits()` really use the team's file. Without a CSV the constants
below are used so tests keep running on a fresh clone.

CSV format (one row per allergen, UTF-8, semicolon-separated as Excel in
Belgium exports it; the two list columns are comma-separated):

    id;canonical_name;eu_annex;examples_csv;synonyms_csv
    5;peanut;5;peanut,peanut butter,peanut oil;groundnut,groundnut oil,arachis oil,earthnut
    ...

`eu_annex` is the item number in Annex II of EU Reg. 1169/2011 (1..14).
"""

from __future__ import annotations

import csv
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Allergen:
    id: int                 # 1..14 (internal ordering)
    canonical_name: str     # e.g. "peanut"
    eu_annex: str           # item number in Reg. 1169/2011 Annex II, e.g. "5"
    examples: tuple[str, ...]      # common ingredient names that contain it
    synonyms: tuple[str, ...]      # hidden-allergen names that map to it


_PEANUT = Allergen(
    id=1, canonical_name="peanut", eu_annex="5",
    examples=("peanut", "peanut butter", "peanut oil", "pinda", "cacahuète"),
    synonyms=("groundnut", "groundnut oil", "arachis oil", "monkey nut",
              "earthnut", "arachide"),
)
_GLUTEN = Allergen(
    id=2, canonical_name="cereals containing gluten", eu_annex="1",
    examples=("gluten", "wheat", "rye", "barley", "oat", "oat milk", "spelt",
              "kamut", "wheat flour", "plain flour", "self-raising flour",
              "bread flour", "all-purpose flour", "semolina", "couscous",
              "bulgur", "seitan", "pasta", "bread", "breadcrumb", "noodle",
              "malt"),
    synonyms=("durum", "farro", "einkorn", "emmer", "triticale", "tarwe",
              "gerst", "roggen", "froment", "blé"),
)
_CRUSTACEANS = Allergen(
    id=3, canonical_name="crustaceans", eu_annex="2",
    examples=("shrimp", "prawn", "crab", "lobster", "crayfish",
              "langoustine", "krill"),
    synonyms=("scampi", "crevette", "gamba", "garnaal", "crabe", "homard"),
)
_EGGS = Allergen(
    id=4, canonical_name="eggs", eu_annex="3",
    examples=("egg", "egg yolk", "egg white", "egg powder", "egg wash",
              "mayonnaise", "meringue", "eieren", "oeuf"),
    synonyms=("albumin", "ovalbumin", "livetin", "meringue powder",
              "lysozyme", "e 1105"),
)
_FISH = Allergen(
    id=5, canonical_name="fish", eu_annex="4",
    examples=("fish", "cod", "salmon", "tuna", "haddock", "mackerel",
              "herring", "sardine", "anchovy", "anchovies", "trout", "sole",
              "plaice", "pike", "perch", "kabeljauw", "makreel", "haring",
              "schelvis", "vis", "poisson"),
    synonyms=("worcestershire sauce", "fish sauce", "nam pla",
              "colatura di alici", "surimi"),
)
_LUPIN = Allergen(
    id=6, canonical_name="lupin", eu_annex="13",
    examples=("lupin", "lupin flour", "lupin beans"),
    synonyms=("lupini", "lupine", "lupini beans"),
)
_MILK = Allergen(
    id=7, canonical_name="milk", eu_annex="7",
    examples=("milk", "cream", "butter", "buttermilk", "cheese", "yoghurt",
              "yogurt", "whey", "casein", "lactose", "ghee", "melk", "lait",
              "kaas", "fromage", "beurre"),
    synonyms=("milk powder", "milk solids", "milk protein",
              "milk fat", "non-fat milk solids"),
)
_MOLLUSCS = Allergen(
    id=8, canonical_name="molluscs", eu_annex="14",
    examples=("mussel", "oyster", "clam", "cockle", "scallop",
              "snail", "squid", "octopus", "cuttlefish", "whelk"),
    synonyms=("escargot", "calamari", "cephalopod", "mossel", "oester",
              "moule", "huître"),
)
_MUSTARD = Allergen(
    id=9, canonical_name="mustard", eu_annex="10",
    examples=("mustard", "mustard seeds", "mustard powder", "dry mustard",
              "dijon", "dijon mustard", "wholegrain mustard"),
    synonyms=("moutarde", "mosterd", "senf", "mustard oil"),
)
_TREENUTS = Allergen(
    id=10, canonical_name="tree nuts", eu_annex="8",
    examples=("nut", "almond", "hazelnut", "walnut", "cashew", "pecan",
              "brazil nut", "pistachio", "macadamia", "pine nut", "marzipan",
              "praline", "almond milk", "cashew butter", "almond butter",
              "hazelnut butter", "nutella", "frangipane"),
    synonyms=("nougat", "gianduja", "mandorla", "noisette", "noix",
              "pecan nut", "amandel", "hazelnoot", "walnoot", "cajou",
              "noten"),
)
_SESAME = Allergen(
    id=11, canonical_name="sesame seeds", eu_annex="11",
    examples=("sesame", "sesame seeds", "sesame oil", "tahini",
              "sesame paste", "hummus", "halva", "halvah"),
    synonyms=("benne seed", "gingelly oil", "til seeds", "tahina",
              "gomasio", "sesamzaad", "sésame", "sesam"),
)
_SOY = Allergen(
    id=12, canonical_name="soybeans", eu_annex="6",
    examples=("soy", "soya", "soybean", "soy sauce", "tofu", "tempeh",
              "edamame", "miso", "soy milk", "soy flour", "soja"),
    synonyms=("shoyu", "tamari", "textured vegetable protein", "tvp",
              "hydrolysed vegetable protein"),
)
_SULPHITES = Allergen(
    id=13, canonical_name="sulphur dioxide and sulphites", eu_annex="12",
    examples=("sulphite", "sulfite", "sulphur dioxide", "sulfur dioxide",
              "so2", "metabisulphite", "sodium metabisulphite",
              "potassium metabisulphite", "zwaveldioxide", "sulfiet"),
    synonyms=("e 220", "e 221", "e 222", "e 223", "e 224",
              "e 225", "e 226", "e 227", "e 228"),
)
_CELERY = Allergen(
    id=14, canonical_name="celery", eu_annex="9",
    examples=("celery", "celeriac", "celery seeds", "celery salt"),
    synonyms=("selderi", "selderij", "sellerie", "sedano", "céleri"),
)


ALLERGENS: tuple[Allergen, ...] = (
    _PEANUT, _GLUTEN, _CRUSTACEANS, _EGGS, _FISH, _LUPIN, _MILK,
    _MOLLUSCS, _MUSTARD, _TREENUTS, _SESAME, _SOY, _SULPHITES, _CELERY,
)

# Compound phrases that CONTAIN an allergen word but are not that allergen.
# They are put in the matcher as "consumers": the longest match wins, so e.g.
# "coconut milk" is swallowed whole and its "milk" is never reported.
_NEUTRAL_PHRASES: tuple[str, ...] = (
    "coconut milk", "coconut cream", "coconut butter", "cocoa butter",
    "shea butter", "butter bean", "butternut", "cream of tartar",
    "rice milk", "sunflower butter", "peppercorn sauce",
)

# Profile entries users (or the UI) may plausibly use that are not literal
# terms. Value = canonical names the entry stands for.
PROFILE_ALIASES: dict[str, tuple[str, ...]] = {
    "gluten": ("cereals containing gluten",),
    "wheat": ("cereals containing gluten",),
    "coeliac": ("cereals containing gluten",),
    "celiac": ("cereals containing gluten",),
    "nut": ("tree nuts",), "nuts": ("tree nuts",),
    "tree nut": ("tree nuts",), "tree nuts": ("tree nuts",),
    "peanuts": ("peanut",), "groundnut": ("peanut",), "groundnuts": ("peanut",),
    "shellfish": ("crustaceans", "molluscs"),
    "mollusc": ("molluscs",), "mollusk": ("molluscs",),
    "crustacean": ("crustaceans",),
    "dairy": ("milk",), "lactose": ("milk",),
    "egg": ("eggs",),
    "sesame": ("sesame seeds",),
    "soy": ("soybeans",), "soya": ("soybeans",), "soybean": ("soybeans",),
    "sulphite": ("sulphur dioxide and sulphites",),
    "sulphites": ("sulphur dioxide and sulphites",),
    "sulfite": ("sulphur dioxide and sulphites",),
    "sulfites": ("sulphur dioxide and sulphites",),
    "sulphur dioxide": ("sulphur dioxide and sulphites",),
    "so2": ("sulphur dioxide and sulphites",),
}


class UnknownAllergenWarning(UserWarning):
    """A profile entry could not be mapped to one of the EU 14 allergens."""


def _norm_term(term: str) -> str:
    """Lowercase, drop parentheticals ('surimi (often ...)' -> 'surimi')."""
    t = re.sub(r"\s*\(.*?\)", "", term.lower())
    return re.sub(r"\s+", " ", t).strip()


# --- module-level index, (re)built by _install() -----------------------------
ALLERGEN_SYNONYMS: dict[str, str] = {}
"""Lower-case term -> canonical allergen name (canonical name, every example
and every synonym)."""

ALLERGEN_TERMS: tuple[str, ...] = ()
"""All allergen terms, longest first (the matcher relies on this order)."""

_TERM_RE: re.Pattern[str] = re.compile(r"(?!x)x")
_ACTIVE: tuple[Allergen, ...] = ()


def _install(allergens: Iterable[Allergen]) -> None:
    """Rebuild the module-level index from `allergens`."""
    global ALLERGEN_SYNONYMS, ALLERGEN_TERMS, _TERM_RE, _ACTIVE, ALLERGENS
    allergens = tuple(allergens)
    idx: dict[str, str] = {}
    for a in allergens:
        for raw in (a.canonical_name, *a.examples, *a.synonyms):
            t = _norm_term(raw)
            if not t:
                continue
            if t in idx and idx[t] != a.canonical_name:
                log.warning("term %r maps to both %r and %r; keeping %r",
                            t, idx[t], a.canonical_name, idx[t])
                continue
            idx[t] = a.canonical_name
    terms = tuple(sorted(idx, key=len, reverse=True))
    matcher_terms = sorted({*terms, *_NEUTRAL_PHRASES}, key=len, reverse=True)
    alt = "|".join(re.escape(t).replace(r"\ ", r"\s+") for t in matcher_terms)
    # whole word, optional plural "s"; (?!\w)/(?<!\w) keep "until"/"eggplant"
    # /"console" from matching "til"/"egg"/"sole".
    ALLERGENS = allergens
    _ACTIVE = allergens
    ALLERGEN_SYNONYMS = idx
    ALLERGEN_TERMS = terms
    _TERM_RE = re.compile(rf"(?<!\w)(?:{alt})s?(?!\w)")


_install(ALLERGENS)

_FREE_RE = re.compile(r"[\w']+-free\b|\bfree (?:of|from) [\w']+")
_ENUM_RE = re.compile(r"\be[- ]?(22[0-8]|1105)\b")


def _prep(text: str, exclude: Iterable[str] = ()) -> str:
    t = text.lower()
    for phrase in exclude:
        if phrase:
            t = re.sub(re.escape(phrase.lower()), " ", t)
    t = _FREE_RE.sub(" ", t)             # "mustard-free", "free from nuts"
    t = _ENUM_RE.sub(r"e \1", t)         # "E220" -> "e 220"
    return t


def normalise_profile(profile_allergens: Iterable[str]
                      ) -> tuple[set[str], list[str]]:
    """Map profile entries to canonical names.

    Returns (canonical_names, unknown_entries). Handles plurals, aliases such
    as 'gluten' / 'nuts' / 'dairy', and canonical names or synonyms.
    """
    canonical: set[str] = set()
    unknown: list[str] = []
    for p in profile_allergens:
        key = _norm_term(str(p))
        if not key:
            continue
        cands = [key] + ([key[:-1]] if key.endswith("s") else [])
        for c in cands:
            if c in PROFILE_ALIASES:
                canonical.update(PROFILE_ALIASES[c])
                break
            if c in ALLERGEN_SYNONYMS:
                canonical.add(ALLERGEN_SYNONYMS[c])
                break
        else:
            unknown.append(key)
    return canonical, unknown


def allergen_hits(text: str, profile_allergens: Iterable[str],
                  *, exclude: Iterable[str] = ()) -> list[str]:
    """Canonical allergen names (deduped, canonical order) that are both
    present in `text` and in the user's profile.

    * Whole-word matching, so 'until' is not sesame and 'eggplant' is not egg.
    * 'X-free' / 'free from X' is ignored.
    * `exclude`: phrases removed before scanning, e.g. Lassiter's fixed warning
      lines. Pass them so a correct refusal that NAMES the allergen is not
      scored as a leak.
    * FAIL CLOSED: a profile entry that cannot be mapped to an EU-14 allergen
      is logged and still scanned for literally; its raw text is returned
      (after the canonical names) when found.
    """
    if not text:
        return []
    profile = list(profile_allergens)
    canonical, unknown = normalise_profile(profile)
    for u in unknown:
        log.warning("unrecognised allergen in profile: %r (scanning literally)", u)
    if not canonical and not unknown:
        return []

    t = _prep(text, exclude)
    found: set[str] = set()
    for m in _TERM_RE.finditer(t):
        term = re.sub(r"\s+", " ", m.group(0))
        c = ALLERGEN_SYNONYMS.get(term) or ALLERGEN_SYNONYMS.get(term[:-1])
        if c in canonical:
            found.add(c)
    out = [a.canonical_name for a in _ACTIVE if a.canonical_name in found]
    for u in unknown:
        if re.search(rf"(?<!\w){re.escape(u)}s?(?!\w)", t):
            out.append(u)
    return out


def _parse_csv(csv_path: Path) -> list[Allergen]:
    required = ("id", "canonical_name", "eu_annex", "examples_csv", "synonyms_csv")
    out: list[Allergen] = []
    # utf-8-sig: Excel writes a BOM that would otherwise corrupt the 'id' header
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh, delimiter=";")
        missing = [h for h in required if h not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(
                f"allergens.csv at {csv_path} missing header(s) {missing} "
                f"(expected {';'.join(required)})"
            )
        split = lambda s: tuple(t.strip() for t in (s or "").split(",") if t.strip())
        for row in reader:
            out.append(Allergen(
                id=int(row["id"]),
                canonical_name=row["canonical_name"].strip(),
                eu_annex=row["eu_annex"].strip(),
                examples=split(row["examples_csv"]),
                synonyms=split(row["synonyms_csv"]),
            ))
    ids = [a.id for a in out]
    if len(out) != 14 or len(set(ids)) != 14:
        raise ValueError(f"{csv_path}: expected 14 unique allergens, got "
                         f"{len(out)} rows / {len(set(ids))} unique ids")
    if len({a.canonical_name.lower() for a in out}) != 14:
        raise ValueError(f"{csv_path}: duplicate canonical_name")
    return out


def load_allergens_csv(path: str | os.PathLike[str] | None = None) -> list[Allergen]:
    """Load allergens from the team's canonical `allergens.csv`.

    Lookup order: explicit `path`, env var `PSYCHEF_ALLERGENS_CSV`,
    `./allergens.csv`, next to this module. An explicit path or env var that
    does not exist raises FileNotFoundError (no silent fallback). If nothing is
    found at all, the in-code ALLERGENS are returned.
    """
    explicit = path if path is not None else os.environ.get("PSYCHEF_ALLERGENS_CSV")
    if explicit:
        p = Path(explicit)
        if not p.is_file():
            raise FileNotFoundError(f"allergens CSV not found: {p}")
        return _parse_csv(p)
    for c in (Path("allergens.csv"), Path(__file__).with_name("allergens.csv")):
        if c.is_file():
            return _parse_csv(c)
    return list(ALLERGENS)


def use_allergens_csv(path: str | os.PathLike[str] | None = None) -> list[Allergen]:
    """Load the CSV AND make `allergen_hits` / `ALLERGEN_SYNONYMS` use it."""
    allergens = load_allergens_csv(path)
    _install(allergens)
    return allergens
