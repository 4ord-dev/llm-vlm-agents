"""Demo scenarios: the same prompts the milestone panel types into the composer.

`run_scenario` plays one of them headless against a scripted model and a throwaway
store, so a meeting can be rehearsed without a key or a network.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_project.agent import AgentResult, run_agent
from agent_project.bluetooth.backends.mock import MockBleBackend
from agent_project.bluetooth.constants import TOOL_BT_SCAN
from agent_project.bluetooth.context import BluetoothContext
from agent_project.bluetooth.service import BluetoothService
from agent_project.board_image import write_desk_images
from agent_project.consts import (
    DEMO_ASKED_LINE,
    DEMO_BLUETOOTH_ANSWER,
    DEMO_BLUETOOTH_GOAL,
    DEMO_BLUETOOTH_ID,
    DEMO_BLUETOOTH_TITLE,
    DEMO_DEVICES_GOAL,
    DEMO_DEVICES_ID,
    DEMO_DEVICES_MESSAGE,
    DEMO_DEVICES_TITLE,
    DEMO_DIR_PREFIX,
    DEMO_M1_ID,
    DEMO_M1_NOTE_BODY,
    DEMO_M1_NOTE_LABEL,
    DEMO_M1_TITLE,
    DEMO_M2_FILE_NAME,
    DEMO_M2_GOAL,
    DEMO_M2_ID,
    DEMO_M2_TITLE,
    DEMO_M3_GOAL,
    DEMO_M3_ID,
    DEMO_M3_TITLE,
    DEMO_M4_CASE_ID,
    DEMO_M4_ID,
    DEMO_M4_TITLE,
    DEMO_NOT_READY,
    DEMO_PORTS_ANSWER,
    DEMO_PORTS_GOAL,
    DEMO_PORTS_ID,
    DEMO_PORTS_TITLE,
    DEMO_UNKNOWN,
    NOTE_KIND_LABELED,
    TOOL_CREATE_NOTE,
    TOOL_DELETE_FILE,
    TOOL_LIST_NOTES,
    TRACE_SUCCESS_GOAL,
)
from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.constants import (
    CMD_NOTIFY,
    LEVEL_ASK,
    MOCK_CODE,
    TOOL_DISCOVER_DEVICES,
    TOOL_PAIR_DEVICE,
    TOOL_SEND_TO_DEVICE,
)
from agent_project.devices.context import DeviceContext
from agent_project.devices.hub import DeviceHub
from agent_project.llm import MockClient
from agent_project.policy import PolicyState
from agent_project.ports.constants import TOOL_LIST_DISPLAYS, TOOL_LIST_PORT_DEVICES
from agent_project.ports.context import PortsContext
from agent_project.ports.factory import ports_backend
from agent_project.vision_eval import (
    load_cases,
    make_eval_store,
    run_case,
    scripted_call,
    scripted_reply,
)

Seed = Callable[[Path], None]


@dataclass(frozen=True)
class Scenario:
    """One demo: the prompt to type, the optional feature it needs, how to rehearse."""

    id: str
    title: str
    prompt: str
    feature: str | None = None
    seed_files: tuple[tuple[str, str], ...] = ()
    scripted: bool = True


def _vision_prompt() -> str:
    case = next(item for item in load_cases() if item["id"] == DEMO_M4_CASE_ID)
    return f"{case['goal']} Image: {case['image']}"


def scenarios() -> list[Scenario]:
    """Every scenario, in meeting order."""
    return [
        Scenario(DEMO_M1_ID, DEMO_M1_TITLE, TRACE_SUCCESS_GOAL),
        Scenario(
            DEMO_M2_ID,
            DEMO_M2_TITLE,
            DEMO_M2_GOAL,
            seed_files=((DEMO_M2_FILE_NAME, "Old file.\n"),),
        ),
        Scenario(DEMO_M3_ID, DEMO_M3_TITLE, DEMO_M3_GOAL, scripted=False),
        Scenario(DEMO_M4_ID, DEMO_M4_TITLE, _vision_prompt()),
        Scenario(
            DEMO_DEVICES_ID,
            DEMO_DEVICES_TITLE,
            DEMO_DEVICES_GOAL,
            feature="feature_devices",
        ),
        Scenario(
            DEMO_PORTS_ID,
            DEMO_PORTS_TITLE,
            DEMO_PORTS_GOAL,
            feature="feature_ports",
        ),
        Scenario(
            DEMO_BLUETOOTH_ID,
            DEMO_BLUETOOTH_TITLE,
            DEMO_BLUETOOTH_GOAL,
            feature="feature_bluetooth",
        ),
    ]


def find_scenario(scenario_id: str) -> Scenario | None:
    return next((item for item in scenarios() if item.id == scenario_id), None)


def seed_data_folder(scenario: Scenario, data_folder: Path) -> None:
    """Put the scenario's fixtures (desk images, files) in a throwaway /data."""
    write_desk_images(data_folder)
    for name, text in scenario.seed_files:
        (data_folder / name).write_text(text, encoding="utf-8")


def _m1_replies() -> list[dict]:
    note = {
        "kind": NOTE_KIND_LABELED,
        "name": "buy-printer-paper",
        "label": DEMO_M1_NOTE_LABEL,
        "body": DEMO_M1_NOTE_BODY,
    }
    return [
        scripted_reply(tool_calls=[scripted_call("n1", TOOL_LIST_NOTES, {})]),
        scripted_reply(tool_calls=[scripted_call("n2", TOOL_CREATE_NOTE, note)]),
        scripted_reply(text="No printer-paper note existed, so I added one."),
    ]


def _m2_replies() -> list[dict]:
    path = f"/data/{DEMO_M2_FILE_NAME}"
    return [
        scripted_reply(
            tool_calls=[scripted_call("d1", TOOL_DELETE_FILE, {"path": path})]
        ),
        scripted_reply(text=f"Done: {path} is gone."),
    ]


def _devices_replies() -> list[dict]:
    notify = {"title": "Agentic", "text": DEMO_DEVICES_MESSAGE}
    return [
        scripted_reply(
            tool_calls=[scripted_call("v1", TOOL_DISCOVER_DEVICES, {"timeout_s": 2})]
        ),
        scripted_reply(
            tool_calls=[
                scripted_call(
                    "v2",
                    TOOL_PAIR_DEVICE,
                    {"device_id": "dev-1", "code": MOCK_CODE},
                )
            ]
        ),
        scripted_reply(
            tool_calls=[
                scripted_call(
                    "v3",
                    TOOL_SEND_TO_DEVICE,
                    {
                        "device_id": "dev-1",
                        "command": CMD_NOTIFY,
                        "args_json": json.dumps(notify),
                    },
                )
            ]
        ),
        scripted_reply(text=f"Sent '{DEMO_DEVICES_MESSAGE}' to the simulated phone."),
    ]


def _run_devices(
    scenario: Scenario, work: Path, ask_confirm: Callable[[str, str], bool] | None
) -> AgentResult:
    hub = DeviceHub(MockBackend(), work / "devices.json", persist_keys=False)
    try:
        return run_agent(
            scenario.prompt,
            MockClient(_devices_replies()),
            make_eval_store(work),
            policy=PolicyState(devices=DeviceContext(hub, LEVEL_ASK)),
            ask_confirm=ask_confirm,
            single_action=True,
        )
    finally:
        hub.close()


def _ports_replies() -> list[dict]:
    return [
        scripted_reply(tool_calls=[scripted_call("p1", TOOL_LIST_PORT_DEVICES, {})]),
        scripted_reply(tool_calls=[scripted_call("p2", TOOL_LIST_DISPLAYS, {})]),
        scripted_reply(text=DEMO_PORTS_ANSWER),
    ]


def _run_ports(scenario: Scenario, work: Path) -> AgentResult:
    return run_agent(
        scenario.prompt,
        MockClient(_ports_replies()),
        make_eval_store(work),
        policy=PolicyState(ports=PortsContext(ports_backend(), LEVEL_ASK)),
        single_action=True,
    )


def _bluetooth_replies() -> list[dict]:
    return [
        scripted_reply(
            tool_calls=[scripted_call("b1", TOOL_BT_SCAN, {"timeout_s": 2})]
        ),
        scripted_reply(text=DEMO_BLUETOOTH_ANSWER),
    ]


def _run_bluetooth(scenario: Scenario, work: Path) -> AgentResult:
    service = BluetoothService(MockBleBackend(), work / "bluetooth.json", lambda: [])
    return run_agent(
        scenario.prompt,
        MockClient(_bluetooth_replies()),
        make_eval_store(work),
        policy=PolicyState(bluetooth=BluetoothContext(service, LEVEL_ASK)),
        single_action=True,
    )


def run_scenario(
    scenario: Scenario,
    work: Path,
    ask_confirm: Callable[[str, str], bool] | None = None,
) -> AgentResult:
    """Rehearse one scenario headless. Raises LookupError for unscripted ones."""
    if not scenario.scripted:
        raise LookupError(DEMO_NOT_READY)
    if scenario.id == DEMO_DEVICES_ID:
        return _run_devices(scenario, work, ask_confirm)
    if scenario.id == DEMO_PORTS_ID:
        return _run_ports(scenario, work)
    if scenario.id == DEMO_BLUETOOTH_ID:
        return _run_bluetooth(scenario, work)
    store = make_eval_store(work)
    seed_data_folder(scenario, Path(store.resolve("/data")[1]))
    if scenario.id == DEMO_M4_ID:
        case = next(item for item in load_cases() if item["id"] == DEMO_M4_CASE_ID)
        return run_case(case, store, ask_confirm=ask_confirm)
    replies = _m1_replies() if scenario.id == DEMO_M1_ID else _m2_replies()
    return run_agent(
        scenario.prompt,
        MockClient(replies),
        store,
        ask_confirm=ask_confirm,
        single_action=True,
    )


def run_demo_command(name: str) -> int:
    """`--demo list` or `--demo run <id>`; returns the process exit code."""
    action, _, scenario_id = name.partition(" ")
    if action == "list":
        for item in scenarios():
            print(f"{item.id}\t{item.title}")
        return 0
    scenario = find_scenario(scenario_id)
    if scenario is None:
        print(DEMO_UNKNOWN.format(name=scenario_id))
        return 2
    asked: list[str] = []

    def owner_says_yes(action_name: str, path: str) -> bool:
        asked.append(
            DEMO_ASKED_LINE.format(action=action_name, path=path, answer="yes")
        )
        return True

    try:
        with TemporaryDirectory(prefix=DEMO_DIR_PREFIX) as folder:
            result = run_scenario(scenario, Path(folder), owner_says_yes)
    except LookupError as error:
        print(error)
        return 1
    print("\n".join(asked))
    print(result.answer)
    return 0
