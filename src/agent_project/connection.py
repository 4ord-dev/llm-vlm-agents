"""Test the configured model endpoint without sending a chat request."""

import httpx

from agent_project.consts import CONNECTION_MODELS_SHOWN, CONNECTION_TIMEOUT_S
from agent_project.settings import AppSettings, endpoint_of, validate_settings

_HTTP_UNAUTHORIZED = (401, 403)


def check_connection(settings: AppSettings) -> tuple[bool, str, list[str]]:
    """GET {base}/models. Return (ok, owner-facing message, model ids).

    The message never contains the API key.
    """
    error = validate_settings(settings)
    if error:
        return False, error, []
    base, key, model = endpoint_of(settings)
    url = f"{base.rstrip('/')}/models"
    try:
        response = httpx.get(
            url,
            headers={"Authorization": f"Bearer {key}"},
            timeout=CONNECTION_TIMEOUT_S,
        )
    except httpx.TimeoutException:
        return False, f"{base} did not answer in time.", []
    except httpx.HTTPError:
        return False, f"Cannot reach {base}. Is the server running?", []
    if response.status_code in _HTTP_UNAUTHORIZED:
        return False, "The server rejected the API key.", []
    if response.status_code >= httpx.codes.BAD_REQUEST:
        return False, f"{base} answered HTTP {response.status_code}.", []
    models = _model_ids(response)
    if not models:
        return True, f"Connected to {base}. The server lists no models.", []
    shown = ", ".join(models[:CONNECTION_MODELS_SHOWN])
    if model not in models:
        message = f"Connected, but model '{model}' is not listed. Found: {shown}"
        return True, message, models
    return True, f"Connected. Model '{model}' is available.", models


def _model_ids(response: httpx.Response) -> list[str]:
    try:
        payload = response.json()
    except ValueError:
        return []
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return []
    return [row["id"] for row in rows if isinstance(row, dict) and "id" in row]
