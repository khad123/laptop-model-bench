"""Recorded run identity: ``comparable_group``, ``run_id`` and ``primary_run_id``.

Design 8.1 separates three levels that Milestone 1 had conflated:

* ``comparable_group`` (on every record and artifact) says *these numbers may be aggregated
  together*. A changed group means the numbers are no longer the same kind of number.
* ``run_id`` says *this is which run of it*. A changed id means the same kind of number,
  measured again. It is minted once by :func:`mint_run_id` and persisted, so a resumed run
  reuses its recorded id and never mints a second one. An artifact that never recorded one
  -- every legacy artifact -- gets a **derived** label from :func:`derived_run_id` instead,
  and derived is not recorded: ``RUN_ID_RECORDED``, ``RUN_ID_DERIVED`` and
  ``RUN_ID_UNREADABLE`` are the three labels a record's provenance carries, so a rendered
  row can state which of the three it is rather than presenting an inference as a
  measurement (R36's lesson).
* ``primary_run_id`` (in the protocol's manifest) says *this is the run the page reports when
  a group holds more than one*.

Two different ``manifest.json`` files are read here, and they are deliberately never merged:

* ``results/<protocol_version>/manifest.json`` -- the **protocol** manifest, read by
  :func:`read_protocol_manifest`. It records the protocol's ``primary_run_id`` and its
  ``metric_tolerances`` (design 8.4). A metric absent from that map has **no recorded
  tolerance** and is compared exactly; an absent tolerance is never read as agreement.
* ``results/<protocol_version>/runs/<run_id>/manifest.json`` -- a **run** manifest, read by
  :func:`read_run_identities`. Its own ``run_id`` is what identifies the run: the loader
  globs ``runs/*/manifest.json`` and reads the id from inside the file, so renaming the
  directory does not rename the run. A directory name that disagrees with the id inside it
  is not silently accepted -- :attr:`RunIdentity.renamed` reports it and carries both names,
  so the auditor can say which directory disagrees with which recorded id.

Nothing here writes, and nothing here raises. A missing or unreadable artifact yields an
identity with ``run_id == ""`` and a non-empty ``error``, one message per cause, so "present
but broken" is never read as "absent" and never skipped: a run whose identity cannot be read
is a finding, not a gap (R49). Every returned collection is sorted, so no filesystem
iteration order can leak into a rendered value.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

#: The three provenance labels for a record's ``run_id``. ``RUN_ID_RECORDED`` means the id
#: was read from the artifact; ``RUN_ID_DERIVED`` means it was derived by
#: :func:`derived_run_id` because the artifact never recorded one; ``RUN_ID_UNREADABLE``
#: means the identity could not be read at all. A derived id is never presented as a
#: recorded one.
RUN_ID_RECORDED = "recorded"
RUN_ID_DERIVED = "derived"
RUN_ID_UNREADABLE = "unreadable"

RUNS_DIR = "runs"
PROTOCOL_MANIFEST = "manifest.json"
#: The pattern, relative to ``results/``, that finds every run manifest in the tree.
RUN_MANIFEST_GLOB = "*/runs/*/manifest.json"

_RESULTS = "results"
_PROTOCOL_LABEL = "protocol manifest"
_RUN_LABEL = "run manifest"


@dataclass(frozen=True)
class ProtocolManifest:
    """One protocol's ``manifest.json``: its primary run and its per-metric tolerances.

    ``protocol_version`` is the version the manifest records about itself, falling back to
    the name of the directory it sits in when it records none. ``error`` is empty exactly
    when the file was read as a JSON object: a readable manifest that records no
    ``primary_run_id`` gives ``primary_run_id is None`` with ``error == ""``, which is a
    recorded absence and a different state from a read failure (R49).
    """

    protocol_version: str
    path: str
    primary_run_id: str | None
    metric_tolerances: tuple[tuple[str, float], ...]
    error: str


@dataclass(frozen=True)
class RunIdentity:
    """One ``runs/<directory>/manifest.json``, identified by the ``run_id`` inside it.

    ``directory`` is the name on disk and ``run_id`` the recorded value; when the two
    disagree the run is :attr:`renamed`, and ``run_id`` -- never the directory name -- is
    the run's identity. An unreadable manifest keeps ``run_id == ""`` with a non-empty
    ``error``: that is not a renaming, so :attr:`renamed` is ``False``, and the identity is
    still returned rather than dropped so the auditor can name it.
    """

    protocol_version: str
    directory: str
    run_id: str
    path: str
    error: str

    @property
    def renamed(self) -> bool:
        """Return True when the directory name disagrees with the recorded ``run_id``.

        False when the manifest could not be read: a read failure is not a renaming.
        """
        if self.error or not self.run_id:
            return False
        return self.run_id != self.directory


def derived_run_id(protocol_version: str, source_path: str, source_mtime: str) -> str:
    """Return the derived ``run_id`` for an artifact that never recorded one.

    Design 8.1, verbatim: ``legacy:{protocol_version}:{sha256(source_path +
    source_mtime)[:8]}``. It is a **label for provenance**, not a recorded identity: it is
    deliberately not stable across a move or a rewrite, and it never disambiguates two runs
    -- a group holding a derived record has no recorded primary, so the selector refuses
    rather than choosing between them.
    """
    digest = hashlib.sha256((source_path + source_mtime).encode("utf-8")).hexdigest()[:8]
    return f"legacy:{protocol_version}:{digest}"


def mint_run_id(suite_digest: str, settings_digest: str, recorded: Iterable[str]) -> str:
    """Return the next unused ``run_id`` for one ``(suite, settings)`` pair.

    Design 8.1: ``{suite_digest[:12]}-{settings_digest[:8]}-{sequence:02d}``, with
    ``sequence`` the lowest non-negative integer not already recorded. The answer is a
    function of the *set* of recorded ids, so it does not depend on their order, and a
    function of the ids alone, so it does not depend on any path or any state of the
    results tree beyond which ids exist.

    This mints an id for a **new** run. A resumed run reuses its recorded id and must not
    call this: minting again would give one run two ids.
    """
    prefix = f"{suite_digest[:12]}-{settings_digest[:8]}-"
    used = set(recorded)
    sequence = 0
    while f"{prefix}{sequence:02d}" in used:
        sequence += 1
    return f"{prefix}{sequence:02d}"


def read_protocol_manifest(protocol_dir: Path) -> ProtocolManifest:
    """Return ``<protocol_dir>/manifest.json`` with its tolerances ordered by metric name.

    ``metric_tolerances`` holds one ``(metric, tolerance)`` pair per numeric entry of the
    manifest's map. An entry that is not a number is dropped, never coerced to ``0``: a
    metric with no usable recorded tolerance has none, and is compared exactly rather than
    against an invented one.
    """
    directory = Path(protocol_dir)
    path = directory / PROTOCOL_MANIFEST
    payload, error = _read_json_object(path, _PROTOCOL_LABEL)
    return ProtocolManifest(
        protocol_version=_recorded_text(payload.get("protocol_version")) or directory.name,
        path=str(path),
        primary_run_id=_recorded_text(payload.get("primary_run_id")),
        metric_tolerances=_tolerances(payload.get("metric_tolerances")),
        error=error,
    )


def read_run_identities(protocol_dir: Path) -> tuple[RunIdentity, ...]:
    """Return one identity per ``<protocol_dir>/runs/*/manifest.json``, in directory order.

    Every matching directory yields an identity and none is skipped, because a run whose
    identity cannot be read is a finding rather than an absence. Each ``run_id`` is read
    from **inside** the file, so the returned identity is the run's recorded one even when
    its directory has been renamed.
    """
    directory = Path(protocol_dir)
    identities = []
    for path in (directory / RUNS_DIR).glob(f"*/{PROTOCOL_MANIFEST}"):
        payload, error = _read_json_object(path, _RUN_LABEL)
        run_id = _recorded_text(payload.get("run_id"))
        if not error and run_id is None:
            error = f"{_RUN_LABEL} records no run_id: {path}"
        identities.append(RunIdentity(
            protocol_version=directory.name,
            directory=path.parent.name,
            run_id=run_id or "",
            path=str(path),
            error=error,
        ))
    return tuple(sorted(identities, key=lambda item: (item.directory, item.path)))


def load_run_identities(root: Path) -> tuple[RunIdentity, ...]:
    """Return every run identity under ``<root>/results``, by protocol, then directory.

    ``root`` is the project root, the directory containing ``results/``. The protocol
    directories are found by globbing the run manifests themselves, so a directory holding
    no run contributes nothing; the result is the union of :func:`read_run_identities` over
    them, ordered by ``(protocol_version, directory, path)`` so the order never depends on
    the filesystem's.
    """
    results = Path(root) / _RESULTS
    run_dirs = {path.parent for path in results.glob(RUN_MANIFEST_GLOB)}
    protocol_dirs = {run_dir.parent.parent for run_dir in run_dirs}
    found = [item for protocol_dir in protocol_dirs
             for item in read_run_identities(protocol_dir)]
    return tuple(sorted(found, key=lambda item: (item.protocol_version, item.directory,
                                                 item.path)))


def _read_json_object(path: Path, label: str) -> tuple[dict[str, Any], str]:
    """Return ``(payload, error)`` for one JSON object file, without ever raising.

    One message per cause, because "the file is not there" and "the file is there and
    broken" must not share a reason (R49): absent, unreadable (a directory in its place, a
    permission failure), not valid JSON, and JSON that is not an object each get their own.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, f"{label} not found: {path}"
    except OSError as exc:
        return {}, f"{label} unreadable: {path}: {exc}"
    except UnicodeDecodeError:
        return {}, f"{label} is not valid JSON: {path}"
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return {}, f"{label} is not valid JSON: {path}"
    if not isinstance(payload, dict):
        return {}, f"{label} is not a JSON object: {path}"
    return payload, ""


def _recorded_text(value: Any) -> str | None:
    """Return a non-empty string as itself, and ``None`` for anything else.

    A number, a list or an empty string is not an identity and is never read as one.
    """
    return value if isinstance(value, str) and value else None


def _tolerances(value: Any) -> tuple[tuple[str, float], ...]:
    """Return the recorded ``(metric, tolerance)`` pairs, ordered by metric name.

    Only numbers are tolerances and a ``bool`` is not one, so anything else is dropped
    rather than coerced: the metric keeps no recorded tolerance instead of being compared
    against a fabricated ``0``.
    """
    if not isinstance(value, dict):
        return ()
    pairs = [(metric, float(tolerance)) for metric, tolerance in value.items()
             if isinstance(metric, str) and isinstance(tolerance, (int, float))
             and not isinstance(tolerance, bool)]
    return tuple(sorted(pairs))
