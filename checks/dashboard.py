"""Optional browser test of the public CLI and its offline walkthrough."""

from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def dashboard(project, profiles, *options):
    command = [
        sys.executable,
        str(ROOT / "app.py"),
        "--project",
        str(project),
        "--profiles",
        str(profiles),
        *options,
    ]
    # Never read the operator's notification preferences or real quota exports.
    import os

    env = {
        **os.environ,
        "LOCALAPPDATA": str(project / ".settings"),
        "XDG_CONFIG_HOME": str(project / ".settings"),
        "AGENT_BUS_LIMITS": "",
    }
    with subprocess.Popen(
        command,
        cwd=project,
        stdout=subprocess.PIPE,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env=env,
    ) as process:
        try:
            url = process.stdout.readline().strip()
            if not url.startswith("http://127.0.0.1:"):
                raise RuntimeError("The dashboard did not print a loopback URL")
            yield url
        finally:
            process.terminate()


def exercise(browser, project):
    profiles = project / "profiles.local.json"
    profiles.write_text(
        json.dumps(
            {"notes": [sys.executable, "-I", "-X", "utf8", str(ROOT / "examples/notes.py"), "{task}"]}
        ),
        encoding="utf-8",
    )
    page = browser.new_page(viewport={"width": 1366, "height": 900}, reduced_motion="reduce")
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("dialog", lambda dialog: dialog.accept())
    find = page.locator
    with dashboard(project, profiles) as url:
        page.goto(url)
        expect(find("#roster .row")).to_have_count(3)
        find("#roster .rail button").first.press("Enter")
        find("#quickProfile").select_option("notes")
        find("#skillFile").set_input_files(ROOT / "examples/SKILL.md")
        expect(find("#library")).to_be_visible()
        find("#keep").click()
        expect(find("#libraryError")).to_contain_text("Saved")
        find("#use").click()
        task = find("#prompt").input_value()
        assert task.startswith("Read the setup guide.")
        find("#save").click()
        expect(find("#notice")).to_contain_text("Saved")

    with dashboard(project, profiles) as url:
        page.goto(url)
        expect(find("#roster .plate small").first).to_have_text("notes")
        find("#roster .rail button").first.click()
        find("#shelf").click()
        expect(find("#sample")).to_have_text(task)
        find("#use").click()
        find('nav a[href="#deploy"]').click()
        expect(find("#deploy")).to_be_visible()
        page.set_viewport_size({"width": 320, "height": 800})
        find('[aria-label="Include Reviewer"]').press("Space")
        expect(find("#summary")).to_have_text("2 robots on board")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        # Editing a mission must not bring a parked robot back into the plan.
        find("#roster .rail button").first.click()
        find("#prompt").fill("")
        find('nav a[href="#deploy"]').click()
        expect(find("#deploy")).to_be_visible()
        expect(find("#summary")).to_have_text("2 robots on board")
        find("#preview").click()
        expect(find("#notice")).to_contain_text("nonblank task")
        expect(find('[aria-label="Include Reviewer"]')).to_have_attribute("aria-pressed", "false")
        find("#roster .rail button").first.click()
        find("#shelf").click()
        find("#use").click()
        find('nav a[href="#deploy"]').click()
        expect(find("#deploy")).to_be_visible()
        find("#preview").press("Enter")
        expect(find("#roster .ready")).to_have_count(2)
        expect(find("#roster .plate b")).to_have_text(["Scout", "Builder"])
        expect(find("#metrics .dial-ok b")).to_have_text("0")
        expect(find("#metrics .dial-failed b")).to_have_text("0")
        find("#run").press("Enter")
        expect(find("#roster .failed")).to_have_count(1)
        expect(find("#roster .ok")).to_have_count(1)
        expect(find("#commands")).to_contain_text("Create brief.txt")
        (project / "brief.txt").write_text("Aurora · guía de prueba", encoding="utf-8")
        report = project / "report.txt"
        find("#retry").click()
        expect(find("#roster .ready")).to_have_count(1)
        expect(find("#roster .plate b")).to_have_text("Scout")
        assert not report.exists()
        find("#run").click()
        expect(find("#roster .ok")).to_have_count(1)
        expect(find("#metrics .dial-ok b")).to_have_text("2")
        expect(find("#metrics .dial-failed b")).to_have_text("1")
        assert f"Task: {task}\n" in report.read_text(encoding="utf-8")
        find("#restore").click()
        expect(find("#summary")).to_have_text("3 robots on board")
        find('[aria-label="Include Scout"]').click()
        find('[aria-label="Include Reviewer"]').click()
        find("#roster .rail button").last.click()
        find("#quickRemove").click()
        find("#runs").fill("3")
        find("#interval").select_option("30")
        find('nav a[href="#deploy"]').click()
        expect(find("#deploy")).to_be_visible()
        expect(find("#summary")).to_have_text("1 robot on board")
        find("#preview").click()
        expect(find("#roster .ready")).to_have_count(1)
        expect(find("#roster .plate b")).to_have_text("Builder")
        find("#run").click()
        expect(find("#progress")).to_contain_text("2 remaining")
        find("#stopLoop").click()
        expect(find("#notice")).to_contain_text("Repeats stopped")
        expect(find("#metrics .dial-ok b")).to_have_text("3")
        assert not errors, errors
        page.close()


if __name__ == "__main__":
    with sync_playwright() as playwright, tempfile.TemporaryDirectory() as tmp:
        browser = playwright.chromium.launch()
        project = Path(tmp) / "Project Aurora"
        project.mkdir()
        exercise(browser, project)
        browser.close()
        print("PASS: save, restart, selection, preview, offline failure, retry, report and stop repeats")
