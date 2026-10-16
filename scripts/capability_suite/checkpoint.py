"""Per-item checkpointing, the three-key resume key, and the provenance merge.

This is the module that makes a 20-24 hour sweep survivable (design §9.4). It owns three
things and delegates a fourth:

**A durable per-item record.** :func:`append_record` opens the checkpoint in ``"a"``, writes
one compact JSON line (``separators=(",", ":")``, non-ASCII preserved, trailing newline),
``flush()``es it and ``os.fsync``es the descriptor -- all inside the ``with``, so the
descriptor is valid. Fsync-per-item is what makes a crash at hour 19 cost one item rather
than the model. If an ``OSError`` (ENOSPC is the usual one) is raised by the write or the
fsync, the partial append is truncated back to the pre-append length: the record was not
made durable, so it must not be left visible, and the previous artifact stays intact. No
``.tmp`` sibling is ever created on this path.

**One resume rule, by object identity.** :func:`completed_task_ids` is literally
``standard100.runner.completed_task_ids``'s rule, :func:`repair_truncated_tail` is literally
``standard100.runner.repair_truncated_tail``, and :func:`write_json` /
:func:`merge_model_provenance` are literally ``run_clean_baseline.atomic_write_json`` /
``run_clean_baseline.merge_provenance``. Nothing here is a second implementation: design §4's
anti-goal is two implementations of the same measurement, and the ledger's R50 is exactly the
subset re-run that truncated another model's provenance -- so the artifact rule is imported
rather than re-derived.

**Two deliberately different strictness levels.** :func:`load_jsonl` is *lenient*: it skips a
line that will not parse, because it reads *summaries* that are merely reported. The
delegated :func:`completed_task_ids` is *strict*: it decides what must not be re-measured, so
it refuses a corrupt interior line by naming it, tolerates only a torn final line (which
:func:`repair_truncated_tail` can then remove), and rejects a duplicate ``task_id``. The
distinction is pinned by a test so nobody "fixes" one level into the other.

**Why strictness alone is not enough: refusal, not silence.** ``completed_task_ids``
*silently ignores* a record whose ``manifest_digest``, ``model_fingerprint`` or
``settings_fingerprint`` differs, and that silence is what §9.4 forbids -- a resumed sweep
must not blend two different runs. :func:`require_resumable` walks ``expected``'s keys in a
fixed order (``manifest_digest``, ``model_fingerprint``, ``settings_fingerprint``, then the
recorded ``settings``), compares each against ``recorded``, and raises
``ValueError(f"Cannot resume {what}: {key} differs from the saved run")`` naming the *first*
differing key (R49: no two states share one label). :func:`resume_or_create` uses it: an
absent file is written and returned, an existing file is parsed (unparseable text raises
rather than the file being treated as absent) and checked, and the **recorded** payload is
returned unchanged -- the resume path never rewrites, so a resumed run cannot silently change
its own identity.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import run_clean_baseline
import standard100.runner as standard100_runner
from standard100.data import canonical_json

#: The per-item checkpoint: one JSON object per line, fsynced as each item completes.
CHECKPOINT_NAME = "items.jsonl"
RUN_JSON_NAME = "run.json"
MODEL_JSON_NAME = "model.json"
RESOURCE_NAME = "resource.json"
RUN_MANIFEST_NAME = "manifest.json"
SERVER_LOG_NAME = "llama-server.log"

#: The one resume rule, in the frozen module's own words (design §4's anti-goal).
_completed = standard100_runner.completed_task_ids

#: R50's merge rule and §9.4's atomic-write rule, by object identity -- never a second copy.
write_json = run_clean_baseline.atomic_write_json
merge_model_provenance = run_clean_baseline.merge_provenance
repair_truncated_tail = standard100_runner.repair_truncated_tail

#: The resume key's fields, compared in this fixed order; ``settings`` is compared last.
RESUME_KEY_ORDER = (
    "manifest_digest",
    "model_fingerprint",
    "settings_fingerprint",
    "settings",
)

#: The statuses a durable record may carry and still count as completed.
COMPLETED_STATUSES = ("generated", "failed")

__all__ = [
    "CHECKPOINT_NAME",
    "COMPLETED_STATUSES",
    "MODEL_JSON_NAME",
    "RESOURCE_NAME",
    "RESUME_KEY_ORDER",
    "RUN_JSON_NAME",
    "RUN_MANIFEST_NAME",
    "SERVER_LOG_NAME",
    "ResumeKey",
    "append_record",
    "completed_task_ids",
    "is_completed_record",
    "load_jsonl",
    "merge_model_provenance",
    "repair_truncated_tail",
    "require_resumable",
    "resume_or_create",
    "settings_fingerprint",
    "write_json",
]


@dataclass(frozen=True)
class ResumeKey:
    """The three values that must agree for a run to be resumed rather than mixed.

    ``manifest_digest`` pins the frozen item set, ``model_fingerprint`` the model file, and
    ``settings_fingerprint`` the suite counts and sampling settings.
    """

    manifest_digest: str
    model_fingerprint: str
    settings_fingerprint: str


def settings_fingerprint(settings: dict[str, Any]) -> str:
    """Return ``sha256(canonical_json(settings))`` -- the tree's one canonicalisation.

    ``standard100.data.canonical_json`` sorts keys, so the fingerprint is independent of the
    dict's iteration order while a changed value (say a 10-item pilot becoming a 60-item run)
    changes the digest.
    """
    return hashlib.sha256(canonical_json(settings)).hexdigest()


def append_record(path: Path, record: dict[str, Any]) -> None:
    """Append one compact, fsynced JSON line to ``path``, creating the parent directory.

    The line is written, flushed and fsynced before this function returns, so a crash after
    it returns cannot lose the record. On ``OSError`` -- an ENOSPC write or an ENOSPC fsync --
    the partial append is truncated back to the file's previous length and the error is
    re-raised: a line that never became durable is not left behind, and no ``.tmp`` sibling
    is created on this path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    previous_size = path.stat().st_size if path.exists() else 0
    try:
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        _truncate_to(path, previous_size)
        raise


def _truncate_to(path: Path, size: int) -> None:
    """Best-effort rollback of a failed append; a second failure is swallowed."""
    try:
        with path.open("r+b") as stream:
            stream.truncate(size)
    except OSError:
        pass


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Return the parseable JSON objects in ``path``, skipping malformed lines.

    Deliberately lenient: an absent file is ``[]`` and a line that is blank, unparseable or
    not a JSON object is skipped rather than raised. This reader reports *summaries*; the
    strict reader that decides what must not be re-measured is :func:`completed_task_ids`.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    records: list[dict[str, Any]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def completed_task_ids(path: Path, key: ResumeKey) -> set[str]:
    """Return the task ids ``path`` records as complete for ``key``.

    Delegation, not reimplementation: this is ``standard100.runner.completed_task_ids`` with
    the key unpacked. That function tolerates only a torn *final* line, refuses a corrupt or
    malformed *interior* line by naming its line number, rejects a duplicate ``task_id``, and
    accepts ``status in ("generated", "failed")`` -- a failed item is complete enough that it
    is not retried forever.
    """
    return _completed(
        path, key.manifest_digest, key.model_fingerprint, key.settings_fingerprint
    )


def is_completed_record(record: dict[str, Any], key: ResumeKey) -> bool:
    """Return whether one record counts as complete for ``key``.

    The per-record half of the delegated rule: the three key values must match and ``status``
    must be one of :data:`COMPLETED_STATUSES`. A test cross-checks it against
    :func:`completed_task_ids` on a one-record file so the two cannot drift apart.
    """
    return (
        isinstance(record, dict)
        and isinstance(record.get("task_id"), str)
        and record.get("manifest_digest") == key.manifest_digest
        and record.get("model_fingerprint") == key.model_fingerprint
        and record.get("settings_fingerprint") == key.settings_fingerprint
        and record.get("status") in COMPLETED_STATUSES
    )


def require_resumable(
    recorded: dict[str, Any], expected: dict[str, Any], *, what: str
) -> None:
    """Raise unless ``recorded`` may be resumed for ``expected``; name the first difference.

    ``completed_task_ids`` *silently ignores* a record whose fingerprint differs, and silence
    is what §9.4 forbids: a sweep resumed against a different item set, model or settings
    would blend two runs. This walks :data:`RESUME_KEY_ORDER` in that order, compares each key
    that ``expected`` carries against ``recorded``, and raises
    ``ValueError(f"Cannot resume {what}: {key} differs from the saved run")`` on the first
    difference (R49: one cause, one label). A recorded payload that is not a JSON object is
    its own refusal rather than sharing the "differs" sentence, because it is a different
    state: nothing was recorded that could be resumed.
    """
    if not isinstance(recorded, dict):
        raise ValueError(f"Cannot resume {what}: the recorded artifact is not a JSON object")
    for name in RESUME_KEY_ORDER:
        if name not in expected:
            continue
        if recorded.get(name) != expected[name]:
            raise ValueError(f"Cannot resume {what}: {name} differs from the saved run")


def resume_or_create(path: Path, expected: dict[str, Any], *, what: str) -> dict[str, Any]:
    """Return the payload to use for ``path``: written when absent, checked when present.

    An absent file is written with :func:`write_json` and ``expected`` is returned. An
    existing file is parsed -- unparseable text raises, it is never treated as absent (R49) --
    checked with :func:`require_resumable`, and its **recorded** payload is returned. The
    resume path never rewrites the file, so a resumed run keeps whatever the original run
    recorded and cannot silently change its own identity.
    """
    if not path.exists():
        write_json(path, expected)
        return expected
    recorded = json.loads(path.read_text(encoding="utf-8"))
    require_resumable(recorded, expected, what=what)
    return recorded
