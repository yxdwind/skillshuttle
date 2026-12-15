"""Browser smoke for web batch 3 + frame capture for docs/demo-web.gif.

Loads the real-data dashboard, checks the three new views actually work
(console-error free), and saves screenshots for the GIF assembly.
"""
import sys
import time

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8123"
OUT = r"C:\Users\yxdwi\AppData\Local\Temp\ss-webgif"
errors = []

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
        print("POLLSTATE:", page.evaluate("document.querySelector('#pollstate').textContent"))
        print("REFRESH ERR:", page.evaluate(
            "refresh().then(() => document.querySelectorAll('#matrix tbody tr').length).catch(e => String(e))"))
        raise
    time.sleep(1.2)
    rows = page.locator("#matrix tbody tr").count()
    print(f"matrix rows: {rows}")
    assert rows > 50, "expected the real 132-skill matrix"
    # per-product headers now exist (batch-1 gap fixed)
    heads = page.locator("#headrow th.pcol").count()
    print(f"product headers: {heads}")
    assert heads >= 10
    page.screenshot(path=f"{OUT}/f1-matrix.png")

    # switches strip
    sw = page.locator("#switchrow .sw").count()
    print(f"switch products: {sw}")
    page.screenshot(path=f"{OUT}/f2-switches.png")

    # audit detail modal
    page.locator("#matrix .score").first.click()
    page.wait_for_selector("#modal:not([hidden]) .finding", timeout=10000)
    findings = page.locator("#modal .finding").count()
    print(f"audit modal findings shown: {findings}")
    page.screenshot(path=f"{OUT}/f3-audit.png")
    page.locator("#modal .close").click()
    page.wait_for_selector("#modal[hidden]", state="attached", timeout=5000)

    # product drill-down
    page.locator("#headrow th.pcol").first.click()
    page.wait_for_selector("#modal:not([hidden]) table", timeout=10000)
    prows = page.locator("#modal table td").count()
    print(f"product modal cells: {prows}")
    assert prows > 50
    page.screenshot(path=f"{OUT}/f4-product.png")
    page.keyboard.press("Escape")

    browser.close()

errors = [e for e in errors if "favicon" not in e
          and "Failed to load resource" not in e]
if errors:
    print("CONSOLE ERRORS:", errors[:5])
    sys.exit(1)
print("BROWSER-SMOKE-OK")
