"""Exercise queue ownership, recovery, live output and project history in Chromium."""

import json
from pathlib import Path
import sys
import tempfile
from playwright.sync_api import expect, sync_playwright

from dashboard import dashboard


def exercise(browser, project, snapshots=None):
    task = "Inspect files in the release folder"
    profiles = project / "profiles.local.json"
    script = project / "audit.py"
    script.write_text(
        "from pathlib import Path\nimport sys, time\n"
        "print('Inspecting project', flush=True)\ntime.sleep(3)\n"
        "Path('receipt.txt').open('x').write(sys.argv[1])\nprint('Wrote receipt.txt')\n",
        encoding="utf-8",
    )
    profiles.write_text(
        json.dumps({"audit": [sys.executable, "-I", str(script), "{task}"]}), encoding="utf-8"
    )
    page = browser.new_page(viewport={"width": 1366, "height": 920}, reduced_motion="reduce")
    page.set_default_timeout(7000)
    page.on("dialog", lambda dialog: dialog.accept())
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    get = page.locator

    def capture(name):
        page.evaluate("document.fonts.ready")
        if snapshots:
            page.screenshot(path=snapshots / (name + ".png"), full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name

    with dashboard(project, profiles) as url:
        page.goto(url)
        expect(get("#roster .row")).to_have_count(3)
        capture("fleet")
        get("#roster .rail button").first.click()
        get("#quickProfile").select_option("audit")
        get("#save").click()
        expect(get("#notice")).to_contain_text("Saved")
        get('nav a[href="#tasks"]').click()
        expect(get("#recipient")).to_be_visible()
        get("#assignment").fill(task)
        get("#priority").select_option("high")
        get("#reviewer").select_option("Reviewer")
        get("#dispatch button").click()
        expect(get("#queue .queued")).to_have_count(1)
        get("#recipient").select_option("Builder")
        get("#assignment").fill("*.py")
        get("#priority").select_option("normal")
        get("#predecessor").select_option("1")
        get("#dispatch button").click()
        expect(get("#queue")).to_contain_text("Waiting for #1")
        expect(get("#queue .workItem").last.get_by_text("Claim", exact=True)).to_have_count(0)
        capture("queue")
        get("#queue").get_by_text("Preview · audit").click()
        expect(get("#taskCommand")).to_contain_text(task)
        assert not (project / "receipt.txt").exists()
        get("#dispatchRun").click()
        expect(get("#runOutput")).to_contain_text("Inspecting project")
        capture("live")
        page.reload()
        expect(get("#runOutput")).to_contain_text("Wrote receipt.txt", timeout=10000)
        expect(get("#running")).to_be_hidden()
        assert (project / "receipt.txt").read_text() == task
        get('nav a[href="#tasks"]').click()
        expect(get("#queue .queued")).to_have_count(2)
        expect(get("#queue .done")).to_have_count(1)
        expect(get("#queue")).to_contain_text("Review task #1")
        expect(get("#queue")).to_contain_text("Waiting for #1")
        get("#queue").get_by_text("Approve", exact=True).click()
        expect(get("#queue")).to_contain_text("Verdict · pass")
        get("#filterAgent").select_option("Builder")
        get("#queue").get_by_text("Claim", exact=True).click()
        expect(get("#queue .claimed")).to_have_count(1)
        get("#queue").get_by_text("Release", exact=True).click()
        expect(get("#queue .queued")).to_have_count(1)
        get("#queue").get_by_text("Activity").click()
        expect(get("#queue pre").last).to_contain_text("release")
        page.set_viewport_size({"width": 320, "height": 800})
        capture("queue-narrow")
        page.close()

    with dashboard(project, profiles) as url:
        page = browser.new_page(viewport={"width": 320, "height": 800})
        page.goto(url + "#runsLog")
        expect(page.locator("#runOutput")).to_contain_text("Wrote receipt.txt")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.close()
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        browser = pw.chromium.launch()
        project = Path(tmp) / "Project Aurora"
        project.mkdir()
        exercise(browser, project)
        browser.close()
        print("PASS: queue, dependency, preview, live output, reload, review, release and history")
