# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Agent Bus Community

The dashboard launches a small team against one trusted project. Start with README.md and SECURITY.md. The default crew inventories files, checks Python and JSON syntax and searches for literal text. Older decks can still use the demo counter. Custom profiles run programs with the server account's access. Keep the listener on loopback and test against a temporary project.

## Design decisions to preserve

The robot deck in images/deploy.png is the reference for the launcher. Keep crew selection, preview and launch usable without writing commands. Put command details in Configure. Preserve both the quick skill and loop editor and the advanced profile builder. Use fictional project data for screenshots. Changes to these surfaces need visual review before release.

## Change map

| Change | Follow the data | Check |
| --- | --- | --- |
| Choosing a crew | web/crew.js edits the order, portrait and frame finish. web/app.js builds a temporary selection. app.py issues a single-use ticket and fleet.py checks the plan. | Park everyone, restore one robot, preview, inspect details and run. Check the other robots never start. Retry only failures. |
| Saving a routine | web/loops.js reads instructions as text. loops.py validates library entries and advances Batch. app.py owns the live ticket. jobs.py schedules repeats and writes receipts. | Save, restart, reapply, then stop during the wait. Review test_loops.py and test_app.py. Reload during a run in checks/dashboard.py. |
| Profiles | docs/profile.js drives the builder in web/index.html and docs/guide.html. Follow profile checks into fleet.py. Keep reserved names in sync with profiles.py, the defaults in app.py, web/crew.js and labels in web/app.js. Inspectors run through project_tools.py. | Check exported arguments against README.md, test_tools.py and test_fleet.py. Never run a real provider during a demo. |
| Teams | teams.py stores project crews and builds a review team from detected profiles. app.py serves it to web/operations.js. | Exercise save and reload in checks/team_flow.py. Keep editing opt-in via `--allow-edits` alongside `--discover`. |
| Art and motion | art holds local portraits. web/style.css assigns them. web/deck.css sets pose crops and perspective. web/loops.js handles pointer movement. app.py limits static paths. | Check draft, preview and result poses at narrow and wide sizes, keyboard focus and reduced motion. Update images and docs/index.html when screenshots change. |
| Handoffs | bus.py owns the project queue. web/operations.js requests a plan from app.py. jobs.py acquires the project lock and calls bus.reserve_batch before execution. | Review test_bus.py and checks/dispatch.py. Enqueueing alone must never start work. Check review gates, stale tickets and retries of failed tasks. |
| Quotas and alerts | quotas.py parses local exports. notifications.py tracks transitions and handles Windows delivery. app.py configures the reader. Keep web/limits.js, web/index.html and docs/limits.md aligned. | Use test_notifications.py and checks/limits_flow.py with synthetic data. Check missing and stale readings, duplicate suppression and manual refresh. |

## Validation and state

Run from the repository root with Python 3.11 or later. No frontend build is required.

- `python -m unittest -q` passed 45 tests on 2027-01-02.
- `python -m unittest -q test_loops` passed three tests on 2027-01-02.
- `python app.py --help` lists the local startup options.
- `python checks/soak.py` checks two competing servers, one writer and a review that releases dependent work.
- `python checks/recovery.py` interrupts disposable servers and verifies manual recovery. A Windows child can survive its parent. Inspect its output before releasing a claim.

Browser checks use Playwright. The dashboard, dispatch, team and limits scenarios passed on Windows with Chromium, Firefox and WebKit on 2027-01-02. Other operating systems and live provider runs still need verification. Wait for the import dialog before checking its fields because file reading is asynchronous. Scope success counts to the crew so hidden capacity gauges cannot affect the result.

Closing the browser leaves the scheduler and alerts running. Stopping the server ends scheduling. Test an occupied default port and an explicit port separately. Only the default may fall back to another port. Keep quota exports and trusted refresh scripts outside the checkout. Windows can accept an alert while hiding the banner.

The target project's .agent-bus directory contains private runtime state. Keep it out of version control along with local profiles. Only share synthetic examples. Confirm release approval before changing visibility or deploying.
