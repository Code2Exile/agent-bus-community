# Agent Bus Community

Configure a small fleet of command-line agents, inspect each command and retry only the jobs that failed. Runs on your computer with Python 3.11+ and the standard library.

[First run](#first-run) · [Launcher recipes](docs/recipes.md) · [Local data](SECURITY.md) · [Contributing](CONTRIBUTING.md)

![Deploy screen showing three offline demo agents and the preview action](images/deploy.png)

## First run

Download or clone this repository. Open a terminal in its root and run

```sh
python app.py --project . --open
```

On Windows you can use `py -3.13` in place of `python` if that version is installed. On macOS or Linux try `python3`. Without `--open`, visit [the local dashboard](http://127.0.0.1:8765). Stop the server with Ctrl+C after runs finish.

1. Choose **Preview**. Three **READY** rows mean the commands were found. Nothing has run.
2. Select **Run fleet**. Each demo process counts visible files, folders and test or documentation entries at the project root. It does not interpret the prompt or contact an AI service.
3. Open **Configure** to edit tasks, parallelism and timeouts. **Save to project** persists the draft. Unsaved edits are lost on reload.
4. Check **Resources** for session totals. The **Tasks** queue is separate from fleet runs.

Open [the introduction](docs/index.html) and [the interactive profile builder](docs/guide.html) from the downloaded folder in a browser. GitHub displays HTML as source. Both pages work offline. The builder includes six FAQs and exports a profile without running it.

## Choose your robot

Click any portrait to open the eight-robot hangar. Pick a character, select **Use portrait**, then **Save to project** in Configure. The three poses mark draft, preview and results. Read the status label for the actual outcome. Choosing a robot never changes the executable or its permissions.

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
| Another tab previewed a batch | Preview again. The server accepts only the latest ticket, once. |
| No provider data | Session totals count command outcomes. There is no account discovery or quota polling. |

## Pass work between agents

Run from the target project, adjusting the path to `bus.py` when needed. Use the ID returned by **claim** in place of 1.

```sh
python bus.py send Scout "Check the installation guide"
python bus.py claim Scout
python bus.py done Scout 1 "Checked the offline steps"
python bus.py list
```

To hand back unfinished work, use `python bus.py release Scout 1` instead of marking it done. Names are case-sensitive cooperative labels. Refresh **Tasks** to see changes. A queued task never starts a process by itself.

## What ships

| Component | Purpose |
| --- | --- |
| [app.py](app.py) and [web](web/) | Local dashboard bound to 127.0.0.1 for one project |
| [fleet.py](fleet.py) | Validation, a bounded worker pool and per-agent outcomes |
| [bus.py](bus.py) | Project-local SQLite queue with atomic claims |
| [worker.py](worker.py) | Offline fixture for checking setup |

This standalone edition starts with a new queue. It does not import historical ledgers, synchronize machines or manage provider credentials. See [security and storage](SECURITY.md) before launching real tools.

<details><summary>See the narrow layout</summary>

<img src="images/mobile.png" width="300" alt="Deploy at 390 CSS pixels with tasks stacked below names">

</details>

## Development

Run `python -m unittest -v` from the repository root. Tests use temporary directories and local processes. Verified on Windows with Python 3.13 and Chromium. Other platforms and versions need community testing.

[MIT license](LICENSE) · The bundled Saira Condensed typeface has its own [SIL Open Font License](art/OFL.txt).
