"""Sanity checks for the built dataset and the generated page.

Run after ``dataset.py`` and ``build.py``: every expectation below was measured
once against the source files, so a failure means a regression in the join.
"""

from __future__ import annotations

import json
import os
import sys

from sources import ROOT

DATASET = os.path.join(ROOT, "src", "out", "dataset.json")
OUTPUT = os.path.join(ROOT, "index.html")

EXPECT = {
    "occupations": 756,
    "occupations_with_onet": 744,
    "occupations_with_tasks": 415,
    "task_refs": 1976,
    "task_texts": 1445,
    "clusters": 14,
    "zones": 4,          # job zones 2..5 are present in the data
    "signals": 10,
    "groups2": 22,
    "groups4": 93,
    "no_onet": 12,
}

failures: list[str] = []


def check(condition: bool, label: str) -> None:
    print(("  ok   " if condition else "  FAIL ") + label)
    if not condition:
        failures.append(label)


def main() -> int:
    with open(DATASET, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    meta = data["meta"]
    occs = data["occs"]
    tasks = data["tasks"]
    texts = data["texts"]

    print("- dataset size and coverage")
    for key in ("occupations", "occupations_with_onet", "occupations_with_tasks",
                "task_refs", "task_texts"):
        check(meta[key] == EXPECT[key], f"meta.{key} == {meta[key]} (expected {EXPECT[key]})")
    check(len(occs) == EXPECT["occupations"], "occupation records == 756")
    check(len(texts) == EXPECT["task_texts"], "text table matches meta")
    check(len(data["clusters"]) == EXPECT["clusters"], "14 career clusters")
    check(len(data["signals"]) == EXPECT["signals"], "10 work profile tags")
    check(len(data["groups"]["2"]) == EXPECT["groups2"], "22 major groups")
    check(len(data["groups"]["4"]) == EXPECT["groups4"], "93 four-character groups")
    check(len(meta["occupations_without_onet"]) == EXPECT["no_onet"],
          "12 occupations without O*NET element data")
    check(sum(1 for z in data["zones"] if z["count"] > 0) == EXPECT["zones"],
          "job zones 2..5 populated")

    print("- per-occupation invariants")
    check(all(o["z"] in (1, 2, 3, 4, 5) for o in occs.values()), "every occupation has a job zone")
    check(all(o["c"] for o in occs.values()), "every occupation has at least one cluster")
    check(all(o["n"] > 0 for o in occs.values()), "every occupation has O*NET tasks")
    check(all(len(o["q"]) == EXPECT["signals"] for o in occs.values() if o["q"]),
          "tag scores present for occupations with O*NET data")
    check(all(len(o["q"]) == 0 for o in occs.values() if not o["q"]) and
          sum(1 for o in occs.values() if not o["q"]) == EXPECT["no_onet"],
          "tag scores missing for exactly the 12 occupations")
    check(all(len(o["w"]) <= 6 and len(o["x"]) <= 6 for o in occs.values()),
          "at most six work activity / context elements per occupation")
    check(all(o["w"] and o["x"] for o in occs.values() if o["q"]),
          "element profiles present wherever tags are present")
    check(all(o["k"] == len(tasks[code]) for code, o in occs.items()),
          "affected-task counter matches the task list")
    tagged_ok = all(
        (o["g"] == [s["id"] for i, s in enumerate(data["signals"]) if o["q"][i] >= 70])
        for o in occs.values() if o["q"]
    )
    check(tagged_ok, "tags identical to the >= 70th percentile rule")

    print("- task references")
    bad_index = bad_pen = unsorted = 0
    for refs in tasks.values():
        previous = 1.1
        for ref in refs:
            if not (0 <= ref[0] < len(texts)):
                bad_index += 1
            if not (0 < ref[1] <= 1.0001):
                bad_pen += 1
            if ref[1] > previous + 1e-9:
                unsorted += 1
            previous = ref[1]
    check(bad_index == 0, "all text indexes are inside the text table")
    check(bad_pen == 0, "every visible task has penetration in (0, 1]")
    check(unsorted == 0, "tasks are sorted by penetration, descending")
    check(all(t[0].strip() and t[1].strip() for t in texts), "both languages present for every task text")

    print("- signals")
    for signal in data["signals"]:
        expected = round(0.30 * EXPECT["occupations_with_onet"])
        check(abs(signal["count"] - expected) <= 2,
              f"tag {signal['id']} covers {signal['count']} occupations (~{expected})")

    print("- generated page")
    check(os.path.exists(OUTPUT), "index.html exists")
    if os.path.exists(OUTPUT):
        html = open(OUTPUT, "r", encoding="utf-8").read()
        check("__DATASET__" not in html and "__APP__" not in html, "no template placeholders left")
        check(html.count("<script") == 2, "exactly two script blocks (data + app)")
        check("id=\"dataset\"" in html, "dataset block is present")
        check(html.count("<style>") == 1 and html.count("</style>") == 1, "exactly one style block")
        check(html.count("<head>") == 1 and html.count("</head>") == 1, "exactly one head")
        check(html.count("<body>") == 1 and html.count("</body>") == 1, "exactly one body")
        check(html.count("</html>") == 1 and html.rstrip().endswith("</html>"),
              "document ends right after </html>")
        size = os.path.getsize(OUTPUT) / 1e6
        check(size < 1.5, f"index.html is {size:.2f} MB (< 1.5 MB)")

    print()
    if failures:
        print(f"FAILED: {len(failures)} check(s)")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
