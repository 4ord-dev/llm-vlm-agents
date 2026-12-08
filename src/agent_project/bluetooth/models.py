"""What the Bluetooth panel and tools see. Addresses never leave `address`."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Characteristic:
    """One GATT characteristic and what it allows."""

    uuid: str
    name: str
    properties: tuple[str, ...]


@dataclass(frozen=True)
class Service:
    """One GATT service with its characteristics."""

    uuid: str
    name: str
    characteristics: tuple[Characteristic, ...]


@dataclass(frozen=True)
class BleDevice:
    """A nearby or known peripheral. `address` stays inside Python."""

    id: str
    name: str
    rssi: int | None
    address: str = field(repr=False, default="")
    simulated: bool = False
    connected: bool = False

    def public(self) -> dict[str, object]:
        """Fields safe for the model and the panel."""
        return {
            "id": self.id,
            "name": self.name,
            "rssi": self.rssi,
            "connected": self.connected,
            "simulated": self.simulated,
        }


@dataclass(frozen=True)
class ClassicDevice:
    """A paired classic Bluetooth device: read-only."""

    name: str
    kind: str
    connected: bool
