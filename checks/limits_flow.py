"""Headless quota tests with fictional measurements. Sends no Windows alerts."""

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import time

from playwright.sync_api import expect, sync_playwright
from dashboard import dashboard


def stamp(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def exercise(browser, project, snapshots=None):
    status = project / "status.json"
    profiles = project / "profiles.local.json"
    profiles.write_text('{"orbit":["not-installed","{task}"]}', encoding="utf-8")
    page = browser.new_page(viewport={"width": 1366, "height": 920}, reduced_motion="reduce")
    page.on("dialog", lambda dialog: dialog.accept())
    get = page.locator
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def measure(used, delay=0):
        now = time.time()
        rows = []
        for name, percent in [("Orbit", used), ("North", 43), ("Solstice", 100), ("Atlas", None)]:
            rows.append(
                dict(
                    id=name.lower(),
                    name=name,
                    windows=[
                        dict(name="Session", used_pct=percent, resets_at=stamp(now + 4500)),
                        dict(
                            name="Week",
                            used_pct=31 if percent is not None else None,
                            resets_at=stamp(now + 99000),
                        ),
                    ],
                )
            )
        status.write_text(
            json.dumps(dict(schema="token-limits/1", checked_at=stamp(now - delay), providers=rows))
        )

    measure(70)
    reader = project / "quota source.py"
    reader.write_text(
        "import datetime,json,pathlib,sys\n"
        "assert sys.argv[1:]==['--json','--write']\n"
        "p=pathlib.Path('status.json')\n"
        "data=json.loads(p.read_text())\n"
        "data['checked_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()\n"
        "p.write_text(json.dumps(data))\n",
        encoding="utf-8",
    )
    with dashboard(project, profiles, "--limits", str(status), "--limits-reader", str(reader)) as url:
        page.goto(url + "#limits")
        expect(get("#plans .quotaPlan")).to_have_count(4)
        expect(get("#alert-enabled")).not_to_be_checked()
        get("#alert-threshold").fill("85")
        get("#alertSettings [type=submit]").click()
        expect(get("#delivery")).to_contain_text("Saved")
        measure(89)
        get("#refreshLimits").click()
        expect(get("#plans .low")).to_have_count(1)
        expect(get("#alertLog .event")).to_have_count(1)
        expect(get("#limitBadge")).to_have_text("2")
        if snapshots:
            page.screenshot(path=snapshots / "limits.png", full_page=True)
        page.set_viewport_size({"width": 320, "height": 840})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if snapshots:
            page.screenshot(path=snapshots / "limits-mobile.png", full_page=True)
        get('nav a[href="#deploy"]').click()
        get("#roster .rail button").first.click()
        get("#quickProfile").select_option("orbit")
        get('nav a[href="#deploy"]').click()
        get("#preview").click()
        expect(get("#quotaWarning")).to_contain_text("orbit · Running low")
        measure(90, delay=900)
        get('nav a[href="#limits"]').click()
        expect(get("#plans .stale")).to_have_count(4)
        expect(get("#alertLog .event")).to_have_count(2)
        expect(get("#limitBadge")).to_be_empty()
        get("#measure").click()
        expect(get("#measureStatus")).to_have_text("Source updated")
        expect(get("#plans .stale")).to_have_count(0)
    with dashboard(project, profiles, "--limits", str(status)) as url:
        page.goto(url + "#limits")
        expect(get("#alert-threshold")).to_have_value("85")
        expect(get("#measure")).to_be_hidden()
        page.close()
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        browser = pw.chromium.launch()
        exercise(browser, Path(tmp))
        browser.close()
        print("PASS: limits, preferences, warnings, expired source and isolated settings")
