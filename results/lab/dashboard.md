# Local-model lab dashboard

Generated from the sanitized, append-only lab evidence in [`runs.jsonl`](runs.jsonl). The frozen v1 results and leaderboards are not changed by this report.

**0 completed baseline(s)**, **11 completed short calibration(s)**, **8 completed experimental run(s)** of 48. One model at a time; timings and memory belong to the recorded machine and settings.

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

## Qwen_Qwen3.5-4B-Q4_K_M — 2026-12-29T14:12:58.814953Z

- Run: `calibration-qwen35-2b-20261229T141221Z` · pilot · **completed**
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `Qwen_Qwen3.5-4B-Q4_K_M.gguf`, 3,013,027,808 bytes, sha256 `13c16f426047e2de38cd075bdade4a7bcbc8c774384876f677740cda65f8a983`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 105; available RAM 4.16 GiB; swap used 0.35 GiB of 7.37 GiB; CPU load 1.45/1.74/1.65; power profile governor=powersave;epp=balance_performance; idle 54.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2403 MHz sampled; stream observed 32 tokens, live speed 4.57 tok/s; 115 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 9775.3 | 13.1 | 4.4 | 16.78 | 3.99 GiB | 4.25 GiB | 64.0 | 400–2403 |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 9775.3 | 13.1 | 4.4 |

Run wall time 0.6 min; load 6.3 s; lowest available system memory 3.99 GiB; highest package temperature 64.0 °C.

## gemma-4-E2B-it-Q4_0 — 2026-12-29T14:13:32.781804Z

- Run: `calibration-qwen35-2b-20261229T141310Z` · pilot · **failed**
- Stop/error: Input token count changed: requested 128, server read 129
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `gemma-4-E2B-it-Q4_0.gguf`, 2,841,481,184 bytes, sha256 `8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52`, advertised 131072 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 102; available RAM 4.46 GiB; swap used 0.35 GiB of 7.37 GiB; CPU load 1.49/1.71/1.64; power profile governor=powersave;epp=balance_performance; idle 54.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream observed 32 tokens, live speed 8.74 tok/s; 49 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.4 min; load 3.8 s; lowest available system memory 4.43 GiB; highest package temperature 65.0 °C.

## NVIDIA-Nemotron3-Nano-4B-Q4_K_M — 2026-12-29T14:14:05.547899Z

- Run: `calibration-qwen35-2b-20261229T141344Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `NVIDIA-Nemotron3-Nano-4B-Q4_K_M.gguf`, 2,837,072,864 bytes, sha256 `be5d9a656a51922f24f1f09a759cebb694e1f5d9728bf0ef9f8c972c5a0b5ef2`, advertised 1048576 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2402 MHz sampled; stream tokens/speed not observed; 42 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.3 min; load 8.1 s; lowest available system memory 5.03 GiB; highest package temperature 62.0 °C.

## Nanbeige4.3-3B-Q4_K_M — 2026-12-29T14:15:06.323212Z

- Run: `calibration-qwen35-2b-20261229T141417Z` · pilot · **failed**
- Stop/error: Input token count changed: requested 128, server read 129
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `Nanbeige4.3-3B-Q4_K_M.gguf`, 2,793,675,360 bytes, sha256 `13e6af49c47760a4f05cb438ca6d0828ff351f937e9f3fd78ae87a54b23c67d8`, advertised 524288 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 106; available RAM 3.95 GiB; swap used 0.38 GiB of 7.37 GiB; CPU load 1.25/1.59/1.6; power profile governor=powersave;epp=balance_performance; idle 55.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2406 MHz sampled; stream observed 32 tokens, live speed 3.16 tok/s; 183 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.8 min; load 9.8 s; lowest available system memory 3.92 GiB; highest package temperature 67.0 °C.

## Kestrel-4B-Coder-Q4_K_M — 2026-12-29T14:15:54.664703Z

- Run: `calibration-qwen35-2b-20261229T141518Z` · pilot · **completed**
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `Kestrel-4B-Coder-Q4_K_M.gguf`, 2,783,446,976 bytes, sha256 `6b28611d122f53826b9b46bfa85980c042908a576523b70b7f229a76ba65c6d2`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 102; available RAM 3.86 GiB; swap used 0.38 GiB of 7.37 GiB; CPU load 1.33/1.57/1.6; power profile governor=powersave;epp=balance_performance; idle 53.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream observed 32 tokens, live speed 4.87 tok/s; 116 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 9582.8 | 13.4 | 4.7 | 16.16 | 3.73 GiB | 4.40 GiB | 67.0 | 400–2401 |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 9582.8 | 13.4 | 4.7 |

Run wall time 0.6 min; load 7.1 s; lowest available system memory 3.73 GiB; highest package temperature 67.0 °C.

## NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M — 2026-12-29T14:16:18.413898Z

- Run: `calibration-qwen35-2b-20261229T141605Z` · pilot · **failed**
- Stop/error: llama-server exited during load with status 1
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf`, 2,763,146,464 bytes, sha256 `a782d2bdb37387081cf9e2b94df92892eb7fcb6bcf78dc44162465c58e90b490`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 2400–2400 MHz sampled; stream tokens/speed not observed; 1 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load — s; lowest available system memory 5.58 GiB; highest package temperature 61.0 °C.

## granite-4.2-3b-Q4_K_M — 2026-12-29T14:16:57.666341Z

- Run: `calibration-qwen35-2b-20261229T141628Z` · pilot · **completed**
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `granite-4.2-3b-Q4_K_M.gguf`, 2,244,011,552 bytes, sha256 `e0406663965846ae22a403456eb826ccce5f450840491f71952f18a7cb78e7d5`, advertised 131072 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 102; available RAM 3.99 GiB; swap used 0.38 GiB of 7.37 GiB; CPU load 1.24/1.51/1.58; power profile governor=powersave;epp=balance_performance; idle 54.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2402 MHz sampled; stream observed 32 tokens, live speed 6.44 tok/s; 88 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 8105.7 | 15.8 | 6.2 | 13.08 | 3.95 GiB | 3.72 GiB | 66.0 | 400–2402 |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 8105.7 | 15.8 | 6.2 |

Run wall time 0.5 min; load 4.6 s; lowest available system memory 3.95 GiB; highest package temperature 66.0 °C.

## SmolLM3-Q4_K_M — 2026-12-29T14:17:19.144128Z

- Run: `calibration-qwen35-2b-20261229T141705Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `SmolLM3-Q4_K_M.gguf`, 1,915,305,312 bytes, sha256 `8334b850b7bd46238c16b0c550df2138f0889bf433809008cc17a8b05761863e`, advertised 65536 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2403 MHz sampled; stream tokens/speed not observed; 21 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load 4.0 s; lowest available system memory 4.15 GiB; highest package temperature 62.0 °C.

## G9v3-3B.Q4_K_M — 2026-12-29T14:17:40.396554Z

- Run: `calibration-qwen35-2b-20261229T141727Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `G9v3-3B.Q4_K_M.gguf`, 1,843,804,896 bytes, sha256 `e84c0bf09c72ae127c881e6416134842fd3b7bc7731e05f262530ae7ea661235`, advertised 131072 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream tokens/speed not observed; 19 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load 3.6 s; lowest available system memory 4.37 GiB; highest package temperature 62.0 °C.

## LFM2.5-2.6B-Q4_K_M — 2026-12-29T14:17:58.237297Z

- Run: `calibration-qwen35-2b-20261229T141748Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `LFM2.5-2.6B-Q4_K_M.gguf`, 1,674,455,040 bytes, sha256 `02a8b7e17487d326e46d68ce0ba24211e1b80a14c4cd0597fa73c1cd697f52ed`, advertised 131072 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream tokens/speed not observed; 18 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load 3.5 s; lowest available system memory 4.36 GiB; highest package temperature 62.0 °C.

## MiniCPM5-2B-Q4_K_M — 2026-12-29T14:18:16.258740Z

- Run: `calibration-qwen35-2b-20261229T141805Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `MiniCPM5-2B-Q4_K_M.gguf`, 1,561,318,368 bytes, sha256 `ec2d5801640099e97d8d7e8003ad4d81f336e757811f03a26173dddf386602fd`, advertised 131072 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream tokens/speed not observed; 14 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load 2.8 s; lowest available system memory 4.57 GiB; highest package temperature 62.0 °C.

## EXAONE-4.0-1.2B.Q8_0 — 2026-12-29T14:18:38.612743Z

- Run: `calibration-qwen35-2b-20261229T141822Z` · pilot · **completed**
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `EXAONE-4.0-1.2B.Q8_0.gguf`, 1,363,940,320 bytes, sha256 `1a2a3224cec9fb5f3c265a66566c95d84c139c8bde8237b1ec67941118dd7f36`, advertised 65536 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 102; available RAM 5.48 GiB; swap used 0.38 GiB of 7.37 GiB; CPU load 1.57/1.55/1.58; power profile governor=powersave;epp=balance_performance; idle 57.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2400 MHz sampled; stream observed 32 tokens, live speed 10.66 tok/s; 51 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 3911.8 | 32.8 | 10.3 | 6.92 | 5.46 GiB | 1.45 GiB | 66.0 | 400–2400 |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 3911.8 | 32.8 | 10.3 |

Run wall time 0.3 min; load 3.3 s; lowest available system memory 5.46 GiB; highest package temperature 66.0 °C.

## Hy-MT3-1.8B-Q4_K_M — 2026-12-29T14:18:57.204515Z

- Run: `calibration-qwen35-2b-20261229T141844Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `Hy-MT3-1.8B-Q4_K_M.gguf`, 1,348,432,160 bytes, sha256 `bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2400 MHz sampled; stream tokens/speed not observed; 25 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load 4.8 s; lowest available system memory 5.03 GiB; highest package temperature 63.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-29T14:19:20.409221Z

- Run: `calibration-qwen35-2b-20261229T141903Z` · pilot · **completed**
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 104; available RAM 4.97 GiB; swap used 0.38 GiB of 7.37 GiB; CPU load 1.4/1.51/1.57; power profile governor=powersave;epp=balance_performance; idle 59.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream observed 32 tokens, live speed 10.12 tok/s; 60 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 3748.7 | 34.2 | 9.8 | 6.92 | 4.91 GiB | 1.87 GiB | 64.0 | 400–2401 |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 3748.7 | 34.2 | 9.8 |

Run wall time 0.3 min; load 5.0 s; lowest available system memory 4.91 GiB; highest package temperature 64.0 °C.

## LFM3-1.7B-Looped.Q4_K_M — 2026-12-29T14:19:36.799372Z

- Run: `calibration-qwen35-2b-20261229T141925Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `LFM3-1.7B-Looped.Q4_K_M.gguf`, 1,245,135,584 bytes, sha256 `a10bb76376153b4f52b2ca26ef57262636d4158cdc76275bd201ce5d0b11db64`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream tokens/speed not observed; 21 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load 4.0 s; lowest available system memory 4.73 GiB; highest package temperature 61.0 °C.

## K2-Horizon-1B-Q8_0 — 2026-12-29T14:19:50.177632Z

- Run: `calibration-qwen35-2b-20261229T141942Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `K2-Horizon-1B-Q8_0.gguf`, 1,148,614,016 bytes, sha256 `741fb9ad263956c003883cb7caddeb14b4dfb9b4b67b5414ad12967e965dd547`, advertised 131072 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream tokens/speed not observed; 16 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 3.3 s; lowest available system memory 5.49 GiB; highest package temperature 60.0 °C.

## LFM3-Omni-2B-Q4_K_M — 2026-12-29T14:20:03.813934Z

- Run: `calibration-qwen35-2b-20261229T141955Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `LFM3-Omni-2B-Q4_K_M.gguf`, 1,099,630,048 bytes, sha256 `cc0879a5ae593a84ea4681535feb30377f1c867f8feda77b3b5b68b7881dea06`, advertised 128000 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream tokens/speed not observed; 12 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 2.3 s; lowest available system memory 4.82 GiB; highest package temperature 61.0 °C.

## Minico-M2-1.7B-Q4_K_M — 2026-12-29T14:20:15.697148Z

- Run: `calibration-qwen35-2b-20261229T142008Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `Minico-M2-1.7B-Q4_K_M.gguf`, 1,099,628,576 bytes, sha256 `af08c459099d2cd27863e2f4596967e513a4142d95341e44329b300513a37546`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream tokens/speed not observed; 13 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 2.5 s; lowest available system memory 4.80 GiB; highest package temperature 61.0 °C.

## LFM3-1.7B-Q4_K_M — 2026-12-29T14:20:29.826091Z

- Run: `calibration-qwen35-2b-20261229T142021Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `LFM3-1.7B-Q4_K_M.gguf`, 1,099,627,808 bytes, sha256 `3793e1e6e2266919d6e015287221b41100175a98eddaba92e111aed3b05c93c4`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2400 MHz sampled; stream tokens/speed not observed; 13 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 2.5 s; lowest available system memory 4.81 GiB; highest package temperature 61.0 °C.

## LFM3-1.7B-QAD-Q4_0 — 2026-12-29T14:20:41.442740Z

- Run: `calibration-qwen35-2b-20261229T142034Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `LFM3-1.7B-QAD-Q4_0.gguf`, 1,049,615,680 bytes, sha256 `43a7d09a0e9cba91b63eb7052488b9564569bddfd65754d2e426465e572a7452`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 2400–2400 MHz sampled; stream tokens/speed not observed; 12 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 2.3 s; lowest available system memory 4.74 GiB; highest package temperature 63.0 °C.

## granite-4.0-1b-Q4_K_M — 2026-12-29T14:20:56.180242Z

- Run: `calibration-qwen35-2b-20261229T142046Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `granite-4.0-1b-Q4_K_M.gguf`, 1,023,645,440 bytes, sha256 `22ec0f9cc99a90185312de3c882c84e7bd6789bdd050389844380a01a831d7f1`, advertised 131072 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2400 MHz sampled; stream tokens/speed not observed; 19 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load 3.8 s; lowest available system memory 4.78 GiB; highest package temperature 62.0 °C.

## Qwen2.5-Coder-1.5B-Instruct-Q4_K_M — 2026-12-29T14:21:07.047886Z

- Run: `calibration-qwen35-2b-20261229T142100Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `Qwen2.5-Coder-1.5B-Instruct-Q4_K_M.gguf`, 986,048,800 bytes, sha256 `f530705d447660a4336c329981af164b471b60b974b1d808d57e8ec9fe23b239`, advertised 32768 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream tokens/speed not observed; 12 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 2.3 s; lowest available system memory 4.89 GiB; highest package temperature 60.0 °C.

## Llama-3.2-1B-Instruct-Q4_K_M — 2026-12-29T14:21:18.484198Z

- Run: `calibration-qwen35-2b-20261229T142111Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `Llama-3.2-1B-Instruct-Q4_K_M.gguf`, 807,694,464 bytes, sha256 `6f85a640a97cf2bf5b8e764087b1e83da0fdb51d7c9fab7d0fece9385611df83`, advertised 131072 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2400 MHz sampled; stream tokens/speed not observed; 10 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 2.0 s; lowest available system memory 5.01 GiB; highest package temperature 61.0 °C.

## gemma-3-1b-it-Q4_K_M — 2026-12-29T14:21:34.279454Z

- Run: `calibration-qwen35-2b-20261229T142122Z` · pilot · **failed**
- Stop/error: Input token count changed: requested 128, server read 129
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `gemma-3-1b-it-Q4_K_M.gguf`, 806,058,240 bytes, sha256 `8ccc5cd1f1b3602548715ae25a66ed73fd5dc68a210412eea643eb20eb75a135`, advertised 32768 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 105; available RAM 5.46 GiB; swap used 0.38 GiB of 7.37 GiB; CPU load 1.5/1.54/1.57; power profile governor=powersave;epp=balance_performance; idle 57.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2400 MHz sampled; stream observed 32 tokens, live speed 14.87 tok/s; 41 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.2 min; load 2.8 s; lowest available system memory 5.45 GiB; highest package temperature 64.0 °C.

## WeMM-Ecom-0.8B-GGUF — 2026-12-29T14:21:47.226090Z

- Run: `calibration-qwen35-2b-20261229T142137Z` · pilot · **completed**
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `WeMM-Ecom-0.8B-GGUF.gguf`, 534,701,920 bytes, sha256 `bf4bd51b2379b4f68b5c82d053b0316335874937401f52ed7ad1389e319fcc9c`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 102; available RAM 5.28 GiB; swap used 0.38 GiB of 7.37 GiB; CPU load 1.53/1.55/1.58; power profile governor=powersave;epp=balance_performance; idle 53.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream observed 32 tokens, live speed 21.66 tok/s; 26 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 1614.1 | 79.7 | 20.9 | 3.10 | 5.22 GiB | 0.89 GiB | 65.0 | 400–2401 |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 1614.1 | 79.7 | 20.9 |

Run wall time 0.2 min; load 2.0 s; lowest available system memory 5.22 GiB; highest package temperature 65.0 °C.

## LFM2.5-1.2B-Instruct-Q4_K_M — 2026-12-29T14:21:55.190597Z

- Run: `calibration-qwen35-2b-20261229T142150Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `LFM2.5-1.2B-Instruct-Q4_K_M.gguf`, 730,895,168 bytes, sha256 `b1b3de114215d9507409a662a501a631095a479a419584e8a2ded6304b19b4f5`, advertised 128000 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2401 MHz sampled; stream tokens/speed not observed; 8 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 1.5 s; lowest available system memory 5.04 GiB; highest package temperature 62.0 °C.

## LFM2.5-1.2B-Instruct-QAD-Q4_0 — 2026-12-29T14:22:04.936490Z

- Run: `calibration-qwen35-2b-20261229T142159Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `LFM2.5-1.2B-Instruct-QAD-Q4_0.gguf`, 695,755,488 bytes, sha256 `bb741ebb106d543e9de114b843a3d3d73d51c74b5801e69da2abde821a0cb3e1`, advertised 128000 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2400 MHz sampled; stream tokens/speed not observed; 6 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 1.3 s; lowest available system memory 4.90 GiB; highest package temperature 60.0 °C.

## Qwen3.5-0.8B-Q4_0 — 2026-12-29T14:22:15.941490Z

- Run: `calibration-qwen35-2b-20261229T142208Z` · pilot · **completed**
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `Qwen3.5-0.8B-Q4_0.gguf`, 563,036,064 bytes, sha256 `57d1997790d1744fba5b40a7317df71ea5e2acee28c47e78f0cce39c0703f8cf`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 102; available RAM 5.07 GiB; swap used 0.38 GiB of 7.37 GiB; CPU load 1.56/1.56/1.58; power profile governor=powersave;epp=balance_performance; idle 52.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2402 MHz sampled; stream observed 32 tokens, live speed 21.23 tok/s; 26 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048; the largest deliberately sized input in this run was 128 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 128 | 1 | 1794.4 | 71.4 | 20.6 | 3.30 | 5.03 GiB | 0.99 GiB | 66.0 | 400–2402 |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 128 | 1 | 1794.4 | 71.4 | 20.6 |

Run wall time 0.1 min; load 1.8 s; lowest available system memory 5.03 GiB; highest package temperature 66.0 °C.

## google_functiongemma-270m-it-Q4_K_M — 2026-12-29T14:22:21.538072Z

- Run: `calibration-qwen35-2b-20261229T142217Z` · pilot · **failed**
- Stop/error: Input token count changed: requested 128, server read 129
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `google_functiongemma-270m-it-Q4_K_M.gguf`, 253,127,392 bytes, sha256 `321e83ac555d43b7d045f563413acef9e094ba26290360e656e7fd9ae6c6bb94`, advertised 32768 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: 102; available RAM 5.36 GiB; swap used 0.38 GiB of 7.37 GiB; CPU load 1.54/1.56/1.58; power profile governor=powersave;epp=balance_performance; idle 54.0 °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 400–2400 MHz sampled; stream observed 32 tokens, live speed 44.65 tok/s; 14 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 1.3 s; lowest available system memory 5.36 GiB; highest package temperature 64.0 °C.

## LFM2.5-350M-QAD-Q4_0 — 2026-12-29T14:22:27.302532Z

- Run: `calibration-qwen35-2b-20261229T142223Z` · pilot · **failed**
- Stop/error: Could not add exactly one token to the prompt
- Profile: **Experimental experimental-95 — not a standard baseline**
- Model: `LFM2.5-350M-QAD-Q4_0.gguf`, 219,312,832 bytes, sha256 `3d10b6ab8fc91a919534b9558e266255aca0bbc7f6d015963599aa9e74e05b1d`, advertised 128000 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy
- Conditions: **Clean baseline**; ChatGPT/browser/voice: no; OpenCode: no; other background processes: —; available RAM —; swap used — of —; CPU load —; power profile —; idle — °C
- Safety policy: experimental-95, cutoff 95.0 °C, sustained target below 90.0 °C, cooldown 75.0 °C
- Live telemetry: 1601–2400 MHz sampled; stream tokens/speed not observed; 4 monitor sample(s)

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 2 | 2048 | 128 | 64 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=32, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=2 |

Configured context is 2048. No completed sample set was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 0.8 s; lowest available system memory 5.33 GiB; highest package temperature 60.0 °C.
