"""One status line shared by the TUI and the GUI."""

from agent_project.consts import MAX_MODEL_STEPS

_SEPARATOR = " · "


def format_status(
    provider: str,
    model: str,
    step: int = 0,
    total_tokens: int = 0,
    cost_usd: float = 0.0,
    elapsed_s: float | None = None,
) -> str:
    """provider · model · step n/max · tokens · cost · elapsed (empty parts hidden)."""
    parts = [provider, model]
    if step:
        parts.append(f"step {step}/{MAX_MODEL_STEPS}")
    if total_tokens:
        parts.append(f"{total_tokens} tokens")
    if cost_usd:
        parts.append(f"{cost_usd:.4f} USD")
    if elapsed_s is not None:
        parts.append(f"{elapsed_s:.0f}s")
    return _SEPARATOR.join(parts)
