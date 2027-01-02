# Token Limits and Windows notifications

The server can read an existing `api-token-limits/1` export or a portable `token-limits/1` file from another monitor. Set `--limits` to an absolute path, or use the `AGENT_BUS_LIMITS` environment variable. The file is optional. The rest of the dashboard works without credentials or a monitor.

## Export contract

Write one UTF-8 JSON object, up to 1 MiB. Use timezone-aware ISO timestamps and replace the file atomically. This example shows a historical measurement with fictional data.

```json
{
  "schema": "token-limits/1",
  "checked_at": "2026-01-02T09:00:00Z",
  "providers": [
    {
      "id": "orbit",
      "alias": "review",
      "name": "Orbit",
      "windows": [
        {"name": "Session", "used_pct": 83, "resets_at": "2026-01-02T12:00:00Z", "blocking": true},
        {"name": "Search", "used_pct": 98, "resets_at": null, "blocking": false}
      ]
    }
  ]
}
```

Use a unique provider ID. Values are percentages **used** between 0 and 100. Use null for an unavailable reading. An expired window is not treated as empty. A missing, invalid, stale or unknown reading never proves capacity. The most heavily used blocking window determines the alert level. If several blocking windows are full, the panel shows the latest reset only when all their reset times are known. Additional windows stay visible for context.

Profile names match provider IDs or unique aliases exactly. The built-in editing profile uses the Codex quota. A preview warning never changes providers, launches work or predicts how much the next task will cost.

## Refreshing measurements

**Read file** performs a local read. Leave your monitor running to keep values fresh. To request new measurements from Community, optionally start the launcher with a trusted Python exporter.

```sh
python app.py --project . --limits "/path/to/status.json" --limits-reader "/path/to/limits.py" --open
```

**Update source** asks for confirmation, then runs the configured Python script with `--json --write` in the script's own directory. The script must update the configured export. It has a 40-second timeout and a one-minute cooldown between requests per server. The browser cannot supply a script path or change its arguments. The reader owns provider authentication and network traffic. Its standard output and diagnostics are discarded.

## Alerts

- The session log records completed runs, errors, cancellations, new assignments, review requests, verdicts and quota transitions. It holds 50 entries in memory. The server checks for changes from other workers every five seconds and groups incoming events. Existing tasks establish the baseline when it starts.
- Windows delivery is opt-in. Use `--notify` for the initial default or enable it in **Limits**. Saved preferences override the startup default. The preferences file is `Agent Bus Community/notifications.json` under Local App Data on Windows or the user configuration directory elsewhere.
- The first quota reading sets the baseline. Subsequent transitions warn when consumption crosses the threshold, reaches exhaustion or returns from exhaustion. Duplicate readings stay quiet. A fresh export that goes stale produces a warning.
- Windows PowerShell and WinRT deliver silent notifications under the current user's `Software\Classes\AppUserModelId\AgentBus.Community` registration. No administrator access is required. **Enabled** means Windows accepted the request. Focus settings and lock-screen policies can suppress the banner. Select an alert to open the corresponding view while the server is running.
- The server must stay open. Each server tracks transitions separately. On other platforms, use the session log.

For a reproducible browser check, run `python checks/limits_flow.py` with Python Playwright and Chromium. It creates a private temporary export, exercises a threshold crossing and stale data, and leaves Windows delivery disabled.
