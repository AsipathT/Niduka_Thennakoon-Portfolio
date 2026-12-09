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
    check("Stats strip has exact data-target values (1.5+, 4, 3)",
          'data-target="1.5+"' in html and 'data-target="4"' in html and 'data-target="3"' in html)
    check("Odoo Module Map has all 7 tiles with aria-expanded",
          html.count('class="module-tile ') == 7
          and 'aria-expanded="true"' in html
          and 'aria-controls="module-detail-panel"' in html)
    check("Generic Odoo _inherit code card marked as example",
          "_inherit" in html and "not client code" in html)
    check("Skills tabs expose their three categories accessibly",
          all(f'id="skills-tab-{tab}"' in html for tab in ["odoo", "fullstack", "tools"])
          and 'role="tablist"' in html and 'aria-selected="true"' in html)
    check("Project filters include the two groups and technologies",
          all(f'data-category-filter="{category}"' in html for category in ["all", "client", "university"])
          and 'data-tech-filter="React"' in html)
    check("Home page contains no screenshot placeholder copy",
          "replace with screenshot" not in html.lower())

    # JSON-LD check
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    check("JSON-LD script tag present on /", m is not None)
    if m:
        schema = json.loads(m.group(1))
        check("JSON-LD valid Person schema without phone/email",
              schema.get("@type") == "Person" and "telephone" not in schema and "email" not in schema)

    print("\n[2] Project detail pages & inline SVG workflow diagrams")
    expected_modules = {
        "aitken-spence-hr": ["HR"],
        "saegis-university-erp": ["CRM", "Student Management"],
        "unicol-manufacturing-erp": ["Manufacturing", "Production", "Purchasing", "CRM", "HR"],
    }
    for p in portfolio_app.PROJECTS_RAW:
        slug = p["slug"]
        with portfolio_app.app.test_client() as c:
            rp = c.get(f"/project/{slug}")
            phtml = rp.data.decode("utf-8")
        check(f"/project/{slug} returns 200", rp.status_code == 200)
        check(f"/project/{slug} contains NO 'TODO' text", "TODO" not in phtml)
        if p["category"] == "client":
            check(f"/project/{slug} shows Odoo version badge",
                  'class="odoo-version-badge detail-version-badge"' in phtml)
        if slug in expected_modules:
            check(f"/project/{slug} has inline SVG flow diagram",
                  'class="case-flow-svg"' in phtml
                  and all(mod in phtml for mod in expected_modules[slug]))
        if p["category"] == "university":
            check(f"/project/{slug} uses the university project layout",
                  "My Contribution" not in phtml and "Module Workflow" not in phtml)

    check("Project records have category, tech, version, and image fields",
          all(
              p.get("category") in {"client", "university"}
              and isinstance(p.get("tech"), list)
              and "odoo_version" in p
              and p.get("image")
              and Path(p["image"].lstrip("/")).exists()
              for p in portfolio_app.PROJECTS_RAW
          ))
    unknown_cover_text = {
        "static/images/projects/covers/bank-management-system.svg": "Bank Management System",
        "static/images/projects/covers/figma-ui-ux-project.svg": "Figma UI/UX Project",
    }
    check("Unconfirmed cover artwork does not bake in project-name TODOs",
          all(label not in Path(path).read_text(encoding="utf-8")
              and "TODO" not in Path(path).read_text(encoding="utf-8")
              for path, label in unknown_cover_text.items()))
    check("Certification records include credential_url",
          all("credential_url" in cert for cert in portfolio_app.SITE_CONFIG["certifications"]))
    saeigis = next(p for p in portfolio_app.PROJECTS_RAW if p["slug"] == "saegis-university-erp")
    check("Saegis case includes a migration visual from Odoo 14 to 18",
          'class="migration-visual' in portfolio_app.app.test_client().get(
              "/project/saegis-university-erp"
          ).data.decode("utf-8")
          and saeigis.get("migration") == {"from": "14", "to": "18"})

    original_credential_url = portfolio_app.SITE_CONFIG["certifications"][0]["credential_url"]
    portfolio_app.SITE_CONFIG["certifications"][0]["credential_url"] = "https://example.test/credential"
    try:
        with portfolio_app.app.test_client() as c:
            credential_html = c.get("/").data.decode("utf-8")
    finally:
        portfolio_app.SITE_CONFIG["certifications"][0]["credential_url"] = original_credential_url
    check("A configured credential URL renders a Verify link",
          "Verify" in credential_html and "https://example.test/credential" in credential_html)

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
