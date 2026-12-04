"""Classify run failures so the UI can point the owner to Settings."""

import openai

_SETTINGS_ERRORS = (
    ValueError,
    openai.APIConnectionError,
    openai.AuthenticationError,
    openai.PermissionDeniedError,
    openai.NotFoundError,
)


def is_settings_problem(error: Exception) -> bool:
    """True when the cause is the endpoint, the API key or the model name."""
    return isinstance(error, _SETTINGS_ERRORS)
