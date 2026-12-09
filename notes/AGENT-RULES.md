# Testing

- Per item: `uv run pytest -q tests/<files the item touches>`.
- Before the final commit: `uv run pytest -q` once (~1.5 min). Quick loop: `-m "not slow"`.
- Never more than 2 attempts on a test the item did not touch; report it instead.
- New GUI tests use `make_window`. Never leave a timer without a context object.
- Wait for a known single-shot timer with `QTest.qWait(<const> * 2)`, never a bare `processEvents()` loop.
- Never call real `lp`, `cancel`, `lpstat`, `ipptool`, or Bluetooth.
- Never read `.env`. Never `git push`.
