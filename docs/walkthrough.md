# Make a real file with a local profile

Use a fresh, disposable folder named **Project Aurora** inside the extracted ZIP for this exercise. Copy [notes.py](../examples/notes.py) into it. The script reads a UTF-8 brief and writes a report beside it. It never replaces an existing report. This example does not call an AI model.

1. Open [the profile builder](guide.html) locally. Set the name to **notes** and the executable to **python** or a trusted path to the Python executable. On Windows choose python.exe, not a batch file.
2. Enter the following five lines in the arguments box. The task is a single argument even if it includes spaces.

```text
-I
-X
utf8
notes.py
{task}
```

3. Save the downloaded file as `profiles.local.json` next to `app.py`. Do not replace an existing profile collection. From that directory run

```sh
python app.py --project "Project Aurora" --profiles profiles.local.json
```

4. Open the printed address. Under Configure → Advanced, select **notes** on one card only and enter a task. Keep the others on their local inspection profiles. Choose a robot by clicking a portrait. Save and return to Deploy.
5. Preview, then run. Open **Run details** to see why the notes process needs a brief. Return to the fleet. Save a short description in `Project Aurora/brief.txt` as UTF-8. Choose **Preview failed agents** and **Run selected**.
6. Read `Project Aurora/report.txt`. Compare its task with what you entered. A second run should refuse to overwrite the file. Move your report to a new name before trying again.

Stop the server after testing. Keep your examples separate from real repositories and private documents.
