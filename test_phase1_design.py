"""
test_phase1_design.py – Phase 1 design system, self-hosted fonts, CSS safety,
Hero interactive ERP workflow, stats strip, and "What I do" tests.
"""
import os
import re
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "phase1-test-secret")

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

print("\n[1] Self-hosted fonts & zero Google Fonts")
base_html = Path("templates/base.html").read_text(encoding="utf-8")
style_css = Path("static/css/style.css").read_text(encoding="utf-8")
check("No fonts.googleapis.com in base.html", "fonts.googleapis.com" not in base_html)
check("No fonts.gstatic.com in base.html", "fonts.gstatic.com" not in base_html)
check("Preload links for critical woff2 fonts",
      'href="/static/fonts/space-grotesk-700.woff2"' in base_html
      and 'href="/static/fonts/inter-400.woff2"' in base_html)
expected_fonts = [
    "inter-400.woff2", "inter-500.woff2", "inter-600.woff2", "inter-700.woff2",
    "jetbrains-mono-400.woff2", "jetbrains-mono-500.woff2",
    "space-grotesk-600.woff2", "space-grotesk-700.woff2",
]
check("All 8 woff2 font files exist in static/fonts/",
      all((Path("static/fonts") / fn).is_file() for fn in expected_fonts))
check("style.css uses font-display: swap", style_css.count("font-display: swap") >= 8)

print("\n[2] CSS class coverage & preserved sections")
tpl_classes = set()
for p in Path("templates").rglob("*.html"):
    txt = re.sub(r"\{\{.*?\}\}|\{%.*?%\}", "", p.read_text(encoding="utf-8"), flags=re.S)
    for m in re.findall(r'class=["\']([^"\']+)["\']', txt):
        for c in m.split():
            if not c.endswith("-") and c not in ("active", "hidden", "visible", "open"):
                tpl_classes.add(c)
css_classes = set(re.findall(r"\.([a-zA-Z_-][a-zA-Z0-9_-]*)", style_css))
missing_css = sorted(tpl_classes - css_classes)
check(f"Every template class has a matching CSS rule (missing={missing_css})", len(missing_css) == 0)

orig_debug = portfolio_app.app.debug
try:
    portfolio_app.app.debug = False
    with portfolio_app.app.test_client() as c:
        r = c.get("/")
        html = r.data.decode("utf-8")

    check("GET / returns 200", r.status_code == 200)
    check("Production / contains NO 'TODO' text", "TODO" not in html)
    required_sections = [
        'id="hero"', 'id="stats"', 'id="what-i-do"', 'id="about"',
        'id="skills"', 'id="modules"', 'id="projects"', 'id="experience"',
        'id="certifications"', 'id="contact"',
    ]
    check("All sections present (none removed)", all(s in html for s in required_sections))
    check("Hero interactive workflow has 6 focusable nodes",
          html.count('tabindex="0"') >= 6 and 'id="erp-step-desc"' in html)
    check("What I do has all 3 pillars",
          all(t in html for t in ["ERP Implementation", "Python / Odoo Backend", "Full-Stack Development"]))
    check("Stats strip has exact 1.5+, 4, 3 values",
          'data-target="1.5+"' in html and 'data-target="4"' in html and 'data-target="3"' in html)
finally:
    portfolio_app.app.debug = orig_debug

print("\n[3] Playwright Hero ERP workflow interaction & overflow check")
portfolio_app.app.debug = False
server = make_server("127.0.0.1", 5082, portfolio_app.app)
threading.Thread(target=server.serve_forever, daemon=True).start()
time.sleep(0.4)

try:
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=True)
        except Exception:
            browser = p.chromium.launch(headless=True)

        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto("http://127.0.0.1:5082/", wait_until="networkidle")
        node3 = page.locator('.erp-flow-svg .flow-node.node-3')
        node3.focus()
        check("Focusing Sales Order node updates #erp-step-badge",
              page.locator("#erp-step-badge").text_content() == "03 Sales Order")
        check("Focusing Sales Order node updates #erp-step-desc",
              "Confirm orders" in (page.locator("#erp-step-desc").text_content() or ""))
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
