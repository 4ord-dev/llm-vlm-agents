"""Citations are accepted only when that source was retrieved."""

import re

_CITE = re.compile(r"\[([A-Za-z0-9_.-]+\.md)\]")


def cited_sources(answer: str) -> list[str]:
    """Source names in `[name.md]` marks, in order, without duplicates."""
    found: list[str] = []
    for match in _CITE.finditer(answer):
        name = match.group(1)
        if name not in found:
            found.append(name)
    return found


def verify_citations(answer: str, allowed: set[str]) -> tuple[bool, list[str]]:
    """True only when every citation was retrieved and at least one is present."""
    cited = cited_sources(answer)
    if not cited:
        return False, []
    if any(name not in allowed for name in cited):
        return False, cited
    return True, cited


def compose_answer(question: str, hits: list[dict[str, str | float]]) -> str:
    """Quote retrieved fragments and cite only those sources. No extra facts."""
    del question
    parts: list[str] = []
    sources: list[str] = []
    for hit in hits:
        text = str(hit["text"]).strip()
        source = str(hit["source"])
        if text:
            parts.append(text)
        if source not in sources:
            sources.append(source)
    body = "\n\n".join(parts)
    marks = " ".join(f"[{source}]" for source in sources)
    return f"{body}\n\n{marks}".strip()
