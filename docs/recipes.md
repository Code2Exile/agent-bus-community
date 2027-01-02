# Launcher recipes

## A working local profile in two minutes

Use this repository as the project. Find your Python executable locally with `python -c "import sys; print(sys.executable)"`. Keep that output private. In the [offline builder](guide.html), enter **count** as the profile name, that executable as the program and these three argument lines.

```text
-I
worker.py
{task}
```

Download the file into this directory. Run `python app.py --project . --profiles profiles.local.json`. Set one profile to **count** and remove the other agents. Preview, run and open **Run details** to check for **Exit 0** and the project totals. This exercises the same command path as a real profile without an AI account. For another project use the trusted absolute path to the worker script.

## Read-only review

Choose a CLI with a documented non-interactive mode and enforce read-only access in the tool or operating system. A prompt alone cannot enforce permissions. Put fixed options before the task. Use the program's end-of-options marker where supported. Start with one agent, parallelism 1 and a 60-second timeout. Try a fictional task such as “List the test folders without changing files”. Compare the checkout before and after.

## Independent teams

Use separate project directories for writers. From separate terminals, point each launcher at its own directory and port.

```sh
python app.py --project "project-a" --port 8765
python app.py --project "project-b" --port 8766
```

Open each loopback URL printed by the server. Each project owns its own draft and queue. A reviewer that needs a finished edit should wait until the writer has finished. The launcher does not enforce dependencies.

## Recovery drill

Save your draft. Configure one local inventory agent and one profile pointing to an intentionally absent program. Preview should show **Ready** and **Unavailable**. Running starts only the inventory job. Check the per-agent results before retrying. Correct the profile file, restart, and preview again. Restarting clears session counters and prior selections, so use **On board** to park successful agents before previewing again.

## Limits

Names use 1–48 ASCII letters, digits, underscores or hyphens. Agent names must be distinct ignoring case. Use 1–16 agents, 1–8 concurrent slots and 1–3600 seconds per process. Tasks accept 1–8000 characters and cannot be all whitespace. The names **local-map**, **local-check**, **local-find** and **demo** are reserved. Rename any conflicting custom profiles and update their saved assignments before upgrading.
