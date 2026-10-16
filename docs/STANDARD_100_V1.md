# Standard-100 v1

## Purpose

Standard-100 adds a short, objective task mix for comparing the currently installed small GGUF models. It is versioned independently from Phase 9 and writes only to `results/standard-100-v1/`.

## Frozen set and models

The checked-in manifest has exactly 100 unique task IDs:

| Category | Tasks | Split | Score |
| --- | ---: | --- | --- |
| EvalPlus HumanEval+ | 30 | Test | Executes the task's fixed HumanEval+ tests inside a Docker sandbox |
| GSM8K | 25 | Test | Exact normalized numeric final answer |
| ARC-Challenge | 20 | Test | Exact answer choice |
| HellaSwag | 15 | Validation | Exact continuation choice |
| Practical | 10 | Authored, fixed | Exact output or JSON value |

The EvalPlus subset is evenly spaced through the pinned stable source order. The other source tasks are selected once by the recorded seed (42) and stable SHA-256 task-ID ranking. The task payload file includes only the selected rows, not the full source datasets. Source repository names, commit revisions, task references, source row hashes, prompt/evaluator versions, payload hashes, and the overall manifest digest are recorded in `tasks/standard-100-v1/manifest.json` and `items.jsonl`.

Expected model pool: 15 active GGUFs discovered from the user's current Hugging Face cache. The four recent model downloads (Jamba Reasoning 3B, Ministral 3 3B Reasoning, Nanbeige 4.2 3B, and NeoHorse-1 4B) are included; Phi-4-mini-instruct is also included. Discovery uses the active `refs/main` revision. MiniCPM5-2B Q8_0, Gemma 3 4B Q4_K_M, Qwen3.5 4B Q4_K_M, and all projector GGUFs containing `mmproj` are excluded.

## Run commands

Use Linux with the current llama.cpp server and Docker. The runner has no Python package dependency; it reuses the project's existing model discovery, llama-server, and resource sampling helpers. The fixed selected task payloads are bundled, so a dataset download is not required for inference.

Inspect all models and task IDs without creating output or starting a server:

```bash
python3 scripts/standard100_benchmark.py --all --dry-run
```

Run the five-task smoke on one model:

```bash
python3 scripts/standard100_benchmark.py --model "K2-Horizon-0.9B-Q4_K_M.gguf" --smoke
```

Run one model across all tasks or all discovered eligible models sequentially:

```bash
python3 scripts/standard100_benchmark.py --model "K2-Horizon-0.9B-Q4_K_M.gguf"
python3 scripts/standard100_benchmark.py --all
```

Each actual run asks for an explicit `y` confirmation. The full 100-task pool across 15 models is potentially very long; the implementation and smoke check do not run it automatically.

Resume a prior run using the exact same output directory and settings:

```bash
python3 scripts/standard100_benchmark.py \
  --model "K2-Horizon-0.9B-Q4_K_M.gguf" \
  --resume \
  --output results/standard-100-v1/RUN_FOLDER
```

The default generation timeout is 180 seconds for every task and can be changed with `--task-timeout`. Other defaults: 4 threads, 4096 context, GPU layers 0, temperature 0, seed 42, reasoning off. `--threads`, `--context`, and `--task-timeout` are recorded and included in resume validation.

Build a sortable report from completed full runs only:

```bash
python3 scripts/build_standard100_leaderboard.py
```

To aggregate selected run folders, pass `--run results/standard-100-v1/RUN_FOLDER` for each one. Outputs are `leaderboard.html`, `leaderboard.csv`, and `leaderboard.json` under `results/standard-100-v1/leaderboard/`. Smoke runs, partial runs, and runs with unknown correctness values are omitted.

## Checkpoint and result structure

Each task is appended and flushed to `<run>/<model-id>/tasks.jsonl` immediately after generation/scoring. The record contains task/category ID, model SHA-256, manifest digest, settings fingerprint, generation status, raw response, correctness when available, parse/failure category, elapsed time, token counts, and llama.cpp rates when reported. Null metrics remain null.

`model.json` binds resume to the model file/hash, llama.cpp version, manifest digest, and settings. `resource-telemetry.json` records CPU, peak process-tree RAM, system RAM, swap, and available temperature readings. Model-load failures and task failures are recorded; later models continue. A timeout restarts the llama-server before the next task. Valid completed task records are skipped on resume. A malformed final JSONL line is ignored; malformed interior records fail loudly. Settings/model/manifest mismatches refuse resume rather than mixing results.

`summary.json` contains per-model task results and run status. EvalPlus generated code is executed in a Docker container with no network, read-only root, bounded CPU/memory/PIDs, and a temporary filesystem. Task test timeouts are separately capped at 15 seconds. Generation token rates exclude sandbox time.

## Score interpretation and limitations

The headline score is the equally weighted percent correct across all 100 tasks, with category scores shown separately. Every generation failure counts as incorrect. Correctness is deterministic and does not use an LLM judge. The practical tasks test exact structured answers and simple instructions; they do not represent a full web app or long coding project.

This is a screening set, not a leaderboard-grade statistical benchmark. It is intentionally small enough to run more conveniently than 164 Python coding tasks, but 100 tasks per model is still substantial on CPU. Results are comparable only for the same manifest digest, compatible model settings, and benchmark version. Scores from different model quantizations, llama.cpp builds, context lengths, or changed prompts should be labeled separately. The Standard-100 score must not be added to Phase 9's historical composite.

The runner currently targets Linux and the Hugging Face cache. Windows, GPU offload, multi-turn/tool-use behavior, subjective quality, long-form app generation, and broad coding coverage are outside this version.
