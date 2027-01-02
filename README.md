# Agent Bus Community

Run a team of local tools and coding agents against a trusted project. Give agents priorities, hand finished work to a reviewer and follow the output of each process. The dashboard and built-in inspections use Python 3.11+ and the standard library.

[First run](#first-run) · [Arrange your crew](#arrange-your-crew) · [Skills and loops](#import-a-skill-or-reuse-a-loop) · [Launcher recipes](docs/recipes.md) · [Local data](SECURITY.md) · [Contributing](CONTRIBUTING.md)

![Deploy screen with inventory, syntax checks and text search](images/deploy.png)

## First run

[Download the ZIP](https://github.com/Code2Exile/agent-bus-community/archive/refs/heads/main.zip) and extract it, or clone this repository. Open a terminal in its root and run

```sh
python app.py --project . --discover --open
```

On Windows you can use `py -3.13` in place of `python` if that version is installed. On macOS or Linux try `python3`. Without `--open`, visit the URL printed in your terminal. The dashboard tries port 8765 and picks a free loopback port if it is busy. Use `--port 0` to always pick a free port or `--port 8765` to require that exact port. Stop the server with Ctrl+C after runs finish.

1. Choose **Preview**. Three **READY** rows mean the commands were found. Nothing has run. Open **Run details** to inspect commands in **Configure**, then **Return to fleet**.
2. Select **Run fleet**. Scout inventories the project, Builder checks Python and JSON syntax, and Reviewer locates lines containing TODO. These three commands run locally without accounts or AI calls.
3. Click **Skills & loops** on a card to edit its instructions. **Configure → Advanced** keeps the full roster, parallelism, timeouts and custom profile builder. **Save to project** persists the draft. Unsaved edits are lost on reload.
4. Open **Runs** for per-agent output, attempts, elapsed time and exit status. **Tasks** dispatches queued assignments. **Deploy** runs the missions on the cards. **Resources** shows session totals and lets you stop the server when idle.

Use `--choose` for a native folder picker on computers with Tk. Each launch serves exactly one project. Add `.agent-bus/` and `*.local.json` to that project's ignore rules before starting. The server keeps running after you close the tab.

### Choose the right profile

| Profile | What to enter in the task field |
| --- | --- |
| `local-map` | A project-relative filename pattern such as `*` or `web/*` |
| `local-check` | A pattern such as `*.py` or `*` for Python and JSON syntax. No project code is executed. |
| `local-find` | A literal phrase. The search ignores case and reports matching paths and line numbers. |
| `codex` or `claude` | A natural-language mission for the corresponding installed CLI |
| Custom profile | The input expected by your configured executable |

Local inspections skip hidden entries, linked directories, common generated folders and `*.local.json`. They stop after 10,000 files. Content checks limit reads to 1 MB per file and 64 MB in total. Check the reported coverage and skipped counts. An empty match says nothing about files outside the pattern. Older decks can still use the legacy `demo` counter.

**Teams** saves named crews for this project. Loading one replaces the unsaved deck. Use **Save to project** to make it the startup deck. **Project inspectors** restores the local tools.

With `--discover`, **Teams → AI code review** prepares three sequential missions using detected Codex or Claude Code binaries. Inspect each command. Discovery checks the executable path only. Authentication, CLI flags and billing depend on the installed client. The presets request a read-only sandbox for Codex and Read, Grep and Glob tools for Claude. Providers may receive project data and charge for each attempt. Park agents to try one mission first.

To offer an editing profile, add `--allow-edits` alongside `--discover` and explicitly select **codex-edit**. It requests Codex workspace-write access. Start from a clean working tree, run one writer at a time and inspect the diff. The review preset never selects this profile.

Open [the introduction](docs/index.html) and [the interactive profile builder](docs/guide.html) from the downloaded folder in a browser. GitHub displays HTML as source. Both pages work offline. The builder includes FAQs and exports a profile without running it.

## Token Limits and Windows alerts

Open **Limits** to see provider windows and recent alerts. To connect a local quota monitor, start Community with a status export. Replace the example path with your monitor's file.

```sh
python app.py --project . --discover --limits "/path/to/status.json" --notify --open
```

The server reads the export every 30 seconds. **Read file** rereads it immediately. Data older than ten minutes is marked out of date. The optional **Update source** button calls a trusted reader configured at launch. A profile matching a provider ID or unique alias gets a warning at preview time. You remain in control of which profile runs.

On Windows, choose which events to receive, adjust the warning threshold and press **Save alerts**. **Test Windows** sends one silent test notification. The dashboard keeps the last 50 alerts for this session on every platform. See [export format and notification settings](docs/limits.md).

![Fictional provider windows, warning level and session alerts](images/limits.png)

## Import a skill or reuse a loop

1. Open **Skills & loops** on a robot. Choose **Import skill** and select a UTF-8 SKILL.md, Markdown or text file. Try [this example](examples/SKILL.md).
2. Review the instructions. **Save to library** adds a reusable copy for the current project. **Apply to agent** replaces only the selected instructions and cadence. Importing text never installs dependencies, executes scripts or loads referenced files.
3. Choose 1–20 total runs and an interval. **Save loop** stores a named prompt and schedule for any card. Open **Library** to reuse it. **Save to project** separately saves the whole deck.
4. Preview the commands and total run count. Keep the server running. Each successful agent repeats after the batch finishes and its interval elapses. Failures stop repeats for that agent. **Stop repeats** lets the active batch finish. **Cancel run** also requests termination of active commands. Reload the tab to reconnect. Restarting the server ends scheduling. A new preview or fleet save in another tab invalidates an unused ticket.

One run is the default. Choose a profile that understands the imported text. Only import trusted instructions. The library stores up to 8000 characters per prompt in plain text in the target project's `.agent-bus/library.json`. The loader discards a leading YAML header and reads its simple name field. Keep secrets out of instructions. A skill requiring external scripts or an agent-specific runtime needs separate setup.

![Quick setup for an agent](images/quick.png)

## Arrange your crew

Choose **Add to crew** to fill a slot. Set a unique call sign, a profile, a mission, a portrait and a frame finish. New robots start with local inventory. Choose **Skills & loops** outside Arrange mode to give them a routine.

![Adding a robot with a gold frame](images/member.png)

**Arrange** reveals a vacant slot, a grip and movement buttons. Drag a grip to another card or select an arrow to move one position. Use **Customize** to update or remove a robot. **Compact** fits more cards on screen. **Save to project** stores the order, view, colors and assignments. **Done** closes the controls without writing to disk.

![Reordering the compact crew](images/crew.png)

A crew holds up to 16 agents with eight reusable portraits. At most eight jobs can run at once. Order is independent of task dependencies. Finish dependent work before launching the next group. Older versions accept only eight agents, so back up a larger draft before downgrading.

## Choose your robot

Use **On board** to park a robot for this preview. **Show full crew** restores everyone. Parked robots stay out while you edit instructions or fix validation errors. The selection lasts for one successful preview and is never saved.

Click any portrait to open the eight-robot hangar. Pick a character, select **Use portrait**, then **Save to project** in Configure. The portrait framing changes between draft, preview and results. Read the status label for the actual outcome. Choosing a robot never changes the executable or its permissions.

![The robot selector with eight available portraits](images/hangar.png)

[Try a local profile that writes a real file](docs/walkthrough.md) and recover from a missing input without repeating successful work.

## Connect a CLI

Start with a trusted, non-interactive executable and a disposable project. A profile is a JSON array of arguments. Use one standalone `{task}` after the executable. This fictional example illustrates the file format for `profiles.local.json`.

```json
{
  "reviewer": ["example-agent", "review", "--task", "{task}"]
}
```

```sh
python app.py --project . --profiles profiles.local.json --open
```

Choose the profile under **Configure**. Use one agent for the first run. Verify the executable, provider permissions and costs yourself. **Ready** does not check login, billing or the meaning of CLI flags. Windows requires a native .exe or .com program. Use a trusted absolute path to avoid relying on PATH. The preview abbreviates the executable to its filename.

| Situation | What to do |
| --- | --- |
| Missing command | Install or locate the intended CLI and restart with the corrected profile. Available agents can still run. |
| Partial failure | Inspect output and files. **Preview failed agents** excludes successful jobs. **Preview full fleet** includes them again. |
| Timeout | Check for remaining child tools, especially on Windows. Inspect partial edits before retrying. |
| Two agents edit the same file | Use separate checkouts or run one at a time. Parallel jobs share the project directory. |
| Another tab previewed a batch | Preview again. The server accepts only the latest ticket, once per batch. |
| No provider data | Session totals count command outcomes. There is no account discovery or quota polling. |

## Pass work between agents

In **Tasks**, choose an agent, add a priority and optionally a predecessor and a reviewer. Each task uses its own text and runs once. The agent's profile comes from the current deck. You can also claim work manually, record its result, release unfinished work or reassign a queued task.

**Preview next jobs** selects the first unblocked task per agent in the current view, ordered by priority then ID. Inspect the commands and confirm once. If a selected task changed, the whole reservation fails before any worker starts. Failed jobs return to the queue. Completed jobs keep their results.

When a reviewer is assigned, dependent jobs wait for **Approve**. **Return for changes** needs a reason and reopens the original task. A reviewer can record a decision directly or run a review profile first. A successful command alone cannot approve work.

![A task with a reviewer and a dependent job waiting in the queue](images/queue.png)

Run from the target project, adjusting the path to `bus.py` when needed. Use the ID returned by **claim** in place of 1.

```sh
python bus.py send Scout "Check the installation guide"
python bus.py claim Scout
python bus.py done Scout 1 "Checked the offline steps"
python bus.py list
```

To hand back unfinished work, use `python bus.py release Scout 1` instead of marking it done. Names are case-sensitive cooperative labels. Refresh **Tasks** to see changes. A queued task never starts a process by itself.

Use `--priority high`, `--after ID` and `--reviewer NAME` with `send`. Inspect pending reviews with `python bus.py list --details`. For a review assigned to Peer, use `python bus.py pass Peer REVIEW_ID` or `python bus.py fail Peer REVIEW_ID "Missing test evidence"`. Read the audit trail with `python bus.py events ID`.

The server records each monitored run in `.agent-bus/runs/`. **Runs** lists the 30 most recent files. If the server exits unexpectedly, inspect the files and running processes before choosing **Recover claim**. Recovery releases a stranded claim without starting anything. Review the [storage and trust boundaries](SECURITY.md).

## What ships

| Component | Purpose |
| --- | --- |
| [app.py](app.py) and [web](web/) | Local dashboard bound to 127.0.0.1 for one project |
| [fleet.py](fleet.py) | Validation, a bounded worker pool and per-agent outcomes |
| [bus.py](bus.py) | Project-local SQLite queue with atomic claims |
| [jobs.py](jobs.py) | Background execution, cancellation, process output and project history |
| [project_tools.py](project_tools.py) | Local inspections for the default team |
| [profiles.py](profiles.py) and [teams.py](teams.py) | Native CLI discovery and named crews |
| [quotas.py](quotas.py) and [notifications.py](notifications.py) | Local quota import, preview warnings and desktop alerts |

This standalone edition starts with a new queue. It does not import historical ledgers, synchronize machines or manage provider credentials. See [security and storage](SECURITY.md) before launching real tools.

<details><summary>See the narrow layout</summary>

<img src="images/mobile.png" width="300" alt="Deploy at 390 CSS pixels with tasks stacked below names">

</details>

## Development

Run `python -m unittest -v` from the repository root. Tests use temporary directories and local processes. Run `python checks/dispatch.py` with Python Playwright and Chromium for the queue, live output, review and restart workflow.

With Python Playwright and its Chromium browser installed, run `python checks/dashboard.py` for an optional end-to-end check. It starts the same `app.py` as the first run, saves a skill, restarts the server and checks crew selection at 320 px. It then retries a failed local job and verifies the report in a temporary project. Run `python checks/team_flow.py` for team storage, priority, mixed outcomes and shutdown. The dashboard itself requires no browser automation packages.

Run `python checks/soak.py --rounds 3` to contend for the same work from two independent dashboard processes. It checks single execution, review, dependencies and history across restarts without a browser or external account. Run `python checks/recovery.py` to interrupt disposable servers during an active claim and a scheduled wait. Use `python checks/limits_flow.py` with Chromium for quota alerts and manual updates against a temporary export.

[MIT license](LICENSE) · The bundled Saira Condensed typeface has its own [SIL Open Font License](art/OFL.txt).
