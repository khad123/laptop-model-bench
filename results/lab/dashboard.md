# Local-model lab dashboard

Generated from the sanitized, append-only lab evidence in [`runs.jsonl`](runs.jsonl). The frozen v1 results and leaderboards are not changed by this report.

**0 completed run(s)** of 3. One model at a time; timings and memory belong to the recorded machine and settings.

![Measured prefill and decode throughput](throughput.svg)

## Qwen3.5-2B-Q4_K_M — 2026-12-28T23:14:25.323420Z

- Run: `pilot-qwen35-2b-20261228T231359Z` · pilot · **stopped**
- Stop/error: temperature limit
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 4 | 4096 | 512 | 128 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=128, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=4 |

Configured context is 4096. No measured sample was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.4 min; load 5.4 s; lowest available system memory 3.28 GiB; highest package temperature 90.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-28T23:23:28.271977Z

- Run: `pilot-qwen35-2b-20261228T232004Z` · pilot · **stopped**
- Stop/error: temperature limit
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 4 | 4096 | 512 | 128 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=128, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=4 |

Configured context is 4096; the largest deliberately sized input in this run was 512 tokens. This verifies that tested input, not a practical-context claim.

### Individual measured samples

| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 512 | 1 | 20542.0 | 24.9 | 5.3 | 44.30 | 3.29 GiB | 1.91 GiB | 51.0 |
| 512 | 2 | 27068.9 | 18.9 | 5.0 | 52.29 | 3.26 GiB | 1.91 GiB | 51.0 |

### Medians by input size

| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |
|---:|---:|---:|---:|---:|
| 512 | 2 | 23805.5 | 21.9 | 5.2 |

Run wall time 3.4 min; load 6.6 s; lowest available system memory 3.23 GiB; highest package temperature 95.0 °C.

## Qwen3.5-2B-Q4_K_M — 2026-12-28T23:24:11.725155Z

- Run: `pilot-qwen35-2b-20261228T232403Z` · pilot · **stopped**
- Stop/error: temperature limit
- Model: `Qwen3.5-2B-Q4_K_M.gguf`, 1,280,835,840 bytes, sha256 `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`, advertised 262144 context tokens
- Runtime: llama.cpp b13410, commit `afaa31378`, binary sha256 `93ad81354f2cada928fed8f049330278fa46f811c0e08e43288d0fe28055b0a7`
- Device: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz, 8 logical CPUs, 7.37 GiB RAM, graphics Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] [8086:5917] (rev 07), kernel 7.3.11-1-omarchy

### Exact settings

| threads | context | batch | ubatch | other recorded settings |
|---:|---:|---:|---:|---|
| 4 | 4096 | 512 | 128 | cache_k=f16, cache_v=f16, device=none, flash_attention=off, gpu_layers=0, ignore_eos=True, load_mode=mmap, mlock=False, op_offload=False, output_tokens=128, parallel=1, projector=None, prompt_cache=False, seed=42, server_warmup=True, speculative=None, temperature=0, threads_batch=4 |

Configured context is 4096. No measured sample was recorded, so this run makes no tested-input or practical-context claim.

### Measured samples

No measured samples were recorded for this run.

Run wall time 0.1 min; load 1.8 s; lowest available system memory 3.22 GiB; highest package temperature 97.0 °C.
