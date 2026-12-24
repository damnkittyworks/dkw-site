"""Run from the repository root after npm run build.
Use a Python virtual environment with playwright installed and run playwright install chromium.
Install the scanner locally with npm install --no-save --package-lock=false axe-core@4.10.3
Then run python tests/accessibility.py. No production dependencies or hosted services.

Follow up with VoiceOver/Safari, actual 200% and 400% zoom, forced colors,
reading order, photo descriptions and keyboard focus visibility on the preview.
Automated checks cover only part of WCAG 2.2 AA.
"""
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path("_site")
AXE = Path("node_modules/axe-core/axe.min.js")
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
SPACING = """
* { letter-spacing: .12em !important; word-spacing: .16em !important;
    line-height: 1.5 !important; }
p { margin-bottom: 2em !important; }
"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def check(page, url, theme, width):
    label = f"{url} {theme} {width}px"
    page.emulate_media(color_scheme=theme)
    page.set_viewport_size({"width": width, "height": 600})
    page.goto(url)
    for link in ["/privacy/", "/accessibility/", "/experiments/"]:
        target = page.locator(f'footer a[href="{link}"]')
        assert target.count() == 1 and target.is_visible(), (label, link)
        assert (ROOT / link.strip("/") / "index.html").is_file(), link
    page.evaluate("document.fonts.ready")
    page.keyboard.press("Tab")
    assert page.locator(".skip-link:focus").count(), label
    page.keyboard.press("Enter")
    page.locator("main:focus").wait_for(timeout=2000)
    for summary in page.locator("summary").all():
        summary.focus()
        summary.press("Space")
        assert summary.evaluate("el => el.parentElement.open"), label
        summary.press("Enter")
        assert summary.evaluate("el => !el.parentElement.open"), label
    for link in page.locator('main a[href^="#"]').all():
        link.press("Enter")
        assert page.evaluate("document.activeElement.id === location.hash.slice(1)"), label
    page.add_script_tag(path=str(AXE))
    for expanded in [False, True] if page.locator("details").count() else [False]:
        page.evaluate("v => document.querySelectorAll('details').forEach(d => d.open=v)", expanded)
        page.evaluate("document.fonts.ready")
        issues = page.evaluate("""async tags => {
          const result = await axe.run({runOnly: {type: 'tag', values: tags}});
          return result.violations.map(v => [v.id, v.nodes.map(n => n.target)]);
        }""", TAGS)
        assert not issues, (label, expanded, issues)
    for style in ["/* default */", SPACING, "html { font-size: 200% !important; }"]:
        sheet = page.add_style_tag(content=style)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (label, style)
        sheet.evaluate("el => el.remove()")
    print("Passed", label)


def main():
    pages = sorted(ROOT.rglob("*.html"))
    if not pages or not AXE.exists():
        raise SystemExit("Build the site and install axe-core first.")
    handler = partial(QuietHandler, directory=str(ROOT))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        for path in pages:
            url = f"http://127.0.0.1:{server.server_port}/{path.relative_to(ROOT).as_posix()}"
            for theme in ["light", "dark"]:
                for width in [320, 1280]:
                    check(page, url, theme, width)
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
