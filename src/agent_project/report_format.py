"""Small formatting helpers shared by the evaluation reports."""

import math

from agent_project.consts import (
    COST_LOCAL_LABEL,
    COST_USD_FORMAT,
    PROVIDER_LOCAL,
)


def is_local(provider: str) -> bool:
    return provider == PROVIDER_LOCAL


def format_cost(cost_usd: float, provider: str) -> str:
    """USD for paid providers. Local models have no price, so say so."""
    if is_local(provider):
        return COST_LOCAL_LABEL
    return f"{cost_usd:{COST_USD_FORMAT}}"


def percentile(values: list[float], quantile: float) -> float:
    """Nearest-rank percentile. Empty input gives 0."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(math.ceil(quantile * len(ordered)), 1)
    return ordered[rank - 1]
