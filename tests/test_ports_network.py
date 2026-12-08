"""USB host layout, device kinds, network interfaces through fake binaries."""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path

from agent_project.devices.constants import LEVEL_FULL
from agent_project.policy import PolicyState
from agent_project.ports.backends.mac import MacPortsBackend
from agent_project.ports.backends.mock import MockPortsBackend
from agent_project.ports.constants import PHONE_HINT
from agent_project.ports.context import PortsContext
from agent_project.ports.parsing import (
    link_network,
    parse_hardware_ports,
    parse_ifconfig,
    parse_usb,
)
from agent_project.tools import execute_tool

FIXTURES = Path(__file__).parent / "fixtures" / "ports"
HOST = json.loads((FIXTURES / "spusbhost_m_series.json").read_text())

NETWORKSETUP = """#!/bin/sh
cat <<'EOT'
Hardware Port: Wi-Fi
Device: en0
Ethernet Address: 11:22:33:44:55:66

Hardware Port: USB 10/100/1G/2.5G LAN
Device: en7
Ethernet Address: aa:bb:cc:dd:ee:ff
EOT
"""
IFCONFIG = """#!/bin/sh
echo "$1: flags=8863<UP>"
echo "	ether aa:bb:cc:dd:ee:ff"
if [ "$1" = "en7" ]; then echo "	status: active"; else echo "	status: inactive"; fi
"""
IPCONFIG = """#!/bin/sh
[ "$2" = "en7" ] && echo 192.168.1.42 && exit 0
exit 1
"""


def test_host_layout_lists_the_lan_adapter_and_the_phone() -> None:
    devices = parse_usb(HOST)
    assert [device.name for device in devices] == [
        "USB 10/100/1G/2.5G LAN",
        "Xiaomi 15T Pro",
    ]
    assert [device.kind for device in devices] == ["network", "phone"]
    assert devices[0].vendor_id == "0x0bda" and devices[1].product_id == "0xff40"
    assert devices[1].hint == PHONE_HINT


def test_no_serial_number_in_any_output() -> None:
    backend = MockPortsBackend(FIXTURES / "spusbhost_m_series.json")
    dump = json.dumps([asdict(d) for d in backend.snapshot().usb]).lower()
    assert "serial" not in dump


def test_old_layout_still_parses() -> None:
    backend = MockPortsBackend(FIXTURES / "hub_keyboard_ssd.json")
    kinds = {device.name: device.kind for device in backend.snapshot().usb}
    assert kinds["Portable SSD T7"] == "storage"
    assert kinds["USB3.0 Hub"] == "hub"


def test_hardware_ports_and_ifconfig_parse() -> None:
    assert parse_hardware_ports(NETWORKSETUP.split("EOT")[1]) == [
        ("Wi-Fi", "en0"),
        ("USB 10/100/1G/2.5G LAN", "en7"),
    ]
    assert parse_ifconfig("\tether aa:bb\n\tstatus: active\n") == (True, "aa:bb")


def test_network_block_links_usb_ethernet() -> None:
    snapshot = MockPortsBackend(FIXTURES / "spusbhost_m_series.json").snapshot()
    by_name = {item.name: item for item in snapshot.network}
    assert by_name["en7"].kind == "usb-ethernet"
    assert by_name["en7"].usb_id == snapshot.usb[0].id
    assert by_name["en0"].kind == "wifi" and by_name["en0"].usb_id == ""
    assert link_network([], []) == []


def test_mac_backend_reads_interfaces_with_fake_binaries(tmp_path, monkeypatch) -> None:
    for name, body in (
        ("networksetup", NETWORKSETUP),
        ("ifconfig", IFCONFIG),
        ("ipconfig", IPCONFIG),
    ):
        script = tmp_path / name
        script.write_text(body)
        script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    found = {item.name: item for item in MacPortsBackend._network()}
    assert found["en7"].active and found["en7"].ipv4 == "192.168.1.42"
    assert not found["en0"].active and found["en0"].ipv4 == ""


def test_tool_hides_mac_addresses_and_lists_the_adapter(store) -> None:
    policy = PolicyState(
        ports=PortsContext(
            MockPortsBackend(FIXTURES / "spusbhost_m_series.json"), LEVEL_FULL
        )
    )
    result = execute_tool(store, "list_network_interfaces", "{}", None, policy)
    assert "192.168.1.42" in result.text and "usb-ethernet" in result.text
    assert "aa:bb:cc" not in result.text
    listing = execute_tool(store, "list_port_devices", "{}", None, policy)
    assert "Xiaomi 15T Pro" in listing.text and "aa:bb:cc" not in listing.text
