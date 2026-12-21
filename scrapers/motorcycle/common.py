"""Shared helpers for the used-bike scrapers: makes, query parsing, model matching."""

from __future__ import annotations

import re
from dataclasses import dataclass

CATEGORY = "motorcycle"

# Canonical make -> other spellings people type. Slugs per site are derived
# from the canonical name (see BikeQuery).
MAKES: dict[str, tuple[str, ...]] = {
    "Royal Enfield": ("re", "royalenfield", "enfield"),
    "Hero": ("hero motocorp",),
    "Honda": (),
    "Bajaj": (),
    "TVS": (),
    "Yamaha": (),
    "Suzuki": (),
    "KTM": (),
    "Kawasaki": (),
    "Harley-Davidson": ("harley", "harley davidson"),
    "Jawa": (),
    "Yezdi": (),
    "Triumph": (),
    "BMW": (),
    "Ather": (),
    "Ola": ("ola electric",),
    "Benelli": (),
    "Husqvarna": (),
    "Aprilia": (),
    "Vespa": (),
    "Hero Honda": (),
    "Mahindra": (),
    "Ducati": (),
    "Hyosung": (),
    "Keeway": (),
    "Revolt": (),
}

# City name people type -> canonical city name (as in the car scrapers).
CITY_ALIASES = {
    "new delhi": "delhi",
    "bangalore": "bengaluru",
    "gurgaon": "gurugram",
    "bombay": "mumbai",
    "madras": "chennai",
    "calcutta": "kolkata",
}

_OWNER_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


_MAKE_LOOKUP: list[tuple[str, str]] = sorted(
    ((_norm(spelling), make) for make, aliases in MAKES.items() for spelling in (make, *aliases)),
    key=lambda pair: len(pair[0]),
    reverse=True,
)


@dataclass(frozen=True, slots=True)
class BikeQuery:
    """'Royal Enfield Classic 350' -> make 'Royal Enfield', model_words ('classic', '350')."""

    make: str
    model_words: tuple[str, ...]

    @property
    def model(self) -> str:
        return " ".join(self.model_words)

    def matches(self, *texts: str | None) -> bool:
        """True if every model word appears as a word in the texts (model-less queries match all).

        'activa' matches 'Honda Activa 3G'; '350' must be a whole word, so it
        doesn't match '3500'. Words with letters may also span spaces, so 'fzs'
        matches 'FZ S FI'.
        """
        if not self.model_words:
            return True
        words = _norm(" ".join(t for t in texts if t)).split()
        joined = "".join(words)
        return all(
            w in words or (not w.isdigit() and len(w) > 2 and w in joined)
            for w in self.model_words
        )


def parse_query(query: str) -> BikeQuery | None:
    """Split a typed query into make and model words; None if no known make leads it."""
    text = _norm(query)
    for spelling, make in _MAKE_LOOKUP:
        if text == spelling or text.startswith(spelling + " "):
            return BikeQuery(make, tuple(text[len(spelling):].split()))
    return None


def canonical_city(city: str | None) -> str | None:
    if not city or not city.strip():
        return None
    name = _norm(city)
    return CITY_ALIASES.get(name, name)


def owners_from_text(text: object) -> int | None:
    """'First' / 'first owner' / 2 -> owner count."""
    if isinstance(text, int) and not isinstance(text, bool):
        return text if text > 0 else None
    words = _norm(str(text or "")).split()
    for word in words:
        if word in _OWNER_WORDS:
            return _OWNER_WORDS[word]
        if word.isdigit():
            return int(word) or None
    return None


def to_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return int(value)
    digits = re.sub(r"\D", "", str(value or ""))
    return int(digits) if digits else None
