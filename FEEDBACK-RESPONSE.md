# Response to feedback (reviewed commit 2ae2311)

Branch `feat/gui-v2`; the commit that adds this file sits on top of `ee6739a`.
All checks: `uv run ruff check . && uv run pytest`. Every deliverable:
[DELIVERABLES.md](DELIVERABLES.md).

1. **Meetings 4-5.** Added fixed cases `eval/vision_cases.json` and
   `eval/live_cases.json`, live runs (3 per case, average and worst) in
   `evidence/live-report.md`, Pydantic-validated actions (`models.py`,
   `tools.py`), the diagram `evidence/architecture.md`, a two-page `REPORT.md`
   generated from the artifacts, and `DELIVERABLES.md`. Commits: `909efff`,
   `2bf2f5b`, `931c409`, `ee6739a`. Verify: `uv run python -m agent_project
   --vision-eval`, `--eval-live`, `--checkpoint-report`.
2. **Meeting 3.** The model now picks the next RAG step (typed `NextStep`,
   Python guards, one repair retry) and writes the answer; `verify_citations`
   still checks it in code. The keyword router remains only as the `rules`
   baseline. New case `second-search-warmup` needs two searches. Retrieval
   and answer are scored separately in `evidence/rag-report.md`. Honest note:
   the planner prompt and one corpus sentence were tuned on this corpus.
   Commits: `f0c540d`, `66e676f`. Verify: `uv run python -m agent_project
   --rag-eval --rag-mode model`.
3. **Meetings 1-2.** Live traces `evidence/traces/agent-success.jsonl`,
   `agent-failure.jsonl`, `agent-confirmation.jsonl` with provider, model,
   tokens, cost and latency per step. Commit: `68bae92`. Verify:
   `uv run python -m agent_project --make-traces`.
4. **Step limit.** `MAX_MODEL_STEPS = 12` in `consts.py`, locked by
   `tests/test_limits.py` (a loop that never answers stops at exactly 12 model
   calls). Commit: `a515183`.
5. **Sensitive tools.** Every sensitive tool (`delete_file`, `remove_note`,
   `run_shell`, `update_note`, the MCP admin tools, `call_mcp_tool`) goes
   through one confirmation in `agent._run_tool_call`. `remove_note` could not
   succeed before; `test_remove_note_can_succeed_through_the_agent_loop` covers
   it. Commit: `a515183`. Verify: `uv run pytest
   tests/test_confirmation_paths.py`.
