# Milestone 2a — Recorded Run Identity Implementation Plan

> **Revision 2026-10-16 (post-Task-1):** `identity.protocol_version` was renamed. The join key is now `protocol_dir` (the directory name, on both dataclasses); the in-manifest claim is `recorded_protocol_version`, with `version_disagrees` on `ProtocolManifest`. `derived_run_id`'s `protocol_version` *parameter* is unrelated and unchanged — it genuinely is a protocol version value.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every evidence record a recorded run identity, and make the selector between records **refuse** rather than pick — so that which run a page describes is a property of the artifact, not of a directory name.

**Architecture:** A new `scripts/dashboard/identity.py` owns the three names of design §8.1 (`comparable_group`, `run_id`, `primary_run_id`), mints `run_id` deterministically, derives one for legacy artifacts and reads it from inside `runs/*/manifest.json` for the new protocol. `evidence.EvidenceRecord` carries the identity and its provenance; `score._sole_record` keeps its signature and gains the three cases of §8.2; `audit` reports `ambiguous_run_identity` and the rename detector; `render` shows a repeat marker that renders nothing on the current tree. Nothing writes outside `results/dashboard/` and the shipped artifacts stay byte-identical.

**Tech Stack:** Python 3.10+ standard library only (no third-party packages, no network). `unittest` for tests (pytest is not installed on this machine). Inline SVG and vanilla JS in the page.

**Spec:** `docs/superpowers/specs/2026-10-16-milestone-2-design.md` **§8 only** (with §4 anti-goals, §14 criteria 3/5/6/7/8 and §19's ordering as constraints). The Milestone 1 spec `docs/superpowers/specs/2026-10-15-consolidated-dashboard-design.md` (§4, §5, §6, §12) still binds.

## Global Constraints

- Python 3.10+. **Standard library only.** No third-party imports, ever.
- **No network access** at any point in this subsystem.
- Tests use `unittest`, never pytest — **pytest is not installed on this machine.** Run as `python3 scripts/tests/test_dashboard_<name>.py`.
- The build **only reads** existing artifacts; it never writes outside `results/dashboard/`.
- Output must be **byte-identical across repeated runs**; no wall-clock and no set/dict iteration order in scored output.
- Missing data renders as `—` and is **never** coerced to zero.
- Failed, incomplete and unusable models **remain visible**; never dropped.
- **No quality+speed composite** may be a headline.
- The single HTML output is **self-contained**: no CDN, no external assets, no JS libraries, offline `file://`, renders at 1366×768.
- **Never merge protocols.** `comparable_group` is enforced; a selector that is ambiguous must refuse rather than guess.

Two more constraints bind every task, and they are why this subsystem changes no shipped byte:

- **Design §8.3 and §14 criterion 5: on the current tree this change is inert.** Every one of the real store's 222 `(model, axis, metric)` groups either has exactly one record (213 groups, §8.2 case 1) or carries records from two `comparable_group`s (9 groups, spec §6.1's existing refusal). The output of `python3 scripts/build_dashboard.py` must therefore be byte-identical before and after this subsystem — proven, not asserted (Task 6). This plan adds **no column, no row and no CSS rule** to the page.
- **Design §12.4's mockup gate: no change to `render.py`/`render_*.py` before the owner approves the mockup.** Task 5 is the one exception and it is recorded as a deliberate deviation with its reason: design §8.4 requires a repeat marker, and the marker is implemented with existing CSS classes and no new rule, so it renders zero bytes on the current tree and pre-empts nothing in the visual contract. The final visual treatment of the marker belongs to the redesign task.

### Baseline measured on this tree (2026-10-16)

- `python3 scripts/tests/test_*.py` → **439 tests, all `OK`**, across 13 files. 439 is also the number of `def test_` methods, so nothing is skipped or uncollected.
- The **dashboard subsystem is 385 of those 439** (`test_build_dashboard.py` 14, `test_dashboard_audit.py` 47, `test_dashboard_clean_baseline.py` 85, `test_dashboard_evidence.py` 43, `test_dashboard_render_common.py` 11, `test_dashboard_render_methodology.py` 7, `test_dashboard_render.py` 100, `test_dashboard_score.py` 61, `test_dashboard_stats.py` 17). The design's "385 tests run per the last implementer" and "439 `def test_` methods" are both correct and describe different scopes — the discrepancy is closed, not outstanding.
- The other 54: `test_external_benchmark_runner.py` 23, `test_local_app_batch.py` 5, `test_loop_detection.py` 6, `test_standard100.py` 20. `test_standard100.py` needs the repo root on `PYTHONPATH` (`PYTHONPATH=/home/conan/laptop-model-bench python3 scripts/tests/test_standard100.py`) because it imports `scripts.standard100`; the nine dashboard files need no such flag.
- Every task reports the real count it reaches; per M1's R3 a stated count is **indicative**, and the contract is that **every named test exists and passes and no test is deleted, skipped or loosened**. A count *drop* is a failure; a count rise is expected.
- The store: 231 records, 18 models, 222 groups (213 single-record, 9 two-`comparable_group`).
- The pre-change build, captured with `python3 scripts/build_dashboard.py --output /tmp/opencode/m2a-before` on this tree:

| file | sha256 |
|---|---|
| `index.html` | `f6494ff4ca0dd3d2c0afce93a8638561e41ec5cb36237c6911171261133d378f` |
| `scores.csv` | `f22b9d4d503310ac203a7f221a725f4f06dd40a399a7d195fb79d04cc63ee4f9` |
| `scores.json` | `40f28db9d069e26ea7f803df3784e5b422fdff741bcb00802b23284a0eb04eaf` |
| `audit.md` | `47c85e51abf1df195bf2d633528b5e482bdabbf2b1e4e0c79bdc327832113ed0` |

These hashes depend on the inputs' mtimes. Re-capture them with the same command if any file under `results/` changes before the gate is run.

### Ambiguities in §8 resolved here

1. **Two `manifest.json` files, not one.** §8.1 says `primary_run_id` lives in "the protocol's `manifest.json`" *and* that loaders glob `runs/*/manifest.json`. Resolved: `results/<protocol_version>/manifest.json` is the **protocol manifest** (carries `primary_run_id` and `metric_tolerances`); `results/<protocol_version>/runs/<run_id>/manifest.json` is the **run manifest** (carries that run's own `run_id`). §9's runner must write both; §8 reads them and refuses when either is unreadable.
2. **"exactly one `run_id`" means exactly one *record*.** §8.2 case 1 read literally would let two records sharing one `run_id` resolve positionally — the defect. Resolved: a group resolves as case 1 only when it holds exactly one record; any other shape falls to case 3.
3. **`_sole_record` keeps its signature, so the record carries the primary.** For a frozen `_sole_record(records)` to apply case 2 it must see the primary on the records it is given. Resolved: the loader stamps the protocol manifest's `primary_run_id` onto every record it emits; a group whose records disagree about it is case 3.

## Review Focus

Five input classes this subsystem exists to refuse. Each gets its own test in the owning task.

1. **A directory name that disagrees with the `run_id` inside it.** The brief's whole point: renaming a folder must not rename a run, and a mismatch must not pass silently — the *recorded* id wins and the paperwork is reported. Task 1 `test_a_directory_name_disagreeing_with_the_inner_run_id_is_marked_renamed` and `test_a_renamed_run_is_still_identified_by_its_recorded_id`; Task 4 `test_a_renamed_run_directory_is_reported` and `test_a_matching_run_directory_is_not_reported`.
2. **Two records claiming `primary_run_id`.** A duplicate claim means the group has no single recorded primary, so nothing may be chosen. Task 3 `test_two_records_claiming_the_primary_are_refused` (and `test_two_records_with_one_run_id_are_refused`); Task 4 `test_an_unordered_duplicate_produces_an_ambiguous_run_identity_finding`.
3. **A manifest present but unreadable.** "Present but broken" must not read as "absent", and it must not be skipped — the run's identity is unknown, so the group refuses and the audit says why. Task 1 `test_an_unreadable_run_manifest_is_recorded_with_an_error_not_skipped`; Task 3 `test_an_unreadable_run_identity_is_refused_even_alone`; Task 4 `test_an_unreadable_run_identity_produces_a_finding`.
4. **A legacy artifact that never carried a `run_id`.** It gets a *derived* id, marked derived, and a derived id must never disambiguate two runs — a group holding a derived record and a recorded one has no recorded primary, so it refuses. Task 2 `test_a_legacy_record_is_marked_derived_not_recorded`; Task 3 `test_a_legacy_derived_id_never_disambiguates_two_runs`.
5. **A group whose records are legitimately identical apart from identity.** This is the defect's exact shape: same group, same value, two runs. Selection must be order-independent, and identical repeats must not be marked as disagreeing. Task 3 `test_an_unordered_duplicate_is_never_resolved_by_sort_order`; Task 5 `test_identical_repeats_render_no_marker`.

---

### Task 1: The three names, the minted id and the rename detector

**Files:**
- Create: `scripts/dashboard/identity.py`
- Test: `scripts/tests/test_dashboard_identity.py`

**Interfaces:**
- Consumes: nothing. `identity.py` imports only the standard library (`dataclasses`, `hashlib`, `json`, `pathlib`, `typing`), so it cannot import `evidence.py` and there is no cycle.
- Produces:
  - `RUN_ID_RECORDED = "recorded"`, `RUN_ID_DERIVED = "derived"`, `RUN_ID_UNREADABLE = "unreadable"`
  - `RUNS_DIR = "runs"`, `PROTOCOL_MANIFEST = "manifest.json"`, `RUN_MANIFEST_GLOB = "*/runs/*/manifest.json"`
  - `derived_run_id(protocol_version: str, source_path: str, source_mtime: str) -> str`
  - `mint_run_id(suite_digest: str, settings_digest: str, recorded: Iterable[str]) -> str`
  - `@dataclass(frozen=True) class ProtocolManifest` with `protocol_dir: str`, `recorded_protocol_version: str`, `path: str`, `primary_run_id: str | None`, `metric_tolerances: tuple[tuple[str, float], ...]`, `error: str`
  - `@dataclass(frozen=True) class RunIdentity` with `protocol_dir: str`, `directory: str`, `run_id: str`, `path: str`, `error: str`, and property `renamed: bool`
  - `read_protocol_manifest(protocol_dir: Path) -> ProtocolManifest`
  - `read_run_identities(protocol_dir: Path) -> tuple[RunIdentity, ...]`
  - `load_run_identities(root: Path) -> tuple[RunIdentity, ...]`

- [ ] **Step 1: Write the failing test**

`scripts/tests/test_dashboard_identity.py` — four test classes, 23 tests. Signatures and assertions, bodies omitted where the name determines them:

```python
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from dashboard import identity


class DerivedRunIdTests(unittest.TestCase):
    def test_derived_run_id_is_the_documented_formula(self):
        # f"legacy:{protocol_version}:{sha256(source_path + source_mtime)[:8]}"
        expected = "legacy:standard-100-v1:" + hashlib.sha256(
            b"results/summary.json2026-10-15T00:00:00+00:00").hexdigest()[:8]
        self.assertEqual(identity.derived_run_id(
            "standard-100-v1", "results/summary.json", "2026-10-15T00:00:00+00:00"), expected)

    def test_derived_run_id_is_deterministic(self):
        # two calls with the same inputs are equal

    def test_two_artifacts_of_one_protocol_get_different_ids(self):
        # paths differ -> ids differ

    def test_a_changed_mtime_changes_the_id(self):
        # the artifact was re-written, so it is not the same artifact

    def test_the_protocol_version_is_part_of_the_id(self):
        # same path+mtime, two protocol versions -> two ids


class MintedRunIdTests(unittest.TestCase):
    def test_first_run_mints_sequence_zero(self):
        self.assertEqual(identity.mint_run_id("a" * 64, "b" * 64, []), "aaaaaaaaaaaa-bbbbbbbb-00")

    def test_an_existing_run_forces_the_next_sequence(self):
        self.assertEqual(identity.mint_run_id("a" * 64, "b" * 64, ["aaaaaaaaaaaa-bbbbbbbb-00"]),
                         "aaaaaaaaaaaa-bbbbbbbb-01")

    def test_the_sequence_is_the_lowest_unused_not_the_highest_plus_one(self):
        # recorded {"...-00", "...-01", "...-03"} -> "...-02"

    def test_minting_is_independent_of_the_recorded_order(self):
        # the same set in two orders gives the same id

    def test_a_different_settings_digest_mints_its_own_sequence(self):
        # "...-00" recorded for settings bbbbbbbb does not push settings cccccccc off 00

    def test_a_different_suite_digest_is_a_different_protocol(self):
        # both start at 00


class ProtocolManifestTests(unittest.TestCase):
    def test_reads_the_primary_and_the_per_metric_tolerances(self):
        # {"protocol_version": ..., "primary_run_id": "x", "metric_tolerances": {"gsm8k": 1.5}}
        # -> primary_run_id == "x", metric_tolerances == (("gsm8k", 1.5),), error == ""

    def test_tolerances_are_ordered_by_metric_name(self):
        # {"b": 1, "a": 2} -> (("a", 2.0), ("b", 1.0))

    def test_an_absent_protocol_manifest_yields_no_primary_and_an_error(self):
        # error non-empty, primary_run_id is None -- refused, never defaulted

    def test_an_unreadable_protocol_manifest_yields_no_primary_and_an_error(self):
        # a directory where the file should be: error non-empty, primary_run_id is None

    def test_a_protocol_manifest_without_a_primary_reports_no_primary(self):
        # {} -> primary_run_id is None, error == "" (recorded absence, not a read failure)


class RunIdentityTests(unittest.TestCase):
    def _tree(self, protocol="capability-suite-20261016", runs=("aaa-bbb-00", "aaa-bbb-01")):
        # build <tmp>/results/<protocol>/manifest.json and
        # <tmp>/results/<protocol>/runs/<name>/manifest.json with {"run_id": name}
        ...

    def test_runs_are_found_by_globbing_and_read_from_inside_the_file(self):
        # a run directory named "not-an-id" holding {"run_id": "aaa-bbb-00"} is found with
        # run_id == "aaa-bbb-00" and directory == "not-an-id"

    def test_a_directory_name_disagreeing_with_the_inner_run_id_is_marked_renamed(self):
        # renamed is True, run_id is the recorded value, error == ""

    def test_a_matching_directory_is_not_marked_renamed(self):
        # renamed is False

    def test_a_renamed_run_is_still_identified_by_its_recorded_id(self):
        # run_id == "aaa-bbb-00" while directory == "renamed-later"

    def test_an_unreadable_run_manifest_is_recorded_with_an_error_not_skipped(self):
        # {"run_id": ""}, error non-empty, renamed is False (an unreadable file is not a
        # renaming), and the identity is still present in the returned tuple

    def test_identities_are_ordered_by_protocol_version_then_directory(self):
        # two protocols, three runs -> a fully sorted tuple

    def test_an_absent_runs_directory_yields_no_identities(self):
        # an empty results tree -> ()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_identity.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'dashboard.identity'`

- [ ] **Step 3: Implement `scripts/dashboard/identity.py`**

Four rules need stating because the signature does not determine them.

`derived_run_id` — design §8.1 verbatim: `f"legacy:{protocol_version}:{sha256((source_path + source_mtime).encode('utf-8')).hexdigest()[:8]}"`. It is a *label for provenance*, and it is deliberately not stable across a move; that is what makes it derived rather than recorded. It never disambiguates two runs, because a group holding a derived record has no recorded primary and therefore refuses (Task 3).

`mint_run_id` — `prefix = f"{suite_digest[:12]}-{settings_digest[:8]}-"`; `sequence` is the lowest non-negative integer `n` whose `f"{prefix}{n:02d}"` is not in `set(recorded)`; return that string. Sort nothing, iterate nothing: the answer depends on the *set* only, so it is order-independent. Minting twice is a new run; a resume reuses the recorded id and must not call this.

`read_protocol_manifest` — read `<protocol_dir>/manifest.json`. A missing file, a directory in its place, invalid JSON or a non-object payload all give `primary_run_id=None`, `metric_tolerances=()`, a non-empty `error`. A readable file with no `primary_run_id` key gives `primary_run_id=None` with `error == ""` — the two are different states and must not share a reason (R49's lesson). `metric_tolerances` accepts only `int`/`float` non-`bool` values and emits them sorted by metric name; an unparseable value is dropped, never coerced to `0`.

`read_run_identities` / `load_run_identities` — glob `<protocol_dir>/runs/*/manifest.json`, one `RunIdentity` per match, `directory = path.parent.name`, `run_id` read **from inside the file**. `renamed = not error and bool(run_id) and run_id != directory`. A file that is unreadable yields `run_id=""`, a non-empty `error`, and `renamed == False`. Never skip a directory: a run whose identity cannot be read is a finding, not an absence. `load_run_identities(root)` unions `read_run_identities` over every `<root>/results/*/` directory that contains a `runs/` directory, in `protocol_dir` order, then directory order.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_identity.py`
Expected: `OK` with 23 tests.

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/identity.py scripts/tests/test_dashboard_identity.py
git commit -m "feat(dashboard): add run identity, minting and the rename detector"
```

---

### Task 2: Identity on the evidence record

**Files:**
- Modify: `scripts/dashboard/evidence.py`
- Modify: `scripts/tests/test_dashboard_score.py`, `scripts/tests/test_dashboard_audit.py`, `scripts/tests/test_dashboard_render.py`, `scripts/tests/test_dashboard_render_methodology.py`, `scripts/tests/test_dashboard_clean_baseline.py` (fixture keyword arguments only)
- Test: `scripts/tests/test_dashboard_evidence.py` (append `RunIdentityTests`)

**Interfaces:**
- Consumes: `identity.derived_run_id`, `identity.RUN_ID_DERIVED`, `identity.RUN_ID_UNREADABLE` (Task 1).
- Produces:
  - `EvidenceRecord` gains four **required** fields, inserted after `comparable_group` and before `source_path`, in this order: `run_id: str`, `run_id_source: str`, `primary_run_id: str | None`, `tolerance: float | None`.
  - `evidence._derived_identity(protocol_version: str, source_path: str, source_mtime: str) -> dict[str, Any]` returning exactly `{"run_id": ..., "run_id_source": RUN_ID_DERIVED, "primary_run_id": None, "tolerance": None}`.

`run_id_source` is one of `RUN_ID_RECORDED` / `RUN_ID_DERIVED` / `RUN_ID_UNREADABLE`. `tolerance` is the metric's recorded repeat tolerance in the record's own `unit` (design §8.4); `None` means no tolerance was recorded, which is compared exactly rather than treated as zero.

- [ ] **Step 1: Write the failing test**

Append to `scripts/tests/test_dashboard_evidence.py`:

```python
class RunIdentityTests(unittest.TestCase):
    def test_every_record_the_real_store_emits_carries_a_run_id_and_its_source(self):
        # evidence.build_evidence_store(_ROOT, {}) -> for every record:
        # record.run_id is a non-empty str and record.run_id_source == identity.RUN_ID_DERIVED

    def test_a_legacy_record_is_marked_derived_not_recorded(self):
        # one record from the real Standard-100 summary -> RUN_ID_DERIVED, primary_run_id None

    def test_records_from_one_legacy_artifact_share_one_derived_id(self):
        # two model_summaries in one summary.json -> identical run_id (one run of the protocol)

    def test_two_legacy_artifacts_get_different_derived_ids(self):
        # the Standard-100 summary and the clean-baseline measurements.json differ

    def test_the_derived_id_matches_the_formula_for_its_own_artifact(self):
        # run_id == identity.derived_run_id(record.protocol_version, record.source_path,
        #                                   record.source_mtime)

    def test_no_loader_stamps_a_primary_or_a_tolerance_today(self):
        # every real record has primary_run_id is None and tolerance is None,
        # because no protocol manifest exists yet (design 8.1: nothing recorded yet)

    def test_the_run_identity_reaches_both_quality_and_telemetry_records(self):
        # a real model's quality record and its resource record share run_id/source
```

Then update the six fixture sites, **adding keyword arguments only**: `run_id=...`, `run_id_source=evidence.RUN_ID_DERIVED`, `primary_run_id=None`, `tolerance=None`.

- `test_dashboard_score.py::_record`, `test_dashboard_audit.py::_record`, `test_dashboard_render.py::_record`, `test_dashboard_render_methodology.py::_record`: add a keyword `run_id=None` that defaults to `f"legacy:test:{model_key}:{axis}:{metric}"`.
- `test_dashboard_clean_baseline.py::SyntheticConflictTests.test_a_synthetic_conflict_and_a_synthetic_absence_differ` (the `base` dict) and `test_a_point_from_the_second_protocol_is_labelled_not_source_unknown` (the `extra` record): add the four keywords with a distinct non-empty `run_id` per record.

**No assertion is added, removed or loosened at any of these six sites.** The default is non-empty on purpose: an empty `run_id` means "identity unreadable" and is refused (Task 3), so a fixture must never look unreadable by accident.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_evidence.py`
Expected: FAIL — `AttributeError: 'EvidenceRecord' object has no attribute 'run_id'` (or a `TypeError` for the missing keyword arguments).

- [ ] **Step 3: Implement the record fields and the derived stamp**

Add the four fields to `EvidenceRecord` in the stated position, with **no defaults**: every construction site must state the identity, so a loader that forgets one fails loudly instead of writing an anonymous record. Then add `_derived_identity` and merge it into the four existing identity dicts — `_identity` (Standard-100, used by both the quality and the in-run speed paths), `_llama_bench_speeds`, `_batch_identity`, and the inline dict in `load_clean_baseline` — by spreading its result (`**_derived_identity(protocol_version, source_path, source_mtime)`) beside `comparable_group`. Each site passes its own recorded `protocol_version`: `_protocol_version(run)` for Standard-100, `_LLAMA_BENCH_GROUP` for the quick screen, `_APP_BATCH_VERSION` for the app batch, `clean.protocol_version` for the clean baseline. `derived_run_id` takes each site's own `protocol_version`: `_protocol_version(run)` for Standard-100, `_LLAMA_BENCH_GROUP` for the quick screen, `_APP_BATCH_VERSION` for the app batch, `clean.protocol_version` for the clean baseline.

`load_clean_baseline` must keep ingesting **only** the frozen-threads run and must not ingest `repeat-*`. Design §8.4 records that deferral explicitly and the existing `test_dashboard_clean_baseline.py` pins it; this task does not change it.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_evidence.py` then the other four fixture-owning files:
`python3 scripts/tests/test_dashboard_score.py`, `python3 scripts/tests/test_dashboard_audit.py`, `python3 scripts/tests/test_dashboard_render.py`, `python3 scripts/tests/test_dashboard_render_methodology.py`, `python3 scripts/tests/test_dashboard_clean_baseline.py`.
Expected: all six `OK`, `test_dashboard_evidence.py` at 50 tests and every other file at or above its baseline count.

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/evidence.py scripts/tests/test_dashboard_evidence.py \
        scripts/tests/test_dashboard_score.py scripts/tests/test_dashboard_audit.py \
        scripts/tests/test_dashboard_render.py scripts/tests/test_dashboard_render_methodology.py \
        scripts/tests/test_dashboard_clean_baseline.py
git commit -m "feat(dashboard): carry run identity and its provenance on every record"
```

---

### Task 3: The refusing selector

**Files:**
- Modify: `scripts/dashboard/score.py`
- Test: `scripts/tests/test_dashboard_score.py` (append `RunSelectionTests`, `RepeatToleranceTests`, `AmbiguousIdentityFitReasonTests`)

**Interfaces:**
- Consumes: `EvidenceRecord.run_id`, `.run_id_source`, `.primary_run_id`, `.tolerance` (Task 2); `identity.RUN_ID_UNREADABLE` (Task 1).
- Produces:
  - `@dataclass(frozen=True) class WithheldRun` with `run_id: str`, `value: float | None`, `differs: bool`, `reason: str`
  - `@dataclass(frozen=True) class RunSelection` with `record: EvidenceRecord | None`, `withheld: tuple[WithheldRun, ...]`, `group_conflict: bool`, `identity_problem: str`
  - `select_run(records: list[EvidenceRecord]) -> RunSelection`
  - `_sole_record(records: list[EvidenceRecord]) -> EvidenceRecord | None` — **signature and behaviour unchanged**, now `select_run(records).record`
  - `IDENTITY_NO_PRIMARY`, `IDENTITY_TWO_PRIMARIES`, `IDENTITY_DUPLICATE_RUN`, `IDENTITY_UNREADABLE`, `IDENTITY_PRIMARY_ABSENT` (module constants, exact strings below)
  - `WITHHELD_REASON_REPEAT = "repeat run of the same comparable_group; the recorded primary is reported instead"`
  - `ModelScore` gains one field, `withheld_with_reason: dict[tuple[str, str], tuple[WithheldRun, ...]]`, inserted after `categories` and before `is_partial`; keyed by `(axis, metric)`, and carrying only groups that actually have withheld runs. `ModelScore` is constructed in exactly one place (`_score_model`) and is never serialized by field iteration, so this changes no output byte.
  - `_withheld_reason(records: list[EvidenceRecord], axis: str, metric: str) -> str` replacing `_withheld`; `_FIT_REASON_AMBIGUOUS_IDENTITY` added beside `_FIT_REASON_WITHHELD`; `_fit_verdict(peak, swap_in, available, withheld_reason: str = "")`.
  - `_differs(primary: EvidenceRecord, other: EvidenceRecord) -> bool`

Constant strings, exact: `IDENTITY_NO_PRIMARY = "no recorded primary_run_id for the group"` · `IDENTITY_TWO_PRIMARIES = "more than one record claims the recorded primary_run_id"` · `IDENTITY_DUPLICATE_RUN = "two records carry the same run_id"` · `IDENTITY_UNREADABLE = "a record in the group has no readable run identity"` · `IDENTITY_PRIMARY_ABSENT = "the recorded primary_run_id is not among the group's records"` · `_FIT_REASON_AMBIGUOUS_IDENTITY = "this model's metric is reported by more than one run in one comparable_group and no recorded primary selects one, so spec 8.2 selects none and no fit verdict can be based on it; the audit reports the ambiguity"`.

- [ ] **Step 1: Write the failing test**

```python
class RunSelectionTests(unittest.TestCase):
    def test_one_record_resolves_unchanged(self):
        # case 1: select_run([r]).record is r, withheld == (), no problem

    def test_a_single_record_with_no_readable_identity_is_refused(self):
        # run_id_source == RUN_ID_UNREADABLE -> record is None,
        # identity_problem == score.IDENTITY_UNREADABLE  (never picked because there is one)

    def test_two_comparable_groups_are_still_refused_by_the_existing_rule(self):
        # spec 6.1: group_conflict is True, identity_problem == "" (audit owns this cause),
        # _sole_record returns None

    def test_two_runs_with_one_recorded_primary_select_the_primary(self):
        # case 2: records [a(run aa, primary aa), b(run bb, primary aa)] -> a

    def test_the_non_primary_repeats_are_retained_as_withheld_with_reason(self):
        # selection.withheld == (WithheldRun(run_id="bb", ...),)
        # its reason == score.WITHHELD_REASON_REPEAT

    def test_two_runs_with_no_recorded_primary_are_refused(self):
        # case 3: record is None, identity_problem == IDENTITY_NO_PRIMARY

    def test_two_records_claiming_the_primary_are_refused(self):
        # both records have run_id == primary == "aa" -> IDENTITY_DUPLICATE_RUN

    def test_two_records_with_one_run_id_are_refused(self):
        # distinct run_ids, both equal to the recorded primary -> case 3

    def test_records_disagreeing_about_the_primary_are_refused(self):
        # one says primary aa, the other says primary bb -> IDENTITY_TWO_PRIMARIES

    def test_a_recorded_primary_absent_from_the_group_is_refused(self):
        # primary_run_id "cc" naming no record in the group -> IDENTITY_PRIMARY_ABSENT,
        # identity_problem non-empty, record is None

    def test_an_unordered_duplicate_is_never_resolved_by_sort_order(self):
        # two same-group records, equal source_path/source_mtime (so the caller's sort cannot
        # order them), different run_ids, no recorded primary.
        # assert select_run([a, b]).record is None and select_run([b, a]).record is None
        # and the two identity_problem strings are equal -- the result is the group's, not
        # the input's

    def test_an_ambiguous_group_refuses_in_every_input_order(self):
        # permute three ambiguous records; every permutation gives record None and the same
        # refused reason

    def test_a_legacy_derived_id_never_disambiguates_two_runs(self):
        # one derived record + one recorded record in one group, no primary -> refused

    def test_the_withheld_list_is_ordered_by_run_id(self):
        # three runs, primary recorded -> withheld run_ids ascending

    def test_the_real_store_selection_matches_the_pre_fix_rule_for_every_group(self):
        # for every (model_key, axis, metric) in the real store:
        #   >1 comparable_group -> None
        #   exactly one record   -> that record
        #   otherwise            -> None
        # i.e. legacy_selection(group) == score._sole_record(group)

    def test_no_group_in_the_real_store_is_ambiguous(self):
        # every group with one comparable_group has identity_problem == ""

    def test_an_ambiguous_metric_gets_the_ambiguous_fit_reason(self):
        # a refused peak_rss_gib group -> fit_verdict "not measured" and
        # fit_reason == score._FIT_REASON_AMBIGUOUS_IDENTITY

    def test_a_multi_group_metric_keeps_the_withheld_fit_reason(self):
        # R49 preserved: fit_reason == score._FIT_REASON_WITHHELD, and the two reasons differ


class RepeatToleranceTests(unittest.TestCase):
    def test_a_repeat_differing_within_the_recorded_tolerance_is_not_flagged(self):
        # primary 70.0, repeat 71.0, tolerance 1.5 -> withheld[0].differs is False

    def test_a_repeat_differing_beyond_the_recorded_tolerance_is_flagged(self):
        # primary 70.0, repeat 73.0, tolerance 1.5 -> differs is True

    def test_a_metric_with_no_recorded_tolerance_is_compared_exactly(self):
        # tolerance None, values 70.0 and 70.01 -> differs is True; 70.0 and 70.0 -> False

    def test_a_repeat_with_a_missing_value_is_not_marked_as_disagreeing(self):
        # either value None -> differs is False, and WithheldRun.value is the None one

    def test_the_withheld_run_carries_the_other_runs_value(self):
        # WithheldRun.value == the non-primary record's value, never the primary's

    def test_withheld_with_reason_is_empty_for_an_unrepeated_metric(self):
        # one record -> withheld_with_reason == {}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_score.py`
Expected: FAIL — `AttributeError: module 'dashboard.score' has no attribute 'select_run'`

- [ ] **Step 3: Implement the selector**

`select_run` decides in this order, and the order is the whole design:

```
if not records:                                -> RunSelection(None, (), False, "")
if len({r.comparable_group for r in records}) > 1:
                                               -> RunSelection(None, (), True, "")
if len(records) == 1:
    r = records[0]
    if r.run_id_source == RUN_ID_UNREADABLE or not r.run_id:
                                               -> RunSelection(None, (), False, IDENTITY_UNREADABLE)
                                               -> RunSelection(r, (), False, "")
if any(r.run_id_source == RUN_ID_UNREADABLE or not r.run_id for r in records):
                                               -> RunSelection(None, (), False, IDENTITY_UNREADABLE)
by_run = {}                                    # run_id -> [records], built in sorted order
if any(len(group) > 1 for group in by_run.values()):
                                               -> RunSelection(None, (), False, IDENTITY_DUPLICATE_RUN)
primaries = {r.primary_run_id for r in records}   # size only; never iterated for a choice
if primaries == {None}:                        -> RunSelection(None, (), False, IDENTITY_NO_PRIMARY)
if len(primaries) != 1:                        -> RunSelection(None, (), False, IDENTITY_TWO_PRIMARIES)
primary_run = next(iter(primaries))            # the one value the whole group agrees on
matched = [r for r in records if r.run_id == primary_run]
if not matched:                                -> RunSelection(None, (), False, IDENTITY_PRIMARY_ABSENT)
if len(matched) > 1:                           -> RunSelection(None, (), False, IDENTITY_DUPLICATE_RUN)
# resolved: the primary is the record; everything else is withheld, ordered by run_id
withheld = tuple(WithheldRun(m.run_id, m.value,
                             differs=_differs(matched[0], m),
                             reason=WITHHELD_REASON_REPEAT)
                 for m in sorted(records, key=lambda r: r.run_id) if m.run_id != primary_run)
-> RunSelection(matched[0], withheld, False, "")
```

`_differs(primary, other)`: `False` when either `value` is `None`; otherwise `abs(primary.value - other.value) > (other.tolerance if other.tolerance is not None else 0.0)`. A missing tolerance is compared exactly and the marker says so — never silenced as if the runs agreed.

`_categories` and `_metric_record` keep calling `_sole_record`; `_score_model` additionally builds `withheld_with_reason` by running `select_run` over each `(axis, metric)` group it holds and keeping the non-empty `withheld` tuples, keyed `(axis, metric)`. Do not iterate a set or a dict's insertion order to build it: group records into a plain `dict` in sorted key order.

`_withheld` becomes `_withheld_reason(records, axis, metric) -> str`, returning `_FIT_REASON_WITHHELD` when `select_run(group).group_conflict`, `_FIT_REASON_AMBIGUOUS_IDENTITY` when `select_run(group).identity_problem`, else `""`; `_fit_verdict` takes that string and uses it in place of the boolean. On the real tree the nine multi-group metrics keep the R49 sentence byte-for-byte and no metric gets the new one, so the page does not move.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_score.py`
Expected: `OK`, 61 baseline tests intact plus the new classes (indicative 85).

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/score.py scripts/tests/test_dashboard_score.py
git commit -m "feat(dashboard): refuse to select between runs without a recorded primary"
```

---

### Task 4: The auditor reports ambiguity and renaming

**Files:**
- Modify: `scripts/dashboard/audit.py`
- Test: `scripts/tests/test_dashboard_audit.py` (append `RunIdentityAuditTests`, `RealArtifactRunIdentityTests`)

**Interfaces:**
- Consumes: `score.select_run`, `score.RunSelection` (Task 3); `identity.RunIdentity` (Task 1).
- Produces:
  - `AMBIGUOUS_RUN_IDENTITY = "ambiguous_run_identity"` and `RUN_DIRECTORY_RENAMED = "run_directory_renamed"` (module constants, registered in the same place as the existing kind constants).
  - `find_audit_findings(records: list[EvidenceRecord], scores: list[ModelScore], run_identities: tuple[RunIdentity, ...] = ()) -> list[AuditFinding]` — the third parameter is optional exactly as `score.score_models`'s `truncation` is, so every existing caller keeps working.
  - `_ambiguous_run_identity(records: list[EvidenceRecord]) -> list[AuditFinding]`
  - `_renamed_run_directories(run_identities: tuple[RunIdentity, ...]) -> list[AuditFinding]`

Findings must not be a second implementation of the selection rule: `_ambiguous_run_identity` calls `score.select_run` and reports what it refuses (design §4's "two implementations of the same measurement" anti-goal).

- [ ] **Step 1: Write the failing test**

```python
class RunIdentityAuditTests(unittest.TestCase):
    def _findings(self, records, run_identities=()):
        return audit.find_audit_findings(records, score.score_models(records), run_identities)

    def test_two_runs_with_no_recorded_primary_produce_an_ambiguous_run_identity_finding(self):
        # kind == audit.AMBIGUOUS_RUN_IDENTITY, severity "high"

    def test_the_finding_names_the_metric_the_run_ids_and_the_reason(self):
        # detail contains "quality/gsm8k", both run ids and score.IDENTITY_NO_PRIMARY

    def test_two_records_claiming_the_primary_produce_the_same_finding(self):
        # IDENTITY_DUPLICATE_RUN is named

    def test_an_unordered_duplicate_produces_an_ambiguous_run_identity_finding(self):
        # the same group in the reverse order yields the same finding set

    def test_an_unreadable_run_identity_produces_a_finding(self):
        # run_id_source unreadable -> IDENTITY_UNREADABLE is named

    def test_a_group_with_a_recorded_primary_produces_no_finding(self):
        # case 2 resolves -> no ambiguous finding (a repeat is not a defect)

    def test_a_multi_comparable_group_metric_does_not_get_the_identity_finding(self):
        # spec 6.1's refusal keeps its own kind; exactly one finding per cause

    def test_two_ambiguous_metrics_produce_two_findings_ordered_by_metric(self):
        # deterministic ordering, one finding per (model, axis, metric)

    def test_a_renamed_run_directory_is_reported(self):
        # RunIdentity(protocol_dir="capability-suite-20261016", directory="old-name",
        #             run_id="aaa-bbb-00", ...) -> kind RUN_DIRECTORY_RENAMED, severity
        # "medium", model_key == the protocol_dir, detail names the directory and the id

    def test_a_matching_run_directory_is_not_reported(self):
        # renamed False -> no finding

    def test_an_unreadable_run_manifest_is_reported(self):
        # a RunIdentity with an error is reported even though renamed is False

    def test_pass_no_run_identities_and_the_finding_set_is_unchanged(self):
        # the default argument adds nothing


class RealArtifactRunIdentityTests(unittest.TestCase):
    def test_no_ambiguous_run_identity_in_the_real_store(self):
        # the 213 single-record groups resolve; the 9 two-group metrics are spec 6.1's

    def test_no_renamed_run_directory_on_the_current_tree(self):
        # identity.load_run_identities(_ROOT) == () -- no results/*/runs/ exists yet

    def test_the_real_store_still_produces_the_hand_checked_finding_count(self):
        # len(findings) == 16 (test_build_dashboard.FINDINGS): the new checks are inert
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_audit.py`
Expected: FAIL — `AttributeError: module 'dashboard.audit' has no attribute 'AMBIGUOUS_RUN_IDENTITY'`

- [ ] **Step 3: Implement the two checks**

`_ambiguous_run_identity` groups records by `(model_key, axis, metric)` in `_record_order` (the existing sort), calls `score.select_run` on each group, and emits one severity-`high` finding per group whose `identity_problem` is non-empty. The detail names `"{axis}/{metric}"`, every run_id in the group (sorted, deduplicated), the `identity_problem`, and that spec §8.2 selects none and the metric is shown as missing. A group refused for `group_conflict` emits nothing here — `_comparable_group_conflicts` already owns that cause and two findings for one gap would be worse than one.

`_renamed_run_directories` emits one severity-`medium` finding per `RunIdentity` with `renamed` or with an `error`, `model_key = identity.protocol_dir` (there is no model in a directory name), the detail naming `directory`, the recorded `run_id` (or that it could not be read), the manifest path and that the recorded id — never the directory name — identifies the run. `medium`, not `high`: nothing rendered is wrong (the id inside the file wins), but the on-disk layout is lying and the report says so. `renamed` and `error` are mutually exclusive on one identity, and both appear in the returned list.

Add both to `find_audit_findings`'s `findings = (...)` expression, before `_cleared_candidates` so a cleared-candidate scan is unchanged.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_audit.py`
Expected: `OK`, 47 baseline tests intact plus the new classes (indicative 62).

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/audit.py scripts/tests/test_dashboard_audit.py
git commit -m "feat(dashboard): report ambiguous run identity and renamed run directories"
```

---

### Task 5: Repeats, represented — the withheld data and the marker

**Files:**
- Modify: `scripts/dashboard/render_common.py`
- Modify: `scripts/dashboard/render.py`
- Test: `scripts/tests/test_dashboard_render.py` (append `RepeatMarkerTests`, `RepeatMarkerByteInertnessTests`)

**Interfaces:**
- Consumes: `score.ModelScore.withheld_with_reason: dict[tuple[str, str], tuple[score.WithheldRun, ...]]` (Task 3).
- Produces:
  - `render_common.REPEAT_MARKER = "\u2020"`, `render_common.REPEAT_MARKER_TEXT = "repeat differs"` — **constants only; no CSS rule and no JS change.**
  - `render._repeat_marker(item: score.ModelScore, axis: str, metrics: tuple[str, ...]) -> str` — returns `""` unless some metric of `axis` in `metrics` has a `WithheldRun` with `differs` true.
  - `render._repeat_marker` is called from `_cell_html(item, name)` as `_repeat_marker(item, "quality", (name,))`, from `_knowledge_html(item)` as `_repeat_marker(item, "quality", KNOWLEDGE_CATEGORIES)`, and from `_resource_row(item)` on the Peak RSS cell as `_repeat_marker(item, "resource", ("peak_rss_gib",))`.
  - `render._records_by_metric(records, metric)` is repointed at `score.select_run` so the reliability view cannot show a value the scorer refused (R43's mirror, kept a mirror).

The marker is `<span class="n" title="...">† repeat differs</span>` — an existing class, so no CSS rule is added and the page's bytes are untouched. The title names the differing run ids, the primary, and the tolerance basis (`"no tolerance recorded; compared exactly"` when `tolerance` is `None`), because a marker with no explanation is the §4 anti-goal.

- [ ] **Step 1: Write the failing test**

Add `render_common` to `test_dashboard_render.py`'s import line (`from dashboard import audit, evidence, render, render_common, score`) so the file can name the two constants.

```python
class RepeatMarkerTests(unittest.TestCase):
    def _page(self, records):
        scores = score.score_models(records)
        return render.render_html(scores, score.tie_groups(scores),
                                  audit.find_audit_findings(records, scores), _GENERATED_AT,
                                  records)

    def test_identical_repeats_render_no_marker(self):
        # two runs, same gsm8k value, recorded primary -> REPEAT_MARKER_TEXT not in the page

    def test_a_repeat_beyond_tolerance_marks_the_metric_cell(self):
        # gsm8k 70.0 vs 73.0 with tolerance 0 -> the marker is in the gsm8k cell and the
        # primary's value is the one shown

    def test_the_marker_names_the_differing_run_id_and_the_primary(self):
        # the title contains the repeat's run_id and the primary's run_id

    def test_the_marker_states_that_an_unrecorded_tolerance_was_compared_exactly(self):
        # tolerance None -> "compared exactly" appears in the title

    def test_a_repeat_within_tolerance_renders_no_marker(self):
        # tolerance 5.0, values 70.0 and 73.0 -> no marker

    def test_a_repeat_on_a_knowledge_component_marks_the_knowledge_cell(self):
        # an arc_challenge repeat marks the knowledge column

    def test_a_repeat_on_peak_rss_marks_the_resource_cell(self):
        # the resource table's Peak RSS cell carries the marker

    def test_a_refused_metric_renders_the_em_dash_and_no_marker(self):
        # an ambiguous group -> em dash for the value and no repeat marker (nothing resolved,
        # so there is no primary to report)

    def test_a_synthetic_two_run_group_selects_the_primary_and_flags_the_disagreement(self):
        # design §14 criterion 8: two records in one group, two run_ids, one recorded primary
        # -> len(records) == 2 (both ingested, neither dropped), the scored gsm8k value is the
        # primary's, and the page carries REPEAT_MARKER_TEXT


class RepeatMarkerByteInertnessTests(unittest.TestCase):
    def test_a_single_record_per_group_renders_the_marker_never(self):
        # the whole real store's projection: one record per group -> REPEAT_MARKER_TEXT and
        # REPEAT_MARKER are absent from the rendered page

    def test_the_csv_and_json_carry_no_repeat_column(self):
        # write_outputs on a repeat-bearing store -> the header line is unchanged and no field
        # name mentions run_id, withheld or repeat

    def test_the_resource_and_reliability_views_agree_with_the_scorer(self):
        # _records_by_metric skips a group score.select_run refuses, and keeps a group it
        # resolves -- R43's mirror, pinned
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_render.py`
Expected: FAIL — `AttributeError: module 'dashboard.render' has no attribute '_repeat_marker'`

- [ ] **Step 3: Implement the marker**

`_repeat_marker(item, axis, metrics)` collects `(run_id, tolerance_basis)` for every metric in `metrics` that has a differing withheld run, in `metrics` order then `run_id` order. Empty collection → `""`. Otherwise one span, escaped through the module's existing `_esc`, with the class `n` (already styled) and a title that names the primary, each differing run id and its value, and the tolerance basis. Do not add a badge class, do not touch `CSS` or `JS`: adding a rule to the `<style>` block would change the page's bytes and fail Task 6's gate.

`_records_by_metric` must call `score.select_run(...)` and keep `selection.record` — the same rule, one implementation. Its current docstring already claims it mirrors `_sole_record`; after this task that claim is true of the code and not only of the comment.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_render.py`
Expected: `OK`, 100 baseline tests intact plus the new classes (indicative 112).

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/render_common.py scripts/dashboard/render.py \
        scripts/tests/test_dashboard_render.py
git commit -m "feat(dashboard): show the primary run and mark a differing repeat"
```

---

### Task 6: Build wiring and the inertness gate

**Files:**
- Modify: `scripts/build_dashboard.py`
- Test: `scripts/tests/test_build_dashboard.py` (append `RunIdentityBuildTests`)

**Interfaces:**
- Consumes: `identity.load_run_identities` (Task 1); `audit.find_audit_findings(records, scores, run_identities)` (Task 4).
- Produces: `main(argv: list[str] | None = None) -> int` unchanged in signature; one new stdout summary line; `build_dashboard.run_identities(root: Path) -> tuple[identity.RunIdentity, ...]` as the single call site so the CLI and the tests read the same value.

- [ ] **Step 1: Write the failing test**

```python
class RunIdentityBuildTests(unittest.TestCase):
    def test_the_summary_reports_the_run_identities_it_read(self):
        # stdout carries "Run identities: N" and the count equals
        # len(build_dashboard.run_identities(ROOT)) -- 0 on the current tree, and the line is
        # present so the count is never invisible

    def test_the_build_passes_the_run_identities_to_the_auditor(self):
        # a --root whose results/ carries a synthetic runs/<dir>/manifest.json with a
        # disagreeing run_id makes "Audit findings" exceed the same tree without it

    def test_the_identity_change_is_inert_on_the_current_tree(self):
        # build_dashboard's records, re-projected so every record's primary_run_id is None,
        # tolerance is None and run_id is one constant, render to byte-identical
        # index.html/scores.csv/scores.json/audit.md: the identity fields cannot move an
        # output while every group holds one record

    def test_the_real_store_finding_count_is_unchanged(self):
        # "Audit findings: 16" still appears (FINDINGS), so the new kinds are inert here
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_build_dashboard.py`
Expected: FAIL — `AttributeError: module 'build_dashboard' has no attribute 'run_identities'`

- [ ] **Step 3: Implement the wiring**

Add `run_identities(root)` (thin: `identity.load_run_identities(root)`), call it once in `main`, pass the tuple to `audit.find_audit_findings`, and print one line next to the existing counts:

```
print(f"Run identities: {len(identities)} (+ {renamed} renamed)")
```

The line is additive and every existing stdout assertion is an `assertIn`, so no existing test weakens. The build still writes only `results/dashboard/`, still reads every artifact, and still derives `generated_at` from the newest cited artifact mtime.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_build_dashboard.py`
Expected: `OK`, 14 baseline tests intact plus the new class (indicative 18).

- [ ] **Step 5: Run the whole suite and report the count**

```bash
for f in scripts/tests/test_dashboard_*.py scripts/tests/test_build_dashboard.py; do
  python3 "$f" | tail -3
done
PYTHONPATH=/home/conan/laptop-model-bench python3 scripts/tests/test_standard100.py | tail -3
python3 scripts/tests/test_external_benchmark_runner.py | tail -3
python3 scripts/tests/test_local_app_batch.py | tail -3
python3 scripts/tests/test_loop_detection.py | tail -3
```

Expected: every file `OK`; **439 baseline tests still present and passing**, plus the new ones, and **no test deleted, skipped or loosened**. Report the real total (indicative 524) and the per-file counts in the task report.

- [ ] **Step 6: Prove the shipped output is byte-identical**

On the pre-change tree, before this plan's first commit, capture the baseline:

```bash
python3 scripts/build_dashboard.py --output /tmp/opencode/m2a-before
sha256sum /tmp/opencode/m2a-before/*
```

That has already been done and the four hashes are recorded in **Global Constraints**. They stay valid as long as no file under `results/` changes. If `results/` has changed, or Task 1 has already begun, re-capture without reverting the plan by temporarily setting the scripts aside — `git stash push --include-untracked scripts/` fails loudly rather than silently if it cannot, so it is safe to try first; then build, then `git stash pop`. Do not use a git worktree: `results/` is untracked, so a fresh worktree has no inputs at all (M1's ruling R1).

Then, on the finished tree, with **no file under `results/` touched**:

```bash
python3 scripts/build_dashboard.py --output /tmp/opencode/m2a-after
for name in index.html scores.csv scores.json audit.md; do
  cmp /tmp/opencode/m2a-before/$name /tmp/opencode/m2a-after/$name && echo "$name identical"
done
sha256sum /tmp/opencode/m2a-after/*
python3 scripts/build_dashboard.py --output /tmp/opencode/m2a-again
for name in index.html scores.csv scores.json audit.md; do
  cmp /tmp/opencode/m2a-after/$name /tmp/opencode/m2a-again/$name || echo "$name MOVED"
done
```

Expected: all four `identical` against the captured baseline (`index.html` `f6494ff4…`, `scores.csv` `f22b9d4d…`, `scores.json` `40f28db9…`, `audit.md` `47c85e51…`), and no `MOVED` between two runs of the finished tree. If a hash differs, the change is not inert and the task is not complete: find which of the four moved and which task moved it (`audit.md` → Task 4, `index.html` → Task 5, `scores.csv`/`scores.json` → Task 3 or 2).

- [ ] **Step 7: Commit**

```bash
git add scripts/build_dashboard.py scripts/tests/test_build_dashboard.py
git commit -m "feat(dashboard): wire run identities into the build and prove the output inert"
```

---

## Self-Review

**Spec coverage.** §8.1 three levels → Task 2 (`comparable_group` unchanged, `run_id` + `run_id_source` on every record) and Task 1 (`primary_run_id` read from the protocol manifest, resolved ambiguity 1). §8.1 `comparable_group = f"{protocol}:{suite_digest[:12]}"` → **not owned here**: the group is already the selector's key and Task 3 preserves spec §6.1's rule; the digest itself is §6/§9.2's, and the capability suite's `comparable_group` is computed where the suite digest is (`§9`). §8.1 minting → Task 1 `mint_run_id`. §8.1 derived id and "the page says which it is" → Task 2 (recorded `run_id_source`) and the marker/provenance text; the *page's* derived-vs-recorded label is §12.2's provenance row, owned by the redesign. §8.1 `runs/<run_id>/` layout + globbing + reading `run_id` from inside + rename detector → Task 1, reported by Task 4. §8.2 case 1 / case 2 / case 3, `withheld_with_reason`, `ambiguous_run_identity` → Task 3 and Task 4. §8.2's invariant "an un-ordered duplicate is never resolved by sort order" → Task 3 `test_an_unordered_duplicate_is_never_resolved_by_sort_order` and `test_an_ambiguous_group_refuses_in_every_input_order`. §8.3 nothing changes → Task 6 Steps 1 and 6. §8.4 repeats stay in the store → Task 3 (a group with two records resolves to one *and keeps both*; nothing drops records) and Task 5 `test_a_synthetic_two_run_group_selects_the_primary_and_flags_the_disagreement`. §8.4 marker + recorded tolerance → Task 5. §8.4 the legacy repeat is **not** migrated → Task 2 Step 3 (explicitly no change to `load_clean_baseline`) and Task 3 `test_the_real_store_selection_matches_the_pre_fix_rule_for_every_group`.

**Deliberately not owned here, with the reason.** (a) Design §14 criterion 4's *page-visible* `run_id` and derived flag: §8.3 requires the shipped bytes not to move, and §12.2 assigns the provenance row's run-id to the redesign; putting it on the page now would contradict criterion 5. (b) The new protocol's records being *produced* from `runs/<run_id>/` artifacts: that loader reads `items.jsonl`/`resource.json` and aggregates per §10, so it is §9/§10's task; §8 supplies the identity stamp (`RUN_ID_RECORDED`, `primary_run_id`, `tolerance`) and the rule it must use. (c) §11.3's `does not reproduce` fit verdict: §11's task consumes `withheld_with_reason`, and Task 3 only prevents the false reason (the new `_FIT_REASON_AMBIGUOUS_IDENTITY`) that an ambiguous group would otherwise borrow from R49's fix.

**Step scan.** Six tasks, each with a failing test, a failing run, an implementation, a passing run and a commit. Tasks 1, 3, 4 and 5 carry the algorithm prose the signature cannot determine (`mint_run_id`'s sequence rule, the selector's case order, `_differs`, the marker's title basis); Tasks 2 and 6 are mechanical wiring with one invariant each. No task transcribes a body its signature already determines.

**Type consistency.** `EvidenceRecord`'s four new fields are defined once, in Task 2, and used unchanged by Tasks 3, 4 and 5. `identity.RunIdentity` is defined in Task 1 and consumed by Task 4's `run_identities` parameter and Task 6's wiring. `score.RunSelection`/`WithheldRun` are defined in Task 3 and consumed by Tasks 4 and 5. `score.select_run` is the single implementation of the rule, called by `_sole_record` (Task 3), `_ambiguous_run_identity` (Task 4) and `_records_by_metric` (Task 5) — three call sites, one rule. `find_audit_findings` gains a defaulted third parameter in Task 4, so Task 6 is additive.

**Review Focus coverage.** #1 renamed directory → Task 1 `test_a_directory_name_disagreeing_with_the_inner_run_id_is_marked_renamed` + Task 4 `test_a_renamed_run_directory_is_reported`. #2 two primaries → Task 3 `test_two_records_claiming_the_primary_are_refused` + Task 4 `test_an_unordered_duplicate_produces_an_ambiguous_run_identity_finding`. #3 unreadable manifest → Task 1 `test_an_unreadable_run_manifest_is_recorded_with_an_error_not_skipped` + Task 3 `test_a_single_record_with_no_readable_identity_is_refused` + Task 4 `test_an_unreadable_run_identity_produces_a_finding`. #4 legacy derived id → Task 2 `test_a_legacy_record_is_marked_derived_not_recorded` + Task 3 `test_a_legacy_derived_id_never_disambiguates_two_runs`. #5 identical-but-for-identity group → Task 3 `test_an_unordered_duplicate_is_never_resolved_by_sort_order` + Task 5 `test_identical_repeats_render_no_marker`.

**Proportion.** Six tasks against the four sub-sections of §8: one new module, one record change, one selector, two audit checks, one marker and one wiring step — roughly 350 lines of production code and 85 new tests. Code blocks are signatures, test names and assertions; the four algorithms that a signature cannot determine are stated as rules, not as bodies.
