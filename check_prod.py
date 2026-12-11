"""Start the portfolio in production mode and check its public routes."""

from __future__ import annotations

import html
import os
import re
import sys
import threading
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

os.environ.pop("FLASK_DEBUG", None)

# The deployed service has no checked-in .env file. Bypass a developer's local
# .env while checking that an unset FLASK_DEBUG results in production mode.
with patch("dotenv.load_dotenv", return_value=False):
    import app as portfolio_app

from werkzeug.serving import make_server

PHONE_RE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)")


def fetch(base_url: str, path: str) -> tuple[int, str, str]:
    try:
        with urlopen(base_url + path, timeout=5) as response:
            return (
                response.status,
                response.read().decode("utf-8", errors="replace"),
                response.headers.get_content_type(),
            )
    except HTTPError as response:
        return (
            response.code,
            response.read().decode("utf-8", errors="replace"),
            response.headers.get_content_type(),
        )


def check(label: str, condition: bool, failures: list[str]) -> None:
    status = "PASS" if condition else "FAIL"
    print(f"  {status}  {label}")
    if not condition:
        failures.append(label)


def main() -> int:
    failures: list[str] = []
    check("FLASK_DEBUG is unset and Flask debug is disabled",
          "FLASK_DEBUG" not in os.environ and not portfolio_app.app.debug, failures)
    check("Portfolio data is available", portfolio_app.DATA_READY, failures)

    server = make_server("127.0.0.1", 0, portfolio_app.app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"

    try:
        cv_path = portfolio_app.STATIC_FILES / portfolio_app.CV_FILENAME
        expected_cv_status = 200 if cv_path.is_file() else 404
        routes = [
            ("/", 200, "home"),
            ("/project/garment-hr-payroll/", 200, "project page"),
            ("/cv", expected_cv_status, "CV route"),
            ("/sitemap.xml", 200, "sitemap"),
            ("/robots.txt", 200, "robots"),
            ("/health", 404, "debug health route"),
            ("/health/mail", 404, "mail health route"),
            ("/this-route-must-not-exist", 404, "not-found route"),
        ]

        for path, expected_status, label in routes:
            status, body, content_type = fetch(base_url, path)
            check(f"{label} returns {expected_status}", status == expected_status, failures)
            if label == "CV route" and content_type == "application/pdf":
                check("CV route returns a PDF", status == 200, failures)
            else:
                visible_text = html.unescape(re.sub(
                    r"<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>|<[^>]*>",
                    " ",
                    body,
                    flags=re.IGNORECASE | re.DOTALL,
                ))
                phone_number_found = any(
                    10 <= len(re.sub(r"\D", "", match.group())) <= 15
                    for match in PHONE_RE.finditer(visible_text)
                )
                check(f"{label} contains no TODO or phone number",
                      "TODO" not in body
                      and "tel:" not in body.lower()
                      and not phone_number_found,
                      failures)
            if path == "/this-route-must-not-exist":
                check("404 page renders its branded content",
                      "Page Not Found" in body and "404" in body, failures)
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()

    print(f"\n{len(failures)} failed, {len(routes) * 2 + 3 - len(failures)} passed.")
    if failures:
        print("Failed checks: " + ", ".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
