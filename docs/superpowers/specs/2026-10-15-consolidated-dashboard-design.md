# Consolidated Dashboard & Score System — Design

Date: 2026-10-15
Status: DRAFT — awaiting DESIGN APPROVAL
Scope: milestone "LMB v1.3 — Consolidated Dashboard"

## 1. Intent

The repository already contains nine benchmark phases, a frozen v1.1 leaderboard, a
Standard-100 run across 14 models, and a 65-run app-generation batch. The evidence is
real and substantial. What does not exist is a single place where the owner of this
laptop can answer their actual question:

> Which of my local models should I use for coding, for reasoning, for search/Q&A —
> which is fastest, and which will not thrash my 7.4 GiB of RAM?

Three scoring systems currently exist and disagree (Phase 9 composite, v1.1 rerun,
Standard-100). Nothing reconciles them, no dashboard consumes the loop-detection
reliability data, and several measurements are statistically indistinguishable from
each other while being displayed as strict ranks.

This milestone produces the consolidation: one offline dashboard, one documented score
system, every number traceable to a raw artifact.

## 2. Goals

1. Ingest every existing artifact into one normalized evidence store.
2. Score with published field conventions, not invented ones (see §5).
3. Present quality, speed and resource fit as **separate axes**, plus a Pareto view.
4. Make statistical uncertainty visible: mark pairs that are tied within noise.
5. Surface reliability (format compliance, loop-stops, truncations) as a first-class axis.
6. Produce one self-contained offline HTML dashboard, plus CSV and JSON.
7. Be reproducible: one script, deterministic output.

## 3. Non-goals

- **Not** downloading new models. Disk is 90% full (15 GB free); this is a separate,
  explicitly-gated decision. §9 states the request.
- **Not** re-running any benchmark. Pass A consumes existing artifacts only.
- **Not** GPU/Vulkan offload. The iGPU is unused; that is a separate milestone.
- **Not** an LLM judge. No judge exists locally and none will be introduced.
- **Not** a single blended "true score". See §5.4.
- **Not** deleting or pruning any model, artifact or result.

## 4. The anti-goals (what would make this a failure even if it works)

- Inventing a composite index and presenting it as the answer. The field does not have
  one, and an invented weighting would silently encode the owner's preferences as fact.
- Displaying rank 1 vs rank 3 when the gap is inside the confidence interval.
- Averaging across incompatible protocols without labelling the protocol version.
- Hiding failed models. A model that loops 58% of the time must be visible and labelled.
- A dashboard that needs the network, a CDN, or a build toolchain to open.
- Numbers with no traceable source artifact.

## 5. Score system (adopting field conventions)

### 5.1 Multiple-choice tasks — ARC-Challenge, HellaSwag, Phase 2 reasoning/knowledge

Chance-corrected normalization, per the Hugging Face Open LLM Leaderboard normalization
document (the retired leaderboard's docs remain canonical):

```
norm = (raw − 1/num_choices) / (1 − 1/num_choices) × 100
if raw < random_baseline: norm = 0
```

Applied per task. `num_choices` is read from the task manifest, not assumed to be 4.

### 5.2 Generative tasks — GSM8K, EvalPlus HumanEval+, practical, IFEval-style

Lower bound is zero (exact match), so the normalized score equals raw accuracy × 100:
`norm = raw × 100`. No chance correction is applied.

EvalPlus HumanEval+ is scored by executing the task's fixed tests in the existing
network-disabled Docker sandbox. Headline metric is **pass@1**.

### 5.3 Headline quality score

**Equal-weight mean of the normalized category scores** — the HF convention. Category
scores are shown alongside so the single number is never the only view.

Categories:

| Category | Source artifact | n | Convention |
|---|---|---:|---|
| Coding | Standard-100 EvalPlus subset; `evalplus-164-*` | 30 / 164 | pass@1, execution |
| Math reasoning | Standard-100 GSM8K subset | 25 | exact numeric match |
| Knowledge / MCQ | Standard-100 ARC + HellaSwag | 35 | chance-corrected (§5.1) |
| Practical / structured | Standard-100 practical subset | 10 | exact output / JSON value |
| Instruction following | Phase 5 | per phase | raw |

### 5.4 Why there is no blended quality+speed number

Verified finding: **no accepted composite of quality and speed exists in the field.**
Community convention is separate axes plus Pareto plots. Artificial Analysis reports an
Intelligence Index and a separate output-speed figure; BFCL reports weighted sub-scores
but only within quality.

Therefore:

- Headline = **quality index** (equal-weight mean of normalized categories).
- Speed = **separate axis**, raw prefill/decode tok/s.
- Fit = **separate axis**, peak RSS and model size.
- Presentation = **Pareto frontier** (quality vs decode tok/s) so dominated models are
  visually obvious.

A weighted "daily driver" index MAY be offered, but only as a clearly-labelled secondary
view, with its weights displayed on the page and the Phase 9 sensitivity approach reused
(multiple weight profiles, report the robust intersection) so no single weighting is
presented as fact. It is never the headline.

### 5.5 Failure and reliability conventions

Per Aider's convention: **failures count as wrong, are never retried, and format
compliance is reported separately.**

| Metric | Definition |
|---|---|
| Format compliance % | Runs that produced a well-formed, parseable answer |
| Loop-stop % | Runs terminated by `OutputLoopDetector` before completion |
| Truncation % | Runs hitting the output token cap or the per-task timeout |
| Unusable flag | Model is marked `unusable` when loop-stop or format failure dominates |

Reliability is computed from the app-generation batch
(`local-app-benchmark-python-batch-20261006T045250`: 65 runs, 38 loop-stopped, 27
completed) and from per-task failure categories already recorded in the Standard-100
`tasks.jsonl` files.

### 5.6 Uncertainty

Every accuracy figure carries n and the standard error. lm-evaluation-harness's
closed-form accuracy SEM is used:

```
SE = sqrt(p × (1 − p) / n)
```

Rules:

- Any two models whose 95% intervals overlap are displayed as **tied**, not ranked.
- Every score cell shows n.
- Subsets below n=30 are marked "low power — cannot resolve differences under ~18pp".
- At n=25, SE ≈ 10pp. At n=100, SE ≈ 10pp at p=0.5, ±10pp at 95%. Published guidance
  (tinyBenchmarks) puts credible scenario-level resolution at ~100 items.

This rule is expected to collapse most of the current Standard-100 ranking into ties.
That is the correct and intended outcome, not a defect.

### 5.7 Speed and fit

- `llama-bench` `-r 5`, mean ± std, prefill and decode reported separately.
- Peak RSS via psutil, explicitly **non-swapped** physical memory.
- **Any swap activity during a run is recorded and the model is flagged as not fitting.**
  No published standard covers swap spill; recording it is the conservative choice.
- Fit flag: `fits` when measured peak RSS < 7.4 GiB **and** swap delta during the run is
  zero. KV cache size is **not** added separately: the measured peak RSS for the 4096-token
  runs already includes the KV cache, so adding it would double-count and wrongly flag
  models such as MiniCPM5-2B (3.53 GiB measured) as not fitting.
- `headroom_gib = 7.4 − peak_rss_gib`, displayed. Warning band when headroom < 1.0 GiB.

## 6. What gets built

### 6.1 Evidence store

`results/dashboard/evidence.json` — one record per (model, benchmark, protocol, run date),
each carrying: source artifact path, artifact mtime, protocol id + version, n,
metric name, raw value, normalized value, SE, and a `comparable_group` key.

Records are only ever aggregated when their `comparable_group` matches. Different
protocol versions, context lengths or llama.cpp builds are separate groups and are
labelled as such in the UI.

### 6.2 Build script

`scripts/build_dashboard.py` — stdlib only, no network, idempotent. Reads existing
artifacts, emits `index.html`, `scores.csv`, `scores.json`, and `audit.md`.

### 6.3 Dashboard (`results/dashboard/index.html`)

Self-contained single file, no CDN, opens from `file://`. Sections:

1. **Recommendation strip** — best coder, best reasoner, best for search/Q&A, fastest
   usable, lightest usable. Each with a one-line why and the tied-with list.
2. **Quality table** — imitable structure: Model | Params | Quant | Size GiB | Quality
   index | category columns | n per column. Rank and tie-group shown separately.
   Modelled on the HF Open LLM Leaderboard column list.
3. **Pareto view** — quality vs decode tok/s, inline SVG, no JS library. Dominated
   models marked.
4. **Resource table** — peak RSS, size, swap events, fits/does-not-fit, RAM headroom
   against 7.4 GiB.
5. **Reliability table** — format compliance %, loop-stop %, truncation %, unusable flag.
6. **Per-protocol detail** — every score expandable to its raw artifact path and date.
7. **Audit section** — datapoints flagged as suspicious, with reason.

### 6.4 Auditor

`audit.md` lists internally inconsistent measurements. Known candidates to resolve:

- NeoHorse-1-4B: 100 Standard-100 tasks in 335 s, while MiniCPM5-2B took 1331 s and
  Nanbeige 4889 s — inconsistent with its reported 4.25 decode tok/s.
- Nanbeige4.2-3B: rank 1 on quality at 3.3 decode tok/s; confirm the throughput figure
  is not an artifact of load failures.
- Ministral-3-3B: 14 task failures, server log ends "Received second interrupt,
  terminating immediately" — classify as incomplete, not scored.
- Jamba-Reasoning-3B and LFM2.5-1.2B-Thinking: 7% and 5% overall — **do not classify as
  broken models.** See §10.3: both are probable configuration/build failures. Flag the
  measurements as "invalid under the settings used", and record the settings that were
  used, so the Pass B re-test is a controlled change.

The auditor reports; it does not silently discard.

## 7. Acceptance criteria

1. `python3 scripts/build_dashboard.py` runs with no network and no third-party packages.
2. Output is byte-identical when run twice (deterministic).
3. `results/dashboard/index.html` opens from `file://` with no console errors.
4. Every score cell carries n, and every score resolves to a source artifact path + date.
5. MCQ scores are chance-corrected by the §5.1 formula, with `num_choices` read from the
   manifest; a unit test covers the formula including the below-baseline clamp.
6. Pairs within the 95% interval are rendered as tied — verified against at least the
   known EvalPlus tie (MiniCPM5-2B 70.0 vs Phi-4-mini 70.0 at n=30).
7. Failed/incomplete models are present in the output and labelled, never omitted.
8. Reliability panel reports loop-stop % from the 65-run app batch and reproduces 38/65.
9. `audit.md` flags all four known suspicious datapoints from §6.4.
10. No quality+speed composite is used as the headline; if a weighted view is present it
    displays its weights and is visually secondary.
11. Existing artifacts are not modified. The build only reads.
12. Rendering verified at 1366×768.

## 8. Prior art consulted

- HF Open LLM Leaderboard normalization docs (chance-corrected per-task normalization,
  equal-weight mean).
- lm-evaluation-harness (accuracy SEM, pooled stderr, failure conventions).
- Aider polyglot leaderboard (percent correct, malformed responses reported separately).
- BFCL v4 (weighted sub-scores within quality).
- Artificial Analysis (quality index separate from speed; no blended headline).
- LiveBench / OpenCompass (category mean; naive vs weighted average disagreement).
- tinyBenchmarks (≈100 items per scenario for credible resolution).
- llama-bench docs (`-r 5`, mean ± std, prefill/decode separation).
- MobiBench / quantization literature (peak RSS = non-swapped physical memory).

## 9. Decision required from the owner

**Disk.** 15 GB free of 136 GB. Pass B ("download better models") cannot proceed without
freeing space. Options, none of which will be taken without explicit approval:

- (a) Prune unused GGUFs: MiniCPM5-2B Q8_0 (1.5 GB) and three `mmproj` vision projectors
  (~2 GB) ≈ **3.5 GB freed**. Note: Jamba-Reasoning-3B (1.9 GB) and LFM2.5-1.2B-Thinking
  (0.7 GB) are **no longer prune candidates** — §10.3 re-classifies them as probable
  configuration failures worth re-testing, so they should be kept.
- (b) Mount the unmounted 100.8 GB NTFS `Data` partition (`/dev/sda5`) and keep models there.
- (c) Do nothing; Pass B is deferred indefinitely, and the Qwen3.5-4B re-measurement in
  §10.1 (which needs no download) still proceeds.

## 10. Pass B — model acquisition (from model-landscape research, 2026-10-15)

### 10.1 The finding that matters most

**Qwen3.5-4B Q4_K_M is the published class leader at ≤4B, the owner already has it
(bartowski), and it was excluded from Standard-100 by `model_exclusions.py`.**

Published figures: vendor MMLU-Pro **79.1**, IFEval **89.8**; independent (arXiv 2610.10118)
MMLU 85.6, MMLU-Pro 75.9, GSM8K 94.5, MATH 98.0. Independent Q4_K_M re-eval caveat:
GSM8K-CoT drops to 73.0 and IFEval to 84.0 versus BF16 — quantization loss is real.

Its measured size is **3.01 GB** (verified in the local HF cache), so it fits the RAM
budget. Excluding it means the current leaderboard omits the strongest model the owner
actually owns. Re-including it is the highest-value measurement in Pass B.

### 10.2 Newcomers worth acquiring

| Priority | Model | Quant | Size | Why |
|---:|---|---|---:|---|
| 1 | `google/gemma-4-E2B-it` | Q4_0 | ~2.3 GB | Generational jump. GSM8K 90.2, IFEval 81.9, MMLU 68.8 at a size that flies on 4 cores |
| 2 | `ibm-granite/granite-4.2-3b` | Q4_K_M | ~2.2 GB | Freshest 3B (2026-08-25), MMLU-Pro 67.84, reasoning + tool-use tuned |
| 3 | `google/gemma-4-E4B-it` | Q4_0 | 4.59 GB | Strongest model that might fit — test at 4096 ctx only |

Both Gemma 4 variants publish **no HumanEval+, ARC-C or HellaSwag**, so they cannot be
compared to existing categories until measured here. ggml-org ships only Q4_0/Q8_0/BF16
for E4B; Q8_0 is 8.03 GB and will swap.

Ultra-light: research found **no verified ≤1B model that beats the already-owned
Qwen3.5-0.8B** (MiniCPM5-1B is the only real challenger).

### 10.3 Two "broken" models are probably configuration failures, not model failures

- **LFM2.5-1.2B-Thinking** scored 5.0%. Liquid's own llama.cpp documentation requires
  `temp 0.1, top_k 50, repetition_penalty 1.05`; it loops at default sampling. Our runs
  used temperature 0 and no repetition penalty. **This is a config bug, not a bad model.**
- **Jamba-Reasoning-3B** scored 7.0%. Mainline llama.cpp support exists but is recent
  (issue #14625 documents a Jamba prompt-reprocessing bug); vLLM requires
  `--mamba-ssm-cache-dtype float32` plus a reasoning parser. Hypothesis: our build
  predates full hybrid support, or unstripped reasoning blocks need `--jinja`. Unconfirmed.

Both are re-classified from "unusable model" to **"unusable under the settings we ran"**,
and Pass B re-tests them with correct sampling before any conclusion is drawn.

### 10.4 Known llama.cpp pitfalls to respect

- **Unsloth Qwen3.5 GGUFs are broken** (unslothai/unsloth#6071): the export truncates
  trailing `ssm_conv1d.weight` tensors, degrading output. Use bartowski. The owner's
  Qwen3.5 files are bartowski — correct already.
- Qwen3.5 is a hybrid architecture and needs a recent llama.cpp; thinking mode is on by
  default and requires the chat template (`--jinja`).
- Gemma 4 E4B/E2B chat templates differ from the larger Gemma 4 models; use the built-in
  template with `--jinja`.
- The newest local build is `llama.cpp-k2-current` build 11200, ggml 0.25.3. Granite 4.2
  and Gemma 4 may require a newer build.

### 10.5 Do not attempt on this machine

Qwen3.5-9B/27B/35B, Qwen3.8-27B, Gemma 4 12B/26B-A4B/31B, Gemma 4 E4B at Q8_0 or at 8k+
context. All exceed the 5 GiB RSS budget and will thrash 7.4 GiB.

### 10.6 Disk requirement

Newcomers need ~9.1 GB; only ~15 GB is free. See §9.

## 11. Left to the builder

- Exact SVG layout for the Pareto chart.
- Whether the evidence store is one file or one per source.
- Column ordering within the quality table.
- How the tied-groups are visually rendered.

## 12. Builder-check resolutions

A fresh builder read this document and raised nine consequential gaps. Seven are settled
here as builder calls; two are returned to the owner in §13.

### 12.1 Row universe (settled)

Universe = **union of every model appearing in any artifact**, each row carrying two
independent flags: `installed` (GGUF still present in the local HF cache) and `measured`
(which protocols have data). Cells with no data render as "not measured", never as zero
and never omitted. One row set serves all tables.

The recommendation strip is restricted to `installed AND usable` rows, because the owner's
question is about the models they have. Models measured but no longer installed remain
visible as history.

### 12.2 Instruction-following and unequal category coverage (settled)

Category membership requires a **single canonical task-set version per category**, per the
§6.1 comparable-group rule. Currently Phase 5 has only 2-4 models under the current task
set, with others on an incompatible older version. Therefore
**instruction-following is excluded from the headline index** and shown as a separate,
version-labelled column.

Headline index = equal-weight mean of categories where **all rows share one canonical
version**: coding, math reasoning, knowledge/MCQ, practical. Coverage is printed per row.
When a model lacks a category, the index is computed over available categories **and the
cell is marked "partial (n of m categories)"**. Partial indices are visually distinct and
never ranked against complete ones without that caveat.

### 12.3 Coding column protocol (settled)

Canonical coding column = **Standard-100 30-item EvalPlus subset**, covering all 14 models
under one settings fingerprint. The 164-item `evalplus-164-*` runs (10 models, different
llama.cpp build, empty version string) are shown as a **separate labelled column**, never
merged into the same number.

### 12.4 Speed source (settled)

Canonical speed = **llama-bench `-r 5`** where it exists. Where it does not, the
Standard-100 in-run decode rate is used, and every speed cell and Pareto point is
**labelled with its source**. Models are never dropped from the Pareto view for lack of a
llama-bench run — losing 4 of 14 models to a missing file would violate the §4 anti-goal.
If the two sources disagree materially for the same model, that is an audit finding.

### 12.5 Reliability panel (settled)

**No blending across protocols.** Reliability is rendered per source protocol:

- App-generation panel: 65 runs, 13 models, 5 runs each. Loop-stop count and rate are
  shown. With n=5, rates move in 20-point steps — displayed as "2 of 5", not as a
  confident percentage.
- Standard-100 panel: per-model failure categories from `tasks.jsonl`.

The two join by `model_path`, not by model id string (`k2-horizon-0.9b-q4_k_m` versus
`k2-horizon-0.9b-gguf-k2-horizon-0.9b-q4_k_m`). Truncation is inferred from
`completion_tokens == cap` or explicit timeout status, and is labelled "inferred".

### 12.6 Usability threshold (settled)

A model is flagged `unusable` when **either**: loop-stop rate ≥ 50% in the
app-generation panel, **or** format compliance < 50% on Standard-100. Thresholds are
printed on the page and are overridable by the owner. The flag annotates; it never
deletes a row.

### 12.7 Index-level uncertainty (settled)

Category estimates are treated as independent, and the index standard error is propagated:

```
SE_index = sqrt( Σ (w_i × SE_i)² ) / Σ w_i
```

A pair of models is displayed as **tied** when either the index intervals overlap **or**
any contributing category is tied. The stricter rule is used deliberately: with four items
per index and n as low as 10 in one category, index-level precision is weak and
over-claiming is the failure mode to avoid.

### 12.8 Confirmations from the check

- `num_choices` is absent from `manifest.json` but present in
  `tasks/standard-100-v1/items.jsonl`; all 20 ARC and 15 HellaSwag items are 4-choice, so
  the §5.1 clamp is testable without ambiguity.
- §9's disk decision does not block Pass A.

## 13. Decisions recorded (owner, 2026-10-15)

| Question | Decision |
|---|---|
| Design approval | **Approved** — build Pass A |
| "Search" meaning | **Both** — knowledge/Q&A proxy now, retrieval scoped as a separate follow-up |
| Historical phases | **Label-only** — Phase 9 and v1.1 shown as separate, unmerged, labelled groups. No re-scoring. |
| Disk / Pass B | **Skip Pass B downloads for now** — measure everything already on disk first, review, then decide downloads |

Consequently, §10.2 (newcomer acquisition) is **deferred, not cancelled**. Nothing is
downloaded in this milestone. §9's destructive option (a) is not taken.

Moving to "knowledge & Q&A (proxy)" labelling per §5.3, and a retrieval task set is
recorded as a future milestone, not part of this one.

### 13.1 Outstanding research

A third research task is in flight covering **test-execution methodology** — thermal
throttling control, run-to-run variance, governor effects, thread count on SMT CPUs,
swap distortion, ordering/state effects, repetition counts, and reporting conventions for
results known to have been throttled or to have swapped. Its findings may amend §5.6,
§5.7 and §7. It does not affect §6's dashboard structure.

## 14. Pass A.5 — complete coverage of on-disk models

The owner's stated requirement is that **all** models get tested, not a subset. Current
coverage is 14 of 18 installed GGUFs. The gap is entirely caused by configuration, not by
missing files:

| Model | Status | Needs |
|---|---|---|
| Qwen3.5-4B Q4_K_M | on disk (3.01 GB) | excluded by `model_exclusions.py` — remove exclusion, run |
| Gemma-3-4B-it Q4_K_M | on disk (2.49 GB) | excluded by `model_exclusions.py` — remove exclusion, run |
| MiniCPM5-2B Q8_0 | on disk | excluded by `model_exclusions.py` — remove exclusion, run |
| Ministral-3-3B-Reasoning | on disk (2.15 GB) | run incomplete (14 failures) — re-run |
| kitten-tts-mini-0.8 | on disk | not a chat LLM (text-to-speech) — **out of scope**, declared explicitly |
| Jamba-Reasoning-3B | on disk | re-run with corrected settings per §10.3 |
| LFM2.5-1.2B-Thinking | on disk | re-run with corrected settings per §10.3 |

**Zero downloads required.** Qwen3.5-4B is the highest-value target in the whole project
(§10.1): the published ≤4B class leader, already installed, currently unmeasured.

Cost is CPU time only: roughly 22-82 minutes per model for a 100-task run, so ~3-6 hours
for the Standard-100 additions, plus longer if the app-generation reliability runs are
repeated.

Pass A.5 runs **after** Pass A, so the dashboard exists first and the new measurements drop
into a working pipeline. Pass A must therefore be built to tolerate a model set that grows.

## 15. Sequencing

1. **Pass A** — build dashboard + score system over existing artifacts. Approved.
2. **Pass A.5** — complete on-disk coverage (zero downloads). Apply test-execution findings
   from §13.1 first.
3. **Review** — owner reviews the dashboard with full coverage.
4. **Pass B** — decide downloads from the §10.2 shortlist, then measure and re-score.
