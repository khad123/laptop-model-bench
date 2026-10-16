"""The frozen item contract for the capability suite: schema, selection rules and digests.

``tasks/capability-suite-v1/manifest.json`` is the contract every downstream module reads. It is
self-verifying (``manifest_sha256 == manifest_digest(value)``), the loader re-hashes every payload
and refuses on mismatch, and the recorded ``suite_digest`` is a pure function of the manifest, so
nothing downstream ever reads a source file, resolves an upstream path or touches the network.

**Two digests, two jobs** (design §8.1, plan resolution 3):

* :func:`manifest_digest` covers the manifest's own content -- everything but its recorded
  ``manifest_sha256``. It is the **resume key**: two runs are the same run only if this digest is
  equal, exactly as Standard-100 does it.
* :func:`suite_digest` covers what makes two runs *the same kind of number*: the pinned sources,
  the item selection (ids **and** payload hashes), the counts, the prompt-template version, the
  checker version, the scorer version, and the frozen model set (§20). It is the **comparability
  key**: :func:`comparable_group` is ``f"{PROTOCOL}:{suite_digest[:12]}"``, so a changed item, a
  changed checker or a different model universe cannot be aggregated with an older number.

**The manifest schema** (keys this module reads; Task 2 writes them):

``protocol``, ``protocol_version``, ``seed`` (42), ``manifest_version``,
``models`` (the frozen model set, §20), ``suite_counts`` (the four allocation knobs:
``ifeval``, ``mmlu_pro``, ``bfcl``, ``bfcl_irrelevance``), ``task_counts`` (the actual item count
per suite), ``prompt_template_version``, ``checker_version``, ``scorer_version``,
``selection`` (``rule``, ``allocation`` -- the per-stratum counts *actually drawn*, and
``exclusions``), ``sources``, ``items`` (one record per frozen item, each carrying ``id``,
``suite``, ``stratum``, a pinned ``source.revision`` and its ``payload_sha256``) and
``manifest_sha256``.

**Selection** is deterministic and recorded (§9.2): within a stratum, items are ordered by
ascending :func:`selection_key`, and the first *k* are taken. The key is
``sha256(f"{suite}|{seed}|{stratum}|{item_id}")`` -- deliberately **not**
``standard100.manifest.select_stable_ids(namespace=...)``, which builds ``f"{namespace}|{seed}|
{item}"`` and would hash ``ifeval|<stratum>|42|<id>``, selecting a different item set from the one
the design specifies.

**Allocation** is one rule per suite (§9.2): IFEval deals round-robin over its 25 instruction types
so every type appears at least twice; MMLU-Pro is proportional to population with a floor of
:data:`MMLU_PRO_ALLOCATION_FLOOR` per discipline; BFCL gives each AST category an equal share,
plus its irrelevance items held separately. An unknown suite is refused rather than given an empty
allocation, because a typo must not silently measure nothing (R43).

Nothing here writes. Every refusal has its own message: absent, malformed, mismatched and
duplicated are four different causes and never share one string (R49).
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import string
from pathlib import Path
from typing import Any, Iterable

from standard100.data import canonical_json

#: The protocol's machine name, and the human-readable protocol version carried beside it.
PROTOCOL = "capability-suite"
PROTOCOL_VERSION = "capability-suite-20261016"
#: The recorded selection seed. A different seed is a different item set, so it is part of nothing
#: mutable: :func:`validate_manifest` refuses a manifest that records another one.
SEED = 42
SUITES: tuple[str, ...] = ("ifeval", "mmlu_pro", "bfcl")
BFCL_AST_CATEGORIES: tuple[str, ...] = (
    "simple",
    "multiple",
    "parallel",
    "parallel_multiple",
    "java",
    "javascript",
)
BFCL_IRRELEVANCE = "irrelevance"
#: The default allocation knobs. ``bfcl`` is the AST total (one equal share per AST category) and
#: ``bfcl_irrelevance`` is separate, because irrelevance is scored by abstention, not by AST match.
DEFAULT_COUNTS: dict[str, int] = {
    "ifeval": 60,
    "mmlu_pro": 150,
    "bfcl": 120,
    "bfcl_irrelevance": 24,
}
#: MMLU-Pro items are eligible only with exactly this many options, so one chance baseline (1/10)
#: is defensible for every scored item.
MMLU_PRO_NUM_CHOICES = 10
#: IFEval eligibility: a prompt whose required length cannot fit the 512-token output cap is
#: excluded. The words bound is the design's frozen decision; the sentences bound is the same
#: budget expressed the other way, because ``length_constraints:number_sentences`` can otherwise
#: require up to 100 sentences inside that cap.
IFEVAL_MAX_REQUIRED_WORDS = 300
IFEVAL_MAX_REQUIRED_SENTENCES = 40
#: MMLU-Pro's per-discipline floor, so a small discipline is never sampled to nothing.
MMLU_PRO_ALLOCATION_FLOOR = 3

ROOT = Path(__file__).resolve().parents[2]
TASKS_DIR = ROOT / "tasks" / "capability-suite-v1"
MANIFEST_PATH = TASKS_DIR / "manifest.json"
ITEMS_PATH = TASKS_DIR / "items.jsonl"
SOURCES_PATH = TASKS_DIR / "sources.json"

_HEX_DIGITS = frozenset(string.hexdigits)

__all__ = [
    "BFCL_AST_CATEGORIES",
    "BFCL_IRRELEVANCE",
    "DEFAULT_COUNTS",
    "IFEVAL_MAX_REQUIRED_SENTENCES",
    "IFEVAL_MAX_REQUIRED_WORDS",
    "ITEMS_PATH",
    "MANIFEST_PATH",
    "MMLU_PRO_ALLOCATION_FLOOR",
    "MMLU_PRO_NUM_CHOICES",
    "PROTOCOL",
    "PROTOCOL_VERSION",
    "ROOT",
    "SEED",
    "SOURCES_PATH",
    "SUITES",
    "TASKS_DIR",
    "allocate",
    "comparable_group",
    "effective_manifest",
    "equal_allocation",
    "load_manifest",
    "manifest_digest",
    "order_stratum",
    "per_stratum_counts",
    "proportional_allocation",
    "resolution_pp",
    "round_robin_allocation",
    "select_items",
    "select_items_with_counts",
    "selection_key",
    "subsample_manifest",
    "suite_digest",
    "validate_manifest",
]


def selection_key(suite: str, seed: int, stratum: str, item_id: str) -> str:
    """Return design §9.2's selection key, verbatim: ``sha256(f"{suite}|{seed}|{stratum}|{item_id}")``.

    The component order is the contract. It is not interchangeable with
    ``standard100.manifest.select_stable_ids``'s ``f"{namespace}|{seed}|{item}"``: with a namespace
    of ``f"{suite}|{stratum}"`` that would hash ``ifeval|<stratum>|42|<id>`` and select a
    different item set, silently, from the one the design pins.
    """
    return hashlib.sha256(f"{suite}|{seed}|{stratum}|{item_id}".encode("utf-8")).hexdigest()


def order_stratum(suite: str, seed: int, stratum: str, item_ids: Iterable[str]) -> list[str]:
    """Return ``item_ids`` in ascending selection-key order, ties broken by the item id.

    The tie-break is not decoration: two ids can collide on a 256-bit digest only by construction,
    and a constructed collision would otherwise leave the frozen set's order to the input's. The
    result depends on the *set* of ids, never on the order they arrive in.
    """
    return sorted(item_ids, key=lambda item_id: (selection_key(suite, seed, stratum, item_id), item_id))


def round_robin_allocation(strata: Iterable[str], total: int) -> dict[str, int]:
    """Deal ``total`` items evenly over ``strata``, the remainder to the first names.

    IFEval's rule (§9.2): ``base = total // len(strata)`` items each, and the first
    ``total % len(strata)`` strata **in ascending name order** take one more, so every instruction
    type is covered before any type gets a second item.
    """
    ordered = sorted(strata)
    if not ordered:
        raise ValueError("Round-robin allocation needs at least one stratum")
    if total < 0:
        raise ValueError("Round-robin total must not be negative")
    base, remainder = divmod(total, len(ordered))
    return {stratum: base + (1 if index < remainder else 0) for index, stratum in enumerate(ordered)}


def proportional_allocation(populations: dict[str, int], total: int, floor: int) -> dict[str, int]:
    """Allocate ``total`` proportionally to ``populations`` by largest remainder, with a floor.

    Deterministic in every step: quotas are computed in integer arithmetic (so no float can decide
    a tie), the leftover seats go to the largest remainder with ties broken by
    ``(remainder desc, population desc, name asc)``, and any stratum left below ``floor`` is raised
    to it with the excess taken from the strata that have the largest headroom above the floor,
    largest first. The total is re-checked at the end: an allocation that cannot honour the floor
    inside ``total`` refuses rather than returning a sum that does not add up.
    """
    names = sorted(populations)
    if not names:
        raise ValueError("Proportional allocation needs at least one stratum")
    if total < 0:
        raise ValueError("Proportional total must not be negative")
    if floor < 0:
        raise ValueError("Proportional floor must not be negative")
    for name in names:
        population = populations[name]
        if not isinstance(population, int) or isinstance(population, bool) or population < 0:
            raise ValueError(f"Population for {name!r} must be a non-negative integer")
    population_total = sum(populations[name] for name in names)
    if population_total <= 0:
        raise ValueError("Populations must sum to a positive number")

    counts: dict[str, int] = {}
    remainders: dict[str, int] = {}
    for name in names:
        numerator = populations[name] * total
        counts[name] = numerator // population_total
        remainders[name] = numerator % population_total
    leftover = total - sum(counts.values())
    for name in sorted(names, key=lambda item: (-remainders[item], -populations[item], item))[:leftover]:
        counts[name] += 1

    below = sorted(name for name in names if counts[name] < floor)
    if below:
        needed = sum(floor - counts[name] for name in below)
        for name in below:
            counts[name] = floor
        for name in sorted(names, key=lambda item: (-counts[item], item)):
            while needed > 0 and counts[name] > floor:
                counts[name] -= 1
                needed -= 1
            if needed == 0:
                break
        if needed:
            raise ValueError(
                f"Floor {floor} cannot be honoured over {len(names)} strata within {total} items"
            )
    if sum(counts.values()) != total:
        raise ValueError(f"Proportional allocation sums to {sum(counts.values())}, not {total}")
    return counts


def equal_allocation(strata: Iterable[str], per_stratum: int) -> dict[str, int]:
    """Give every stratum exactly ``per_stratum`` items, or refuse.

    BFCL's rule (§9.2): equal allocation is deliberate and disclosed, because proportional
    allocation would give ``javascript`` (50 of 1,150) two items and it is one of the most
    discriminative categories at this model size.
    """
    ordered = sorted(strata)
    if not ordered:
        raise ValueError("Equal allocation needs at least one stratum")
    if per_stratum < 1:
        raise ValueError("Equal allocation needs at least one item per stratum")
    return {stratum: per_stratum for stratum in ordered}


def allocate(suite: str, populations: dict[str, int], counts: dict[str, int]) -> dict[str, int]:
    """Return one suite's per-stratum allocation under its own rule (§9.2).

    ``populations`` is the recorded candidate population per stratum; only MMLU-Pro's rule reads
    it, because only MMLU-Pro's is proportional. ``counts`` is the manifest's ``suite_counts``
    block. BFCL's allocation also carries the irrelevance stratum, so its sum is the AST total plus
    ``bfcl_irrelevance``.
    """
    if suite == "ifeval":
        return round_robin_allocation(populations, _count(counts, "ifeval"))
    if suite == "mmlu_pro":
        return proportional_allocation(populations, _count(counts, "mmlu_pro"), MMLU_PRO_ALLOCATION_FLOOR)
    if suite == "bfcl":
        total = _count(counts, "bfcl")
        if total < len(BFCL_AST_CATEGORIES):
            raise ValueError(
                f"bfcl items must be at least {len(BFCL_AST_CATEGORIES)}, one per AST category"
            )
        if total % len(BFCL_AST_CATEGORIES):
            raise ValueError(
                f"bfcl items must be divisible by {len(BFCL_AST_CATEGORIES)}, one equal share per "
                "AST category"
            )
        allocation = equal_allocation(BFCL_AST_CATEGORIES, total // len(BFCL_AST_CATEGORIES))
        allocation[BFCL_IRRELEVANCE] = _count(counts, "bfcl_irrelevance")
        return allocation
    raise ValueError(f"Unknown suite: {suite!r}")


def select_items_with_counts(
    suite: str, candidates: dict[str, list[str]], allocation: dict[str, int]
) -> tuple[list[str], dict[str, int]]:
    """Deal items and return ``(drawn ids sorted, per-stratum counts actually drawn)``.

    ``candidates[stratum]`` is the item-id list **already in hash order** (the caller orders it
    with :func:`order_stratum`); the deal takes each stratum's next *undrawn* candidate, one per
    stratum per round, over the strata in ascending name order, until every stratum has its
    allocated items or nothing undrawn is left. An item nominated by two strata is drawn once
    (241 of IFEval's 541 prompts carry more than one instruction type). A stratum that runs dry is
    skipped for that round and **its count is returned as the smaller number actually drawn**, so
    the manifest never records an allocation it did not achieve.

    The drawn ids are returned sorted, so the result does not depend on the deal's order either.
    """
    if suite not in SUITES:
        raise ValueError(f"Unknown suite: {suite!r}")
    strata = sorted(allocation)
    unknown = [stratum for stratum in strata if stratum not in candidates]
    if unknown:
        raise ValueError(f"Allocation names strata with no candidates: {', '.join(unknown)}")

    target = sum(allocation.values())
    counts = {stratum: 0 for stratum in strata}
    cursors = {stratum: 0 for stratum in strata}
    drawn: list[str] = []
    seen: set[str] = set()
    while len(drawn) < target:
        progressed = False
        for stratum in strata:
            if len(drawn) >= target:
                break
            if counts[stratum] >= allocation[stratum]:
                continue
            pool = candidates[stratum]
            index = cursors[stratum]
            while index < len(pool) and pool[index] in seen:
                index += 1
            cursors[stratum] = index
            if index >= len(pool):
                continue
            drawn.append(pool[index])
            seen.add(pool[index])
            cursors[stratum] = index + 1
            counts[stratum] += 1
            progressed = True
        if not progressed:
            break
    return sorted(drawn), counts


def select_items(suite: str, candidates: dict[str, list[str]], allocation: dict[str, int]) -> list[str]:
    """Return the drawn item ids, sorted: the ids half of :func:`select_items_with_counts`."""
    return select_items_with_counts(suite, candidates, allocation)[0]


def manifest_digest(value: dict[str, Any]) -> str:
    """Return the resume key: Standard-100's house function, verbatim.

    Everything but the recorded ``manifest_sha256``, canonicalised. Changing the order of a list
    inside the manifest changes this digest, which is correct: it covers the file's content, not
    only its meaning.
    """
    content = {key: item for key, item in value.items() if key != "manifest_sha256"}
    return hashlib.sha256(canonical_json(content)).hexdigest()


def suite_digest(value: dict[str, Any]) -> str:
    """Return the comparability digest: design §8.1's components, read from the manifest.

    ``item_selection`` is not a prose rule: it carries the recorded rule, the per-stratum counts
    actually drawn and every selected item's ``id``, ``stratum`` and ``payload_sha256``, sorted by
    id. That is what makes an edited payload reach the ``comparable_group`` even when the ids did
    not change (design §14 criterion 18).

    ``models`` is the frozen model set (§20). A run over 13 models and a run over 18 are therefore
    provably different protocols rather than two rows that happen to sit in one group.
    """
    selection = value.get("selection")
    if not isinstance(selection, dict):
        raise ValueError("Manifest records no selection block")
    items = value.get("items")
    if not isinstance(items, list):
        raise ValueError("Manifest records no item list")
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Manifest items must be JSON objects")
    item_selection = {
        "rule": selection.get("rule"),
        "allocation": per_stratum_counts(value),
        "items": [
            {
                "id": item.get("id"),
                "stratum": item.get("stratum"),
                "payload_sha256": item.get("payload_sha256"),
            }
            for item in sorted(items, key=lambda item: str(item.get("id")))
        ],
    }
    content = {
        "sources": _required(value, "sources"),
        "item_selection": item_selection,
        "counts": _required(value, "suite_counts"),
        "prompt_template_version": _required(value, "prompt_template_version"),
        "checker_version": _required(value, "checker_version"),
        "scorer_version": _required(value, "scorer_version"),
        "models": _frozen_models(value),
    }
    return hashlib.sha256(canonical_json(content)).hexdigest()


def comparable_group(value: dict[str, Any]) -> str:
    """Return §8.1's comparability label: ``f"{protocol}:{suite_digest[:12]}"``."""
    return f"{PROTOCOL}:{suite_digest(value)[:12]}"


def _frozen_models(value: dict[str, Any]) -> list[str]:
    """Return the manifest's frozen model set, sorted, or refuse with one message per cause."""
    if "models" not in value:
        raise ValueError("Manifest records no model set")
    models = value["models"]
    if not isinstance(models, list):
        raise ValueError("Manifest model set must be a list of model names")
    if not models:
        raise ValueError("Manifest model set must record at least one model")
    for name in models:
        if not isinstance(name, str) or not name:
            raise ValueError("Manifest model names must be non-empty strings")
    if len(set(models)) != len(models):
        raise ValueError("Manifest model names must be unique")
    return sorted(models)


def per_stratum_counts(manifest: dict[str, Any]) -> dict[str, dict[str, int]]:
    """Return ``{suite: {stratum: drawn count}}`` from the recorded selection.

    These are the counts **actually drawn** (a stratum that ran dry records the smaller number),
    which is what keeps the manifest from claiming an allocation it did not achieve.
    """
    selection = manifest.get("selection")
    if not isinstance(selection, dict):
        raise ValueError("Manifest records no selection block")
    allocation = selection.get("allocation")
    if not isinstance(allocation, dict):
        raise ValueError("Manifest selection records no allocation")
    result: dict[str, dict[str, int]] = {}
    for suite in sorted(allocation):
        strata = allocation[suite]
        if not isinstance(strata, dict) or not strata:
            raise ValueError(f"Suite {suite} allocation must be a mapping of strata to counts")
        counts: dict[str, int] = {}
        for stratum in sorted(strata):
            count = strata[stratum]
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                raise ValueError(
                    f"Suite {suite} stratum {stratum!r} must record a non-negative drawn count"
                )
            counts[stratum] = count
        result[suite] = counts
    return result


def load_manifest(path: Path = MANIFEST_PATH) -> dict[str, Any]:
    """Read and validate a frozen manifest, refusing anything that does not self-verify."""
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Manifest is not a JSON object: {path}")
    validate_manifest(value)
    return value


def validate_manifest(value: dict[str, Any]) -> None:
    """Refuse a manifest that is not a complete, self-verifying capability-suite contract.

    One message per cause (R49): a wrong protocol, a wrong seed, a missing or malformed model set,
    a missing source revision, a malformed payload hash, a count that disagrees with the items it
    claims to cover, an allocation that does not sum to them, a duplicated id and a stale digest
    each get their own message and never share one.
    """
    if value.get("protocol") != PROTOCOL:
        raise ValueError(f"Manifest protocol must be {PROTOCOL}")
    if value.get("seed") != SEED:
        raise ValueError(f"Manifest seed must be {SEED}")
    _frozen_models(value)
    sources = value.get("sources")
    if not isinstance(sources, dict) or not sources:
        raise ValueError("Manifest records no pinned source revisions")
    _validate_prompt_template_version(value.get("prompt_template_version"))
    if not _non_empty_text(value.get("checker_version")):
        raise ValueError("Manifest records no checker version")
    if not _non_empty_text(value.get("scorer_version")):
        raise ValueError("Manifest records no scorer version")

    items = value.get("items")
    if not isinstance(items, list):
        raise ValueError("Manifest records no item list")
    ids: list[str] = []
    actual: dict[str, int] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Manifest items must be JSON objects")
        item_id = item.get("id")
        if not _non_empty_text(item_id):
            raise ValueError("Manifest item IDs must be non-empty strings")
        ids.append(item_id)
        suite = item.get("suite")
        if suite not in SUITES:
            raise ValueError(f"Item {item_id} has unknown suite: {suite!r}")
        if not _non_empty_text(item.get("stratum")):
            raise ValueError(f"Item {item_id} has no stratum")
        source = item.get("source")
        revision = source.get("revision") if isinstance(source, dict) else None
        if not _non_empty_text(revision):
            raise ValueError(f"Item {item_id} has no pinned source revision")
        payload = item.get("payload_sha256")
        if not _non_empty_text(payload) or len(payload) != 64 or not set(payload) <= _HEX_DIGITS:
            raise ValueError(f"Item {item_id} has no frozen payload hash")
        actual[suite] = actual.get(suite, 0) + 1
    if len(set(ids)) != len(ids):
        raise ValueError("Manifest item IDs must be unique")

    for suite in SUITES:
        if not actual.get(suite):
            raise ValueError(f"Manifest records no {suite} items")
    task_counts = value.get("task_counts")
    if not isinstance(task_counts, dict) or set(task_counts) != set(SUITES):
        raise ValueError(f"Manifest task_counts must record all three suites: {SUITES}")
    if task_counts != actual:
        raise ValueError(f"Manifest task_counts must equal the item counts {actual}, got {task_counts}")

    allocation = per_stratum_counts(value)
    if set(allocation) != set(SUITES):
        raise ValueError(f"Manifest allocation must record all three suites: {SUITES}")
    for suite in SUITES:
        drawn = sum(allocation[suite].values())
        if drawn != task_counts[suite]:
            raise ValueError(
                f"Suite {suite} allocation sums to {drawn}, not its {task_counts[suite]} recorded items"
            )

    if value.get("manifest_sha256") != manifest_digest(value):
        raise ValueError("Manifest SHA-256 does not match its contents")


def effective_manifest(manifest: dict[str, Any], counts: dict[str, int] | None = None) -> dict[str, Any]:
    """Return the manifest a run actually measures, with its counts overridden.

    §9.9's pilot runs smaller counts and then freezes the final ones, so ``suite_counts`` is the
    one thing a run may change. Nothing else is recomputed, and the recorded ``manifest_sha256`` is
    deliberately **left alone**: an overridden run is a different protocol from the file it read, so
    the run records ``manifest_digest(effective)`` -- never the file's own ``manifest_sha256`` --
    as its resume key. With no override the two are equal, which is why one function serves both.
    """
    effective = copy.deepcopy(manifest)
    if counts is not None:
        if not isinstance(counts, dict):
            raise ValueError("Overridden counts must be a mapping of suite names to counts")
        effective["suite_counts"] = copy.deepcopy(counts)
    return effective


def subsample_manifest(manifest: dict[str, Any], counts: dict[str, int]) -> dict[str, Any]:
    """Return the manifest a run measures, its items re-drawn from the frozen set to ``counts``.

    R72: :func:`effective_manifest` overrides the *counts*, but the frozen ``items.jsonl`` still
    holds every item selected at freeze time, so a run at ten IFEval items would otherwise execute
    all sixty while its manifest claimed ten -- an artifact that contradicts itself. This re-draws
    each suite's items **from the manifest's own frozen items**: the items are grouped by the
    stratum that already holds them, the manifest's own relative order within a stratum is kept, and
    one item per stratum is dealt per round over the strata in ascending name order until the count
    is reached or every stratum is dry. A dry stratum is skipped for that round, never an error.

    BFCL is two counts: its AST strata draw to ``counts["bfcl"]`` and the irrelevance stratum draws
    to ``counts["bfcl_irrelevance"]`` separately, mirroring :func:`allocate`. A count absent from
    ``counts`` leaves that group's frozen draw untouched. ``suite_counts``, ``task_counts`` and
    ``selection.allocation`` record the counts **actually drawn**, so the manifest never claims a
    count it did not achieve. The items list is the drawn subset, each item keeping its recorded
    ``id``, ``stratum`` and ``payload_sha256`` -- no hash is recomputed.

    ``manifest_sha256`` is deliberately left alone: a subsampled run is a different protocol from
    the file it read, exactly as :func:`effective_manifest` establishes, and the run records
    ``manifest_digest``/``suite_digest`` of this value instead. When every group's count equals or
    exceeds its frozen draw, the frozen set is returned unchanged, so a sweep at the frozen counts is
    byte-for-byte the file.
    """
    if not isinstance(counts, dict):
        raise ValueError("Overridden counts must be a mapping of suite names to counts")
    for name, count in counts.items():
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise ValueError(f"counts[{name!r}] must be a non-negative integer")

    items = manifest.get("items")
    if not isinstance(items, list):
        raise ValueError("Manifest records no item list")
    by_suite: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Manifest items must be JSON objects")
        suite = item.get("suite")
        stratum = item.get("stratum")
        if not isinstance(suite, str) or not suite or not isinstance(stratum, str) or not stratum:
            raise ValueError("Manifest items must record a suite and a stratum")
        by_suite.setdefault(suite, {}).setdefault(stratum, []).append(item)

    groups: list[tuple[str, str, list[str]]] = []
    for suite in sorted(by_suite):
        strata = sorted(by_suite[suite])
        if suite == "bfcl":
            ast_strata = [stratum for stratum in strata if stratum != BFCL_IRRELEVANCE]
            if ast_strata:
                groups.append(("bfcl", suite, ast_strata))
            if BFCL_IRRELEVANCE in by_suite[suite]:
                groups.append(("bfcl_irrelevance", suite, [BFCL_IRRELEVANCE]))
        else:
            groups.append((suite, suite, strata))

    frozen_sizes = {
        key: sum(len(by_suite[suite][stratum]) for stratum in strata)
        for key, suite, strata in groups
    }
    if all(key not in counts or counts[key] >= frozen_sizes[key] for key, _, _ in groups):
        return copy.deepcopy(manifest)

    drawn_ids: set[str] = set()
    for key, suite, strata in groups:
        target = counts.get(key)
        if target is None:
            chosen = [item for stratum in strata for item in by_suite[suite][stratum]]
        else:
            chosen = _deal_round_robin(strata, by_suite[suite], target)
        for item in chosen:
            drawn_ids.add(item["id"])

    kept = [item for item in items if item["id"] in drawn_ids]
    task_counts, stratum_counts = _kept_counts(kept)

    recorded_task_counts = {suite: 0 for suite in (manifest.get("task_counts") or {})}
    recorded_task_counts.update(task_counts)

    original_allocation = (manifest.get("selection") or {}).get("allocation") or {}
    allocation: dict[str, dict[str, int]] = {}
    for suite in original_allocation:
        allocation[suite] = {
            stratum: stratum_counts.get(suite, {}).get(stratum, 0)
            for stratum in original_allocation[suite]
        }
    for suite in stratum_counts:
        allocation.setdefault(suite, {
            stratum: stratum_counts[suite][stratum]
            for stratum in sorted(stratum_counts[suite])
        })

    suite_counts = dict(manifest.get("suite_counts") or {})
    for key, suite, strata in groups:
        if key in suite_counts:
            suite_counts[key] = sum(
                stratum_counts.get(suite, {}).get(stratum, 0) for stratum in strata
            )

    effective = copy.deepcopy(manifest)
    effective["items"] = kept
    effective["suite_counts"] = suite_counts
    effective["task_counts"] = recorded_task_counts
    selection = dict(effective.get("selection") or {})
    selection["allocation"] = allocation
    effective["selection"] = selection
    return effective


def _deal_round_robin(
    strata: list[str], by_stratum: dict[str, list[dict[str, Any]]], target: int
) -> list[dict[str, Any]]:
    """Deal one item per stratum per round in ascending name order until ``target`` is drawn.

    A stratum whose pool is exhausted is skipped for that round, never an error; the deal stops when
    every stratum is dry, so a count larger than the frozen set simply draws the frozen set.
    """
    drawn: list[dict[str, Any]] = []
    cursors = {stratum: 0 for stratum in strata}
    while len(drawn) < target:
        progressed = False
        for stratum in strata:
            if len(drawn) >= target:
                break
            pool = by_stratum[stratum]
            index = cursors[stratum]
            if index >= len(pool):
                continue
            drawn.append(pool[index])
            cursors[stratum] = index + 1
            progressed = True
        if not progressed:
            break
    return drawn


def _kept_counts(
    items: list[dict[str, Any]]
) -> tuple[dict[str, int], dict[str, dict[str, int]]]:
    """Return ``(per-suite counts, per-suite per-stratum counts)`` over the kept items."""
    task_counts: dict[str, int] = {}
    stratum_counts: dict[str, dict[str, int]] = {}
    for item in items:
        suite = item["suite"]
        stratum = item["stratum"]
        task_counts[suite] = task_counts.get(suite, 0) + 1
        stratum_counts.setdefault(suite, {})
        stratum_counts[suite][stratum] = stratum_counts[suite].get(stratum, 0) + 1
    return task_counts, stratum_counts


def resolution_pp(n: int, p: float = 0.5, z: float = 1.96) -> float | None:
    """Return the 95% half-width of a proportion in percentage points at ``n`` observations.

    Design §7's table, to one decimal: ``z * sqrt(p * (1 - p) / n) * 100``. Rounded, because the
    printed table and the manifest must not disagree about a platform-dependent float. An ``n``
    below one has **no** resolution: it returns ``None``, never ``0``, because a sample that was
    never taken is absent rather than perfectly resolved.
    """
    if n < 1:
        return None
    if not 0 < p < 1:
        raise ValueError(f"Proportion must be between zero and one, got {p}")
    return round(z * math.sqrt(p * (1 - p) / n) * 100, 1)


def _count(counts: dict[str, int], key: str) -> int:
    """Return one recorded allocation knob, refusing an absent one by name."""
    if not isinstance(counts, dict) or key not in counts:
        raise ValueError(f"counts records no {key!r}")
    value = counts[key]
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"counts[{key!r}] must be a non-negative integer")
    return value


def _required(value: dict[str, Any], key: str) -> Any:
    """Return one digest component, refusing to digest a manifest that does not record it.

    A component that is absent is not the same as one that is ``None``: ``None`` is digested as
    itself, and an absent key refuses, so a mistyped key cannot silently produce a digest over
    something else.
    """
    if key not in value:
        raise ValueError(f"Manifest records no {key}")
    return value[key]


def _non_empty_text(value: Any) -> bool:
    """Return True only for a non-empty string: a number is not a version and ``""`` is not one."""
    return isinstance(value, str) and bool(value)


def _validate_prompt_template_version(value: Any) -> None:
    """Accept one version for the whole suite set, or one per suite; refuse anything else.

    The manifest may record a single scalar version or a mapping of suite to version (one template
    per suite is what ``capability_suite.data.PROMPT_TEMPLATE_VERSIONS`` produces). Either shape is
    digested verbatim; an empty or non-text one is refused rather than digested as if it were a
    version.
    """
    if _non_empty_text(value):
        return
    if isinstance(value, dict) and value and all(
        _non_empty_text(key) and _non_empty_text(item) for key, item in value.items()
    ):
        return
    raise ValueError("Manifest records no prompt template version")
