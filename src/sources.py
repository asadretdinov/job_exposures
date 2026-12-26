"""Fetch, cache and parse the external sources used by the build.

Every downloaded artifact is cached under ``src/cache/`` so that re-running the
build only touches the network for files that are still missing.

Note on the two taxonomies used here:
  * ``job_exposure.csv`` (Anthropic) uses plain SOC-2018 6-character codes
    such as ``15-1252``.
  * ``task_matches.csv`` / ``task_penetration.csv`` use O*NET-SOC 2010 codes
    such as ``15-1252.00``.
  The official 2019 crosswalk (``taxonomy/2019/walk.html``) bridges the two.
"""

from __future__ import annotations

import collections
import csv
import io
import os
import re
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "src", "cache")

ONET_ZIP_URL = "https://www.onetcenter.org/dl_files/database/db_30_2_text.zip"
WALK_URL = "https://www.onetcenter.org/taxonomy/2019/walk.html"
STRUCTURE_URL = "https://www.onetcenter.org/taxonomy/2019/structure.html"
CLUSTERS_URL = "https://www.mynextmove.org/find/clusters"
LABELSET_URL = "https://raw.githubusercontent.com/openai/GPTs-are-GPTs/main/data/full_labelset.tsv"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


# --------------------------------------------------------------------------
# low level download helpers
# --------------------------------------------------------------------------

def _download(url: str, timeout: int = 300, retries: int = 3) -> bytes:
    """Download ``url`` with a browser User-Agent and a couple of retries."""
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:  # noqa: BLE001 - network errors are retried
            last_error = exc
            time.sleep(2 + 3 * attempt)
    raise RuntimeError(f"failed to download {url}: {last_error}")


def cached_bytes(name: str, url: str, timeout: int = 300) -> bytes:
    """Return the cached copy of ``url``, downloading it on first use."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, name)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as handle:
            return handle.read()
    payload = _download(url, timeout=timeout)
    with open(path, "wb") as handle:
        handle.write(payload)
    return payload


def cached_text(name: str, url: str, timeout: int = 300) -> str:
    return cached_bytes(name, url, timeout=timeout).decode("utf-8", errors="replace")


# --------------------------------------------------------------------------
# O*NET database 30.2 (text release)
# --------------------------------------------------------------------------

def onet_file(member: str) -> str:
    """Return the local path of an extracted O*NET database table."""
    os.makedirs(CACHE, exist_ok=True)
    local = os.path.join(CACHE, member)
    if os.path.exists(local) and os.path.getsize(local) > 0:
        return local
    blob = cached_bytes("db_30_2_text.zip", ONET_ZIP_URL, timeout=600)
    archive = zipfile.ZipFile(io.BytesIO(blob))
    with archive.open("db_30_2_text/" + member) as source, open(local, "wb") as target:
        while True:
            chunk = source.read(1 << 20)
            if not chunk:
                break
            target.write(chunk)
    return local


def read_onet_table(member: str) -> tuple[list[str], list[list[str]]]:
    """Read a TAB separated O*NET table, returning (header, rows)."""
    path = onet_file(member)
    with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
        lines = handle.read().splitlines()
    header = lines[0].split("\t")
    rows = [line.split("\t") for line in lines[1:] if line.strip()]
    return header, rows


def load_job_zones() -> dict[str, int]:
    """Map 6-character SOC code -> O*NET Job Zone (1..5)."""
    header, rows = read_onet_table("Job Zones.txt")
    index = {name: pos for pos, name in enumerate(header)}
    code_at = index["O*NET-SOC Code"]
    zone_at = index["Job Zone"]
    zones: dict[str, int] = {}
    for row in rows:
        code = row[code_at][:7]  # "11-1011.00" -> "11-1011"
        try:
            zone = int(float(row[zone_at]))
        except ValueError:
            continue
        if 1 <= zone <= 5:
            zones[code] = zone
    return zones


def _load_scaled_elements(member: str, wanted_scales: tuple[str, ...]) -> dict[str, dict[str, dict[str, float]]]:
    """Read an O*NET element table into {soc: {element_id: {scale: value}}}."""
    header, rows = read_onet_table(member)
    index = {name: pos for pos, name in enumerate(header)}
    code_at = index["O*NET-SOC Code"]
    element_at = index["Element ID"]
    scale_at = index["Scale ID"]
    value_at = index["Data Value"]
    out: dict[str, dict[str, dict[str, float]]] = {}
    for row in rows:
        if len(row) <= max(code_at, element_at, scale_at, value_at):
            continue
        scale = row[scale_at]
        if scale not in wanted_scales:
            continue
        try:
            value = float(row[value_at])
        except ValueError:
            continue
        code = row[code_at].strip()
        element = row[element_at].strip()
        out.setdefault(code, {}).setdefault(element, {})[scale] = value
    return out


def load_work_activities() -> dict[str, dict[str, dict[str, float]]]:
    """{code: {element_id: {"IM": value, "LV": value}}} for Work Activities."""
    return _load_scaled_elements("Work Activities.txt", ("IM", "LV"))


def load_work_context() -> dict[str, dict[str, dict[str, float]]]:
    """{code: {element_id: {"CX": value}}} for Work Context."""
    return _load_scaled_elements("Work Context.txt", ("CX", "CT"))


def load_element_names(member: str) -> dict[str, str]:
    """{element_id: element_name} for an O*NET element table."""
    header, rows = read_onet_table(member)
    index = {name: pos for pos, name in enumerate(header)}
    element_at = index["Element ID"]
    name_at = index["Element Name"]
    names: dict[str, str] = {}
    for row in rows:
        if len(row) > max(element_at, name_at):
            names.setdefault(row[element_at].strip(), row[name_at].strip())
    return names


def load_content_model() -> dict[str, str]:
    """{element_id: O*NET definition} for every Content Model element."""
    header, rows = read_onet_table("Content Model Reference.txt")
    index = {name: pos for pos, name in enumerate(header)}
    element_at = index["Element ID"]
    desc_at = index["Description"]
    out: dict[str, str] = {}
    for row in rows:
        if len(row) > max(element_at, desc_at):
            out.setdefault(row[element_at].strip(), row[desc_at].strip())
    return out


# --------------------------------------------------------------------------
# Eloundou et al. 2023, "GPTs are GPTs" — theoretical task-level capability (beta)
# --------------------------------------------------------------------------

def task_id(raw: str) -> str:
    """Normalise an O*NET Task ID: the labelset writes ``8823.0``, O*NET ``8823``."""
    text = (raw or "").strip()
    try:
        return str(int(float(text)))
    except ValueError:
        return text


def load_task_beta() -> tuple[dict[tuple[str, str], float], dict[str, list[float]]]:
    """Task-level theoretical capability ratings from the GPTs-are-GPTs labelset.

    ``beta`` is the paper's exposure rating for one O*NET task: 1.0 when GPT-4
    alone could cut the time in half, 0.5 when it needs complementary software,
    0.0 when neither works.  Codes are O*NET-SOC 2019, so callers resolve them
    through the 2010 → 2019 crosswalk or fall back to the exact task statement.

    Returns ``({(code, task_id): beta}, {task_text: [beta, ...]})``.  The file
    starts with a UTF-8 BOM that would otherwise glue itself to the first column
    name, so the text is stripped before parsing.
    """
    raw = cached_text("gpts_labelset.tsv", LABELSET_URL).lstrip("\ufeff")
    by_key: dict[tuple[str, str], float] = {}
    by_text: dict[str, list[float]] = collections.defaultdict(list)
    for row in csv.DictReader(io.StringIO(raw), delimiter="\t"):
        value = (row.get("beta") or "").strip()
        if not value:
            continue
        try:
            beta = float(value)
        except ValueError:
            continue
        code = (row.get("O*NET-SOC Code") or "").strip()
        identifier = task_id(row.get("Task ID") or "")
        text = (row.get("Task") or "").strip()
        if code and identifier:
            by_key[(code, identifier)] = beta
        if text:
            by_text[text].append(beta)
    return by_key, dict(by_text)


# --------------------------------------------------------------------------
# HTML tables on onetcenter.org
# --------------------------------------------------------------------------

_TAG = re.compile(r"<[^>]*>")
_CELL = re.compile(r"<t[hd][^>]*>([\s\S]*?)</t[hd]>")
_ROW = re.compile(r"<tr[^>]*>([\s\S]*?)</tr>")


def _cell_text(raw: str) -> str:
    text = _TAG.sub("", raw)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&#39;", "'")
    return re.sub(r"\s+", " ", text).strip()


def html_rows(markup: str) -> list[list[str]]:
    """Extract every table row of an HTML document as a list of cell texts."""
    rows: list[list[str]] = []
    for raw_row in _ROW.findall(markup):
        cells = [_cell_text(cell) for cell in _CELL.findall(raw_row)]
        if cells:
            rows.append(cells)
    return rows


def walk_map() -> dict[str, list[str]]:
    """O*NET-SOC 2010 code (``15-1252.00``) -> list of 2019 codes."""
    markup = cached_text("walk.html", WALK_URL)
    mapping: dict[str, list[str]] = {}
    for cells in html_rows(markup):
        if len(cells) < 4 or not re.match(r"^\d{2}-\d{4}\.\d{2}$", cells[0]):
            continue
        targets = mapping.setdefault(cells[0], [])
        if cells[2] and cells[2] not in targets:
            targets.append(cells[2])
    return mapping


def structure_titles() -> tuple[dict[str, str], dict[str, str]]:
    """Return (major_group_titles, four_char_group_titles).

    Keys are ``"11"`` for major groups and ``"11-1"`` for the 4-character
    prefix.  Some 4-character prefixes describe a broad occupation instead of
    a minor group, so minor groups win when both exist.
    """
    markup = cached_text("structure.html", STRUCTURE_URL)
    major: dict[str, str] = {}
    minor: dict[str, str] = {}
    broad: dict[str, str] = {}
    code_pattern = re.compile(r"^\d{2}-\d{4}$")
    for cells in html_rows(markup):
        if len(cells) < 6:
            continue
        major_code, minor_code, broad_code = cells[0], cells[1], cells[2]
        code = major_code or minor_code or broad_code or cells[3]
        if not code_pattern.match(code):
            continue
        if major_code:
            major[major_code[:2]] = cells[5]
        elif minor_code:
            minor[minor_code[:4]] = cells[5]
        elif broad_code:
            broad.setdefault(broad_code[:4], cells[5])
    for key, title in broad.items():
        minor.setdefault(key, title)
    return major, minor


# --------------------------------------------------------------------------
# My Next Move career clusters (2024 framework, 14 clusters)
# --------------------------------------------------------------------------

_PROFILE = re.compile(r"/profile/summary/(\d{2}-\d{4}\.\d{2})")
_CLUSTER_LINK = re.compile(r"[?]cc=(\d+)\"[^>]*>([^<]*)")


def cluster_pages() -> list[dict[str, object]]:
    """Return the 14 career clusters with the 6-character SOC codes they list."""
    landing = cached_text("clusters.html", CLUSTERS_URL)
    clusters: list[dict[str, object]] = []
    seen: set[str] = set()
    for cc, raw_name in _CLUSTER_LINK.findall(landing):
        if cc in seen:
            continue
        seen.add(cc)
        path = os.path.join(CACHE, f"clusters_{cc}.html")
        fresh = not os.path.exists(path)
        markup = cached_text(f"clusters_{cc}.html", f"{CLUSTERS_URL}?cc={cc}")
        if fresh:
            time.sleep(1)  # be gentle with mynextmove.org
        codes = sorted({code[:7] for code in _PROFILE.findall(markup)})
        clusters.append(
            {
                "cc": cc,
                "name": raw_name.replace("&amp;", "&").strip(),
                "codes": codes,
            }
        )
    return clusters


# --------------------------------------------------------------------------
# the three CSV files shipped in the repository root
# --------------------------------------------------------------------------

def project_csv(name: str) -> str:
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        raise FileNotFoundError(f"missing input file: {path}")
    return path
