"""
test_step_2b1.py – Step 2B-1 template, TODO-hiding, and layout structure tests
"""
import os
import re
import sys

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
    print("\n[1] Production mode (app.debug = False)")
    portfolio_app.app.debug = False
    with portfolio_app.app.test_client() as c:
        r = c.get("/")
        html = r.data.decode("utf-8")

    check("GET / returns 200", r.status_code == 200)
    check("Production HTML contains NO 'TODO' text", "TODO" not in html)
    check("Production HTML contains NO <mark class=\"todo-highlight\">", "todo-highlight" not in html)
    check("Production HTML has no empty <li></li>", re.search(r"<li[^>]*>\s*</li>", html) is None)
    check("Production HTML has no orphan middot before </p>", re.search(r"(?:·|&middot;)\s*</p>", html) is None)
    check("Production HTML has no orphan dash before </p>", re.search(r"(?:–|&ndash;)\s*</p>", html) is None)

    print("\n[2] Core sections & content present")
    check("Hero headline present", "Odoo ERP Specialist &amp; Python Developer" in html or "Odoo ERP Specialist & Python Developer" in html)
    check("Hero typing roles data attribute present", "Odoo Developer" in html and "ERP Implementation Specialist" in html)
    check("Stats strip has 1.4+ and 3", "1.4+" in html and "Client Implementations" in html and "Functional Domains" in html)
    check("About section has Core 48 & SLIIT", "Core 48 (Pvt) Ltd" in html and "SLIIT" in html)
    check("Skills has all 6 categories", all(
        cat in html for cat in [
            "Odoo / ERP", "Odoo Modules", "Backend &amp; Dev",
            "Cloud &amp; Networking", "Delivery &amp; Collaboration", "Tools"
        ]
    ))
    check("Experience has Associate & Intern roles",
          "Associate Software Engineer" in html and "Software Engineer Intern" in html)
    check("Certifications has all 6 titles", all(
        cert in html for cert in [
            "AWS SimuLearn: Highly Available Web Applications",
            "Programming Foundations: Databases",
            "Python for Beginners",
            "Introduction to C",
            "The Fundamentals of Digital Marketing",
            "Odoo Implementation Training (On-the-job)",
        ]
    ))
    check("Contact form has honeypot _trap", 'name="_trap"' in html)
    check("Download CV links in nav, mobile menu, hero, contact, footer (>=5)",
          html.count('href="/cv"') >= 5)
    check("No phone number (tel: or phone label) on page", "tel:" not in html.lower())

    print("\n[3] Debug mode (app.debug = True)")
    portfolio_app.app.debug = True
    with portfolio_app.app.test_client() as c:
        r_dbg = c.get("/")
        html_dbg = r_dbg.data.decode("utf-8")

    check("GET / in debug returns 200", r_dbg.status_code == 200)
    check("Debug HTML highlights TODOs with <mark class=\"todo-highlight\">",
          '<mark class="todo-highlight">TODO:' in html_dbg)
    xss_out = str(portfolio_app.render_todo("TODO: <script>alert(1)</script>"))
    check("render_todo escapes HTML before wrapping in <mark>",
          "<script>" not in xss_out and "&lt;script&gt;" in xss_out and '<mark class="todo-highlight">' in xss_out)

finally:
    portfolio_app.app.debug = orig_debug

print("\n" + "=" * 60)
passed = sum(1 for s, _ in results if s == PASS)
failed = sum(1 for s, _ in results if s == FAIL)
print(f"  Results: {passed} passed, {failed} failed out of {len(results)} checks.")
print("=" * 60)
if failed:
    sys.exit(1)
