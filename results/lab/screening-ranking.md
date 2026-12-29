## Two-thread screening ranking

**29 completed** results at shared settings: 2 threads, 2048 context, batch 128/64, 32 output tokens, balanced power, 2400 MHz cap, experimental-95 thermal policy, clean-baseline. Requested prompt 128 tokens (effective 128/129 within ±4 tolerance).

Evidence: **20 matched**, **9 unmatched-flagged**. Unmatched rows are ranked for visibility but explicitly flagged and are not treated as matched evidence.

| Rank | Model | Decode tok/s | TTFT ms | Min RAM | Peak °C | Prompt n | Evidence |
|---:|---|---:|---:|---:|---:|---:|---|
| 1 | LFM2.5-350M | 56.57 | 886.7 | 5.43 GiB | 66.0 | 129 | matched (BOS prompt +1 within tolerance) |
| 2 | google_functiongemma-270m-it-Q4_K_M | 43.24 | 550.0 | 5.50 GiB | 66.0 | 129 | matched (BOS prompt +1 within tolerance) |
| 3 | WeMM-Ecom-0.8B-GGUF | 20.92 | 1614.1 | 5.22 GiB | 65.0 | 128 | **unmatched-flagged** — start-condition mismatch |
| 4 | Qwen3.5-0.8B | 20.57 | 1794.4 | 5.03 GiB | 66.0 | 128 | **unmatched-flagged** — start-condition mismatch |
| 5 | LFM2.5-1.2B-Instruct-QAD-Q4_0 | 18.98 | 3036.8 | 5.03 GiB | 68.0 | 129 | matched (BOS prompt +1 within tolerance) |
| 6 | LFM2.5-1.2B-Instruct-Q4_K_M | 18.71 | 2575.5 | 5.11 GiB | 67.0 | 129 | matched (BOS prompt +1 within tolerance) |
| 7 | Llama-3.2-1B-Instruct-Q4_K_M | 16.33 | 2518.8 | 5.06 GiB | 68.0 | 129 | matched (BOS prompt +1 within tolerance) |
| 8 | gemma-3-1b-it-Q4_K_M | 13.92 | 3030.3 | 5.48 GiB | 71.0 | 129 | matched (BOS prompt +1 within tolerance) |
| 9 | Qwen2.5-Coder-1.5B-Instruct-Q4_K_M | 13.38 | 3311.7 | 4.93 GiB | 69.0 | 128 | matched |
| 10 | K2-Horizon-1B-Q8_0 | 13.03 | 3301.2 | 5.50 GiB | 68.0 | 128 | matched |
| 11 | LFM3-1.7B-QAD-Q4_0 | 12.53 | 4370.6 | 4.76 GiB | 70.0 | 128 | matched |
| 12 | LFM3-Omni-2B-Q4_K_M | 12.27 | 3739.7 | 4.90 GiB | 68.0 | 128 | matched |
| 13 | granite-4.0-1b-Q4_K_M | 12.22 | 3867.7 | 4.74 GiB | 72.0 | 128 | **unmatched-flagged** — start-condition mismatch |
| 14 | Minico-M2-1.7B-Q4_K_M | 11.88 | 3768.7 | 4.86 GiB | 69.0 | 128 | matched |
| 15 | LFM3-1.7B | 11.87 | 3736.8 | 4.86 GiB | 68.0 | 128 | matched |
| 16 | LFM3-1.7B-Looped.Q4_K_M | 10.53 | 4346.0 | 4.74 GiB | 67.0 | 128 | matched |
| 17 | EXAONE-4.0-1.2B.Q8_0 | 10.31 | 3911.8 | 5.46 GiB | 66.0 | 128 | matched |
| 18 | Hy-MT3-1.8B-Q4_K_M | 9.82 | 4335.1 | 5.03 GiB | 67.0 | 128 | matched |
| 19 | Qwen3.5-2B-Q4_K_M | 9.79 | 3748.7 | 4.91 GiB | 64.0 | 128 | **unmatched-flagged** — start-condition mismatch |
| 20 | MiniCPM5-2B-Q4_K_M | 9.26 | 5118.9 | 4.60 GiB | 70.0 | 128 | matched |
| 21 | gemma-4-E2B-it-Q4_0 | 8.46 | 2008.0 | 4.30 GiB | 61.0 | 129 | **unmatched-flagged** — start-condition mismatch |
| 22 | LFM2.5-2.6B-Q4_K_M | 8.26 | 6164.0 | 4.40 GiB | 69.0 | 129 | matched (BOS prompt +1 within tolerance) |
| 23 | G9v3-3B.Q4_K_M | 7.69 | 6324.8 | 4.36 GiB | 66.0 | 128 | matched |
| 24 | SmolLM3-Q4_K_M | 6.99 | 6991.2 | 4.15 GiB | 67.0 | 128 | matched |
| 25 | granite-4.2-3b-Q4_K_M | 6.24 | 8105.7 | 3.95 GiB | 66.0 | 128 | **unmatched-flagged** — start-condition mismatch |
| 26 | Kestrel-4B-Coder-Q4_K_M | 4.71 | 9582.8 | 3.73 GiB | 67.0 | 128 | **unmatched-flagged** — start-condition mismatch |
| 27 | Qwen_Qwen3.5-4B-Q4_K_M | 4.43 | 9775.3 | 3.99 GiB | 64.0 | 128 | matched |
| 28 | NVIDIA-Nemotron3-Nano-4B-Q4_K_M | 4.01 | 13850.7 | 4.66 GiB | 67.0 | 129 | **unmatched-flagged** — start-condition mismatch |
| 29 | Nanbeige4.3-3B-Q4_K_M | 3.06 | 16604.9 | 3.97 GiB | 68.0 | 129 | **unmatched-flagged** — start-condition mismatch |

### Selected ModelCircuit quality candidates

| Role | Model | Decode tok/s | TTFT ms | Min RAM | Peak °C | Screening evidence |
|---|---|---:|---:|---:|---:|---|
| capable general-purpose (4B flagship) | Qwen_Qwen3.5-4B-Q4_K_M | 4.43 | 9775.3 | 3.99 GiB | 64.0 | matched |
| efficient general-purpose (2B) | Qwen3.5-2B-Q4_K_M | 9.79 | 3748.7 | 4.91 GiB | 64.0 | unmatched-flagged |
| coding specialist (1.5B) | Qwen2.5-Coder-1.5B-Instruct-Q4_K_M | 13.38 | 3311.7 | 4.93 GiB | 69.0 | matched |
| coding specialist (4B) | Kestrel-4B-Coder-Q4_K_M | 4.71 | 9582.8 | 3.73 GiB | 67.0 | unmatched-flagged |
| fast general instruction control (1B) | Llama-3.2-1B-Instruct-Q4_K_M | 16.33 | 2518.8 | 5.06 GiB | 68.0 | matched |

Prepared quality plan: **ModelCircuit**, exclude **Build Arena** and task families Sprint, Full, Game, Vision, Advanced; 14 tasks/model, max 70 attempts, profiles off, context 8192, threads 4, device laptop, environment A, cap 2400 MHz. Executed: **false**.

```bash
cd /home/conan/Work/Model-Circuit/circuit && sudo /home/conan/modeldeck/.venv/bin/python /home/conan/modeldeck/lab_cap.py run --cap-mhz 2400 --state /run/modelrook-cpu-cap.json -- /home/conan/Work/Model-Circuit/circuit/mc run --device laptop --models qwen_qwen3_5_4b_q4_k_m,qwen3_5_2b_q4_k_m,qwen2_5_coder_1_5b_instruct_q4_k_m,kestrel_4b_coder_q4_k_m,llama_3_2_1b_instruct_q4_k_m --tasks S01,S04,S05,C01,C05,C10,C15,L03,T01,R01,R04,R08,P01,P03 --profiles off --context 8192 --threads 4 --tag lab-quality-01 --environment A --loop-guard on
```

