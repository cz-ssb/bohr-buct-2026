#!/usr/bin/env python3
"""Compare text for verbatim identity without treating typesetting as a tamper.

Why this exists: a PDF's text layer routinely breaks a word across lines with a
hyphen, uses typographic quotes instead of straight ones and emits a soft hyphen
that nobody can see. Comparing byte for byte marks those correct quotes as
fabricated, and a validator that cries wolf gets switched off. So comparison
happens on a normalised copy, while the quote that gets printed is always the
original slice.

What normalisation deliberately does not do: change digits, letters, word order
or punctuation that carries meaning. A quote with `71.8` changed to `71.9` still
fails, which is the point.
"""
from __future__ import annotations

import re
import unicodedata

SOFT_HYPHEN = "\u00ad"
DASHES = re.compile(r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]")
QUOTES = {0x2018: "'", 0x2019: "'", 0x201A: "'", 0x201B: "'",
          0x201C: '"', 0x201D: '"', 0x201E: '"', 0x201F: '"'}
SPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    s = unicodedata.normalize("NFKC", str(text))
    s = s.replace(SOFT_HYPHEN, "")
    s = DASHES.sub("-", s)
    s = s.translate(QUOTES)
    # a word broken across a line keeps its visible characters but loses the break
    s = re.sub(r"-\s*\n\s*", "", s)
    s = SPACE.sub(" ", s).strip()
    return s


def contains(haystack: str, needle: str) -> bool:
    """True when the needle occurs in the haystack once typesetting is normalised."""
    n = normalize(needle)
    if not n:
        return False
    return n in normalize(haystack)
