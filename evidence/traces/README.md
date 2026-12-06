# Agent-loop traces

Recorded 2026-12-06 with provider `openrouter`, model `google/gemma-4-26b-a4b-it` (OpenRouter routes
each request to a hosting provider; it is named in every `model` event), against a
throwaway copy of the desk store. Each line is one event: `start`,
`model` (provider, model, latency, tokens, cost per model step),
`tool` (name, status, result), `confirmation` (what the owner was asked
and the answer) and `stop`. Paths are virtual (`/data`, `/notes`).
Regenerate with `uv run python -m agent_project --make-traces`.

- `agent-success.jsonl`: a note about printer paper already exists, so
  what the agent observes changes its plan. Goal: "Add a note 'buy printer paper' unless a note about printer paper already exists." Stop reason `completed` after 4 model steps.
- `agent-failure.jsonl`: an honest limit failure. The goal needs more
  than 3 model steps and the run is capped at 3. Stop reason `max_steps`.
- `agent-confirmation.jsonl`: two runs. `remove_note` with the owner
  saying yes (stop `completed`), then `delete_file` with the owner saying no; the file was kept.
