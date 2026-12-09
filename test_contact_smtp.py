"""Verification tests for /contact, Resend delivery, fallback, and /health."""

import importlib
import json
import os
from pathlib import Path
from unittest.mock import patch

os.environ["FLASK_DEBUG"] = "1"
os.environ.setdefault("SECRET_KEY", "test-secret")

import app as portfolio_app

PASS = "PASS"
FAIL = "FAIL"
results = []


def check(label, condition):
    results.append((PASS if condition else FAIL, label))
    print(f"  {PASS if condition else FAIL}  {label}")


def reset_rate_limit(ip="127.0.0.1"):
    with portfolio_app._rate_lock:
        portfolio_app._rate_store[ip] = []


VALID_PAYLOAD = {
    "name": "Test User",
    "email": "sender@example.com",
    "message": "Hello Niduka, this is a valid test message.",
}

ENV_RESEND = {
    "RESEND_API_KEY": "re_test_secret",
    "MAIL_SENDER": "Portfolio Contact <onboarding@resend.dev>",
    "MAIL_RECIPIENT": "recipient@example.com",
}

fallback_file = portfolio_app.DATA_DIR / "messages_failed.jsonl"
had_fallback_before = fallback_file.exists()
before_content = fallback_file.read_text(encoding="utf-8") if had_fallback_before else None

try:
    print("\n[1] Resend success")
    reset_rate_limit()
    with patch.dict(os.environ, ENV_RESEND, clear=False), patch(
        "resend.Emails.send", return_value={"id": "test-id"}
    ) as mock_send:
        with portfolio_app.app.test_client() as client:
            response = client.post("/contact", json=VALID_PAYLOAD)
            body = response.get_json()

        check("Status 200 on Resend success", response.status_code == 200 and body["ok"])
        check("Resend sender is used", mock_send.call_args.args[0]["from"] == ENV_RESEND["MAIL_SENDER"])
        check("Resend recipient is used", mock_send.call_args.args[0]["to"] == [ENV_RESEND["MAIL_RECIPIENT"]])
        check("Reply-To is the sender", mock_send.call_args.args[0]["reply_to"] == VALID_PAYLOAD["email"])

    print("\n[2] Resend API failure with fallback")
    reset_rate_limit()

    class MockResendError(Exception):
        status_code = 401
        code = "validation_error"

    with patch.dict(os.environ, ENV_RESEND, clear=False), patch(
        "resend.Emails.send", side_effect=MockResendError()
    ):
        with portfolio_app.app.test_client() as client:
            response = client.post("/contact", json=VALID_PAYLOAD)
            body = response.get_json()

    check("API failure returns 502", response.status_code == 502)
    check("API failure saves fallback", body["saved"] is True)
    check("Fallback contains submitted message",
          fallback_file.exists() and "sender@example.com" in fallback_file.read_text(encoding="utf-8"))

    print("\n[3] Missing Resend configuration")
    reset_rate_limit()
    missing = {"RESEND_API_KEY": "", "MAIL_SENDER": "", "MAIL_RECIPIENT": ""}
    with patch.dict(os.environ, missing, clear=False):
        with portfolio_app.app.test_client() as client:
            response = client.post("/contact", json=VALID_PAYLOAD)
            body = response.get_json()
            health = client.get("/health/resend")

    check("Missing config returns 502", response.status_code == 502)
    check("Missing config fallback is saved", body["saved"] is True)
    check("Resend health reports not configured",
          health.status_code == 502 and health.get_json()["resend"] == "not_configured")

    print("\n[4] Validation and honeypot")
    reset_rate_limit()
    with patch.dict(os.environ, ENV_RESEND, clear=False):
        with portfolio_app.app.test_client() as client:
            invalid = client.post("/contact", json={"name": "", "email": "bad", "message": "hi"})
            honeypot = client.post("/contact", json=dict(VALID_PAYLOAD, _trap="bot"))

    check("Validation error returns 400", invalid.status_code == 400)
    check("Honeypot silently returns 200", honeypot.status_code == 200)

    print("\n[5] Health and production debug gate")
    with patch.dict(os.environ, ENV_RESEND, clear=False):
        with portfolio_app.app.test_client() as client:
            resend_health = client.get("/health/resend")
        check("Resend health returns configured", resend_health.status_code == 200)

    original_debug = portfolio_app.app.debug
    try:
        portfolio_app.app.debug = False
        with portfolio_app.app.test_client() as client:
            check("/health/resend is hidden in production", client.get("/health/resend").status_code == 404)
    finally:
        portfolio_app.app.debug = original_debug

finally:
    if had_fallback_before and before_content is not None:
        fallback_file.write_text(before_content, encoding="utf-8")
    elif fallback_file.exists():
        fallback_file.unlink()

print("\n" + "=" * 60)
passed = sum(1 for status, _ in results if status == PASS)
failed = sum(1 for status, _ in results if status == FAIL)
print(f"  Results: {passed} passed, {failed} failed out of {len(results)} checks.")
print("=" * 60)
if failed:
    raise SystemExit(1)
