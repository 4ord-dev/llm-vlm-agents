"""Rank store files for a query: phrase first, then name, path, and text words."""

import re

from agent_project.consts import (
    SEARCH_MIN_TOKEN_CHARS,
    SEARCH_NAME_SCORE,
    SEARCH_PATH_SCORE,
    SEARCH_PHRASE_SCORE,
    SEARCH_TEXT_SCORE,
)

_WORD = re.compile(r"[^\W_]+")


def query_words(query: str) -> list[str]:
    """Distinct lowercase words long enough to be informative."""
    words: list[str] = []
    for word in _WORD.findall(query.casefold()):
        if len(word) >= SEARCH_MIN_TOKEN_CHARS and word not in words:
            words.append(word)
    return words


def score_file(query: str, virtual: str, text: str) -> int:
    """0 means no match. Name hits beat path hits beat text hits."""
    phrase = query.casefold().strip()
    path = virtual.casefold()
    name = path.rsplit("/", 1)[-1]
    body = text.casefold()
    score = 0
    if phrase in path:
        score += SEARCH_PHRASE_SCORE
    if phrase in body:
        score += SEARCH_PHRASE_SCORE
    for word in query_words(query):
        if word in name:
            score += SEARCH_NAME_SCORE
        elif word in path:
            score += SEARCH_PATH_SCORE
        if word in body:
            score += SEARCH_TEXT_SCORE
    return score
