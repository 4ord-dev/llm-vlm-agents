"""Kind of a USB device or network interface from names and vendor ids. Pure."""

from __future__ import annotations

from collections.abc import Collection

from agent_project.ports.constants import (
    APPLE_VENDOR_ID,
    HUB_NAME_WORDS,
    KIND_HUB,
    KIND_NETWORK,
    KIND_OTHER,
    KIND_PHONE,
    KIND_STORAGE,
    NET_ETHERNET,
    NET_THUNDERBOLT,
    NET_USB_ETHERNET,
    NET_WIFI,
    NETWORK_NAME_WORDS,
    PHONE_NAME_WORDS,
    PHONE_VENDOR_IDS,
    STORAGE_NAME_WORDS,
    THUNDERBOLT_WORDS,
    WIFI_WORDS,
)


def _has_word(text: str, words: Collection[str]) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in words)


def classify_usb(name: str, vendor_id: str, port_names: Collection[str] = ()) -> str:
    """phone, network, storage, hub or other."""
    lowered_ports = {port.lower() for port in port_names}
    if vendor_id == APPLE_VENDOR_ID and _has_word(name, PHONE_NAME_WORDS):
        return KIND_PHONE
    if vendor_id in PHONE_VENDOR_IDS or _has_word(name, ("android",)):
        return KIND_PHONE
    if name.lower() in lowered_ports or _has_word(name, NETWORK_NAME_WORDS):
        return KIND_NETWORK
    if _has_word(name, STORAGE_NAME_WORDS):
        return KIND_STORAGE
    if _has_word(name, HUB_NAME_WORDS):
        return KIND_HUB
    return KIND_OTHER


def classify_interface(port: str, usb_names: Collection[str]) -> str:
    """wifi, thunderbolt, usb-ethernet or ethernet for a hardware port name."""
    if _has_word(port, WIFI_WORDS):
        return NET_WIFI
    if _has_word(port, THUNDERBOLT_WORDS):
        return NET_THUNDERBOLT
    if port.lower() in {name.lower() for name in usb_names}:
        return NET_USB_ETHERNET
    return NET_ETHERNET
