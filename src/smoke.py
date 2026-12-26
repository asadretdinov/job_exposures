"""Headless smoke test: drive index.html through a scripted session in Edge.

The page is copied to ``src/out/smoke.html`` with ``smoke_harness.js`` appended,
then rendered with ``msedge --headless=new --dump-dom``.  The harness writes its
findings into ``<pre id="testout">`` which is read back from the dumped DOM.
"""

from __future__ import annotations

import html as html_lib
import os
import re
import subprocess
import sys
import tempfile

from sources import ROOT

PAGE = os.path.join(ROOT, "index.html")
HARNESS = os.path.join(ROOT, "src", "smoke_harness.js")
SCRATCH = os.path.join(tempfile.gettempdir(), "je_smoke.html")

# Headless Edge refuses to go below ~496 px of window width, so the narrow
# viewports are rendered as iframes inside a wide probe page instead.
NARROW_WIDTHS = (320, 360, 430, 768)

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def find_edge() -> str | None:
    for path in EDGE_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


def narrow_probe(edge: str) -> int:
    """Render index.html in 320/360/430/768 px iframes and check for overflow."""
    url = "file:///" + PAGE.replace("\\", "/")
    frames = "".join(
        '<iframe class="f" data-w="{w}" src="{url}" '
        'style="width:{w}px;height:800px;border:1px solid #ccc"></iframe>'.format(w=w, url=url)
        for w in NARROW_WIDTHS
    )
    probe = (
        '<!doctype html><meta charset="utf-8"><body style="margin:0">' + frames +
        '<pre id="probe" style="display:none"></pre>\n<script>\n'
        "setTimeout(function () {\n"
        "  var out = [];\n"
        "  Array.prototype.forEach.call(document.querySelectorAll('iframe.f'), function (f) {\n"
        "    try {\n"
        "      var d = f.contentDocument;\n"
        "      var id = Number(f.getAttribute('data-w'));\n"
        "      var item = d.querySelector('#list .item[data-code]');\n"
        "      if (item) {\n"
        "        item.click();\n"
        "        var b = d.querySelector('#dBody [data-toggle-tasks]');\n"
        "        if (b) b.click();\n"
        "        var about = d.querySelector('#aboutBox');\n"
        "        if (about) about.open = true;\n"
        "      }\n"
        "      var width = d.documentElement.scrollWidth;\n"
        "      out.push(id + ' scrollWidth=' + width + (width > id + 1 ? ' OVERFLOW' : ''));\n"
        "    } catch (e) { out.push(f.getAttribute('data-w') + ' ERROR ' + e); }\n"
        "  });\n"
        "  document.getElementById('probe').textContent = out.join(' | ');\n"
        "}, 4000);\n</script></body>"
    )
    path = os.path.join(tempfile.gettempdir(), "je_narrow.html")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(probe)
    profile = os.path.join(tempfile.gettempdir(), "je_narrow_profile")
    command = [
        edge, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
        "--allow-file-access-from-files", "--user-data-dir=" + profile,
        "--window-size=1400,1200", "--virtual-time-budget=12000", "--dump-dom",
        "file:///" + path.replace("\\", "/"),
    ]
    print("- narrow viewport probe: " + ", ".join(str(w) for w in NARROW_WIDTHS) + " px")
    finished = subprocess.run(command, capture_output=True, timeout=240)
    dom = finished.stdout.decode("utf-8", errors="replace")
    end = dom.rfind("</pre>")
    start = dom.rfind('<pre id="probe"', 0, end) if end > 0 else -1
    if start < 0:
        print("  FAIL the narrow probe did not report anything")
        return 1
    report = html_lib.unescape(dom[dom.index(">", start) + 1:end])
    print("  " + report)
    if "OVERFLOW" in report or "ERROR" in report or "scrollWidth" not in report:
        print("  FAIL horizontal overflow in a narrow viewport")
        return 1
    return 0


def main() -> int:
    # The harness report quotes page text that contains β; a legacy Windows
    # console (cp1251) would otherwise crash on print().
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    edge = find_edge()
    if not edge:
        print("msedge.exe not found - skipping the browser smoke test")
        return 0
    if not os.path.exists(PAGE):
        print("index.html is missing; run build.py first")
        return 1

    with open(PAGE, "r", encoding="utf-8") as handle:
        page = handle.read()
    with open(HARNESS, "r", encoding="utf-8") as handle:
        harness = handle.read()

    marker = "</body>"
    if marker not in page:
        print("index.html has no closing body tag")
        return 1
    test_page = page.replace(marker, "<script>\n" + harness + "\n</script>\n" + marker, 1)
    os.makedirs(os.path.dirname(SCRATCH), exist_ok=True)
    with open(SCRATCH, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(test_page)

    url = "file:///" + SCRATCH.replace("\\", "/")
    profile = os.path.join(tempfile.gettempdir(), "je_smoke_profile")
    command = [
        edge,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--user-data-dir=" + profile,
        # A desktop-sized window: the page is checked at the width real readers use.
        "--window-size=1400,1200",
        "--virtual-time-budget=20000",
        "--dump-dom",
        url,
    ]
    print("- running headless Edge")
    finished = subprocess.run(command, capture_output=True, timeout=240)
    dom = finished.stdout.decode("utf-8", errors="replace")

    end = dom.rfind("</pre>")
    start = dom.rfind('<pre id="testout"', 0, end) if end > 0 else -1
    if start < 0 or end < 0:
        print("the harness did not report anything (page failed to load?)")
        print("stderr tail:", finished.stderr.decode("utf-8", errors="replace")[-600:])
        return 1

    report = html_lib.unescape(dom[dom.index(">", start) + 1:end])
    print("- harness report")
    print(report)

    failures = [line for line in report.splitlines() if line.startswith("FAIL")]
    if failures:
        print(f"\nFAILED: {len(failures)} smoke check(s)")
        return 1
    if narrow_probe(edge) != 0:
        print("\nFAILED: narrow viewport probe")
        return 1
    print("\nsmoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
