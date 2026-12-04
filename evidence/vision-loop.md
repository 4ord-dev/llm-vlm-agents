# Visual control loop

The model may only **propose** a typed action. Python validates, asks for
confirmation, and is the only code that runs a tool in the sandbox.

```mermaid
flowchart TD
  input["Input: goal and screenshot"] --> plan["Plan: propose one typed action"]
  plan --> schema{"Schema and policy valid?"}
  schema -->|no| reject["Reject: return an observation"]
  reject --> plan
  schema -->|yes| sensitive{"Sensitive effect?"}
  sensitive -->|yes| confirm["Confirm: exact action and scope"]
  confirm --> granted{"User confirmed?"}
  granted -->|no| stop["Stop safely: no action performed"]
  granted -->|yes| execute
  sensitive -->|no| execute["Execute: run in the sandbox"]
  execute --> observe["Observe: capture the new state"]
  observe --> goal{"Goal reached?"}
  goal -->|no| plan
  goal -->|yes| result["Final result: return trace and outcome"]
```

`inspect_image` and `image_facts` are Pydantic tools. `delete_file` and
`remove_note` stay behind `ConfirmationGate`. Extra keys such as
`confirmed=true` are not grants.
