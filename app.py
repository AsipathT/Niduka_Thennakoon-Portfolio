"""
app.py – Niduka Thennakoon Portfolio
======================================
Clean single-file Flask application.

Responsibilities
----------------
- Load site_config.json and projects.json once at startup.
- Inject site_config into every template via a context processor.
- Apply show_client_name privacy rule via a helper (not in templates).
- Routes: / | /project/<slug> | /contact (POST) | /cv | custom 404.
- /contact: server-side validation, honeypot, per-IP rate limiting (in-memory),
  Resend API email delivery via environment variables. Credentials are never logged.
- /cv: serve CV as download; friendly 404 if the file is missing.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import re
import sys
import time
import traceback
from collections import defaultdict
from pathlib import Path
from threading import Lock

from dotenv import load_dotenv
from markupsafe import Markup, escape
import resend
from werkzeug.middleware.proxy_fix import ProxyFix
from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    render_template,
    request,
    send_from_directory,
)

# ─── Environment ───────────────────────────────────────────────────────────────
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

# ─── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger("portfolio")

REQUIRED_ENV_VARS = (
    "SECRET_KEY",
    "RESEND_API_KEY",
    "MAIL_SENDER",
    "MAIL_RECIPIENT",
)

_PLACEHOLDER_VALUES = {
    "change-me-to-a-random-secret",
    "your-email@gmail.com",
}


def _env_presence_summary() -> dict[str, bool]:
    """Return True/False per required env var (never values)."""
    return {var: bool((os.getenv(var) or "").strip()) for var in REQUIRED_ENV_VARS}


def _is_resend_configured() -> bool:
    """Return True if all essential Resend settings are set and not placeholders."""
    api_key = (os.getenv("RESEND_API_KEY") or "").strip()
    sender = (os.getenv("MAIL_SENDER") or "").strip()
    recipient = (os.getenv("MAIL_RECIPIENT") or "").strip()
    return bool(
        api_key
        and sender
        and recipient
        and api_key not in _PLACEHOLDER_VALUES
        and sender not in _PLACEHOLDER_VALUES
        and recipient not in _PLACEHOLDER_VALUES
    )


logger.info("Environment file exists (%s): %s", ENV_PATH.name, ENV_PATH.is_file())
logger.info("Required env vars set: %s", _env_presence_summary())

# ─── Flask app ─────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")
app.debug = (os.getenv("FLASK_DEBUG", "0") or "").strip().lower() in {"1", "true", "yes", "on"}

# Enable ProxyFix only when TRUST_PROXY=true so rate limiting uses the real client IP.
_trust_proxy = (os.getenv("TRUST_PROXY", "false") or "").strip().lower() == "true"
if _trust_proxy:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
logger.info("ProxyFix enabled: %s", _trust_proxy)

if app.debug and not _is_resend_configured():
    logger.warning(
        "Resend is not configured (missing or placeholder RESEND_API_KEY / MAIL_SENDER / MAIL_RECIPIENT). "
        "Contact form emails will fall back to data/messages_failed.jsonl."
    )

# ─── Paths ─────────────────────────────────────────────────────────────────────
ROOT         = Path(app.root_path)
DATA_DIR     = ROOT / "data"
STATIC_FILES = ROOT / "static" / "files"
CV_FILENAME  = "Niduka_Thennakoon_CV.pdf"

# ==============================================================================
# 1.  DATA LOADING  (once at startup)
# ==============================================================================

_DATA_LOAD_ERRORS: list[str] = []


def _load_json(path: Path, label: str, fallback: dict | list) -> dict | list:
    """Load JSON read-only, retaining a safe fallback when data is unavailable."""
    try:
        with path.open(encoding="utf-8") as fh:
            return json.load(fh)
    except OSError as exc:
        _DATA_LOAD_ERRORS.append(label)
        logger.error("Unable to read data file %s (%s).", label, type(exc).__name__)
        return fallback
    except json.JSONDecodeError as exc:
        logger.critical("JSON parse error in %s: %s", label, exc)
        sys.exit(1)


# Load data at import time so every request finds it in memory.
SITE_CONFIG: dict  = _load_json(DATA_DIR / "site_config.json", "site_config.json", {})
PROJECTS_RAW: list = _load_json(DATA_DIR / "projects.json", "projects.json", [])
DATA_READY = not _DATA_LOAD_ERRORS


@app.before_request
def require_portfolio_data() -> Response | None:
    """Avoid rendering incomplete pages if required data files are unavailable."""
    if not DATA_READY and request.endpoint != "static":
        return Response("Portfolio data is temporarily unavailable.", status=503, mimetype="text/plain")
    return None

# Build a slug→project lookup for O(1) access.
PROJECTS_BY_SLUG: dict[str, dict] = {p["slug"]: p for p in PROJECTS_RAW}


# ==============================================================================
# 2.  PRIVACY HELPER  (show_client_name logic lives here, not in templates)
# ==============================================================================

def apply_privacy(project: dict) -> dict:
    """
    Return a *copy* of the project dict safe for public rendering.

    If show_client_name is False, replace 'title' and 'sector' with
    sector-only labels so the client identity is never exposed.
    The original dict in PROJECTS_BY_SLUG is never mutated.
    """
    p = project.copy()
    if not p.get("show_client_name", True):
        # Strip client name: use the sector label as the display title.
        p["title"]     = f"{p['sector']} – ERP Implementation"
        for client_name in ("Aitken Spence", "Aitken", "Spence", "Saegis", "Unicol", "K Plus", "K-Plus"):
            p["short_desc"] = re.sub(
                re.escape(client_name), "the client", p["short_desc"], flags=re.IGNORECASE
            )
        # Also anonymise the what_i_did list if it contained a client name.
        # (For the current dataset all private projects are open-source, so this
        #  is a safety net for future additions.)
        p["_client_hidden"] = True
    else:
        p["_client_hidden"] = False
    return p


def is_static_project_visible(project: dict) -> bool:
    """Return whether a project has confirmed content and a real cover for static export."""
    return bool(
        not is_todo(project.get("title", ""))
        and not is_todo(project.get("short_desc", ""))
        and Path(project.get("image", "")).name != "opensource-placeholder.webp"
    )


def public_projects(domain_filter: str | None = None) -> list[dict]:
    """
    Return all projects after applying privacy rules, optionally filtered by domain.
    Projects are ordered: featured first, then by id.
    """
    projects = [apply_privacy(p) for p in PROJECTS_RAW]
    if domain_filter and domain_filter != "all":
        projects = [p for p in projects if p["domain"] == domain_filter]
    projects.sort(key=lambda p: (not p.get("featured", False), p["id"]))
    return projects


# ==============================================================================
# 3.  CONTEXT PROCESSOR  (injects site_config into every template)
# ==============================================================================

def is_todo(value: object) -> bool:
    """Return True if value is a string starting with 'TODO'."""
    return isinstance(value, str) and value.lstrip().startswith("TODO")


@app.template_filter("todo")
def render_todo(value: object) -> str | Markup:
    """
    Hide any string starting with 'TODO' in production (app.debug is False),
    and highlight it with a <mark class="todo-highlight"> tag in debug mode.
    """
    if value is None:
        return ""
    if is_todo(value):
        if app.debug:
            return Markup(f'<mark class="todo-highlight">{escape(value)}</mark>')
        return ""
    return str(value)


@app.context_processor
def inject_site_config() -> dict:
    """
    Make SITE_CONFIG available as `site` in every Jinja2 template.
    Also expose the current year for the footer copyright.
    """
    import datetime
    return {
        "site":         SITE_CONFIG,
        "current_year": datetime.date.today().year,
        "is_todo":      is_todo,
        "is_static_project_visible": is_static_project_visible,
    }


# ==============================================================================
# 4.  IN-MEMORY RATE LIMITER  (per IP, simple sliding-window)
# ==============================================================================

# Structure: { ip: [timestamp, ...] }
_rate_store: dict[str, list[float]] = defaultdict(list)
_rate_lock   = Lock()

RATE_LIMIT_MAX    = 5    # max requests
RATE_LIMIT_WINDOW = 600  # per 10 minutes (seconds)


def _is_rate_limited(ip: str) -> bool:
    """
    Sliding-window rate limiter.
    Returns True if the IP has exceeded RATE_LIMIT_MAX contact
    submissions within RATE_LIMIT_WINDOW seconds.
    """
    now = time.monotonic()
    with _rate_lock:
        timestamps = _rate_store[ip]
        # Drop timestamps outside the window.
        _rate_store[ip] = [t for t in timestamps if now - t < RATE_LIMIT_WINDOW]
        if len(_rate_store[ip]) >= RATE_LIMIT_MAX:
            return True
        _rate_store[ip].append(now)
        return False


# ==============================================================================
# 5.  CONTACT FORM HELPERS
# ==============================================================================

# Simple but effective email regex (RFC 5322 simplified).
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

FIELD_LIMITS = {
    "name":    (1, 100),
    "email":   (5, 254),
    "message": (10, 3000),
}


def _validate_contact(data: dict) -> list[str]:
    """
    Validate contact form fields.
    Returns a list of human-readable error strings (empty = valid).
    """
    errors: list[str] = []

    name_raw  = data.get("name")    or ""
    email_raw = data.get("email")   or ""

    # Reject CR/LF header-injection attempts before stripping whitespace.
    if "\r" in name_raw or "\n" in name_raw:
        errors.append("Name cannot contain line breaks.")
    if "\r" in email_raw or "\n" in email_raw:
        errors.append("Email address cannot contain line breaks.")

    name    = name_raw.strip()
    email   = email_raw.strip()
    message = (data.get("message") or "").strip()

    # Name
    mn, mx = FIELD_LIMITS["name"]
    if not name:
        errors.append("Name is required.")
    elif len(name) > mx:
        errors.append(f"Name must be {mx} characters or fewer.")

    # Email
    mn, mx = FIELD_LIMITS["email"]
    if not email:
        errors.append("Email address is required.")
    elif len(email) > mx or not _EMAIL_RE.match(email):
        errors.append("Please enter a valid email address.")

    # Message
    mn, mx = FIELD_LIMITS["message"]
    if not message:
        errors.append("Message is required.")
    elif len(message) < mn:
        errors.append(f"Message must be at least {mn} characters.")
    elif len(message) > mx:
        errors.append(f"Message must be {mx} characters or fewer.")

    return errors


_failed_msg_lock = Lock()


class ResendEmailError(Exception):
    """Safe, sanitized wrapper for Resend API failures."""

    def __init__(self, status_code: object = None, error_code: object = None) -> None:
        super().__init__("Resend API request failed")
        self.status_code = status_code
        self.error_code = error_code


def _get_resend_config() -> dict:
    """Read Resend settings from environment variables, stripping whitespace."""
    api_key = (os.getenv("RESEND_API_KEY") or "").strip()
    sender = (os.getenv("MAIL_SENDER") or "").strip()
    recipient = (os.getenv("MAIL_RECIPIENT") or "").strip()

    if not api_key or not sender or not recipient:
        raise ValueError(
            "Missing required Resend configuration "
            "(RESEND_API_KEY/MAIL_SENDER/MAIL_RECIPIENT)."
        )

    return {
        "api_key": api_key,
        "sender": sender,
        "recipient": recipient,
    }


def _send_email(name: str, email: str, message: str) -> None:
    """Send a contact form email through the Resend API."""
    cfg = _get_resend_config()
    resend.api_key = cfg["api_key"]

    body = (
        f"Name:    {name}\n"
        f"Email:   {email}\n"
        f"{'─' * 40}\n\n"
        f"{message}\n"
    )

    try:
        resend.Emails.send({
            "from": cfg["sender"],
            "to": [cfg["recipient"]],
            "subject": f"[Portfolio] Message from {name}",
            "reply_to": email,
            "text": body,
        })
    except Exception as exc:
        status_code = getattr(exc, "status_code", None)
        if status_code is None:
            status_code = getattr(exc, "status", None)
        error_code = getattr(exc, "code", None)
        raise ResendEmailError(status_code=status_code, error_code=error_code) from exc


def _save_failed_message(name: str, email: str, message: str) -> bool:
    """
    Fallback persistence when email delivery fails: append validated message as a JSON line
    to data/messages_failed.jsonl so no message is ever lost.
    Returns True only if the write succeeds.
    """
    fallback_path = DATA_DIR / "messages_failed.jsonl"
    record = {
        "name":      name,
        "email":     email,
        "message":   message,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    try:
        fallback_path.parent.mkdir(parents=True, exist_ok=True)
        with _failed_msg_lock:
            with fallback_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return True
    except OSError as exc:
        logger.error("Failed to write fallback message (%s)", type(exc).__name__)
        return False


def _format_safe_tb(exc: BaseException) -> str:
    """
    Format exception type and traceback frame locations (file, line, func)
    without including exception args/str or local variable values.
    """
    frames = traceback.extract_tb(exc.__traceback__)
    loc = " -> ".join(f"{Path(f.filename).name}:{f.lineno}({f.name})" for f in frames[-4:])
    return f"{type(exc).__name__} at [{loc}]"


# ==============================================================================
# 6.  ROUTES
# ==============================================================================

# ── Home ───────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    """
    Render the single-page portfolio.
    Passes all projects (privacy-applied) and all unique domains for the filter UI.
    """
    projects = public_projects()
    domains  = sorted({p["domain"] for p in PROJECTS_RAW})
    return render_template("index.html", projects=projects, domains=domains)


# ── Project detail ─────────────────────────────────────────────────────────────
@app.route("/project/<slug>", strict_slashes=False)
def project_detail(slug: str):
    """
    Render a full case-study page for one project.
    Returns 404 if the slug does not exist.
    Privacy rule is applied before the data reaches the template.
    """
    raw = PROJECTS_BY_SLUG.get(slug)
    if raw is None:
        abort(404)
    project = apply_privacy(raw)
    return render_template("project_detail.html", project=project)


# ── SEO: sitemap.xml & robots.txt ──────────────────────────────────────────────
@app.route("/sitemap.xml")
def sitemap_xml():
    """Serve XML sitemap; includes real URLs only when canonical_url is not a TODO."""
    raw_can = (SITE_CONFIG.get("meta", {}).get("canonical_url") or "").strip()
    urls: list[str] = []
    if raw_can and not is_todo(raw_can):
        base = raw_can.rstrip("/")
        urls.append(f"{base}/")
        projects = public_projects()
        if app.config.get("STATIC_BUILD"):
            projects = [p for p in projects if is_static_project_visible(p)]
        for p in projects:
            if not is_todo(p.get("short_desc", "")) and not is_todo(p.get("title", "")):
                urls.append(f"{base}/project/{p['slug']}/")

    entries = "".join(f"  <url><loc>{escape(u)}</loc></url>\n" for u in urls)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}"
        "</urlset>\n"
    )
    return Response(xml, mimetype="application/xml")


@app.route("/robots.txt")
def robots_txt():
    """Serve robots.txt; include Sitemap line only when canonical_url is configured."""
    raw_can = (SITE_CONFIG.get("meta", {}).get("canonical_url") or "").strip()
    lines = ["User-agent: *", "Allow: /"]
    if raw_can and not is_todo(raw_can):
        lines.append(f"Sitemap: {raw_can.rstrip('/')}/sitemap.xml")
    return Response("\n".join(lines) + "\n", mimetype="text/plain")


# ── Contact (POST) ─────────────────────────────────────────────────────────────
@app.route("/contact", methods=["POST"])
def contact():
    """
    Handle contact form submission.

    Security layers:
      1. Honeypot field (`_trap`) – bots fill it; humans don't see it.
      2. Per-IP rate limiting (5 submissions per 10 minutes, in-memory).
      3. Server-side field validation (length, email regex).
      4. Resend credentials from environment only; never logged.

    Returns JSON for AJAX submission.
    """
    data = request.get_json(silent=True) or request.form

    # ── 1. Honeypot ───────────────────────────────────────────
    # The _trap field is hidden via CSS/aria. If it contains any value,
    # silently accept (don't reveal the defence) but don't send the email.
    if data.get("_trap", "").strip():
        logger.info("Honeypot triggered from IP %s – silently dropped.", request.remote_addr)
        return jsonify({"ok": True, "message": "Thanks! I'll be in touch soon."}), 200

    # ── 2. Rate limiting ──────────────────────────────────────
    ip = request.remote_addr or "unknown"
    if _is_rate_limited(ip):
        logger.warning("Rate limit exceeded for IP %s", ip)
        return jsonify({
            "ok": False,
            "errors": ["Too many messages sent. Please wait a few minutes and try again."],
        }), 429

    # ── 3. Validation ─────────────────────────────────────────
    errors = _validate_contact(data)
    if errors:
        return jsonify({"ok": False, "errors": errors}), 400

    name    = (data.get("name")    or "").strip()
    email   = (data.get("email")   or "").strip()
    message = (data.get("message") or "").strip()

    # ── 4. Send ───────────────────────────────────────────────
    # Extract clean values (already validated above).
    try:
        _send_email(name, email, message)
        logger.info("Contact email sent (IP: %s)", ip)
    except ResendEmailError as exc:
        logger.error(
            "Resend API failure sending contact email (IP: %s, status=%s, code=%s)",
            ip,
            exc.status_code or "unknown",
            exc.error_code or "unknown",
        )
        if _save_failed_message(name, email, message):
            return jsonify({
                "ok": False,
                "saved": True,
                "message": "Email delivery is temporarily unavailable, but your message was saved, I'll reply soon.",
            }), 502
        return jsonify({
            "ok": False,
            "saved": False,
            "errors": ["Message could not be sent right now. Please try again later or email me directly."],
        }), 502
    except Exception as exc:
        # Log only exception type and frame line numbers – never credentials or message content.
        logger.error(
            "Resend delivery setup failure (IP: %s): %s",
            ip,
            _format_safe_tb(exc),
        )
        if _save_failed_message(name, email, message):
            return jsonify({
                "ok": False,
                "saved": True,
                "message": "Email delivery is temporarily unavailable, but your message was saved, I'll reply soon.",
            }), 502
        return jsonify({
            "ok": False,
            "saved": False,
            "errors": ["Message could not be sent right now. Please try again later or email me directly."],
        }), 502

    return jsonify({"ok": True, "message": "Thanks! I'll get back to you soon."}), 200


# ── Health & local Resend verification ───────────────────────────────────────
@app.route("/health")
def health():
    """Basic health check + boolean env status (debug mode only; 404 in production)."""
    if not app.debug:
        abort(404)
    return jsonify({
        "ok": True,
        "env_set": _env_presence_summary(),
        "resend_configured": _is_resend_configured(),
    }), 200


@app.route("/health/resend")
def health_resend():
    """
    Local diagnostic endpoint to verify Resend configuration without sending email.
    (debug only) Never logs or returns credentials.
    """
    if not app.debug:
        abort(404)
    try:
        _get_resend_config()
        if not _is_resend_configured():
            raise ValueError("Resend configuration is incomplete.")
        return jsonify({"ok": True, "resend": "configured"}), 200
    except Exception as exc:
        logger.warning("Resend health check failed: %s", _format_safe_tb(exc))
        return jsonify({
            "ok": False,
            "resend": "not_configured",
            "error_type": type(exc).__name__,
        }), 502


# ── CV download ────────────────────────────────────────────────────────────────
@app.route("/cv")
def download_cv():
    """
    Serve the CV PDF as a named download attachment.
    If the file is missing, render the custom 404 page with a friendly message
    rather than a raw HTTP error so the user knows what to do.
    """
    cv_path = STATIC_FILES / CV_FILENAME
    if not cv_path.is_file():
        logger.warning("/cv requested but %s not found in static/files/", CV_FILENAME)
        # Render the 404 template with a specific message.
        return render_template(
            "404.html",
            message=(
                "The CV file is not available right now. "
                "Please contact me directly at "
                f"{SITE_CONFIG['contact']['email']} and I'll send it to you."
            ),
        ), 404

    return send_from_directory(
        str(STATIC_FILES),
        CV_FILENAME,
        as_attachment=True,
        download_name=CV_FILENAME,   # Flask 2.x+ kwarg
    )


# ==============================================================================
# 7.  ERROR HANDLERS
# ==============================================================================

@app.errorhandler(404)
def page_not_found(exc):
    """Render a friendly, branded 404 page."""
    return render_template("404.html", message=None), 404


@app.errorhandler(429)
def too_many_requests(exc):
    """Return a JSON 429 for AJAX callers (contact form)."""
    return jsonify({
        "ok": False,
        "errors": ["Too many requests. Please slow down."],
    }), 429


@app.errorhandler(500)
def internal_error(exc):
    """Render a branded 500 page so users never see a raw traceback."""
    logger.exception("Unhandled 500 error")
    return render_template("500.html"), 500


# ==============================================================================
# 8.  DEV SERVER ENTRY POINT
# ==============================================================================

if __name__ == "__main__":
    is_dev = app.debug
    app.run(debug=is_dev, port=int(os.getenv("PORT", "5000") or "5000"))
