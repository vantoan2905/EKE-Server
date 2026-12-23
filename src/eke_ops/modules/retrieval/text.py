"""Tokenization shared by keyword search and the hashing embedder."""

import re

# Common question words carry no evidence; matching them would rank every chunk.
STOP_WORDS = frozenset(
    """a an and are as at be by can do does for from has have how i in is it its
    me my of on or our please should tell that the their there these this to was we
    were what when where which who why will with would you your""".split()
)


def content_words(text: str, limit: int | None = None) -> list[str]:
    """Distinct lowercase words without stop words; all words if only stop words remain."""
    words = list(dict.fromkeys(re.findall(r"\w+", text.lower())))
    return ([word for word in words if word not in STOP_WORDS] or words)[:limit]


def has_words(text: str) -> bool:
    return re.search(r"\w", text) is not None
