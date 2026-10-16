# Milestone 2 — Capability Suite, Recorded Run Identity, Dashboard Redesign — Design

Date: 2026-10-16
Status: DRAFT — awaiting DESIGN APPROVAL
Scope: milestone "LMB v1.4 — Capability Suite"

Amends `docs/superpowers/specs/2026-10-15-consolidated-dashboard-design.md` (the binding Milestone 1 spec). Its §4 anti-goals, §5 score system, §6 structure and §12 builder-check resolutions remain in force. Where this document and that one differ, this document governs **only** the new protocol and the new mechanisms; nothing here re-scores, re-labels or re-renders the Standard-100 or clean-baseline numbers except where a section says so explicitly.

Marker convention, used throughout: **[decision]** binding on the builder · **[guess]** an estimate that must be measured, not trusted · **[unverified]** asserted but not checked on this machine · **[owner]** cannot be decided alone and is listed again in §15.

## 1. Intent

Milestone 1 answered "what do my local models do, and can I trust the answer" for one protocol
over existing artifacts. It left three gaps that this milestone closes.

1. **The evidence has no instruction-following axis at all** (§12.2 excluded it because no data
   source existed), and its knowledge axis (ARC-Challenge, HellaSwag) is saturated at 0.8–4B:
   twelve of fourteen measured models are mutually indistinguishable. The owner wants a suite
   that can still separate models at this size.
2. **A repeat run has no identity.** `score._sole_record` returns `records[0]` when two records
   share a `comparable_group`, so which run a page describes currently lives in a directory
   name — rename the folder and the dashboard renames the run. That is a correctness defect that
   a second protocol with repeats will hit immediately.
3. **The page is honest but plain.** The owner wants it modern. The constraint is that honesty is
   not what gets modernised away.

This milestone produces: a frozen three-benchmark suite executed on all 18 on-disk models under
one recorded protocol; the run-identity mechanism that makes repeats first-class; the corrected
fit rule applied to data that finally carries the right telemetry; and a redesigned dashboard,
approved as a mockup before any of it is built.

## 2. Goals

1. Measure **IFEval + MMLU-Pro (subsampled) + BFCL** on all 18 installed models, CPU-only, on a
   new protocol that is **provably distinct** from `standard-100-v1` and `clean-baseline`.
2. Give every artifact and every evidence record a **recorded run identity**, and make the
   selector between records **refuse** rather than pick.
3. Record **per-run telemetry from the first item**: peak RSS, swap-in, swap-out, minimum
   available RAM, wall time, and per-item tokens and seconds.
4. Apply the **corrected fit rule** to data that can support a verdict, and represent repeated
   runs, marginal verdicts and non-reproducing verdicts explicitly.
5. Score each suite by its own published convention, with sample sizes, standard errors and the
   resolution they buy printed on the page.
6. Deliver a **modern visual redesign** as an owner-approved mockup, preserving every honesty
   affordance, and then implement it.
7. Keep the build offline, stdlib-only, deterministic, and the existing 385-odd tests green.

## 3. Non-goals

- **Not** downloading or deleting models. Zero of either, again.
- **Not** re-running Standard-100. Owner decision, 2026-10-15.
- **Not** re-running the app-generation reliability batch (≈30 h). The existing 65-run data is
  reused, labelled as its own protocol.
- **Not** GPU or Vulkan offload.
- **Not** an LLM judge — there is none locally and this milestone does not introduce one.
- **Not** executable BFCL, multi-turn BFCL, `live_*` BFCL, or the `rest`/`sql` categories.
- **Not** GPQA-Diamond, MATH-500, LiveCodeBench, Aider polyglot, Terminal-Bench (owner-confirmed).
- **Not** a retrieval benchmark. Still deferred as its own project.
- **Not** a single blended score across protocols, or any quality+speed composite (§5.4 stands).
- **Not** a third-party dependency of any kind, in any code path in `scripts/`.
- **Not** per-discipline MMLU-Pro claims, per-instruction-type winner claims, or paired
  significance tests. The sample sizes here cannot support them; §10.5 says why and what would.
- **Not** migrating the existing clean-baseline *repeat* into the evidence store. §8.4 explains
  why it is not needed and what it would cost.

## 4. The anti-goals

What would make this milestone a failure even if every number is correct:

- **Presenting the new index as "the" score, or as an improvement on the old one.** The two
  indices are means over different category sets. They are not comparable, not even ordinally.
  Showing them on one axis, or computing a delta, is the §4 anti-goal in a new costume.
- **Buying tidiness with silence.** A redesign that renders fewer caveats, or that relegates the
  audit and the measurement conditions below the fold, has made the page *worse* while looking
  better.
- **A suite that resolves nothing and ranks anyway.** If a category's n cannot separate two
  models, the page must say so in the cell, not in a footnote.
- **Losing a 20-hour run to a bookkeeping failure.** If a crash at hour 19 costs the sweep, the
  runner was designed wrong; resumability is a correctness requirement, not a nicety.
- **A verdict the data does not support.** `fits`, `does not fit`, `marginal` and
  `does not reproduce` must each be computed from the run's own telemetry, and the reasoning
  printed.
- **Two implementations of the same measurement.** A second, drifting copy of the telemetry
  sampler or the contention check is worse than none.
- **A second protocol leaking into the first.** Any Standard-100 number that changes because the
  capability suite exists is a defect, and §14 criterion 5 tests for it.

## 5. Relationship to the Milestone 1 spec

Unchanged and still binding: §4 anti-goals, §5.1 chance correction, §5.2 generative convention,
§5.3 equal-weight index, §5.4 no quality+speed composite, §5.5 failures-count-as-wrong,
§5.6 uncertainty and low-power marking, §5.7 fit flags, §6.1 evidence store and
`comparable_group`, §6.2 build script, §6.4 auditor-reports-never-discards, §12.1 row universe
and the two visibility flags, §12.4 speed source labelling, §12.5 no blending across protocols,
§12.6 unusable threshold, §12.7 pairwise tie rule.

Amended by this document:

| M1 item | M2 amendment |
|---|---|
| §5.7 `fits = RSS < 7.4 and swap == 0` | already corrected by R48; §11 adds `marginal` and `does not reproduce` |
| §5.3 index = equal-weight mean of fixed categories | categories become **protocol-scoped data** (§10.4) |
| §6.1 one record per (model, benchmark, protocol, run date) | add `run_id`; a "run date" is no longer identity |
| §6.1 records aggregated only when `comparable_group` matches | also require a **recorded** identity, and refuse when it is ambiguous (§8) |
| §6.3 dashboard sections | restructured per §12; the section *set* grows, none is dropped |
| §12.2 instruction-following excluded from the headline | true for `standard-100-v1`; the new protocol has a genuine instruction-following category |
| §12.6 unusable threshold | unchanged, and extended to the new protocol's own failure modes (§10.6) |

## 6. The suite

One protocol, three suites, one item set each, frozen by digest (§8.1). All three are scored
from generated text by deterministic local code with **no LLM judge and no execution**.

### 6.1 IFEval — instruction following

- Source `google/IFEval`, file `ifeval_input_data.jsonl`, 207,111 bytes, dataset revision
  `966cd89545d6b6acfd7638bc708b98261ca58e84`. 541 prompts, 25 verifiable instruction types,
  1–3 constraints per prompt, each constraint carrying machine-readable `kwargs`.
- **Headline metric: prompt-level strict accuracy** — the fraction of prompts for which *every*
  attached instruction passes. Secondary: instruction-level strict accuracy, and both loose
  accuracies. Rationale: prompt-level strict is the paper's harder, all-or-nothing metric and
  the one that matches what a user experiences; instruction-level is reported because it is the
  diagnostic that shows partial compliance.
- **No chance baseline**; normative = raw × 100 per §5.2. A model can score 0 and that is a
  measurement.
- **The 25 checkers are reimplemented in stdlib Python.** The official implementation is Apache-2.0
  but depends on `nltk`, `langdetect`, `immutabledict` and `absl`, which the hard constraint
  forbids. Consequences, both recorded:
  - `checker_version` is part of the suite digest. A checker change is a **new protocol**, not a
    re-run, because it changes the numbers.
  - `language:response_language` needs language detection. A stopword heuristic would produce
    false negatives, which in a prompt-level all-or-nothing metric become whole-prompt false
    failures. **Decision: any prompt whose only unscored instruction is a language check is
    excluded** — removed from numerator *and* denominator, with the count and the reason rendered
    and shipped in the CSV/JSON. This is the existing `correct: None` convention (§6.1 of the
    plan; M1 Review Focus #1) applied to a new cause. **[owner]** §15 Q5.
  - `length_constraints:number_words` and friends interact with the output cap. The runner caps
    output at 512 tokens; a prompt whose constraint requires more than ~400 words can then never
    pass. **Decision: those prompts are eligible only if their required length is ≤ 300 words**
    (the 300-word prompts can still pass inside 512 tokens); longer ones are excluded with the
    count recorded. **[guess]** how many prompts this removes; the freeze step records it.

### 6.2 MMLU-Pro — knowledge and reasoning

- Source `TIGER-Lab/MMLU-Pro`, split `test`, 12,032 items across 14 disciplines, dataset revision
  `b189ec765aa7ed75c8acfea42df31dfae71f97be`; upstream file
  `data/test-00000-of-00001.parquet` = 4,144,185 bytes, sha256
  `0e24a191921c2f453518a537a8b2117bd137e7714d4ef1565e9ba06c1ecb9ad8`.
- **Options are 10 for 83% of items and fewer for 17% (mean 9.47).** A single chance baseline of
  0.1 is therefore not defensible over the whole set. **Decision: only items with exactly 10
  options are eligible.** Rationale: one baseline, one `num_choices`, and the existing
  lock-tested `chance_corrected_score` is used unchanged; the 17% are the items whose
  unreasonable distractors were manually removed, so the filter is a quality filter rather than
  a difficulty filter. Cost: ≈2,045 items dropped; the count is recorded and rendered.
  Rejected alternative: per-item normalisation `(correct_i − 1/k_i)/(1 − 1/k_i)` averaged over
  items, which generalises §5.1 but silently changes the estimand and makes the mean of ratios
  not the ratio of means.
- **Prompt: zero-shot, answer letter only, output capped.** Published MMLU-Pro numbers use
  5-shot CoT. Five exemplars ≈ 1,000 prompt tokens per item; at the measured 147 tok/s prefill
  (best case, MiniCPM5-1B) that alone is ≈34 min *per model* of pure prefill. With a cooldown-free
  4-core 15 W laptop, CoT is not affordable and reasoning is already switched off project-wide
  (`--reasoning off`, frozen profile). **Therefore our MMLU-Pro numbers will sit well below every
  published figure and must be labelled, in the cell and in the methodology block, as
  "zero-shot, answer-only, not comparable to published MMLU-Pro results".** Prompt template is
  versioned and hashed into the suite digest.
- Chance correction per §5.1 with `num_choices = 10`; normative per the same function.

### 6.3 BFCL — tool and function calling

- Source `gorilla-llm/Berkeley-Function-Calling-Leaderboard`, dataset revision
  `61fc0608cfd831fcfbbaa676ebdfef0ed963eeda`. Plain JSON, stdlib-readable:
  `BFCL_v3_{simple,multiple,parallel,parallel_multiple,java,javascript,irrelevance}.json` with the
  matching `possible_answer/BFCL_v3_*.json` where one exists.
- **Categories and sizes** (non-live, single-turn): `simple` 400 (Python),
  `multiple` 200, `parallel` 200, `parallel_multiple` 200, `java` 100, `javascript` 50 —
  **AST-scored, total 1,150** — plus `irrelevance` 240, which is scored by **abstention**, not by
  AST.
- **Headline: pooled AST match over the 1,150**, excluding `irrelevance`. Rationale: this is
  BFCL's own convention — the field reports irrelevance as a separate hallucination measure and
  does not average it into the AST average. Averaging it in would let a model that never calls
  anything outscore a model that calls the wrong thing.
- `irrelevance` is reported as its own labelled column ("abstention / hallucination measure"),
  never in the headline, and marked as such.
- **Scoring is not "substring match".** The brief describes it that way; the published checker
  matches the function name, the required parameter set, and each parameter's **value against a
  list of acceptable values** with documented normalisations. A naive substring implementation
  would be wrong in both directions (accepting `get_weather` for `get_weather_forecast`, rejecting
  `"Paris"` for `"paris"`). **Decision: implement name + required-parameter + normalised value
  matching against `possible_answer/`, with the normalisation set written down, unit-tested, and
  versioned into the suite digest.** The value normalisations that must be covered:
  case-insensitive string equality, membership in an acceptable-values list, numeric tolerance,
  boolean/numeric equivalence (`0`/`False`), list order independence, and nested object equality.
  **[unverified]** the exact upstream normalisation set; the implementer must read the pinned
  `possible_answer` fixtures and pin behaviour with tests built from them rather than from
  folklore.
- **No chance correction** (normative = raw × 100, §5.2). There is no defined 1/k baseline: the
  function is chosen from a variable-length list and the arguments are effectively unbounded.
  Recorded as a deliberate decision, not an omission.
- **Tool-call acquisition is recorded per item.** The harness passes the item's function list to
  `llama-server`'s `tools` field with `--jinja` and reads `tool_calls` back. Where the server's
  template handling fails, the raw content is parsed as a fallback. Per item we record
  `tool_parse_mode ∈ {native, fallback, none}`. **Decision: a model whose `none` rate exceeds 50%
  of its BFCL items is not reported as a low-scoring model — it gets an audit finding of kind
  `invalid_under_settings` naming the model, the chat template the server reported, and the
  measured parse-failure rate, and its BFCL cell carries the badge.** This generalises R39: the
  failure is in our settings, not proven in the model.

### 6.4 Explicitly excluded, with the reason

| Suite | Why not |
|---|---|
| GPQA-Diamond | 0.8–4B models floor near chance; the axis is uninformative at this size |
| MATH-500 | same; GSM8K already covers arithmetic reasoning and is comparable within-run |
| LiveCodeBench | harness cost dwarfs the model cost; execution volume is out of budget |
| Aider polyglot | six language toolchains; EvalPlus already covers execution-based coding |
| Terminal-Bench | CPU-only, 4 cores, no sandbox budget |
| BFCL `live_*`, `multi_turn_*`, `rest`, `sql` | execution/multi-turn/stateful; the cheap deterministic subset is the point |
| MMLU-Pro with CoT or 5-shot | §6.2; prefill cost and `--reasoning off` |

## 7. What the suite costs on this hardware

This section exists because the brief's estimate and the confirmed suite do not agree, and the
disagreement changes the design.

Cost model, per model:

```
seconds ≈ Σ_items ( prompt_tokens / prefill_rate + output_tokens / decode_rate )
```

Total across models scales with `Σ_models 1/rate`, so the slow tail (Nanbeige 3.33 tok/s,
NeoHorse 4.25, Phi-4-mini 6.29 in the legacy in-run data) dominates the sum.

Rates: **[guess]** fleet decode 5–20 tok/s (legacy in-run span 3.33–26.42; llama-bench
tg128 1.5–28.3), fleet prefill 40–150 tok/s (one clean measurement: 147 tok/s). Per-item token
counts: **[guess]** IFEval 200 prompt / 220 output, MMLU-Pro 400 / 40, BFCL 600 / 70 — all to be
replaced by the pilot's measured values in §9.9.

| Row | IFEval | MMLU-Pro | BFCL | Tokens/model | Estimated sweep |
|---|---:|---:|---:|---:|---:|
| **A — recommended** | 60 | 150 | 120 | 144k prefill / 27.6k decode | **≈ 20–24 h**, ≈16–19 h with prompt caching |
| **B — budget-fitting** | 40 | 100 | 80 | 96k / 18.4k | **≈ 12–16 h**, ≈10–12 h with caching |

Resolution at p = 0.5 (95% half-width, `1.96·sqrt(p(1−p)/n)`):

| Suite | Row A n | Row A resolution | Row B n | Row B resolution |
|---|---:|---|---:|---|
| IFEval prompt-level strict | 60 | ±12.7 pp | 40 | ±15.5 pp |
| MMLU-Pro | 150 | ±8.0 pp | 100 | ±9.8 pp |
| BFCL pooled AST | 120 | ±9.0 pp† | 80 | ±11.0 pp† |

† The pooled BFCL figure is a mean over categories of very different difficulty
(simple_python ≈0.93 vs simple_javascript ≈0.22 in published data), so its true spread exceeds
the binomial standard error. The page must say so; per-category columns are the honest detail.

**The finding: the confirmed suite at the sample sizes that make it worth running is a 20–24 hour
sweep, not 10–16 hours.** Row B fits the stated window and buys IFEval at ±15.5 pp, which cannot
distinguish a model that follows instructions reasonably from one that mostly does not — the
exact question IFEval is being added to answer. **[owner]** §15 Q1. My recommendation is **Row A,
run staged**: stage 1 = the models the owner actually uses, stage 2 = the rest, with §9.4's
resumability making the staging free and the page rendering honest partial coverage throughout.

Two levers are available either way and must be recorded, not assumed:
- **Prompt caching** (llama-server default, `--cache-prompt`) saves 30–50% of prefill when a
  prefix is shared, at the cost of a comparability caveat (research note, M1 ledger: keyed
  per-server, never share a server across models). Decision: keep caching **on**, restart the
  server per model so the cache is per-model (matching the existing `run_server` pattern), record
  the setting verbatim, and audit-check that item 1's prefill time exceeds item k's.
- **Output caps** bound the tail: 512 tokens for IFEval, 64 for MMLU-Pro, 256 for BFCL. A cap hit
  is recorded per item and counted as a failure per §5.5, never retried.

## 8. Protocol identity, run identity, and the refusing selector

This is the structural fix (item (b)). The defect: identity currently lives in a directory name.

### 8.1 Three levels, three names

| Level | Field | Where | Meaning |
|---|---|---|---|
| Comparability | `comparable_group` | every record and every artifact | "these numbers may be aggregated together" |
| Run identity | `run_id` | every artifact, every record, every provenance row | "this is which run of it" |
| Primary selection | `primary_run_id` | the protocol's `manifest.json` | "this is the run the page reports when a group has more than one" |

M1 conflated the first two. The rename is not cosmetic: after this milestone a changed
`comparable_group` means *the numbers are no longer the same kind of number*, while a changed
`run_id` means *the same kind of number, measured again*. Those are the two facts the dashboard
needs to distinguish, and today it can only express the first.

- **[decision]** `comparable_group` for the new protocol is
  `f"{protocol}:{suite_digest[:12]}"`, where `suite_digest = sha256(canonical_json({sources,
  item_selection, counts, prompt_template_version, checker_version, scorer_version}))`. A changed
  item, prompt template, checker or scorer therefore yields a **different group**, so nothing can
  be silently merged across a checker change. The human-readable `protocol_version`
  (`capability-suite-20261016`) is carried beside it for labels.
- **[decision]** `run_id` is **minted once and persisted**, never recomputed:
  `run_id = f"{suite_digest[:12]}-{settings_digest[:8]}-{sequence:02d}"`, with `sequence` the
  lowest non-negative integer not already recorded for that `(protocol, suite_digest,
  settings_digest)` in the results tree. Deterministic **given the tree**, independent of any path,
  stable across renames, and different for a deliberate re-run. A resume reuses the recorded
  `run_id`; it does not mint a second one.
- **[decision]** records produced from legacy artifacts that never carried a `run_id` get a
  **derived** one, `legacy:{protocol_version}:{sha256(source_path + source_mtime)[:8]}`, and the
  provenance row states "run identity derived from the artifact, not recorded". Derived is not
  the same as recorded and the page says which it is. This is what lets the fix apply to
  Standard-100 without re-running it.
- **[decision]** artifacts live at `results/<protocol_version>/runs/<run_id>/` and loaders find
  them by globbing `runs/*/manifest.json` and reading `run_id` **from inside the file**. A
  directory whose name disagrees with the `run_id` inside it is **not** silently accepted: the
  loader records it, and the auditor emits a finding. This is the rename-detector the brief asks
  for; it costs three lines and it is the difference between "the id is recorded" and "the id is
  recorded and the paperwork is checked".

### 8.2 The refusing selector

`score._sole_record(records)` keeps its signature and its existing rule (more than one
`comparable_group` → `None`), and gains three cases:

1. exactly one `run_id` in the group → that record;
2. more than one `run_id` in the group, and exactly one record carries the group's recorded
   `primary_run_id` → that record, **and** the others are retained as `withheld_with_reason`
   so the page can show that repeats exist and whether they agree;
3. anything else — no recorded primary, two records claiming it, or an unreadable manifest →
   `None`, plus an audit finding `ambiguous_run_identity`.

The invariant, stated for the builder and tested: **an un-ordered duplicate is never resolved by
sort order.** Today's `records[0]` is exactly that resolution, and it is the defect.

### 8.3 What this changes for the shipped page

Nothing, on the current tree: every `(model, metric, group)` there has exactly one record, so
case 1 applies and the bytes must be identical. Criterion 5 in §14 makes that checkable rather
than asserted. The mechanism is exercised by the new protocol first, which is where repeats are
expected.

### 8.4 Repeats, represented

- Repeats stay in the artifact set as separate `run_id`s under the same `comparable_group`, and
  they **are** ingested into the evidence store — that is the point of §8.2's case 2.
- For a metric, the page reports the **primary** run's value and a visible marker whenever any
  other run in the group differs by more than the metric's recorded tolerance. For the fit
  verdict, disagreement is a verdict in its own right (§11.3).
- The existing `clean-baseline/repeat-20261016/` artifact is **not** migrated into the store. It
  is rendered by the frozen bespoke path (R52), which already shows both runs and states the
  disagreement. Migrating it would change the shipped page's bytes, and the two mechanisms would
  then have to agree exactly, for no user-visible gain. Recorded as a deliberate deferral with the
  reason, rather than an omission.

## 9. The runner

### 9.1 Two scripts, one gate

- `scripts/fetch_capability_suite_data.py` — the **only** place in this milestone that touches the
  network. Requires `--download` and an interactive `y`; without it, it prints the plan and exits
  0 having made no request. On download it writes `tasks/capability-suite-v1/sources.json`
  (per file: URL, dataset revision, sha256, byte size, retrieval timestamp, licence) and the frozen
  `items.jsonl`. It refuses if free disk after the fetch would fall below 2 GiB.
  **[decision]** MMLU-Pro is fetched as **rows via the datasets-server JSON API**, 100 rows per
  request, not as parquet — stdlib `json` cannot read parquet and this project has no third-party
  reader in `scripts/`. **[unverified]** that the rows endpoint returns `question_id`, `options`,
  `answer_index`, `category` unchanged; the fetch step verifies the field set and the item count
  (must be 12,032) and refuses otherwise.
- `scripts/run_capability_suite.py` — the runner. Reads the frozen `manifest.json` +
  `items.jsonl` only. **No network in this path**, asserted by a test that imports the module
  graph with a socket-blocking guard.

### 9.2 Frozen items, in the Standard-100 house style

`tasks/capability-suite-v1/manifest.json` + `items.jsonl`, mirroring
`tasks/standard-100-v1/`: per-item `payload_sha256`, per-source pinned `revision`, a recorded
`seed` (42), a recorded selection rule, and the overall `suite_digest`. The loader
(`capability_suite/data.py`) verifies every payload hash and refuses on mismatch, exactly as
`standard100/data.py:materialize_manifest_sources` does. Items are frozen into JSONL so the
runner never parses parquet, never resolves an upstream path, and never needs the network — the
same trick Standard-100 already uses, and the reason none of this can break offline.

**[decision]** Subsampling is deterministic and recorded: within each stratum, items are ordered by
ascending `sha256(f"{suite}|{seed}|{stratum}|{item_id}")` and the first `k` taken — the
Standard-100 selection rule, reused.

| Suite | Strata | Default n | Allocation |
|---|---|---:|---|
| IFEval | the 25 instruction types | 60 | round-robin over types so every type appears at least twice |
| MMLU-Pro | 14 disciplines | 150 | proportional to population, floor 3 per discipline |
| BFCL | 6 AST categories + irrelevance | 120 + 24 | equal allocation (20 per category, 24 irrelevance) |

Equal allocation for BFCL is deliberate and disclosed: proportional allocation would give
`javascript` (50 of 1,150) two items, and `javascript` is one of the most discriminative
categories at this model size. On the page, per-category n is printed for every column.

### 9.3 Execution

Per model, in a fixed sorted order:

1. Preflight (once per sweep): read `/proc/meminfo`; refuse below the contention floor (§9.5);
   hash every recorded model file (§9.6); verify the frozen items; verify free disk; print the
   plan with the exact sample sizes and the token budget.
2. Per model: re-check contention; re-hash only this model's file; start `llama-server` with the
   frozen profile plus `--jinja`; run IFEval, then MMLU-Pro, then BFCL; stop the server; write the
   model's block; cooldown (§9.8).
3. Record. Failure of one model never stops the sweep.

Server command, extending the existing `external_benchmark_runner.llama_server_command`:
`-t 4 -ngl 0 -c 4096 --parallel 1 --temp 0 --seed 42 --reasoning off --jinja`.
**[decision]** `-t 4` is the frozen profile, confirmed by measurement (R48's Steps 1–2: `-t 4`
beat `-t 8` on every model, contradicting the published figure for this CPU family). `--jinja` is
new and required for tools; it also changes template rendering, so it is recorded in the settings
block and stated on the page.

Sampling: `--temp 0 --seed 42`, greedy, matching Standard-100. Determinism per item is expected
but **not promised**: llama.cpp is bit-exact per build and thread count, but the
`OutputLoopDetector` interacts with timing. The runner records the setting and does not claim
bit-identical generations; it claims recorded ones.

### 9.4 Resumability — the requirement that makes a 20-hour run acceptable

- Per-item checkpointing to `<run_dir>/<model_key>/items.jsonl`, appended and `fsync`ed
  immediately, in the Standard-100 format: `task_id`, `suite`, `status`, `response`, `correct`,
  `failure_type`, `elapsed_seconds`, `prompt_tokens`, `completion_tokens`,
  `prompt_tokens_per_second`, `generation_tokens_per_second`, `tool_parse_mode`,
  `manifest_digest`, `model_fingerprint`, `settings_fingerprint`, `run_id`.
- Resume skips a task only when `manifest_digest`, `model_fingerprint` and
  `settings_fingerprint` **all** match. A mismatch refuses rather than mixing (Standard-100's
  rule, reused because it is right).
- A malformed **final** line is repaired; a malformed interior line fails loudly. Duplicate
  matching records are rejected (`standard100/runner.py:completed_task_ids`, reused).
- Atomic writes (`tempfile.mkstemp` + `os.replace`) and provenance **merge rather than replace**
  on every artifact write, so a subset re-run can never truncate another model's provenance
  (R50's rule, reused because it was learned the hard way).
- One failure is one failure: a crashed server is restarted, the item is recorded as failed, and
  the sweep continues. A model with `N` consecutive failures (default 5) is marked
  `aborted_after_failures`, recorded with the reason, and the sweep moves on.

### 9.5 Contention refusal

The existing guard is validated, not re-invented: `run_clean_baseline.check_contention(available,
threshold=3.3)` reads `MemAvailable` **before** the run and refuses below the floor, and it refuses
when the kernel reports nothing rather than guessing. Evidence it is set right: the clean baseline
started above 3.3 GiB and its *during-run* minimum dipped to 3.235 GiB, so the floor is correctly a
floor on the pre-run reading and must not be applied to the during-run figure.

**[decision]** Reuse the function unchanged, and change *when* it is called: at preflight **and
before every model**. A 20–24 hour sweep is long enough for a browser to open at hour three. A
refused model is recorded as `refused_contended` with its reading and skipped; three consecutive
refusals abort the sweep with a message naming the process to close. Rationale: skipping one model
is recoverable by re-running, aborting hour 14 is not.

### 9.6 Model provenance and the hashing cost

The re-reviewer's open note stands: `guard_unchanged` re-hashes the **whole** artifact on every
invocation, which for 18 models × ~2 GB is ~36 GB of hashing — fine once, unacceptable per model.
**[decision]** hash the full recorded set **once at preflight**, and per model re-hash only that
model's file (≈2 GB, a few seconds) before measuring it. A model whose digest changed aborts
before it is measured, with the message naming both digests. The full-set preflight hash is what
catches a changed file for a model this sweep is not measuring.

### 9.7 Telemetry, recorded from the first item

Per model, written into `runs/<run_id>/<model_key>/resource.json`:

| Field | Source | Why |
|---|---|---|
| `peak_rss_gib` | the **server** process's `/proc/<pid>/status:VmHWM` | kernel high-water mark, not a sample that can miss the peak |
| `swap_in_gib` | `/proc/vmstat pswpin` delta across the model | the corrected fit rule's pressure signal (R48) |
| `swap_out_gib` | `/proc/vmstat pswpout` delta | recorded, **not** used for the verdict; on zram it is housekeeping |
| `available_ram_gib` | minimum `MemAvailable` observed | the headroom limb |
| `available_ram_pre_gib` | `MemAvailable` before the model | the contention check's input, kept per model |
| `wall_seconds` | monotonic clock | cost accounting and the pilot's calibration |
| `prompt_tokens`, `completion_tokens`, `items_completed`, `items_failed` | per-item records | cost + the failure rate |
| `max_context_used_tokens` | max prompt+completion across items | the KV size the verdict is valid at |
| `cpu_temp_start_c`, `cpu_temp_end_c` | hwmon/thermal when present, else absent | thermal disclosure, best-effort |
| `cooldown_seconds` | recorded setting | thermal control |
| `server_settings` | the exact argv | §9.3; copied verbatim, never paraphrased |

`peak_rss_gib` is the **server's** RSS, not the runner's: the runner is a thin client and measuring
it would be meaningless. The sampler is a new, small, threaded observer of an arbitrary pid that
reuses `run_clean_baseline`'s existing `/proc` parsers (`parse_meminfo`, `parse_vmstat`,
`parse_vmhwm`, `page_size`) by import — **one implementation of each parser in the tree**, because
two would drift. `run_clean_baseline.measure()` itself is left untouched; its child-process model
does not fit an HTTP client, and the frozen file stays frozen.

**[decision]** Every per-item record carries `prompt_tokens`, `completion_tokens` and elapsed
seconds. This is what makes §7's guesses replaceable by measurements, and what lets the audit
detect an impossible elapsed time on the new protocol the way it already does on Standard-100.

### 9.8 Thermal control

- A recorded `--cooldown` (default 60 s) between models. The legacy `llama-bench` runs had no
  cooldown at all (`--delay` defaults to 0) and averaged every repetition, so their spread folds
  thermal drift into the mean; the clean baseline added `--delay 5` between reps.
- CPU temperature sampled at the start and end of each model when a sensor exists, recorded as
  absent otherwise. Never a verdict, always a disclosure.
- The run is intended to happen unattended and plugged in. **[owner]** §15 Q4: if the laptop must
  be usable during the sweep, contention refusal will skip models rather than degrade them, and
  that is the designed behaviour — but the owner should know which trade they are choosing.

### 9.9 The pilot, and how the sample size is actually fixed

Before the sweep, run **10 items per suite** on the fastest and the slowest installed model, in
the real runner, writing a real artifact. Measure per-item prompt/output tokens and rates. Then:

- compute the projected sweep time for the row chosen in §15 Q1;
- if it exceeds the owner's window, reduce item counts using the single documented knob
  (`--ifeval-items`, `--mmlu-pro-items`, `--bfcl-items`), never by silently truncating strata;
- freeze the final counts and allocation into `manifest.json`, recompute `suite_digest`, and
  record the pilot's measurements in `results/capability-suite-20261016/pilot.json` as evidence
  for the chosen counts.

**[decision]** The pilot's numbers, not this document's table, are the authority on cost. §7's
table exists to show that the stated budget and the stated suite disagree; the pilot resolves it
with measurement.

## 10. Scoring

### 10.1 IFEval

- `correct` = 1 when every attached, scored instruction passes strict; `n` = scored prompts.
- Normative = `correct/n × 100` (§5.2).
- Secondary records, not in the index: `ifeval_instruction_strict` (`correct`/instruction
  instances), and both loose accuracies as counts only.
- Exclusions (§6.1) reduce `n`; the coverage note says how many prompts the language and
  word-count filters removed and why.

### 10.2 MMLU-Pro

- `correct` = 1 when the extracted letter equals `answer_index`; extraction failure is a failure,
  not an exclusion (§5.5).
- Normative = `chance_corrected_score(correct, n, 10)` (§5.1), displayed with the raw rate beside it.
- The extraction-failure rate is its own reliability record for this protocol, because at 0.8–4B
  the inability to emit a parseable letter is a real, decision-relevant failure mode.

### 10.3 BFCL

- Per item, `correct ∈ {0,1}` by §6.3's matching; unparseable output is a failure.
- `bfcl_ast` = pooled over the 1,150-item AST strata, normative = raw × 100 (§5.2).
- `bfcl_irrelevance` = abstention accuracy over 240 items, reported separately, never pooled.
- Per-category columns are rendered with their own n; no per-category winner claim is made at
  n≈20 (§3).

### 10.4 The new index, and its separation from Standard-100's

- **[decision]** `INDEX_CATEGORIES` becomes protocol-scoped data:
  `INDEX_CATEGORIES_BY_PROTOCOL = {"standard-100-v1": (...5 legacy categories...),
  "capability-suite-20261016": ("ifeval_prompt_strict", "mmlu_pro", "bfcl_ast")}`. `score.py`
  gains a protocol-scoped entry point; the existing function keeps working for Standard-100.
  Without this, a metric name appearing under two protocols would resolve to `None` (correctly
  refused, R49) rather than to each protocol's own value (correctly scoped) — the refusing guard
  would blank a category instead of scoping it.
- The new index is the equal-weight mean of those **three** normed categories, with the same
  propagated half-width rule as §12.7. It is **not** the same number as Standard-100's
  four-and-a-bit category mean, and the page says so in one sentence, in the protocol header, not
  in a footnote: *"This index is the mean of three categories from this suite. The Standard-100
  index is the mean of four different categories. They are not comparable and no difference
  between them is computed anywhere on this page."*
- **[decision]** Two protocol indices are never plotted on one axis. The Pareto view is
  **protocol-scoped**: a selector chooses which index is on the y-axis, or the chart is drawn once
  per protocol. A single chart mixing a 4-category and a 3-category mean would be a false
  equivalence, which is the §4 anti-goal.

### 10.5 Sample sizes, power, and what these numbers cannot say

- Every cell carries n and the 95% interval; categories below n=30 keep M1's low-power badge
  (§5.6), which at these sizes will fire on most sub-category cells and should.
- The subsample is **shared across models**, so model-to-model comparisons are paired and the
  unpaired interval-overlap tie rule is therefore conservative. Stated on the page as an argument
  that the tie rule does not over-claim. **[decision]** No paired test (McNemar, bootstrap) is
  implemented in this milestone — it would produce a *less* conservative tie relation than the one
  §12.7 chose deliberately, and changing the tie rule is not in scope.
- Categories are treated as independent for index propagation (§12.7), which is optimistic when a
  weak model is weak everywhere; the existing tie rule's deliberate over-tieing absorbs that.
  Stated, not fixed.
- Pooled BFCL's heterogeneity (§7 footnote) is disclosed in the cell, not the methodology block.

### 10.6 Usability on the new protocol

`unusable` keeps both §12.6 limbs where the inputs exist, and gains one new cause that is specific
to generated text: **a model whose suite-wide unparseable-output rate exceeds 50% is flagged
`unusable_under_settings`** with the failing checkers named. This is R39's framing, applied to a
new protocol: the finding is about our settings and our parsers, and it never deletes a row.
Reliability for this protocol is its **own** panel (loop-stops via the existing
`scripts/loop_detection.py` `OutputLoopDetector`, capped-output rate, parse-failure rates,
tool-parse `none` rate). The app-generation panel is reused unchanged and stays labelled as the
app-generation protocol (§12.5: never blended).

## 11. The corrected fit rule, applied properly

### 11.1 The criterion

Unchanged in form from the R48-corrected spec, and now computable for the new protocol because its
runs record the inputs:

```
fits  iff  peak_rss_gib < RAM_BUDGET_GIB (7.4)
      and  swap_in_gib <= NEGLIGIBLE_SWAP_IN_FRACTION (0.02) × peak_rss_gib
      and  available_ram_gib > peak_rss_gib
```

`pswpout` (swap-out) is recorded and **never** used as a verdict input: on this zram machine the
kernel opportunistically compresses cold anonymous pages, so swap-out measures housekeeping. The
live measurement that motivated the correction — 1072 MiB peak RSS at 3.9 GiB available still
producing ~49 MiB swap-out against ~1.3 MiB swap-in — is the citation for that, and the new
protocol's own `swap_out_gib` column will show the same pattern on every model. That is expected,
not a finding.

Two disclosures the page must carry because the criterion's meaning depends on them:

- **[unverified]** the model file is memory-mapped (llama.cpp's default; the frozen profile does
  not pass `--no-mmap`). Resident file-backed pages count in RSS but are reclaimable without
  swap, which is why the third limb is satisfiable at all — MiniCPM5-1B fit cleanly at 1.047 GiB
  RSS against 3.235 GiB available. **The implementer must record `no_mmap` in the settings block
  and verify by probe that RSS with `--no-mmap` is materially private memory.** If the probe shows
  the default is not mmap, the limb's meaning changes and the methodology text must change with it.
- The verdict is valid **at the recorded context** (4096) and the recorded
  `max_context_used_tokens`. KV grows with the longest prompt plus its generation, and BFCL's
  `parallel_multiple` prompts run to ~1,249 tokens, so the new protocol's peak RSS for one model
  is not the same quantity as Standard-100's for the same model. Both numbers are labelled with
  their context; neither is presented as the model's RAM requirement in general.

### 11.2 `marginal` — the band

R52 measured a ~95% swing flipping MiniCPM5-2B's verdict between two runs of the same committed
runner, at 3.0% swap-in against a 2% threshold. A verdict that turns on 1 pp of a ratio is not a
verdict.

**[decision]** Add `FIT_VERDICT_MARGINAL = "marginal"`: when the swap-in share falls inside
`[0.5 × threshold, 2 × threshold]` = **[1%, 4%] of peak RSS**, no fit/non-fit claim is made; the
cell reads `marginal`, gives the share, the band and the reason, and the page states that the
verdict is not robust at this distance from the threshold. The band constant is printed on the
page and overridable, exactly as the §12.6 thresholds are. Rationale for a factor of two either
side: it is the smallest band that would have absorbed the one measured flip, and it is stated as
a judgement rather than derived from a distribution we do not have. **[guess]** that 2× is wide
enough; the sweep's own two-run comparisons will test it.

### 11.3 `does not reproduce` — repeats

- One run in the group for a model → that run's verdict.
- Two or more runs, all landing on the same verdict → that verdict.
- Two or more runs disagreeing across `{fits, does not fit, marginal}` → verdict
  **`does not reproduce`**, with every run's figures listed (RSS, swap-in, available, the share)
  and the statement *"two runs of the same committed runner disagree, so this verdict is not
  settled"* — R52's sentence, promoted from a bespoke case to the general rule.
- A run missing `swap_in_gib` or `available_ram_gib` → `indeterminate`, naming the missing key
  (R49's distinction: a withheld metric and an absent metric get different reasons).

`fit_verdict` therefore has six values, not four: `fits`, `does not fit`, `marginal`,
`does not reproduce`, `indeterminate`, `not measured`. The renderer's unknown-verdict guard must
be extended, not removed — it is the guard that keeps a new state from being silently mislabelled.

### 11.4 What the new protocol buys here

The new protocol's runs are the **first dataset in this project that can state a fit verdict at
all**. That is a headline result and the redesign must make it prominent: the resource section
leads with it, and the corrected M1 headline ("no model fit alongside a ~5 GiB browser, and the
fit test could not tell kernel housekeeping from real pressure") is stated next to it as the
reason the Standard-100 rows say `indeterminate`.

## 12. The redesign (mockup first, implementation gated on approval)

### 12.1 Direction

Calm, dense, legible, and explicitly *not* louder-but-emptier. Concretely:

- A proper typographic scale (not one 15 px size with weight tweaks), a warm-neutral surface, one
  accent, and semantic status colours that are also **never the only encoding**.
- Status is always glyph + text + colour. A tie is never a colour; a low-power sample is never an
  italic; an em dash is never a blank.
- Dark mode via `prefers-color-scheme`, plus a small toggle that sets a `data-` attribute. The
  toggle is progressive: with JS disabled the page is complete and readable.
- A sticky **protocol rail** at the top, always visible, naming the protocol and version of
  everything below it. This is the affordance that makes the whole page safe to read quickly.
- A section nav with a count badge on the audit section, so the audit cannot be forgotten
  (§4 anti-goal: relegating the caveats below the fold).
- Print stylesheet for the tables — the M1 deferred minor (provenance clipping in a PDF capture)
  is fixed here, because a redesign that keeps a known print defect is not a redesign.
- The tables stay tables, sortable without a JS library, keyboard-operable, with `scope`, an
  accessible name per table and `aria-sort`. M1 scoped the sort handler to `#quality-table`;
  with one quality table per protocol that must generalise to every sortable table, which is a
  test, not an incidental.

### 12.2 Structure

```
Header:          title · generated-at (newest input mtime) · "one self-contained file, offline"
Protocol rail:   [ Capability suite (new, default) ] [ Standard-100 v1 ] [ Clean baseline ]
                 each with version, run-id (or "derived"), and a one-line "what this measures"
Per protocol:
  1 Recommendation strip   — best per axis for THIS protocol, restricted to installed & usable
  2 Headline table         — model × this protocol's index and categories, n in every cell,
                             pairwise tied-with column, low-power badges, partial-coverage badge
  3 Pareto                 — this protocol's index vs decode tok/s; source-labelled points;
                             protocol-scoped by construction
  4 Resource fit           — the six fit verdicts, swap-in share, headroom, context, mmap
  5 Reliability            — this protocol's own panel (parse failures, loop-stops, caps)
  6 Measurement conditions — settings verbatim, contention readings, thermal, checker version,
                             dataset revisions, suite digest, run-id, per-run telemetry
  7 Provenance             — one row per evidence record, with run-id and derived/recorded flag
Shared across protocols:
  8 The model universe     — every model, installed/measured flags, size, quant; never filtered
  9 Cross-protocol warning — "these protocols measure different things; no comparison is made"
 10 Audit                  — defects AND examined-and-cleared, with inline markers on rows
 11 Methodology and limits — every binding claim, incl. the two-indices-are-not-comparable
                             sentence, the fit criterion, the tie rule, the thresholds
```

The model universe and the audit are deliberately **shared**, not duplicated per protocol: a
model that is unusable under one protocol must remain visibly the same row under another, or the
page starts telling two stories about one laptop.

### 12.3 The honesty affordances, and how each survives

The brief's list is non-negotiable. Named here with its mechanism and its test:

| # | Affordance | How it survives | Test |
|---|---|---|---|
| 1 | **Pairwise tie markers** | kept as the `tied_with` column *and* an inline marker on the index cell; never replaced by a rank or a colour; the display cluster is labelled as grouping-only (R36) | a fixture with a known pair renders both cells marked and the cluster column labelled |
| 2 | **Low-power badges** | per-cell badge, plus a per-table line stating the smallest resolvable difference at that n | a fixture with n=20 renders the badge and the resolution line |
| 3 | **`—` for unscored** | em dash for every missing value, with three visibly distinct reasons: not measured, withheld by a group conflict, not applicable (R49) | counts of em dashes equal counts of missing values in the JSON |
| 4 | **The audit section** | promoted, not demoted: nav badge with a count, inline markers on affected rows, plus the full table and the examined-and-cleared list (R40) | a fixture with one finding renders the badge, the inline marker and the table row |
| 5 | **Protocol labels** | a sticky rail; every number is inside a protocol-labelled container; the suite digest and run-id are printed | every protocol section carries its label, and a cross-protocol comparison string never appears |
| 6 | **Measurement-condition disclosure** | expanded: settings verbatim, contention floor and every per-model reading, cooldown, thermal, checker version, dataset revisions, caps, mmap, context | the rendered text contains each setting's recorded value |
| 7 | **No quality+speed composite** | quality, speed, fit, size stay separate; Pareto is protocol-scoped | a scan asserts no composite score exists as a headline |
| 8 | **Failed/unusable/incomplete models visible** | the shared universe table always contains every model | on real data, all 18 rows are present with their flags |

**Criterion 20 in §14 makes "not quieter" measurable**: the build counts the honesty affordances it
renders and refuses to claim success if the count on equivalent data is lower than Milestone 1's.

### 12.4 The mockup, and the gate

- Deliverable: `docs/superpowers/specs/2026-10-16-milestone-2-mockup.html` — **one self-contained
  file**, no CDN, no external assets, no JS library, opens from `file://` at **1366×768**.
- Content: real model names, real numbers from the shipped artifacts, plausible numbers for the
  capability suite clearly marked as illustrative in a visible banner (`MOCKUP — capability-suite
  numbers are illustrative, not measurements`). A mockup with fake-but-unlabelled numbers would
  itself be the anti-goal.
- It must demonstrate every row of §12.3's table at least once, including: an indeterminate, a
  marginal and a `does not reproduce` fit verdict; a withheld-vs-missing pair; a repeat-disagreement
  note; one equivalence class of tie; a protocol rail with three entries.
- **[decision]** The gate: the owner approves the mockup **in writing** before any change to
  `render.py`/`render_*.py`. The approved mockup is committed and is the visual contract; any
  deviation during implementation is recorded in the plan with its reason.
- Verification for both mockup and implementation: chromium at 1366×768, zero console errors, no
  horizontal page scroll (inner table scroll is fine), and the self-containment scan of §14.

### 12.5 Implementation constraints

- `render.py` is **1089 lines against a ~1200 guard** (M1 final review). **[decision]** the
  redesign splits rather than grows: `render_assets.py` (CSS + JS, extracted further from
  `render_common.py`), `render_suite.py` (the capability protocol's sections),
  `render_shell.py` (rail, nav, universe, cross-protocol warning), keeping `render.py` as the
  composition root so its public API and file name survive, as the M1 reviewer recommended. Each
  new module stays under ~600 lines and gets its own test file.
- The build stays one command: `python3 scripts/build_dashboard.py`. New flags may select an
  output subset; defaults unchanged.
- `index.html` must stay **under 1 MiB** and must not inline per-item outputs. The evidence store
  holds **aggregate** records only — one per `(model, protocol, metric, run)` — so the record
  count grows by roughly 5–8 per model per protocol (~150 records), not by the ~20,000 items. Per
  item detail stays in the artifact, cited by path, mtime and digest. This keeps the page honest
  and small at the same time, and it keeps the build deterministic at a sane cost.

## 13. Carry-forward constraints (unchanged, restated because they are the spec)

- Python 3.10+. **Standard library only**, in every file under `scripts/`. No third-party import
  anywhere, including the fetch step (which uses `urllib.request` from the stdlib).
- **No network** in the render or run path. Downloading is a separate, explicit, gated step.
- **One self-contained HTML** per build: no CDN, no external asset, no JS library, offline
  `file://`.
- **Byte-identical output** across repeated runs on unchanged inputs; no wall-clock, no set or
  dict iteration order in anything scored or rendered.
- **`—` for missing data, never `0`.** Failed, incomplete and unusable models remain visible.
- **No quality+speed composite as a headline** (§5.4).
- **Never merge protocols.** `comparable_group` is enforced, and after §8 it is enforced *with* a
  recorded identity rather than in spite of one.
- Rendered at **1366×768**.
- Tests are `unittest` (pytest is not installed). The existing suite must not weaken.
- `results/` remains untracked (`.gitignore`); nothing under `results/` is modified by the build.

## 14. Acceptance criteria

1. **The existing suite does not weaken.** Every test that passes before this milestone passes
   after it; none deleted, skipped, or loosened. The count before and after is printed. **[unverified]** the
   brief's "385 tests" — a scan finds 439 `def test_` methods under `scripts/tests/`; the builder
   records the real baseline first and reports the discrepancy rather than adjusting tests to hit
   a number (M1 R3).
2. `python3 scripts/build_dashboard.py` runs with **no network and no third-party package**: a test
   imports every module in `scripts/dashboard/` and `scripts/capability_suite/` with a
   `sys.meta_path` guard that fails on any non-stdlib module, and a socket guard that fails on any
   connection attempt.
3. Output is **byte-identical** across two runs on unchanged inputs (HTML, CSV, JSON, audit).
4. **Every score resolves** to a source artifact path, mtime, protocol, protocol version, and
   `run_id` — including the derived-vs-recorded flag.
5. **No Standard-100 or clean-baseline number changes** because the capability suite exists:
   a test renders the page with the suite artifacts absent and with them present and asserts that
   every Standard-100 and clean-baseline cell is byte-identical between the two.
6. **The refusing selector.** A unit test with two same-group records differing only in `run_id`:
   with no recorded primary, `_sole_record` returns `None` and the audit reports
   `ambiguous_run_identity`; with exactly one recorded primary, it returns that record and the
   others are retained as withheld-with-reason; with two primaries it returns `None`. A test
   asserts that no code path resolves the ambiguity by sort order.
7. **Renaming is detected.** A `run_id` inside `manifest.json` that disagrees with its directory
   name is reported by the auditor, and the run is still identified by its recorded id.
8. **A repeat is ingested, not special-cased.** A synthetic two-run capability group produces two
   records in the store and a page that shows the primary and flags the disagreement.
9. **Absent artifacts degrade honestly.** With the capability-suite directory removed, the page
   renders a stated "protocol not supplied" section, does not blank, does not crash, and produces
   the same bytes as the pre-M2 build for the Standard-100 sections.
10. **Resumability, tested with a fake server.** Interrupting mid-model and re-running reuses
    completed items, duplicates nothing, re-measures nothing, and merges provenance without
    truncating models that were not requested. A malformed final JSONL line is repaired; a
    malformed interior line fails loudly.
11. **Contention refusal.** Preflight refuses below 3.3 GiB and says why, making no claim about
    history; the check re-runs before every model and each reading is recorded; a refused model is
    recorded as `refused_contended` and does not abort the sweep.
12. **Telemetry from the first item.** Every run records peak RSS, swap-in, swap-out, minimum
    available RAM, pre-run available RAM, wall time, per-item prompt/completion tokens and
    seconds, and `max_context_used_tokens`; a schema test asserts all of them, and that a missing
    value is `null` rather than `0`.
13. **Fit verdicts.** Unit tests cover all six: `fits` when the three limbs hold; `does not fit`
    with a reason naming the failing limb; `marginal` inside the band; `does not reproduce` when
    two engine runs disagree; `indeterminate` naming the missing key; `not measured`. A test
    asserts `swap_out_gib` alone never changes a verdict.
14. **IFEval checkers.** All 25 instruction types have tests built from the dataset's own `kwargs`
    plus negative cases; the test asserts it exercised 25 types. Any prompt excluded by the
    language or word-count filter is excluded from numerator and denominator, and the count and
    reason are rendered and shipped in CSV/JSON.
15. **MMLU-Pro eligibility.** A test asserts a sub-10-option item is ineligible, that the exclusion
    count is recorded, and that the chance correction uses 10.
16. **BFCL matching.** Name, required-parameter and normalised-value matching are each pinned by
    tests derived from `possible_answer` fixtures: an acceptable-value-list hit passes, a wrong
    function name fails, a string differing only in case passes, a list differing only in order
    passes, an unparseable output counts as wrong rather than being excluded, and
    `bfcl_irrelevance` never enters the AST headline.
17. **Tool-parse health.** A model whose BFCL `none` parse rate exceeds 50% gets an
    `invalid_under_settings` finding naming the chat template and the rate, and its cell carries
    the badge. A test drives this from a fixture; a second test asserts a healthy model is not
    flagged.
18. **Suite digest is load-bearing.** The recorded digest equals the digest recomputed from the
    frozen manifest; changing one item's payload changes it and therefore the
    `comparable_group`; a test asserts both.
19. **The fetch step is gated.** Without `--download` it makes no request and exits 0; with it, it
    records each file's sha256 and byte size and refuses on a count or hash mismatch; the runner
    refuses to start when the frozen items are absent and names the fetch command.
20. **Sample sizes and resolution are visible.** Per-suite n, per-stratum counts, the standard
    error and the resulting resolution are printed by the runner and rendered on the page, and the
    page's numbers equal the manifest's.
21. **The redesign is not quieter.** The build enumerates the eight §12.3 affordances, asserts each
    is present for a fixture that triggers it, and prints a count of rendered honesty markers;
    the count on the shared data is not lower than Milestone 1's equivalent count.
22. **Self-contained and offline.** No `http://`, `https://`, `<script src=`, `<link rel=stylesheet`
    or `@import` anywhere in the output; `index.html` under 1 MiB; no per-item output inlined.
23. **1366×768.** The mockup and the built page are both verified in chromium at 1366×768 with
    zero console errors and no horizontal page scroll; sort handlers are keyboard-operable on every
    sortable table, not only the first.
24. **The mockup gate was honoured.** The committed mockup exists, is self-contained, shows every
    §12.3 affordance, and the record shows owner approval preceded the first change to a
    `render_*.py`.
25. **No composite.** No quality+speed headline; if a weighted secondary view exists it displays
    its weights and is visually secondary.
26. **Nothing existing was modified.** Hash every file under `results/` and every input artifact
    before and after the build and the runner; all unchanged.

## 15. Owner questions

| # | Question | Options | My recommendation |
|---|---|---|---|
| Q1 | **The budget conflict.** The confirmed suite at a useful sample is 20–24 h, not 10–16 h (§7). | (a) Row A, ~20–24 h, resolvable. (b) Row B, ~12–16 h, IFEval at ±15.5 pp. (c) Row A, staged over two nights. | **(c)**, then (a). A 12-hour suite that cannot separate models is 12 hours spent to learn nothing. |
| Q2 | A **`disputed`** fit verdict when two runs of the same group disagree. | no verdict at all (display both), or the primary run wins with a note. | **no verdict** — R52's flip is the reason the state exists. |
| Q3 | Which protocol **leads the page**? | capability suite default, Standard-100 demoted to its own labelled view; or Standard-100 stays the landing view. | **capability suite default** — it is the better suite and the only one that can state a fit verdict. |
| Q4 | Is a genuinely **unattended window** available, laptop idle and plugged in? | yes for a full night (refuse-and-skip on contention is fine); or no, the laptop must be usable (the sweep will skip models). | whichever is true — it changes whether contention refusal should skip or abort, and how staging is planned. |
| Q5 | The IFEval `language:response_language` prompts need a third-party detector. | exclude them, shrinking n with the count disclosed (stdlib-only preserved); or relax the stdlib rule for one dependency. | **exclude and disclose.** The stdlib rule is a hard constraint and the exclusion is honest. |
| Q6 | If the milestone must shrink, what goes? | defer BFCL as a later protocol variant; or cut sample sizes; or cut the redesign's depth. | **defer BFCL.** It is the only suite that can fail per model for harness reasons (chat-template tool parsing), so it carries the most schedule risk per unit of insight, and it is the least load-bearing for "which model should I use". |

## 16. Rollback

- **Additive by construction.** The capability suite lives in its own results directory and is
  read only when present. Deleting `results/capability-suite-20261016/` restores the M1 page
  exactly, and §14 criterion 9 proves the page is identical with the suite absent.
- **The identity change is the only risky edit** to shipped behaviour, and it is covered by a
  byte-identical check on the legacy tree (§14 criterion 5) plus the unit tests of §8.2. Reverting
  the redesign alone leaves the identity fix harmless and self-contained.
- **The sweep is interruptible.** Artifacts are written atomically; a partially measured model is
  recorded as partial and never as a score; a resumed run reuses recorded work and refuses on a
  fingerprint mismatch rather than mixing.
- **Nothing is destroyed.** No deletion, no overwrite of an existing artifact, and criterion 26
  hashes the whole input tree before and after.
- **The mockup gate is the cheapest rollback of all**: a rejected mockup costs the mockup and
  nothing else, which is precisely why it comes first.

## 17. Sequencing

1. **Design approval** — this document, with answers to §15.
2. **Mockup** — the self-contained `file://` mockup for the owner. Runs in parallel with 3 and 4.
3. **Fetch and freeze** — the gated dataset step, the frozen manifest and items, `suite_digest`.
   No GPU, no models, no inference; entirely testable offline after one download.
4. **Checkers and scorer** — IFEval's 25 checkers, MMLU-Pro extraction, BFCL matching, per-item
   scoring, with tests built from the frozen fixtures. Verifiable without any sweep.
5. **Identity and protocol-scoped scoring** — §8 and §10.4, with the byte-identical legacy check.
6. **Pilot** — 10 items per suite on the fastest and slowest models; measure; freeze the final
   item counts (§9.9).
7. **Sweep** — staged, resumable, unattended, contention-checked, with telemetry from item one.
8. **Score and render** — per protocol, never merged; the approved mockup as the visual contract.
9. **Owner review** — with the audit's findings and the new fit verdicts in front of them.

Do not start at step 7. Milestone 1 earned its correctness from the design gate, and steps 3–5
are the ones whose mistakes would be invisible until after the sweep.

## 18. Decisions, guesses and unknowns

**Decisions** (binding, made here): the suite and its exclusions (§6.4); prompt-level strict as
the IFEval headline; the 10-option MMLU-Pro filter; zero-shot MMLU-Pro and its
not-comparable labelling; AST headline excludes irrelevance; value-matching not substring
matching; the three-level identity model and the refusing selector; `comparable_group` as the
suite digest; `runs/<run_id>/` layout with a rename detector; repeats ingested as first-class runs
and the legacy repeat left alone; the per-model contention re-check; the split hashing strategy;
the telemetry schema; per-model cooldown with thermal disclosure; the pilot as the authority on
sample size; protocol-scoped index categories; no cross-protocol plotting; the marginal band; the
`does not reproduce` verdict; the drawer of honesty affordances and the "not quieter" count; the
render module split; aggregate-only evidence records; the mockup gate.

**Guesses** (must be replaced by measurement, §9.9): decode and prefill rates; per-item prompt and
output token counts; the resulting sweep duration and the §7 table; the marginal band's width;
the number of IFEval prompts removed by the language and word-count filters; the number of
MMLU-Pro items removed by the 10-option filter (≈2,045 from the published 83%/9.47 figures);
BFCL per-category difficulty spread.

**Unverified on this machine** (each is a builder step, not an assumption): that the datasets-server
rows endpoint returns the MMLU-Pro fields unchanged; that `llama-server` build 11200 parses tool
calls for all 18 models' templates; that the server's model loading is mmap by default and what
`--no-mmap` changes; that `--jinja` composes with `--reasoning off` on this build; the exact
upstream BFCL value-normalisation set; whether 385 or 439 tests currently pass.

**Out of scope, deliberately** (§3): model downloads and deletions; GPU offload; an LLM judge;
re-running Standard-100; re-running the app batch; multi-turn, live, executable or REST/SQL BFCL;
GPQA, MATH-500, LiveCodeBench, Aider, Terminal-Bench; retrieval; per-discipline MMLU-Pro and
per-instruction-type winner claims; paired significance testing; migrating the legacy
clean-baseline repeat into the store; the remaining Milestone 1 deferred minors, except the print
stylesheet and the table-name accessibility residue, which the redesign would otherwise re-break.

---

## 19. Owner decisions recorded — 2026-10-16

Answers to §15, recorded so the plan can proceed without re-deriving them.

**Q1 — Cost vs resolution: PILOT FIRST, THEN DECIDE.** Do not freeze sample sizes from §7's
arithmetic. Run §9.9's pilot (~1 h, 10 items per suite on the fastest and slowest installed model,
writing a real artifact), measure the true per-item token counts and rates, and let the pilot's
numbers set the final counts. §7's table exists solely to show that the original 10-16 h estimate
and the confirmed suite disagree; the pilot resolves it by measurement. Freeze the counts into
`manifest.json`, recompute `suite_digest`, and record the pilot's figures in
`results/capability-suite-20261016/pilot.json` as the evidence for the choice. **The pilot is the
first execution step, not optional calibration.**

**Q2 — Default protocol: THE NEW CAPABILITY SUITE LEADS.** `standard-100-v1` and the clean baseline
remain available as tabs; neither is demoted or removed. The landing view is the new protocol, so
the header, the recommendation strip and the methodology block must each make clear which protocol
is in focus before any number is read.

**Q3 — Unattended windows: AVAILABLE.** A night (or two) of unattended, plugged-in runtime is
expected. Consequence for §9.5: contention refusal is the **exception path**, not the normal one —
three consecutive refusals abort safely and resumably rather than being the routine outcome. The
sweep stays staged-capable because a single 20-24 h window is still a single point of failure.

**Q4 (the `disputed` verdict question) — DEFERRED TO THE PLAN.** §11.2's `marginal` band and
§11.3's `does not reproduce` between them cover every case the sweep can currently produce, so the
sub-question of whether `disputed` is its own state or defers to the primary run does not block
anything. If the pilot or the sweep surfaces a case neither covers, it returns here.

**Q5 (IFEval language prompts) and Q6 (defer BFCL if scope must shrink) — CARRIED TO THE PLAN.**
Neither blocks the pilot. Q5 is already decided in favour of the stdlib-only constraint (§6.1:
exclude, count, render the reason). Q6 is a fallback only if the pilot shows the budget cannot hold
all three suites, in which case BFCL is deferred as the only suite that can fail per-model for
harness reasons.

### Status after these decisions

Design is **DRAFT — pending the owner's read**. None of the open items above block it.

**Order of work — RESEQUENCED by owner decision 2026-10-16, superseding the original ordering.**
The original order put all of §8 (six tasks) ahead of the runner. That was wrong on the critical
path: **§8's tasks 2–6 are read-side work** — evidence stamping, the refusing selector, the auditor
findings, the render marker, the build wiring — and none of them is needed to *write* a
measurement. The runner needs the identity *scheme* (§8.1), which Task 1 delivered, and nothing
else.

New order:

1. **§8 Task 1 — DONE** (`identity.py`; commits `a580781`, `1f949eb`; 464 tests). The identity
   scheme exists and is reviewed.
2. **§9 — the runner and dataset fetch** (`writing-plans`, then build). This is now the critical
   path. Scope: fetch + freeze the item set (§9.1, §9.2), the runner (§9.3–§9.8), and enough of
   §6's scoring to count a result. **Scoring depth is the open question** — the pilot's purpose is
   to measure per-item token counts and rates in order to fix sample sizes, so a runner that
   records responses plus per-item tokens and telemetry satisfies it. Full §6 scoring conventions
   may stay in §10's task set.
3. **The pilot runs** (§9.9) — first real model execution. Its measured numbers fix the sample
   sizes and the `suite_digest`.
4. **§8 Tasks 2–6** — built against real pilot artifacts rather than fixtures, which is the better
   order: the loaders get exercised on data that actually exists.
5. **§10 scoring + ingestion**, **§12 redesign** (mockup approved before any CSS), **§11 fit
   verdicts** applied to real telemetry.
6. **The sweep** runs unattended, then re-score and render.

Rationale for the change: the pilot is what converts weeks of infrastructure into knowledge about
the 18 models, and it is itself the measurement that decides the sample sizes — so everything
downstream benefits from it existing sooner. Risk is low: the runner writes identity per §8.1,
which Task 1 already fixed and reviewed.

**Sequencing rule that survives the change:** no CSS is written before the redesign mockup is
approved, and no long run happens before the pilot has fixed the sample sizes.

---

## 20. Owner decision — 2026-10-16: the suite measures ALL 18 models

**The problem the Plan-2B author found.** `external_benchmark_runner.find_models()` returns **13**,
not 18, because `scripts/model_exclusions.py` filters five. The dashboard scores 18. Left alone, the
capability suite would have silently skipped **exactly the models the owner asked to measure**,
including the published class leader.

**Decision: clear the five outdated exclusions.** Each is now disproved by this project's own
findings:

| Excluded | Original reason | Why it no longer holds |
|---|---|---|
| `Qwen3.5-4B-Q4_K_M` | "too big" | It is the **published ≤4B class leader** (MMLU-Pro 75.9–79.1). Its 3.01 GB fits, marginally |
| `google_gemma-3-4b-it-Q4_K_M` | config | No recorded justification in the ledger; it is a normal 4B chat model |
| `MiniCPM5-2B-Q8_0` | duplicate quant | Legitimate comparison point for the Q4_K_M sibling |
| `jamba-reasoning-3b-Q4_K_M` | "broken" | **R39**: a *configuration* failure (needs `--mamba-ssm-cache-dtype float32` + a reasoning parser), not a broken model. **R48/§10.3 explicitly forbade calling it broken** |
| `LFM2.5-1.2B-Thinking-Q4_K_M` | "broken" | **R39**: Liquid's own docs require `temp 0.1, top_k 50, repetition_penalty 1.05`; the runs used temperature 0 |

**What must NOT be cleared:** the `mmproj` projector exclusion (a vision projector is not a chat
model) and the exclusion of non-chat assets generally. The 18-model universe is the chat-capable
GGUF set; the suite measures exactly that set, no more and no less.

**Consequences the plan must absorb:**

1. `model_exclusions.py` is edited to empty the two dicts (or to keep only the projector rule), and
   `standard100`'s discovery inherits the change. Existing frozen Standard-100 artifacts are
   **untouched** — discovery changes what a *future* run would consider, not what was recorded.
2. **Jamba and LFM2.5 get corrected sampling settings**, per §10.3's requirement that the re-test be
   a controlled change rather than a re-roll of a known-bad configuration. The runner must support
   a per-model settings override, recorded in the artifact so the comparison is auditable. If the
   plan's seam cannot express a per-model override, that is a plan defect to fix before Task 6.
3. Expected coverage rises from 13 to 18 models, so §7's sweep estimate must be recomputed against
   the real set — and the pilot, not the table, remains the authority on cost.
4. A model that genuinely does not fit still gets **measured and reported as not fitting**, never
   silently skipped. That is the whole point of §12.1's "installed but unmeasured" row.

**Reverting this is a protocol change:** a suite run over 13 models and one run over 18 are
different `comparable_group`s, because the item set differs. Freeze the model set into the suite
digest alongside the items.
</subagent>