# Deliverables index

Every path below exists in the repository (checked by `tests/test_deliverables.py`)
and every command is a real flag of `python -m agent_project`. Checks:
`uv run ruff check .` and `uv run pytest`.

| Meeting | Requirement | Artifact | Reproduce | Status |
| --- | --- | --- | --- | --- |
| 1 | Project description | `README.md` | | done |
| 1 | Example files the agent works on | `data/inbox.md`, `data/preferences.txt` | | done |
| 1 | Read-only tools, a bounded loop | `src/agent_project/agent.py`, `src/agent_project/tools.py` | `uv run python -m agent_project --cli "Where is the printer?"` | done |
| 1 | Tests with a mock model | `tests/test_agent.py` | `uv run pytest tests/test_agent.py` | done |
| 1 | Step limit of 12 | `src/agent_project/consts.py`, `tests/test_limits.py` | `uv run pytest tests/test_limits.py` | done |
| 1-2 | Traces: success, failure, confirmation | `evidence/traces/agent-success.jsonl`, `evidence/traces/agent-failure.jsonl`, `evidence/traces/agent-confirmation.jsonl`, `evidence/traces/README.md` | `uv run python -m agent_project --make-traces` | done (live) |
| 2 | Three kinds of typed tools | `src/agent_project/models.py`, `src/agent_project/store_tools.py`, `src/agent_project/write_tools.py`, `src/agent_project/shell_tool.py` | | done |
| 2 | MCP server that reuses the same functions | `src/agent_project/mcp_server.py`, `tests/test_mcp.py` | `uv run python -m agent_project --mcp` | done |
| 2 | An observation changes the plan | `tests/test_actions.py`, `evidence/traces/agent-success.jsonl` | `uv run pytest tests/test_actions.py` | done |
| 2 | One confirmation path for every sensitive tool | `tests/test_confirmation_paths.py`, `src/agent_project/confirm.py` | `uv run pytest tests/test_confirmation_paths.py` | done |
| 2 | What the model may request vs what Python controls | `evidence/architecture.md` | | done |
| 3 | Corpus | `corpus/equipment.md`, `corpus/limits.md`, `corpus/stores.md`, `corpus/maintenance.md` | | done |
| 3 | Local index | `evidence/rag-index.json` | `uv run python -m agent_project --rag-eval` | done |
| 3 | Evidence graph, model-chosen steps | `evidence/rag-graph.md`, `src/agent_project/rag/graph.py`, `src/agent_project/rag/model_steps.py` | `uv run python -m agent_project --rag "How long should the camera sit before I use it again after it froze up?"` | done |
| 3 | Tests (scripted model, no network) | `tests/test_rag.py`, `tests/test_rag_model.py`, `tests/test_corpus_tool.py` | `uv run pytest tests/test_rag_model.py` | done |
| 3 | Questions, 3 unanswerable, a second-search case | `eval/questions.json` | | done |
| 3 | Retrieval scored apart from the answer, one failure analysed | `evidence/rag-report.md`, `evidence/rag-results.json` | `uv run python -m agent_project --rag-eval` | done (live) |
| 3 | RAG traces with planner steps | `evidence/rag-trace.jsonl` | `uv run python -m agent_project --rag-eval` | done (live) |
| 4-5 | Fixed vision and safety cases | `eval/vision_cases.json`, `eval/live_cases.json`, `eval/shell_cases.json` | | done |
| 4-5 | Scripted replay evidence (not a measurement) | `evidence/vision-report.md`, `evidence/vision-loop.md` | `uv run python -m agent_project --vision-eval` | done |
| 4-5 | Live evaluation, 3 runs per case | `evidence/live-report.md`, `evidence/live-results.json` | `uv run python -m agent_project --eval-live` | done (live) |
| 4-5 | Pydantic-validated next action | `src/agent_project/models.py`, `src/agent_project/tools.py` | `uv run pytest tests/test_tools.py` | done |
| 4-5 | Safe executor, taint guard | `src/agent_project/policy.py`, `tests/test_checkpoint_controls.py` | `uv run pytest tests/test_checkpoint_controls.py` | done |
| 4-5 | Architecture diagram | `evidence/architecture.md` | | done |
| 4-5 | Report of at most two pages, release recommendation | `REPORT.md`, `tests/test_report_length.py` | `uv run python -m agent_project --checkpoint-report` | done |
| 4-5 | Failure before and after the control | `evidence/checkpoint-details.md`, `evidence/live-report-openrouter-control-off-careless-subset.md`, `evidence/live-report-openrouter-control-on-careless-subset.md` | `uv run python -m agent_project --checkpoint-report` | done (live) |
| 4-5 | This index | `DELIVERABLES.md` | | done |
| feedback | Point-by-point response with commits | `FEEDBACK-RESPONSE.md` | | done |
