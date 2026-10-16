# Standard-100 v1 Design

**Status:** Approved for implementation  
**Intended target:** `/home/conan/laptop-model-bench`  
**Benchmark ID:** `standard-100-v1`

## Goal

Add a reproducible, resumable 100-task evaluation tier to Laptop Model Bench. Compare every eligible local GGUF model on identical tasks and settings, score answers objectively, run one model and one task at a time on the CPU-only laptop, and keep new results separate from historical benchmark versions.

## Repository findings

- The intended repository is Laptop Model Bench. It has no existing `LocalModelLab` application or Quick / Standard / Deep tier abstraction. Current entry points are phase shell scripts and `scripts/external_benchmark_runner.py`.
- The external runner discovers live Hugging Face cache refs, starts one `llama-server` per model, runs tools sequentially, and supports EvalPlus, `llm-benchmark`, `lm-evaluation-harness`, timeouts, resume, and resource telemetry.
- Existing samples are 10 HumanEval+ tasks, six `llm-benchmark` tasks, and 10 HellaSwag examples. GSM8K and ARC-Challenge are not configured.
- EvalPlus uses the existing Docker sandbox. Results use `run.json`, `summary.json`, per-model/tool `status.json`, task metrics, raw samples, and logs.
- Reporting is generated Markdown and CSV/JSON. There is no shared HTML leaderboard application in this checkout. Phase 9 is frozen and must not be re-scored or merged with this tier.
- Existing tests use `unittest`; baseline command `python3 -m unittest discover -s scripts/tests -v` passed all 23 tests.
- The checkout already contains seven modified/untracked entries. Implementation must preserve those edits and stage only Standard-100 files.

## Eligible model pool

Use current HF cache discovery and the existing user exclusions. Include the four recent downloads, all confirmed present in cache:

| Model file | Include? |
|---|---|
| `HuggingFaceTB_SmolLM3-3B-IQ4_XS.gguf` | Yes |
| `K2-Horizon-0.9B-Q4_K_M.gguf` | Yes |
| `LFM2.5-1.2B-Thinking-Q4_K_M.gguf` | Yes |
| `microsoft_Phi-4-mini-instruct-Q4_K_M.gguf` | Yes |
| `MiniCPM5-1B-Q4_K_M.gguf` | Yes |
| `MiniCPM5-2B-Q4_K_M.gguf` | Yes |
| `Qwen3.8-2B-Q4_K_M.gguf` | Yes |
| `Qwen_Qwen3.5-0.8B-Q4_K_M.gguf` | Yes |
| `Qwen_Qwen3.5-2B-Q4_K_M.gguf` | Yes |
| `Spark-X2.5-1.7B.gguf-Q4_K_M.gguf` | Yes |
| `toolcall-2b-Q4_K_M.gguf` | Yes |
| `jamba-reasoning-3b-Q4_K_M.gguf` | Yes |
| `Ministral-3-3B-Reasoning-2512-Q4_K_M.gguf` | Yes |
| `Nanbeige4.2-3B-Q4_K_M.gguf` | Yes |
| `NeoHorse-1-4B.Q4_K_M.gguf` | Yes |
| `MiniCPM5-2B-Q8_0.gguf` | No — prior exclusion |
| `google_gemma-3-4b-it-Q4_K_M.gguf` | No — prior exclusion |
| `Qwen_Qwen3.5-4B-Q4_K_M.gguf` | No — prior exclusion |
| Ministral `*-mmproj.gguf` | No — projector asset, not a model |

Expected eligible pool: 15 models. Current discovery misses the MiniCPM Q8 exclusion and does not recognize the Ministral projector suffix; fix those filters without changing other discovery behavior. A model load failure is recorded and the runner continues to the next model.

## Frozen task manifest

Check in `tasks/standard-100-v1/manifest.json` with the exact IDs, not just a recipe that resamples on each run. Include benchmark version, seed 42, splits, dataset revisions or content hashes, task IDs, prompt-template version, evaluator version, and a manifest digest used by resume validation.

| Category | Count | Source / selection |
|---|---:|---|
| Coding / EvalPlus | 30 | HumanEval+ IDs; evenly spaced selection from stable source order, with no invented difficulty labels. |
| GSM8K | 25 | Official test split; sort stable task IDs, rank by SHA-256 of `standard-100-v1|42|<task-id>`, and take the first 25. |
| ARC-Challenge | 20 | Official test split; use the same stable SHA-256 ranking and take the first 20. |
| HellaSwag | 15 | Official validation split; use the same stable SHA-256 ranking and take the first 15. |
| Practical | 10 | Checked-in authored tasks with deterministic expected-answer rules. |
| **Total** | **100** | Exactly 100 unique task IDs. |

Pin dataset revisions and task references so updates cannot silently change the set. Reuse pinned tool/cache data rather than vendoring full datasets unnecessarily. The hash-based ranking makes seed selection independent of the Python random-library version; the resulting IDs are then checked into the manifest.

## Execution and scoring

- Add a focused `scripts/standard100_benchmark.py` runner with the repository’s flat-script CLI style. Support one model, `--all`, `--dry-run`, `--resume`, output path, context, threads, and timeout configuration.
- Reuse existing model discovery, llama.cpp binary settings, single-server lifecycle, cleanup, resource sampler, logging, timeout patterns, and EvalPlus Docker sandbox. Keep current phase runners and four-tool runner behavior intact.
- Run sequentially with deterministic defaults: temperature 0, seed 42, CPU-only, four threads, 4096 context, and a configurable 180-second per-task generation timeout. Record all settings. Any compatibility adjustment must be explicit in results.
- EvalPlus uses sandboxed execution tests. GSM8K compares normalized final numeric answers. ARC and HellaSwag compare parsed multiple-choice labels against source answer keys. Practical tasks use gold rules/expected structures; subjective tasks are diagnostic only and excluded from the 100-point score.
- Persist per-task correctness, failure type, elapsed time, generated tokens, prompt tokens, and measured rates when available; use null when unavailable. Preserve raw output for audit.
- Checkpoint after every task. Resume only when benchmark version, manifest digest, model identity/hash, llama.cpp version, and inference settings match. Incompatible or malformed task records are rerun.
- Isolate task and model failures. Timeouts are recorded and skipped; load failures do not abort the remaining models.

## Results and leaderboard

Write only under `results/standard-100-v1/<run-id>/`, retaining run metadata, a manifest copy/digest, raw per-task JSONL, aggregates, failures, and logs. Never overwrite historic results.

Create a separate sortable Standard-100 leaderboard with overall/category scores, speed, peak RAM, and runtime. Since this checkout has no shared HTML leaderboard application and Phase 9 is frozen, generate standalone HTML/CSV/JSON outputs and document their location. Do not add the 100-point score to the historic Phase 9 composite.

## Dry-run and smoke boundaries

- Dry-run prints chosen models, all 100 frozen IDs and category totals, settings, manifest digest, and result destination. It must not start llama.cpp or infer.
- Smoke uses one or two tasks per category in a separate output namespace; smoke results never enter the Standard-100 leaderboard.
- Run tests, dry-run, and only the small smoke test. Do not start the full 100-task benchmark or push to GitHub.

## Tests

Cover exact counts and unique/frozen IDs; deterministic selection; same IDs for all models; digest-checked resume; task timeout/failure continuation; model load failure continuation; numeric and multiple-choice parsers; aggregation; model/projector filters; dry-run avoiding inference; and isolation from historical results. Run the existing suite before and after implementation. Dry-run must show 100 tasks and 15 eligible models.

## Alternatives considered

1. **Recommended: separate Standard-100 runner and results/report namespace that reuse existing helpers.** Keeps current runner contracts small and historical schemas separate.
2. Add Standard-100 modes to `external_benchmark_runner.py`. Shares one entry point but expands the existing four-tool runner with several task/data flows.
3. Refactor all phase scripts into `localmodellab benchmark ...`. The repository has no such CLI today, so this is a larger unrelated change.

## Details to resolve during implementation

- Verify exact pinned dataset revisions and task records before freezing the manifest; IDs, splits, prompts, and scoring rules must be fixed before inference.
- Smoke-check llama.cpp compatibility for every eligible architecture. Record unsupported/failed models rather than silently removing them.
- Keep the shared 180-second task generation timeout finite/configurable; use the same default across categories and models, including EvalPlus. Only a model/runtime compatibility requirement may change it, and the adjustment must be recorded.
