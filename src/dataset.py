"""Assemble the JSON dataset that is embedded into ``index.html``.

Everything expensive (joins, O*NET aggregation, percentile ranking, machine
translation) happens here so that the page itself only has to filter and
render.
"""

from __future__ import annotations

import collections
import csv
import datetime
import json
import os

import ru_text
import signals
import sources
from sources import ROOT
from translate import Translator

OUT_PATH = os.path.join(ROOT, "src", "out", "dataset.json")

# Russian names for the 14 My Next Move clusters (2024 framework).
CLUSTER_RU = {
    "Advanced Manufacturing": "Передовое производство",
    "Construction": "Строительство",
    "Supply Chain & Transportation": "Цепочки поставок и транспорт",
    "Arts, Entertainment, & Design": "Искусство, развлечения и дизайн",
    "Hospitality, Events, & Tourism": "Гостеприимство, события и туризм",
    "Financial Services": "Финансовые услуги",
    "Education": "Образование",
    "Healthcare & Human Services": "Здравоохранение и социальные услуги",
    "Public Service & Safety": "Государственная служба и безопасность",
    "Agriculture": "Сельское хозяйство",
    "Energy & Natural Resources": "Энергетика и природные ресурсы",
    "Digital Technology": "Цифровые технологии",
    "Management & Entrepreneurship": "Менеджмент и предпринимательство",
    "Marketing & Sales": "Маркетинг и продажи",
}

# O*NET Job Zones.
ZONES = [
    (1, "Job Zone 1", "Little or no preparation needed", "Зона 1", "Подготовка почти не требуется"),
    (2, "Job Zone 2", "Some preparation needed", "Зона 2", "Нужна некоторая подготовка"),
    (3, "Job Zone 3", "Medium preparation needed", "Зона 3", "Нужна средняя подготовка"),
    (4, "Job Zone 4", "Considerable preparation needed", "Зона 4", "Нужна серьёзная подготовка"),
    (5, "Job Zone 5", "Extensive preparation needed", "Зона 5", "Нужна длительная подготовка"),
]


# --------------------------------------------------------------------------
# the three input CSV files
# --------------------------------------------------------------------------

def load_exposure() -> dict[str, dict[str, object]]:
    path = sources.project_csv("job_exposure.csv")
    out: dict[str, dict[str, object]] = {}
    with open(path, "r", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            out[row["occ_code"].strip()] = {
                "title": row["title"].strip(),
                "exposure": round(float(row["observed_exposure"]), 6),
            }
    return out


def load_task_matches() -> dict[str, list[dict[str, str]]]:
    path = sources.project_csv("task_matches.csv")
    by_code: dict[str, list[dict[str, str]]] = collections.defaultdict(list)
    with open(path, "r", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            by_code[row["onetsoc_code_20_1"].strip()].append(row)
    return by_code


def load_penetration() -> dict[str, float]:
    path = sources.project_csv("task_penetration.csv")
    out: dict[str, float] = {}
    with open(path, "r", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            try:
                out[row["task"]] = float(row["penetration"])
            except ValueError:
                continue
    return out


BETA_SOURCE = "Eloundou et al. 2023, “GPTs are GPTs” (full_labelset.tsv)"


def resolve_beta(
    code: str,
    identifier: str,
    text: str,
    by_key: dict[tuple[str, str], float],
    by_text: dict[str, list[float]],
    walk: dict[str, list[str]],
) -> float | None:
    """Find a task's beta: exact key, then the 2019 successor, then its wording.

    The labelset speaks O*NET-SOC 2019 while ``task_matches.csv`` is 2010, so a
    third of the rows only meet through the crosswalk; the few remaining ones
    share the exact O*NET task statement and are matched on that.
    """
    if (code, identifier) in by_key:
        return by_key[(code, identifier)]
    for successor in walk.get(code, []):
        if (successor, identifier) in by_key:
            return by_key[(successor, identifier)]
    values = by_text.get(text) or []
    return max(values) if values else None


def beta_join_report(
    matches: dict[str, list[dict[str, str]]],
    walk: dict[str, list[str]],
    by_key: dict[tuple[str, str], float],
    by_text: dict[str, list[float]],
) -> dict[str, int]:
    """Count how every task row finds its beta (for the build report and checks)."""
    counts = {"key": 0, "walk": 0, "text": 0, "empty": 0, "none": 0}
    for rows in matches.values():
        for row in rows:
            text = row["task_27_2"].strip()
            if not text:
                counts["empty"] += 1
                continue
            code = row["onetsoc_code_20_1"].strip()
            identifier = sources.task_id(row["task_id_20_1"])
            if (code, identifier) in by_key:
                counts["key"] += 1
            elif any((successor, identifier) in by_key for successor in walk.get(code, [])):
                counts["walk"] += 1
            elif by_text.get(text):
                counts["text"] += 1
            else:
                counts["none"] += 1
    return counts


# --------------------------------------------------------------------------
# joins
# --------------------------------------------------------------------------

def task_index(
    by_code: dict[str, list[dict[str, str]]], walk: dict[str, list[str]]
) -> tuple[dict[str, list[dict[str, str]]], dict[str, list[dict[str, str]]]]:
    """Return (rows keyed by 6-char code, rows reachable only via the crosswalk)."""
    direct: dict[str, list[dict[str, str]]] = collections.defaultdict(list)
    bridged: dict[str, list[dict[str, str]]] = collections.defaultdict(list)
    for legacy_code, rows in by_code.items():
        direct[legacy_code[:7]].extend(rows)
        for target in walk.get(legacy_code, []):
            bridged[target[:7]].extend(rows)
    return direct, bridged


def aggregate_elements(
    table: dict[str, dict[str, dict[str, float]]], scale: str
) -> dict[str, dict[str, float]]:
    """{6-char code: {element id: value}}, averaging sub-codes when needed."""
    grouped: dict[str, list[dict[str, dict[str, float]]]] = collections.defaultdict(list)
    for code8, elements in table.items():
        grouped[code8[:7]].append(elements)
    out: dict[str, dict[str, float]] = {}
    for code6, items in grouped.items():
        acc: dict[str, list[float]] = collections.defaultdict(list)
        for elements in items:
            for element, scales in elements.items():
                if scale in scales:
                    acc[element].append(scales[scale])
        out[code6] = {
            element: sum(values) / len(values) for element, values in acc.items()
        }
    return out


def top_elements(values: dict[str, float], index: dict[str, int], count: int) -> list[list[float]]:
    """The ``count`` highest rated elements, as [index, value] pairs."""
    ranked = sorted(
        ((element, value) for element, value in values.items() if element in index),
        key=lambda item: (-item[1], item[0]),
    )[:count]
    return [[index[element], round(value, 2)] for element, value in ranked]


def build_occs(
    codes: list[str],
    exposure: dict[str, dict[str, object]],
    zones: dict[str, int],
    cluster_of: dict[str, list[int]],
    direct: dict[str, list[dict[str, str]]],
    bridged: dict[str, list[dict[str, str]]],
    penetration: dict[str, float],
    beta_key: dict[tuple[str, str], float],
    beta_text: dict[str, list[float]],
    walk: dict[str, list[str]],
    wa_im: dict[str, dict[str, float]],
    wa_lv: dict[str, dict[str, float]],
    wc_cx: dict[str, dict[str, float]],
    wa_index: dict[str, int],
    wc_index: dict[str, int],
    scores: dict[str, dict[str, float]],
    signal_ids: list[str],
) -> tuple[dict[str, dict[str, object]], dict[str, list[list[object]]], list[str]]:
    """Build the per-occupation records, the task lists and the text table."""
    occs: dict[str, dict[str, object]] = {}
    tasks: dict[str, list[list[object]]] = {}
    texts: list[str] = []
    text_index: dict[str, int] = {}

    for code in codes:
        rows = direct.get(code) or bridged.get(code, [])
        via_crosswalk = 0 if direct.get(code) else 1

        refs: dict[int, list[object]] = {}
        for row in rows:
            text = row["task_20_1"].strip()
            if not text:
                continue
            if text not in text_index:
                text_index[text] = len(texts)
                texts.append(text)
            position = text_index[text]
            wording = row["task_27_2"].strip()
            value = penetration.get(row["task_27_2"], 0.0)
            legacy = row["onetsoc_code_20_1"].strip()
            kind = 1 if legacy[:7] == code else 0
            beta = resolve_beta(legacy, sources.task_id(row["task_id_20_1"]),
                                wording, beta_key, beta_text, walk)
            previous = refs.get(position)
            if previous is None:
                refs[position] = [position, round(value, 4), kind, beta]
            else:
                if value > previous[1]:
                    previous[1] = round(value, 4)
                    previous[2] = kind
                if beta is not None and (previous[3] is None or beta > previous[3]):
                    previous[3] = beta
        ordered = sorted(refs.values(), key=lambda item: (-item[1], item[0]))
        tasks[code] = ordered

        pens = [item[1] for item in ordered if item[1] > 0]
        betas = [item[3] for item in ordered if item[3] is not None]
        occ_scores = scores.get(code, {})
        # The percentile is stored as a whole number.  Truncating (instead of
        # rounding) keeps "q >= 70" exactly equivalent to the top-30% rule.
        quantiles = (
            [int(occ_scores[sid] * 100) for sid in signal_ids] if occ_scores else []
        )
        cutoff = int(round(signals.TAG_THRESHOLD * 100))
        record: dict[str, object] = {
            "t": exposure[code]["title"],
            "e": exposure[code]["exposure"],
            "z": zones.get(code, 0),
            "c": cluster_of.get(code, []),
            "n": len(ordered),
            "k": len(pens),
            "mp": round(max(pens), 4) if pens else 0.0,
            "ap": round(sum(pens) / len(pens), 4) if pens else 0.0,
            # Theoretical potential: mean GPTs-are-GPTs beta over the tasks that
            # carry one, plus the counts behind it (beta = 1 / 0.5 / 0).
            "tb": round(sum(betas) / len(betas), 4) if betas else 0.0,
            "bs": [sum(1 for b in betas if round(b, 1) == 1.0),
                   sum(1 for b in betas if round(b, 1) == 0.5),
                   sum(1 for b in betas if round(b, 1) == 0.0)],
            "s": via_crosswalk,
            "g": [sid for i, sid in enumerate(signal_ids) if quantiles and quantiles[i] >= cutoff],
            "q": quantiles,
            "w": top_elements(wa_im.get(code, {}), wa_index, signals.TOP_ELEMENTS),
            "x": top_elements(wc_cx.get(code, {}), wc_index, signals.TOP_ELEMENTS),
        }
        occs[code] = record

    return occs, tasks, texts


def group_aggregates(
    codes: list[str],
    occs: dict[str, dict[str, object]],
    titles: dict[str, str],
    level: int,
) -> dict[str, list[object]]:
    """Per group: [name_en, name_ru, count, mean, median, max]."""
    buckets: dict[str, list[float]] = collections.defaultdict(list)
    for code in codes:
        buckets[code[:level]].append(float(occs[code]["e"]))
    out: dict[str, list[object]] = {}
    for key, values in buckets.items():
        ordered = sorted(values)
        middle = len(ordered) // 2
        median = (
            ordered[middle]
            if len(ordered) % 2
            else (ordered[middle - 1] + ordered[middle]) / 2
        )
        out[key] = [
            titles.get(key, key),
            "",
            len(values),
            round(sum(values) / len(values), 4),
            round(median, 4),
            round(max(values), 4),
        ]
    return out


def build_dataset() -> dict[str, object]:
    """Run the whole pipeline and return the dataset dictionary."""
    print("- reading the three CSV files")
    exposure = load_exposure()
    matches = load_task_matches()
    penetration = load_penetration()

    print("- reading O*NET tables, crosswalk, group titles, cluster pages")
    walk = sources.walk_map()
    print("- reading the GPTs-are-GPTs task labelset (beta)")
    beta_key, beta_text = sources.load_task_beta()
    beta_join = beta_join_report(matches, walk, beta_key, beta_text)
    print("  beta join: " + ", ".join(f"{key} {value}" for key, value in beta_join.items()))
    major_titles, minor_titles = sources.structure_titles()
    zones = sources.load_job_zones()
    wa_table = sources.load_work_activities()
    wc_table = sources.load_work_context()
    wa_names = sources.load_element_names("Work Activities.txt")
    wc_names = sources.load_element_names("Work Context.txt")
    clusters = sources.cluster_pages()

    wa_im = aggregate_elements(wa_table, "IM")
    wa_lv = aggregate_elements(wa_table, "LV")
    wc_cx = aggregate_elements(wc_table, "CX")

    direct, bridged = task_index(matches, walk)
    codes = sorted(exposure)
    values = {
        code: {"WA": wa_lv[code], "WC": wc_cx[code]}
        for code in codes
        if code in wa_lv and code in wc_cx
    }
    onet_codes = sorted(values)
    print(f"  occupations: {len(codes)} | with Work Activities + Context: {len(onet_codes)}")

    print("- scoring the ten tags")
    scored = signals.compute_tag_scores(values, onet_codes)
    scores = scored["scores"]
    signal_ids = [str(item["id"]) for item in signals.SIGNALS]

    wa_ids = sorted(wa_names)
    wc_ids = sorted(wc_names)
    wa_index = {eid: position for position, eid in enumerate(wa_ids)}
    wc_index = {eid: position for position, eid in enumerate(wc_ids)}

    cluster_of: dict[str, list[int]] = {}
    for position, cluster in enumerate(clusters):
        for code in cluster["codes"]:
            bucket = cluster_of.setdefault(code, [])
            if position not in bucket:
                bucket.append(position)

    print("- joining tasks and building occupations")
    occs, tasks, texts = build_occs(
        codes, exposure, zones, cluster_of, direct, bridged, penetration,
        beta_key, beta_text, walk,
        wa_im, wa_lv, wc_cx, wa_index, wc_index, scores, signal_ids,
    )
    group2 = group_aggregates(codes, occs, major_titles, 2)
    group4 = group_aggregates(codes, occs, minor_titles, 4)

    print("- translating job titles to Russian")
    translator = Translator()
    queries: dict[str, str] = {}
    for code in codes:
        title = str(occs[code]["t"])
        if title not in ru_text.TITLE_OVERRIDES:
            queries[code] = ru_text.title_query(title)
    ru_titles = translator.translate_many(sorted(set(queries.values())))
    for code in codes:
        title = str(occs[code]["t"])
        if title in ru_text.TITLE_OVERRIDES:
            occs[code]["tr"] = ru_text.TITLE_OVERRIDES[title]
        else:
            query = queries.get(code, ru_text.title_query(title))
            occs[code]["tr"] = ru_text.fix_title_ru(ru_titles.get(query, title))

    ru_groups = translator.translate_many(
        sorted({str(value[0]) for bucket in (group2, group4) for value in bucket.values()})
    )
    for bucket in (group2, group4):
        for value in bucket.values():
            name = str(value[0])
            value[1] = ru_text.fix_title_ru(ru_groups.get(name, name))

    print("- translating task statements to Russian (third person)")
    ru_tasks = translator.translate_many(texts, mode="third_person")
    for text, target in ru_text.TASK_OVERRIDES.items():
        ru_tasks[text] = target

    return assemble(
        codes, occs, tasks, texts, ru_tasks, scored, zones, clusters, group2, group4,
        wa_ids, wc_ids, wa_names, wc_names, matches, walk, exposure,
        sources.load_content_model(), beta_join,
    )


def assemble(
    codes: list[str],
    occs: dict[str, dict[str, object]],
    tasks: dict[str, list[list[object]]],
    texts: list[str],
    ru_tasks: dict[str, str],
    scored: dict[str, object],
    zones: dict[str, int],
    clusters: list[dict[str, object]],
    group2: dict[str, list[object]],
    group4: dict[str, list[object]],
    wa_ids: list[str],
    wc_ids: list[str],
    wa_names: dict[str, str],
    wc_names: dict[str, str],
    matches: dict[str, list[dict[str, str]]],
    walk: dict[str, list[str]],
    exposure: dict[str, dict[str, object]],
    content_model: dict[str, str],
    beta_join: dict[str, int],
) -> dict[str, object]:
    """Put the final JSON structure together."""
    exposures = [float(exposure[code]["exposure"]) for code in codes]
    known = set(codes)
    dropped_codes = [
        legacy
        for legacy in matches
        if not ({legacy[:7]} | {target[:7] for target in walk.get(legacy, [])}) & known
    ]
    dropped_rows = sum(len(matches[legacy]) for legacy in dropped_codes)

    zone_counts = collections.Counter(int(occs[code]["z"]) for code in codes)
    cluster_counts = [0] * len(clusters)
    for code in codes:
        for position in occs[code]["c"]:
            cluster_counts[position] += 1

    no_onet = [code for code in codes if not occs[code]["q"]]
    exposed_texts = {ref[0] for refs in tasks.values() for ref in refs if ref[1] > 0}
    thresholds = scored["thresholds"]
    counts = {
        str(item["id"]): sum(1 for record in occs.values() if item["id"] in record["g"])
        for item in signals.SIGNALS
    }

    return {
        "meta": {
            "built": datetime.date.today().isoformat(),
            "exposure_min": min(exposures),
            "exposure_max": max(exposures),
            "tag_share": signals.TAG_SHARE,
            "tag_threshold": signals.TAG_THRESHOLD,
            "occupations": len(codes),
            "occupations_with_onet": len(codes) - len(no_onet),
            "occupations_without_onet": no_onet,
            "occupations_with_tasks": sum(1 for value in tasks.values() if value),
            "task_refs": sum(len(value) for value in tasks.values()),
            "task_texts": len(texts),
            "task_refs_exposed": sum(int(record["k"]) for record in occs.values()),
            "task_texts_exposed": len(exposed_texts),
            "dropped_legacy_codes": len(dropped_codes),
            "dropped_legacy_rows": dropped_rows,
            "beta_source": BETA_SOURCE,
            "beta_join": beta_join,
            "tasks_with_beta": sum(
                1 for refs in tasks.values() for ref in refs if ref[3] is not None
            ),
            "occupations_with_beta": sum(
                1 for record in occs.values() if sum(record["bs"]) > 0
            ),
        },
        "signals": [
            {
                "id": item["id"],
                "en": item["en"],
                "ru": item["ru"],
                "desc_en": item["desc_en"],
                "desc_ru": item["desc_ru"],
                "threshold": thresholds[str(item["id"])]["raw"],
                "count": counts[str(item["id"])],
                "els": [[str(element), float(weight)] for _, element, weight in item["weights"]],
            }
            for item in signals.SIGNALS
        ],
        "zones": [
            {
                "id": zone[0],
                "en": zone[1],
                "ru": zone[3],
                "desc_en": zone[2],
                "desc_ru": zone[4],
                "tip_en": ru_text.ZONE_TIPS[zone[0]]["en"],
                "tip_ru": ru_text.ZONE_TIPS[zone[0]]["ru"],
                "count": zone_counts.get(zone[0], 0),
            }
            for zone in ZONES
        ],
        "clusters": [
            {
                "cc": cluster["cc"],
                "en": cluster["name"],
                "ru": CLUSTER_RU.get(str(cluster["name"]), str(cluster["name"])),
                "count": cluster_counts[position],
            }
            for position, cluster in enumerate(clusters)
        ],
        "wa": [[eid, wa_names[eid], ru_text.ELEMENT_RU[eid],
                content_model[eid], ru_text.ELEMENT_DESC_RU[eid]] for eid in wa_ids],
        "wc": [[eid, wc_names[eid], ru_text.ELEMENT_RU[eid],
                content_model[eid], ru_text.ELEMENT_DESC_RU[eid]] for eid in wc_ids],
        "groups": {"2": group2, "4": group4},
        "occs": occs,
        "texts": [[text, ru_tasks.get(text, text)] for text in texts],
        "tasks": tasks,
    }


def report(dataset: dict[str, object]) -> None:
    """Print a short build report so regressions are visible immediately."""
    meta = dataset["meta"]
    print("- build report")
    print(f"  occupations {meta['occupations']} | with O*NET data {meta['occupations_with_onet']}"
          f" | with AI-exposed tasks {meta['occupations_with_tasks']}")
    print(f"  task refs {meta['task_refs']} | unique texts {meta['task_texts']}"
          f" | AI-exposed refs {meta['task_refs_exposed']} ({meta['task_texts_exposed']} texts)")
    print(f"  dropped legacy codes {meta['dropped_legacy_codes']} ({meta['dropped_legacy_rows']} rows)")
    print(f"  beta: {meta['tasks_with_beta']} of {meta['task_refs']} task refs"
          f" | occupations with beta {meta['occupations_with_beta']}")
    print("  beta join " + ", ".join(f"{key} {value}" for key, value in meta["beta_join"].items()))
    print(f"  exposure range {meta['exposure_min']} - {meta['exposure_max']}")
    for signal in dataset["signals"]:
        top = sorted(
            ((str(occs["t"]), code) for code, occs in dataset["occs"].items()
             if signal["id"] in occs["g"]),
            key=lambda item: -float(dataset["occs"][item[1]]["e"]),
        )[:3]
        print(f"  tag {signal['id']:<9} n={signal['count']:<4} threshold={signal['threshold']}"
              f" | top by exposure: {', '.join(name for name, _ in top)}")


def main() -> None:
    dataset = build_dataset()
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    blob = json.dumps(dataset, ensure_ascii=False, separators=(",", ":"))
    with open(OUT_PATH, "w", encoding="utf-8") as handle:
        handle.write(blob)
    size = len(blob.encode("utf-8")) / 1e6
    print(f"- wrote {os.path.relpath(OUT_PATH, ROOT)} ({size:.2f} MB)")
    report(dataset)


if __name__ == "__main__":
    main()
