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

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def find_edge() -> str | None:
    for path in EDGE_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


def main() -> int:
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
    print("\nsmoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
