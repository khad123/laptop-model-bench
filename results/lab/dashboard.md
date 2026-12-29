# Local-model lab dashboard

Generated from the sanitized, append-only lab evidence in [`runs.jsonl`](runs.jsonl). The frozen v1 results and leaderboards are not changed by this report.

**0 completed baseline(s)**, **11 completed short calibration(s)**, **1 completed experimental run(s)** of 18. One model at a time; timings and memory belong to the recorded machine and settings.

![Measured prefill and decode throughput](throughput.svg)

### Power profile comparison

Rows group only the same run class, model, exact settings, environment/background signature and starting temperature within 5°C, load within 0.5, RAM within 0.50 GiB and swap within 64 MiB. Materially different conditions remain separate, qualified evidence. Experimental runs and incomplete calibrations never become full baselines.

| Run class | Model | Settings | Background | Start °C | Load 1m | RAM | Comparability | Power Saver | Balanced | Performance |
|---|---|---|---|---:|---:|---:|---|---|---|---|
| Short calibration (not baseline) | `aaf42c8b7c3c` | 1t/2048ctx/128b/64ub · ecd01870 | clean-baseline; browser=no, OpenCode=no, other=yes | 42.0–47.0 | 1.83–1.85 | 4.80 GiB–4.85 GiB | matched | completed short calibration · decode 2.24 tok/s · prefill 6.59 tok/s · TTFT 19440.4 ms · peak 67.0°C | completed short calibration · decode 6.68 tok/s · prefill 24.90 tok/s · TTFT 5143.7 ms · peak 77.0°C | — |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 1t/2048ctx/128b/64ub · ecd01870 | clean-baseline; browser=no, OpenCode=no, other=yes | 49.0 | 1.80 | 4.78 GiB | separate evidence (single-profile conditions) | — | completed short calibration · decode 5.63 tok/s · prefill 17.50 tok/s · TTFT 7318.0 ms · peak 60.0°C | — |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 1t/2048ctx/128b/64ub · ecd01870 | clean-baseline; browser=no, OpenCode=no, other=yes | 61.0 | 0.92 | 4.69 GiB | separate evidence (single-profile conditions) | — | — | completed short calibration · decode 7.69 tok/s · prefill 25.61 tok/s · TTFT 5000.1 ms · peak 81.0°C |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 1t/2048ctx/128b/64ub · ecd01870 | normal-use; browser=no, OpenCode=yes, other=yes | 45.0 | 1.16 | 4.60 GiB | separate evidence (single-profile conditions) | completed short calibration · decode 2.22 tok/s · prefill 6.77 tok/s · TTFT 18903.7 ms · peak 47.0°C | — | — |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 1t/2048ctx/128b/64ub · ecd01870 | normal-use; browser=no, OpenCode=yes, other=yes | 62.0 | 1.66 | 4.58 GiB | separate evidence (single-profile conditions) | — | stopped: unsafe temperature · peak 87.0°C | — |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 2t/2048ctx/128b/64ub · 50cc7a10 | clean-baseline; browser=no, OpenCode=no, other=yes | 37.0 | 0.94 | 4.82 GiB | separate evidence (single-profile conditions) | completed short calibration · decode 3.60 tok/s · prefill 12.00 tok/s · TTFT 10668.4 ms · peak 40.0°C | — | — |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 2t/2048ctx/128b/64ub · 50cc7a10 | clean-baseline; browser=no, OpenCode=no, other=yes | 66.0 | 1.51 | 4.70 GiB | separate evidence (single-profile conditions) | — | stopped: unsafe temperature · peak 87.0°C | — |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 2t/2048ctx/128b/64ub · 50cc7a10 | normal-use; browser=no, OpenCode=yes, other=yes | 43.0 | 2.15 | 4.48 GiB | separate evidence (single-profile conditions) | completed short calibration · decode 3.73 tok/s · prefill 12.90 tok/s · TTFT 9925.3 ms · peak 51.0°C | — | — |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 3t/2048ctx/128b/64ub · 3034ee46 | clean-baseline; browser=no, OpenCode=no, other=yes | 37.0 | 1.38 | 4.80 GiB | separate evidence (single-profile conditions) | completed short calibration · decode 4.76 tok/s · prefill 16.32 tok/s · TTFT 7844.0 ms · peak 40.0°C | — | — |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 4t/2048ctx/128b/64ub · 6316f107 | clean-baseline; browser=no, OpenCode=no, other=yes | 36.0 | 0.90 | 4.83 GiB | separate evidence (single-profile conditions) | completed short calibration · decode 5.16 tok/s · prefill 17.84 tok/s · TTFT 7179.4 ms · peak 56.0°C | — | — |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 6t/2048ctx/128b/64ub · 57906300 | clean-baseline; browser=no, OpenCode=no, other=yes | 40.0 | 1.25 | 4.82 GiB | separate evidence (single-profile conditions) | completed short calibration · decode 5.79 tok/s · prefill 18.90 tok/s · TTFT 6773.7 ms · peak 64.0°C | — | — |
| Short calibration (not baseline) | `aaf42c8b7c3c` | 8t/2048ctx/128b/64ub · 489f39cc | clean-baseline; browser=no, OpenCode=no, other=yes | 42.0 | 1.95 | 4.82 GiB | separate evidence (single-profile conditions) | completed short calibration · decode 2.58 tok/s · prefill 13.04 tok/s · TTFT 9820.3 ms · peak 52.0°C | — | — |

## Qwen3.5-2B-Q4_K_M — 2026-12-28T23:14:25.323420Z

- Run: `pilot-qwen35-2b-20261228T231359Z` · pilot · **stopped**
- Stop/error: temperature limit
- Profile: **Full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Unclassified**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: standard, cutoff — °C, sustained target below — °C, cooldown — °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 4 | 4096 | 512 | 128 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=128, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=4 |

Configured context is 4096. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.4 min; load 5.4 s; lowest available system memory 3.28 GiB; highest package temperature 90.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-28T23:23:28.271977Z

- Run: `pilot-qwen35-2b-20261228T232004Z` · pilot · **stopped**
- Stop/error: temperature limit
- Profile: **Full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Unclassified**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: standard, cutoff — °C, sustained target below — °C, cooldown — °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 4 | 4096 | 512 | 128 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=128, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=4 |

Configured context is 4096. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

2 partial sample(s) remain in the raw record but are not presented as a baseline because this run did not complete.

Run wall time 3.4 min; load 6.6 s; lowest available system memory 3.23 GiB; highest package temperature 95.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-28T23:24:11.725155Z

- Run: `pilot-qwen35-2b-20261228T232403Z` · pilot · **stopped**
- Stop/error: temperature limit
- Profile: **Full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Unclassified**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: standard, cutoff — °C, sustained target below — °C, cooldown — °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 4 | 4096 | 512 | 128 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=128, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=4 |

Configured context is 4096. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 1.8 s; lowest available system memory 3.22 GiB; highest package temperature 97.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T10:21:52.525995Z

- Run: `calibration-qwen35-2b-20261229T102142Z` · pilot · **stopped**
- Stop/error: unsafe temperature
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Normal use**; ChatGPT/browser/voice: no; OpenCode: yes; other background processes: 104; available RAM 4.58 GiB; swap used 0.14 GiB of 7.37 GiB; CPU load 1.66/1.52/1.21; power profile governor=powersave;epp=balance_performance; idle 62.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 1 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=1 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load 3.3 s; lowest available system memory 4.58 GiB; highest package temperature 87.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T10:26:19.701584Z

- Run: `calibration-qwen35-2b-20261229T102526Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Normal use**; ChatGPT/browser/voice: no; OpenCode: yes; other background processes: 104; available RAM 4.60 GiB; swap used 0.15 GiB of 7.37 GiB; CPU load 1.16/1.38/1.23; power profile governor=powersave;epp=power; idle 45.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 1 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=1 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 18903.7 | 6.8 | 2.2 | 32.86 | 4.56 GiB | 1.88 GiB | 47.0 | — |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 18903.7 | 6.8 | 2.2 |

Run wall time 0.9 min; load 7.1 s; lowest available system memory 4.56 GiB; highest package temperature 47.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T10:35:34.620139Z

- Run: `calibration-qwen35-2b-20261229T103455Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Normal use**; ChatGPT/browser/voice: no; OpenCode: yes; other background processes: 101; available RAM 4.48 GiB; swap used 0.15 GiB of 7.37 GiB; CPU load 2.15/2.1/1.71; power profile governor=powersave;epp=power; idle 43.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 9925.3 | 12.9 | 3.7 | 18.23 | 4.45 GiB | 1.87 GiB | 51.0 | — |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 9925.3 | 12.9 | 3.7 |

Run wall time 0.6 min; load 6.4 s; lowest available system memory 4.45 GiB; highest package temperature 51.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T11:11:51.124801Z

- Run: `calibration-qwen35-2b-20261229T111103Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 102; available RAM 4.80 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 1.83/1.95/1.89; power profile governor=powersave;epp=power; idle 42.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 1 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=1 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 19440.4 | 6.6 | 2.2 | 33.25 | 4.75 GiB | 1.88 GiB | 60.0 | — |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 19440.4 | 6.6 | 2.2 |

Run wall time 0.8 min; load 5.8 s; lowest available system memory 4.75 GiB; highest package temperature 67.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T11:42:10.892209Z

- Run: `calibration-qwen35-2b-20261229T114131Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 104; available RAM 4.82 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 0.94/1.75/2.03; power profile governor=powersave;epp=power; idle 37.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 10668.4 | 12.0 | 3.6 | 19.27 | 4.76 GiB | 1.88 GiB | 40.0 | — |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 10668.4 | 12.0 | 3.6 |

Run wall time 0.7 min; load 6.1 s; lowest available system memory 4.76 GiB; highest package temperature 40.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T11:43:05.838001Z

- Run: `calibration-qwen35-2b-20261229T114231Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 105; available RAM 4.80 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 1.38/1.74/2.01; power profile governor=powersave;epp=power; idle 37.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 3 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=3 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 7844.0 | 16.3 | 4.8 | 14.35 | 4.75 GiB | 1.88 GiB | 40.0 | — |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 7844.0 | 16.3 | 4.8 |

Run wall time 0.6 min; load 6.3 s; lowest available system memory 4.75 GiB; highest package temperature 40.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T11:46:52.331323Z

- Run: `calibration-qwen35-2b-20261229T114619Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 104; available RAM 4.83 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 0.9/1.23/1.74; power profile governor=powersave;epp=power; idle 36.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 4 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=4 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 7179.4 | 17.8 | 5.2 | 13.19 | 4.78 GiB | 1.88 GiB | 56.0 | — |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 7179.4 | 17.8 | 5.2 |

Run wall time 0.5 min; load 5.8 s; lowest available system memory 4.78 GiB; highest package temperature 56.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T11:48:38.351461Z

- Run: `calibration-qwen35-2b-20261229T114806Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 101; available RAM 4.82 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 1.25/1.31/1.72; power profile governor=powersave;epp=power; idle 40.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 6 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=6 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 6773.7 | 18.9 | 5.8 | 12.12 | 4.76 GiB | 1.88 GiB | 40.0 | — |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 6773.7 | 18.9 | 5.8 |

Run wall time 0.5 min; load 5.6 s; lowest available system memory 4.76 GiB; highest package temperature 64.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T11:49:38.476611Z

- Run: `calibration-qwen35-2b-20261229T114857Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 101; available RAM 4.82 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 1.95/1.53/1.78; power profile governor=powersave;epp=power; idle 42.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 8 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=8 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 9820.3 | 13.0 | 2.6 | 21.84 | 4.76 GiB | 1.88 GiB | 40.0 | — |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 9820.3 | 13.0 | 2.6 |

Run wall time 0.7 min; load 5.6 s; lowest available system memory 4.76 GiB; highest package temperature 52.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T12:33:42.795462Z

- Run: `calibration-qwen35-2b-20261229T123325Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 102; available RAM 4.85 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 1.85/1.33/1.33; power profile governor=powersave;epp=balance_performance; idle 47.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 1 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=1 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 5143.7 | 24.9 | 6.7 | 9.78 | 4.79 GiB | 1.88 GiB | 77.0 | — |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 5143.7 | 24.9 | 6.7 |

Run wall time 0.3 min; load 2.3 s; lowest available system memory 4.79 GiB; highest package temperature 77.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T12:38:42.412406Z

- Run: `calibration-qwen35-2b-20261229T123825Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 103; available RAM 4.69 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 0.92/1.14/1.25; power profile governor=powersave;epp=performance; idle 61.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 1 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=1 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 5000.1 | 25.6 | 7.7 | 9.03 | 4.68 GiB | 1.85 GiB | 81.0 | — |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 5000.1 | 25.6 | 7.7 |

Run wall time 0.3 min; load 2.0 s; lowest available system memory 4.68 GiB; highest package temperature 81.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T12:40:37.534108Z

- Run: `calibration-qwen35-2b-20261229T124029Z` · pilot · **stopped**
- Stop/error: unsafe temperature
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 103; available RAM 4.70 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 1.51/1.44/1.35; power profile governor=powersave;epp=balance_performance; idle 66.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 2.1 s; lowest available system memory 4.69 GiB; highest package temperature 87.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T12:51:05.206470Z

- Run: `calibration-qwen35-2b-20261229T125055Z` · pilot · **stopped**
- Stop/error: unsafe temperature
- Profile: **Experimental experimental-90 — not a standard baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 99; available RAM 4.76 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 2.24/1.85/1.63; power profile governor=powersave;epp=balance_performance; idle 57.0 °C
- Safety policy: experimental-90, cutoff 90.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C
- Live telemetry: 900–3601 MHz sampled; stream tokens/speed not observed; 19 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load 2.1 s; lowest available system memory 4.75 GiB; highest package temperature 90.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T13:02:08.758332Z

- Run: `calibration-qwen35-2b-20261229T130146Z` · pilot · **completed**
- Profile: **Short calibration — not a full baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 105; available RAM 4.78 GiB; swap used 0.13 GiB of 7.37 GiB; CPU load 1.8/1.84/1.68; power profile governor=powersave;epp=balance_performance; idle 49.0 °C
- Safety policy: standard, cutoff 85.0 °C, sustained target below 80.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2402 MHz sampled; stream observed 32 tokens, live speed 5.82 tok/s; 78 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 1 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=1 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 7318.0 | 17.5 | 5.6 | 12.82 | 4.74 GiB | 1.88 GiB | 60.0 | 400–2402 |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 7318.0 | 17.5 | 5.6 |

Run wall time 0.4 min; load 2.8 s; lowest available system memory 4.74 GiB; highest package temperature 60.0 °C.

## Qwen_Qwen3.5-4B-Q4_K_M — 2026-12-29T13:46:16.719566Z

- Run: `calibration-qwen35-2b-20261229T134526Z` · pilot · **completed**
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `Qwen_Qwen3.5-4B-Q4_K_M.gguf`, 3,013,027,808 bytes, sha256 `13c16f426047e2de38cd075bdade4a7bcbc8c774384876f677740cda65f8a983`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 102; available RAM 4.12 GiB; swap used 0.31 GiB of 7.37 GiB; CPU load 1.58/1.57/1.56; power profile governor=powersave;epp=balance_performance; idle 51.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2402 MHz sampled; stream observed 32 tokens, live speed 2.70 tok/s; 181 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 1 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=1 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 19084.9 | 6.7 | 2.6 | 30.94 | 3.99 GiB | 4.25 GiB | 59.0 | 400–2402 |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 19084.9 | 6.7 | 2.6 |

Run wall time 0.8 min; load 5.3 s; lowest available system memory 3.99 GiB; highest package temperature 59.0 °C.
