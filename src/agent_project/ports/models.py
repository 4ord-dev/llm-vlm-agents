"""What the ports panel and the agent tools see: plain data, no host paths."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class UsbDevice:
    """One USB device; the connector is named only when the data says so."""

    id: str
    name: str
    vendor: str
    speed: str
    bus: str
    connector: str
    power: str


@dataclass(frozen=True)
class Display:
    """One display with its mode and connection."""

    id: str
    name: str
    resolution: str
    refresh: str
    connection: str
    main: bool
    mirrored: bool
    online: bool


@dataclass(frozen=True)
class Volume:
    """One external volume. `bsd_name` never reaches the model."""

    id: str
    name: str
    size_gb: float
    protocol: str
    mounted: bool
    ejectable: bool
    bsd_name: str = ""

    def public(self) -> dict[str, object]:
        """The fields the model and the panel may show."""
        data = asdict(self)
        del data["bsd_name"]
        return data


@dataclass(frozen=True)
class PortsSnapshot:
    """Everything one refresh found, plus what could not be read."""

    usb: tuple[UsbDevice, ...] = ()
    displays: tuple[Display, ...] = ()
    volumes: tuple[Volume, ...] = ()
    notes: tuple[str, ...] = field(default=())
    simulated: bool = False
