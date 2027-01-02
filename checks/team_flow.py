"""Verify named teams, previewed queue batches, selective retry and clean shutdown."""

from pathlib import Path
import tempfile

from playwright.sync_api import expect, sync_playwright
from dashboard import dashboard


def exercise(browser, project):
    profiles = project / "profiles.local.json"
    profiles.write_text("{}", encoding="utf-8")
    (project / "broken.py").write_text("if True\n", encoding="utf-8")
    page = browser.new_page(viewport={"width": 1280, "height": 920}, reduced_motion="reduce")
    page.on("dialog", lambda dialog: dialog.accept())
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    get = page.locator
    with dashboard(project, profiles) as url:
        page.goto(url)
        expect(get("#roster .row")).to_have_count(3)
        get("#manageTeams").click()
        get("#teamName").fill("Release checks")
        get("#saveTeam").click()
        expect(get("#teamMessage")).to_contain_text("Saved")
        get("#closeTeams").click()
        get("#roster .rail button").first.click()
        get("#quickRemove").click()
        get('nav a[href="#deploy"]').click()
        expect(get("#roster .row")).to_have_count(2)
        get("#manageTeams").click()
        expect(get("#teamList")).to_have_value("release checks")
        get("#loadTeam").click()
        expect(get("#roster .row")).to_have_count(3)
        get('nav a[href="#tasks"]').click()
        for index, (who, text, priority) in enumerate(
            [("Scout", "docs/*", "normal"), ("Scout", "*.py", "high"), ("Builder", "*.py", "normal")], 1
        ):
            get("#recipient").select_option(who)
            get("#assignment").fill(text)
            get("#priority").select_option(priority)
            get("#dispatch button").click()
            expect(get("#queue .queued")).to_have_count(index)
        get("#previewQueue").click()
        expect(get("#taskCommand")).to_contain_text("#2")
        expect(get("#taskCommand")).to_contain_text("#3")
        expect(get("#taskCommand")).not_to_contain_text("#1")
        get("#dispatchRun").click()
        expect(get("#runOutput")).to_contain_text("1 error")
        expect(get("#running")).to_be_hidden()
        get('nav a[href="#tasks"]').click()
        expect(get("#queue .done")).to_have_count(1)
        expect(get("#queue .queued")).to_have_count(2)
        (project / "broken.py").write_text("value = 1\n", encoding="utf-8")
        get("#filterAgent").select_option("Builder")
        get("#previewQueue").click()
        expect(get("#taskCommand")).not_to_contain_text("Scout")
        get("#dispatchRun").click()
        expect(get("#runOutput")).to_contain_text("0 errors")
        expect(get("#running")).to_be_hidden()
        get('nav a[href="#resources"]').click()
        expect(get("#metrics .dial-ok b")).to_have_text("2")
        expect(get("#metrics .dial-failed b")).to_have_text("1")
        get("#shutdown").click()
        expect(page.get_by_role("heading", name="Server stopped")).to_be_visible()
    page.close()
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        browser = pw.chromium.launch()
        exercise(browser, Path(tmp))
        browser.close()
        print("PASS: named team, batch ordering, mixed outcome, retry and shutdown")
