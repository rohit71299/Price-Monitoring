"""Turn car titles from different sites into comparable make / model / variant / year.

The same car is written differently on each site:

    Cars24    "2020 Tata NEXON XZ PLUS PETROL"
    CarDekho  "2020 Tata Nexon 1.2 Revotron XZ Plus"   (model attr "Tata Nexon",
                                                        model_name "Nexon 2017-2020")
    Spinny    "2023 Tata Nexon XZA Plus (S)"

`parse_title()` works from the title alone. `normalize_listing()` also uses the
make/model/variant/year the scrapers store in `attributes`, which is more reliable,
and falls back to the title.

Grouping keys:
- `group_key`   "tata:nexon:2020"          same make, model and year
- `variant_key` "xz plus"                  variant with engine names, fuel,
                                           transmission and emission tags removed
Both are heuristics: good for "show me this car across sites", not exact matches.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from scrapers.core.models import Listing

# Canonical make -> spellings seen on the sites (lowercase, hyphens as spaces).
MAKES: dict[str, tuple[str, ...]] = {
    "Audi": ("audi",),
    "BMW": ("bmw",),
    "BYD": ("byd",),
    "Chevrolet": ("chevrolet", "chevy"),
    "Citroen": ("citroen",),
    "Datsun": ("datsun",),
    "Fiat": ("fiat",),
    "Force Motors": ("force motors", "force"),
    "Ford": ("ford",),
    "Honda": ("honda",),
    "Hyundai": ("hyundai",),
    "Isuzu": ("isuzu",),
    "Jaguar": ("jaguar",),
    "Jeep": ("jeep",),
    "Kia": ("kia",),
    "Land Rover": ("land rover", "landrover"),
    "Lexus": ("lexus",),
    "Mahindra Renault": ("mahindra renault",),
    "Mahindra": ("mahindra",),
    "Maruti Suzuki": ("maruti suzuki", "maruti", "suzuki"),
    "Mercedes-Benz": ("mercedes benz", "mercedes"),
    "MG": ("mg motors", "mg motor", "mg", "morris garages"),
    "Mini": ("mini",),
    "Mitsubishi": ("mitsubishi",),
    "Nissan": ("nissan",),
    "Porsche": ("porsche",),
    "Renault": ("renault",),
    "Skoda": ("skoda",),
    "Ssangyong": ("ssangyong",),
    "Tata": ("tata",),
    "Toyota": ("toyota",),
    "VinFast": ("vinfast",),
    "Volkswagen": ("volkswagen", "vw"),
    "Volvo": ("volvo",),
}
_MAKE_LOOKUP = sorted(
    ((alias, make) for make, aliases in MAKES.items() for alias in aliases),
    key=lambda pair: -len(pair[0]),
)

# Models that are more than one word. Without this list a title-only parse takes
# one word as the model ("Grand i10 Nios" would become model "Grand").
MULTIWORD_MODELS: tuple[str, ...] = (
    "grand i10 nios", "grand i10", "i20 active", "i20 n line", "creta n line", "venue n line",
    "grand vitara", "s cross", "s presso", "wagon r", "swift dzire", "celerio x", "xl6",
    "innova crysta", "innova hycross", "urban cruiser hyryder", "urban cruiser", "land cruiser",
    "fortuner legender",
    "nexon ev", "tiago ev", "tigor ev", "punch ev", "tiago nrg", "harrier ev",
    "scorpio n", "scorpio classic", "xuv 3xo", "xuv 300", "xuv 400", "xuv 500", "xuv 700",
    "kuv 100", "bolero neo", "thar roxx",
    "city hybrid", "range rover evoque", "range rover sport", "range rover velar", "range rover",
    "discovery sport", "c class", "e class", "s class", "a class limousine", "gla class",
    "glc class", "gle class", "3 series gran limousine", "3 series", "5 series", "7 series",
    "x1", "kwid", "redi go", "go plus", "magnite", "hector plus", "zs ev", "comet ev",
    "seltos", "carens", "sonet", "kushaq", "slavia", "taigun", "virtus", "polo", "vento",
    "ecosport", "figo aspire", "kodiaq", "octavia", "superb",
)
_MULTIWORD_LOOKUP = sorted((m.split() for m in MULTIWORD_MODELS), key=len, reverse=True)

FUELS = {
    "petrol": "petrol", "diesel": "diesel", "cng": "cng", "icng": "cng", "lpg": "lpg",
    "electric": "electric", "ev": "electric", "hybrid": "hybrid",
}
# Words dropped from the variant key: engine names, fuel, transmission, emission norms.
_VARIANT_NOISE = {
    *FUELS, "mt", "at", "amt", "cvt", "dct", "dca", "manual", "automatic", "ivt", "tc",
    "bsiv", "bsvi", "bs4", "bs6", "bs iv", "bs vi", "revotron", "revotorq", "kappa", "crdi",
    "vtec", "ivtec", "tsi", "tdi", "mpi", "gdi", "vvt", "dualjet", "k12", "k10", "mhawk",
    "mstallion", "turbo", "dual", "tone", "dt", "dualtone", "roof", "edition",
    "1mt", "5mt", "6mt", "6at", "7dct", "7dca", "6amt", "5amt", "6dct",
}
_YEAR_RE = re.compile(r"\b(19[89]\d|20[0-4]\d)\b")
_YEAR_RANGE_RE = re.compile(r"\(?\b(?:19|20)\d{2}\s*-\s*(?:(?:19|20)\d{2}|present)\b\)?", re.IGNORECASE)
_ENGINE_SIZE_RE = re.compile(r"^\d\.\d+l?$")


@dataclass(frozen=True, slots=True)
class CarIdentity:
    make: str | None
    model: str | None
    variant: str | None
    year: int | None
    fuel: str | None = None

    @property
    def group_key(self) -> str | None:
        """'tata:nexon:2020', or None if make or model is unknown."""
        if not (self.make and self.model):
            return None
        return f"{_key(self.make)}:{_key(self.model)}:{self.year or ''}"

    @property
    def variant_key(self) -> str | None:
        return variant_key(self.variant)


def _key(text: str) -> str:
    """Letters and digits only: 'Wagon R' and 'WagonR' -> 'wagonr'."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _words(text: str) -> list[str]:
    return re.sub(r"[-_/]", " ", text).split()


def _display(word: str) -> str:
    """'NEXON' -> 'Nexon'; keep mixed/alphanumeric words ('i20', 'XUV700', 'C-Class')."""
    if word.isalpha() and (word.isupper() or word.islower()) and len(word) > 2:
        return word.capitalize()
    return word


def match_make(text: str) -> tuple[str | None, str]:
    """Return (canonical make, rest of text) if text starts with a known make."""
    words = _words(text)
    lowered = [w.lower() for w in words]
    for alias, make in _MAKE_LOOKUP:
        alias_words = alias.split()
        if lowered[: len(alias_words)] == alias_words:
            return make, " ".join(words[len(alias_words):])
    return None, text.strip()


def canonical_make(make: str | None) -> str | None:
    if not make:
        return None
    found, rest = match_make(make)
    return found if found and not rest else " ".join(_display(w) for w in make.split())


def clean_model(model: str | None, make: str | None = None) -> str | None:
    """'Tata Nexon' / 'NEXON' / 'Nexon 2017-2020' -> 'Nexon'."""
    if not model:
        return None
    text = _YEAR_RANGE_RE.sub(" ", model)
    if make:
        found, rest = match_make(text)
        if found == canonical_make(make):
            text = rest
    words = _words(text)
    if len(words) > 1 and words[0].lower() == "new":  # CarDekho: "New C-Class"
        words = words[1:]
    return " ".join(_display(w) for w in words) or None


def split_model_variant(text: str) -> tuple[str | None, str | None]:
    """'NEXON XZ PLUS PETROL' -> ('Nexon', 'XZ PLUS PETROL'); multi-word models are kept."""
    words = _words(text)
    if not words:
        return None, None
    lowered = [w.lower() for w in words]
    take = 1
    for model_words in _MULTIWORD_LOOKUP:
        if lowered[: len(model_words)] == model_words:
            take = len(model_words)
            break
    model = " ".join(_display(w) for w in words[:take])
    variant = " ".join(words[take:]) or None
    return model, variant


def detect_fuel(*texts: str | None) -> str | None:
    for text in texts:
        for word in re.findall(r"[a-z]+", (text or "").lower()):
            if word in FUELS:
                return FUELS[word]
    return None


def variant_key(variant: str | None) -> str | None:
    """'XZ PLUS PETROL' / '1.2 Revotron XZ Plus' / 'XZ Plus' -> 'xz plus'."""
    if not variant:
        return None
    text = re.sub(r"[()\[\],+]", " ", variant.lower())
    tokens = [
        t for t in _words(text)
        if t not in _VARIANT_NOISE and not _ENGINE_SIZE_RE.match(t) and not _YEAR_RE.fullmatch(t)
    ]
    return " ".join(tokens) or None


def parse_title(title: str) -> CarIdentity:
    """'2019 Tata Nexon XZ Plus Diesel' -> CarIdentity('Tata', 'Nexon', 'XZ Plus Diesel', 2019)."""
    text = " ".join(title.split())
    year = None
    match = re.match(r"^(19[89]\d|20[0-4]\d)\s+", text)
    if match:
        year, text = int(match.group(1)), text[match.end():]
    else:
        found = _YEAR_RE.search(text)
        year = int(found.group(1)) if found else None
    make, rest = match_make(text)
    model, variant = split_model_variant(rest) if make else (None, None)
    return CarIdentity(make, model, variant, year, detect_fuel(variant))


def _int(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


_BIKE_YEAR_TAG_RE = re.compile(r"[(\[]\s*(?:19|20)\d{2}(?:\s*-\s*(?:(?:19|20)\d{2}|present))?\s*[)\]]",
                               re.IGNORECASE)


def _bike_identity(listing: Listing) -> CarIdentity:
    """Bike sites give make/model/variant/year; strip the make prefix and year tags.

    'Royal Enfield Classic 350 (2012-2021)' / 'Classic 350 [2020]' -> 'Classic 350'.
    """
    from scrapers.motorcycle.common import parse_query  # bikes' own make table

    attrs = listing.attributes
    parsed = parse_query(str(attrs.get("make") or listing.title.split(" ", 1)[-1]))
    make = parsed.make if parsed else (str(attrs["make"]).strip() if attrs.get("make") else None)
    model = str(attrs.get("model") or "")
    if make and model.lower().replace("-", " ").startswith(make.lower().replace("-", " ") + " "):
        model = model[len(make) + 1:]
    model = _YEAR_RANGE_RE.sub(" ", _BIKE_YEAR_TAG_RE.sub(" ", model))
    model = " ".join(_display(w) for w in model.split()) or None
    variant = " ".join(str(attrs.get("variant") or "").split()) or None
    # Droom: model 'Classic', variant '350 S ABS' -> 'Classic 350', 'S ABS'.
    if model and variant and not re.search(r"\d", model):
        first, _, rest = variant.partition(" ")
        if first.isdigit():
            model, variant = f"{model} {first}", rest or None
    return CarIdentity(make, model, variant, _int(attrs.get("year")), detect_fuel(attrs.get("fuel_type")))


def normalize_listing(listing: Listing) -> CarIdentity | None:
    """Make/model/variant/year for a car or bike listing, preferring scraper attributes."""
    if listing.category == "motorcycle":
        return _bike_identity(listing)
    if listing.category != "automobile":
        return None
    attrs = listing.attributes
    from_title = parse_title(listing.title)

    make = canonical_make(attrs.get("make")) or from_title.make
    # CarDekho's model_name ("Nexon 2017-2020") is cleaner than its model ("Tata Nexon").
    model = (
        clean_model(attrs.get("model_name"), make)
        or clean_model(attrs.get("model"), make)
        or from_title.model
    )
    variant = attrs.get("variant") or from_title.variant
    variant = " ".join(str(variant).split()) if variant else None
    year = _int(attrs.get("year")) or from_title.year
    fuel = (
        detect_fuel(attrs.get("fuel_type"))
        or detect_fuel(variant)
        or from_title.fuel
    )
    return CarIdentity(make, model, variant, year, fuel)
