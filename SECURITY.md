# Local trust and storage

Use the launcher on a trusted machine, in a trusted directory. Inspect an unfamiliar project before opening it. Saved drafts, symlinks, CLI configuration and local executable lookup can affect what runs.

- The server binds to 127.0.0.1. Keep it off public interfaces, tunnels and reverse proxies. Anyone with local access may be able to operate it. Request checks do not isolate local users.
- Profiles execute directly with the server environment and filesystem permissions. Use a least-privileged account, remove unnecessary credentials from its environment and avoid shell interpreters or evaluation flags. A CLI may treat task text as options or instructions. Check its documented argument handling.
- Command arguments can be visible in process listings. The page shows command arguments and up to the last 4096 bytes of combined output per process. Monitored runs persist those details in .agent-bus/runs/. History files remain on disk even when they fall outside the 30 most recent runs. Never put secrets in prompts, profiles, screenshots or bug reports.
- A real CLI may transmit files or charge an account. Test with the built-in project inspectors first. Cancellation or timeout ends the direct Windows process, but descendants can continue. Closing the browser does not cancel a run or its scheduled repeats. Inspect partial results before recovering a claim.
- Automatic discovery only locates supported CLI binaries. Review the selected executable and its configuration. Client tool permissions do not isolate untrusted projects. Custom profile names can override discovered profiles. Only enable workspace writes on a trusted checkout.
- Imported instructions, saved loops, fleets and task results are plain text inside the target project's `.agent-bus/` directory. Add that directory and `*.local.json` to **each target project's** ignore rules before working. Review tracked files separately. The launcher does not edit your ignore rules.
- Back up local state before repairing a damaged draft or database. A fallback inspection deck replaces the old draft only after explicit saving. Stop writers before copying a database.

Report security problems privately to the maintainer through an available private channel. Keep any public description free of secrets, affected project details and executable payloads.

## Optional notifications and quota data

Use a private export outside the repository. The file adapter reads only the configured JSON file. The optional Python reader runs with your environment and may contact providers. Only configure a trusted script outside untrusted project directories. Windows notifications can appear on the lock screen. They include short status summaries and may include a provider label. They omit task text, command output and project paths. Notification links point to the current loopback port and can expire when the server closes.
