"""Device records shared by the hub, the backends, the tools and the panel."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from agent_project.devices.constants import (
    ADDRESS_MASK,
    KIND_COMPANION,
    TRANSPORT_LAN,
)


@dataclass
class Device:
    """A device the owner may talk to. `id` is virtual (`dev-1`), never an address."""

    id: str
    key: str
    name: str
    kind: str = KIND_COMPANION
    transport: str = TRANSPORT_LAN
    address: str = ""
    paired: bool = False
    trusted: bool = False
    simulated: bool = False
    online: bool = False
    last_seen: str = ""
    capabilities: list[str] = field(default_factory=list)
    allowed_tools: list[str] = field(default_factory=list)
    path_mode: str = ""
    ports: list[dict[str, Any]] = field(default_factory=list)
    tools_hash: str = ""
    tool_catalog: list[dict[str, Any]] = field(default_factory=list)
    companion_version: str = ""
    can_update: bool = False

    @property
    def address_redacted(self) -> str:
        """The address with its host tail hidden, safe to show to the model."""
        host = self.address.rsplit(":", 1)[0]
        parts = host.split(".")
        if len(parts) != 4:
            return ""
        return ADDRESS_MASK.format(a=parts[0], b=parts[1])

    def public(self) -> dict[str, Any]:
        """What the model and logs may see."""
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "transport": self.transport,
            "address": self.address_redacted,
            "paired": self.paired,
            "trusted": self.trusted,
            "simulated": self.simulated,
            "online": self.online,
            "last_seen": self.last_seen,
            "capabilities": list(self.capabilities),
            "allowed_tools": list(self.allowed_tools),
            "path_mode": self.path_mode,
            "ports": [dict(item) for item in self.ports],
            "tool_schemas": [dict(item) for item in self.tool_catalog],
            "companion_version": self.companion_version,
        }

    def to_record(self) -> dict[str, Any]:
        """The JSON saved in devices.json. Runtime flags and secrets are left out."""
        record = asdict(self)
        record.pop("online")
        record.pop("ports")
        record.pop("tool_catalog")
        return record

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> Device:
        known = {name for name in cls.__dataclass_fields__ if name != "online"}
        return cls(**{name: value for name, value in record.items() if name in known})


@dataclass(frozen=True)
class Found:
    """A device seen on the network during discovery."""

    key: str
    name: str
    address: str
    capabilities: tuple[str, ...] = ()
    simulated: bool = False
