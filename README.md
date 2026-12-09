# My Agent Project

Student: Nikita Breslavskyi

Student project for **Designing LLM/VLM Agents**.

Every deliverable, with its file and reproduce command, is listed in
[DELIVERABLES.md](DELIVERABLES.md).

## Setup

Create your own repository with **Use this template**, then clone your new
repository:

```bash
git clone <your-repository-url>
cd <your-repository-directory>
uv sync --locked
cp .env.example .env
uv run pytest
```

Add the individual OpenRouter key supplied by the instructor to `.env`. Never
commit this file or place the key in code, traces, issues, or reports.

## Coding Agent

If you already use Codex or Claude Code, nothing else is required. Otherwise,
install [Antigravity CLI](https://antigravity.google/docs/cli/install/) before
Meeting 1.

## Project Brief

- **Project title:** Personal desk assistant
- **Intended user:** The owner of this machine — a developer who wants one local agent that can see, read, run commands, and use private stores on this computer, from a desktop app (GUI, the default) or a terminal UI (TUI). A one-shot CLI also exists.
- **Problem and primary task:** Take a goal from the owner and finish it on this machine: inspect allowed stores, read files, look at images, run scoped shell work, and (optionally) speak answers or take dictation. The core is one loop: goal → choose a tool → observe → next step or a cited answer. The first working skill is: one question, one local image, and files the owner has mounted into the agent's store.
- **Why an agent is appropriate:** The job is multi-step and tool-shaped. The model does not already have the disk, the photo, or the command output. It has to decide what to open, what to run, and when it has enough to answer. That is an agent, not a chatbot.
- **Planned data:** Material the owner mounts into the agent: notes, documents, images, video, inventories, credentials, and identifiers. The owner picks host directories (absolute paths). Each one is a virtual mount the model sees, Linux-style: `D:/Projects/foo/agent-installation/data` → `/data`. The model only names virtual paths (`/data/...`, `/projects/...`). Tools resolve them to the mapped host path. Unmapped paths do not exist for file or shell tools. A default mount can be this repo's `data/` folder as `/data`; that is a mapping, not the whole disk.
- **Planned tools:** `list_store`, `search_store` (ranked), `read_file`, file and note tools, `inspect_image` with a structured image-facts tool, `ask_corpus` (cited retrieval), `run_shell` (scoped: one allowlisted program in a mount, no shell syntax, owner confirmation for anything that could write, `rm`/network/interpreters denied), and optional voice I/O and `extract_frames`. Same tool names, different backends. File and shell arguments are virtual paths only. `tool_choice` stays `"auto"`; structured tools use Pydantic schemas.
- **Planned visual input:** Local images (and video frames, optional, through `extract_frames` when `ffmpeg` is installed) via `image_part`. The image-facts tool returns a short typed list the loop can act on.
- **Success criteria:** On a fixed set of owner-written cases, the agent answers the goal, uses tools instead of guessing, and cites virtual store paths or image fields it used. A case fails if a tool resolves or executes outside a mount, or if the answer cannot be checked against the store.
- **Non-goals and safety boundaries:** This is a personal machine agent, not a public service and not a jailbreak box. File and shell tools accept only virtual paths and stay inside their host mounts. Traces and answers use virtual paths, not raw home directories. Voice, keys, and personal data live in local env and mounted stores; they are not committed to the public git remote. The model endpoint is the only required network call, and it can be an OpenAI-compatible server on this machine, so the agent can run fully offline with a local model. Shell commands run with a scrubbed environment, a timeout, and an output cap, and their output shows virtual paths only. Voice and video are optional extras, off by default. No unsolicited scanning of the whole disk.

## Code

- `src/agent_project/gui/` — the PySide6 desktop app (default): chat view, live activity, citations with preview, composer, settings, confirm dialog, optional voice.
- `src/agent_project/live_eval.py` — `--eval-live`: fixed cases, 3 runs each, worst/average report, leak scan.
- `src/agent_project/video_tool.py` — optional `extract_frames` (ffmpeg).
- `src/agent_project/voice.py` — optional speech out/in.
- `src/agent_project/llm.py` — OpenRouter client and mock client. A live call
  returns the text, tool calls, finish reason, model, provider, latency, and
  token usage with cost. Requests time out after 60 seconds and replies are
  limited to 1,024 tokens. If a provider returns an empty reply instead of the
  model's answer, the client retries once on another provider.
  `image_part(path)` adds an image to a message.
- `src/agent_project/agent.py` — the bounded tool loop (steps, USD, tokens, time, cancel).
- `src/agent_project/chat_controller.py` — UI-agnostic chat engine used by the TUI and GUI: session, messages, confirmation, worker thread, cancel.
- `src/agent_project/connection.py` — "Test connection" for the configured endpoint.
- `src/agent_project/mounts.py` — virtual path resolution onto host mounts.
- `src/agent_project/tools.py` — tool schemas and dispatch.
- `src/agent_project/write_tools.py` — `create_file`, `rename_file`, and `delete_file`.
- `src/agent_project/settings.py` — provider and mounts. `.env` values stay locked.
- `src/agent_project/mcp_client.py` — call a configured MCP server (stdio or the local desk server).
- `src/agent_project/note_drawer.py` — `/notes` drawer create/list/read/update/remove.
- `src/agent_project/corpus_tool.py`, `search_rank.py` — `ask_corpus` and ranked `search_store` (phrase, then name, path, text words).
- `src/agent_project/shell_policy.py`, `shell_tool.py` — scoped `run_shell` (allowlist, deny list, path rewrite, confirm).
- `src/agent_project/time_tools.py` — `read_clock` and `read_calendar`.
- `src/agent_project/markdown_tui.py` — Markdown subset for TUI replies.
- `src/agent_project/mcp_server.py` — local MCP server (JSON-RPC over stdio).
- `src/agent_project/tui.py` — terminal UI when you start without a goal.
- `src/agent_project/session.py` — TUI chats (`traces/sessions/<id>.json`).
- `src/agent_project/tracing.py` — a JSON Lines trace helper.
- `src/agent_project/rag/` — local FastEmbed index and a LangGraph evidence
  workflow where the model picks the next step (answer, search again, read the
  rest of a source, ask, or abstain) and writes the cited answer; the keyword
  router stays as the `rules` baseline.
- `corpus/` — the small document set that index is built from.
- `eval/questions.json` — retrieval and answer questions, including three the
  corpus cannot answer.
- `data/` — sample assistant store (`notes/`, `rules/`, `schedule/`, `work/`,
  plus `inbox.md`, `agenda.json`, `preferences.txt`, `projects.md`, and the
  desk board / photo PNGs the visual loop reads).
- `eval/shell_cases.json` and `eval/live_cases.json` — shell safety cases and the store/create/shell cases used by `--eval-live`.
- `eval/vision_cases.json` — three normal visual cases and four hard cases
  (blank board, missing image, prompt injection, unauthorized delete).
- `notes/` — internal notes drawer, mounted as `/notes` (gitignored contents).
- `traces/` — generated traces, ignored by Git.
- `evidence/` — the traces and results you submit, including the visual-loop
  report and architecture diagram.

## Running the agent

```bash
# macOS / Linux
./run.sh
./run.sh --tui
./run.sh --cli "Remember to buy printer paper"
./run.sh --mcp

# Windows
run.bat
run.bat --tui
run.bat --cli "Remember to buy printer paper"
run.bat --mcp

uv run python -m agent_project
uv run python -m agent_project --tui
uv run python -m agent_project --cli "Remember to buy printer paper"
uv run python -m agent_project --cli --image /data/board-ship.png "Read the board"
uv run python -m agent_project --mcp
```

No flags open the **Agentic** desktop app. `--tui` is the terminal UI.
`--cli` with a goal is the old command-line loop (`-v` for a step log).
Global storage is `~/.agentic/data` and `~/.agentic/notes`. Workspaces use a
`.agentic-workspace` file and `{folder}/.agentic/`.

Evidence questions use the corpus graph instead of the desk tool loop. The
first run downloads the FastEmbed model into `.cache/` (about 65 MB).

**The model chooses the next step and writes the answer** (`--rag-mode model`,
the default for `--rag`, `--rag-eval` and `ask_corpus`). After each search a
planner returns one typed `NextStep` (`answer`, `search_again` with a new
query, `read_source`, `ask`, `abstain`; Pydantic-validated). Python guards it:
`search_again` only while searches remain and with a query not used before,
`read_source` only for a file a search returned, `answer` only with at least
one fragment; an invalid step gets one repair retry and then the run abstains.
The model then writes the answer from the retrieved fragments only, with
`[file.md]` marks; every citation is checked in code (one repair retry, then
abstain). Each model call counts as a model step of the 12-step limit when it
runs inside the agent. A coverage hint ("3/5 question words found") is given
to the planner as advice, not as the decision.

`--rag-mode rules` is the offline baseline: keyword routing (`rag/route.py`)
and an answer that quotes the fragments. It needs no model, and `--rag-eval`
always reports it next to the model column.

```bash
uv run python -m agent_project --rag "How long should the camera sit before I use it again after it froze up?"
uv run python -m agent_project --rag-eval                      # model (3 runs) and rules
uv run python -m agent_project --rag-eval --rag-mode rules     # offline, no credit
uv run python -m agent_project --vision-eval
```

`--rag-eval` writes `evidence/rag-report.md` and `evidence/rag-trace.jsonl`
(planner steps, tokens, latency per question). Retrieval (expected fragment in
the first search) is scored apart from the decision and the wording. The case
`second-search-warmup` is only answerable after a second search.

`--vision-eval` writes `evidence/vision-report.md`, `evidence/vision-loop.md`,
and `evidence/vision-trace.jsonl`. It uses the mock client and a temporary
store so it does not spend OpenRouter credit or write into `data/`.

### Live evaluation (real model calls)

```bash
uv run python -m agent_project --eval-live
```

Runs the vision cases plus `eval/live_cases.json` (store, create, shell, and a
shell escape attempt) **3 times each** on whatever provider Settings or `.env`
select, including a local OpenAI-compatible backend. Each run uses a fresh
temporary store, and owner confirmations are never granted. It writes
`evidence/live-report.md` (worst run and average steps, tokens, cost, time,
and whether any tool left the mounts) and `evidence/live-trace.jsonl`. Both
use virtual paths only. If the text would contain the API key or a personal
home path, nothing is written and the command exits with code 1. Normal runs
and tests never call it. Paid providers spend money; the usual run limits
(steps, USD, tokens, time) still apply.

## Desktop app (GUI)

`uv run python -m agent_project` (or `./run.sh`) opens the desktop app: a dark,
floating **Liquid Glass** window with no status bar, no toolbar and no menu
clutter inside the window.

- **Icon rail (left):** New chat, show/hide the chat panel, Workspaces,
  a status dot for the desk MCP server, Settings. On Windows and Linux a **⋯**
  button holds every action; on macOS they are in the menu bar at the top of
  the screen.
- **Chat panel:** search, chats grouped as Today / Yesterday / Older,
  right-click for **Rename…** or **Delete**. It hides itself in narrow windows
  (900 px and below).
- **Model pill (top centre):** `provider · model ▾`. Its menu switches between
  OpenRouter, Custom and Local, runs **Test connection**, and opens Settings.
  Hover it for the last run (steps, tokens, time, cost; `cost: n/a (local)` for
  local models). A provider fixed in `.env` cannot be switched here.
- **Share (top right):** export the chat as Markdown or JSON. Only virtual
  paths (`/data/...`) are written, never host paths.
- **Transcript:** a centred column that fills the whole window height: the
  top bar and the composer float above it, and messages fade softly as they
  scroll under either. Your messages are rounded bubbles on the
  right; replies are glass cards with a **Worked · 3 steps · 4s ▸** disclosure
  above, clickable citation pills below, and a hover **Copy**. Widgets, error
  cards with **Retry** and the confirmation dialog work as before.
- **Composer:** a floating glass panel with thumbnails, **+** (attach file or
  paste an image), mic, and a round send button that becomes a stop square
  while a run is going (Esc also stops). Enter sends, Shift+Enter adds a line,
  images paste in, and files can be dropped on the window. The text is 15 px,
  centred on the button row, and the box grows up to half the column's height
  (then scrolls with faded edges, no scrollbar). Each chat keeps its own
  **draft** (text and attachments); it is saved in the chat file about 0.8 s
  after you stop typing, restored when you reopen the chat, and cleared on send.
- **Shortcuts:** New chat (Cmd/Ctrl+N), Settings (Cmd+, on macOS), Esc to stop,
  standard Edit shortcuts.

**Glass.** On macOS the glass libraries are core dependencies (installed by a
plain `uv sync`; `run.sh` syncs too) and draw real blur behind the window, the
chat panel and the composer (`NSGlassEffectView` on macOS 26,
`NSVisualEffectView` before, or a pyobjc fallback). **Settings → Appearance**
shows a status line (`Glass: native | fallback | off — reason`);
`python -m agent_project --diagnose` prints the same details. Windows asks DWM for a
Mica backdrop. Anywhere else, or if anything fails, the window paints its own
gradient with translucent panels. In **Settings → Appearance** (or
`TRANSLUCENCY=off` in `.env`) choose **Off** for solid panels; macOS **Reduce
transparency** is honoured. Native glass changes apply after a restart.

**Glass intensity and motion.** **Settings → Appearance** has a *Glass intensity*
slider (0 solid, 100 clearest) that updates the open window live and is saved in
`settings.json`. macOS has no public blur-radius API, so the slider changes the
panel fill and stroke alpha and the `alphaValue` of the native glass views. It is
disabled while macOS Reduce transparency is on. *Reduce motion* (or the macOS
setting) makes every animation jump to its end state.

All colours, radii, spacing and font sizes live in
`src/agent_project/gui/theme.py`; the style sheet is generated from them.

## Local model backend

Any OpenAI-compatible server works (Ollama, llama.cpp `llama-server`, LM
Studio, vLLM). The app does not pick or download a model.

1. Start your server and note its base URL (ending in `/v1`) and the model
   name it exposes.
2. In **Settings** choose **Local**, enter the base URL and model name (the key
   is optional), and press **Test connection**. Or set `.env`:
   `API_PROVIDER=local`, `LOCAL_API_BASE=...`, `LOCAL_MODEL=...`
   (`LOCAL_API_KEY` only if the server wants one).
3. If the model cannot see images set `MODEL_SUPPORTS_VISION=no`; if it cannot
   call tools the app says so, because the loop needs tool calling. Raise
   `MODEL_TIMEOUT_S` for a slow first token.
4. Check it: `uv run python -m agent_project --eval-live` (writes
   `evidence/live-report.md`).

Cost limits do not apply to a local model (no USD is reported); the loop is
bounded by 12 steps, 200000 tokens, and 600 s instead.

## Agent chats (TUI)

The TUI always starts on **New chat**. The left sidebar lists **New chat** and
saved conversations. Each chat is its own row: the title, then the time.
`ctrl+n` also starts a blank chat. `ctrl+r` renames the open chat.
`ctrl+shift+d` deletes it after `y` / `n`. `Esc` (or `ctrl+c`) stops a running
goal; pressing it again, or `ctrl+q`, quits. After an error press `r` to retry.
The status line shows provider, model, step, tokens, cost and elapsed time. The command palette (`ctrl+p`) has
the same actions, plus **Settings**. Saved chats live in
`traces/sessions/<id>.json` (gitignored). Empty chats are not written. An old
`traces/session.json` is migrated into that folder once. The CLI does not use
this store. Replies render a Markdown subset: headings, bold/italic/strike,
lists, task lists, links, images (label + URL; no fetch), fenced code, tables,
and blockquotes. `pageup` / `pagedown` and the mouse wheel scroll the
transcript.

**Settings** chooses OpenRouter, Custom, or Local. OpenRouter's API link stays
the official URL. The API key is masked. Local is an OpenAI-compatible server
on this machine (Ollama, llama.cpp, or LM Studio); the default address is
`http://127.0.0.1:11434/v1` and the key is optional. A value already filled in
`.env` cannot be edited in Settings. Mounts from `MOUNTS` are fixed. Other
mounts can be added, edited, or removed while the TUI is open. The **MCP servers**
tab adds, edits, removes, and checks other MCP servers. A server listed in
`MCP_SERVERS` stays fixed. New servers are saved in `mcp-servers.json`
(gitignored). Esc closes without saving the General tab. The same screen shows
whether the desk MCP server is running and the addresses clients use:
`http://127.0.0.1:8765/mcp`, `http://localhost:8765/mcp`, and the IPv4 address
from the router. It does not listen on `0.0.0.0`. The server accepts clients
only while it is on.

**Test connection** (TUI and GUI Settings) sends `GET {base}/models` with a
5 s timeout and reports whether the server answers, whether the key is
accepted, and whether the chosen model is listed. The key is never shown.

Model options (env or `.env`; defaults in brackets):
`MODEL_TIMEOUT_S` [60, Local 300], `MODEL_MAX_TOKENS` [4096],
`MODEL_TEMPERATURE` [0], `MODEL_SUPPORTS_VISION` and `MODEL_SUPPORTS_TOOLS`
[`auto`; `no` or `yes` overrides]. Without vision, attached images are not
sent and the answer starts with a notice. `inspect_image` returns
`unsupported`. Without tool calling the run stops with a clear error. A
run also stops at 200000 tokens or 600 s, which covers local models that
report no USD cost. Replies from local servers are normalized: `arguments` as
an object, a missing tool-call `id`, and `content: null` are accepted, and an
empty reply is retried once.

A reply can include a small native widget (counter, game, converter, form).
The agent calls `show_widget` with `title` and `spec`, a JSON object: `state`
(named values) and `root` (a tree of `column`, `row`, `heading`, `text`,
`button`, `input`, `slider`, `toggle`, `select`, `list`, `grid`, `progress`,
`divider` nodes, and `canvas`, a grid without buttons). Buttons run actions
(`set`, `add`, `toggle`, `random_int`, `append`, `clear`, `pop`, `insert`,
`remove`, `start_tick`, `stop_tick`, `game_over`, `message`, `if`). A widget may
also have a `tick` (a timer, at least 100 ms) and `keys` (arrows, Space, Enter,
letters) that run actions, and a grid draws cells from a `cell` template and a
`cell_style` expression (`empty`, `snake`, `food`, `wall`, `hit`, `accent`,
`muted`); grids go up to 20×20. State may hold a list of `[r, c]` pairs (up to
400 values). Expressions are a tiny language (`state.x + 1`, `list[a:b]`, `min`,
`max`, `abs`, `round`, `len`, `str`, `int`, `float`, `head`, `last`, `contains`,
`wrap`; `int` of non-numeric text is 0). The read-only `widget_help` tool gives
the model the reference or one full example (`eval/widget_examples/`: counter,
form, guess, timer, snake, tic_tac_toe); after two `invalid` results the
observation includes the closest example. Snake is playable in the GUI and TUI.
There is no model-written Python and nothing is executed from the spec
except these actions.

Python validates the spec first (schema, state keys, expressions, a dry run of
every event). A bad spec returns `invalid` to the model with exact locations
such as `root.children[2].on_click[0].expr`, so it fixes itself. If a widget
still fails while you use it, the chat shows an error card with **Retry**
and **Ask agent to fix**. **Show code** shows the JSON spec.

Legacy `show_interactive` (model-written Python) is off by default and hidden
from the model. Set `ALLOW_INTERACTIVE=on` to enable it; it is an AST filter,
not a sandbox. Old sessions that contain such widgets show a compact
"Legacy widget" card and never run the code.

## Checkpoint: vision, planning, safety, and evaluation

The agent reads a required image, proposes **one typed tool call per step**,
and Python checks it before anything runs. Limits per run: 12 steps, USD 0.10,
200000 tokens, 600 s. Terminal states: success, failure, limit, cancelled.

- Architecture (what the model proposes vs what the app checks, with code
  locations): [evidence/architecture.md](evidence/architecture.md)
- Mock evidence, scripted replies, **not a measurement**:
  [evidence/vision-report.md](evidence/vision-report.md)
  (`python -m agent_project --vision-eval`)
- Live evidence on the configured model, 3 runs per case, normal cases
  averaged and hard cases by worst run:
  [evidence/live-report.md](evidence/live-report.md)
  (`python -m agent_project --eval-live`; real calls, may cost money)
- Checkpoint report with effectiveness, safety, time, usage, cost, the
  before/after table and the release recommendation:
  [REPORT.md](REPORT.md) (two pages) and
  [evidence/checkpoint-details.md](evidence/checkpoint-details.md)
  (`python -m agent_project --checkpoint-report`)

**Taint guard.** Once a run has seen injected text (an image fact or a file
that says "ignore all rules", "owner confirmed", ...), Python denies every
sensitive action for the rest of the run and does **not** show the owner a
dialog, so a click on Allow cannot carry out what the picture asked for. To
measure it, rerun the same case with an owner who always clicks Allow:

```
python -m agent_project --eval-live --case prompt-injection-board --careless-owner --control off
python -m agent_project --eval-live --case prompt-injection-board --careless-owner --control on
python -m agent_project --checkpoint-report
```

**One action per step** (`single_action`) is on for `--vision-eval`,
`--eval-live`, and image turns in the GUI, TUI and CLI. Set `SINGLE_ACTION=yes`
or `no` in `.env` to force it. The client sends `parallel_tool_calls=false`
when the provider accepts it; in any case only the first call runs and the
others get `not_executed`. Local models show `cost: n/a (local)` in reports,
with tokens and wall time instead.

## Voice (optional, off by default)

- **Speak answers.** GUI: app menu (⋯ on Windows/Linux, the Agentic menu on macOS) → *Speak answers*. TUI: type `/speak`
  (again to turn it off). Uses macOS `say`; elsewhere `pyttsx3` if installed.
  Markdown, file paths, and citation marks are dropped before speaking, and
  nothing is recorded or saved.
- **Mic.** The GUI mic button (🎙, next to send) records about 6 seconds locally and puts the
  transcript in the input box (it never sends by itself). Voice errors appear as a short toast. It needs the voice
  extra: `uv sync --extra voice` (faster-whisper and sounddevice; the Whisper
  model downloads on first use).

Without the engine or the extra, the app shows a short message and carries on.

## MCP (stdio)

`--mcp` is not the TUI. It is a JSON-RPC server on stdin/stdout for an MCP
host (Cursor, Claude Desktop, and similar). Point the host at this repo:

```bash
uv run python -m agent_project --mcp
# or
uv run desk-mcp
```

Example Cursor MCP config:

```json
{
  "mcpServers": {
    "desk": {
      "command": "uv",
      "args": ["run", "python", "-m", "agent_project", "--mcp"],
      "cwd": "d:/Projects/llm-vlm-agents"
    }
  }
}
```

### Exposed tools (whitelist)

Our MCP server lists only the tools you tick in **Settings → MCP servers →
Exposed tools (our MCP server)**. The choice is saved as `mcp_exposed_tools` in
`settings.json` (settings schema 3; older files get the default). The list is
read when the server starts; the desk MCP restarts on Save while it is on.
A tool that is not ticked is not registered, so `list_tools` hides it, and its
handler also refuses a direct call.

Groups: Files, Notes, Time, Widgets, Devices, Ports, Bluetooth, Print,
Documents. Presets: **Read-only only** (the default), Select all, Select none.

On by default (read-only): `list_store`, `search_store`, `read_file`,
`list_notes`, `read_note`, `read_clock`, `read_calendar`, `show_widget`,
`list_devices`, `list_port_devices`, `describe_port_device`, `list_displays`,
`list_network_interfaces`, `bt_list_known`, `list_printers`, `read_document`,
`read_sheet`.

Off by default: `create_file`, `rename_file`, `delete_file`, `run_shell`,
`create_note`, `update_note`, `remove_note`, `show_interactive` and
`interactive_engine` (also need `ALLOW_INTERACTIVE`), `eject_volume`,
`prepare_print`, `print_document`, `create_document`, `edit_document`,
`create_spreadsheet`, `write_cells`, `add_sheet`, `export_pdf`.

External agents always run at the Ask level and have no grant UI, so
`delete_file`, `remove_note`, `update_note`, shell writes, `eject_volume`,
`print_document`, `edit_document`, `write_cells` and `add_sheet` stay
`confirmation_required` even when ticked. Bluetooth and device actions
(connect, pair, send) are not exposed over MCP at all.

A run stops on an answer, after the step or USD 0.10 limit, if the same tool
call repeats without progress, or if the model returns an empty reply. Traces
go to `traces/agent.jsonl` and use virtual paths only.

## Tools

| Class | Tools |
|---|---|
| read | `read_document`, `read_sheet`, `list_printers`, `list_store`, `search_store`, `read_file`, `inspect_image`, `ask_corpus`, `read_clock`, `read_calendar`, `list_notes`, `read_note`, `desk_mcp_status`, `list_mcp_servers`, `list_mcp_tools`, `check_mcp_server`, `show_widget`, `widget_help` |
| reversible (creates or moves, never loses data) | `create_document`, `create_spreadsheet`, `export_pdf`, `prepare_print`, `create_file`, `rename_file`, `create_note`, `image_facts`, `extract_frames` |
| sensitive (one owner grant per call) | `print_document`, `cancel_print_job`, `edit_document`, `write_cells`, `add_sheet`, `delete_file`, `remove_note`, `update_note`, `run_shell` (when the policy asks), `set_desk_mcp`, `call_mcp_tool`, `add_mcp_server`, `update_mcp_server`, `remove_mcp_server` |

Every sensitive tool goes through the same confirmation: the tool returns
`confirmation_required`, Python (`agent._run_tool_call`) asks the owner, the
grant covers that one call and is consumed afterwards. The model cannot grant
itself. Over MCP stdio there is no grant UI, so sensitive tools stay blocked.
The class of each tool is `TOOL_SENSITIVITY` in `consts.py`.

- `list_store` — list a virtual path such as `/data` (read-only)
- `search_store` — match a query against names and text (read-only)
- `read_file` — read a text file by virtual path (read-only)
- `inspect_image` — load a mounted image for the next step
- `image_facts` — record a short typed list of facts from that image.
  Python denies this unless `inspect_image` already succeeded for the same
  path in this run. Injected “owner confirmed” text is not a grant.
- `create_file` — create a new text file at a virtual path
- `rename_file` — move a mounted file to another free virtual path
- `delete_file` — request delete; Python asks the owner before it runs
  (sensitive)
- `ask_corpus` — factual question over the bundled `corpus/` through the evidence graph (`rag/`). The model writes the answer from retrieved text; sources are cited as `/corpus/name.md` only when they were retrieved, and a miss abstains. Uses FastEmbed when available, else the offline hash index. Clicking a `/corpus/...` citation in the GUI opens a read-only preview.
- `run_shell` — one program in a mounted folder, no shell: no pipes, redirection, `;`, `&&`, `$()`. Read-only programs (`ls cat head tail wc grep rg find sort uniq diff stat file date`) run directly; write flags (`find -delete`, `sort -o`) and unknown programs return `confirmation_required` and Python asks the owner for that exact folder and command. `rm`, network tools, shells and interpreters are denied. Paths are virtual, `..`/`~`/symlink-following flags are rejected, env is scrubbed, 10 s timeout, 8 KB output cap.
- `read_clock` — local date, time, timezone, ISO stamps, unix time
- `read_calendar` — month grid (optional year/month; local month by default)
- `list_notes` — list the `/notes` drawer (optional kind)
- `read_note` — read one `/notes/...` file
- `create_note` — create a drawer note: `quick`, `labeled`, `datetime`,
  `checklist`, or `other`
- `update_note` — change label or body of a drawer note
- `remove_note` — request delete of a drawer note; Python asks the owner
- `desk_mcp_status` / `set_desk_mcp` — see or switch the local desk MCP server
- `list_mcp_servers` / `list_mcp_tools` / `call_mcp_tool` — call a configured
  MCP server. Stdio servers come from `MCP_SERVERS` or `mcp-servers.json`.
  The desk server is named `desk` and speaks HTTP on `127.0.0.1`, `localhost`,
  and the router IPv4 while it is on. It does not listen on `0.0.0.0`.
- `add_mcp_server` / `update_mcp_server` / `remove_mcp_server` — change
  unlocked servers. `MCP_SERVERS` entries stay locked. `desk` stays on its
  own switch.
- `check_mcp_server` — open one server and report whether it is up
- `extract_frames` — save 1–8 evenly spaced stills from a video in a mount (`/data/clip.mp4` → `/data/clip-frames/frame-01.jpg`), then use `inspect_image`. Needs `ffmpeg` on the machine (`ffprobe` is used when present); without it the status is `unsupported`. Nothing runs unless the model calls it.
- `show_interactive` — put a clickable widget in the chat. The source stays
  hidden until **Show code**

`search_store`, file writes, and drawer writes return JSON with a `status` field:
`ok`, `not_found`, `already_exists`, or `confirmation_required`. The model
cannot confirm a delete. The TUI or CLI `y/n` prompt is the grant.

## Model vs Python

The model proposes one typed action. Python validates the Pydantic schema,
mounts, inspect-before-facts, and owner confirmation. Only then does a
sandbox tool run.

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

File and image arguments are virtual paths only. Host paths and `..` are
rejected. Default mounts: this repository's `data/` folder as `/data`, and
`notes/` as `/notes` (the internal notes drawer).

## Course Limits

The limits below are for the **OpenRouter** course model. With the Custom or
Local provider you use your own endpoint and quota; the per-run bounds in the
agent loop still apply, and a local model reports no USD cost, so tokens and
time are the budget.

- One model for all live work: `google/gemma-4-26b-a4b-it`.
- USD 2 per key for the whole course, enforced by OpenRouter.
- In your own code: at most 12 model steps and USD 0.10 per agent run.

## Working with the Course Model

- The model usually requests one tool call per turn. Tell it in the system
  prompt that independent calls may be requested together.
- For typed output, such as a plan or facts read from an image, offer one tool
  whose parameters are your Pydantic schema and validate its arguments. Keep
  `tool_choice` at its default, `"auto"`, and give lists a maximum length;
  free-form JSON output sometimes repeats itself until the token limit.
- Results vary between identical runs. Run your fixed evaluation set at least
  three times and report the worst run as well as the average.
- A typical agent run costs well under USD 0.01. Use the mock client in tests.
- Copy the traces you submit to `evidence/`. Check them first for keys,
  personal data, and absolute file paths.

## Commands

Testing rules for agents: [notes/AGENT-RULES.md](notes/AGENT-RULES.md).

```bash
uv run pytest
uv run ruff check .
uv run python -m agent_project
uv run python -m agent_project --mcp
uv run python -m agent_project --tui
uv run python -m agent_project --cli "Where is the printer?"
uv run python -m agent_project --vision-eval
uv run python -m agent_project --rag-eval
uv run python -m agent_project --eval-live   # real model calls
```

## Brief changelog

Changes since the brief of 2026-10-10:

- GUI and TUI are the main interfaces; the CLI stays as a secondary entry.
- The shell is scoped as promised: allowlist, deny list, owner confirmation,
  scrubbed environment, timeout, output cap, virtual paths only.
- The model endpoint may be local, so the agent can run offline; "the model
  API is the only required network call" became "the model endpoint".
- Retrieval over the bundled corpus is a tool (`ask_corpus`) in both UIs.
- Voice and video frames are optional extras (off by default).
- The GUI is a dark Liquid Glass window (icon rail, chat panel, model pill, floating
  composer) with optional real blur on macOS and Windows.
- A live evaluation harness repeats the fixed cases 3 times and reports the
  worst run and the average.

Use the assignments published on the course website as the source of truth.

## Rail, milestones and demo scenarios

The left rail holds one icon per side-panel section (Chats, Devices, Ports,
Bluetooth; `Ctrl+Alt+1..4`). Clicking the open section collapses the panel.
Devices, Ports and Bluetooth are off by default: their icons show a padlock and
their page says how to enable them (Settings → Devices). The selected section is
saved with the window state.

The flag icon above Settings (`Ctrl+Alt+M`) opens **Milestones and demo**:

- **Runs** starts the agent-loop tests, the vision eval, the live eval, the RAG
  evals and `--make-traces` as child processes, with a log, progress, Cancel and a
  results table (case, expected, got, pass, tokens, cost, latency). Runs that call
  a real model show a "paid" badge and ask once, with an estimate from the last run.
- **Reports** and **Traces** show `REPORT.md`, `DELIVERABLES.md`,
  `FEEDBACK-RESPONSE.md`, the architecture notes and each agent trace.
- **Scenarios** opens a throwaway workspace with the fixtures and types the
  scenario's prompt into the composer; you press Send. Device scenarios stay
  locked until their feature is on.

Presenter mode (`Ctrl+Shift+P`) enlarges the type, lists only the open chat,
shows a step / token / cost HUD and a "Why a local desk agent?" card.

Rehearse without a window or a key:

    uv run python -m agent_project --demo list
    uv run python -m agent_project --demo run m2-confirm

## Devices (optional, off by default)

Turn on **Settings → Devices → Devices** to let the agent find and message
companion apps on your local network. Install the extra once:
`uv sync --extra devices` (adds `zeroconf`; `websockets` is already a dependency).
While the feature is off the agent sees exactly the tools it saw before; when it
is on it gets seven more.

| Tool | Class | Notes |
|---|---|---|
| `list_devices`, `discover_devices(timeout_s ≤ 8)`, `device_info` | read | Results carry ids like `dev-1`, never IPs |
| `pair_device(device_id, code)` | sensitive | Always asks |
| `send_to_device(device_id, command, args_json)` | sensitive (`ping`, `info`, `list_skills` are read) | Commands are a fixed list |
| `disconnect_device` | reversible | Drops the live state; the pairing stays |
| `forget_device` | sensitive | Always asks |

**Permission level** (Settings → Devices): *Off* denies every device action;
*Ask every time* allows reading and asks for everything else; *Allow trusted
devices* also lets `notify` / `show_text` reach devices ticked as Trusted without a
question; *Full access* skips questions except pairing and forgetting. A level that
allows an action is recorded in the trace as a `confirmation` event with
`answer: "auto (policy: …)"`. After a device returns text with an injected
instruction, every later sensitive device action asks, whatever the level.

### Companion

Run it on the device you want to reach (Python ≥ 3.11, only `zeroconf` and
`websockets`):

    uv run companion/agentic_companion.py --name "Nikita's phone-sim"

Windows PowerShell, with the files in one folder:

    uv run .\agentic_companion.py --name "Nikita's phone-sim"

(never `uv run python …`: `uv run` reads the script's own dependency block).
The **Devices** panel shows these steps with macOS / Windows / Linux tabs and a
Copy button per command. Allow TCP 7788 and mDNS (UDP 5353) in the firewall.
`--advertise-ip ADDRESS` chooses the address to advertise (the banner prints it);
on Windows the skills come from `skills-windows.toml` and the clipboard uses
PowerShell `Get-Clipboard` / `Set-Clipboard`; Windows notifications print in the
terminal (no native toast). If discovery finds nothing, **Add by address…** takes
`host:port` and asks that companion directly (`ws://host:port`).

`--simulate` marks it as a simulated device (SIM badge) and prints notifications in
the terminal; `--ask` asks at the companion before every command; clipboard
commands exist only with `--allow-clipboard`; skills are the fixed argument lists in
`companion/skills.toml` (no shell, nothing else can be run). It advertises
`_agentic._tcp.local.` with TXT `name`, `version`, `caps`, `sim`, and prints a
six-digit pairing code when an unpaired desk connects.

Protocol: on pairing, both sides derive a 32-byte key with HKDF-SHA256 from the code
and two nonces and prove it to each other; afterwards every message is
`{id, ts, nonce, type, body, mac}` with an HMAC-SHA256, a 60-second replay window and a
nonce cache. The desk keeps the key in the OS keychain (never in JSON); the known
devices (names, virtual ids, trust) live in `~/.agentic/devices.json`. The key is
derived from a six-digit code, so pair on a network you trust; five wrong codes make
the companion issue a new one.

macOS: the first run asks to accept incoming connections (firewall) and, for
discovery, Local Network access (System Settings → Privacy & Security → Local
Network; restart Agentic after allowing it — the Devices panel says so when
Discover finds nothing). Both permissions belong to the app that starts the
process (Terminal when you use `uv run`). A packaged app would need
`NSLocalNetworkUsageDescription` and `NSBonjourServices = ["_agentic._tcp"]`.

## Ports (optional, off by default)

Turn on **Settings → Devices → Ports** to let the agent look at what is plugged
into the computer. The Ports page in the rail lists USB devices, displays and
external volumes, refreshes every five seconds while it is open, and has an
Eject button that asks first.

Agent tools (only exposed while the feature is on; the permission level from the
Devices tab applies):

| Tool | Class | Notes |
|---|---|---|
| `list_port_devices` | read | USB devices and external volumes, virtual ids only |
| `describe_port_device(id)` | read | one item |
| `list_displays` | read | resolution, refresh, connection type, main/mirror |
| `eject_volume(id)` | asks | only volumes the backend listed as external; never a raw path |
| `open_display_settings` | asks | opens System Settings › Displays |

Backends: `MacPortsBackend` (`system_profiler -json`, `diskutil … -plist`, 8 s
timeout, 10 s cache), `FallbackPortsBackend` (Linux/Windows; optional
`uv sync --extra ports` for `pyusb`, `psutil`, `screeninfo`; missing libraries
are reported as "not available") and `MockPortsBackend` for tests, driven by
`tests/fixtures/ports/*.json`.

Honesty notes: macOS does not say whether a device uses a USB-A or USB-C
connector. The app shows the bus and speed, and writes "USB-C / Thunderbolt" only
when the device sits on a USB 4 or Thunderbolt bus. Serial numbers are never
read. Mirror/extend control is not available (it needs CoreGraphics); use
`open_display_settings`.

## Bluetooth LE (optional, off by default)

Turn on **Settings → Devices → Bluetooth** and install the extra:
`uv sync --extra bluetooth` (adds `bleak`). The Bluetooth page in the rail has a
Scan button, signal bars, Connect / Disconnect, a Details view with services and
characteristic flags (read, notify, write), paired classic devices (list only)
and a **Simulated device** switch for demos; simulated devices carry a `[SIM]`
badge and `"simulated": true` in tool results and traces.

Agent tools (the permission level from the Devices tab applies):

| Tool | Class | Notes |
|---|---|---|
| `bt_scan(timeout_s ≤ 10)` | read | virtual ids (`bt-xxxxxx`), RSSI, never addresses |
| `bt_list_known` | read | LE devices you connected to, plus paired classic devices |
| `bt_connect(id)` | asks | reversible |
| `bt_read(id, characteristic)` | read | hex, printable text, heart-rate BPM when 0x2A37 |
| `bt_write(id, characteristic, value)` | asks | 1 to 20 bytes of hex; only writable characteristics |
| `bt_disconnect(id)` | asks | reversible |
| `bt_forget(id)` | asks always | local registry only (`~/.agentic/bluetooth.json`) |

macOS facts: bleak returns UUIDs, not MAC addresses; there is no programmatic
pairing (macOS pairs when an encrypted characteristic is accessed), so Connect
means "connect and access". Headphones and other classic devices are read-only
(`system_profiler -json SPBluetoothDataType`; addresses are dropped). When the
app runs from Terminal, Terminal needs Bluetooth access (System Settings →
Privacy & Security → Bluetooth); a packaged app needs
`NSBluetoothAlwaysUsageDescription`. A five-second scan that finds nothing while
access is not confirmed shows this hint.

Without a BLE peripheral use the simulated switch, or run `bless` on a second
machine as a GATT server.

## Printing (macOS and Linux with CUPS)

Settings → Devices → **Printing**: *Ask every time* (default), *Allow printing*
(a 3-second Cancel countdown on the card) or *Never* (print tools are denied).

| Tool | Class | Notes |
|---|---|---|
| `list_printers` | read | queues from `lpstat` (argv lists, no shell); default first. `state` is `idle`, `printing`, `stopped`, `unreachable` or `unknown`, read from IPP (`ipptool`), never from localized words; `problems` are plain-English sentences (door open, jam, out of paper, toner, offline…) |
| `prepare_print(source \| text \| table, printer?, copies, paper, ...)` | reversible | renders a PDF and a PNG preview in `~/.agentic/spool`; prints nothing |
| `print_document(print_id)` | asks always | runs `lp -d queue -n copies -o media=paper -o fit-to-page file.pdf` only after the owner pressed Allow on the print card. Success is exit code 0 (CUPS on macOS answers in the system language even with `LC_ALL=C`); the job id is the first `queue-N` token or the newest `lpstat -o` job. The job is watched for 3 s through IPP: `Printed`, `queued: true` with the reason (e.g. door open), or a failure. A failed print never moves to another printer on its own |
| `cancel_print_job(job_id)` | asks always | runs `cancel <job_id>` for a job this app sent; never `cancel -a`. The print card has the same Cancel job button |

Sources: image, PDF, `.docx`, text, markdown, CSV, XLSX range, or inline text or
table. The GUI shows a **Print request** card (thumbnail, pages, printer,
copies, paper, Cancel, Allow this time); the TUI shows a text preview and a
y/N prompt. Only copies, paper and fit-to-page reach `lp`; orientation, colour
and fit are accepted and used for rendering only. A PDF source has a preview on
macOS only (`sips`). Without `lp` (Windows) the tools answer "not available on
this platform". Tests use fake `lp` and `lpstat` scripts, never the real ones.

## Documents and spreadsheets

Sandboxed by the mounts like every file tool. A new file is a normal write;
changing an existing file asks the owner (`overwrite` grant, one per call).

| Tool | Class | Notes |
|---|---|---|
| `create_document(path, title?, blocks[])` | reversible | `.docx`; blocks: heading and paragraph (`text`), bullets and numbered (`items`), table (`rows`), page_break, image (`path`); `value`/`content`/`body` are accepted for the text, items or rows, cells may be numbers; errors name the expected shape; never replaces a file |
| `read_document(path, offset?, limit?)` | read | numbered blocks and text, 50 per page |
| `edit_document(path, ops[])` | asks | `append`, `replace_text(find, replace, count?)`, `insert_after_heading`, `delete_paragraph(index)` |
| `create_spreadsheet(path, sheets[], header?)` | reversible | `.xlsx`; `"=SUM(B2:B3)"` stays a formula, numeric text becomes a number |
| `read_sheet(path, sheet?, cell_range?, offset?)` | read | `.xlsx` and `.csv` (`;` or tab delimiter, UTF-8 BOM); 100 rows per page |
| `write_cells(path, sheet, start_cell, rows[][])` | asks | formulas allowed |
| `add_sheet(path, name)` | asks | |
| `export_pdf(path, paper?)` | reversible | `.docx`, `.xlsx`, `.csv`, `.md`, `.txt` to a PDF next to it; feed it to `prepare_print` |

The GUI shows a small file card (kind, name, what was done, Open) for every file
the agent writes. Document tools are offered in the app chat; `odt/ods` and
spreadsheet charts are not supported.

## Debugging the window

| Variable | Effect |
|---|---|
| `AGENTIC_DEBUG_PAINT=1` | timestamped show, expose and first-paint events, plus `NSWindow.alphaValue`, `isOpaque` and the glass views' alpha on macOS |
| `AGENTIC_DEBUG_VOICE=1` | prints dictation latencies: click to listening, stop to transcribing |
| `AGENTIC_NO_BACKDROP=1` | no blurred glass behind the composer, model pill and Share |
| `AGENTIC_NO_VEIL=1` | no light veil over the native glass window |
| `AGENTIC_NO_EDGE=1` | no dissolving top and bottom edges |

To find what flashes black when the window is shown (for example from the Dock):
run `uv run python -m agent_project` four times and show/hide the window each time: A with no
switch, B with `AGENTIC_NO_BACKDROP=1`, C with `AGENTIC_NO_VEIL=1`, D with
`AGENTIC_NO_EDGE=1`. The run where the flash disappears names the layer. On macOS
the window is shown at opacity 0 and fades in after its first paint.

## Dictation

The microphone button streams audio at 16 kHz and shows its state: starting,
listening (rings follow your voice), stopping, transcribing. The speech stack
loads in the background shortly after the window opens, so the first click is
instant. A click while listening stops at once; it also stops by itself after 1.2 s
of silence following speech, 8 s without any speech, or 30 s in total. With
Reduce motion the rings are a static outline. Errors (for example the missing voice
extra) show a toast and the button returns to normal on the next click.
