"""Arithmetic and text as JavaScript does them, where Python's differ (docs/v3-plan.md,
Appendix B). What the page measured, the port must measure alike.

\\s, \\d, \\w and trim() are spelled out here: Python's know other characters. \\p{L} is
str.isalpha(). Strings are counted in UTF-16 units (length); offsets into them stay code
points, which no rule here can tell apart.
"""
import math
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal

SPACES = "\t\n\v\f\r                  　﻿"
S, NS = f"[{SPACES}]", f"[^{SPACES}]"                 # \s and \S, for a pattern; its end is \Z
_WORD = re.compile(NS + "+")
WORD = _WORD                                          # /\S+/g
_GAPS = re.compile(S + "{2,}")


def js_round(x):
    """Math.round: halves go up."""
    low = math.floor(x)
    return low + (1 if x - low >= 0.5 else 0)


def to_fixed(x, n):
    """x.toFixed(n): the double's exact value, halves away from zero."""
    return format(Decimal(x).quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP), "f")


def mean(xs):
    """xs.reduce((a,b)=>a+b,0)/xs.length. Python's sum() corrects the last bit."""
    total = 0
    for x in xs:
        total += x
    return total / len(xs)


def length(s):
    """s.length"""
    return len(s) + sum(c > "￿" for c in s)


def clip(s, n):
    """s.slice(0,n), but never half a character."""
    while length(s) > n:
        s = s[:n] if len(s) > n else s[:-1]
    return s


def trim(s):
    return s.strip(SPACES)


def words(s):
    """s.match(/\\S+/g) || []"""
    return _WORD.findall(s)


def word_spans(s):
    """[(start, end)] of each word."""
    return [m.span() for m in _WORD.finditer(s)]


_UNSPACED = "\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
_UNIT = re.compile(f"[{_UNSPACED}]|[^{SPACES}{_UNSPACED}]+")


_NO_SPACES = re.compile(f"[{_UNSPACED}]")
_LONG_WORDS = re.compile("[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]")      # Thai, Lao, Burmese, Khmer


def unspaced(s):
    """Written in a script that has no spaces between its words?"""
    return bool(_NO_SPACES.search(s))


def measure(s):
    """How many words a text is. Where a script has no spaces, by its letters: about two to a word in
    Chinese and Japanese, four in Thai, Lao, Burmese and Khmer."""
    return sum((letters(w) / (4 if _LONG_WORDS.search(w) else 2) if _NO_SPACES.search(w) else 1) for w in words(s))


def unit_spans(s):
    """[(start, end)] of each piece it may be cut at: its words, and where a script has no spaces between them
    (Thai, Lao, Burmese, Khmer, Japanese, Chinese) its characters."""
    return [m.span() for m in _UNIT.finditer(s)]


def one_space(s):
    """s.replace(/\\s{2,}/g,' ').trim()"""
    return trim(_GAPS.sub(" ", s))


def space(c):
    """/\\s/.test(c), c being a character or nothing."""
    return c != "" and c in SPACES


def letnum(c):
    """/[\\p{L}\\p{N}]/u.test(c)"""
    return c.isalpha() or unicodedata.category(c)[0] == "N"


def lower_letter(c):
    """/\\p{Ll}/u.test(c), c being a character or nothing."""
    return c != "" and unicodedata.category(c) == "Ll"


def upper_letter(c):
    """/\\p{Lu}/u.test(c), the same."""
    return c != "" and unicodedata.category(c) == "Lu"


def has_letter(s):
    return any(c.isalpha() for c in s)


def has_letnum(s):
    return any(letnum(c) for c in s)


def letters(s):
    """How many letters s has."""
    return sum(c.isalpha() for c in s)


def exp(x):
    """Math.exp, with Infinity past the largest double. (V8 computes it its own way: the two
    may part in the last bit, which no threshold here comes near.)"""
    try:
        return math.exp(x)
    except OverflowError:
        return math.inf


def num(x):
    """A number as JavaScript writes it: 200, not 200.0."""
    return "null" if x is None else int(x) if isinstance(x, float) and x.is_integer() else x


def string(x, missing=False):
    """String(x), for a value JSON gave: missing is undefined."""
    if missing:
        return "undefined"
    if x is None or isinstance(x, bool):
        return {None: "null", True: "true", False: "false"}[x]
    if isinstance(x, (int, float)):
        return str(num(x))
    if isinstance(x, list):
        return ",".join("" if v is None else string(v) for v in x)
    return x if isinstance(x, str) else "[object Object]"


def truthy(x):
    """As an if reads it: an empty list or object is true, NaN false."""
    if isinstance(x, (list, dict)):
        return True
    return bool(x) and not (isinstance(x, float) and math.isnan(x))
