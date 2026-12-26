"""Russian translations for the dataset strings.

Uses the lightweight endpoint that powers the Chrome dictionary extension
(``clients5.google.com/translate_a/t``): it accepts many ``q=`` parameters and
returns a positionally aligned JSON array, which makes batching trivial.

Every translated string is cached in ``src/cache/translations.json`` so the
build only talks to the network for strings it has never seen before, and the
progress of a long run survives an interruption.

Two translation modes exist:

``plain``
    the string is sent as is (job titles, group titles);
``third_person``
    the string is an O*NET task statement written as an imperative ("Analyze
    data…").  Sent as ``"They analyze data…"``, the MT returns a third-person
    clause ("Они анализируют данные…") that ``ru_text.third_person`` turns back
    into a bare clause ("анализируют данные…").  Plain translation of an
    imperative produces instructions ("анализируйте данные") instead of
    descriptions, which is why the mode exists.  Its cache keys carry a
    ``third_person|`` prefix so the two readings never collide.
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request

from ru_text import fix_title_ru, third_person
from sources import CACHE, USER_AGENT

ENDPOINT = "https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=en&tl=ru"
CACHE_PATH = os.path.join(CACHE, "translations.json")

BATCH_ITEMS = 60          # max strings per request
BATCH_URL_LIMIT = 7000    # keep the encoded query string short
REQUEST_PAUSE = 0.3       # seconds between two requests
RETRIES = 3

MODES = {
    "plain": {"prefix": "", "query": "", "fix": fix_title_ru},
    "third_person": {"prefix": "third_person|", "query": "They ", "fix": third_person},
}


class Translator:
    """Batch translator with an on-disk cache."""

    def __init__(self, cache_path: str = CACHE_PATH) -> None:
        self.cache_path = cache_path
        self.cache: dict[str, str] = {}
        self.requests = 0
        if os.path.exists(cache_path):
            try:
                with open(cache_path, "r", encoding="utf-8") as handle:
                    self.cache = json.load(handle)
            except (OSError, ValueError):
                self.cache = {}

    # -- cache -----------------------------------------------------------
    def _save(self) -> None:
        os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
        tmp = self.cache_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(self.cache, handle, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, self.cache_path)

    # -- network ---------------------------------------------------------
    def _request(self, items: list[str]) -> list[str]:
        query = "".join("&q=" + urllib.parse.quote(text, safe="") for text in items)
        request = urllib.request.Request(
            ENDPOINT + query, headers={"User-Agent": USER_AGENT}
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if isinstance(payload, str):
            return [payload]
        out: list[str] = []
        for item in payload:
            out.append(str(item[0]) if isinstance(item, list) and item else str(item))
        return out

    def _translate_batch(self, items: list[str]) -> list[str]:
        for attempt in range(RETRIES):
            try:
                self.requests += 1
                result = self._request(items)
                if len(result) == len(items):
                    return result
                # Length mismatch: retry, then fall back to single requests.
                if len(items) == 1:
                    return result
            except Exception as exc:  # noqa: BLE001 - network hiccups are retried
                print(f"    [translate] retry {attempt + 1}: {exc}")
            time.sleep(1.5 * (attempt + 1))
        if len(items) > 1:
            out: list[str] = []
            for item in items:
                out.extend(self._translate_batch([item]))
            return out
        return [""]

    # -- public API ------------------------------------------------------
    def translate_many(self, texts: list[str], mode: str = "plain") -> dict[str, str]:
        """Return {english: russian} for all texts, translating only misses."""
        opts = MODES[mode]
        prefix, query_prefix, fix = opts["prefix"], opts["query"], opts["fix"]

        def key(text: str) -> str:
            return prefix + text

        def query(text: str) -> str:
            return query_prefix + text

        unique: list[str] = []
        seen: set[str] = set()
        for text in texts:
            if not text or text in seen:
                continue
            seen.add(text)
            if key(text) not in self.cache:
                unique.append(text)

        if unique:
            print(f"  translating {len(unique)} new strings ({mode})...")
            batch: list[str] = []
            encoded_size = 0

            def flush() -> None:
                nonlocal batch, encoded_size
                if not batch:
                    return
                translations = self._translate_batch([query(item) for item in batch])
                for source, target in zip(batch, translations):
                    value = fix(target)
                    self.cache[key(source)] = value if value else source
                batch = []
                encoded_size = 0
                self._save()
                time.sleep(REQUEST_PAUSE)

            for text in unique:
                size = len(urllib.parse.quote(query(text), safe="")) + 3
                if batch and (len(batch) >= BATCH_ITEMS or encoded_size + size > BATCH_URL_LIMIT):
                    flush()
                batch.append(text)
                encoded_size += size
            flush()

            # Throttled requests come back untranslated now and then; give
            # those strings a second, individual chance.
            stuck = [text for text in unique if self.cache.get(key(text), text) == text]
            if stuck:
                print(f"  retrying {len(stuck)} untranslated strings...")
                for text in stuck:
                    time.sleep(REQUEST_PAUSE + 0.2)
                    result = self._translate_batch([query(text)])
                    value = fix(result[0]) if result else ""
                    if value and value != text:
                        self.cache[key(text)] = value
                self._save()

            print(f"  translations done ({self.requests} requests)")

        return {text: self.cache.get(key(text), text) for text in texts if text}
