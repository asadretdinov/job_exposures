"""Run the whole pipeline: dataset -> page -> checks -> headless smoke test."""

from __future__ import annotations

import os
import subprocess
import sys

from sources import ROOT

STEPS = [
    ("dataset.py", "join the sources and build src/out/dataset.json"),
    ("build.py", "inline the dataset into index.html"),
    ("checks.py", "validate the dataset and the generated page"),
    ("smoke.py", "drive index.html in headless Edge"),
]


def main() -> int:
    for script, label in STEPS:
        print(f"\n=== {script} :: {label}")
        code = subprocess.call([sys.executable, os.path.join(ROOT, "src", script)])
        if code != 0:
            print(f"\n{script} failed with exit code {code}")
            return code
    print("\npipeline finished successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
