"""
test_polish.py – Polish Phase, no-TODO production, SVG diagrams, module map, and page weight tests
"""
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "test-secret")

import app as portfolio_app

PASS = "PASS"
FAIL = "FAIL"
results = []

def check(label, condition):
    status = PASS if condition else FAIL
    results.append((status, label))
    print(f"  {status}  {label}")

orig_debug = portfolio_app.app.debug

try:
    portfolio_app.app.debug = False

    print("\n[1] Production home page (no TODO, signature features, SEO)")
    with portfolio_app.app.test_client() as c:
        r = c.get("/")
        html = r.data.decode("utf-8")

    check("GET / returns 200", r.status_code == 200)
    check("Production / contains NO 'TODO' text", "TODO" not in html)
    check("Scroll progress bar present", 'id="scroll-progress"' in html)
    check("Hero ERP SVG pipeline has all 6 steps", all(
        step in html for step in ["Lead", "Quotation", "Sales Order", "Delivery", "Invoice", "Payment"]
    ) and 'class="erp-flow-svg"' in html)
    check("Stats strip has exact data-target values (1.4+, 3, 3)",
          'data-target="1.4+"' in html and html.count('data-target="3"') == 2)
    check("Odoo Module Map has all 7 tiles with aria-expanded",
          html.count('class="module-tile ') == 7
          and 'aria-expanded="true"' in html
          and 'aria-controls="module-detail-panel"' in html)
    check("Generic Odoo _inherit code card marked as example",
          "_inherit" in html and "not client code" in html)
    check("Tech marquee present in Skills", 'class="tech-marquee' in html)

    # JSON-LD check
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    check("JSON-LD script tag present on /", m is not None)
    if m:
        schema = json.loads(m.group(1))
        check("JSON-LD valid Person schema without phone/email",
              schema.get("@type") == "Person" and "telephone" not in schema and "email" not in schema)

    print("\n[2] Project detail pages & inline SVG workflow diagrams")
    expected_modules = {
        "aitken-spence-hr": ["HR", "Payroll", "Employees", "Contracts"],
        "saegis-university-erp": ["CRM (Leads)", "Library Management", "Roster Management", "Student Management"],
        "unicol-manufacturing-erp": ["Manufacturing", "Inventory", "Purchase", "Accounting (Invoicing)", "CRM (Leads)"],
    }
    for p in portfolio_app.PROJECTS_RAW:
        slug = p["slug"]
        with portfolio_app.app.test_client() as c:
            rp = c.get(f"/project/{slug}")
            phtml = rp.data.decode("utf-8")
        check(f"/project/{slug} returns 200", rp.status_code == 200)
        check(f"/project/{slug} contains NO 'TODO' text", "TODO" not in phtml)
        if slug in expected_modules:
            check(f"/project/{slug} has inline SVG flow diagram",
                  'class="case-flow-svg"' in phtml
                  and all(mod[:12] in phtml for mod in expected_modules[slug]))

    with portfolio_app.app.test_client() as c:
        check("Unknown project slug returns 404", c.get("/project/does-not-exist").status_code == 404)

    print("\n[3] Keyboard accessibility, reduced-motion, and JS/CSS checks")
    main_js = Path("static/js/main.js").read_text(encoding="utf-8")
    style_css = Path("static/css/style.css").read_text(encoding="utf-8")
    check("main.js handles Enter/Space on module tiles",
          "e.key === 'Enter'" in main_js and "e.key === ' '" in main_js and "selectModuleTile" in main_js)
    check("main.js updates aria-expanded on module tiles",
          "setAttribute('aria-expanded'" in main_js)
    check("style.css has prefers-reduced-motion overrides",
          "prefers-reduced-motion: reduce" in style_css and ".flow-pulse" in style_css)

    print("\n[4] Page weight check")
    html_kb = len(r.data) / 1024
    css_kb  = Path("static/css/style.css").stat().st_size / 1024
    js_kb   = Path("static/js/main.js").stat().st_size / 1024
    img_kb  = sum(
        Path(p).stat().st_size for p in [
            "static/images/niduka-avatar.jpg",
            "static/images/projects/hr-module.png",
            "static/images/projects/education-erp.png",
            "static/images/projects/manufacturing-erp.png",
        ] if Path(p).exists()
    ) / 1024
    total_kb = html_kb + css_kb + js_kb + img_kb
    print(f"  INFO  HTML: {html_kb:.1f} KB | CSS: {css_kb:.1f} KB | JS: {js_kb:.1f} KB | Images: {img_kb:.1f} KB | Total: {total_kb:.1f} KB")
    check("Total homepage payload under 500 KB", total_kb < 500)

finally:
    portfolio_app.app.debug = orig_debug

print("\n" + "=" * 60)
passed = sum(1 for s, _ in results if s == PASS)
failed = sum(1 for s, _ in results if s == FAIL)
print(f"  Results: {passed} passed, {failed} failed out of {len(results)} checks.")
print("=" * 60)
if failed:
    sys.exit(1)
