"""Real-browser smoke for ``skillshuttle web`` (dev tool, not a test).

Start a dashboard first, e.g.:

    uv run --with-editable . skillshuttle web --no-browser --read-only --port 8123

then run this against it:

    uv run --with playwright==1.63.0 python scripts/web_smoke.py [base_url] [--frames DIR]

Uses the system Edge channel (no browser download needed). Asserts the
matrix renders on real data, the batch-3 views work (clickable product
headers, audit modal, switches strip) and the page JavaScript is
console-error free. This caught the esc()-on-float bug that made the
v1.3.0 page render nothing on real data. ``--frames`` saves screenshots
for docs/demo-web.gif assembly.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") \
    else "http://127.0.0.1:8123"
FRAMES = sys.argv[sys.argv.index("--frames") + 1] if "--frames" in sys.argv else None
errors: list[str] = []

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel="msedge")
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))

    page.goto(BASE, wait_until="networkidle")
    try:
        page.wait_for_selector("#matrix tbody tr", timeout=15000)
    except Exception:
        print("CONSOLE ERRORS:", errors[:8])
        print("POLLSTATE:", page.evaluate(
            "document.querySelector('#pollstate').textContent"))
        print("REFRESH ERR:", page.evaluate(
            "refresh().then(() => document.querySelectorAll('#matrix tbody tr')"
            ".length).catch(e => String(e))"))
        raise
    time.sleep(1.2)
    rows = page.locator("#matrix tbody tr").count()
    heads = page.locator("#headrow th.pcol").count()
    switches = page.locator("#switchrow .sw").count()
    print(f"matrix rows: {rows}, product headers: {heads}, switches: {switches}")
    assert rows > 0, "matrix must render on real data"
    assert heads > 0, "product column headers must be clickable"

    if FRAMES:
        Path(FRAMES).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=f"{FRAMES}/f1-matrix.png")

    # --- P2: sorting -----------------------------------------------------
    def first_name():
        return page.locator("#matrix tbody tr td.skill .skname").first.inner_text()
    name_asc = first_name()
    page.locator("#headrow th.pcol").first.click()          # sort by name
    assert first_name() == name_asc, "default order is already name-asc"
    page.locator("#headrow th.pcol").first.click()          # flip to desc
    assert first_name() != name_asc, "name sort flipped the first row"
    page.locator("#headrow th.pcol").nth(1).click()         # sort by score
    top_score = page.locator("#matrix tbody .score").first.inner_text()
    print("score sort top:", top_score)
    page.locator("#headrow th.pcol").first.click()          # back to name asc

    # --- P2: audit-grade filter ------------------------------------------
    import json as _json
    import urllib.request as _u
    payload = _json.load(
        _u.urlopen(BASE.split("?")[0].rstrip("/") + "/api/status", timeout=30))
    f_count = sum(1 for s in payload["skills"] if (s.get("audit") or {}).get("grade") == "F")
    page.locator('.chipg[data-g="F"]').click()
    got = page.locator("#matrix tbody tr").count()
    print(f"grade F filter: {got} rows (expected {f_count})")
    assert got == f_count, "grade filter must match the payload"
    page.locator('.chipg[data-g="F"]').click()              # clear
    assert page.locator("#matrix tbody tr").count() > f_count

    # --- P2: single-product focus ----------------------------------------
    page.locator("#ffocus").select_option(index=1)
    assert page.locator("#headrow th.pcol").count() == 3, "focus hides other product columns"
    page.locator("#ffocus").select_option(index=0)          # all products again

    # --- P2: in-page confirmation sheet -----------------------------------
    danger_row = page.locator("#matrix tbody tr").filter(
        has=page.locator(".rowbtn.danger")).first
    if danger_row.count():
        skill_name = danger_row.locator(".skname").inner_text()
        danger_row.locator(".rowbtn.danger").click()
        page.wait_for_selector("#modal:not([hidden]) #cbtn", timeout=10000)
        assert page.locator("#cbtn").is_disabled(), "remove confirm must start disabled"
        page.locator("#cinput").fill(skill_name)
        assert page.locator("#cbtn").is_enabled(), "typing the name enables confirm"
        page.locator("#modal .rowbtn", has_text="cancel").click()
        page.wait_for_selector("#modal[hidden]", state="attached", timeout=5000)
        print("in-page confirm sheet: ok (cancelled, nothing removed)")
    else:
        print("in-page confirm sheet: skipped (read-only view)")

    page.locator("#matrix .score").first.click()
    page.wait_for_selector("#modal:not([hidden]) .finding", timeout=10000)
    print("audit modal findings:", page.locator("#modal .finding").count())
    if FRAMES:
        page.screenshot(path=f"{FRAMES}/f3-audit.png")
    page.locator("#modal .close").click()
    page.wait_for_selector("#modal[hidden]", state="attached", timeout=5000)

    page.locator(".skname").first.click()
    page.wait_for_selector("#modal:not([hidden]) .skdesc", timeout=10000)
    print("skill modal desc:", page.locator("#modal .skdesc").inner_text()[:60])
    page.locator("#modal .close").click()
    page.wait_for_selector("#modal[hidden]", state="attached", timeout=5000)

    # ledger-backed skill: author + installed rows come from the update ledger
    page.locator('.skname[title]').filter(has_text="askill-ops").first.click()
    page.wait_for_selector("#modal:not([hidden]) .skmeta", timeout=10000)
    meta = page.locator("#modal .skmeta").inner_text()
    print("ledger skill meta:", meta[:140])
    assert "author:" in meta and "installed:" in meta, meta
    page.locator("#modal .close").click()
    page.wait_for_selector("#modal[hidden]", state="attached", timeout=5000)

    page.locator("#headrow th.pcol").nth(2).click()
    page.wait_for_selector("#modal:not([hidden]) table", timeout=10000)
    print("product modal cells:", page.locator("#modal table td").count())
    if FRAMES:
        page.screenshot(path=f"{FRAMES}/f4-product.png")
    page.keyboard.press("Escape")

    browser.close()

# a missing favicon 404s and shows up as a resource error - harmless noise
errors = [e for e in errors if "favicon" not in e
          and "Failed to load resource" not in e]
if errors:
    print("CONSOLE ERRORS:", errors[:5])
    sys.exit(1)
print("BROWSER-SMOKE-OK")
