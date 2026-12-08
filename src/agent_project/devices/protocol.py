"""Signed messages between the desk and a companion: pairing, MACs, replay window."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import uuid
from typing import Any

from agent_project.devices.constants import (
    HKDF_INFO,
    KEY_BYTES,
    NONCE_BYTES,
    REPLAY_WINDOW_S,
)

SIGNED_FIELDS = ("id", "ts", "nonce", "type", "body")
PROOF_CLIENT = b"pair-client"
PROOF_SERVER = b"pair-server"


class ProtocolError(Exception):
    """A message that must be dropped: bad MAC, stale, replayed or malformed."""


def new_nonce() -> str:
    return os.urandom(NONCE_BYTES).hex()


def derive_key(code: str, server_nonce: str, client_nonce: str) -> bytes:
    """HKDF-SHA256 over the pairing code, salted with both nonces."""
    salt = bytes.fromhex(server_nonce) + bytes.fromhex(client_nonce)
    prk = hmac.new(salt, code.encode("utf-8"), hashlib.sha256).digest()
    block = hmac.new(prk, HKDF_INFO + b"\x01", hashlib.sha256).digest()
    return block[:KEY_BYTES]


def pair_proof(key: bytes, role: bytes, server_nonce: str, client_nonce: str) -> str:
    material = role + bytes.fromhex(server_nonce) + bytes.fromhex(client_nonce)
    return hmac.new(key, material, hashlib.sha256).hexdigest()


def _canonical(message: dict[str, Any]) -> bytes:
    signed = {name: message.get(name) for name in SIGNED_FIELDS}
    return json.dumps(signed, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign(key: bytes, message: dict[str, Any]) -> str:
    return hmac.new(key, _canonical(message), hashlib.sha256).hexdigest()


def make_message(
    key: bytes, kind: str, body: dict[str, Any], now: float | None = None
) -> dict[str, Any]:
    """A signed envelope `{id, ts, nonce, type, body, mac}`."""
    message: dict[str, Any] = {
        "id": uuid.uuid4().hex,
        "ts": time.time() if now is None else now,
        "nonce": new_nonce(),
        "type": kind,
        "body": body,
    }
    message["mac"] = sign(key, message)
    return message


class NonceCache:
    """Nonces seen inside the replay window."""

    def __init__(self) -> None:
        self._seen: dict[str, float] = {}

    def check(self, nonce: str, now: float) -> None:
        cutoff = now - REPLAY_WINDOW_S
        self._seen = {key: ts for key, ts in self._seen.items() if ts >= cutoff}
        if nonce in self._seen:
            raise ProtocolError("replayed message")
        self._seen[nonce] = now


def verify_message(
    key: bytes,
    message: dict[str, Any],
    cache: NonceCache,
    now: float | None = None,
) -> dict[str, Any]:
    """The message body when MAC, time and nonce are good; else ProtocolError."""
    moment = time.time() if now is None else now
    mac = message.get("mac")
    if not isinstance(mac, str) or not hmac.compare_digest(mac, sign(key, message)):
        raise ProtocolError("bad MAC")
    stamp = message.get("ts")
    if not isinstance(stamp, int | float) or abs(moment - stamp) > REPLAY_WINDOW_S:
        raise ProtocolError("stale message")
    nonce = message.get("nonce")
    if not isinstance(nonce, str):
        raise ProtocolError("missing nonce")
    cache.check(nonce, moment)
    body = message.get("body")
    if not isinstance(body, dict):
        raise ProtocolError("malformed body")
    return body
