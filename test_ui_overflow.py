"""
test_ui_overflow.py – Headless browser test verifying zero horizontal overflow
at 360px, 768px, 1024px, and 1280px, plus module tile keyboard interaction.
"""
import os
import sys
import threading
import time

os.environ.setdefault("SECRET_KEY", "overflow-test-secret")

import app as portfolio_app
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright

PASS = "PASS"
FAIL = "FAIL"
results = []

def check(label, condition):
    status = PASS if condition else FAIL
    results.append((status, label))
    print(f"  {status}  {label}")

OVERFLOW_JS = """
() => {
  const vw = window.innerWidth;
  const docOverflow = document.documentElement.scrollWidth > vw;
  const offenders = [];
  for (const el of document.querySelectorAll('*')) {
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    if (el.closest('.honeypot-wrap')) continue;
    let clipped = false;
    let p = el.parentElement;
    while (p && p !== document.documentElement) {
      if (['hidden', 'clip', 'auto', 'scroll'].includes(getComputedStyle(p).overflowX)) {
        clipped = true;
        break;
      }
      p = p.parentElement;
    }
    if (clipped) continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    if (r.right > vw + 1) offenders.push(el.tagName + '.' + el.className);
  }
  return { docOverflow, offenders };
}
"""

portfolio_app.app.debug = False
server = make_server("127.0.0.1", 5056, portfolio_app.app)
t = threading.Thread(target=server.serve_forever, daemon=True)
t.start()
time.sleep(0.4)

try:
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True)

        for route_name, path in [("home", "/"), ("project", "/project/higher-education-erp/")]:
            for w, h in [(360, 800), (768, 1024), (1024, 768), (1280, 800)]:
                page = browser.new_page(viewport={"width": w, "height": h})
                page.goto(f"http://127.0.0.1:5056{path}", wait_until="networkidle")
                ov = page.evaluate(OVERFLOW_JS)
                check(f"{route_name} at {w}px: no horizontal overflow",
                      not ov["docOverflow"] and len(ov["offenders"]) == 0)
                if route_name == "home" and w in {360, 768, 1280}:
                    layout = page.locator("#skills .skills-grid").evaluate(
                        """grid => ({
                          columns: getComputedStyle(grid).gridTemplateColumns.split(' ').length,
                          visibleCards: grid.querySelectorAll('.skill-category:not([hidden])').length,
                          codeCards: document.querySelectorAll('#skills .code-card').length,
                          gridIsLast: grid === grid.parentElement.lastElementChild
                        })"""
                    )
                    expected_columns = {360: 1, 768: 2, 1280: 3}[w]
                    check(f"Skills at {w}px: {expected_columns} balanced columns, no code-card gap",
                          layout["columns"] == expected_columns
                          and layout["visibleCards"] == 3
                          and layout["codeCards"] == 0
                          and layout["gridIsLast"])
                page.close()

        # Verify module tile keyboard Enter interaction & aria-expanded
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto("http://127.0.0.1:5056/", wait_until="networkidle")
        crm_tile = page.locator('.module-tile[data-module="crm"]')
        crm_tile.focus()
        page.keyboard.press("Enter")
        check("Module tile Enter updates aria-expanded='true'",
              crm_tile.get_attribute("aria-expanded") == "true")
        check("Module detail panel updates to CRM",
              page.locator("#module-detail-title").text_content() == "CRM")
        page.close()

        browser.close()
finally:
    server.shutdown()

print("\n" + "=" * 60)
passed = sum(1 for s, _ in results if s == PASS)
failed = sum(1 for s, _ in results if s == FAIL)
print(f"  Results: {passed} passed, {failed} failed out of {len(results)} checks.")
print("=" * 60)
if failed:
    sys.exit(1)
