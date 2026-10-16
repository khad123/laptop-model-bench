"""Fetch and freeze the capability-suite item set behind one explicit gate.

This module is the **only** place in the project that opens a socket to the outside world, and it
does so only with ``--download`` **and** an interactive ``y`` (§9.1). Without both it prints the
plan and exits 0 having made no request. ``scripts/run_capability_suite.py`` and everything it
imports stay network-free, which is why ``urllib`` lives here and nowhere else in the runner path.

On download it writes ``tasks/capability-suite-v1/{manifest.json,items.jsonl,sources.json}``:

* ``manifest.json`` is Task 1's frozen contract. It is self-verifying
  (``manifest_sha256 == manifest_digest(value)``), it records ``models`` (the §20 model set) and
  ``task_counts`` (the per-suite counts actually drawn), and it carries **no** retrieval timestamp,
  so two identical freezes produce byte-identical manifests (§13).
* ``items.jsonl`` carries every frozen payload, so the runner never parses a source file, resolves
  an upstream path or touches the network.
* ``sources.json`` carries the clock: per file, the URL, dataset revision, SHA-256, byte size,
  retrieval timestamp and licence. Provenance **merges, never truncates** (R50), so a later subset
  fetch cannot drop a previously recorded file.

**MMLU-Pro is fetched as rows through the datasets-server JSON API**, 100 rows per request, never as
parquet: stdlib ``json`` cannot read parquet and this project allows no third-party reader in
``scripts/``. The endpoint honours ``revision=`` (so the fetch is pinnable) and rate-limits a burst
at 121 requests — measured on this machine — so the transport pauses ``MMLU_PAGE_DELAY_SECONDS``
between page requests, retries HTTP 429/5xx and transient transport errors on a capped exponential
backoff (``RETRY_ATTEMPTS`` attempts, at most ``RETRY_MAX_SECONDS`` apart), and refuses rather than
writing a partial freeze.

Every refusal has its own message (R49): a missing source, a hash mismatch and a short read are
three different causes and never share one string. Missing data is never coerced to a count or an
empty string.

**Task 5 owns ``SCORER_VERSION`` and ``CHECKER_VERSION``; this module defines neither.** They live in
``capability_suite.scoring`` and are recorded here and inside ``suite_digest``. ``freeze`` takes them
as parameters rather than reading a module constant, and ``main`` passes
``scoring.SCORER_VERSION`` / ``scoring.CHECKER_VERSION`` -- the single-home rule of Task 2's review
finding #4 (R58).
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from capability_suite import data as suite_data
from capability_suite import manifest
from capability_suite import scoring
from capability_suite.manifest import (
    BFCL_IRRELEVANCE,
    DEFAULT_COUNTS,
    IFEVAL_MAX_REQUIRED_SENTENCES,
    IFEVAL_MAX_REQUIRED_WORDS,
    MMLU_PRO_NUM_CHOICES,
    SEED,
    TASKS_DIR,
)
from run_clean_baseline import atomic_write_json
from standard100.data import canonical_json

#: The 2 GiB of headroom the fetch must leave behind (§9.1).
MIN_FREE_GIB = 2.0
#: A descriptive agent, so Hugging Face can see who is asking rather than blocking an anonymous bot.
USER_AGENT = "laptop-model-bench/1.0 capability-suite-fetch (stdlib urllib)"
#: The measured 429 burst: retry with capped exponential backoff, then refuse rather than freeze
#: partially. Eight attempts survive the alternating 429/502/503 outage the rows endpoint showed
#: (R76).
RETRY_ATTEMPTS = 8
RETRY_BASE_SECONDS = 2.0
#: The backoff ceiling (R76): a long outage must not produce an absurd wait.
RETRY_MAX_SECONDS = 60.0
REQUEST_TIMEOUT_SECONDS = 60
#: The served page size (§9.1), matching ``num_rows_per_page`` on the rows endpoint.
MMLU_PRO_PAGE = 100
#: The polite pause between MMLU-Pro page requests (R76): a burst of 121 paged requests returns
#: HTTP 429, so paging waits this long between pages -- never before the first or after the last.
MMLU_PAGE_DELAY_SECONDS = 1.0

IFEVAL_REPO = "google/IFEval"
IFEVAL_REVISION = "966cd89545d6b6acfd7638bc708b98261ca58e84"
IFEVAL_FILENAME = "ifeval_input_data.jsonl"
IFEVAL_PROMPT_COUNT = 541
IFEVAL_BYTES = 207_111
IFEval_URL = f"https://huggingface.co/datasets/{IFEVAL_REPO}/resolve/{IFEVAL_REVISION}/{IFEVAL_FILENAME}"

MMLU_PRO_REPO = "TIGER-Lab/MMLU-Pro"
MMLU_PRO_REVISION = "b189ec765aa7ed75c8acfea42df31dfae71f97be"
MMLU_PRO_FILE = "data/test-00000-of-00001.parquet"
MMLU_PRO_ROW_COUNT = 12_032
#: The source key ``sources.json`` records for the assembled MMLU-Pro test rows. ``MMLU_PRO_FILE``
#: above is the upstream origin and is carried per item as ``upstream_file``, never as the hashed
#: artifact: every item's ``source.file`` names the ``sources`` entry whose ``sha256`` is that
#: item's ``source_sha256``.
MMLU_PRO_SOURCE_KEY = "mmlu_pro_test_rows"
MMLU_PRO_INFO_URL = (
    "https://datasets-server.huggingface.co/info"
    f"?dataset={MMLU_PRO_REPO}&revision={MMLU_PRO_REVISION}"
)
MMLU_PRO_ROWS_URL = (
    "https://datasets-server.huggingface.co/rows"
    f"?dataset={MMLU_PRO_REPO}&config=default&split=test&revision={MMLU_PRO_REVISION}"
)
_MMLU_PRO_INFO_TEMPLATE = (
    "https://datasets-server.huggingface.co/info?dataset={repo}&revision={revision}"
)
_MMLU_PRO_ROWS_TEMPLATE = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset={repo}&config=default&split=test&revision={revision}"
)

BFCL_REPO = "gorilla-llm/Berkeley-Function-Calling-Leaderboard"
BFCL_REVISION = "61fc0608cfd831fcfbbaa676ebdfef0ed963eeda"
BFCL_URL = f"https://huggingface.co/datasets/{BFCL_REPO}/resolve/{BFCL_REVISION}/"
#: The verified line counts of the seven category files and the six possible-answer files.
BFCL_CATEGORY_COUNTS: dict[str, int] = {
    "simple": 400,
    "multiple": 200,
    "parallel": 200,
    "parallel_multiple": 200,
    "java": 100,
    "javascript": 50,
    "irrelevance": 240,
}
BFCL_POSSIBLE_ANSWER_COUNTS: dict[str, int] = {
    "simple": 400,
    "multiple": 200,
    "parallel": 200,
    "parallel_multiple": 200,
    "java": 100,
    "javascript": 50,
}

LICENCE_IFEVAL = "apache-2.0"
LICENCE_MMLU_PRO = "mit"
LICENCE_BFCL = "apache-2.0"

#: The version naming the BFCL type-dialect translation applied at freeze time. It is recorded in
#: ``selection.bfcl_schema_translation`` and is an implicit part of the protocol change, because
#: ``capability_suite.data.PROMPT_TEMPLATE_VERSIONS["bfcl"]`` names it and that version is a
#: ``suite_digest`` component (§9.2): the frozen payload is exactly what is sent, so translating it
#: at request time would make the sent request a derived artifact.
BFCL_SCHEMA_TRANSLATION_VERSION = "bfcl-tools-json-schema-v1"

#: BFCL's own Python-ish type names -> the JSON Schema type each means. Anything already a JSON
#: Schema type name passes through; anything else has its ``"type"`` key dropped, which is valid
#: permissive JSON Schema rather than a guess, and is counted by original name.
BFCL_TYPE_MAP: dict[str, str] = {
    "dict": "object",
    "float": "number",
    "int": "integer",
    "long": "integer",
    "str": "string",
    "String": "string",
    "bool": "boolean",
    "Boolean": "boolean",
    "list": "array",
    "tuple": "array",
    "Array": "array",
    "ArrayList": "array",
}
#: The JSON Schema type names a BFCL schema value may already carry; these are left untouched.
JSON_SCHEMA_TYPES = frozenset(
    {"object", "number", "integer", "string", "boolean", "array", "null"}
)

#: A disk-planning allowance: the pinned IFEval size, the design's MMLU-Pro parquet size (a lower
#: bound for the larger rows payload) and the design's ≈1.59 MiB BFCL estimate. It only has to be
#: honest enough to check the 2 GiB floor before the first request.
EXPECTED_FETCH_BYTES = IFEVAL_BYTES + 4_144_185 + 1_667_235

#: The caveat recorded for the IFEval prompts that keep a language check beside a scoreable one
#: (plan Ambiguity 7): prompt-level strict is all-or-nothing, so those prompts can only fail
#: spuriously, and their strict result is an upper bound on the truth.
IFEVAL_LANGUAGE_MIXED_CAVEAT = (
    "The ifeval:language_mixed_kept prompts carry a language: instruction alongside at least one "
    "scoreable instruction and are kept, because eligibility excludes only a prompt whose "
    "instructions are entirely language:. Prompt-level strict scoring is all-or-nothing and this "
    "project has no language checker, so their strict result is an upper bound on the truth: it can "
    "fail spuriously, never pass spuriously."
)

#: §9.2's selection rule, written down so the manifest never re-derives the item set from prose.
SELECTION_RULE = (
    "sha256(f'{suite}|{seed}|{stratum}|{item_id}') ascending within each stratum; "
    "ifeval round-robin over the instruction types, mmlu_pro proportional with a floor of "
    f"{manifest.MMLU_PRO_ALLOCATION_FLOOR}, bfcl one equal share per AST category plus the "
    "irrelevance stratum"
)

Opener = Callable[[str], bytes]

_SUITE_ORDER = {suite: index for index, suite in enumerate(manifest.SUITES)}

__all__ = [
    "BFCL_CATEGORY_COUNTS",
    "BFCL_POSSIBLE_ANSWER_COUNTS",
    "BFCL_REVISION",
    "BFCL_SCHEMA_TRANSLATION_VERSION",
    "BFCL_TYPE_MAP",
    "BFCL_URL",
    "EXPECTED_FETCH_BYTES",
    "IFEVAL_LANGUAGE_MIXED_CAVEAT",
    "IFEVAL_PROMPT_COUNT",
    "IFEVAL_REVISION",
    "IFEval_URL",
    "JSON_SCHEMA_TYPES",
    "MIN_FREE_GIB",
    "MMLU_PAGE_DELAY_SECONDS",
    "MMLU_PRO_INFO_URL",
    "MMLU_PRO_PAGE",
    "MMLU_PRO_REVISION",
    "MMLU_PRO_ROW_COUNT",
    "MMLU_PRO_ROWS_URL",
    "MMLU_PRO_SOURCE_KEY",
    "RETRY_ATTEMPTS",
    "RETRY_BASE_SECONDS",
    "RETRY_MAX_SECONDS",
    "USER_AGENT",
    "build_plan",
    "check_disk",
    "discover_model_names",
    "fetch_bfcl",
    "fetch_ifeval",
    "fetch_json",
    "fetch_rows",
    "freeze",
    "main",
    "translate_bfcl_functions",
    "translate_bfcl_type",
    "translate_parameters",
    "write_frozen",
]


# --------------------------------------------------------------------------------------
# The gate's plan (§9.1): every URL, revision, expected size and expected count, no request.
# --------------------------------------------------------------------------------------


def build_plan() -> list[str]:
    """Return the printed plan: no socket is opened and no file is read to produce it."""
    lines = [
        f"Capability-suite fetch plan (nothing is downloaded without --download and a 'y'; "
        f"{MIN_FREE_GIB} GiB must remain free):",
        f"  IFEval    {IFEval_URL}",
        f"            revision={IFEVAL_REVISION} file={IFEVAL_FILENAME} "
        f"prompts={IFEVAL_PROMPT_COUNT} bytes={IFEVAL_BYTES}",
        f"  MMLU-Pro  {MMLU_PRO_INFO_URL}",
        f"  MMLU-Pro  {MMLU_PRO_ROWS_URL}&offset=0&length={MMLU_PRO_PAGE}",
        f"            revision={MMLU_PRO_REVISION} rows={MMLU_PRO_ROW_COUNT} "
        f"page={MMLU_PRO_PAGE} file={MMLU_PRO_FILE}",
    ]
    for category, count in sorted(BFCL_CATEGORY_COUNTS.items()):
        lines.append(f"  BFCL      {BFCL_URL}BFCL_v3_{category}.json")
        lines.append(f"            revision={BFCL_REVISION} records={count}")
    for category, count in sorted(BFCL_POSSIBLE_ANSWER_COUNTS.items()):
        lines.append(f"  BFCL      {BFCL_URL}possible_answer/BFCL_v3_{category}.json")
        lines.append(f"            revision={BFCL_REVISION} records={count}")
    lines.append(
        "  Models    every non-mmproj *.gguf snapshot under the Hugging Face hub (§20), "
        "overridable with --models"
    )
    return lines


# --------------------------------------------------------------------------------------
# The transport: stdlib urllib, one descriptive UA, bounded backoff, no partial freeze.
# --------------------------------------------------------------------------------------


def _open(url: str) -> bytes:
    """Return ``url``'s body, with the descriptive user agent this project is allowed to send."""
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return response.read()


def _resolve(opener: Opener | None) -> Opener:
    """Resolve the default opener at call time, so a test patch of ``_open`` always takes effect.

    Binding ``_open`` as a default argument would freeze it at import, and a gate test that patches
    ``_open`` to refuse a request could then pass while the real network was reached.
    """
    return _open if opener is None else opener


def _fetch(url: str, opener: Opener) -> bytes:
    """Return ``url``'s body, backing off on HTTP 429/5xx and transient transport errors.

    A partial freeze is worse than a refusal, so the last failure raises rather than returning a
    short body. A rate limit or a server error is retried on the same capped schedule as a dropped
    connection (``URLError``, a socket timeout): the rows endpoint's outage alternates HTTP statuses
    and transport errors, so both must be survived. A 4xx that is not a 429 is *not* retried -- the
    server is saying the request is wrong and repeating it would only waste the rate limit. When the
    attempts are exhausted the refusal names the last cause: the status for an HTTP failure, the
    error itself for a transport one.
    """
    last_status: Any = None
    last_error: Exception | None = None
    for attempt in range(RETRY_ATTEMPTS):
        try:
            return opener(url)
        except HTTPError as error:
            if error.code != 429 and error.code < 500:
                raise
            last_status = error.code
            last_error = None
        except (URLError, TimeoutError) as error:
            last_status = None
            last_error = error
        if attempt + 1 < RETRY_ATTEMPTS:
            time.sleep(min(RETRY_BASE_SECONDS * 2 ** attempt, RETRY_MAX_SECONDS))
    if last_error is not None:
        raise RuntimeError(
            f"Refusing the fetch: {url} failed with {last_error!r} on all {RETRY_ATTEMPTS} attempts"
        )
    raise RuntimeError(
        f"Refusing the fetch: {url} answered HTTP {last_status} on all {RETRY_ATTEMPTS} attempts"
    )


def fetch_json(url: str, *, opener: Opener | None = None) -> Any:
    """Return ``url`` decoded as JSON, refusing a body that is not."""
    body = _fetch(url, _resolve(opener))
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Response from {url} is not valid JSON: {exc}") from exc


def _parse_jsonl(body: bytes, name: str) -> list[dict[str, Any]]:
    """Parse JSONL, naming the file and the line of anything that is not one object per line."""
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{name} is not valid UTF-8: {exc}") from exc
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{name} line {line_number} is not valid JSON: {exc}") from exc
        if not isinstance(record, dict):
            raise ValueError(f"{name} line {line_number} is not a JSON object")
        records.append(record)
    return records


def _info_url(revision: str) -> str:
    return f"{_MMLU_PRO_INFO_TEMPLATE.format(repo=MMLU_PRO_REPO, revision=revision)}"


def _rows_url(revision: str, offset: int) -> str:
    return (
        f"{_MMLU_PRO_ROWS_TEMPLATE.format(repo=MMLU_PRO_REPO, revision=revision)}"
        f"&offset={offset}&length={MMLU_PRO_PAGE}"
    )


def fetch_rows(
    revision: str, *, opener: Opener | None = None, expected_rows: int = MMLU_PRO_ROW_COUNT,
    page_delay: float | None = None,
) -> list[dict[str, Any]]:
    """Return every MMLU-Pro test row, paged through the datasets-server JSON API.

    The info endpoint is read first for the row count and the feature set, then the rows endpoint is
    paged until that count is reached. The served count must be the pinned one (§9.1: "the fetch
    step verifies the field set and the item count (must be 12,032) and refuses otherwise"), and a
    page that reports another running total or is short or long refuses: a freeze built on a
    partial page is not the frozen item set. ``expected_rows`` exists only so a fixture can drive a
    small row set; ``main`` never passes it, so a production fetch always enforces the pin.

    ``page_delay`` is the polite pause between page requests (R76), defaulting to
    :data:`MMLU_PAGE_DELAY_SECONDS` read at call time; it is slept only *between* pages, never before
    the first or after the last, so a single-page fetch (and ``fetch_ifeval`` / ``fetch_bfcl``, which
    page not at all) waits not at all. It is a parameter so a test can drive paging without waiting.
    """
    delay = MMLU_PAGE_DELAY_SECONDS if page_delay is None else page_delay
    info = fetch_json(_info_url(revision), opener=opener)
    dataset = info.get("dataset_info") if isinstance(info, dict) else None
    default = dataset.get("default") if isinstance(dataset, dict) else None
    if not isinstance(default, dict):
        raise ValueError(f"MMLU-Pro info for revision {revision} records no default config")
    split = (default.get("splits") or {}).get("test") if isinstance(default.get("splits"), dict) else None
    if not isinstance(split, dict):
        raise ValueError(f"MMLU-Pro info for revision {revision} records no test split")
    total = split.get("num_examples")
    if not isinstance(total, int) or isinstance(total, bool) or total < 1:
        raise ValueError(f"MMLU-Pro test split records no row count: {total!r}")
    if total != expected_rows:
        raise ValueError(
            f"MMLU-Pro test split serves {total} rows, not the pinned {expected_rows}"
        )

    required = ("question_id", "question", "options", "answer_index", "category")
    missing = [name for name in required if name not in _feature_names(default.get("features"))]
    if missing:
        raise ValueError(f"MMLU-Pro rows are missing the fields: {', '.join(missing)}")

    rows: list[dict[str, Any]] = []
    offset = 0
    pages = 0
    while len(rows) < total:
        if pages > 0:
            time.sleep(delay)
        page = fetch_json(_rows_url(revision, offset), opener=opener)
        pages += 1
        if not isinstance(page, dict):
            raise ValueError(f"MMLU-Pro page at offset {offset} is not a JSON object")
        if page.get("num_rows_total") != total:
            raise ValueError(
                f"MMLU-Pro page at offset {offset} reports {page.get('num_rows_total')} rows, "
                f"the info endpoint {total}"
            )
        entries = page.get("rows")
        if not isinstance(entries, list):
            raise ValueError(f"MMLU-Pro page at offset {offset} carries no row list")
        wanted = min(MMLU_PRO_PAGE, total - len(rows))
        if len(entries) != wanted:
            raise ValueError(
                f"MMLU-Pro page at offset {offset} returned {len(entries)} of {wanted} rows"
            )
        for index, entry in enumerate(entries):
            rows.append(_row_payload(entry, offset + index, required))
        offset += wanted
    if len(rows) != total:
        raise ValueError(f"MMLU-Pro rows overshot: {len(rows)} of {total}")
    return rows


def _feature_names(features: Any) -> set[str]:
    """Read feature names from either served shape: a mapping of name to type, or a list of dicts."""
    if isinstance(features, dict):
        return {name for name in features if isinstance(name, str)}
    if isinstance(features, list):
        return {
            entry.get("name") for entry in features
            if isinstance(entry, dict) and isinstance(entry.get("name"), str)
        }
    return set()


def _row_payload(entry: Any, index: int, required: tuple[str, ...]) -> dict[str, Any]:
    """Return one served row, refusing one that does not carry every field the suites need."""
    row = entry.get("row") if isinstance(entry, dict) else None
    if not isinstance(row, dict):
        raise ValueError(f"MMLU-Pro row {index} is not a JSON object")
    missing = [name for name in required if name not in row]
    if missing:
        raise ValueError(f"MMLU-Pro row {index} is missing the fields: {', '.join(missing)}")
    return row


def fetch_ifeval(*, opener: Opener | None = None) -> list[dict[str, Any]]:
    """Return IFEval's 541 prompts, refusing a count or a record that is not the pinned one."""
    records = _parse_jsonl(_fetch(IFEval_URL, _resolve(opener)), IFEVAL_FILENAME)
    if len(records) != IFEVAL_PROMPT_COUNT:
        raise ValueError(
            f"{IFEVAL_FILENAME} carries {len(records)} prompts, not the pinned {IFEVAL_PROMPT_COUNT}"
        )
    required = ("key", "prompt", "instruction_id_list", "kwargs")
    for index, record in enumerate(records):
        missing = [name for name in required if name not in record]
        if missing:
            raise ValueError(
                f"{IFEVAL_FILENAME} record {index} is missing the fields: {', '.join(missing)}"
            )
    return records


def _bfcl_url(category: str) -> str:
    return f"{BFCL_URL}BFCL_v3_{category}.json"


def _bfcl_possible_answer_url(category: str) -> str:
    return f"{BFCL_URL}possible_answer/BFCL_v3_{category}.json"


def fetch_bfcl(
    *, opener: Opener | None = None
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    """Return BFCL's seven category files and its six possible-answer files, refusing a wrong count."""
    opener = _resolve(opener)
    categories: dict[str, list[dict[str, Any]]] = {}
    for category, expected in BFCL_CATEGORY_COUNTS.items():
        name = f"BFCL_v3_{category}.json"
        records = _parse_jsonl(_fetch(_bfcl_url(category), opener), name)
        if len(records) != expected:
            raise ValueError(f"{name} carries {len(records)} records, not the pinned {expected}")
        categories[category] = records
    answers: dict[str, list[dict[str, Any]]] = {}
    for category, expected in BFCL_POSSIBLE_ANSWER_COUNTS.items():
        name = f"possible_answer/BFCL_v3_{category}.json"
        records = _parse_jsonl(_fetch(_bfcl_possible_answer_url(category), opener), name)
        if len(records) != expected:
            raise ValueError(f"{name} carries {len(records)} records, not the pinned {expected}")
        answers[category] = records
    return categories, answers


# --------------------------------------------------------------------------------------
# The disk floor and the model set
# --------------------------------------------------------------------------------------


def check_disk(directory: Path, required_bytes: int, floor_gib: float = MIN_FREE_GIB) -> str | None:
    """Return a refusal when the fetch would leave less than ``floor_gib`` free, else ``None``.

    The resolution is taken on the nearest existing ancestor, because the frozen tree does not exist
    before the first fetch and a not-yet-created directory has no free space of its own to measure.
    """
    target = Path(directory)
    while not target.exists() and target != target.parent:
        target = target.parent
    free = shutil.disk_usage(target).free
    floor = floor_gib * 1024 ** 3
    if free - required_bytes < floor:
        return (
            f"Refusing the fetch: {free / 1024 ** 3:.2f} GiB free, {required_bytes} bytes required, "
            f"which would leave less than the {floor_gib} GiB floor."
        )
    return None


def discover_model_names(hub: Path | None = None) -> list[str]:
    """Return the §20 model set: every non-mmproj ``*.gguf`` snapshot under the hub, sorted.

    R69: there is exactly one discovery rule and :func:`capability_suite.runner.discover_models`
    owns it, so this is a thin adapter over it rather than a second copy -- a synthetic hub carrying
    an excluded model changes both lists the same way, and a ``*-mmproj.gguf`` (the trailing form,
    not only the ``mmproj-`` prefix) is excluded from both. The names are returned sorted by name,
    which is this caller's own presentation order; the runner's own order is by model id.
    """
    from capability_suite import runner

    return sorted(path.name for path in runner.discover_models(hub))


# --------------------------------------------------------------------------------------
# The pure core: no network, no clock, no filesystem.
# --------------------------------------------------------------------------------------


def translate_bfcl_type(type_name: str) -> str | None:
    """Return the JSON Schema type a BFCL dialect name means, or ``None`` when it must be dropped.

    A name already in JSON Schema is returned unchanged, so a caller can leave it alone; an
    unrecognised name is ``None`` and its ``"type"`` key is dropped rather than guessed at.
    """
    if type_name in BFCL_TYPE_MAP:
        return BFCL_TYPE_MAP[type_name]
    if type_name in JSON_SCHEMA_TYPES:
        return type_name
    return None


def translate_parameters(
    parameters: Any, mapped: dict[str, int], dropped: dict[str, int]
) -> Any:
    """Return ``parameters`` with every nested ``"type"`` translated; count by original name.

    Recurses through a schema's ``properties`` (and their nested properties), ``items`` (a schema or
    a list of schemas) and ``additionalProperties``. ``mapped``/``dropped`` are counters updated in
    place: a dialect name that was rewritten, and an unrecognised name whose ``"type"`` key was
    dropped. A name that never occurred is absent from both, never recorded as ``0``; a value that
    was already JSON Schema is left untouched and counted nowhere. The input is never mutated.
    """
    return _translate_schema(parameters, mapped, dropped)


def translate_bfcl_functions(
    functions: Any, mapped: dict[str, int], dropped: dict[str, int]
) -> Any:
    """Return a copy of a BFCL ``function`` list with each function's ``parameters`` translated.

    The function's ``name`` and ``description`` are copied verbatim: only type values inside its
    ``parameters`` schema are rewritten.
    """
    if not isinstance(functions, list):
        return functions
    translated: list[Any] = []
    for function in functions:
        if not isinstance(function, dict):
            translated.append(function)
            continue
        entry = dict(function)
        if "parameters" in function:
            entry["parameters"] = _translate_schema(function["parameters"], mapped, dropped)
        translated.append(entry)
    return translated


def _translate_schema(node: Any, mapped: dict[str, int], dropped: dict[str, int]) -> Any:
    """Recursively translate one schema node, returning a new object and updating the counters."""
    if not isinstance(node, dict):
        return node
    result = dict(node)
    value = result.get("type")
    if isinstance(value, str):
        replacement = translate_bfcl_type(value)
        if replacement is None:
            # an unrecognised name -- including the frozen set's single literal "" (one node is
            # exactly ``"type": ""``) -- is dropped rather than guessed at; JSON Schema without a
            # "type" is permissive, not wrong
            del result["type"]
            dropped[value] = dropped.get(value, 0) + 1
        elif replacement != value:
            result["type"] = replacement
            mapped[value] = mapped.get(value, 0) + 1
    properties = result.get("properties")
    if isinstance(properties, dict):
        result["properties"] = {
            name: _translate_schema(schema, mapped, dropped)
            for name, schema in properties.items()
        }
    items = result.get("items")
    if isinstance(items, dict):
        result["items"] = _translate_schema(items, mapped, dropped)
    elif isinstance(items, list):
        result["items"] = [_translate_schema(entry, mapped, dropped) for entry in items]
    additional = result.get("additionalProperties")
    if isinstance(additional, dict):
        result["additionalProperties"] = _translate_schema(additional, mapped, dropped)
    return result


def freeze(
    raw: dict[str, Any],
    counts: dict[str, int] | None = None,
    *,
    models: list[str],
    scorer_version: str,
    checker_version: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build the frozen manifest and the item payloads from already-fetched sources.

    Pure: ``raw`` carries the fetched records; the retrieval timestamp it may hold is deliberately
    ignored, so two identical freezes produce identical manifests. ``models`` and the two version
    strings are parameters because they are the owner's declarations, not this function's guesses.

    An item nominated by several strata (241 of IFEval's prompts carry more than one instruction
    type) is drawn once, and its recorded ``stratum`` is the lexicographically first one that names
    it, so the per-item stratum never depends on which stratum happened to deal it first.
    """
    suite_counts = dict(DEFAULT_COUNTS) if counts is None else dict(counts)
    sources = raw["sources"]

    catalogue: dict[str, dict[str, Any]] = {}
    candidates: dict[str, dict[str, list[str]]] = {suite: {} for suite in manifest.SUITES}
    bfcl_mapped: dict[str, int] = {}
    bfcl_dropped: dict[str, int] = {}

    ifeval_exclusions = {
        "ifeval:language_only": 0,
        "ifeval:number_words_over_cap": 0,
        "ifeval:number_sentences_over_cap": 0,
    }
    ifeval_excluded: set[Any] = set()
    ifeval_mixed_kept = 0
    for index, record in enumerate(raw["ifeval"]):
        instructions = [str(item) for item in record["instruction_id_list"]]
        if not instructions:
            raise ValueError(f"IFEval prompt {record['key']} names no instruction type")
        language_only = all(item.startswith("language:") for item in instructions)
        words_over = any(value > IFEVAL_MAX_REQUIRED_WORDS
                         for value in _kwarg_values(record, "num_words"))
        sentences_over = any(value > IFEVAL_MAX_REQUIRED_SENTENCES
                             for value in _kwarg_values(record, "num_sentences"))
        if language_only:
            ifeval_exclusions["ifeval:language_only"] += 1
        if words_over:
            ifeval_exclusions["ifeval:number_words_over_cap"] += 1
        if sentences_over:
            ifeval_exclusions["ifeval:number_sentences_over_cap"] += 1
        if language_only or words_over or sentences_over:
            ifeval_excluded.add(record["key"])
            continue
        if any(item.startswith("language:") for item in instructions):
            ifeval_mixed_kept += 1
        _add(catalogue, candidates["ifeval"], f"ifeval:{record['key']}", "ifeval", instructions,
             {"prompt": record["prompt"],
              "instruction_id_list": instructions,
              "kwargs": copy.deepcopy(record["kwargs"])},
             _source_record(IFEVAL_REPO, IFEVAL_REVISION, IFEVAL_FILENAME, index,
                            str(record["key"])),
             IFEVAL_FILENAME)

    mmlu_excluded = 0
    for index, row in enumerate(raw["mmlu_pro"]):
        item_id = f"mmlu_pro:{row['question_id']}"
        options = row["options"]
        if not isinstance(options, list) or len(options) != MMLU_PRO_NUM_CHOICES:
            mmlu_excluded += 1
            continue
        _add(catalogue, candidates["mmlu_pro"], item_id, "mmlu_pro", [str(row["category"])],
             {"question": row["question"],
              "options": copy.deepcopy(options),
              "answer_index": row["answer_index"],
              "category": row["category"]},
             _source_record(MMLU_PRO_REPO, MMLU_PRO_REVISION, MMLU_PRO_SOURCE_KEY, index,
                            str(row["question_id"]), upstream_file=MMLU_PRO_FILE),
             MMLU_PRO_SOURCE_KEY)

    for category in sorted(raw["bfcl"]):
        rows = raw["bfcl"][category]
        if category == BFCL_IRRELEVANCE:
            ground_truths: list[Any] = [None] * len(rows)
        else:
            answers = raw["bfcl_possible_answer"].get(category)
            if not isinstance(answers, list) or len(answers) != len(rows):
                raise ValueError(
                    f"BFCL possible answers for {category} do not align with its {len(rows)} items"
                )
            ground_truths = [entry.get("ground_truth") for entry in answers]
        for index, record in enumerate(rows):
            ground_truth = ground_truths[index]
            if category != BFCL_IRRELEVANCE and not isinstance(ground_truth, list):
                raise ValueError(f"BFCL item {category}_{index} has no ground truth")
            _add(catalogue, candidates["bfcl"], f"bfcl:{category}_{index}", "bfcl", [category],
                 {"question": copy.deepcopy(record["question"]),
                  "function": copy.deepcopy(record["function"]),
                  "ground_truth": copy.deepcopy(ground_truth),
                  "tool_calls": category != BFCL_IRRELEVANCE},
                 _source_record(BFCL_REPO, BFCL_REVISION, f"BFCL_v3_{category}.json", index,
                                f"{category}_{index}"),
                 f"BFCL_v3_{category}.json")

    drawn: dict[str, dict[str, int]] = {}
    selected: list[str] = []
    for suite in manifest.SUITES:
        pool = candidates[suite]
        if not pool:
            raise ValueError(f"{suite} has no eligible candidates")
        strata = {
            name: manifest.order_stratum(suite, SEED, name, ids)
            for name, ids in sorted(pool.items())
        }
        allocation = manifest.allocate(
            suite, {name: len(ids) for name, ids in strata.items()}, suite_counts
        )
        drawn_ids, drawn_counts = manifest.select_items_with_counts(suite, strata, allocation)
        drawn[suite] = drawn_counts
        selected.extend(drawn_ids)

    records: list[dict[str, Any]] = []
    payloads: dict[str, dict[str, Any]] = {}
    for item_id in selected:
        entry = catalogue[item_id]
        payload = entry["payload"]
        if entry["suite"] == "bfcl":
            # Translate while assembling the frozen payload, so the recorded counts are provably the
            # frozen payloads' counts rather than the full candidate pool's (1,390 rows fetched,
            # 144 drawn): the record is the manifest's evidence for "the frozen payload is exactly
            # what is sent".
            payload = {
                **payload,
                "function": translate_bfcl_functions(payload["function"], bfcl_mapped,
                                                     bfcl_dropped),
            }
        records.append({
            "id": item_id,
            "suite": entry["suite"],
            "stratum": entry["strata"][0],
            "source": entry["source"],
            "source_sha256": sources[entry["source_key"]]["sha256"],
            "payload_sha256": hashlib.sha256(canonical_json(payload)).hexdigest(),
        })
        payloads[item_id] = payload
    records.sort(key=lambda record: (_SUITE_ORDER[record["suite"]], record["id"]))
    items = [{"id": record["id"], "payload": payloads[record["id"]]} for record in records]

    task_counts = {suite: 0 for suite in manifest.SUITES}
    for record in records:
        task_counts[record["suite"]] += 1

    value: dict[str, Any] = {
        "protocol": manifest.PROTOCOL,
        "protocol_version": manifest.PROTOCOL_VERSION,
        "seed": SEED,
        "manifest_version": 1,
        "models": sorted(models),
        "suite_counts": suite_counts,
        "task_counts": task_counts,
        "prompt_template_version": dict(suite_data.PROMPT_TEMPLATE_VERSIONS),
        "checker_version": checker_version,
        "scorer_version": scorer_version,
        "selection": {
            "rule": SELECTION_RULE,
            "allocation": drawn,
            "exclusions": {
                **ifeval_exclusions,
                "ifeval:excluded_union": len(ifeval_excluded),
                "ifeval:language_mixed_kept": ifeval_mixed_kept,
                "mmlu_pro:not_ten_options": mmlu_excluded,
            },
            "caveats": {
                "ifeval:language_mixed_kept": IFEVAL_LANGUAGE_MIXED_CAVEAT,
            },
            "bfcl_schema_translation": {
                "version": BFCL_SCHEMA_TRANSLATION_VERSION,
                "mapped": {name: bfcl_mapped[name] for name in sorted(bfcl_mapped)},
                "dropped": {name: bfcl_dropped[name] for name in sorted(bfcl_dropped)},
            },
        },
        "sources": dict(sources),
        "items": records,
    }
    value["manifest_sha256"] = manifest.manifest_digest(value)
    manifest.validate_manifest(value)
    return value, items


def _add(
    catalogue: dict[str, dict[str, Any]],
    pool: dict[str, list[str]],
    item_id: str,
    suite: str,
    strata: list[str],
    payload: dict[str, Any],
    source: dict[str, Any],
    source_key: str,
) -> None:
    """Register one eligible item under every stratum that nominates it, refusing a duplicate id."""
    if item_id in catalogue:
        raise ValueError(f"Duplicate item id: {item_id}")
    nominations = sorted(set(strata))
    if not nominations:
        raise ValueError(f"Item {item_id} names no stratum")
    catalogue[item_id] = {
        "suite": suite,
        "strata": nominations,
        "payload": payload,
        "source": source,
        "source_key": source_key,
    }
    for stratum in nominations:
        pool.setdefault(stratum, []).append(item_id)


def _source_record(
    repo: str,
    revision: str,
    file: str,
    row_idx: int,
    source_id: str,
    upstream_file: str | None = None,
) -> dict[str, Any]:
    """Return the pinned provenance one frozen item carries.

    ``file`` is always the key ``sources`` records, so ``sources[file]["sha256"]`` is the item's
    own ``source_sha256`` for every suite. Where the hashed artifact is an assembled set rather
    than an upstream file (MMLU-Pro's rows), the upstream name is carried separately in
    ``upstream_file``, which claims nothing about what was hashed.
    """
    record = {"repo": repo, "revision": revision, "file": file, "row_idx": row_idx,
              "source_id": source_id}
    if upstream_file is not None:
        record["upstream_file"] = upstream_file
    return record


def _kwarg_values(record: dict[str, Any], name: str) -> list[int]:
    """Return every integer ``name`` value a record's instruction kwargs carry.

    The pinned IFEval export has been seen with ``kwargs`` as a list parallel to
    ``instruction_id_list``; a mapping keyed by instruction id is the other shape the upstream
    readers accept, so both are read rather than one being guessed at.
    """
    kwargs = record.get("kwargs")
    entries: list[Any] = []
    if isinstance(kwargs, list):
        entries = kwargs
    elif isinstance(kwargs, dict):
        entries = list(kwargs.values())
    values = []
    for entry in entries:
        if isinstance(entry, dict) and name in entry:
            value = entry[name]
            if isinstance(value, int) and not isinstance(value, bool):
                values.append(value)
    return values


# --------------------------------------------------------------------------------------
# Writing the frozen tree
# --------------------------------------------------------------------------------------


def write_frozen(
    tasks_dir: Path,
    manifest_payload: dict[str, Any],
    items: list[dict[str, Any]],
    sources: dict[str, Any],
) -> tuple[Path, Path, Path]:
    """Write the three artifacts atomically and return their paths.

    ``manifest.json`` and ``sources.json`` go through the tree's one atomic-write rule, and
    ``items.jsonl`` through a temp file plus ``os.replace`` in the same directory, so a crash leaves
    the previous artifact rather than a half-written one. ``sources.json`` is merged, never
    truncated (R50), so a subset fetch cannot drop a previously recorded file.
    """
    tasks_dir = Path(tasks_dir)
    tasks_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = tasks_dir / "manifest.json"
    items_path = tasks_dir / "items.jsonl"
    sources_path = tasks_dir / "sources.json"
    atomic_write_json(manifest_path, manifest_payload)
    _write_jsonl(items_path, items)
    atomic_write_json(sources_path, _merge_sources(sources_path, sources))
    return manifest_path, items_path, sources_path


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    """Write one compact JSON object per line through a temp file and ``os.replace``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            for record in records:
                stream.write(
                    json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                )
                stream.write("\n")
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _merge_sources(path: Path, incoming: dict[str, Any]) -> dict[str, Any]:
    """Return the existing sources merged with ``incoming``, ordered by key.

    Provenance merges, never truncates (R50): a file recorded by an earlier fetch stays recorded
    even when the new fetch touches it not at all, and an entry that *is* re-fetched wins, because
    its URL, digest and size are the current truth.
    """
    existing: dict[str, Any] = {}
    try:
        loaded = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        loaded = None
    if isinstance(loaded, dict):
        existing = loaded
    merged = {**existing, **incoming}
    return {key: merged[key] for key in sorted(merged)}


# --------------------------------------------------------------------------------------
# The gate
# --------------------------------------------------------------------------------------


def _source_entries(bodies: dict[str, bytes], mmlu_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Return per-file provenance from already-fetched bodies, ordered by key.

    No second request is made to measure a file: the recording opener kept every body, and a
    source's digest is the digest of exactly the bytes that were parsed. MMLU-Pro has no single
    file, so its entry digests the assembled row set instead.
    """
    entries: dict[str, Any] = {
        IFEVAL_FILENAME: _file_entry(IFEval_URL, IFEVAL_REVISION,
                                     _recorded_body(bodies, IFEval_URL), LICENCE_IFEVAL),
    }
    for category in sorted(BFCL_CATEGORY_COUNTS):
        url = _bfcl_url(category)
        entries[f"BFCL_v3_{category}.json"] = _file_entry(
            url, BFCL_REVISION, _recorded_body(bodies, url), LICENCE_BFCL)
    for category in sorted(BFCL_POSSIBLE_ANSWER_COUNTS):
        url = _bfcl_possible_answer_url(category)
        entries[f"possible_answer/BFCL_v3_{category}.json"] = _file_entry(
            url, BFCL_REVISION, _recorded_body(bodies, url), LICENCE_BFCL)
    rows_bytes = canonical_json(mmlu_rows)
    entries[MMLU_PRO_SOURCE_KEY] = {
        "url": MMLU_PRO_ROWS_URL,
        "revision": MMLU_PRO_REVISION,
        "sha256": hashlib.sha256(rows_bytes).hexdigest(),
        "size_bytes": len(rows_bytes),
        "licence": LICENCE_MMLU_PRO,
    }
    return {key: entries[key] for key in sorted(entries)}


def _recorded_body(bodies: dict[str, bytes], url: str) -> bytes:
    """Return a body the recording opener kept, refusing to describe a file that was not fetched."""
    if url not in bodies:
        raise ValueError(
            f"No fetched body is recorded for {url}, so its provenance cannot be described"
        )
    return bodies[url]


def _file_entry(url: str, revision: str, body: bytes, licence: str) -> dict[str, Any]:
    """Return one file's five-field provenance plus its licence."""
    return {
        "url": url,
        "revision": revision,
        "sha256": hashlib.sha256(body).hexdigest(),
        "size_bytes": len(body),
        "licence": licence,
    }


class _Recorder:
    """Wrap an opener and remember each URL's body, so provenance needs no second request."""

    def __init__(self, opener: Opener):
        self._opener = opener
        self.bodies: dict[str, bytes] = {}

    def __call__(self, url: str) -> bytes:
        body = self._opener(url)
        self.bodies[url] = body
        return body


def _utc_now() -> str:
    """Return the retrieval timestamp, second precision, UTC: the clock lives only in ``main``."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv: list[str] | None = None) -> int:
    """Print the plan; download and freeze only with ``--download`` and an interactive ``y``.

    Nothing that reads a file, opens a socket or discovers a model happens before the ``y`` is
    given: the gate is checked first and a dry run returns 0 having done neither.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--download", action="store_true",
                        help="fetch the pinned sources after an interactive confirmation")
    parser.add_argument("--models", action="append", metavar="NAME",
                        help="pin one model file name; repeatable; defaults to the hub's GGUF set")
    args = parser.parse_args(argv)

    for line in build_plan():
        print(line)
    if not args.download:
        print("Dry run: no request was made. Re-run with --download to freeze the item set.")
        return 0
    if input("Download as above? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Cancelled; no request was made.")
        return 0

    models = sorted(set(args.models)) if args.models else discover_model_names()
    if not models:
        print("No chat GGUF found under the Hugging Face hub; refusing to freeze an empty model set.")
        return 1
    refusal = check_disk(TASKS_DIR, EXPECTED_FETCH_BYTES)
    if refusal:
        print(refusal)
        return 1

    recorder = _Recorder(_open)
    ifeval_records = fetch_ifeval(opener=recorder)
    mmlu_rows = fetch_rows(MMLU_PRO_REVISION, opener=recorder)
    bfcl, bfcl_answers = fetch_bfcl(opener=recorder)

    retrieved_at = _utc_now()
    sources = _source_entries(recorder.bodies, mmlu_rows)
    raw = {
        "sources": sources,
        "ifeval": ifeval_records,
        "mmlu_pro": mmlu_rows,
        "bfcl": bfcl,
        "bfcl_possible_answer": bfcl_answers,
        "retrieved_at": retrieved_at,
    }
    manifest_payload, items = freeze(
        raw, DEFAULT_COUNTS, models=models, scorer_version=scoring.SCORER_VERSION,
        checker_version=scoring.CHECKER_VERSION,
    )
    sources_payload = {
        key: {**entry, "retrieved_at": retrieved_at} for key, entry in sources.items()
    }
    manifest_path, items_path, sources_path = write_frozen(
        TASKS_DIR, manifest_payload, items, sources_payload
    )
    print(
        f"Wrote {manifest_path}, {items_path} and {sources_path} covering "
        f"{len(items)} items over {len(models)} models."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
