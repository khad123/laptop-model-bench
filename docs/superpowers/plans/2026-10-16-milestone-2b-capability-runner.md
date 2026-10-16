# Milestone 2b — Capability Suite Runner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Freeze IFEval + MMLU-Pro + BFCL into a digest-pinned local item set, and build the resumable, contention-aware capability-suite runner that records per-item responses, prompt/completion tokens, rates and per-model `/proc` telemetry — so the §9.9 pilot measures the real cost and fixes the sample sizes before the 20–24 hour sweep.

**Architecture:** A new `scripts/capability_suite/` package is the sibling of `scripts/standard100/`, importing its rules rather than copying them: the same JSONL checkpoint discipline, the same resume-key comparison, the same atomic write and provenance merge, the same model-selection and server-command builders. `scripts/fetch_capability_suite_data.py` is the **only** module in the tree that opens a socket to the outside world, and only with `--download` plus an interactive `y`. `scripts/capability_suite/runner.py` writes run identity in the scheme `scripts/dashboard/identity.py` already defines (`§8.1`: a minted-`run_id` under `results/<protocol_version>/runs/<run_id>/` with two manifests, never a second scheme), and `scripts/capability_suite/scoring.py` exposes the seam the §10 scoring plan plugs into so this plan never half-implements a scorer.

**Tech Stack:** Python 3.10+ standard library only (no third-party packages; `urllib.request` for the gated fetch, `unittest` for tests). Machine runs Python 3.14.7.

**Spec:** `docs/superpowers/specs/2026-10-16-milestone-2-design.md` **§9.1–§9.9** (the runner and the dataset fetch), plus §6's suite definitions and exclusions, §7's cost model, §4's anti-goals, and §19's **resequencing** — which is why this plan comes before §8 tasks 2–6, §10 and §12. §10 (scoring depth) is deliberately **out of scope** here; §9.9, §14 criteria 10–13, 15 (first two clauses), 18, 19 and 20 are this plan's acceptance criteria. `docs/superpowers/specs/2026-10-15-consolidated-dashboard-design.md` (§4, §5, §6, §12) still binds. The ledger rulings R43, R48, R49, R50 and R52 in `.superpowers/sdd/2026-10-15-consolidated-dashboard/progress.md` bind every task.

## Revision 2026-10-16 (post-Task-1) — TWO CHANGES, both binding

**1. Task 2 is UNBLOCKED but its manifest shape must change.** Task 1 made `models` and
`task_counts` **required** fields on the frozen manifest, and `validate_manifest` refuses a manifest
without them. Task 2's plan text (around line 536) records **neither**, so its output would be
refused by Task 1's own loader. **Task 2 must write both.** `models` is the sorted frozen model-set
list (see change 2); `task_counts` is the per-suite drawn count, which Task 1 exposes as
`per_stratum_counts` / `select_items_with_counts`.

**2. All 18 models, and the model set is part of `suite_digest`** (design §20, owner decision
2026-10-16). `model_exclusions.py` is cleared of its five outdated exclusions during the runner's
discovery work (a later task, not Task 1). `suite_digest` carries the model set as a seventh
component so a 13-model run and an 18-model run are provably different protocols. Task 1 already
implements this; the runner must freeze the actual set it will measure.

**3. MMLU-Pro scoring moves INTO this plan** (owner decision 2026-10-16). The pilot currently
yields cost data but no capability number, because the scoring boundary was drawn at acquisition.
MMLU-Pro scoring is simple enough to be safe — extract the answer letter, compare to `answer_index`,
apply the existing `chance_corrected_score(correct, n, 10)` — so **Task 5 grows to implement it**.
IFEval's 25 checkers and BFCL's normalised value matching stay OUT of this plan, in the later
scoring plan: a partially-correct version of either is wrong in both directions while looking
measured, which is worse than absent.

Consequence for Task 8: the pilot now reports **one real capability number** (MMLU-Pro) alongside
its cost measurements. That is the point of the change.

**4. Two brief defects Task 1's implementer found and correctly worked around — fix them in any
brief regenerated from this plan:**
- `resolution_pp` at n=120 is `1.96*sqrt(0.25/120)*100 = 8.946` → **8.9**, not the table's 9.0.
- Two counts in the plan's test text are arithmetically wrong: 4 distinct ids, not 3; and
  `equal_allocation(..., 19)` is exact — the divisibility refusal belongs in `allocate`, not in
  `equal_allocation`.
The implementer tested the **correct** behaviour and implemented the formula rather than the table.
Do not "fix" the code to match the table.

## Global Constraints

- Python 3.10+. **Standard library only.** No third-party imports, ever, anywhere in `scripts/`.
- **The runner path touches no network.** The fetch script is the single exception and is explicitly gated. A test must assert the runner's module graph cannot reach a socket.
- Tests use `unittest`, never pytest — **pytest is not installed**. Run as `python3 scripts/tests/test_<name>.py`.
- The runner **writes** only under `results/<protocol_version>/` and `tasks/capability-suite-v1/`. It never modifies an existing artifact outside its own run directory.
- Output must be **deterministic** given the same inputs: no wall-clock in scored content, no set/dict iteration order leaking into artifacts.
- Missing data is never coerced to zero; a missing measurement is absent, not `0`.
- A failed or aborted model **remains visible** in the artifact and is never silently dropped.
- Reuse existing code by import rather than reimplementing: the `/proc` parsers, `check_contention`, the server-command builder, `OutputLoopDetector`.
- Machine runs **Python 3.14.7**; code must stay **3.10-compatible** syntax. `results/` and `bench-tools/` are gitignored.

Three more constraints bind every task, and they are what keep this subsystem from becoming a second implementation of Standard-100:

- **One implementation of every shared rule.** `parse_meminfo`, `parse_vmstat`, `parse_vmhwm`, `page_size`, `check_contention`, `guard_unchanged`, `merge_provenance`, `atomic_write_json`, `model_entry`, `sha256_of`, `completed_task_ids`, `repair_truncated_tail`, `canonical_json`, `llama_server_command`, `OutputLoopDetector` and `read_cpu_temperature_c` are **imported**. A task that adds a second copy of any of them has failed review (§4's "two implementations of the same measurement" anti-goal), and Task 3 and Task 4 accordingly contain tests that assert *object identity*, not merely equal behaviour.
- **The frozen manifest is the contract.** `tasks/capability-suite-v1/manifest.json` is self-verifying (`manifest_sha256 == manifest_digest(value)`), the loader re-hashes every payload and refuses on mismatch, and the recorded `suite_digest` is a pure function of the manifest. Nothing downstream may read a source file, resolve an upstream path, or touch the network.
- **`scripts/standard100/worker.py` may gain four additive keys, and only four** (the fourth is authorized by the 2026-10-16 revision note's per-model sampling override — see R64). `build_chat_request` gains an optional `tools`/`tool_choice`, an optional `output_token_cap` override, and an optional per-task `sampling` override that rewrites only the two sampling keys the frozen body already carries (`temperature`, `top_p`); `generate_one` returns two more keys (`tool_calls`, `finish_reason`). No Standard-100 task carries `tools`, `output_token_cap` or `sampling` and no existing test pins the returned key *set*, so every Standard-100 request body and every existing assertion is byte-identical — pinned by a new test, never by weakening an old one. A second HTTP client was rejected: §4 forbids it.

### Baseline measured on this tree (2026-10-16)

- `python3 scripts/tests/test_*.py` → **464 `def test_` methods across 14 files**. Per file: `test_build_dashboard.py` 14, `test_dashboard_audit.py` 47, `test_dashboard_clean_baseline.py` 85, `test_dashboard_evidence.py` 43, `test_dashboard_identity.py` 25, `test_dashboard_render_common.py` 11, `test_dashboard_render_methodology.py` 7, `test_dashboard_render.py` 100, `test_dashboard_score.py` 61, `test_dashboard_stats.py` 17, `test_external_benchmark_runner.py` 23, `test_local_app_batch.py` 5, `test_loop_detection.py` 6, `test_standard100.py` 20. The M2A plan recorded 439 before Task 1 and 464 after it; 464 is the real baseline here. `test_standard100.py` needs the repo root on `PYTHONPATH` (`PYTHONPATH=/home/conan/laptop-model-bench python3 scripts/tests/test_standard100.py`) because it imports `scripts.standard100`; the ten `test_capability_suite_*.py` / `test_dashboard_*.py` / `test_build_dashboard.py` files need no such flag.
- Per M1's R3 a stated count is **indicative**; the contract is that **every named test exists and passes and no test is deleted, skipped or loosened**. A count *drop* is a failure; a count rise is expected.
- `tasks/capability-suite-v1/` does not exist yet. `results/capability-suite-20261016/` does not exist yet. `scripts/capability_suite/` does not exist yet.
- `git log` head is `1f949eb` (§8 Task 1 complete: `identity.py` plus its 25 tests). Nothing in this plan depends on an uncommitted change.

### Ambiguities and contradictions this plan resolves

Each is stated because the spec does not determine it, and a builder who guesses differently will produce an artifact that cannot be joined to the rest.

1. **Two discovery paths, two different model counts — and the runner needs the larger.** `external.find_models()` applies `model_exclusions.excluded_model_reason` and returns **13** models on this tree (measured). The HF cache holds **23** `*.gguf` files, 5 of them `mmproj-*` projectors, i.e. **18** models — which is exactly the universe the dashboard's evidence store scores (`python3 scripts/build_dashboard.py --dry-run` prints `Models: 18`). §9.3 and §14 criterion 8 say *all 18*; §9.6's "18 models × ~2 GB ≈ 36 GB" says 18. Resolved: `capability_suite.runner.discover_models` enumerates every non-`mmproj` `*.gguf` under the hub and applies **no** exclusion list, because `model_exclusions.py` documents itself as "Models intentionally omitted from *interactive benchmark comparisons*", not from measurement. The difference is pinned by a test that asserts the discovery is a strict superset of `external.find_models()` and that a synthetic hub carrying an excluded model changes only the new list.
2. **One value, two names: `settings_digest` and `settings_fingerprint`.** §8.1's `run_id` uses `settings_digest[:8]`; §9.4's per-item record carries `settings_fingerprint`. They are the same hash. Resolved: `settings_fingerprint(settings) = sha256(canonical_json(settings)).hexdigest()` is the only name in code, and it is passed to `identity.mint_run_id(suite_digest, settings_fingerprint, recorded)`. Two spellings of one value is how a resume check silently stops matching.
3. **Two digests, two jobs.** §9.2's `suite_digest` is *comparability* (it becomes `comparable_group`); §9.4's `manifest_digest` is the *resume key*. Resolved: `manifest.manifest_digest(manifest)` is Standard-100's house function (everything but `manifest_sha256`) and is the resume key; `manifest.suite_digest(manifest)` is §8.1's six-component digest and is the comparability key. A per-item record carries **both** (the second via `run_id`). Criterion 18's "changing one item's payload changes it and therefore the `comparable_group`" is satisfied because `item_selection` in the digest covers the selected items' `payload_sha256` values, not only their ids.
4. **An `--ifeval-items 10` pilot run is a different protocol from the frozen 60.** §9.9 has the pilot run 10 items per suite *and then* freeze the final counts into `manifest.json`. If the counts feed `suite_digest`, the pilot and the sweep are two `comparable_group`s and may never be aggregated — which is correct (different item sets are not the same number) and is what stops a 10-item row being blended with a 60-item row. Resolved: `manifest.effective_manifest(manifest, counts)` overrides the counts, `suite_digest` is computed from the *effective* manifest, and the pilot's artifact therefore lands under its own `run_id` prefix. The `run_id` reuse rule (Task 7) is written so that this cannot be mistaken for a resume.
5. **`--bfcl-items` is an AST total, so it cannot be 10.** §9.2's default is "120 + 24" over six equal AST categories, so `--bfcl-items` is the AST **total** and equal allocation needs it to be ≥ 6. §9.9's "10 items per suite" cannot therefore be taken literally for BFCL: 10 items over 6 categories cannot measure a per-category per-item cost, which is the pilot's only purpose. Resolved: `--bfcl-items` is the AST total, values below 6 are refused with a message, `--bfcl-irrelevance-items` is separate (default 24), and the pilot command is `--ifeval-items 10 --mmlu-pro-items 10 --bfcl-items 60 --bfcl-irrelevance-items 10` — 10 per AST category. The interpretation is recorded in the manifest's `selection` block so the counts are never re-derived from a prose reading.
6. **IFEval's 25 strata overlap, so "the first `k` of each stratum" is not a partition.** 241 of the 541 prompts carry more than one instruction type. Resolved: a prompt may be nominated by several strata; the round-robin deals one undrawn candidate per stratum per round, in ascending stratum name order, and **never selects a prompt twice**. The recorded per-stratum counts are the counts *actually drawn*, so the manifest never claims a count it did not achieve.
7. **The IFEval language exclusion leaves 14 prompts behind.** §6.1 excludes "any prompt whose only unscored instruction is a language check" — measured: **17** such prompts. But **14** more prompts carry a language check *alongside* scoreable instructions (measured); the literal rule keeps them, and prompt-level strict is all-or-nothing, so their verdict depends on a checker this project does not have. Resolved: keep them, record `ifeval:language_mixed_kept: 14` in `selection.exclusions`, and record that their prompt-level strict result is an **upper bound** on the truth (they can only fail spuriously, never pass spuriously). Escalated to the owner as a §15-Q5 residue with the measured count; the alternative (excluding all 31, shrinking the eligible set to 488) is recorded but not taken, because changing the item set is a protocol change and §6.1 is explicit.
8. **IFEval's cap interaction is not only about words.** §6.1 bounds `length_constraints:number_words` at 300 and says "and friends". Measured: `length_constraints:number_sentences` requires up to **100** sentences, which cannot fit a 512-token cap. Resolved: the eligibility rule is two recorded thresholds, `IFEVAL_MAX_REQUIRED_WORDS = 300` (§6.1's frozen decision) and `IFEVAL_MAX_REQUIRED_SENTENCES = 40` (the same budget expressed in sentences, ≈300 words ÷ 7.5 words per sentence). Both counts are recorded; extending the rule to a third constraint requires a new `suite_digest`, not an edit.
9. **`--no-mmap` does not exist on this build.** §11 and §18 require the implementer to record `no_mmap` and probe its effect. Build 11200 rejects it: `llama-server --no-mmap` prints `error: invalid argument: --no-mmap` and exits. The flag is `-lm, --load-mode MODE` (`auto|none|mmap|mlock|mmap+mlock|dio`, default `auto`, which is mmap). Resolved: the runner records `load_mode: "auto"` and passes `-lm auto` explicitly so the argv is unambiguous; the §11 probe is re-specified as a probe of `-lm none` versus `-lm auto` and is **not** in this plan.
10. **`--jinja` is not what enables tool calls, and `--tools` is a different feature.** Verified: `--jinja/--no-jinja` exists and is **enabled by default**; the server's `--tools TOOL1,TOOL2` flag enables *built-in agent tools* (`read_file`, `file_glob_search`, `grep_search`, …) and is explicitly "not for untrusted environments". What produces `tool_calls` is the request's OpenAI `tools` array, which the templating engine renders. Resolved: the runner passes `--jinja` explicitly (harmless, and it makes the recorded settings state the intent), passes the item's function list in the request's `tools` field, and **never** passes `--tools`. Verified end to end on this machine (below).
11. **"One implementation of each parser" means one function object.** `telemetry.py` re-exports the four parsers by `from run_clean_baseline import ...` and wraps them only to inject a test `proc_root`; the tests assert `telemetry.parse_meminfo is run_clean_baseline.parse_meminfo`. Task 4 does the same for the resume rule.
12. **"Loop-stop" is Standard-100 vocabulary and does not transfer.** The item request is non-streaming (`stream: false`, matching Standard-100 and required for the returned `timings`), so `OutputLoopDetector` can observe a loop only after the fact. The record says `loop_detected`, never `loop_stopped`, because no stop happened (R49: no two states share one label). Streaming-and-abort is a deliberate deferral: it would need a mid-stream disconnect, and the measured cost of not having it is bounded by the output cap (a capped 512-token loop costs ≈155 s at Nanbeige's 3.30 tok/s, ≤≈2.6 h across one model's 60 IFEval items).

### Verified on this machine (2026-10-16)

Read off the binary, the served logs, the HF APIs and the source files. Nothing below is asserted from the spec.

- **`llama-server` build 11200** (`0.5.0-dev`, commit `81bc6b83f`, `built with GNU 16.2.1`): accepts `-t/-ngl/-c/--parallel/--temp/--seed/--reasoning off/--jinja/--cache-prompt/-lm`. `--no-mmap` is **rejected**. `--jinja` defaults to enabled; `--cache-prompt` defaults to enabled; `--reasoning` takes `on|off|auto` and defaults to `auto`.
- **Tool calls work at the frozen profile.** With `MiniCPM5-1B-Q4_K_M` at `-t 4 -ngl 0 -c 4096 --parallel 1 --temp 0 --seed 42 --reasoning off --jinja`, a `/v1/chat/completions` request carrying a `tools` array returned `message.keys() == ['content', 'role', 'tool_calls']`, `tool_calls[0].function == {"name": "calculate_triangle_area", "arguments": "{\"base\":10,\"height\":5}"}`, `finish_reason == "tool_calls"` and `usage == {prompt_tokens: 247, completion_tokens: 24, total_tokens: 271, prompt_tokens_details: {cached_tokens: 0}}`.
- **`timings` is a top-level response key** on this build: `{cache_n, prompt_n, prompt_ms, prompt_per_token_ms, prompt_per_second, predicted_n, predicted_ms, predicted_per_token_ms, predicted_per_second}`. `model_extra` is `null`. `cache_n` is therefore the direct instrument for §7's prompt-caching audit ("item 1's prefill time exceeds item k's") and must be recorded per item.
- **`/proc/vmstat` swap counters** are `pswpin` and `pswpout`, in pages; `run_clean_baseline.page_size()` supplies the page size. `parse_vmstat` reads them; `parse_vmhwm` returns **bytes**; `parse_meminfo` returns **KiB**.
- **The datasets-server rows endpoint verifies §9.1's `[unverified]`.** `GET /rows?dataset=TIGER-Lab/MMLU-Pro&config=default&split=test&revision=b189ec765aa7ed75c8acfea42df31dfae71f97be&offset=0&length=100` returns HTTP 200 with `features` exactly `question_id, question, options, answer, answer_index, cot_content, category, src` and `num_rows_total: 12032`, `num_rows_per_page: 100`. The endpoint **honours `revision=`**, so the fetch can be pinned. `GET https://huggingface.co/api/datasets/TIGER-Lab/MMLU-Pro` returns `sha == b189ec765aa7ed75c8acfea42df31dfae71f97be`, matching §6.2's pin. Licence `mit`.
- **The rows endpoint rate-limits.** A burst of 121 paged requests returns **HTTP 429** (an HTML body, not JSON). The fetch must retry with backoff and refuse rather than write a partial freeze.
- **Frozen source populations, measured.** IFEval `ifeval_input_data.jsonl`: 207,111 bytes (exactly §6.1's figure), 541 prompts, 25 instruction types, keys `key, prompt, instruction_id_list, kwargs`, 1–3 constraints per prompt (305/179/57). Per-type prompt counts range from 10 (`detectable_format:constrained_response`) to 66 (`punctuation:no_comma`). Licence `apache-2.0`. MMLU-Pro test split: 12,032 rows over 14 disciplines — `biology` 717, `business` 789, `chemistry` 1132, `computer science` 410, `economics` 844, `engineering` 969, `health` 818, `history` 381, `law` 1101, `math` 1351, `other` 924, `philosophy` 499, `physics` 1299, `psychology` 798. Option counts: 3→21, 4→606, 5→52, 6→93, 7→158, 8→320, 9→801, **10→9981**. BFCL `BFCL_v3_*.json` line counts: `simple` 400, `multiple` 200, `parallel` 200, `parallel_multiple` 200, `java` 100, `javascript` 50, `irrelevance` 240 — every one of §6.3's figures, and all 41 files in the repo are JSONL that parse. `possible_answer/BFCL_v3_*.json` exists for the six AST categories, aligned 1:1 (400/200/200/200/100/50), and **not** for `irrelevance`. Licence `apache-2.0`. The whole BFCL repo is 11.07 MiB; the 13 files this plan needs are ≈1.59 MiB.
- **Frozen exclusion counts, measured.** IFEval: 39 prompts excluded from 541 (17 whose only instruction is `language:response_language`, 20 `num_words` occurrences > 300, 4 `num_sentences` occurrences > 40; union 39), leaving **502 eligible**; every one of the 25 types retains ≥ 10 eligible candidates, so the default 60-item round-robin gives every type ≥ 2. MMLU-Pro: **2,051** items excluded for having fewer than 10 options (§6.2 guessed ≈2,045), leaving **9,981 eligible**.
- **`--jinja`+`tools` acquisition shape**, verified above, is what `engine.parse_tool_calls` falls back *from*: `native` when `message.tool_calls` is a non-empty list, `fallback` when it is not but the content carries a parseable call, `none` otherwise.
- **The fleet's measured decode span**, from `results/standard-100-v1/all-models-20261005/summary.json` (medians of `generation_tokens_per_second` over ≥ 97 timed tasks per model): Nanbeige4.2-3B **3.30** tok/s (slowest), NeoHorse-1-4B 4.67, Phi-4-mini 5.85, SmolLM3-3B 8.01, MiniCPM5-2B 10.09, Qwen3.5-2B 10.36, toolcall-2b 10.77, Qwen3.8-2B 10.79, Spark-X2.5-1.7B 13.24, LFM2.5-1.2B 19.47, K2-Horizon-0.9B 21.72, Qwen3.5-0.8B 21.84, **MiniCPM5-1B 23.70** (fastest). `results/clean-baseline-20261015/measurements.json` measured only 3 models, at the frozen `-t 4`: MiniCPM5-1B 17.27/144.52, K2-Horizon-0.9B 15.97/78.37, MiniCPM5-2B 7.12/36.60. Applying §7's guessed per-item tokens to these measured rates reproduces §7's "≈20–24 h" for the 13 rate-bearing models, so §7's headline is corroborated and only its token counts and rates need the pilot.

## Review Focus

Five failure modes this subsystem exists to survive. Each gets its own test in the owning task. All five are *long-run* failures: they cost the sweep, not the unit test, which is why they are named here rather than left to a task report.

1. **A malformed interior checkpoint line versus a truncated final one.** The whole point of §9.4's resumability is that hour 19 is recoverable. Getting this wrong in the *lenient* direction silently re-measures or blends; in the *strict* direction it refuses to resume a run whose last write was torn by a kill. Task 4 `test_a_truncated_final_line_is_repaired`, `test_a_malformed_interior_line_fails_loudly`, `test_a_duplicate_matching_record_is_rejected`; Task 7 `test_an_interrupted_sweep_resumes_without_re_measuring_or_duplicating`.
2. **A resume whose `settings_fingerprint` (or `manifest_digest`, or `model_fingerprint`) differs invisibly — including the pilot's own re-freeze.** §9.9 changes the item counts after the pilot, which changes `suite_digest`. A resume that ignores the mismatch would blend two item sets into one row. Task 4 `test_a_differing_settings_fingerprint_is_refused_not_ignored`, `test_a_differing_manifest_digest_is_refused`, `test_a_differing_model_fingerprint_is_refused`; Task 7 `test_the_run_id_changes_when_the_item_counts_change`, `test_the_run_id_is_reused_on_resume_and_not_minted_again`.
3. **A model file replaced mid-sweep.** 20–24 hours is long enough for a partial re-download to land in the cache. §9.6's split is the fix and both halves must exist: one full-set hash at preflight (which is what catches a changed file belonging to a model this sweep is *not* measuring — R50's lesson) and a per-model hash before measuring. Task 7 `test_the_full_recorded_set_is_hashed_once_at_preflight`, `test_only_the_models_own_file_is_hashed_per_model`, `test_a_changed_model_file_aborts_that_model_before_it_is_measured_and_names_both_digests`.
4. **`llama-server` dying mid-model, and a run of failures.** A crashed server must not take the sweep down, a failed item must be on disk before the restart (or the restart loses it), and a model that fails 5 items running must be recorded `aborted_after_failures` and left behind rather than retried forever. Task 6 `test_a_hung_request_is_recorded_as_a_failure_and_the_server_is_restarted`, `test_a_failed_item_is_recorded_before_the_server_restarts`, `test_a_failed_item_is_wrong_not_unscored`; Task 7 `test_five_consecutive_item_failures_mark_the_model_aborted_after_failures_and_the_sweep_continues`, `test_an_aborted_model_resumes_and_keeps_its_completed_items`.
5. **A contended machine at hour three.** §9.5 changes *when* the existing check runs, and the refusal must be recorded with the reading that caused it, must skip rather than degrade, and must abort after three in a row with a message naming the process to close. Task 7 `test_a_model_refused_before_it_starts_is_recorded_refused_contended_with_its_reading`, `test_a_single_refusal_does_not_abort_the_sweep`, `test_three_consecutive_refusals_abort_the_sweep_and_name_the_process_to_close`, `test_a_refused_model_is_retried_on_resume_and_is_not_read_as_done`, `test_the_recorded_pre_run_reading_is_the_one_the_check_consumed`; Task 3 `test_available_ram_is_the_minimum_observed`.

---

### Task 1: The frozen item contract — schema, selection rule, digests, loader

**Files:**
- Create: `scripts/capability_suite/__init__.py`
- Create: `scripts/capability_suite/manifest.py`
- Create: `scripts/capability_suite/data.py`
- Test: `scripts/tests/test_capability_suite_manifest.py`, `scripts/tests/test_capability_suite_data.py`

**Interfaces:**
- Consumes: `standard100.data.canonical_json(value: Any) -> bytes` (the tree's one canonicalisation); `standard100.manifest.select_stable_ids` is deliberately **not** used — see the rule below.
- Produces `capability_suite/__init__.py`: `VERSION = "capability-suite-1"`.
- Produces `capability_suite/manifest.py`:
  - `PROTOCOL = "capability-suite"`, `PROTOCOL_VERSION = "capability-suite-20261016"`, `SEED = 42`
  - `SUITES: tuple[str, ...] = ("ifeval", "mmlu_pro", "bfcl")`
  - `BFCL_AST_CATEGORIES: tuple[str, ...] = ("simple", "multiple", "parallel", "parallel_multiple", "java", "javascript")`, `BFCL_IRRELEVANCE = "irrelevance"`
  - `DEFAULT_COUNTS: dict[str, int] = {"ifeval": 60, "mmlu_pro": 150, "bfcl": 120, "bfcl_irrelevance": 24}`
  - `MMLU_PRO_NUM_CHOICES = 10`, `IFEVAL_MAX_REQUIRED_WORDS = 300`, `IFEVAL_MAX_REQUIRED_SENTENCES = 40`, `MMLU_PRO_ALLOCATION_FLOOR = 3`
  - `TASKS_DIR = ROOT / "tasks" / "capability-suite-v1"`, `MANIFEST_PATH`, `ITEMS_PATH`, `SOURCES_PATH`
  - `selection_key(suite: str, seed: int, stratum: str, item_id: str) -> str`
  - `order_stratum(suite: str, seed: int, stratum: str, item_ids: Iterable[str]) -> list[str]`
  - `round_robin_allocation(strata: Iterable[str], total: int) -> dict[str, int]`
  - `proportional_allocation(populations: dict[str, int], total: int, floor: int) -> dict[str, int]`
  - `equal_allocation(strata: Iterable[str], per_stratum: int) -> dict[str, int]`
  - `allocate(suite: str, populations: dict[str, int], counts: dict[str, int]) -> dict[str, int]`
  - `select_items(suite: str, candidates: dict[str, list[str]], allocation: dict[str, int]) -> list[str]`
  - `manifest_digest(value: dict[str, Any]) -> str`
  - `suite_digest(value: dict[str, Any]) -> str`
  - `comparable_group(value: dict[str, Any]) -> str`
  - `load_manifest(path: Path = MANIFEST_PATH) -> dict[str, Any]`
  - `validate_manifest(value: dict[str, Any]) -> None`
  - `effective_manifest(manifest: dict[str, Any], counts: dict[str, int] | None = None) -> dict[str, Any]`
  - `per_stratum_counts(manifest: dict[str, Any]) -> dict[str, dict[str, int]]`
  - `resolution_pp(n: int, p: float = 0.5, z: float = 1.96) -> float | None`
- Produces `capability_suite/data.py`:
  - `PROMPT_TEMPLATE_VERSIONS = {"ifeval": "ifeval-verbatim-v1", "mmlu_pro": "mmlu-pro-zero-shot-letter-v1", "bfcl": "bfcl-tools-v1"}`
  - `OUTPUT_TOKEN_CAPS = {"ifeval": 512, "mmlu_pro": 64, "bfcl": 256}`
  - `materialize_manifest_sources(manifest: dict[str, Any], items_path: Path) -> dict[str, dict[str, Any]]`
  - `materialize_tasks(manifest: dict[str, Any], items_path: Path) -> list[dict[str, Any]]`
  - `suite_tasks(tasks: list[dict[str, Any]], suite: str) -> list[dict[str, Any]]`
  - `output_token_cap(suite: str) -> int`

- [ ] **Step 1: Write the failing test**

`scripts/tests/test_capability_suite_manifest.py` — six classes. Signatures and assertions; bodies omitted only where the name determines them.

```python
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from capability_suite import manifest


class SelectionKeyTests(unittest.TestCase):
    def test_the_selection_key_is_the_design_string_hashed(self):
        # design 9.2 verbatim: sha256(f"{suite}|{seed}|{stratum}|{item_id}")
        expected = hashlib.sha256(b"ifeval|42|length_constraints:number_words|1072").hexdigest()
        self.assertEqual(manifest.selection_key(
            "ifeval", 42, "length_constraints:number_words", "1072"), expected)

    def test_the_key_order_is_suite_then_seed_then_stratum_not_the_standard_100_order(self):
        # standard100.manifest.select_stable_ids builds f"{namespace}|{seed}|{item}"; reusing it
        # with namespace=f"{suite}|{stratum}" would hash "ifeval|length_...|42|1072".
        # This test exists so that substitution can never be made silently.
        reused = hashlib.sha256(b"ifeval|length_constraints:number_words|42|1072").hexdigest()
        self.assertNotEqual(manifest.selection_key(
            "ifeval", 42, "length_constraints:number_words", "1072"), reused)

    def test_order_is_independent_of_the_input_order(self):
        # the same ids in three orders give one list

    def test_order_ties_break_on_the_item_id(self):
        # (a collision is constructed by patching selection_key to a constant) -> sorted by id


class AllocationTests(unittest.TestCase):
    def test_round_robin_gives_the_default_ifeval_shape(self):
        # 25 strata, 60 -> every stratum 2, the first 10 in name order 3; sum == 60
        counts = manifest.round_robin_allocation(tuple(f"t{i:02d}" for i in range(25)), 60)
        self.assertEqual(sorted(counts.values()).count(2), 15)
        self.assertEqual(sorted(counts.values()).count(3), 10)
        self.assertEqual(sum(counts.values()), 60)

    def test_round_robin_carries_the_remainder_to_the_first_strata_in_name_order(self):
        # 3 strata, 5 -> a=2, b=2, c=1

    def test_proportional_is_largest_remainder_over_population(self):
        # {"a": 50, "b": 30, "c": 20} at 10 -> sum 10 and a > b > c

    def test_proportional_applies_the_floor_and_still_sums_to_the_total(self):
        # {"a": 99, "b": 1} at 10, floor 3 -> b == 3 and sum == 10

    def test_proportional_is_deterministic_on_a_tie(self):
        # {"b": 10, "a": 10} and {"a": 10, "b": 10} give the same counts

    def test_equal_allocation_is_exact_or_refuses(self):
        # 6 strata at 20 -> every 20; 6 strata at 19 -> ValueError

    def test_allocate_routes_each_suite_to_its_own_rule(self):
        # ifeval round-robin, mmlu_pro proportional with floor 3, bfcl equal 120//6

    def test_allocate_refuses_a_bfcl_total_below_one_per_category(self):
        # counts {"bfcl": 5} -> ValueError naming the minimum

    def test_an_unknown_suite_is_refused(self):
        # ValueError, never an empty allocation


class SelectItemsTests(unittest.TestCase):
    def test_a_prompt_nominated_by_two_strata_is_selected_once(self):
        # candidates {"a": ["x","y","z"], "b": ["x","y","w"]}, allocation {"a":2,"b":2}
        # -> 3 distinct ids, x and y not duplicated

    def test_a_stratum_with_no_undrawn_candidate_is_skipped_and_the_count_is_not_claimed(self):
        # candidates {"a": ["x"], "b": ["x","y"]}, allocation {"a":1,"b":1}
        # -> exactly {"x","y"} and the drawn counts are returned as actuals

    def test_selection_uses_the_hash_order_not_the_file_order(self):
        # candidates given in reverse -> the same selected set

    def test_selection_of_the_real_default_shape_covers_every_type_at_least_twice(self):
        # 25 strata each with 10 candidates, allocation 60 -> min(drawn.values()) >= 2


class DigestTests(unittest.TestCase):
    def _manifest(self, **overrides):
        ...

    def test_the_manifest_self_verifies(self):
        # manifest_sha256 == manifest_digest(value), and validate_manifest accepts it

    def test_a_tampered_payload_hash_fails_validation(self):
        # Raises ValueError

    def test_changing_one_item_payload_changes_the_suite_digest(self):
        # design 14 criterion 18: item_selection carries payload_sha256, so a payload edit
        # reaches comparable_group

    def test_the_sources_revision_is_part_of_the_suite_digest(self):
        # a bumped revision -> a different group

    def test_the_checker_version_is_part_of_the_suite_digest(self):
        # design 6.1: a checker change is a new protocol, not a re-run

    def test_the_scorer_version_is_part_of_the_suite_digest(self):
        # so the scoring plan's SCORER_VERSION bump is a new comparable_group

    def test_the_item_counts_are_part_of_the_suite_digest(self):
        # 60 -> 10 changes comparable_group: this is what keeps a pilot row out of a sweep row

    def test_the_prompt_template_version_is_part_of_the_suite_digest(self):
        ...

    def test_comparable_group_is_the_protocol_plus_twelve_digest_characters(self):
        # f"{protocol}:{suite_digest[:12]}"

    def test_the_suite_digest_is_independent_of_key_order(self):
        # two dicts with the same content in different insertion order -> the same digest

    def test_effective_manifest_overrides_the_counts_and_leaves_the_file_digest_alone(self):
        # effective_manifest(m, {"ifeval": 10})["suite_counts"]["ifeval"] == 10
        # and manifest_digest(effective) != m["manifest_sha256"]

    def test_a_manifest_without_the_three_suites_is_refused(self):
        # ValueError

    def test_a_manifest_whose_seed_is_not_42_is_refused(self):
        # ValueError


class ResolutionTests(unittest.TestCase):
    def test_the_resolution_reproduces_the_design_table(self):
        for n, expected in ((60, 12.7), (150, 8.0), (120, 9.0), (20, 21.9)):
            self.assertAlmostEqual(manifest.resolution_pp(n), expected, places=1)

    def test_a_zero_or_negative_n_is_absent_not_zero(self):
        self.assertIsNone(manifest.resolution_pp(0))
        self.assertIsNone(manifest.resolution_pp(-1))
```

`scripts/tests/test_capability_suite_data.py`:

```python
class MaterializeTests(unittest.TestCase):
    def test_every_payload_hash_is_verified(self):
        # a frozen (manifest, items.jsonl) pair built in a temp dir materialises

    def test_a_payload_that_does_not_match_its_hash_is_refused(self):
        # design 9.2: the loader refuses on mismatch, never warns

    def test_a_missing_item_is_refused(self):
        # ValueError naming the count of missing items

    def test_an_unexpected_item_is_refused(self):
        ...

    def test_a_duplicate_item_is_refused(self):
        ...

    def test_a_malformed_jsonl_line_names_its_line_number(self):
        ...


class MaterializeTasksTests(unittest.TestCase):
    def test_every_task_carries_its_output_token_cap(self):
        # 512 / 64 / 256 by suite

    def test_an_ifeval_task_prompt_is_the_source_prompt_verbatim(self):
        # the versioned template for ifeval is "verbatim"; no wrapper is added

    def test_an_mmlu_pro_task_prompt_carries_the_versioned_zero_shot_template(self):
        # design 6.2: zero-shot, answer letter only, 10 options labelled A..J

    def test_an_mmlu_pro_task_exposes_the_answer_index_as_a_letter(self):
        # answer_index 8 -> "I"; the task never carries the raw index as its gold

    def test_a_bfcl_task_carries_the_function_list_as_openai_tools(self):
        # [{"type": "function", "function": {...}}], parameters passed verbatim

    def test_a_bfcl_task_carries_its_ground_truth_from_the_possible_answer_file(self):
        # so the scoring plan needs no network: gold is frozen in items.jsonl

    def test_an_irrelevance_task_carries_no_ground_truth(self):
        # abstention items have no possible_answer file

    def test_suite_tasks_returns_only_one_suites_tasks_in_manifest_order(self):
        ...

    def test_an_unknown_suite_has_no_cap_and_raises(self):
        # KeyError/ValueError, never a silent 384
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_capability_suite_manifest.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'capability_suite'`

- [ ] **Step 3: Implement the schema, the rules and the loader**

Four rules the signatures do not determine.

`selection_key` — §9.2 verbatim: `sha256(f"{suite}|{seed}|{stratum}|{item_id}".encode("utf-8")).hexdigest()`. It is **not** `standard100.manifest.select_stable_ids(namespace=...)`: that function builds `f"{namespace}|{seed}|{item}"`, so a namespace of `f"{suite}|{stratum}"` would hash `ifeval|stratum|42|id` and select a **different** item set from the one §9.2 specifies. Write the f-string out; the test above pins the difference.

`order_stratum(suite, seed, stratum, item_ids)` — sort by `(selection_key(...), item_id)`. The tie-break on `item_id` is not decoration: two ids can collide on a 256-bit digest only by construction, and the test constructs it, because a non-deterministic order would leak into the frozen set.

`allocate` — `ifeval` → `round_robin_allocation(sorted(strata), counts["ifeval"])` where `base = total // len(strata)` and the first `total % len(strata)` strata in ascending name order take one more. `mmlu_pro` → `proportional_allocation(populations, counts["mmlu_pro"], MMLU_PRO_ALLOCATION_FLOOR)` by largest remainder, ties broken by `(remainder desc, population desc, name asc)`, then any stratum below `floor` raised to `floor` with the excess removed from the strata with the largest headroom above the floor (deterministically, largest first); `validate` at the end that the sum still equals `total`, and raise otherwise. `bfcl` → `equal_allocation(BFCL_AST_CATEGORIES, counts["bfcl"] // 6)` and the irrelevance stratum takes `counts["bfcl_irrelevance"]`; a `counts["bfcl"]` below 6 or not divisible by 6 raises with the minimum named. An unknown suite raises: a typo must not silently produce an empty allocation.

`select_items(suite, candidates, allocation)` — for each stratum, `candidates[stratum]` is the item-id list **already in hash order**; deal round by round over the strata in ascending name order, taking each stratum's next undrawn candidate, until `sum(allocation.values())` items are drawn or no stratum has an undrawn candidate left. Return the drawn ids in a deterministic order (sorted), and expose the **actual** drawn counts so the manifest never records an allocation it did not achieve (resolution 6). A stratum that runs dry is skipped for that round, not an error.

`manifest_digest` — Standard-100's house function verbatim: `sha256(canonical_json({k: v for k, v in value.items() if k != "manifest_sha256"}))`.

`suite_digest` — §8.1's six components, in a fixed key order, each read from the manifest: `{"sources": ..., "item_selection": ..., "counts": ..., "prompt_template_version": ..., "checker_version": ..., "scorer_version": ...}`. `item_selection` is not a prose rule: it is `{"rule": <the recorded rule string>, "allocation": <per-stratum drawn counts>, "items": [{"id", "stratum", "payload_sha256"}, ...] sorted by id}` — which is what makes criterion 18 true.

`validate_manifest` — refuses unless `protocol == PROTOCOL`, `seed == SEED`, all three suites present, every item's `payload_sha256` is 64 hex, every non-`practical` item carries a pinned `source.revision`, `task_counts` equals the actual per-suite item counts, `sum(allocation)` equals each suite's recorded count, and `manifest_sha256 == manifest_digest(value)`. Messages are one per cause (R49).

`effective_manifest(manifest, counts)` — `copy.deepcopy`, replace `suite_counts`, recompute nothing else. It deliberately does **not** rewrite `manifest_sha256`: an overridden run is a different protocol from the file it read, and `manifest_digest(effective)` (never the file's own `manifest_sha256`) is what the run records as its resume key. When no override is passed the two are equal, which is why one function serves both cases.

`materialize_manifest_sources` mirrors `standard100.data.materialize_manifest_sources` line for line: verify `payload_sha256`, refuse on mismatch, refuse a duplicate, refuse a missing item, refuse an unexpected one. `materialize_tasks` adds `prompt`, `output_token_cap`, `tools` (BFCL only), `gold` and `suite`/`stratum` per suite, and never re-parses a source file.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_capability_suite_manifest.py` then `python3 scripts/tests/test_capability_suite_data.py`
Expected: both `OK` (indicative 40 and 18 tests).

- [ ] **Step 5: Commit**

```bash
git add scripts/capability_suite/__init__.py scripts/capability_suite/manifest.py \
        scripts/capability_suite/data.py scripts/tests/test_capability_suite_manifest.py \
        scripts/tests/test_capability_suite_data.py
git commit -m "feat(capability): add the frozen item contract, selection rules and loaders"
```

---

### Task 2: The fetch — one script, one gate, and the real freeze

**Files:**
- Create: `scripts/fetch_capability_suite_data.py`
- Test: `scripts/tests/test_fetch_capability_suite_data.py`

**Interfaces:**
- Consumes: `capability_suite.manifest` (`selection_key`, `order_stratum`, `allocate`, `round_robin_allocation`, `proportional_allocation`, `equal_allocation`, `manifest_digest`, `suite_digest`, `PROTOCOL_VERSION`, `SEED`, `DEFAULT_COUNTS`, `TASKS_DIR`, `MANIFEST_PATH`, `ITEMS_PATH`, `SOURCES_PATH`, the three IFEval/MMLU-Pro thresholds); `capability_suite.data.PROMPT_TEMPLATE_VERSIONS`, `.OUTPUT_TOKEN_CAPS`; `capability_suite.scoring.SCORER_VERSION` (Task 5 — until then the literal `"capability-suite-unscored-v0"` is passed in by Task 5's interface, so Task 2 imports it and Task 5 must therefore land first **or** the string is passed as a parameter; see Step 3).
- Produces `scripts/fetch_capability_suite_data.py`:
  - `MIN_FREE_GIB = 2.0`
  - `USER_AGENT = "laptop-model-bench/1.0 capability-suite-fetch (stdlib urllib)"`
  - `RETRY_ATTEMPTS = 4`, `RETRY_BASE_SECONDS = 2.0`, `MMLU_PRO_PAGE = 100`
  - `IFEval_URL`, `MMLU_PRO_INFO_URL`, `MMLU_PRO_ROWS_URL`, `BFCL_URL` — full URLs with the pinned revision
  - `Opener = Callable[[str], bytes]`, `def _open(url: str) -> bytes`
  - `def fetch_json(url: str, *, opener: Opener = _open) -> Any`
  - `def fetch_rows(revision: str, *, opener: Opener = _open) -> list[dict[str, Any]]`
  - `def fetch_ifeval(*, opener: Opener = _open) -> list[dict[str, Any]]`
  - `def fetch_bfcl(*, opener: Opener = _open) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]`
  - `def check_disk(directory: Path, required_bytes: int, floor_gib: float = MIN_FREE_GIB) -> str | None`
  - `def build_plan() -> list[str]` — every URL, revision, expected byte size and expected count; opens nothing
  - `def freeze(raw: dict[str, Any], counts: dict[str, int] | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]` — **pure**: `{sources, ifeval, mmlu_pro, bfcl, bfcl_possible_answer, retrieved_at}` in, `(manifest, items)` out; no network, no clock
  - `def write_frozen(tasks_dir: Path, manifest_payload: dict[str, Any], items: list[dict[str, Any]], sources: dict[str, Any]) -> tuple[Path, Path, Path]`
  - `def main(argv: list[str] | None = None) -> int`

- [ ] **Step 1: Write the failing test**

```python
class GateTests(unittest.TestCase):
    def test_without_download_no_request_is_made_and_the_exit_code_is_zero(self):
        # patch fetch_capability_suite_data._open to raise AssertionError
        # rc = main([]) -> 0 and nothing written

    def test_without_download_the_plan_is_printed_with_every_url_and_revision(self):
        # stdout carries each dataset revision and each file URL

    def test_with_download_and_a_declined_prompt_makes_no_request(self):
        # --download with input() -> "n": rc 0, _open never called

    def test_with_download_and_a_confirmed_prompt_fetches(self):
        # --download with input() -> "y": the injected opener is called once per URL

    def test_a_dry_plan_writes_nothing_under_the_tasks_directory(self):
        ...


class TransportTests(unittest.TestCase):
    def test_a_429_is_retried_and_a_persistent_429_refuses_rather_than_writing_a_partial_freeze(self):
        # measured on this machine: the rows endpoint returns 429 under a 121-request burst

    def test_every_request_carries_the_descriptive_user_agent(self):
        ...

    def test_the_rows_transport_requests_one_hundred_rows_per_page(self):
        # MMLU_PRO_PAGE == 100, matching the served num_rows_per_page

    def test_the_rows_transport_pages_until_num_rows_total(self):
        # a fake serving 12032 as 121 pages -> len(rows) == 12032

    def test_the_rows_transport_verifies_the_field_set(self):
        # a page missing "answer_index" -> ValueError naming the field

    def test_the_rows_transport_verifies_num_rows_total(self):
        # 12031 != 12032 -> ValueError naming both numbers

    def test_the_rows_transport_carries_the_pinned_revision_in_every_url(self):
        ...

    def test_a_truncated_response_body_refuses(self):
        ...


class DiskTests(unittest.TestCase):
    def test_the_floor_refuses_a_fetch_that_would_leave_less_than_two_gib(self):
        # mocked disk_usage: free 2.5 GiB, required 1 GiB -> refusal

    def test_enough_disk_is_not_a_refusal(self):
        self.assertIsNone(check_disk(Path("."), 10_000_000))


class FreezeTests(unittest.TestCase):
    def test_a_mmlu_pro_row_with_fewer_than_ten_options_is_ineligible(self):
        # a 9-option row is dropped and the recorded count names the reason

    def test_a_mmlu_pro_row_with_exactly_ten_options_is_eligible(self):
        ...

    def test_the_mmlu_pro_exclusion_count_is_recorded(self):
        # measured on the real split: 2051 excluded, 9981 eligible (design 6.2 guessed ~2045)

    def test_an_ifeval_prompt_whose_only_instruction_is_a_language_check_is_excluded(self):
        # measured: 17

    def test_an_ifeval_prompt_requiring_more_than_three_hundred_words_is_excluded(self):
        # measured: 20 keyword occurrences; threshold constant is IFEVAL_MAX_REQUIRED_WORDS

    def test_an_ifeval_prompt_requiring_more_than_forty_sentences_is_excluded(self):
        # measured: 4; a 100-sentence prompt cannot fit a 512-token cap

    def test_an_ifeval_prompt_that_keeps_a_language_check_alongside_others_is_kept_and_counted(self):
        # measured: 14 kept; recorded in selection.exclusions as ifeval:language_mixed_kept

    def test_the_ifeval_exclusion_union_is_recorded_once_per_prompt(self):
        # a prompt excluded by two rules is counted once; measured union 39 of 541

    def test_every_one_of_the_twenty_five_instruction_types_keeps_at_least_two_candidates(self):
        # measured minimum is 10 eligible candidates, so the default 60 is satisfiable

    def test_a_prompt_is_never_selected_twice_across_overlapping_instruction_strata(self):
        ...

    def test_the_bfcl_selection_is_one_ground_truth_per_ast_item_and_none_for_irrelevance(self):
        # measured: 400/200/200/200/100/50 aligned 1:1; irrelevance has no possible_answer file

    def test_every_frozen_item_carries_a_payload_hash_that_its_payload_matches(self):
        ...

    def test_the_manifest_carries_no_retrieval_timestamp(self):
        # so two identical freezes produce the same manifest_sha256 (design 13: byte-identical)

    def test_sources_json_carries_the_timestamp_the_licence_and_the_byte_size(self):
        # design 9.1's five fields per source

    def test_the_frozen_item_set_is_reproducible_from_the_same_raw_input(self):
        # freeze(raw) twice -> identical manifest and identical items (no dict order, no clock)

    def test_the_offline_allowance_is_recorded(self):
        # selection.exclusions carries mmlu_pro:not_ten_options and the two ifeval causes


class FrozenTreeTests(unittest.TestCase):
    """These read tasks/capability-suite-v1/, which Step 3 of this task creates."""

    def test_the_real_manifest_self_verifies(self):
        # manifest.load_manifest() succeeds: manifest_sha256 == manifest_digest(value)

    def test_the_real_item_counts_are_the_design_counts(self):
        # ifeval 60, mmlu_pro 150, bfcl 120, bfcl irrelevance 24

    def test_the_real_suite_digest_equals_the_digest_recomputed_from_the_frozen_manifest(self):
        # design 14 criterion 18, first half

    def test_the_real_loader_materialises_every_item(self):
        # materialize_tasks() verifies all 354 payload hashes and returns 354 tasks

    def test_no_frozen_item_payload_carries_a_retrieval_timestamp_or_a_path(self):
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_fetch_capability_suite_data.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'fetch_capability_suite_data'`

- [ ] **Step 3: Implement the gate, the transport and the freeze**

The gate is the design (§9.1) and is three lines: if `--download` is absent, print `build_plan()` and `return 0`; if present, print the plan and `input("Download as above? [y/N] ")`; anything other than `y`/`yes` prints "Cancelled; no request was made." and `return 0`. `main` must not construct a URL, read a file or import a socket before the `y`.

`_open(url)` — `urllib.request.Request(url, headers={"User-Agent": USER_AGENT})` + `urlopen(request, timeout=60)`, returning `response.read()`. `fetch_json` decodes and `json.loads`. Retry: on HTTP 429 or 5xx, `time.sleep(RETRY_BASE_SECONDS * 2 ** attempt)` and retry, `RETRY_ATTEMPTS` times, then raise `RuntimeError` naming the URL, the last status and the attempt count. The measured 429 above is the reason this exists; a partial freeze is worse than a refusal because the frozen file is the contract.

`fetch_rows` — read `MMLU_PRO_INFO_URL` first and take `dataset_info.default.splits.test.num_examples` (12,032) and the feature names; refuse unless the feature set contains `question_id`, `options`, `answer_index`, `category` and `question`. Then page `MMLU_PRO_ROWS_URL` with `offset = n * MMLU_PRO_PAGE` until `len(rows) == num_examples`; refuse when a page's `num_rows_total` disagrees, when a page is short, or when the accumulated count overshoots. Every URL carries `revision=<pinned>`, which the endpoint honours (verified above).

`fetch_ifeval` — one request, `json.loads` per non-empty line, refuse unless there are 541 records each carrying `key`, `prompt`, `instruction_id_list`, `kwargs`.

`fetch_bfcl` — 13 requests: the seven `BFCL_v3_*.json` files and the six `possible_answer/BFCL_v3_*.json` files. Parse JSONL, refuse an unparseable line by naming the file and line. Refuse unless the line counts are 400/200/200/200/100/50/240 (the verified measured values) and the possible-answer counts are 400/200/200/200/100/50.

`freeze(raw, counts)` — the pure core, and the only place selection happens:
1. Determine each suite's candidates per stratum, in hash order, after applying the eligibility rules.
   - IFEval strata are the 25 instruction types a prompt names; eligibility drops a prompt whose `instruction_id_list` is entirely `language:*`, any prompt carrying a `num_words` > `IFEVAL_MAX_REQUIRED_WORDS`, and any carrying a `num_sentences` > `IFEVAL_MAX_REQUIRED_SENTENCES`. Counts are accumulated per cause and as a de-duplicated union; the 14 prompts that keep a language check alongside others are counted under `ifeval:language_mixed_kept` with the caveat string.
   - MMLU-Pro strata are `category`; eligibility requires `len(options) == MMLU_PRO_NUM_CHOICES`.
   - BFCL strata are the seven category names; every item is eligible.
2. `allocate(...)` per suite and `select_items(...)` for IFEval.
3. Build per-item records `{"id", "suite", "stratum", "source": {repo, revision, file, row_idx, source_id}, "source_sha256", "payload_sha256"}` with ids of the form `f"{suite}:{source_id}"` (e.g. `ifeval:1072`, `mmlu_pro:70`, `bfcl:simple_0`), unique across suites.
4. `payload` per item, frozen so the runner needs nothing but `items.jsonl`:
   - IFEval: `{"prompt", "instruction_id_list", "kwargs"}`.
   - MMLU-Pro: `{"question", "options", "answer_index", "category"}`.
   - BFCL: `{"question": [[{role, content}...]], "function": [...], "ground_truth": [...] | None, "tool_calls": bool}` — `ground_truth` copied from `possible_answer/` where one exists, `None` for `irrelevance`.
5. `manifest` = `{protocol, protocol_version, seed, manifest_version: 1, suite_counts, prompt_template_version, checker_version, scorer_version, selection: {"rule", "allocation", "exclusions"}, sources, items, manifest_sha256}`. Deterministic key order, `sort_keys=True` inside `canonical_json`, no `retrieved_at`.
6. `sources.json` = the same `sources` block plus `retrieved_at` (ISO-8601 UTC, second precision, supplied by `main`, never by `freeze`) and `licence` per source. This is the resolution to the determinism conflict: the retrieval log carries the clock, the manifest does not.

`check_disk` — `shutil.disk_usage(directory).free`, and a refusal string when `free - required_bytes < floor_gib * 1024**3`. `main` calls it with the sum of `Content-Length`-derived expected sizes where available and the verified file sizes otherwise (§9.1), and refuses before the first request.

`write_frozen` — `tasks_dir` created with `mkdir(parents=True, exist_ok=True)`; `manifest.json` and `sources.json` through `run_clean_baseline.atomic_write_json` (one atomic-write rule), `items.jsonl` through a `mkstemp` + `os.replace` in the same directory.

`scorer_version` — Task 2 depends on Task 5 for `SCORER_VERSION`. Resolve with a required parameter rather than an import: `freeze(raw, counts=None, *, scorer_version: str, checker_version: str)` and `main` passes `scoring.SCORER_VERSION`. Task 5 then owns the value; Task 2 owns that it is recorded and inside `suite_digest`. `CHECKER_VERSION = "capability-suite-checkers-v0"` lives in `manifest.py` and is Task 5's to bump. If Task 2 is built before Task 5, the constant is imported from `scoring` in `main` only — never duplicated as a literal.

- [ ] **Step 4: Run the gated fetch once, then verify**

Run: `python3 scripts/fetch_capability_suite_data.py` (no `--download`) — expect the plan and exit 0, with nothing written.
Then run: `python3 scripts/fetch_capability_suite_data.py --download` and answer `y`. Expect `tasks/capability-suite-v1/{manifest.json,items.jsonl,sources.json}`.
Then check the recorded numbers against the measured table above: 541 IFEval prompts and 25 types; 502 eligible and 39 excluded (17 language-only, 14 kept-and-counted); 12,032 MMLU-Pro rows, 9,981 eligible, 2,051 excluded; BFCL 1,150 AST across six categories plus 240 irrelevance. **A disagreement between the fetch's output and these numbers is a finding to report, not a number to adjust.**

Run the tests: `python3 scripts/tests/test_fetch_capability_suite_data.py`
Expected: `OK` (indicative 40 tests).

- [ ] **Step 5: Commit**

```bash
git add scripts/fetch_capability_suite_data.py scripts/tests/test_fetch_capability_suite_data.py \
        tasks/capability-suite-v1/manifest.json tasks/capability-suite-v1/items.jsonl \
        tasks/capability-suite-v1/sources.json
git commit -m "feat(capability): fetch and freeze the capability-suite item set behind an explicit gate"
```

---

### Task 3: The telemetry sampler — the server's high-water mark and the swap delta

**Files:**
- Create: `scripts/capability_suite/telemetry.py`
- Test: `scripts/tests/test_capability_suite_telemetry.py`

**Interfaces:**
- Consumes, **by object identity, not by reimplementation**: `run_clean_baseline.parse_meminfo(text: str) -> dict[str, int]`, `.parse_vmstat(text: str) -> dict[str, int]`, `.parse_vmhwm(text: str) -> int | None`, `.page_size() -> int`, `.read_text(path: str) -> str`, `.MIB`; `v12.runtime_metrics.read_cpu_temperature_c() -> tuple[float | None, str | None]`.
- Produces:
  - `SAMPLE_INTERVAL_SECONDS = 0.25`, `GIBI = 1024 ** 3`
  - `PROC_ROOT = Path("/proc")`
  - re-exports `parse_meminfo`, `parse_vmstat`, `parse_vmhwm`, `page_size`
  - `@dataclass(frozen=True) class PidTelemetry` with `peak_rss_gib: float | None`, `swap_in_gib: float | None`, `swap_out_gib: float | None`, `available_ram_gib: float | None`, `sample_count: int`
  - `read_meminfo(proc_root: Path = PROC_ROOT) -> dict[str, int]`
  - `read_vmstat(proc_root: Path = PROC_ROOT) -> dict[str, int]`
  - `available_gib(proc_root: Path = PROC_ROOT) -> float | None`
  - `vmhwm_bytes(pid: int, proc_root: Path = PROC_ROOT) -> int | None`
  - `swap_delta_gib(before: dict[str, int], after: dict[str, int], counter: str, page_bytes: int) -> float | None`
  - `cpu_temperature_c() -> tuple[float | None, str | None]` (delegates to `v12.runtime_metrics.read_cpu_temperature_c`)
  - `class PidSampler: __init__(self, pid, interval_s=SAMPLE_INTERVAL_SECONDS, proc_root=PROC_ROOT)`, `.start() -> None`, `.stop() -> PidTelemetry`, `.readings() -> int`

- [ ] **Step 1: Write the failing test**

```python
class IdentityTests(unittest.TestCase):
    def test_the_proc_parsers_are_the_frozen_modules_functions(self):
        # object identity: two implementations would drift (design 4)
        self.assertIs(telemetry.parse_meminfo, run_clean_baseline.parse_meminfo)
        self.assertIs(telemetry.parse_vmstat, run_clean_baseline.parse_vmstat)
        self.assertIs(telemetry.parse_vmhwm, run_clean_baseline.parse_vmhwm)
        self.assertIs(telemetry.page_size, run_clean_baseline.page_size)

    def test_the_temperature_reader_is_the_existing_one(self):
        ...


class VmhwmTests(unittest.TestCase):
    def test_peak_rss_comes_from_vmhwm_not_a_vmrss_sample(self):
        # a fake /proc/<pid>/status carrying VmRSS far above VmHWM: the HWM wins
        # and the reading never consults VmRSS

    def test_peak_rss_is_taken_from_the_server_pid(self):
        # the sampler opens <proc_root>/<pid>/status and never the runner's

    def test_a_process_that_exits_before_the_first_reading_yields_absent_not_zero(self):
        self.assertIsNone(PidSampler(999999, proc_root=fake).stop().peak_rss_gib)

    def test_peak_rss_is_never_decreased_by_a_later_reading(self):
        # the HWM is monotonic; two readings 100 and 50 -> 100


class SwapDeltaTests(unittest.TestCase):
    def test_a_delta_is_pages_times_page_bytes(self):
        self.assertAlmostEqual(telemetry.swap_delta_gib({"pswpin": 0}, {"pswpin": 4096}, "pswpin", 4096),
                               4096 * 4096 / telemetry.GIBI, places=9)

    def test_an_absent_counter_yields_absent_not_zero(self):
        self.assertIsNone(telemetry.swap_delta_gib({}, {"pswpin": 10}, "pswpin", 4096))
        self.assertIsNone(telemetry.swap_delta_gib({"pswpin": 10}, {}, "pswpin", 4096))

    def test_a_counter_that_went_backwards_yields_absent_not_a_negative(self):
        # a reset is not a negative measurement, and it is not zero either
        self.assertIsNone(telemetry.swap_delta_gib({"pswpout": 900}, {"pswpout": 10}, "pswpout", 4096))

    def test_swap_out_is_recorded_although_it_is_never_a_verdict_input(self):
        # design 9.7 / R48: recorded, disclosed, never used for fits


class AvailableRamTests(unittest.TestCase):
    def test_available_ram_is_the_minimum_observed(self):
        ...

    def test_an_unreadable_meminfo_yields_absent_not_zero(self):
        # a fake proc_root with no meminfo: available_gib is None, not 0.0

    def test_a_kernel_that_does_not_report_memavailable_yields_absent_not_zero(self):
        ...


class TemperatureTests(unittest.TestCase):
    def test_temperature_is_absent_when_no_sensor_exists(self):
        # patches read_cpu_temperature_c -> (None, None); the reading is None, not 0.0

    def test_the_sensor_label_is_carried_beside_the_value(self):
        ...


class SamplerTests(unittest.TestCase):
    def test_the_sampler_stops_and_returns_without_leaking_a_thread(self):
        # threading.active_count() is back to its starting value

    def test_a_stop_without_a_start_raises_rather_than_reporting_absent_data(self):
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_capability_suite_telemetry.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'capability_suite.telemetry'`

- [ ] **Step 3: Implement the sampler**

Five rules the signature does not determine.

**`peak_rss_gib` is the server's `VmHWM`, never a sampled `VmRSS`.** §9.7: `VmHWM` is the kernel's own high-water mark, so a sample cannot miss the peak. The sampler calls `parse_vmhwm` on `<proc_root>/<pid>/status` on every tick and keeps the **maximum** (not the last) because the process can exit between the final tick and `stop()`, leaving the last successful reading as the only evidence. `None` — never `0.0` — when no reading ever succeeded.

**A missing measurement is absent, and so is an impossible one.** `swap_delta_gib` returns `None` when `counter` is absent from either snapshot, and `None` when `after < before`: a counter that went backwards is a reset, not a negative delta and not a zero one. This matters because §11's fit criterion divides by `peak_rss_gib` — a fabricated `0.0` would silently read as "no pressure", which is the R48 failure in a new costume.

**`available_ram_gib` is the minimum observed**, used as `available_ram_gib` in the artifact; the *pre-model* reading is taken by the runner (Task 7) through `available_gib()` and is a different quantity (§9.5's floor is a floor on the pre-run reading — R48's correction). `None` when the kernel never reported `MemAvailable`.

**`available_gib(proc_root)` is a thin wrapper** around `run_clean_baseline.available_gib(run_clean_baseline.parse_meminfo(run_clean_baseline.read_text(str(proc_root / "meminfo"))))`. `read_meminfo`/`read_vmstat` are the same wrapper shape. The reason they exist at all is the test `proc_root`; the reason they contain no parsing is the identity test in Step 1.

**`cpu_temperature_c()` delegates** to `v12.runtime_metrics.read_cpu_temperature_c` — the tree already has one hwmon/thermal discovery path, used by the Standard-100 runner. A `(None, None)` return is recorded as absent, never as `0.0`: §9.8 says thermal is a disclosure, so an absent disclosure is named as absent.

The thread is `daemon=True`, joins with a timeout of `max(1.0, interval_s * 5)`, and `stop()` raises `RuntimeError("sampler was not started")` if `start()` was never called — a silent summary of zero samples would look like a successful measurement.

`sample_count` is the number of completed ticks, recorded so a reader can tell a 3-hour measurement from a 3-tick one.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_capability_suite_telemetry.py`
Expected: `OK` (indicative 24 tests).

- [ ] **Step 5: Commit**

```bash
git add scripts/capability_suite/telemetry.py scripts/tests/test_capability_suite_telemetry.py
git commit -m "feat(capability): sample the server's VmHWM and the swap deltas by reusing the frozen parsers"
```

---

### Task 4: The per-item checkpoint, the resume key and the provenance merge

**Files:**
- Create: `scripts/capability_suite/checkpoint.py`
- Test: `scripts/tests/test_capability_suite_checkpoint.py`

**Interfaces:**
- Consumes, **by object identity**: `standard100.runner.completed_task_ids(path, manifest_digest, model_fingerprint, settings_fingerprint) -> set[str]`, `standard100.runner.repair_truncated_tail(path) -> bool`; `run_clean_baseline.atomic_write_json(path, payload) -> None`, `run_clean_baseline.merge_provenance(existing, entries) -> list`, `run_clean_baseline.sha256_of(path) -> str`; `standard100.data.canonical_json`.
- Produces:
  - `CHECKPOINT_NAME = "items.jsonl"`, `RUN_JSON_NAME = "run.json"`, `MODEL_JSON_NAME = "model.json"`, `RESOURCE_NAME = "resource.json"`, `RUN_MANIFEST_NAME = "manifest.json"`, `SERVER_LOG_NAME = "llama-server.log"`
  - `@dataclass(frozen=True) class ResumeKey` with `manifest_digest: str`, `model_fingerprint: str`, `settings_fingerprint: str`
  - `settings_fingerprint(settings: dict[str, Any]) -> str`
  - `append_record(path: Path, record: dict[str, Any]) -> None`
  - `load_jsonl(path: Path) -> list[dict[str, Any]]`
  - `completed_task_ids(path: Path, key: ResumeKey) -> set[str]`
  - `repair_truncated_tail(path: Path) -> bool`
  - `require_resumable(recorded: dict[str, Any], expected: dict[str, Any], *, what: str) -> None`
  - `resume_or_create(path: Path, expected: dict[str, Any], *, what: str) -> dict[str, Any]`
  - `write_json(path: Path, payload: dict[str, Any]) -> None`
  - `merge_model_provenance(existing: list[Any], entries: list[Any]) -> list[Any]`
  - `is_completed_record(record: dict[str, Any], key: ResumeKey) -> bool`

- [ ] **Step 1: Write the failing test**

```python
class DurabilityTests(unittest.TestCase):
    def test_a_record_is_flushed_and_fsynced_before_the_next_item_starts(self):
        # patch os.fsync: called once per append, with the checkpoint's descriptor

    def test_a_record_is_one_compact_json_line(self):
        # separators (",", ":") and a trailing newline; non-ASCII preserved

    def test_appending_creates_the_parent_directory(self):
        ...

    def test_an_enospc_write_leaves_the_previous_artifact_intact(self):
        # the failure surfaces as OSError; the file on disk is unchanged and no .tmp remains


class ResumeKeyTests(unittest.TestCase):
    def test_the_settings_fingerprint_is_the_canonical_json_sha256(self):
        self.assertEqual(checkpoint.settings_fingerprint({"b": 1, "a": 2}),
                         hashlib.sha256(b'{"a":2,"b":1}').hexdigest())

    def test_the_fingerprint_is_independent_of_key_order(self):
        ...

    def test_a_changed_item_count_changes_the_fingerprint(self):
        # the pilot's counts are settings, so 10 vs 60 is a different run


class CompletedTaskIdsTests(unittest.TestCase):
    def test_the_rule_is_the_standard_100_function(self):
        # the same file through both entry points gives the same set

    def test_a_matching_record_is_counted_complete(self):
        ...

    def test_a_record_with_a_different_settings_fingerprint_is_not_counted_complete(self):
        ...

    def test_a_record_with_a_different_manifest_digest_is_not_counted_complete(self):
        ...

    def test_a_record_with_a_different_model_fingerprint_is_not_counted_complete(self):
        ...

    def test_a_truncated_final_line_is_ignored_and_repairable(self):
        # completed_task_ids returns the intact prefix; repair_truncated_tail removes the tear
        # and a subsequent append leaves parseable JSONL

    def test_a_malformed_interior_line_fails_loudly(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            ...

    def test_a_duplicate_matching_record_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            ...

    def test_a_failed_record_counts_as_completed_so_it_is_not_retried_forever(self):
        # status "failed" is in the accepted set


class RefusalTests(unittest.TestCase):
    def test_a_differing_settings_fingerprint_is_refused_not_ignored(self):
        # the standard-100 rule silently ignores a foreign record; this must refuse
        with self.assertRaisesRegex(ValueError, "settings_fingerprint"):
            checkpoint.require_resumable({"settings_fingerprint": "old"}, {"settings_fingerprint": "new"},
                                        what="run")

    def test_a_differing_manifest_digest_is_refused(self):
        ...

    def test_a_differing_model_fingerprint_is_refused(self):
        ...

    def test_the_refusal_names_the_first_differing_key(self):
        ...

    def test_a_matching_record_resumes_rather_than_raising(self):
        self.assertEqual(checkpoint.resume_or_create(path, expected, what="model"), expected)

    def test_an_existing_file_that_does_not_match_is_never_overwritten(self):
        # resume_or_create raises and the file's bytes are unchanged


class ProvenanceTests(unittest.TestCase):
    def test_a_subset_write_does_not_truncate_another_models_provenance(self):
        # R50: existing 3 models, entries 1 -> 3 remain, the requested one updated

    def test_the_merge_rule_is_the_clean_baseline_function(self):
        ...

    def test_provenance_is_ordered_by_model_file(self):
        ...

    def test_a_write_is_atomic_and_leaves_no_temporary_behind(self):
        # no sibling *.tmp after success, and none after a failure


class JsonlTests(unittest.TestCase):
    def test_an_absent_file_is_an_empty_list_not_an_error(self):
        self.assertEqual(checkpoint.load_jsonl(Path("/nonexistent")), [])

    def test_a_malformed_line_is_skipped_by_load_jsonl_but_never_by_completed_task_ids(self):
        # the two functions have deliberately different strictness
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_capability_suite_checkpoint.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'capability_suite.checkpoint'`

- [ ] **Step 3: Implement the checkpoint**

`append_record` is §9.4's first requirement, verbatim: open in `"a"`, write one compact JSON line, `flush()`, then `os.fsync(stream.fileno())`, all inside the `with` so the descriptor is valid. Fsync-per-item is what makes "a crash at hour 19" cost one item and not the model.

`completed_task_ids(path, key)` — **delegate**, do not reimplement: `return _completed(path, key.manifest_digest, key.model_fingerprint, key.settings_fingerprint)`. The imported function already tolerates a torn final line, refuses a corrupt interior line naming its line number, rejects a duplicate `task_id`, and accepts `status in ("generated", "failed")`. Reimplementing it is the §4 anti-goal; the identity of the rule is pinned by the test that runs one file through both entry points.

`require_resumable(recorded, expected, *, what)` — the half Standard-100 gets from its `model.json` comparison, and the reason `completed_task_ids` alone is not sufficient: a record whose fingerprint differs is **silently not counted** by that function. Silence is what §9.4 forbids, so this function walks `expected`'s keys in a fixed order (`manifest_digest`, `model_fingerprint`, `settings_fingerprint`, then the recorded settings), compares each against `recorded`, and raises `ValueError(f"Cannot resume {what}: {key} differs from the saved run")` on the first difference. This is the test-facing difference between "ignored" and "refused", and it is Review Focus #2's pin.

`resume_or_create(path, expected, *, what)` — if the file is absent, `write_json(path, expected)` and return `expected`; if present, `json.loads` it (raising on unparseable text, never treating it as absent — R49), `require_resumable`, and return the **recorded** payload so the caller keeps whatever the original run recorded. It never rewrites on the resume path, so a resumed run cannot silently change its own identity.

`settings_fingerprint(settings) = sha256(canonical_json(settings)).hexdigest()` using `standard100.data.canonical_json` — the tree's one canonicalisation, and `sort_keys=True` is what makes it order-independent.

`write_json` and `merge_model_provenance` both delegate to `run_clean_baseline` (one atomic-write rule, one merge rule — R50). `merge_model_provenance` adds nothing: it is a named re-export with the docstring naming R50, so a reader cannot mistake the merge for a replace.

`load_jsonl` is deliberately lenient (it skips a malformed line) and is documented as such, because it is used for reading *summaries*; `completed_task_ids` is deliberately strict, because it decides what not to re-measure. The two strictness levels are pinned by a test so nobody "fixes" one into the other.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_capability_suite_checkpoint.py`
Expected: `OK` (indicative 30 tests).

- [ ] **Step 5: Commit**

```bash
git add scripts/capability_suite/checkpoint.py scripts/tests/test_capability_suite_checkpoint.py
git commit -m "feat(capability): checkpoint per item, refuse a mixed resume, merge provenance"
```

---

### Task 5: The scoring seam — MMLU-Pro scored, IFEval and BFCL deliberately not

> **Revision 2026-10-16 (binding, owner).** This task **grows to implement MMLU-Pro scoring** so the
> pilot returns one real capability number alongside cost. IFEval's 25 checkers and BFCL's
> name/required-parameter/normalised-value matching stay **out of 2B**: a partial version of either is
> wrong in both directions while looking measured. The plan's original `SCORER_VERSION =
> "capability-suite-unscored-v0"` and its "every suite is unscored" tests are **superseded**. Task 5
> now owns **both** version constants, which is what closes Task 2's Review-Finding #4 (R58): Task 2's
> two literals are deleted and imported from here.

**Files:**
- Create: `scripts/capability_suite/scoring.py`
- Modify: `scripts/fetch_capability_suite_data.py` (delete its two version literals; import them from here)
- Test: `scripts/tests/test_capability_suite_scoring.py`

**Interfaces:**
- Consumes, **by import, never by reimplementation**: `standard100.scoring.parse_choice(text, labels)` — the tree's one choice-letter extractor; `dashboard.stats.chance_corrected_score(correct, n, num_choices)` — the tree's one chance-correction (§5.1). Both are local, stdlib-only modules; the "standard library only" constraint forbids third-party dependencies, not the project's own modules (Task 3 already imports `run_clean_baseline` by the same rule). It must **not** import `engine`, so the seam is usable without a server.
- Produces:
  - `SCORER_VERSION = "capability-suite-mmlu-pro-v1"`, `CHECKER_VERSION = "capability-suite-checkers-v0"`
  - `UNSCORED_FAILURE_TYPE = "awaiting_scorer"`, `MMLU_PRO_NUM_CHOICES = 10`, `MMLU_PRO_CHOICES = tuple("ABCDEFGHIJ")`
  - `TOOL_PARSE_MODES: tuple[str, ...] = ("native", "fallback", "none")`
  - `UNSCORED: dict[str, Any]` — the exactly-four-key dict below
  - `Scorer = Callable[[dict[str, Any], str], dict[str, Any]]`
  - `SCORERS: dict[str, Scorer]` — one entry per suite in `SUITES`
  - `score_item(suite: str, task: dict[str, Any], response: str) -> dict[str, Any]`
  - `is_scored(suite: str) -> bool`
  - `mmlu_pro_summary(records: list[dict[str, Any]]) -> dict[str, Any]`
  - `artifact_marker() -> dict[str, Any]`

**The boundary, stated as a rule the implementation must obey.** The returned dict is *exactly* the four keys `{"correct", "parsed_answer", "expected_answer", "failure_type"}`, mirroring `standard100.scoring.score_task`'s shape so the §10 plan swaps callables and changes nothing else.

- **MMLU-Pro is scored** (§10.2): the answer letter is extracted with `parse_choice(response, MMLU_PRO_CHOICES)`, compared to the task's gold letter (Task 1's `data.materialize_tasks` exposes `answer_index` as a letter), giving `correct: True | False`. An extraction failure is a **failure, not an exclusion** (§5.5): `correct: False`, `parsed_answer: None`, `failure_type: "unparseable_answer"` — the vocabulary `standard100.scoring.score_task` already uses. `expected_answer` carries the gold letter.
- **IFEval and BFCL return** exactly `{"correct": None, "parsed_answer": None, "expected_answer": None, "failure_type": UNSCORED_FAILURE_TYPE}`. `correct` is `None`, never `False` and never `0`: a `False` would be a scoring claim no checker supports, and `0` a measurement never taken (the Global Constraint). `UNSCORED` is that dict; `SCORERS` maps every name in `manifest.SUITES` to either the MMLU-Pro scorer or a no-op returning `dict(UNSCORED)`.
- `is_scored(suite)` is `True` for `"mmlu_pro"` and `False` for `"ifeval"`/`"bfcl"`. `score_item` and `is_scored` raise `ValueError` for a suite outside `SCORERS` — a typo must not silently score nothing.
- `mmlu_pro_summary(records)` is §10.2's aggregate and the pilot's one capability number. Over records whose `suite == "mmlu_pro"` and whose `status` is in `("generated", "failed")`, it returns `{"n", "correct", "raw_rate", "chance_corrected", "extraction_failures", "unscored"}`: `correct` counts `correct is True`; a failed or unparseable item counts as **wrong** (§5.5) but is counted separately; `raw_rate = correct / n`; `chance_corrected = chance_corrected_score(correct, n, MMLU_PRO_NUM_CHOICES)` — §6.2's `num_choices = 10`, the existing lock-tested function used unchanged. `extraction_failures` counts `failure_type == "unparseable_answer"` (§10.2's own reliability record for this protocol). `unscored` counts `correct is None`, so an unscored item can never be silently folded in as wrong. `n == 0` yields `None` for both rates, never `0`. The function is pure and order-independent.
- `artifact_marker()` returns `{"scored": <every suite in SUITES is scored — False here>, "scored_suites": ["mmlu_pro"], "unscored_suites": ["ifeval", "bfcl"], "scorer_version": SCORER_VERSION, "checker_version": CHECKER_VERSION}`, and is written into every `model.json` and `resource.json`. **The per-suite lists are the reason the marker is not one boolean:** with MMLU-Pro scored, `"scored": False` alone would hide the one number the pilot exists to produce, and `"scored": True` would claim two checkers this plan does not have. A downstream reader can compute an MMLU-Pro accuracy *and* see that IFEval and BFCL have none.

- [ ] **Step 1: Write the failing test**

```python
class SeamTests(unittest.TestCase):
    def test_ifeval_and_bfcl_items_are_unscored_not_wrong(self):
        for suite in ("ifeval", "bfcl"):
            self.assertIsNone(scoring.score_item(suite, {"id": "x"}, "some response")["correct"])

    def test_an_unscored_value_is_none_never_zero(self):
        result = scoring.score_item("bfcl", {}, "I")
        self.assertIsNone(result["correct"])
        self.assertIsNot(result["correct"], 0)
        self.assertIsNot(result["correct"], False)

    def test_a_mmlu_pro_letter_matching_the_gold_is_correct(self):
        # design 10.2: correct == 1 when the extracted letter equals answer_index (as a letter)
        result = scoring.score_item("mmlu_pro", {"gold": "I"}, "The answer is I")
        self.assertIs(result["correct"], True)
        self.assertEqual(result["parsed_answer"], "I")
        self.assertEqual(result["expected_answer"], "I")
        self.assertIsNone(result["failure_type"])

    def test_a_mmlu_pro_letter_differing_from_the_gold_is_wrong(self):
        result = scoring.score_item("mmlu_pro", {"gold": "I"}, "B")
        self.assertIs(result["correct"], False)
        self.assertEqual(result["parsed_answer"], "B")
        self.assertEqual(result["expected_answer"], "I")

    def test_a_mmlu_pro_output_with_no_letter_is_a_failure_not_an_exclusion(self):
        # design 5.5 / 10.2: extraction failure is a failure, not a dropped item
        result = scoring.score_item("mmlu_pro", {"gold": "I"}, "I am not sure.")
        self.assertIs(result["correct"], False)
        self.assertIsNone(result["parsed_answer"])
        self.assertEqual(result["failure_type"], "unparseable_answer")

    def test_the_mmlu_pro_letter_parser_is_the_standard_100_one(self):
        # object identity: a second choice parser would drift (design 4)
        self.assertIs(scoring.parse_choice, standard100_scoring.parse_choice)

    def test_the_chance_correction_is_the_existing_function(self):
        # design 5.1 / 6.2: one chance-correction in the tree
        self.assertIs(scoring.chance_corrected_score, stats.chance_corrected_score)

    def test_the_registry_covers_exactly_the_three_suites(self):
        self.assertEqual(sorted(scoring.SCORERS), sorted(manifest.SUITES))

    def test_an_unknown_suite_raises_rather_than_scoring_nothing(self):
        with self.assertRaises(ValueError):
            scoring.score_item("gpqa", {}, "x")
        with self.assertRaises(ValueError):
            scoring.is_scored("gpqa")

    def test_only_mmlu_pro_is_scored(self):
        self.assertTrue(scoring.is_scored("mmlu_pro"))
        self.assertFalse(scoring.is_scored("ifeval"))
        self.assertFalse(scoring.is_scored("bfcl"))

    def test_the_return_shape_is_the_standard_100_shape(self):
        # the same four keys standard100.scoring.score_task returns, for every suite

    def test_the_seam_does_not_compute_tool_parse_mode(self):
        # acquisition is engine.py's; a scorer that guessed it would be a second implementation
        self.assertNotIn("tool_parse_mode", scoring.score_item("bfcl", {}, "x"))

    def test_the_scorer_takes_no_status_and_so_cannot_judge_a_failure(self):
        # a failed item is the runner's, recorded False with its own failure_type (R49)
        import inspect
        self.assertEqual(list(inspect.signature(scoring.score_item).parameters),
                         ["suite", "task", "response"])

    def test_a_failed_item_and_an_unscored_item_get_different_reasons(self):
        self.assertNotEqual(scoring.UNSCORED_FAILURE_TYPE, "generation_error")
        self.assertNotEqual(scoring.UNSCORED_FAILURE_TYPE, "requires_sandbox_score")
        self.assertNotEqual(scoring.UNSCORED_FAILURE_TYPE, "unparseable_answer")


class SummaryTests(unittest.TestCase):
    def test_the_summary_applies_the_ten_choice_chance_correction(self):
        # 8 correct of 10 at 10 choices -> (0.8 - 0.1) / 0.9 * 100 == 77.78
        records = [{"suite": "mmlu_pro", "status": "generated", "correct": index < 8,
                    "failure_type": None} for index in range(10)]
        summary = scoring.mmlu_pro_summary(records)
        self.assertEqual(summary["n"], 10)
        self.assertEqual(summary["correct"], 8)
        self.assertAlmostEqual(summary["raw_rate"], 0.8, places=6)
        self.assertAlmostEqual(summary["chance_corrected"], 77.78, places=2)

    def test_a_failed_item_counts_as_wrong_and_is_counted_separately(self):
        # design 5.5: failures stay visible and do not vanish from n
        ...

    def test_an_unscored_record_is_never_folded_in_as_wrong(self):
        # correct None is counted under "unscored", never under "correct" and never as a failure
        ...

    def test_only_mmlu_pro_records_are_summarised(self):
        ...

    def test_no_records_yields_absent_rates_not_zero(self):
        summary = scoring.mmlu_pro_summary([])
        self.assertEqual(summary["n"], 0)
        self.assertIsNone(summary["raw_rate"])
        self.assertIsNone(summary["chance_corrected"])


class MarkerTests(unittest.TestCase):
    def test_the_artifact_marker_declares_the_run_not_fully_scored(self):
        self.assertFalse(scoring.artifact_marker()["scored"])

    def test_the_marker_names_the_scored_and_the_unscored_suites(self):
        marker = scoring.artifact_marker()
        self.assertEqual(marker["scored_suites"], ["mmlu_pro"])
        self.assertEqual(sorted(marker["unscored_suites"]), ["bfcl", "ifeval"])

    def test_the_marker_carries_both_versions(self):
        marker = scoring.artifact_marker()
        self.assertEqual(marker["scorer_version"], scoring.SCORER_VERSION)
        self.assertEqual(marker["checker_version"], scoring.CHECKER_VERSION)


class DigestTests(unittest.TestCase):
    def test_the_scorer_version_is_part_of_the_suite_digest(self):
        # bump SCORER_VERSION -> a different comparable_group (design 6.1's checker rule)

    def test_the_checker_version_is_part_of_the_suite_digest(self):
        ...

    def test_the_fetch_scripts_version_literals_are_gone(self):
        # the two values have exactly one home (Task 2 review finding #4 / R58)
        # no module-level SCORER_VERSION or CHECKER_VERSION survives in fetch_capability_suite_data
        # and the fetch resolves them from scoring
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_capability_suite_scoring.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'capability_suite.scoring'`

- [ ] **Step 3: Implement the scorer, the summary and the marker**

Three things the signatures do not determine.

**MMLU-Pro's scorer is three lines and reuses both existing rules.** `parse_choice(response, MMLU_PRO_CHOICES)` for the letter (`standard100.scoring.parse_choice` — one choice parser in the tree), `task["gold"]` for the expected letter (Task 1 already exposes the index as a letter), and the comparison for `correct`. The one judgement it encodes is §5.5's: an unparseable response is `correct: False` with `failure_type: "unparseable_answer"`, **not** a dropped item — dropping it would silently raise the score by removing the model's worst behaviour, which is the §4 anti-goal.

**`mmlu_pro_summary` is §10.2's aggregate and nothing else.** It must not invent a second denominator: `n` is the count of mmlu_pro records with a durable status, `correct` is `correct is True`, and the correction is `chance_corrected_score(correct, n, 10)` — §6.2's `num_choices = 10` and the existing lock-tested function, unchanged. `extraction_failures` and `unscored` are separate counters precisely so that neither cause can be folded into the other: §10.2 makes the extraction-failure rate its own reliability record for this protocol, and a `correct: None` item is not a wrong answer.

**The docstring is still the deliverable for what is *not* here.** It must state what the §10 plan replaces (`SCORERS`'s two no-op entries and `SCORER_VERSION`), what it may not touch (`score_item`'s signature, the four-key return shape, `artifact_marker`), and the two facts a partially-implemented scorer would get wrong:

- **A partially-correct BFCL matcher is worse than none.** §6.3's matching is name + required-parameter + normalised value against `possible_answer/`'s acceptable-value lists, which the frozen items now carry as `ground_truth` (Task 2). A substring approximation accepts `get_weather` for `get_weather_forecast` and rejects `"Paris"` for `"paris"`; both are wrong, and either would put a wrong number on a page that claims to be measured. The seam therefore returns `None` until the matcher exists, so the *absence* is visible.
- **`correct: False` for a transport failure is the runner's, not the scorer's.** §5.5's failures-count-as-wrong is a property of generation; `engine.run_one_item` writes `status: "failed"`, `correct: False`, `failure_type` naming the transport cause, and never calls `score_item`. `checkpoint.completed_task_ids` accepts both `"generated"` and `"failed"`, so a failure is durable and is not retried forever. Three states, three reasons: `False` (failed, runner's), `False` + `unparseable_answer` (generated, scorer's), `None` + `awaiting_scorer` (generated, no checker exists), `None` + `requires_sandbox_score` (Standard-100's marker, a different cause and a different protocol).

`SCORER_VERSION` and `CHECKER_VERSION` are recorded in the frozen manifest and inside `suite_digest`, so a scorer or checker change is a **new protocol** (§6.1) — the §10 plan must bump them, and the two digest tests hold it to that. `CHECKER_VERSION` lives here, not in `manifest.py`: Task 1 shipped without it and adding a second home is how a version silently stops matching. Both constants are *deleted* from `scripts/fetch_capability_suite_data.py`, which imports them from this module in `main` — the single-home rule Task 2's review demanded.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_capability_suite_scoring.py`
Expected: `OK`. Then re-run the fetch's own tests, which the literal removal touches:
`python3 scripts/tests/test_fetch_capability_suite_data.py` must still be `OK` with no assertion weakened.

- [ ] **Step 5: Commit**

```bash
git add scripts/capability_suite/scoring.py scripts/tests/test_capability_suite_scoring.py \
        scripts/fetch_capability_suite_data.py scripts/tests/test_fetch_capability_suite_data.py
git commit -m "feat(capability): score MMLU-Pro, and leave IFEval and BFCL visibly unscored"
```

---

### Task 6: The server session and one model's three suites

**Files:**
- Create: `scripts/capability_suite/server.py`
- Create: `scripts/capability_suite/engine.py`
- Modify: `scripts/standard100/worker.py` (three additive keys only)
- Test: `scripts/tests/test_capability_suite_engine.py` (append two tests to `scripts/tests/test_standard100.py`)

**Interfaces:**
- Consumes: `external_benchmark_runner.llama_binary(name) -> Path`, `.reserve_port() -> int`, `.wait_for_server(port, process, timeout=180.0) -> None`, `.llama_server_command(model, alias, port, context, threads) -> list[str]`, `.model_id(path) -> str`; `standard100.worker.build_chat_request(task, model_alias) -> dict[str, Any]`, `.generate_one(base_url, task, timeout_seconds, model_alias="standard100") -> dict[str, Any]`; `loop_detection.OutputLoopDetector`, `loop_detection.LoopMatch`; `capability_suite.telemetry.PidSampler`, `.cpu_temperature_c`; `capability_suite.checkpoint.append_record`, `.settings_fingerprint`, `.ResumeKey`; `capability_suite.scoring.score_item`, `.artifact_marker`, `.UNSCORED_FAILURE_TYPE`; `capability_suite.data.materialize_tasks`, `.suite_tasks`.
- Produces `server.py`:
  - `DEFAULT_LOAD_MODE = "auto"`, `JINJA_FLAG = "--jinja"`, `LOAD_MODE_FLAG = "-lm"`, `SAMPLING_FLAGS = {"temperature": "--temp", "top_p": "--top-p", "top_k": "--top-k", "repetition_penalty": "--repeat-penalty"}`
  - `llama_server_command(model: Path, alias: str, port: int, context: int, threads: int, *, cache_prompt: bool = True, load_mode: str = DEFAULT_LOAD_MODE, sampling: dict[str, Any] | None = None) -> list[str]`
  - `class ServerSession` with `__init__(self, model: Path, alias: str, port: int, context: int, threads: int, log_path: Path, *, cache_prompt: bool = True, load_mode: str = DEFAULT_LOAD_MODE, sampling: dict[str, Any] | None = None)`, `start() -> None`, `stop() -> None`, `restart() -> None`, `base_url -> str` (property), `pid -> int` (property), `argv -> list[str]` (property), `settings() -> dict[str, Any]`
- Produces `engine.py`:
  - `TOOL_FALLBACK_VERSION = "tool-fallback-json-v1"`
  - `parse_tool_calls(content: str) -> list[dict[str, Any]] | None`
  - `tool_parse_mode(native: Any, fallback: Any) -> str`
  - `cap_hit(record: dict[str, Any], output_token_cap: int) -> bool`
  - `loop_detected(response: str) -> dict[str, Any]`
  - `run_one_item(session: ServerSession, task: dict[str, Any], *, timeout_seconds: int, model_alias: str, checkpoint_path: Path, key: ResumeKey, run_id: str) -> dict[str, Any]`
  - `run_one_model(model: Path, tasks: list[dict[str, Any]], run_dir: Path, settings: dict[str, Any], key: ResumeKey, run_id: str, *, consecutive_failure_limit: int, progress: Callable[[str], None] = print) -> dict[str, Any]`

- [ ] **Step 1: Write the failing test**

Append to `scripts/tests/test_standard100.py` — **additions only, no existing assertion touched**:

```python
class CapabilityAdditionsTests(unittest.TestCase):
    def test_a_task_without_tools_and_without_a_cap_produces_the_standard_100_body(self):
        # the request for a plain practical task equals the exact dict the old builder produced:
        # {"model", "messages", "temperature": 0, "seed": 42, "top_p": 1, "max_tokens": 384,
        #  "stream": False, "timings_per_token": True} and nothing else

    def test_generate_one_still_returns_the_standard_100_keys(self):
        # response / prompt_tokens / generation_tokens_per_second are unchanged, and the two
        # new keys (tool_calls, finish_reason) are None for a content-only response

    def test_a_task_with_a_sampling_override_rewrites_only_the_frozen_sampling_keys(self):
        # temperature/top_p take the override's values; every other key, and the key set itself,
        # stay the frozen body's — and a task without "sampling" is byte-identical (R64)
```

`scripts/tests/test_capability_suite_engine.py`:

```python
class CommandTests(unittest.TestCase):
    def test_the_command_extends_the_existing_builder(self):
        # external.llama_server_command(...) is a prefix of the returned list

    def test_the_recorded_argv_contains_every_frozen_profile_flag(self):
        argv = server.llama_server_command(model, "m", 8080, 4096, 4)
        for flag, value in (("-t", "4"), ("-ngl", "0"), ("-c", "4096"), ("--parallel", "1"),
                            ("--temp", "0"), ("--seed", "42"), ("--reasoning", "off"),
                            ("--jinja", None), ("-lm", "auto")):
            self.assertIn(flag, argv)
            if value is not None:
                self.assertEqual(argv[argv.index(flag) + 1], value)

    def test_cache_prompt_is_on_by_default_and_off_only_on_request(self):
        self.assertNotIn("--no-cache-prompt", server.llama_server_command(model, "m", 1, 4096, 4))
        self.assertIn("--no-cache-prompt",
                      server.llama_server_command(model, "m", 1, 4096, 4, cache_prompt=False))

    def test_the_never_exists_no_mmap_flag_is_not_passed(self):
        # build 11200 rejects --no-mmap (measured); the load mode is -lm
        self.assertNotIn("--no-mmap", server.llama_server_command(model, "m", 1, 4096, 4))

    def test_a_sampling_override_replaces_the_temperature_and_never_duplicates_it(self):
        # R64: a second --temp would make the recorded argv ambiguous
        argv = server.llama_server_command(model, "m", 1, 4096, 4,
                                           sampling={"temperature": 0.1, "top_k": 50,
                                                     "repetition_penalty": 1.05})
        self.assertEqual(argv.count("--temp"), 1)
        self.assertEqual(argv[argv.index("--temp") + 1], "0.1")
        self.assertEqual(argv[argv.index("--top-k") + 1], "50")
        self.assertEqual(argv[argv.index("--repeat-penalty") + 1], "1.05")

    def test_no_sampling_override_leaves_the_frozen_argv_untouched(self):
        # exactly one --temp at the frozen 0, and neither extra flag present
        argv = server.llama_server_command(model, "m", 1, 4096, 4)
        self.assertEqual(argv.count("--temp"), 1)
        self.assertEqual(argv[argv.index("--temp") + 1], "0")
        self.assertNotIn("--top-k", argv)
        self.assertNotIn("--repeat-penalty", argv)

    def test_the_sampling_override_is_recorded_in_the_settings(self):
        # design 9.3 / 9.7: the settings block states what actually ran
        ...


class ServerSettingsTests(unittest.TestCase):
    def test_the_recorded_settings_block_is_the_argv_verbatim(self):
        # design 9.7/9.3: "copied verbatim, never paraphrased"
        self.assertEqual(session.settings()["argv"], session.argv)


class ToolAcquisitionTests(unittest.TestCase):
    def test_a_native_tool_call_is_recorded_as_native(self):
        self.assertEqual(engine.tool_parse_mode([{"id": "x"}], None), "native")

    def test_a_content_embedded_tool_call_is_recorded_as_fallback(self):
        parsed = engine.parse_tool_calls('```json\n{"name": "get_weather", "arguments": {"city": "Paris"}}\n```')
        self.assertEqual(parsed[0]["function"]["name"], "get_weather")
        self.assertEqual(engine.tool_parse_mode(None, parsed), "fallback")

    def test_a_tool_call_tag_is_parsed_as_a_fallback(self):
        # <tool_call>{"name": ..., "arguments": {...}}</tool_call>

    def test_ordinary_prose_is_not_guessed_into_a_tool_call(self):
        self.assertIsNone(engine.parse_tool_calls("The answer is 42."))
        self.assertEqual(engine.tool_parse_mode(None, None), "none")

    def test_prose_that_merely_contains_a_json_object_without_a_name_is_none(self):
        self.assertIsNone(engine.parse_tool_calls('{"city": "Paris"}'))

    def test_the_three_modes_are_exactly_the_designs_set(self):
        self.assertEqual(scoring.TOOL_PARSE_MODES, ("native", "fallback", "none"))


class ItemRecordTests(unittest.TestCase):
    def test_the_item_record_carries_every_field_the_design_lists(self):
        # design 9.4: task_id, suite, status, response, correct, failure_type, elapsed_seconds,
        # prompt_tokens, completion_tokens, prompt_tokens_per_second,
        # generation_tokens_per_second, tool_parse_mode, manifest_digest, model_fingerprint,
        # settings_fingerprint, run_id -- plus the recorded additions

    def test_a_generated_item_is_unscored_and_a_failed_one_is_wrong(self):
        # generated -> correct None, failure_type await_scorer
        # failed    -> correct False, failure_type naming the transport cause

    def test_a_cap_hit_is_recorded_and_counted_as_a_failure(self):
        # finish_reason "length" at the cap -> cap_hit True and correct False

    def test_a_cap_hit_is_never_retried(self):
        # the item is appended once and appears once in the checkpoint

    def test_the_loop_detector_is_recorded_as_detected_never_as_stopped(self):
        record = engine.run_one_item(...)  # with a looping response
        self.assertTrue(record["loop_detected"])
        self.assertNotIn("loop_stopped", record)

    def test_a_hung_request_is_recorded_as_a_failure_and_the_server_is_restarted(self):
        # patched generate_one raises RuntimeError("timed out")
        session.restart.assert_called_once()

    def test_a_failed_item_is_recorded_before_the_server_restarts(self):
        # the checkpoint line is on disk by the time restart() is called

    def test_the_item_record_carries_the_run_id_and_the_three_fingerprints(self):
        ...

    def test_cache_n_is_recorded_from_the_timings_block(self):
        # design 7's prompt-caching audit needs it; measured present on build 11200


class SuiteOrderTests(unittest.TestCase):
    def test_the_suites_run_in_the_design_order(self):
        # design 9.3: IFEval, then MMLU-Pro, then BFCL -- asserted from the checkpoint order

    def test_a_failure_in_one_suite_does_not_stop_the_next_suite(self):
        # a transport failure on an ifeval item leaves mmlu_pro items generated


class ModelBlockTests(unittest.TestCase):
    def test_the_model_block_records_the_telemetry_from_the_first_item(self):
        # telemetry.start() is called before the first item, not after preflight

    def test_a_model_whose_items_are_all_resumed_reports_them_without_measuring(self):
        ...

    def test_consecutive_failures_abort_the_model_and_leave_the_rest_visible(self):
        # limit 3, 3 failures -> status aborted_after_failures, 3 records, the reason recorded

    def test_a_success_resets_the_consecutive_failure_counter(self):
        ...

    def test_the_model_block_never_drops_a_failed_item(self):
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_capability_suite_engine.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'capability_suite.server'`

- [ ] **Step 3: Implement the session and the item loop**

**The command.** `llama_server_command` **calls** `external.llama_server_command(model, alias, port, context, threads)` and appends `--jinja`, `-lm <load_mode>` and, only when `cache_prompt` is false, `--no-cache-prompt`. One base argv builder, one extension. It must **not** pass `--tools` (that enables the server's built-in agent tools, a different feature — resolution 10) and must **not** pass `--no-mmap` (build 11200 rejects it — resolution 9). `ServerSession.argv` returns that list and `ServerSession.settings()` returns `{"argv": argv, "threads":…, "context":…, "ngl": 0, "parallel": 1, "temperature": 0, "seed": 42, "reasoning": "off", "jinja": True, "cache_prompt": cache_prompt, "load_mode": load_mode, "host": "127.0.0.1", "port": port, "alias": alias}`; the test asserts `settings()["argv"] == argv` so the recorded settings can never drift from what ran.

**The per-model sampling override (R64, authorized by the binding 2026-10-16 revision note).** Jamba and LFM2.5 must be re-tested with Liquid's corrected sampling (`temp 0.1, top_k 50, repetition_penalty 1.05`) so the re-test is a controlled change and not a re-roll. The plan's original seam could not express this — `external.llama_server_command` hardcodes `--temp 0` and `build_chat_request` hardcodes `"temperature": 0` — so this is the plan defect the revision note told us to fix before Task 6. The fix, in three parts, one dict:

1. `sampling` is a dict keyed by the four names in `SAMPLING_FLAGS`. When it is not `None`, `llama_server_command` **replaces the value** of the base builder's `--temp` in place (never appends a second `--temp` — a duplicated flag would make the recorded argv ambiguous) and appends `--top-p`/`--top-k`/`--repeat-penalty` for whichever of those keys the dict names.
2. `build_chat_request` rewrites **only the two sampling keys the frozen body already carries** — `temperature` and `top_p` — from `task["sampling"]`. It must not introduce body keys the build has not been verified to accept, and it must not omit `seed` (a reproducible seed still matters at a non-zero temperature). Because the body and the argv state the same value, it does not matter which layer wins.
3. `ServerSession.settings()` records `"sampling": sampling` verbatim, and `run_one_model` injects `{**task, "sampling": settings["sampling"]}` into each item when the override is present, so **the request actually sent** is the recorded one. A task without `sampling` produces a byte-identical Standard-100 body and an argv with no added flags — pinned by tests in both directions.

Task 7 owns the override *table* (keyed by the model file, with §20's values) and the per-model effective settings; Task 6 owns only that the seam can express, apply and record one.

**The three additive keys in `standard100/worker.py`.** `build_chat_request` gains two conditionals: `if task.get("tools"): body["tools"] = task["tools"]` and `body["tool_choice"] = task.get("tool_choice", "auto")`; and `body["max_tokens"] = task.get("output_token_cap") or OUTPUT_TOKEN_CAPS.get(category, 384)`. `generate_one` adds `"tool_calls": message.get("tool_calls")` and `"finish_reason": choices[0].get("finish_reason")`. Every one is inert for Standard-100 because no task carries `tools` or `output_token_cap` and the returned key set is never asserted; the appended test asserts the exact Standard-100 body, so an accidental change to the frozen path fails immediately.

**The item loop.** `run_one_item` runs the three suites' items in `data.materialize_tasks` order (IFEval, MMLU-Pro, BFCL — §9.3), and for each item:
1. `worker.generate_one(session.base_url, task, timeout_seconds, model_alias)`; on any exception, build the failure record and go to step 4.
2. On success: `tool_calls = generated["tool_calls"]`; when it is not a non-empty list and the task carries `tools`, `fallback = parse_tool_calls(generated["response"])`; `mode = tool_parse_mode(tool_calls, fallback)`. `parse_tool_calls` accepts exactly two shapes — a fenced ```` ```json ```` block and a `<tool_call>…</tool_call>` tag — each holding an object with a `name` key; anything else is `None`, because a guess would be recorded as a measurement.
3. `score = scoring.score_item(task["suite"], task, response)` — `(None, awaiting_scorer)`. Then `cap = cap_hit(...)`: `finish_reason == "length" and completion_tokens >= output_token_cap`. A cap hit is recorded and is a **failure** (§7, §5.5), never retried (§9.4: one failure is one failure).
4. Build the record with §9.4's sixteen fields plus the recorded additions and their reasons: `stratum` (per-stratum rendering, §9.2), `cache_n` (§7's caching audit — measured present on build 11200), `loop_detected`/`loop_excerpt` (§10.6's reliability panel, honestly labelled after resolution 12), `cap_hit` (§7), `finish_reason`, `output_token_cap`, and `error` (Standard-100's field) for a failure.
5. `checkpoint.append_record(checkpoint_path, record)` — append and `fsync` **before** anything else happens, including a server restart (Review Focus #4: the restart must not be able to lose the record).
6. Only then `session.restart()` on a transport failure. The loop detector is `detector = OutputLoopDetector(); detector.feed(generated["response"].encode("utf-8")); match = detector.match` — one implementation, used post-hoc.

`run_one_model` starts the `PidSampler` **before the first item** (§9.7: "recorded from the first item"), reads `cpu_temperature_c()` for `cpu_temp_start_c` before `session.start()`, iterates the pending items, and on `stop()` records `cpu_temp_end_c`, the sampler's `PidTelemetry`, `items_completed`/`items_failed`, `wall_seconds` from a monotonic clock, `max_context_used_tokens = max(prompt_tokens + completion_tokens)` over the items, `cooldown_seconds`, `scoring.artifact_marker()`, and `server_settings`. A missing measurement is `None`. It writes `model.json` (`model_id`, `model_file`, `model_path`, `model_sha256`, `manifest_digest`, `settings_fingerprint`, `run_id`, `scorer`/`checker` versions) and `resource.json` through `checkpoint.write_json`, and returns the model block. `status` is `"completed"`, `"partial"`, `"failed"` or `"aborted_after_failures"`, and every one of them keeps its items.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_capability_suite_engine.py`, then
`PYTHONPATH=/home/conan/laptop-model-bench python3 scripts/tests/test_standard100.py`
Expected: both `OK`; `test_standard100.py` at 20 baseline tests plus 2, with no baseline assertion changed.

- [ ] **Step 5: Commit**

```bash
git add scripts/capability_suite/server.py scripts/capability_suite/engine.py \
        scripts/standard100/worker.py scripts/tests/test_capability_suite_engine.py \
        scripts/tests/test_standard100.py
git commit -m "feat(capability): run one model's three suites with tool acquisition and telemetry"
```

---

### Task 7: The sweep — preflight, contention, split hashing, abort rules, identity and the printed plan

**Files:**
- Create: `scripts/capability_suite/report.py`
- Create: `scripts/capability_suite/runner.py`
- Test: `scripts/tests/test_capability_suite_report.py`, `scripts/tests/test_capability_suite_runner.py`

**Interfaces:**
- Consumes: Tasks 1–6; `dashboard.identity.mint_run_id(suite_digest, settings_digest, recorded)`, `.read_run_identities(protocol_dir: Path) -> tuple[RunIdentity, ...]`, `.RunIdentity.run_id`, `.RunIdentity.renamed`, `.RUN_ID_RECORDED`; `run_clean_baseline.check_contention(available, threshold=CONTENTION_MIN_AVAILABLE_GIB) -> str | None`, `.CONTENTION_MIN_AVAILABLE_GIB`, `.available_gib(meminfo) -> float | None`, `.model_entry(path, cache_name=None) -> dict`, `.guard_unchanged(existing, models, force) -> None`, `.merge_provenance(existing, entries) -> list`, `.RunError`; `external.sha256_file(path) -> str`, `.model_id(path) -> str`, `.find_models() -> list[Path]`; `capability_suite.telemetry.available_gib`, `.read_meminfo`; `capability_suite.checkpoint.*`; `capability_suite.engine.run_one_model`.
- Produces `report.py` (the plan, the resolution and the projection — no pilot knowledge; Task 8 appends):
  - `plan_lines(manifest_payload: dict[str, Any], tasks: list[dict[str, Any]], models: tuple[Path, ...], settings: dict[str, Any], run_id: str, disk_free_bytes: int | None, available_gib: float | None) -> list[str]`
  - `per_suite_counts(tasks: list[dict[str, Any]]) -> dict[str, int]`
  - `resolution_table(counts: dict[str, int]) -> dict[str, float | None]`
  - `legacy_decode_rates(root: Path) -> dict[str, tuple[float, str]]`
  - `suite_item_costs(records: list[dict[str, Any]]) -> dict[str, dict[str, float | None]]`
  - `project_sweep(items_by_model: dict[str, list[dict[str, Any]]], rates: dict[str, tuple[float, str]], counts: dict[str, int]) -> dict[str, Any]`
- Produces `runner.py`:
  - `DEFAULT_RESULTS_ROOT = Path("results")`, `DEFAULT_THREADS = 4`, `DEFAULT_CONTEXT = 4096`, `DEFAULT_TASK_TIMEOUT = 600`, `DEFAULT_COOLDOWN_SECONDS = 60`, `DEFAULT_CONSECUTIVE_FAILURES = 5`, `CONSECUTIVE_REFUSALS_ABORT = 3`, `MIN_FREE_GIB = 2.0`
  - `discover_models(hub: Path | None = None) -> tuple[Path, ...]`
  - `choose_models(selectors: list[str], all_models: bool, available: tuple[Path, ...]) -> list[Path]`
  - `build_settings(args: argparse.Namespace, counts: dict[str, int]) -> dict[str, Any]`
  - `protocol_dir(results_root: Path) -> Path`
  - `resolve_run_id(protocol: Path, suite: str, settings_fp: str, *, resume: bool) -> str`
  - `preflight(models, manifest_payload, run_json_path, *, progress=print) -> dict[str, Any]`
  - `run_sweep(models, manifest_payload, settings, counts, results_root, *, resume: bool, progress=print) -> dict[str, Any]`
  - `build_parser() -> argparse.ArgumentParser`, `main(argv: list[str] | None = None) -> int`

- [ ] **Step 1: Write the failing test**

`scripts/tests/test_capability_suite_report.py` — the plan, the resolution and the projection:

```python
class ResolutionTableTests(unittest.TestCase):
    def test_the_resolution_matches_the_design_table(self):
        table = report.resolution_table({"ifeval": 60, "mmlu_pro": 150, "bfcl": 120,
                                         "bfcl_category": 20})
        self.assertAlmostEqual(table["ifeval"], 12.7, places=1)
        self.assertAlmostEqual(table["mmlu_pro"], 8.0, places=1)
        self.assertAlmostEqual(table["bfcl"], 8.9, places=1)
        self.assertAlmostEqual(table["bfcl_category"], 21.9, places=1)

    def test_an_absent_count_is_absent_not_zero(self):
        self.assertIsNone(report.resolution_table({"ifeval": 0})["ifeval"])


class PlanLineTests(unittest.TestCase):
    def test_the_plan_prints_every_model_every_suite_n_and_every_per_stratum_count(self):
        lines = "\n".join(report.plan_lines(...))
        for token in ("ifeval", "mmlu_pro", "bfcl", "simple", "irrelevance",
                      "length_constraints:number_words", "psychology"):
            self.assertIn(token, lines)

    def test_the_plan_prints_the_suite_digest_the_run_id_and_the_comparable_group(self):
        ...

    def test_the_plan_prints_the_resolution_for_every_suite(self):
        ...

    def test_the_plan_prints_an_absent_disk_reading_as_absent_not_zero(self):
        ...

    def test_the_plan_is_deterministic_across_two_calls(self):
        self.assertEqual(report.plan_lines(...), report.plan_lines(...))


class LegacyRateTests(unittest.TestCase):
    def test_the_clean_baseline_rate_is_preferred_over_the_standard_100_rate(self):
        # R48: the clean baseline is the uncontended, frozen-profile measurement

    def test_a_model_with_no_recorded_rate_is_absent_from_the_table(self):
        rates = report.legacy_decode_rates(root)
        self.assertNotIn("MiniCPM5-2B-Q8_0.gguf", rates)

    def test_a_rate_is_reported_with_its_source_artifact(self):
        rate, source = rates["MiniCPM5-1B-Q4_K_M.gguf"]
        self.assertAlmostEqual(rate, 17.27, places=2)
        self.assertIn("clean-baseline-20261015", source)

    def test_an_absent_results_tree_yields_an_empty_table_not_an_error(self):
        self.assertEqual(report.legacy_decode_rates(Path("/nonexistent")), {})


class ItemCostTests(unittest.TestCase):
    def test_the_measured_per_item_costs_are_the_medians_of_the_recorded_items(self):
        # median prompt_tokens, completion_tokens, elapsed_seconds, prompt_tokens_per_second,
        # generation_tokens_per_second per suite

    def test_a_suite_with_no_measurement_reports_absent_not_zero(self):
        ...

    def test_a_failed_item_contributes_no_token_measurement(self):
        ...


class ProjectionTests(unittest.TestCase):
    def test_the_projection_uses_the_measured_tokens_and_the_recorded_rates(self):
        ...

    def test_the_projection_covers_every_model_and_names_the_ones_it_cannot_estimate(self):
        projected = report.project_sweep(...)
        self.assertEqual(projected["model_count"], 18)
        self.assertEqual(projected["unestimated"], ["Google_Gemma-3-4B-it-Q4_K_M.gguf"])

    def test_the_projection_states_its_prefill_basis_rather_than_implying_a_measurement(self):
        self.assertEqual(projected["prefill_basis"], "scaled from the pilot model; not measured for this model")

    def test_the_projection_reports_a_range_not_a_single_number(self):
        self.assertLess(projected["seconds_min"], projected["seconds_max"])

    def test_the_projection_is_deterministic(self):
        ...
```

`scripts/tests/test_capability_suite_runner.py`:

```python
class DiscoveryTests(unittest.TestCase):
    def test_discovery_reaches_every_non_mmproj_gguf_and_is_a_superset_of_find_models(self):
        found = runner.discover_models(fake_hub)
        self.assertGreater(len(found), len(external.find_models()))
        self.assertTrue(set(external.find_models()) <= set(found))

    def test_discovery_includes_a_model_the_dashboard_excludes(self):
        # a synthetic hub with "Qwen_Qwen3.5-4B-Q4_K_M.gguf" is in discover_models and not in
        # external.find_models -- the 13-vs-18 difference, made visible rather than accidental

    def test_mmproj_assets_are_never_models(self):
        ...

    def test_the_model_order_is_fixed_and_sorted_by_model_id(self):
        # two calls and two input orders give one order

    def test_a_selector_matching_two_models_is_refused(self):
        with self.assertRaises(ValueError):
            runner.choose_models(["qwen"], False, (a, b))

    def test_all_and_models_together_are_refused(self):
        ...


class ContentionTests(unittest.TestCase):
    def test_preflight_refuses_below_the_contention_floor(self):
        # patched meminfo reporting 2.0 GiB -> rc 2 and the message is the existing function's

    def test_the_check_is_the_frozen_function(self):
        self.assertIs(runner.check_contention, run_clean_baseline.check_contention)

    def test_a_model_refused_before_it_starts_is_recorded_refused_contended_with_its_reading(self):
        # the block carries status refused_contended and available_ram_pre_gib

    def test_the_recorded_pre_run_reading_is_the_one_the_check_consumed(self):
        # exactly one /proc/meminfo read per model: a second read would let the recorded
        # number differ from the number that caused the refusal

    def test_a_single_refusal_does_not_abort_the_sweep(self):
        ...

    def test_three_consecutive_refusals_abort_the_sweep_and_name_the_process_to_close(self):
        # run.json status aborted_contended, the three readings recorded, the message names
        # the usual process (the existing refusal text does)

    def test_a_success_between_two_refusals_resets_the_counter(self):
        ...

    def test_a_refused_model_is_retried_on_resume_and_is_not_read_as_done(self):
        ...


class HashingTests(unittest.TestCase):
    def test_the_full_recorded_set_is_hashed_once_at_preflight(self):
        # run_clean_baseline.guard_unchanged is called once with the run's recorded models

    def test_only_the_models_own_file_is_hashed_per_model(self):
        # sha256_file call count == 1 per measured model, never once per recorded model

    def test_a_changed_model_file_aborts_that_model_before_it_is_measured_and_names_both_digests(self):
        # no item is generated for it, and the message carries old and new sha256

    def test_a_model_whose_file_changed_is_never_silently_measured(self):
        ...

    def test_force_can_never_bypass_the_guard(self):
        # guard_unchanged is always called with force=False; there is no --force flag


class AbortTests(unittest.TestCase):
    def test_five_consecutive_item_failures_mark_the_model_aborted_after_failures_and_the_sweep_continues(self):
        ...

    def test_an_aborted_model_resumes_and_keeps_its_completed_items(self):
        ...

    def test_one_models_failure_never_stops_the_sweep(self):
        # 3 models, the middle one fails entirely -> the third still runs

    def test_no_model_is_dropped_from_the_artifact_whatever_its_status(self):
        # completed, partial, failed, aborted_after_failures and refused_contended all present

    def test_the_cooldown_is_recorded_and_does_not_run_after_the_last_model(self):
        ...


class IdentityTests(unittest.TestCase):
    def test_the_run_id_is_minted_through_the_identity_module(self):
        # patched identity.mint_run_id observed once, with (suite_digest, settings_fp, recorded)

    def test_the_run_id_is_reused_on_resume_and_not_minted_again(self):
        ...

    def test_the_run_id_changes_when_the_item_counts_change(self):
        # design 9.9: the pilot's 10-item run and the frozen 60-item sweep are two runs

    def test_a_settings_change_mints_a_new_run(self):
        ...

    def test_the_artifact_lands_under_runs_with_the_run_id_recorded_inside_the_manifest(self):
        # design 8.1: results/<protocol_version>/runs/<run_id>/manifest.json, and the directory
        # name equals the id inside it

    def test_the_primary_run_id_is_recorded_once_and_never_rewritten(self):
        ...

    def test_the_recorded_protocol_version_equals_the_directory_name(self):
        # identity.ProtocolManifest.version_disagrees is False for what this runner writes

    def test_metric_tolerances_are_recorded_as_an_empty_object_with_a_reason(self):
        # identity.read_protocol_manifest reads a recorded absence, not a read failure

    def test_the_run_manifest_carries_the_suite_digest_and_the_comparable_group(self):
        ...

    def test_a_resumed_run_keeps_its_recorded_run_id(self):
        ...


class PreflightTests(unittest.TestCase):
    def test_preflight_refuses_when_the_frozen_items_are_absent_and_names_the_fetch_command(self):
        # the message contains "fetch_capability_suite_data.py --download"

    def test_preflight_refuses_below_the_free_disk_floor(self):
        ...

    def test_preflight_prints_the_sample_sizes_the_suite_digest_and_the_token_budget(self):
        ...

    def test_a_dry_run_writes_nothing(self):
        ...


class ProvenanceTests(unittest.TestCase):
    def test_a_subset_sweep_records_the_other_models_provenance_unchanged(self):
        # R50: resume with 1 of 3 --models -> all 3 still recorded

    def test_a_run_never_rewrites_an_artifact_outside_its_own_run_directory(self):
        # snapshot results/ and tasks/ before and after: only runs/<id>/ moved

    def test_every_request_the_runner_makes_goes_to_the_loopback_server(self):
        # patched standard100.worker.urlopen: every URL starts with "http://127.0.0.1:"

    def test_the_capability_suite_module_graph_loads_only_standard_library_modules(self):
        # sys.stdlib_module_names guard over sys.modules after importing the package

    def test_importing_the_runner_opens_no_socket(self):
        # patched socket.socket.connect raising: import + argparse + a dry run all succeed
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_capability_suite_report.py` then `python3 scripts/tests/test_capability_suite_runner.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'capability_suite.report'`, then `…'capability_suite.runner'`

- [ ] **Step 3: Implement the plan print, the resolution and the projection**

`plan_lines` returns a list of strings (a list, not a print, so it is testable): the protocol and version, every discovered model with its id and file name, the per-suite `n` and every per-stratum count, the token budget (`Σ n × cap` per suite), the `manifest_sha256`, the `suite_digest`, the `comparable_group`, the `run_id`, the results root, the free disk, the contention reading, and `resolution_table`'s per-suite and per-category numbers. Every number comes from the manifest or the tasks, never from a literal, so a changed item set changes the printed plan.

`resolution_table` — `manifest.resolution_pp(n)` at `p = 0.5`, `z = 1.96`, in percentage points, for each suite **and** for each BFCL category at its own `n` (the design's §7 footnote: pooled BFCL's spread exceeds the binomial standard error, and §10.5 requires the per-category figure to be printed). It **delegates to the frozen function** rather than re-deriving the formula, so it carries that function's one-decimal rounding and reproduces §7's table to that precision: 60→12.7, 150→8.0, 120→**8.9**, 20→21.9. §7 prints two decimals (12.65/8.00/**8.95**/21.90) and this plan's revision note already corrected the n=120 figure to 8.9 for Task 1; one rounding rule in the tree beats two, and the printed figure is rounded to the same place its own generator states. The test asserts `places=1`.

`legacy_decode_rates(root)` — the clean baseline first (`results/clean-baseline-20261015/measurements.json`, entries with `threads == 4` and `status == "ok"`, keyed by `model_file`), then the newest `results/standard-100-v1/*/summary.json` whose per-model `tasks` list carries at least 50 numeric `generation_tokens_per_second` values, taking the **median** per model. Each entry returns `(rate, source_path)`. The clean baseline wins because it is the uncontended, frozen-profile measurement — R48's whole point. An absent tree returns `{}`, never a zero-filled table.

`suite_item_costs(records)` — per suite, the median of `prompt_tokens`, `completion_tokens`, `elapsed_seconds`, `prompt_tokens_per_second` and `generation_tokens_per_second` over the records that carry a numeric value for that key; `None` when no item does. A failed item contributes no token measurement (its fields are `None`, so it cannot drag a median toward zero).

`project_sweep` — for each model: `seconds = Σ_suites (n_suite × (prompt_tokens_suite / prefill_rate + completion_tokens_suite / decode_rate))`, using the **pilot's measured** prompt/completion tokens per suite and the model's **recorded** rate. Where only a decode rate is recorded, the prefill term scales the pilot's measured `prompt_tokens_per_second` by the ratio of the model's decode rate to the pilot model's decode rate — and that approximation is named in the payload as `"prefill_basis": "scaled from the pilot model; not measured for this model"`, because an unstated approximation is exactly what §7's table already got wrong. A model with no recorded rate contributes no estimate: it is listed in `"unestimated"` by name and counted, never interpolated and never dropped. The result carries `seconds_min`/`seconds_max` over the estimable models, the total, `model_count`, the per-suite breakdown and `prefill_basis`.

- [ ] **Step 4: Implement the sweep**

**`discover_models`** — every `*.gguf` under `HF_HUB_CACHE` or `~/.cache/huggingface/hub`, skipping a projector by the rule `"mmproj" in name.lower()` (the substring test, matching `model_exclusions.py:22`), de-duplicated by resolved path, sorted by `(external.model_id(p), p.name)`. It deliberately does **not** consult `model_exclusions`' exclusion dicts (resolution 1) **but it does reuse its projector rule**: a prefix-only test (`name.lower().startswith("mmproj")`) was measured to admit `Ministral-3-3B-Reasoning-2512-BF16-mmproj.gguf` and report **19** names where §20 requires 18 — corrected here under Task 2's review (Critical #1), because `models` is a `suite_digest` component and Task 7 owns the consolidation with Task 2's `discover_model_names`.

**Preflight, once per sweep** (§9.3 step 1): read `/proc/meminfo` **once** and pass the reading to `check_contention(available)` (unchanged — the object itself is asserted identical in the test); hash the full recorded set by calling `run_clean_baseline.guard_unchanged(run_json, entries, False)` where `run_json` is the run's existing `run.json` and `entries = [run_clean_baseline.model_entry(m) for m in models]` — this is §9.6's full-set pass **and** R50's fix, reused rather than re-derived, and it re-hashes every recorded model including ones this invocation was not asked for; load and verify the frozen items through `manifest.load_manifest` + `data.materialize_tasks`; check free disk (`MIN_FREE_GIB`); print the plan (§9.3 step 1) via `report.plan_lines`, including the exact sample sizes and the token budget.

**Per model, in the fixed sorted order** (§9.3 step 2):
1. Read `/proc/meminfo` once; record `available_ram_pre_gib`; call `check_contention(reading)`. A refusal records `status: "refused_contended"` with the reading and the message, skips the model, increments the consecutive-refusal counter, and continues. Three consecutive refusals set `run.json`'s status to `"aborted_contended"` and print a message naming the process to close (the existing message already names a browser — §9.5) and stop the sweep.
2. Re-hash **only this model's file**: `external.sha256_file(model)` against the `model_sha256` recorded in its `model.json`. A mismatch aborts that model before a single item is generated, naming both digests, and does **not** stop the sweep.
3. `key = ResumeKey(manifest_digest, model_fingerprint, settings_fingerprint)`; `checkpoint.repair_truncated_tail(checkpoint_path)`; `checkpoint.resume_or_create(model_dir / "model.json", expected, what=model_id)` — which is what refuses a mismatched resume instead of silently ignoring it.
4. `engine.run_one_model(...)`, then `time.sleep(cooldown)` unless it was the last model. Both temperatures come from `engine`, and `cooldown_seconds` is recorded whether or not the sleep ran.

**Run identity** (§8.1, via `identity`): `settings_fingerprint = checkpoint.settings_fingerprint(build_settings(...))`, and `build_settings` **includes the effective per-suite counts** — that is what makes the pilot's 10-item run a different run from the sweep's (resolution 4). `recorded = [i.run_id for i in identity.read_run_identities(protocol) if i.run_id]`; `run_id = identity.mint_run_id(suite_digest, settings_fingerprint, recorded)` with `suite_digest = manifest.suite_digest(effective_manifest(manifest, counts))`. Under `--resume`, `resolve_run_id` first looks for an existing run whose `runs/<dir>/manifest.json` records the same `suite_digest` and `settings_fingerprint` and whose `run.json` status is not `"completed"`, and reuses it — **minting nothing**. A run exists if and only if `--resume` was passed; without it, an existing run for the same pair raises `FileExistsError`, mirroring Standard-100's safety.

**Effective counts must subset the frozen items (R72, found by the controller while reviewing Task 7).** `effective_manifest` overrides the *counts*, but the frozen `items.jsonl` still holds every item selected at freeze time, so a run at `--ifeval-items 10` would otherwise execute all 354 frozen items while its manifest claims 10 — an artifact that contradicts itself, and a pilot that costs roughly four times its stated hour. Resolution: `manifest.subsample_manifest(manifest, counts)` (additive; `effective_manifest`'s own contract is unchanged) re-draws each suite's items **from the manifest's own frozen items**, round-robin over the strata that already hold them in ascending name order, taking each stratum's next undrawn item until the count is reached or every stratum is dry. BFCL draws its six AST strata to `counts["bfcl"]` and the irrelevance stratum to `counts["bfcl_irrelevance"]` separately, mirroring `allocate`'s existing treatment. It records the counts **actually drawn** in `suite_counts`/`selection.allocation` (never a count it did not achieve), leaves `manifest_sha256` alone — it is a different protocol, exactly as `effective_manifest` already establishes — and returns the frozen set unchanged when the counts equal or exceed the frozen draws, so a sweep at the frozen counts is identical to the file. Preflight and `data.materialize_tasks` must build their tasks from the subsampled manifest. The stratum balance is deliberately *not* the freeze's allocation: §9.2's proportional floor of 3 cannot hold at 10 items over 14 disciplines, the pilot exists to measure per-item cost rather than to score, and a different item selection is precisely why the pilot's row lands in its own `comparable_group` and may never be aggregated with the sweep's.

**Writes.** `protocol()/manifest.json` (the protocol manifest: `protocol_version`, `primary_run_id`, `metric_tolerances: {}`, and the merged `models` provenance — written once for `primary_run_id`, merged by `run_clean_baseline.merge_provenance` on every subsequent write); `runs/<run_id>/manifest.json` (the run manifest: `run_id`, `manifest_digest`, `suite_digest`, `comparable_group`, `protocol_version`, `settings`, `settings_fingerprint`, `models`, `counts`, `started_at`); `runs/<run_id>/run.json` (the run's status, every model's provenance via `merge_provenance`, the preflight reading and disk reading, the refusal log). Every write is `checkpoint.write_json`, and every `models` write is a **merge** (R50). `started_at` is the only wall-clock value and it never enters `suite_digest` or `comparable_group`.

**CLI.** `--models` (repeatable selectors) or `--all`; `--resume`; `--dry-run`; `--results-root`; `--context`, `--threads`, `--task-timeout`, `--cooldown`, `--consecutive-failures`; `--available-min-gib`; `--ifeval-items`, `--mmlu-pro-items`, `--bfcl-items`, `--bfcl-irrelevance-items`; `--pilot-report`. Exit codes: `0` success, `1` at least one model failed or was refused, `2` a refusal to start (contention at preflight, absent frozen items, a mismatched resume, absent disk).

- [ ] **Step 5: Run test to verify both pass**

Run: `python3 scripts/tests/test_capability_suite_report.py` then `python3 scripts/tests/test_capability_suite_runner.py`
Expected: both `OK` (indicative 24 and 48 tests).

- [ ] **Step 6: Commit**

```bash
git add scripts/capability_suite/report.py scripts/capability_suite/runner.py \
        scripts/tests/test_capability_suite_report.py scripts/tests/test_capability_suite_runner.py
git commit -m "feat(capability): sweep with per-model contention, split hashing, run identity and the printed plan"
```

---

### Task 8: The pilot — argument-driven, projected, and frozen

**Files:**
- Modify: `scripts/capability_suite/report.py` (append the pilot report; the plan/resolution/projection functions are Task 7's)
- Modify: `scripts/capability_suite/runner.py` (wire `--pilot-report`)
- Test: `scripts/tests/test_capability_suite_report.py` (append)

**Interfaces:**
- Consumes: Tasks 1–7, including `report.plan_lines`, `.resolution_table`, `.legacy_decode_rates`, `.suite_item_costs`, `.project_sweep`; `capability_suite.checkpoint.load_jsonl`, `.write_json`; `capability_suite.manifest.effective_manifest`, `.suite_digest`, `.DEFAULT_COUNTS`; `capability_suite.scoring.mmlu_pro_summary` (the pilot's one real capability number, §10.2); `run_clean_baseline.merge_provenance`.
- Produces:
  - `build_pilot_report(run_dir: Path, manifest_payload: dict[str, Any], counts: dict[str, int], root: Path) -> dict[str, Any]`
  - `write_pilot_report(path: Path, payload: dict[str, Any]) -> None`
  - `runner` gains `--pilot-report` and calls `report.plan_lines` from `preflight`; `run_sweep`'s signature is unchanged.

- [ ] **Step 1: Write the failing test**

Append to `scripts/tests/test_capability_suite_report.py`:

```python
class PilotReportTests(unittest.TestCase):
    def test_the_pilot_report_carries_the_measured_costs_for_every_piloted_model(self):
        payload = report.build_pilot_report(run_dir, manifest_payload, counts, root)
        for model in payload["models"]:
            self.assertIn("ifeval", model["suite_costs"])
            self.assertIsNotNone(model["suite_costs"]["ifeval"]["prompt_tokens"])

    def test_the_pilot_report_carries_a_real_mmlu_pro_capability_number(self):
        # the revision note's point: the pilot returns a capability number, not only cost
        payload = report.build_pilot_report(run_dir, manifest_payload, counts, root)
        capability = payload["capability"]["mmlu_pro"]
        self.assertIsNotNone(capability["n"])
        self.assertIn("chance_corrected", capability)
        self.assertIn("extraction_failures", capability)

    def test_the_pilot_report_carries_the_projected_sweep_for_the_candidate_counts(self):
        self.assertIn("projected", payload)
        self.assertIn("proposed_counts", payload)
        self.assertIn("resolution", payload)

    def test_the_pilot_report_names_the_models_it_could_not_estimate(self):
        ...

    def test_the_pilot_report_is_byte_identical_across_two_writes_of_the_same_inputs(self):
        # no wall-clock; the only timestamps are the mtimes of the artifacts it cites

    def test_the_pilot_report_lands_beside_the_protocol_manifest(self):
        # results/capability-suite-20261016/pilot.json

    def test_a_second_pilot_run_merges_by_run_id_rather_than_replacing(self):
        # R50's rule, applied to the pilot report


class NotASpecialCaseTests(unittest.TestCase):
    def test_the_pilot_is_the_same_code_path_with_smaller_counts(self):
        import inspect
        self.assertNotIn("pilot", inspect.signature(runner.run_sweep).parameters)

    def test_the_pilot_counts_produce_their_own_suite_digest(self):
        self.assertNotEqual(manifest.suite_digest(manifest.effective_manifest(m, pilot_counts)),
                            manifest.suite_digest(manifest.effective_manifest(m, default_counts)))

    def test_the_pilot_run_writes_a_real_artifact_under_its_own_run_id(self):
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_capability_suite_report.py`
Expected: FAIL — `AttributeError: module 'capability_suite.report' has no attribute 'build_pilot_report'`

- [ ] **Step 3: Implement the pilot report and the wiring**

`build_pilot_report` — for each `runs/<run_id>/<model_key>/items.jsonl` under the pilot's run, `checkpoint.load_jsonl` and `suite_item_costs`, then compose `{"protocol_version", "run_id", "models": [{"model_key", "model_file", "suite_costs", "capability"}], "suite_costs": <pooled>, "capability": {"mmlu_pro": <pooled `scoring.mmlu_pro_summary`>}, "candidate_counts", "proposed_counts", "projected", "unestimated", "resolution", "source_artifacts": [{"path", "mtime", "sha256"}]}`. `capability` is the pilot's real MMLU-Pro number per model and pooled — `correct`, `n`, `raw_rate`, `chance_corrected`, `extraction_failures`, `unscored` — recorded beside the cost, because the revision note's whole point is that the pilot returns a capability number and not only a duration. `proposed_counts` is the largest set of counts the projection supports inside the owner's window, and `resolution` is what `resolution_table` says each of those counts buys (§14 criterion 20) — so the owner's §15-Q1 choice is made with both numbers visible rather than with §7's guesses. `write_pilot_report` merges into an existing `pilot.json` by `run_id` (`run_clean_baseline.merge_provenance`'s rule, R50) and writes atomically; it carries no wall-clock, so two runs on the same inputs produce the same bytes.

Wiring: `runner.build_parser()` gains `--pilot-report` (a store-true flag); `main` passes it through to `run_sweep`, and after the sweep writes `report.write_pilot_report(protocol_dir(results_root) / "pilot.json", report.build_pilot_report(...))`. `preflight` prints `report.plan_lines(...)`. `run_sweep`'s signature does not change, which is what the not-a-special-case test asserts.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_capability_suite_report.py`
Expected: `OK` — Task 7's classes intact plus the new ones (indicative 34 tests).

- [ ] **Step 5: Run the real pilot**

The pilot is a normal sweep with smaller counts and two `--models` selectors — **no special case** (§9.9). MiniCPM5-1B is the fastest installed model and Nanbeige4.2-3B the slowest, by the measured medians above.

```bash
python3 scripts/capability_suite/runner.py --dry-run \
  --models MiniCPM5-1B-Q4_K_M.gguf --models Nanbeige4.2-3B-Q4_K_M.gguf \
  --ifeval-items 10 --mmlu-pro-items 10 --bfcl-items 60 --bfcl-irrelevance-items 10

python3 scripts/capability_suite/runner.py \
  --models MiniCPM5-1B-Q4_K_M.gguf --models Nanbeige4.2-3B-Q4_K_M.gguf \
  --ifeval-items 10 --mmlu-pro-items 10 --bfcl-items 60 --bfcl-irrelevance-items 10 \
  --pilot-report
```

Expect ≈1 hour (§9.9), a real artifact under its own `run_id`, and `results/capability-suite-20261016/pilot.json`. Then record the pilot's measured per-item tokens and rates in the task report — **they, not §7's table, are the authority on cost** (§9.9's `[decision]`) — and use the projection to propose the final counts.

- [ ] **Step 6: Freeze the counts and the digest**

Write the chosen counts into `manifest.DEFAULT_COUNTS` **and** into the frozen `tasks/capability-suite-v1/manifest.json`'s `suite_counts`/`selection.allocation`, recompute `manifest_sha256` and `suite_digest`, and confirm `--dry-run` prints the new `comparable_group` and the resolution each suite buys (§9.9, §14 criterion 20). Then:

```bash
python3 scripts/capability_suite/runner.py --dry-run --all
```

Expected: 18 models, the frozen per-suite `n`, the per-stratum counts, the per-suite resolution, and a `comparable_group` different from the pilot's — the sweep is a different protocol run from the pilot, and it says so. Commit the frozen manifest change; **do not** start the sweep in this task.

- [ ] **Step 7: Run the whole suite and report the count**

```bash
for f in scripts/tests/test_capability_suite_*.py scripts/tests/test_fetch_capability_suite_data.py \
         scripts/tests/test_dashboard_*.py scripts/tests/test_build_dashboard.py; do
  python3 "$f" | tail -3
done
PYTHONPATH=/home/conan/laptop-model-bench python3 scripts/tests/test_standard100.py | tail -3
python3 scripts/tests/test_external_benchmark_runner.py | tail -3
python3 scripts/tests/test_local_app_batch.py | tail -3
python3 scripts/tests/test_loop_detection.py | tail -3
```

Expected: every file `OK`; **464 baseline tests still present and passing**, plus the new ones, and **no test deleted, skipped or loosened**. Report the real total and the per-file counts.

- [ ] **Step 8: Commit**

```bash
git add scripts/capability_suite/report.py scripts/capability_suite/runner.py \
        scripts/capability_suite/manifest.py scripts/tests/test_capability_suite_report.py \
        tasks/capability-suite-v1/manifest.json
git commit -m "feat(capability): print the plan and resolution, project the sweep, freeze the counts from the pilot"
```

---

## Self-Review

**Spec coverage.** §9.1 two scripts, one gate → Task 2 (`test_without_download_no_request_is_made_and_the_exit_code_is_zero`, `check_disk`, `sources.json` with URL/revision/sha256/bytes/timestamp/licence) and Task 7's `test_preflight_refuses_when_the_frozen_items_are_absent_and_names_the_fetch_command`; the rows-not-parquet decision → Task 2 `test_the_rows_transport_requests_one_hundred_rows_per_page` and `test_the_rows_transport_verifies_the_field_set`. §9.2 frozen items in the Standard-100 house style, per-item `payload_sha256`, pinned revisions, seed 42, recorded selection rule, overall `suite_digest`, loader refuses on mismatch, deterministic subsampling, the allocation table → Task 1 in full plus Task 2's `FreezeTests`. §9.3 fixed sorted model order, the frozen profile argv, IFEval → MMLU-Pro → BFCL, one model's failure never stopping the sweep → Task 6 `SuiteOrderTests`, Task 7 `DiscoveryTests`/`AbortTests`, Task 6 `CommandTests`. §9.4 per-item append + `fsync`, the three-key resume rule, refuse-not-mix, malformed final vs interior, duplicate rejection, atomic writes, provenance merge (R50), `aborted_after_failures` → Task 4 in full, Task 6 `ItemRecordTests`, Task 7 `AbortTests`. §9.5 reuse `check_contention` unchanged, called at preflight and before every model, `refused_contended` with the reading, three refusals abort naming the process → Task 7 `ContentionTests`. §9.6 hash the full recorded set once at preflight and only that model's file per model → Task 7 `HashingTests`. §9.7 the whole field table, `VmHWM` not a sample, `pswpout` recorded but never a verdict input, the parsers by import, `server_settings` verbatim → Task 3, Task 6 `ModelBlockTests`, Task 7's preflight. §9.8 recorded cooldown, temperatures at start and end, absent when no sensor → Task 3 `TemperatureTests`, Task 6, Task 7 `test_the_cooldown_is_recorded_and_does_not_run_after_the_last_model`. §9.9 the pilot on the fastest and slowest installed model, an argument-driven mode rather than a special case, its measurements replacing §7's guesses, `pilot.json`, the freeze → Task 8 in full. §6's suites and exclusions → Task 1's templates and caps, Task 2's eligibility rules. §7's cost model and "the pilot is the authority" → Task 8's `ProjectionTests` and Step 5. §4's anti-goals → the "one implementation of every shared rule" constraint, Task 3/Task 4's object-identity tests, Task 7's loopback test. §14 criteria 10–13, 15 (first two clauses), 18, 19, 20 → Tasks 4, 7, 2, 1, 8 respectively.

**Where the scoring boundary is drawn, and why.** Scoring now stops after **MMLU-Pro**. This plan records a response, the per-item token/rate/elapsed measurements, the tool calls as the server returned them, `tool_parse_mode`, `cache_n`, `finish_reason`, `cap_hit` and a post-hoc loop observation; it **scores** every MMLU-Pro item (Task 5, per the revision note) and records `correct: None` with `failure_type: "awaiting_scorer"` for every IFEval and BFCL item, via a `SCORERS` registry whose two remaining no-ops are one-liners. §6's 25 IFEval checkers and BFCL's name/required-parameter/normalised-value matcher are **deferred** to the §10 scoring plan. §19's own statement of the pilot's purpose is why MMLU-Pro was added rather than deferred: the pilot is the measurement that fixes sample sizes, and it is worth far more with a real capability number beside the cost. §6.3's matching is "not substring match", and a partially-correct matcher is wrong in both directions on a page that claims to be measured, so a half-implemented scorer is worse than none — which is exactly why BFCL stays out and why MMLU-Pro's three-line letter comparison was judged safe to include. For IFEval and BFCL `correct` stays `None`, never `False` and never `0`, so no accuracy *can* be computed by accident from an unscored item — and `artifact_marker()` puts that fact, per suite, in the artifact rather than in a document. The seam is exact and testable: the four-key return shape is `standard100.scoring.score_task`'s, `score_item(suite, task, response)` takes no status (so it cannot judge a failure), `tool_parse_mode` is deliberately **not** in it (that is `engine`'s acquisition), `SCORERS`'s keys are `manifest.SUITES`, and `SCORER_VERSION`/`CHECKER_VERSION` sit inside `suite_digest`, so when the §10 plan replaces the two no-ops and bumps the versions the runner changes not at all and the result is a **new `comparable_group`** (§6.1's checker rule) rather than a re-run. `correct: False` for a transport failure stays the runner's, mirroring `standard100/runner.py`'s existing convention, and `checkpoint.completed_task_ids` accepts `"failed"` so a failure is durable and not retried forever.

**Step scan.** Eight tasks, each with a failing test, a failing run, an implementation, a passing run and a commit — except Task 2 and Task 8, which additionally carry a real, gated, one-shot execution step (the download behind `y`; the pilot on two real models) whose figures cannot be produced by a unit test and are therefore recorded in the task report against the measured table above. Tasks 1, 2, 3, 4, 6, 7 and 8 carry the algorithm prose a signature cannot determine (the selection key's component order, the three allocation rules, the two eligibility thresholds, the absent-not-zero rules for `VmHWM`/swap/`MemAvailable`, the resume refusal, the tool-call fallback's two accepted shapes, the three allocation-free report rules and the projection's stated prefill approximation). Task 5 is a small module whose *docstring* is as much the deliverable as its three functions, and Task 7's runner wiring is mechanical with one invariant each. No task transcribes a body its signature already determines.

**Type consistency.** `manifest.py`'s constants and pure functions are defined once in Task 1 and used unchanged by Tasks 2, 5, 7 and 8. `data.materialize_tasks(manifest, items_path)`'s task dict is the only shape the engine and the report see, defined in Task 1 and consumed by Tasks 6, 7 and 8. `telemetry.PidTelemetry` is defined in Task 3 and consumed by Task 6's model block. `checkpoint.ResumeKey` is defined in Task 4 and consumed by Tasks 6 and 7; `checkpoint.completed_task_ids` is the single implementation of the resume rule, called from `runner` only. `scoring.SCORERS`/`score_item`/`artifact_marker` are defined in Task 5 and consumed by Task 6 only. `server.ServerSession` and `engine.run_one_model` are defined in Task 6 and consumed by Task 7. `report.plan_lines`/`resolution_table` are defined in Task 7 and consumed by Task 7's `preflight`; `report.build_pilot_report` is appended in Task 8 and consumed by Task 8's `main`. `identity.mint_run_id`/`read_run_identities` are **not re-defined**: Task 7 imports them, and `identity.ProtocolManifest`/`RunIdentity` are the only place a `run_id` or a `primary_run_id` is read back. One name, one value: `settings_fingerprint` (resolution 2) and the pair `manifest_digest`/`suite_digest` (resolution 3) never appear with a second spelling.

**Review Focus coverage.** #1 malformed interior vs truncated final → Task 4 `test_a_truncated_final_line_is_ignored_and_repairable`, `test_a_malformed_interior_line_fails_loudly`, `test_a_duplicate_matching_record_is_rejected`, Task 7 `test_a_resumed_run_keeps_its_recorded_run_id`. #2 an invisible mismatch, including the pilot's re-freeze → Task 4 `test_a_differing_settings_fingerprint_is_refused_not_ignored`, `test_a_differing_manifest_digest_is_refused`, `test_a_differing_model_fingerprint_is_refused`, Task 7 `test_the_run_id_changes_when_the_item_counts_change`, `test_the_run_id_is_reused_on_resume_and_not_minted_again`, Task 8 `test_the_pilot_counts_produce_their_own_suite_digest`. #3 a model file replaced mid-sweep → Task 7 `test_the_full_recorded_set_is_hashed_once_at_preflight`, `test_only_the_models_own_file_is_hashed_per_model`, `test_a_changed_model_file_aborts_that_model_before_it_is_measured_and_names_both_digests`, `test_force_can_never_bypass_the_guard`. #4 the server dying and a run of failures → Task 6 `test_a_hung_request_is_recorded_as_a_failure_and_the_server_is_restarted`, `test_a_failed_item_is_recorded_before_the_server_restarts`, `test_a_generated_item_is_unscored_and_a_failed_one_is_wrong`, Task 7 `test_five_consecutive_item_failures_mark_the_model_aborted_after_failures_and_the_sweep_continues`, `test_an_aborted_model_resumes_and_keeps_its_completed_items`. #5 contention at hour three → Task 3 `test_available_ram_is_the_minimum_observed`, `test_an_unreadable_meminfo_yields_absent_not_zero`, Task 7 `test_the_check_is_the_frozen_function`, `test_the_recorded_pre_run_reading_is_the_one_the_check_consumed`, `test_a_model_refused_before_it_starts_is_recorded_refused_contended_with_its_reading`, `test_a_single_refusal_does_not_abort_the_sweep`, `test_three_consecutive_refusals_abort_the_sweep_and_name_the_process_to_close`, `test_a_refused_model_is_retried_on_resume_and_is_not_read_as_done`.

**Pinned but not in the top five.** The fetch's 429-retry and refuse-don't-partially-write rule (Task 2), the preflight disk floor (Task 2 and Task 7), `/proc` counter resets and a pid that exits before the first reading (Task 3), the enospc/atomic-write path (Task 4), and the module-graph non-stdlib and loopback-only guards (Task 7) — all pinned, none of them judged likely enough to displace one of the five above.

**Proportion.** Eight tasks against nine sub-sections of §9 and two of §6: ten new files under `scripts/capability_suite/` (nine modules plus `__init__.py`) and one new script, roughly 2,150 lines of production code and 250 new tests, on top of a 464-test baseline that must not weaken. This is at the upper end of a single plan. It is executable as one, because the dependency chain is linear and every task's tests run offline against fixtures or a fake server; if it is split, the natural seam is between Task 5 and Task 6 — **2b-i** (Tasks 1, 2, 5: the frozen item contract, the one gated download, the scoring seam — no hardware, no server, fully unit-testable) and **2b-ii** (Tasks 3, 4, 6, 7, 8: the sampler, the checkpoint, the engine, the sweep and the pilot). Task 8's real pilot must run after both, and its freeze step is what §10's scoring plan needs to exist.

**Not turnable into a testable task, and why.** Four things in §9 cannot be pinned by a unit test and are handled as stated operator steps or deliberate deferrals rather than as tasks: (a) the *real* download in Task 2 (it needs network and an interactive `y` by design — the test covers the gate, the plan, the transport rules and the freeze; the download itself is Step 4 and its output is checked against the measured table); (b) the *real* pilot in Task 8 Step 5 (it needs ~1 hour of inference; the unit tests cover the projection, the report and the not-a-special-case property, and the measured figures are recorded in the task report); (c) the projected sweep *duration*: `project_sweep` is tested for its rule and its determinism, but whether the chosen counts fit the owner's window is the owner's decision (§15-Q1, §19-Q1) — the plan's job is to print the resolution each count buys; (d) streaming-and-aborting on a detected loop: §10.6's "loop-stops" cannot be delivered on a non-streaming request, so the record says `loop_detected` and the deferral with its measured cost is recorded in resolution 12 rather than half-built.

**Found while reading, reported rather than silently resolved.** (1) `external.find_models()` returns 13 models where §9.3's "all 18" needs 18, because `model_exclusions.py` filters five — resolution 1, with a test that makes the difference visible. (2) `--no-mmap`, which §11 and §18 require the implementer to record and probe, does not exist on build 11200; the flag is `-lm/--load-mode` — resolution 9. (3) §9.3's claim that "`--jinja` is new and required for tools" conflates two features: jinja is on by default and the request-level `tools` array is what produces `tool_calls`, while the server's `--tools` flag enables a different, unrelated feature — resolution 10. (4) §6.2's "≈2,045 items dropped" by the 10-option filter is measured at **2,051**. (5) §6.1's `language:response_language` exclusion covers 17 of the 31 language-carrying prompts and leaves **14** whose prompt-level strict verdict depends on a checker this project does not have — resolution 7, escalated to the owner. (6) §6.1's "`number_words` and friends" bounds only `num_words`, while `num_sentences` requires up to **100** sentences inside a 512-token cap — resolution 8. (7) §8.1's `settings_digest` and §9.4's `settings_fingerprint` are one value under two names — resolution 2. (8) §9.1's `[unverified]` about the rows endpoint resolves *in the design's favour* (fields and count verified, and `revision=` is honoured), but the endpoint rate-limits at 121 requests, which the fetch must survive — Task 2's transport tests.
