"""
test_step_2b2.py – Step 2B-2 projects, detail pages, SEO, sitemap, and 404 tests
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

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
orig_canonical = portfolio_app.SITE_CONFIG["meta"]["canonical_url"]

try:
    print("\n[1] Production home page (projects, filters, SEO, JSON-LD)")
    portfolio_app.app.debug = False
    with portfolio_app.app.test_client() as c:
        r = c.get("/")
        html = r.data.decode("utf-8")

    check("GET / returns 200", r.status_code == 200)
    check("Production / contains NO 'TODO' text", "TODO" not in html)
    check("Homepage title matches exact SEO title",
          "<title>Niduka Thennakoon | Odoo ERP Specialist &amp; Python Developer</title>" in html
          or "<title>Niduka Thennakoon | Odoo ERP Specialist & Python Developer</title>" in html)
    check("Filter buttons present with aria-pressed",
          'aria-pressed="true"' in html and 'aria-pressed="false"' in html)
    check("Domain filters All, HR, Education, Manufacturing present",
          all(lbl in html for lbl in ["All", "HR", "Education", "Manufacturing"]))
    check("Open-source placeholder card hidden in production",
          "opensource-odoo-module" not in html)
    check("3 real project cards link to /project/<slug>",
          all(f'/project/{s}' in html for s in [
              "aitken-spence-hr", "saegis-university-erp", "unicol-manufacturing-erp"
          ]))
    check("OG & Twitter meta tags present",
          'property="og:image"' in html and 'name="twitter:card"' in html)
    check("SVG favicon & apple-touch-icon present",
          "favicon.svg" in html and "apple-touch-icon.png" in html)
    check("Canonical & og:url omitted when canonical_url is TODO",
          'rel="canonical"' not in html and 'property="og:url"' not in html)

    # JSON-LD check
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    check("JSON-LD script tag present on /", m is not None)
    if m:
        schema = json.loads(m.group(1))
        check("JSON-LD @type is Person", schema.get("@type") == "Person")
        check("JSON-LD has name and jobTitle",
              schema.get("name") == "Niduka Thennakoon" and "Odoo" in schema.get("jobTitle", ""))
        check("JSON-LD worksFor Core 48",
              schema.get("worksFor", {}).get("name") == "Core 48 (Pvt) Ltd")
        check("JSON-LD sameAs includes GitHub & LinkedIn",
              len(schema.get("sameAs", [])) == 2)
        check("JSON-LD has no phone and no email",
              "telephone" not in schema and "email" not in schema)

    print("\n[2] Project detail pages (/project/<slug>) in production")
    for p in portfolio_app.PROJECTS_RAW:
        slug = p["slug"]
        with portfolio_app.app.test_client() as c:
            rp = c.get(f"/project/{slug}")
            phtml = rp.data.decode("utf-8")
        check(f"/project/{slug} returns 200", rp.status_code == 200)
        check(f"/project/{slug} contains NO 'TODO' text", "TODO" not in phtml)
        check(f"/project/{slug} hides Outcome heading when TODO", ">Outcome<" not in phtml)

    print("\n[3] Unknown slug & branded 404")
    with portfolio_app.app.test_client() as c:
        r404 = c.get("/project/unknown-slug-xyz")
        h404 = r404.data.decode("utf-8")
    check("Unknown slug returns 404", r404.status_code == 404)
    check("404 page has Back to Home & Download CV links",
          'href="/"' in h404 and 'href="/cv"' in h404)

    print("\n[4] Sitemap & robots.txt (without vs with canonical_url)")
    with portfolio_app.app.test_client() as c:
        rs_empty = c.get("/sitemap.xml")
        rr_empty = c.get("/robots.txt")
    check("/sitemap.xml returns 200 application/xml",
          rs_empty.status_code == 200 and "xml" in rs_empty.content_type)
    root_empty = ET.fromstring(rs_empty.data)
    check("/sitemap.xml has 0 URLs when canonical_url is TODO", len(list(root_empty)) == 0)
    check("/robots.txt omits Sitemap when canonical_url is TODO",
          "Sitemap:" not in rr_empty.data.decode("utf-8"))

    portfolio_app.SITE_CONFIG["meta"]["canonical_url"] = "https://niduka.dev"
    with portfolio_app.app.test_client() as c:
        rh_can = c.get("/")
        rs_can = c.get("/sitemap.xml")
        rr_can = c.get("/robots.txt")
    h_can = rh_can.data.decode("utf-8")
    check("Canonical & og:url appear when canonical_url is set",
          '<link rel="canonical" href="https://niduka.dev/"' in h_can
          and 'property="og:url" content="https://niduka.dev/"' in h_can)
    root_can = ET.fromstring(rs_can.data)
    locs = [el[0].text for el in root_can]
    check("/sitemap.xml lists / and 3 visible projects (4 URLs)",
          len(locs) == 4 and "https://niduka.dev/" in locs
          and all("TODO" not in u for u in locs))
    check("/robots.txt includes Sitemap when canonical_url is set",
          "Sitemap: https://niduka.dev/sitemap.xml" in rr_can.data.decode("utf-8"))

    print("\n[5] Debug mode shows placeholder project & TODO highlights")
    portfolio_app.app.debug = True
    with portfolio_app.app.test_client() as c:
        r_dbg = c.get("/")
        h_dbg = r_dbg.data.decode("utf-8")
        r_det = c.get("/project/aitken-spence-hr")
        h_det = r_det.data.decode("utf-8")
    check("Debug / includes open-source placeholder card",
          "opensource-odoo-module" in h_dbg and '<mark class="todo-highlight">TODO:' in h_dbg)
    check("Debug /project/aitken-spence-hr highlights TODO outcome",
          '<mark class="todo-highlight">TODO:' in h_det)

finally:
    portfolio_app.app.debug = orig_debug
    portfolio_app.SITE_CONFIG["meta"]["canonical_url"] = orig_canonical

print("\n" + "=" * 60)
passed = sum(1 for s, _ in results if s == PASS)
failed = sum(1 for s, _ in results if s == FAIL)
print(f"  Results: {passed} passed, {failed} failed out of {len(results)} checks.")
print("=" * 60)
if failed:
    sys.exit(1)
