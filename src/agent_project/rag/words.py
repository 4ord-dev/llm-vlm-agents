"""Tokens and coverage checks for evidence routing."""

import math
import re

from agent_project.consts import RAG_ENOUGH_WORD_FRACTION, RAG_MIN_TOKEN_CHARS

_TOKEN = re.compile(r"-\d+|[a-z0-9]+(?:-[a-z0-9]+)*")

STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "is",
        "it",
        "what",
        "about",
        "of",
        "to",
        "at",
        "can",
        "do",
        "does",
        "how",
        "where",
        "when",
        "which",
        "who",
        "must",
        "be",
        "for",
        "and",
        "or",
        "in",
        "on",
        "by",
        "that",
        "this",
        "with",
        "from",
        "my",
        "your",
        "me",
        "before",
        "not",
        "own",
        "its",
    }
)


def tokens(text: str) -> list[str]:
    """Case-folded words and signed numbers. Punctuation is dropped."""
    return _TOKEN.findall(text.casefold())


def content_words(text: str) -> list[str]:
    """Question words that should appear in a supporting fragment."""
    found: list[str] = []
    for token in tokens(text):
        if len(token) < RAG_MIN_TOKEN_CHARS or token in STOPWORDS:
            continue
        if token not in found:
            found.append(token)
    return found


def word_in_text(word: str, text: str) -> bool:
    """True when the word, or a longer token that starts with it, is present."""
    haystack = text.casefold()
    if word in haystack:
        return True
    return any(token.startswith(word) for token in tokens(haystack))


def covered_count(words: list[str], text: str) -> int:
    return sum(1 for word in words if word_in_text(word, text))


def words_covered(words: list[str], text: str) -> bool:
    """Enough of the question shows up in the retrieved text."""
    if not words:
        return False
    need = math.ceil(len(words) * RAG_ENOUGH_WORD_FRACTION)
    return covered_count(words, text) >= need


def missing_words(words: list[str], text: str) -> list[str]:
    return [word for word in words if not word_in_text(word, text)]
