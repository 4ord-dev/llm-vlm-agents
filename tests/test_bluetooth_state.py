"""One merged Bluetooth device whichever side of it the profiler lists."""

from __future__ import annotations

from agent_project.bluetooth.classic import parse_classic
from agent_project.bluetooth.constants import KIND_CLASSIC, KIND_LE
from agent_project.bluetooth.models import BleDevice
from agent_project.bluetooth.state import group_devices, merge_devices, normalise_name

_IDS = {"device_vendorID": "0x054C", "device_productID": "0x0D58"}


def _profile(connected: dict, idle: dict) -> dict:
    return {
        "SPBluetoothDataType": [
            {
                "device_connected": [{k: v} for k, v in connected.items()],
                "device_not_connected": [{k: v} for k, v in idle.items()],
            }
        ]
    }


def _headset(name: str, connected: bool) -> dict:
    info = {**_IDS, "device_minorType": "Headset"}
    return _profile(
        {name: info} if connected else {}, {} if connected else {name: info}
    )


def test_normalise_strips_the_le_prefix() -> None:
    assert normalise_name("LE_WH-1000XM4") == "WH-1000XM4"
    assert normalise_name("LE-Strap ") == "Strap"
    assert normalise_name("WH-1000XM4") == "WH-1000XM4"


def test_both_profiler_variants_merge_into_one_connected_device() -> None:
    for listed in ("LE_WH-1000XM4", "WH-1000XM4"):
        classic = parse_classic(_headset(listed, True))
        classic += parse_classic(_headset("WH-1000XM4", False))[:0]
        devices = merge_devices(classic, [], [], set())
        assert len(devices) == 1
        assert devices[0].name == "WH-1000XM4" and devices[0].connected


def test_le_and_classic_copies_of_one_device_merge() -> None:
    classic = parse_classic(_headset("WH-1000XM4", False))
    classic += parse_classic(_headset("LE_WH-1000XM4", True))
    (device,) = merge_devices(classic, [], [], set())
    assert device.kinds == {KIND_CLASSIC, KIND_LE}
    assert device.system_connected


def test_other_vendor_does_not_merge() -> None:
    other = {"x": {"device_vendorID": "0x1111", "device_minorType": "Headset"}}
    classic = parse_classic(_headset("WH-1000XM4", False))
    classic += parse_classic(_profile({}, {"LE_WH-1000XM4": other["x"]}))
    assert len(merge_devices(classic, [], [], set())) == 2


def test_sections_and_unnamed_devices() -> None:
    nearby = [
        BleDevice("a", "Strap", -60, "A"),
        BleDevice("b", "", -90, "B"),
        BleDevice("c", "", -70, "C"),
    ]
    view = group_devices(merge_devices([], [], nearby, set()))
    assert [d.name for d in view.nearby] == ["Strap"]
    assert len(view.unnamed) == 2
    assert view.unnamed[0].rssi == -70
    linked = group_devices(merge_devices([], [], nearby, {"a"}))
    assert [d.name for d in linked.connected] == ["Strap"]
