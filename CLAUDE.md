# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Agent Bus Community

The dashboard launches a small team against one trusted project. Start with README.md and SECURITY.md. The demo counts entries locally. Custom profiles run programs with the server account's access. Keep the listener on loopback and test against a temporary project.

## Design decisions to preserve

The robot deck in images/deploy.png is the reference for the launcher. Keep crew selection, preview and launch usable without writing commands. Put command details in Configure. Preserve both the quick skill and loop editor and the advanced profile builder. Use fictional project data for screenshots. Changes to these surfaces need visual review before release.

## Change map

| Change | Follow the data | Check |
| --- | --- | --- |
| Choosing a crew | web/crew.js edits the order, portrait and frame finish. web/app.js builds a temporary selection. app.py issues a single-use ticket and fleet.py checks the plan. | Park everyone, restore one robot, preview, inspect details and run. Check the other robots never start. Retry only failures. |
| Saving a routine | web/loops.js reads instructions as text. loops.py validates library entries and advances Batch. app.py owns the live ticket. | Save, restart, reapply, then stop during the wait. Review test_loops.py and test_app.py. |
| Profiles | docs/profile.js drives the builder in web/index.html and docs/guide.html. Follow profile checks into fleet.py. | Check exported arguments against README.md and test_fleet.py. Never run a real provider during a demo. |
| Art and motion | art holds local portraits. web/style.css assigns them. web/deck.css sets pose crops and perspective. web/loops.js handles pointer movement. app.py limits static paths. | Check draft, preview and result poses at narrow and wide sizes, keyboard focus and reduced motion. Update images and docs/index.html when screenshots change. |
| Handoffs | bus.py owns the project queue. app.py reads it for the Tasks view in web/app.js. | Run test_bus.py. A queued task should never launch a process. |

## Validation and state

Run from the repository root with Python 3.11 or later. No frontend build is required.

- `python -m unittest -q` passed 19 tests on 2026-12-28.
- `python -m unittest -q test_loops` passed three tests on 2026-12-28.
- `python app.py --help` lists the local startup options.

Tested on Windows with Chromium. Other browser engines and operating systems still need verification. Wait for the import dialog before checking its fields because file reading is asynchronous. Scope success counts to the crew so hidden capacity gauges cannot affect the result.

The target project's .agent-bus directory contains private runtime state. Keep it out of version control along with local profiles. Only share synthetic examples. Confirm release approval before changing visibility or deploying.
