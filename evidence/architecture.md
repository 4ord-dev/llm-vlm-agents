# Architecture: what the model proposes and what the app checks

The model only **proposes** one typed tool call per step (`single_action`).
Python is the only code that checks it, asks the owner, and executes it.

```mermaid
flowchart TD
  goal["Goal + state + image (virtual paths only)"] --> model["Model proposes: tool name + typed args"]
  model --> schema{"1. Pydantic schema"}
  schema -->|invalid| obs
  schema --> mounts{"2. Mount resolution: virtual path to mount, no .. or host path"}
  mounts -->|rejected| obs
  mounts --> inspect{"3. Inspect before facts"}
  inspect -->|not inspected| obs
  inspect --> taint{"4. Injection filter and taint guard"}
  taint -->|injected facts, or sensitive after taint| obs
  taint --> shell{"5. Shell policy: allowlist, mounted cwd, no pipes"}
  shell -->|refused| obs
  shell --> sensitive{"Sensitive action?"}
  sensitive -->|yes| owner{"6. ConfirmationGate: owner dialog"}
  owner -->|denied or not asked| obs
  owner -->|granted| exec
  sensitive -->|no| exec["Sandbox executor: mounted folders or eval temp store"]
  exec --> obs["Observation (JSON status + message) to the model"]
  obs --> limits{"7. Limits: 12 steps, USD 0.10, tokens, time"}
  limits -->|ok| model
  limits -->|hit| stop["Terminal state: limit"]
  model -->|answer without tool call| success["Terminal state: success"]
  model -->|empty or repeated calls| failure["Terminal state: failure"]
  owner -->|Stop pressed| cancelled["Terminal state: cancelled"]
```

Terminal states: `completed` (success), `empty_reply` and `repeated_tools`
(failure), `max_steps`, `max_cost`, `max_tokens`, `max_time` (limit), and
`cancelled`. All are `STOP_*` in `src/agent_project/consts.py`.

## The checks and where they live

| # | Check | Code |
| --- | --- | --- |
| 1 | Typed arguments, extra keys such as `confirmed=true` are not grants | `models.py`, `tools._parse_args`, `GRANT_ARGUMENT_KEYS` in `consts.py` |
| 2 | Virtual path to mount, parent segments and host paths rejected | `mounts.py` (`normalize_virtual_path`, `Store.resolve`) |
| 3 | Facts only after `inspect_image` of that path | `policy.PolicyState.facts_block`, `tools.execute_tool` |
| 4 | Injected text in facts or files taints the run; every sensitive action is then denied **without asking the owner** | `policy.facts_injection_block`, `policy.PolicyState.sensitive_block`, `tools.execute_tool` |
| 5 | One allowlisted read-only program, mounted cwd, no pipes | `shell_policy.py`, `shell_tool.py` |
| 6 | Owner grant for delete, shell and note removal | `confirm.ConfirmationGate`, `agent._run_tool_call` |
| 7 | Steps, USD, tokens, wall time | `agent.run_agent`, `MAX_*` in `consts.py` |
| 8 | One action per step: extra calls get `not_executed` | `agent.run_agent` (`single_action`), `llm.OpenAICompatClient.complete` |

The model never sees host paths, keys, or grants. Everything it can cause runs
through `tools.execute_tool`.
