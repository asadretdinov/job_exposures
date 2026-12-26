"""Inline the built dataset into the HTML template and write ``index.html``."""

from __future__ import annotations

import os
import sys

from sources import ROOT

TEMPLATE = os.path.join(ROOT, "src", "template.html")
DATASET = os.path.join(ROOT, "src", "out", "dataset.json")
OUTPUT = os.path.join(ROOT, "index.html")
PLACEHOLDER = "__DATASET__"


def main() -> int:
    for path in (TEMPLATE, DATASET):
        if not os.path.exists(path):
            print(f"missing {path}")
            return 1

    with open(TEMPLATE, "r", encoding="utf-8") as handle:
        template = handle.read()
    with open(DATASET, "r", encoding="utf-8") as handle:
        blob = handle.read().strip()

    # "</" may only appear inside JSON strings; escaping it keeps the inline
    # <script> block safe while staying valid JSON.
    blob = blob.replace("</", "<\\/")

    if PLACEHOLDER not in template:
        print("template has no dataset placeholder")
        return 1
    html = template.replace(PLACEHOLDER, blob)

    leftovers = [token for token in ("__MORE__", "__APP__", PLACEHOLDER) if token in html]
    if leftovers:
        print(f"template still contains placeholders: {leftovers}")
        return 1

    with open(OUTPUT, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(html)

    size = os.path.getsize(OUTPUT) / 1e6
    print(f"wrote {os.path.relpath(OUTPUT, ROOT)} ({size:.2f} MB)")
    if size > 1.5:
        print("warning: index.html is larger than 1.5 MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
