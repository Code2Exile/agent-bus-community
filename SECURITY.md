# Local trust and storage

Use the launcher on a trusted machine, in a trusted directory. Inspect an unfamiliar project before opening it. Saved drafts, symlinks, CLI configuration and local executable lookup can affect what runs.

- The server binds to 127.0.0.1. Keep it off public interfaces, tunnels and reverse proxies. Anyone with local access may be able to operate it. Request checks do not isolate local users.
- Profiles execute directly with the server environment and filesystem permissions. Use a least-privileged account, remove unnecessary credentials from its environment and avoid shell interpreters or evaluation flags. A CLI may treat task text as options or instructions. Check its documented argument handling.
- Command arguments can be visible in process listings. The page shows the command and up to 4096 bytes of combined output per process. Never put secrets in prompts, profiles, screenshots or bug reports.
- A real CLI may transmit files or charge an account. Test with the offline demo first. A timeout ends the direct Windows process, but descendants can continue. Closing the browser does not cancel a run.
- Imported instructions, saved loops, fleets and task results are plain text inside the target project's `.agent-bus/` directory. Add that directory and `*.local.json` to **each target project's** ignore rules before working. Review tracked files separately. The launcher does not edit your ignore rules.
- Back up local state before repairing a damaged draft or database. A fallback demo draft replaces the old draft only after explicit saving. Stop writers before copying a database.

Report security problems privately to the maintainer through an available private channel. Keep any public description free of secrets, affected project details and executable payloads.
