"""Sanity checks for the built dataset and the generated page.

Run after ``dataset.py`` and ``build.py``: every expectation below was measured
once against the source files, so a failure means a regression in the join.
"""

from __future__ import annotations

import json
import os
import re
import sys

from sources import ROOT

DATASET = os.path.join(ROOT, "src", "out", "dataset.json")
OUTPUT = os.path.join(ROOT, "index.html")

EXPECT = {
    "occupations": 756,
    "occupations_with_onet": 744,
    "occupations_with_tasks": 756,      # every occupation ships its full task list
    "task_refs": 19195,
    "task_texts": 17690,
    "task_refs_exposed": 1976,
    "task_texts_exposed": 1445,
    "clusters": 14,
    "zones": 4,          # job zones 2..5 are present in the data
    "signals": 10,
    "groups2": 22,
    "groups4": 93,
    "no_onet": 12,
    # GPTs-are-GPTs beta: the 2019 labelset cannot cover tasks that O*NET
    # dropped before 2019, so ~5% of task refs legitimately stay without beta.
    "tasks_with_beta": 18220,
    "occupations_with_beta": 756,
}

# How the beta join resolves: exact (code, Task ID) key, the 2010 → 2019
# crosswalk by Task ID, the exact task statement, an empty 2019 statement, or
# nothing at all (must stay 0: every non-empty statement carries a label).
EXPECT_BETA_JOIN = {"key": 14209, "walk": 2001, "text": 2211, "empty": 1109, "none": 0}

# [text index, penetration, kind, beta] — beta is null when the task has no
# 2019 counterpart in the labelset.
TASK_REF_FIELDS = 4

# Russian task statements that still spell a company/software name in Latin
# letters (LEED, LAN, GPS, …).  136 was measured after the third-person pass.
MAX_LATIN_TEXTS = 160

# "Do this" instead of "they do this": measured zero after the fixes.
IMPERATIVE = re.compile(r"^[а-яё]+(йте|ите|ьте)\b")

# Element tables: [id, name_en, name_ru, definition_en, definition_ru]
ELEMENT_FIELDS = 5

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
                "task_refs", "task_texts", "task_refs_exposed", "task_texts_exposed"):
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
    check(all(o["k"] == sum(1 for r in tasks[code] if r[1] > 0) for code, o in occs.items()),
          "exposed-task counter matches the task list")
    check(min(o["n"] for o in occs.values()) >= 4 and max(o["n"] for o in occs.values()) <= 260,
          "every occupation ships its full O*NET task list (4..260 tasks)")
    check(all(o["n"] == len(tasks[code]) for code, o in occs.items()),
          "total-task counter matches the task list")
    check(sum(1 for o in occs.values() if o["k"] == 0) == 341,
          "341 occupations have no AI-exposed task")
    tagged_ok = all(
        (o["g"] == [s["id"] for i, s in enumerate(data["signals"]) if o["q"][i] >= 70])
        for o in occs.values() if o["q"]
    )
    check(tagged_ok, "tags identical to the >= 70th percentile rule")

    print("- task references")
    bad_index = bad_pen = unsorted = exposed_sorted = 0
    for refs in tasks.values():
        previous = 1.1
        for position, ref in enumerate(refs):
            if not (0 <= ref[0] < len(texts)):
                bad_index += 1
            if not (0 <= ref[1] <= 1.0001):
                bad_pen += 1
            if ref[1] > previous + 1e-9:
                unsorted += 1
            if ref[1] > 0 and position and refs[position - 1][1] == 0:
                exposed_sorted += 1
            previous = ref[1]
    check(bad_index == 0, "all text indexes are inside the text table")
    check(bad_pen == 0, "every task has penetration in [0, 1]")
    check(unsorted == 0, "tasks are sorted by penetration, descending")
    check(exposed_sorted == 0, "all AI-exposed tasks come before the unaffected ones")
    check(all(t[0].strip() and t[1].strip() for t in texts), "both languages present for every task text")

    print("- theoretical potential (beta)")
    check("Eloundou" in meta["beta_source"], "beta source recorded (Eloundou et al. 2023)")
    for key, expected in EXPECT_BETA_JOIN.items():
        value = meta["beta_join"][key]
        check(value == expected, f"beta join.{key} == {value} (expected {expected})")
    check(meta["tasks_with_beta"] == EXPECT["tasks_with_beta"],
          f"task refs with beta == {meta['tasks_with_beta']}"
          f" (expected {EXPECT['tasks_with_beta']})")
    check(meta["occupations_with_beta"] == EXPECT["occupations_with_beta"],
          "every occupation carries at least one beta")
    check(all(len(ref) == TASK_REF_FIELDS for refs in tasks.values() for ref in refs),
          "task refs are [text, penetration, kind, beta]")
    check(all(ref[3] in (None, 0.0, 0.5, 1.0) for refs in tasks.values() for ref in refs),
          "every beta is 0, 0.5, 1 or null")
    check(all(ref[3] is not None for refs in tasks.values() for ref in refs if ref[1] > 0),
          "every AI-exposed task carries a beta")
    check(all(sum(o["bs"]) == sum(1 for r in tasks[code] if r[3] is not None)
              for code, o in occs.items()),
          "beta counts match the task list")
    check(all(sum(o["bs"]) <= o["n"] for o in occs.values()),
          "beta counts never exceed the task count")
    check(sum(sum(o["bs"]) for o in occs.values()) == meta["tasks_with_beta"],
          "beta counts add up to meta.tasks_with_beta")
    check(all(abs(o["tb"] - (round((o["bs"][0] + 0.5 * o["bs"][1]) / sum(o["bs"]), 4)
                             if sum(o["bs"]) else 0.0)) < 1e-9
              for o in occs.values()),
          "mean beta equals (b1 + 0.5·b2) / (b1 + b2 + b0)")

    print("- Russian text quality")
    latin = sum(1 for pair in texts if re.search(r"[A-Za-z]{2,}", pair[1]))
    upper = sum(1 for pair in texts if pair[1][:1].isupper())
    leftover = sum(1 for pair in texts if pair[1].lower().startswith("они "))
    imperative = sum(1 for pair in texts if IMPERATIVE.search(pair[1]))
    untranslated = sum(1 for pair in texts if pair[0].strip() == pair[1].strip())
    check(untranslated == 0, "every task statement has its own Russian text")
    check(upper == 0, "task statements read as clauses (lowercase start)")
    check(leftover == 0, "no leftover 'Они' subject in task statements")
    check(imperative == 0, f"no imperative task statements ({imperative} found)")
    check(latin <= MAX_LATIN_TEXTS,
          f"Latin letters only in abbreviations ({latin} <= {MAX_LATIN_TEXTS})")
    titles_same = [o["t"] for o in occs.values() if o["t"] == o["tr"]]
    titles_lower = [o["tr"] for o in occs.values() if o["tr"][:1].islower()]
    titles_tender = [o["tr"] for o in occs.values() if "ендер" in o["tr"].lower()]
    check(not titles_same, f"every job title has a Russian name ({len(titles_same)} missing)")
    check(not titles_lower, f"job titles start with a capital letter ({len(titles_lower)} bad)")
    check(not titles_tender, f"no 'тендер' mistranslations in titles ({len(titles_tender)} bad)")
    group_same = [v[0] for bucket in data["groups"].values() for v in bucket.values()
                  if v[0] == v[1]]
    check(not group_same, f"every group title is translated ({len(group_same)} missing)")

    print("- O*NET elements")
    elements = data["wa"] + data["wc"]
    check(len(data["wa"]) == 41 and len(data["wc"]) == 57, "41 work activities and 57 context elements")
    check(all(len(item) == ELEMENT_FIELDS for item in elements),
          "elements carry name and definition in both languages")
    check(all(item[1] != item[2] for item in elements), "element names differ from English")
    check(all(item[3].strip() and item[4].strip() and item[3] != item[4] for item in elements),
          "element definitions present in both languages")
    element_ids = {item[0] for item in elements}
    for signal in data["signals"]:
        check(all(element in element_ids for element, _ in signal["els"])
              and abs(sum(weight for _, weight in signal["els"]) - 1.0) < 0.01,
              f"tag {signal['id']} is built from its O*NET elements (weights sum to 1)")

    print("- signals")
    for signal in data["signals"]:
        expected = round(0.30 * EXPECT["occupations_with_onet"])
        check(abs(signal["count"] - expected) <= 2,
              f"tag {signal['id']} covers {signal['count']} occupations (~{expected})")

    print("- job zones")
    for zone in data["zones"]:
        check(len(zone["tip_en"]) > 80 and len(zone["tip_ru"]) > 80,
              f"zone {zone['id']} has a long tooltip in both languages")
    check(all(zone["en"] != zone["ru"] and zone["desc_en"] != zone["desc_ru"]
              for zone in data["zones"]), "zone names and short descriptions translated")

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
        for marker in ("data-toggle-tasks", "howtoList", "facet-sub", "facetZonesSub",
                       "facetTagsSub", "tipExposure", "tipPercentile", "tipSignalBuilt",
                       "quadBtns", "scatterLegend", "data-quad", "tipPotential", "tipBetaNone",
                       "betaSel", "id=\"bmin\"", "id=\"zoneBox\"", "id=\"tagBox\"",
                       "setAttribute('viewBox'", "axisMax", "id=\"aboutBox\"", "dAbout",
                       "betaRatio", "dotRadius", "legend-size", "scatterSize",
                       "dotTip", "dt-row", "data-ratio", "dotScale", "dBetaRatio"):
            check(marker in html, f"page carries the {marker} feature")
        check("id=\"hist\"" not in html and "histLegend" not in html and "renderHist" not in html,
              "the exposure histogram is gone from the page")
        size = os.path.getsize(OUTPUT) / 1e6
        check(size < 7.0, f"index.html is {size:.2f} MB (< 7 MB)")

    print()
    if failures:
        print(f"FAILED: {len(failures)} check(s)")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
