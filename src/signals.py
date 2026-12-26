"""Derive the ten occupation tags from O*NET Work Activities / Work Context.

The tags are *not* related to ``observed_exposure``: they only describe what
kind of work an occupation is about.  Each tag is a weighted mean of the
percentile ranks of a few O*NET element values, and the tag is "on" when the
resulting score is in the top 30% of the distribution (the threshold is the
empirical 70th percentile of the score, not a fixed cut-off).

Element ids refer to the O*NET Content Model (``4.A.*`` = Work Activities,
``4.C.*`` = Work Context).
"""

from __future__ import annotations

# Every signal is a list of (table, element id, weight) plus a human readable
# name/description in both languages.
#   table "WA" -> Work Activities, scale "LV"
#   table "WC" -> Work Context, scale "CX"
SIGNALS: list[dict[str, object]] = [
    {
        "id": "digital",
        "en": "Digital & data work",
        "ru": "Цифровая работа",
        "desc_en": "Working with computers, processing and analysing information.",
        "desc_ru": "Работа за компьютером, обработка и анализ информации.",
        "weights": [
            ("WA", "4.A.3.b.1", 0.70),  # Working with Computers
            ("WA", "4.A.2.a.2", 0.15),  # Processing Information
            ("WA", "4.A.2.a.4", 0.15),  # Analyzing Data or Information
        ],
    },
    {
        "id": "analysis",
        "en": "Analysis & decisions",
        "ru": "Аналитика и решения",
        "desc_en": "Analysing data, evaluating compliance and solving problems.",
        "desc_ru": "Анализ данных, проверка соответствия нормам, принятие решений.",
        "weights": [
            ("WA", "4.A.2.a.4", 0.45),  # Analyzing Data or Information
            ("WA", "4.A.2.a.2", 0.20),  # Processing Information
            ("WA", "4.A.2.a.3", 0.15),  # Evaluating Information ... Standards
            ("WA", "4.A.2.b.1", 0.20),  # Making Decisions and Solving Problems
        ],
    },
    {
        "id": "office",
        "en": "Office & paperwork",
        "ru": "Офис и документы",
        "desc_en": "Administrative routines, documentation and desk work.",
        "desc_ru": "Административные процедуры, документооборот, работа за столом.",
        "weights": [
            ("WA", "4.A.4.c.1", 0.45),  # Performing Administrative Activities
            ("WA", "4.A.3.b.6", 0.30),  # Documenting/Recording Information
            ("WC", "4.C.2.d.1.a", 0.15),  # Spend Time Sitting
            ("WC", "4.C.3.b.7", 0.10),  # Importance of Repeating Same Tasks
        ],
    },
    {
        "id": "people",
        "en": "People & teamwork",
        "ru": "Люди и команда",
        "desc_en": "Constant contact with colleagues, clients and teams.",
        "desc_ru": "Постоянный контакт с коллегами, клиентами и командами.",
        "weights": [
            ("WA", "4.A.4.a.2", 0.30),  # Communicating with Supervisors, Peers
            ("WA", "4.A.4.a.4", 0.25),  # Establishing and Maintaining Relationships
            ("WA", "4.A.4.b.2", 0.15),  # Developing and Building Teams
            ("WC", "4.C.1.a.4", 0.30),  # Contact With Others
        ],
    },
    {
        "id": "care",
        "en": "Care & assistance",
        "ru": "Забота и помощь",
        "desc_en": "Assisting, caring for and teaching other people.",
        "desc_ru": "Помощь, уход и обучение других людей.",
        "weights": [
            ("WA", "4.A.4.a.5", 0.60),  # Assisting and Caring for Others
            ("WA", "4.A.4.b.5", 0.15),  # Coaching and Developing Others
            ("WC", "4.C.1.c.1", 0.15),  # Health and Safety of Other Workers
            ("WC", "4.C.2.c.1.b", 0.10),  # Exposed to Disease or Infections
        ],
    },
    {
        "id": "manage",
        "en": "Managing & coordinating",
        "ru": "Управление и координация",
        "desc_en": "Directing staff, planning and taking responsibility for outcomes.",
        "desc_ru": "Руководство людьми, планирование и ответственность за результат.",
        "weights": [
            ("WA", "4.A.4.b.4", 0.30),  # Guiding, Directing, and Motivating
            ("WA", "4.A.4.b.1", 0.20),  # Coordinating the Work and Activities
            ("WA", "4.A.4.c.3", 0.15),  # Monitoring and Controlling Resources
            ("WA", "4.A.2.b.4", 0.15),  # Developing Objectives and Strategies
            ("WC", "4.C.3.a.4", 0.20),  # Freedom to Make Decisions
        ],
    },
    {
        "id": "physical",
        "en": "Physical work",
        "ru": "Физический труд",
        "desc_en": "Moving around, standing and handling objects all day.",
        "desc_ru": "Движение, работа стоя и с предметами в течение дня.",
        "weights": [
            ("WA", "4.A.3.a.1", 0.45),  # Performing General Physical Activities
            ("WA", "4.A.3.a.2", 0.20),  # Handling and Moving Objects
            ("WC", "4.C.2.d.1.b", 0.20),  # Spend Time Standing
            ("WC", "4.C.2.d.1.d", 0.15),  # Spend Time Walking or Running
        ],
    },
    {
        "id": "machines",
        "en": "Machines & equipment",
        "ru": "Машины и оборудование",
        "desc_en": "Running, driving, repairing or maintaining equipment.",
        "desc_ru": "Управление техникой, её вождение, ремонт и обслуживание.",
        "weights": [
            ("WA", "4.A.3.a.3", 0.40),  # Controlling Machines and Processes
            ("WA", "4.A.3.a.4", 0.25),  # Operating Vehicles, Mechanized Devices
            ("WA", "4.A.3.b.4", 0.20),  # Repairing and Maintaining Mechanical
            ("WA", "4.A.3.b.5", 0.15),  # Repairing and Maintaining Electronic
        ],
    },
    {
        "id": "outdoor",
        "en": "Outdoors & weather",
        "ru": "Улица и погода",
        "desc_en": "Working outside, exposed to weather and temperature.",
        "desc_ru": "Работа на открытом воздухе, на погоде и перепадах температуры.",
        "weights": [
            ("WC", "4.C.2.a.1.c", 0.45),  # Outdoors, Exposed to All Weather
            ("WC", "4.C.2.a.1.d", 0.25),  # Outdoors, Under Cover
            ("WC", "4.C.2.a.1.e", 0.15),  # In an Open Vehicle or Operating Equipment
            ("WC", "4.C.2.b.1.b", 0.15),  # Exposed to Very Hot or Cold Temperatures
        ],
    },
    {
        "id": "comms",
        "en": "Public speaking & teaching",
        "ru": "Публичные коммуникации",
        "desc_en": "Speaking in public, teaching, persuading and advising.",
        "desc_ru": "Выступления, преподавание, убеждение и консультирование.",
        "weights": [
            ("WA", "4.A.4.a.3", 0.30),  # Communicating with People Outside
            ("WA", "4.A.4.a.8", 0.25),  # Performing for or Working with the Public
            ("WA", "4.A.4.b.3", 0.20),  # Training and Teaching Others
            ("WC", "4.C.1.a.2.c", 0.25),  # Public Speaking
        ],
    },
]

# Share of occupations that carry a tag (top 30% -> threshold at the 70th
# percentile of the tag score).
TAG_SHARE = 0.30

# Number of O*NET elements shown in the "what the job is about" blocks.
TOP_ELEMENTS = 6

# Tag is on when the score is at or above this value (top 30% by construction).
TAG_THRESHOLD = 1.0 - TAG_SHARE

# Scale used for each table: Work Activities -> Level, Work Context -> Context.
TABLE_SCALE = {"WA": "LV", "WC": "CX"}


def percentile_ranks(values: dict[str, float]) -> dict[str, float]:
    """Mid-rank percentile of every value inside the given population."""
    ordered = sorted(values.items(), key=lambda item: item[1])
    total = len(ordered)
    out: dict[str, float] = {}
    start = 0
    while start < total:
        stop = start
        while stop + 1 < total and ordered[stop + 1][1] == ordered[start][1]:
            stop += 1
        share = ((start + stop) / 2 + 0.5) / total
        for position in range(start, stop + 1):
            out[ordered[position][0]] = round(share, 4)
        start = stop + 1
    return out


def quantile(values: list[float], q: float) -> float:
    """Linear-interpolated quantile of an unsorted list."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * q
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def compute_tag_scores(
    values: dict[str, dict[str, dict[str, float]]], codes: list[str]
) -> dict[str, object]:
    """Score every signal for ``codes``.

    ``values`` maps code -> {"WA": {element: level}, "WC": {element: rating}}.
    Returns the percentile scores, the raw composites, the empirical 70th
    percentile threshold of each signal and the resulting tag counts.
    """
    component_pct: dict[tuple[str, str], dict[str, float]] = {}

    def ranks_for(table: str, element: str) -> dict[str, float]:
        key = (table, element)
        if key not in component_pct:
            series = {
                code: values[code][table][element]
                for code in codes
                if element in values.get(code, {}).get(table, {})
            }
            component_pct[key] = percentile_ranks(series)
        return component_pct[key]

    raw: dict[str, dict[str, float]] = {code: {} for code in codes}
    for signal in SIGNALS:
        sid = str(signal["id"])
        for table, element, weight in signal["weights"]:
            ranks = ranks_for(str(table), str(element))
            for code in codes:
                bucket = raw[code]
                bucket[sid] = bucket.get(sid, 0.0)
                if code in ranks:
                    bucket[sid] += float(weight) * ranks[code]

    scores: dict[str, dict[str, float]] = {code: {} for code in codes}
    thresholds: dict[str, dict[str, float]] = {}
    counts: dict[str, int] = {}
    for signal in SIGNALS:
        sid = str(signal["id"])
        series = {code: raw[code][sid] for code in codes}
        ranked = percentile_ranks(series)
        for code in codes:
            scores[code][sid] = ranked[code]
        thresholds[sid] = {
            "percentile": TAG_THRESHOLD,
            "raw": round(quantile(list(series.values()), TAG_THRESHOLD), 4),
        }
        counts[sid] = sum(1 for code in codes if ranked[code] >= TAG_THRESHOLD)
    return {
        "scores": scores,
        "raw": raw,
        "thresholds": thresholds,
        "counts": counts,
    }
