"""Build and validate the static portfolio output."""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

from app import (
    SITE_CONFIG,
    app,
    is_static_project_visible,
    public_projects,
)


ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build"
STATIC_DIR = ROOT / "static"
FORBIDDEN_CLIENT_NAMES = (
    "saegis",
    "unicol",
    "aitken",
    "spence",
    "k plus",
    "k-plus",
)
FORBIDDEN_HIDDEN_CONTENT = (
    "bank management system",
    "figma ui/ux project",
    "open-source placeholder",
    "opensource-placeholder",
)
LOCAL_REFERENCE_RE = re.compile(
    r"""(?:href|src|content)=["']([^"'#]+)|url\(["']?([^)"']+)["']?\)""",
    re.IGNORECASE,
)
ATTRIBUTE_RE = re.compile(r"""(?:href|src)=["']([^"']+)["']""", re.IGNORECASE)
TEXT_EXTENSIONS = {".html", ".xml", ".txt", ".json", ".js", ".css", ".svg"}
CV_STATIC_PATH = "/static/files/Niduka_Thennakoon_CV.pdf"


def write_page(relative_path: str, body: bytes) -> None:
    destination = BUILD_DIR / relative_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(body)


def rewrite_static_links(body: bytes) -> bytes:
    html = body.decode("utf-8")
    return html.replace('href="/cv"', f'href="{CV_STATIC_PATH}"').encode("utf-8")


def static_target(reference: str, source_page: Path) -> Path | None:
    """Resolve a local URL to its static output file, including directory indexes."""
    parsed = urlsplit(reference)
    if parsed.scheme or parsed.netloc:
        return None

    url_path = parsed.path
    if not url_path:
        return source_page
    if url_path.startswith("/"):
        target = BUILD_DIR / url_path.lstrip("/")
    else:
        target = source_page.parent / url_path

    if target.is_dir() or url_path.endswith("/"):
        return target / "index.html"
    if not target.suffix:
        directory_index = target / "index.html"
        if directory_index.is_file():
            return directory_index
    return target


def copy_referenced_assets(html_files: list[Path], failures: list[str]) -> None:
    """Copy only static assets referenced by generated pages or their stylesheet."""
    references: set[str] = set()
    for html_file in html_files:
        text = html_file.read_text(encoding="utf-8")
        for match in LOCAL_REFERENCE_RE.finditer(text):
            reference = next((value for value in match.groups() if value), "")
            if reference.startswith("/static/"):
                references.add(reference)

    css_reference_re = re.compile(r"""url\(["']?([^)"']+)["']?\)""", re.IGNORECASE)
    for reference in list(references):
        if not reference.endswith(".css"):
            continue
        source_css = STATIC_DIR / reference.removeprefix("/static/")
        if not source_css.is_file():
            failures.append(f"Referenced stylesheet is missing: {reference}")
            continue
        css_text = source_css.read_text(encoding="utf-8")
        for match in css_reference_re.finditer(css_text):
            asset = match.group(1).strip()
            if asset.startswith("/static/"):
                references.add(asset)
            elif not urlsplit(asset).scheme and not asset.startswith("data:"):
                resolved = (Path("/static") / Path(reference).parent / asset).as_posix()
                references.add(re.sub(r"/static/(?:\.\./)+", "/static/", resolved))

    for reference in sorted(references):
        source = STATIC_DIR / reference.removeprefix("/static/")
        destination = BUILD_DIR / reference.lstrip("/")
        if not source.is_file():
            failures.append(f"Referenced static asset does not exist: {reference}")
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def verify_internal_references(html_files: list[Path], failures: list[str]) -> None:
    for html_file in html_files:
        text = html_file.read_text(encoding="utf-8")
        for match in ATTRIBUTE_RE.finditer(text):
            reference = match.group(1).strip()
            if reference.startswith(("mailto:", "tel:", "http:", "https:", "data:", "javascript:")):
                continue
            target = static_target(reference, html_file)
            if target is not None and not target.is_file():
                failures.append(
                    f"Broken static link in {html_file.relative_to(BUILD_DIR)}: {reference}"
                )
            elif target is not None and urlsplit(reference).fragment and target.suffix == ".html":
                target_html = target.read_text(encoding="utf-8")
                fragment = urlsplit(reference).fragment
                if not re.search(
                    rf"""(?:id|name)=["']{re.escape(fragment)}["']""",
                    target_html,
                ):
                    failures.append(
                        f"Broken static fragment in {html_file.relative_to(BUILD_DIR)}: {reference}"
                    )


def scan_for_client_names(failures: list[str]) -> None:
    for path in BUILD_DIR.rglob("*"):
        relative = path.relative_to(BUILD_DIR).as_posix()
        if any(name in relative.casefold() for name in FORBIDDEN_CLIENT_NAMES):
            failures.append(f"Client name appears in build path: {relative}")
        if any(name in relative.casefold() for name in FORBIDDEN_HIDDEN_CONTENT):
            failures.append(f"Hidden project content appears in build path: {relative}")
        if not path.is_file() or path.suffix.casefold() not in TEXT_EXTENSIONS:
            continue
        content = path.read_text(encoding="utf-8", errors="replace").casefold()
        for client_name in FORBIDDEN_CLIENT_NAMES:
            if client_name in content:
                failures.append(
                    f"Client name '{client_name}' appears in {relative}"
                )
                break
        for hidden_content in FORBIDDEN_HIDDEN_CONTENT:
            if hidden_content in content:
                failures.append(
                    f"Hidden project content '{hidden_content}' appears in {relative}"
                )
                break


def main() -> int:
    failures: list[str] = []
    previous_debug = app.debug
    previous_static_mode = app.config.get("STATIC_BUILD")
    app.debug = False
    app.config["STATIC_BUILD"] = True

    try:
        if BUILD_DIR.exists():
            shutil.rmtree(BUILD_DIR)
        BUILD_DIR.mkdir(parents=True)

        visible_projects = [p for p in public_projects() if is_static_project_visible(p)]
        routes = [("/", "index.html")]
        routes.extend(
            (f"/project/{project['slug']}", f"project/{project['slug']}/index.html")
            for project in visible_projects
        )

        with app.test_client() as client:
            for route, output in routes:
                response = client.get(route)
                if response.status_code != 200:
                    failures.append(f"{route} returned {response.status_code}")
                    continue
                write_page(output, rewrite_static_links(response.data))

            for route, output in (
                ("/404-static-check", "404.html"),
                ("/robots.txt", "robots.txt"),
                ("/sitemap.xml", "sitemap.xml"),
            ):
                response = client.get(route)
                if response.status_code not in {200, 404}:
                    failures.append(f"{route} returned {response.status_code}")
                write_page(output, rewrite_static_links(response.data))

        html_files = list(BUILD_DIR.rglob("*.html"))
        copy_referenced_assets(html_files, failures)
        verify_internal_references(html_files, failures)

        index = BUILD_DIR / "index.html"
        if not index.is_file():
            failures.append("build/index.html was not created")
        else:
            html = index.read_text(encoding="utf-8")
            contact = SITE_CONFIG["contact"]
            key = str(contact.get("form_access_key") or "").strip()
            endpoint = str(contact.get("form_endpoint") or "").strip()
            key_available = bool(key) and not key.upper().startswith("TODO")

            if key_available:
                if 'action="https://api.web3forms.com/submit"' not in html:
                    failures.append("static form action is missing or incorrect")
                if 'name="access_key"' not in html or 'name="botcheck"' not in html:
                    failures.append("static form hidden fields are missing")
                if 'fetch(form.action' not in (STATIC_DIR / "js" / "main.js").read_text(encoding="utf-8"):
                    failures.append("static form JavaScript does not POST to the form action")
            elif 'id="contact-form"' in html:
                failures.append("contact form was not hidden for an unavailable key")

            if endpoint != "https://api.web3forms.com/submit":
                failures.append("contact.form_endpoint is not the Web3Forms endpoint")
            app_source = (ROOT / "app.py").read_text(encoding="utf-8")
            if key and key in app_source:
                failures.append("Web3Forms access key was found in app.py")

        not_found_page = BUILD_DIR / "404.html"
        if not not_found_page.is_file():
            failures.append("build/404.html was not created")
        elif "Page Not Found" not in not_found_page.read_text(encoding="utf-8"):
            failures.append("build/404.html does not use the custom not-found template")
        for output in ("robots.txt", "sitemap.xml"):
            if not (BUILD_DIR / output).is_file():
                failures.append(f"build/{output} was not created")

        forbidden_project_slugs = {
            "bank-management-system",
            "figma-ui-ux-project",
            "product-manufacturing-erp",
        }
        for slug in forbidden_project_slugs:
            if (BUILD_DIR / "project" / slug).exists():
                failures.append(f"Hidden project was included in the build: {slug}")
        forbidden_assets = (
            "static/images/projects/covers/bank-management-system.svg",
            "static/images/projects/covers/figma-ui-ux-project.svg",
            "static/images/projects/opensource-placeholder.webp",
            "static/images/placeholder-avatar.jpg",
            "static/images/profile.jpg",
        )
        for asset in forbidden_assets:
            if (BUILD_DIR / asset).exists():
                failures.append(f"Hidden or duplicate image was included in the build: {asset}")

        canonical_url = str(SITE_CONFIG.get("meta", {}).get("canonical_url") or "").strip()
        if not canonical_url or canonical_url.upper().startswith("TODO"):
            for html_file in html_files:
                html = html_file.read_text(encoding="utf-8")
                if 'rel="canonical"' in html or 'property="og:url"' in html:
                    failures.append("Canonical tags must be omitted for a TODO canonical_url")
                    break
            sitemap = (BUILD_DIR / "sitemap.xml").read_text(encoding="utf-8")
            if "<loc>" in sitemap:
                failures.append("Sitemap URLs must be omitted for a TODO canonical_url")
        else:
            if 'rel="canonical"' not in index.read_text(encoding="utf-8"):
                failures.append("Canonical link is missing for a configured canonical_url")
            sitemap = (BUILD_DIR / "sitemap.xml").read_text(encoding="utf-8")
            if "<loc>" in sitemap and not re.search(r"<loc>[^<]+/</loc>", sitemap):
                failures.append("Static sitemap project URLs must end with a slash")

        scan_for_client_names(failures)
    finally:
        app.debug = previous_debug
        if previous_static_mode is None:
            app.config.pop("STATIC_BUILD", None)
        else:
            app.config["STATIC_BUILD"] = previous_static_mode

    return print_failures(failures)


def print_failures(failures: list[str]) -> int:
    if failures:
        print("Build failed:")
        for failure in failures:
            print(f"  - {failure}")
        return 1

    print(f"Static build created successfully in {BUILD_DIR}")
    print("  - Hidden projects and unreferenced assets excluded")
    print("  - Internal links, trailing slashes, 404, robots, and sitemap verified")
    print("  - Client-name scan passed")
    print("  - Web3Forms setup preserved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
