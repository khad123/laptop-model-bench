#!/usr/bin/env python3
"""Render the additive local-model lab report from public evidence records."""

import argparse
import hashlib
import json
import statistics
from html import escape
from pathlib import Path


def load_jsonl(path):
    runs = []
    for number, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if (
            not isinstance(value, dict)
            or value.get("schema") != 1
            or not isinstance(value.get("run_id"), str)
            or not isinstance(value.get("samples"), list)
        ):
            raise ValueError(f"{path}:{number}: expected a schema 1 lab record")
        runs.append(value)
    return runs


def minutes(seconds):
    return f"{seconds / 60:.1f} min"


def gib(value):
    return "—" if value is None else f"{value / 2**30:.2f} GiB"


def median(values):
    values = [v for v in values if isinstance(v, (int, float))]
    return statistics.median(values) if values else None


def number(value, digits=1):
    return "—" if value is None else f"{value:.{digits}f}"


def summarized(run):
    groups = {}
    for sample in run.get("samples", []):
        if sample.get("phase") != "measured":
            continue
        groups.setdefault(sample.get("workload"), []).append(sample)
    return groups


def thermal_policy(run):
    policy = run.get("thermal_policy")
    if isinstance(policy, dict):
        return policy
    if (
        run.get("baseline_eligible") is False
        and not str(run.get("profile", "")).startswith("short-calibration")
    ):
        return {"name": "experimental", "experimental": True}
    return {"name": "standard", "experimental": False}


def is_experimental(run):
    policy = thermal_policy(run)
    return bool(policy.get("experimental")) or policy.get("name") != "standard"


def is_calibration(run):
    return (
        str(run.get("profile", "")).startswith("short-calibration")
        and not is_experimental(run)
    )


def is_standard_baseline(run):
    return (
        not is_experimental(run)
        and not is_calibration(run)
        and run.get("kind", "pilot") == "pilot"
        and run.get("profile", "full-baseline") == "full-baseline"
    )


def chart_svg(runs):
    rows = []
    for run in runs:
        if run.get("outcome", {}).get("status") != "completed":
            continue
        if not is_standard_baseline(run):
            continue
        for workload, samples in sorted(summarized(run).items(), key=lambda x: int(x[0])):
            rows.append(
                (
                    f"{run.get('model', {}).get('name', run['run_id'])} · {workload} tokens",
                    median([s.get("prefill_tps") for s in samples]),
                    median([s.get("decode_tps") for s in samples]),
                )
            )
    if not rows:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="90" viewBox="0 0 720 90">'
            '<rect width="100%" height="100%" fill="#ffffff"/>'
            '<text x="20" y="38" font-family="sans-serif" font-size="16" fill="#20242a">'
            'No measured samples yet</text>'
            '<text x="20" y="62" font-family="sans-serif" font-size="12" fill="#555">'
            'Stopped or failed runs remain visible in the tables below.</text></svg>\n'
        )
    width, row_height, top = 960, 52, 54
    height = top + row_height * len(rows) + 24
    prompt_max = max((v[1] or 0) for v in rows) or 1
    decode_max = max((v[2] or 0) for v in rows) or 1
    left, right = 280, 920
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>text{font:13px sans-serif;fill:#20242a}.small{font-size:11px;fill:#555}.title{font-size:16px;font-weight:600}</style>',
        '<text x="20" y="25" class="title">Measured medians: prefill (blue) and decode (green) tokens/s</text>',
        f'<text x="{left}" y="44" class="small">prefill max {prompt_max:.1f} tok/s</text>',
        f'<text x="{left + 300}" y="44" class="small">decode max {decode_max:.1f} tok/s</text>',
    ]
    for index, (label, prompt, decode) in enumerate(rows):
        y = top + index * row_height
        lines.append(f'<text x="20" y="{y + 16}">{escape(label)}</text>')
        for offset, value, maximum, color in (
            (0, prompt, prompt_max, "#3b6ea8"),
            (150, decode, decode_max, "#3f8553"),
        ):
            length = 0 if value is None else 250 * value / maximum
            lines.append(
                f'<rect x="{left + offset}" y="{y + 4}" width="{length:.1f}" height="16" fill="{color}"/>'
            )
            text = "—" if value is None else f"{value:.1f}"
            lines.append(
                f'<text x="{left + offset + length + 5:.1f}" y="{y + 16}" class="small">{text}</text>'
            )
        lines.append(
            f'<text x="{left}" y="{y + 36}" class="small">CPU decode excludes prompt processing; lower TTFT is better.</text>'
        )
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


POWER_COLUMNS = (
    ("power-saver", "Power Saver"),
    ("balanced", "Balanced"),
    ("performance", "Performance"),
)


def power_profile_name(conditions):
    named = conditions.get("power_profile_name")
    if named in dict(POWER_COLUMNS):
        return named
    text = str(conditions.get("power_profile", "")).strip().lower()
    if "epp=power" in text:
        return "power-saver"
    if "epp=balance_performance" in text:
        return "balanced"
    if "epp=performance" in text or "governor=performance" in text:
        return "performance"
    return "unknown"


def comparison_candidate(run):
    if run.get("kind", "pilot") != "pilot" or is_experimental(run):
        return None
    conditions = run.get("baseline_conditions")
    if not isinstance(conditions, dict):
        return None
    power = power_profile_name(conditions)
    if power not in dict(POWER_COLUMNS):
        return None
    idle = conditions.get("idle_temp_c")
    if not isinstance(idle, (int, float)):
        return None
    profile = run.get("profile", "full-baseline")
    if is_calibration(run):
        run_class = "Short calibration (not baseline)"
    elif profile == "full-baseline":
        run_class = "Full baseline"
    else:
        return None
    background = conditions.get("background") or {}
    settings = json.dumps(run.get("settings", {}), sort_keys=True, separators=(",", ":"))
    model = run.get("model", {}).get("sha256") or run.get("model", {}).get("file", "")
    key = (
        run_class,
        model,
        settings,
        conditions.get("environment_class", run.get("environment_class", "unknown")),
        bool(background.get("chatgpt_browser_voice")),
        bool(background.get("opencode")),
        bool(background.get("other_running")),
    )
    return key, float(idle), run, power, run_class, conditions


def _matched_conditions(first, second):
    a, b = first[5], second[5]
    def number(conditions, key, index=None):
        value = conditions.get(key)
        if index is not None:
            value = value[index] if isinstance(value, list) and len(value) > index else None
        return value if isinstance(value, (int, float)) else None
    checks = (
        (number(a, "idle_temp_c"), number(b, "idle_temp_c"), 5.0),
        (number(a, "available_ram_bytes"), number(b, "available_ram_bytes"), 512 * 1024**2),
        (number(a, "swap_used_bytes"), number(b, "swap_used_bytes"), 64 * 1024**2),
        (number(a, "cpu_load", 0), number(b, "cpu_load", 0), 0.5),
    )
    return all(
        left is not None and right is not None and abs(left - right) <= tolerance
        for left, right, tolerance in checks
    )


def comparison_lines(runs):
    base_groups = {}
    for run in runs:
        candidate = comparison_candidate(run)
        if candidate:
            base_groups.setdefault(candidate[0], []).append(candidate)

    clusters = []
    for key, entries in base_groups.items():
        current = []
        for entry in sorted(entries, key=lambda item: item[1]):
            if not current or all(_matched_conditions(entry, other) for other in current):
                current.append(entry)
            else:
                clusters.append((key, current))
                current = [entry]
        if current:
            clusters.append((key, current))
    if not clusters:
        return []

    lines = [
        "### Power profile comparison",
        "",
        "Rows group only the same run class, model, exact settings, environment/background "
        "signature and starting temperature within 5°C, load within 0.5, RAM within 0.50 GiB "
        "and swap within 64 MiB. Materially different conditions remain separate, qualified "
        "evidence. Experimental runs and incomplete calibrations never become full baselines.",
        "",
        "| Run class | Model | Settings | Background | Start °C | Load 1m | RAM | Comparability | Power Saver | Balanced | Performance |",
        "|---|---|---|---|---:|---:|---:|---|---|---|---|",
    ]
    for key, entries in sorted(clusters, key=lambda item: (item[0], item[1][0][1])):
        run_class, model_id, settings_text, environment, browser, opencode, other = key
        settings = json.loads(settings_text)
        digest = hashlib.sha256(settings_text.encode()).hexdigest()[:8]
        settings_label = (
            f"{settings.get('threads', '—')}t/{settings.get('context', '—')}ctx/"
            f"{settings.get('batch', '—')}b/{settings.get('ubatch', '—')}ub · {digest}"
        )
        background = (
            f"{environment}; browser={'yes' if browser else 'no'}, "
            f"OpenCode={'yes' if opencode else 'no'}, other={'yes' if other else 'no'}"
        )
        temperatures = [entry[1] for entry in entries]
        start_text = (
            f"{temperatures[0]:.1f}"
            if temperatures[0] == temperatures[-1]
            else f"{temperatures[0]:.1f}–{temperatures[-1]:.1f}"
        )

        def load_value(entry):
            loads = entry[5].get("cpu_load") or []
            return loads[0] if loads else None

        def range_text(values, template):
            values = [value for value in values if isinstance(value, (int, float))]
            if not values:
                return "—"
            low, high = min(values), max(values)
            return template(low) if low == high else f"{template(low)}–{template(high)}"

        load_text = range_text([load_value(entry) for entry in entries], lambda v: f"{v:.2f}")
        ram_text = range_text(
            [entry[5].get("available_ram_bytes") for entry in entries],
            lambda v: f"{v / 2**30:.2f} GiB",
        )
        profiles = {entry[3] for entry in entries}
        comparability = (
            "matched" if len(profiles) > 1
            else "separate evidence (single-profile conditions)"
        )
        cells = {}
        for power, _label in POWER_COLUMNS:
            matching = sorted(
                (entry[2] for entry in entries if entry[3] == power),
                key=lambda value: value.get("recorded_at", ""),
            )
            rendered = []
            for run in matching:
                status = run.get("outcome", {}).get("status", "unknown")
                summary = run.get("summary", {})
                peak = summary.get("temp_max_c")
                peak_text = "—" if peak is None else f"{peak:.1f}°C"
                if status == "completed":
                    samples = [
                        sample for sample in run.get("samples", [])
                        if sample.get("phase") == "measured"
                    ]
                    decode = median([sample.get("decode_tps") for sample in samples])
                    prefill = median([sample.get("prefill_tps") for sample in samples])
                    ttft = median([sample.get("ttft_ms") for sample in samples])
                    prefix = (
                        "accepted full baseline"
                        if run_class == "Full baseline" else "completed short calibration"
                    )
                    rendered.append(
                        f"{prefix} · decode {number(decode, 2)} tok/s · prefill "
                        f"{number(prefill, 2)} tok/s · TTFT {number(ttft)} ms · peak {peak_text}"
                    )
                else:
                    reason = "; ".join(
                        str(error) for error in run.get("outcome", {}).get("errors", [])
                    ) or status
                    rendered.append(f"stopped: {reason} · peak {peak_text}")
            cells[power] = "<br>".join(rendered) or "—"
        lines.append(
            f"| {run_class} | `{model_id[:12]}` | {settings_label} | {background} | "
            f"{start_text} | {load_text} | {ram_text} | {comparability} | "
            f"{cells['power-saver']} | {cells['balanced']} | {cells['performance']} |"
        )
    lines.append("")
    return lines


def screening_lines(screening):
    rows = screening.get("ranking") or []
    if not rows:
        return []
    counts = screening.get("counts") or {}
    config = screening.get("common_settings") or {}
    plan = screening.get("quality_test_plan") or {}
    selected = screening.get("selected_quality_candidates") or []
    lines = [
        "## Two-thread screening ranking",
        "",
        f"**{counts.get('completed', len(rows))} completed** results at shared settings: "
        f"{config.get('threads', 2)} threads, {config.get('context', 2048)} context, "
        f"batch {config.get('batch', 128)}/{config.get('ubatch', 64)}, "
        f"{config.get('output_tokens', 32)} output tokens, "
        f"{config.get('power_profile', 'balanced')} power, "
        f"{config.get('cpu_max_mhz', 2400):.0f} MHz cap, "
        f"{config.get('thermal_policy', 'experimental-95')} thermal policy, "
        f"{config.get('environment_class', 'clean-baseline')}. "
        f"Requested prompt {config.get('requested_prompt_tokens', 128)} tokens "
        f"(effective 128/129 within ±{config.get('prompt_tolerance_tokens', 4)} tolerance).",
        "",
        f"Evidence: **{counts.get('matched', 0)} matched**, "
        f"**{counts.get('unmatched_flagged', 0)} unmatched-flagged**. "
        "Unmatched rows are ranked for visibility but explicitly flagged and are not treated as matched evidence.",
        "",
        "| Rank | Model | Decode tok/s | TTFT ms | Min RAM | Peak °C | Prompt n | Evidence |",
        "|---:|---|---:|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        evidence = row.get("evidence_status", "matched")
        if evidence != "matched":
            evidence = "**unmatched-flagged** — start-condition mismatch"
        elif row.get("effective_prompt_tokens") == 129:
            evidence = "matched (BOS prompt +1 within tolerance)"
        lines.append(
            f"| {row.get('rank', '—')} | {row.get('name', row.get('id'))} | "
            f"{number(row.get('decode_tps'), 2)} | {number(row.get('ttft_ms'))} | "
            f"{gib(row.get('min_available_ram_bytes'))} | "
            f"{number(row.get('peak_temp_c'))} | "
            f"{row.get('effective_prompt_tokens', '—')} | {evidence} |"
        )
    if selected:
        lines += [
            "",
            "### Selected ModelCircuit quality candidates",
            "",
            "| Role | Model | Decode tok/s | TTFT ms | Min RAM | Peak °C | Screening evidence |",
            "|---|---|---:|---:|---:|---:|---|",
        ]
        for item in selected:
            flag = item.get("evidence_status", "matched")
            if flag != "matched":
                flag = "unmatched-flagged"
            lines.append(
                f"| {item.get('role', '—')} | {item.get('name', item.get('id'))} | "
                f"{number(item.get('decode_tps'), 2)} | {number(item.get('ttft_ms'))} | "
                f"{gib(item.get('min_available_ram_bytes'))} | "
                f"{number(item.get('peak_temp_c'))} | {flag} |"
            )
    if plan:
        lines += [
            "",
            f"Prepared quality plan: **{plan.get('harness', 'ModelCircuit')}**, "
            f"exclude **{', '.join(plan.get('exclude', []))}** and task families "
            f"{', '.join(plan.get('excluded_task_families', []))}; "
            f"{plan.get('task_count_per_model')} tasks/model, "
            f"max {plan.get('max_attempts')} attempts, profiles "
            f"{', '.join(plan.get('profiles', []))}, context {plan.get('context')}, "
            f"threads {plan.get('threads')}, device {plan.get('device')}, "
            f"environment {plan.get('environment')}, cap {plan.get('cap_mhz')} MHz. "
            f"Executed: **{str(plan.get('executed', False)).lower()}**.",
            "",
            "```bash",
            str(plan.get("command", "")),
            "```",
        ]
    lines.append("")
    return lines


def tuning_lines(run):
    model = run.get("model", {})
    runtime = run.get("runtime", {})
    device = run.get("device", {})
    settings = run.get("settings", {})
    policy = run.get("policy", {})
    outcome = run.get("outcome", {})
    errors = outcome.get("errors") or []
    trials = run.get("trials", [])
    condition = next((t.get("conditions") for t in trials if t.get("conditions")), {})
    environment = run.get("environment_class") or condition.get("environment_class")
    environment_label = {
        "normal-use": "Normal use", "clean-baseline": "Clean baseline",
    }.get(environment, "Unclassified")
    background = condition.get("background", {})
    yes_no = lambda value: "yes" if value else "no"
    loads = condition.get("cpu_load") or []
    experimental_note = (
        f"- Thermal policy: **Experimental {thermal_policy(run).get('name', 'unknown')} — "
        "not a standard baseline**"
        if is_experimental(run) else None
    )
    lines = [
        f"## {model.get('name', run['run_id'])} — {run.get('recorded_at', '')}",
        "",
        f"- Run: `{run['run_id']}` · tuning · **{outcome.get('status', 'unknown')}**",
        *([experimental_note] if experimental_note else []),
        *([f"- Stop/error: {'; '.join(map(str, errors))}"] if errors else []),
        f"- Model: `{model.get('file', '—')}`, sha256 `{model.get('sha256', '—')}`, "
        f"advertised {model.get('advertised_context', '—')} context tokens",
        f"- Runtime: {runtime.get('name', '—')} {runtime.get('build', '—')}, "
        f"binary sha256 `{runtime.get('sha256', '—')}`",
        f"- Device: {device.get('cpu', '—')}, {device.get('logical_cpus', '—')} logical CPUs, "
        f"{gib(device.get('ram_bytes'))} RAM, graphics {device.get('graphics', '—')}",
        f"- Recorded conditions: **{environment_label}**; "
        f"ChatGPT/browser/voice: {yes_no(background.get('chatgpt_browser_voice'))}; "
        f"OpenCode: {yes_no(background.get('opencode'))}; other background processes: "
        f"{background.get('other_count', '—')}; available RAM "
        f"{gib(condition.get('available_ram_bytes'))}; swap used "
        f"{gib(condition.get('swap_used_bytes'))} of {gib(condition.get('swap_total_bytes'))}; "
        f"CPU load {'/'.join(str(x) for x in loads) or '—'}; power profile "
        f"{condition.get('power_profile', '—')}; idle {number(condition.get('idle_temp_c'))} °C.",
        f"- Fixed settings for this sweep: context {settings.get('context', '—')}, "
        f"batch {settings.get('batch', '—')}, ubatch {settings.get('ubatch', '—')}. "
        "Context, batch and thinking settings were not varied here.",
        f"- Safety policy: {policy.get('thermal_policy', 'standard')}, cutoff "
        f"{number(policy.get('thermal_cutoff_c'))} °C, sustained target below "
        f"{number(policy.get('sustained_target_c'))} °C, cool to "
        f"{number(policy.get('cooldown_target_c'))} °C before advancing, timeout "
        f"{number(policy.get('timeout_s'))} s.",
        "",
        "### Thread sweep",
        "",
        "| phase | generation threads | prompt threads | decision | reason | TTFT ms | prefill tok/s | decode tok/s | sustained decode | retention | peak °C | min available | power profile |",
        "|---|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for trial in run.get("trials", []):
        spec = trial.get("spec", {})
        primary = trial.get("metrics", {}).get("primary") or {}
        retention = primary.get("performance_retention")
        lines.append(
            f"| {trial.get('phase', '—')} | {spec.get('threads', '—')} | "
            f"{spec.get('threads_batch', '—')} | {trial.get('decision', '—')} | "
            f"{trial.get('reason') or '—'} | {number(primary.get('ttft_ms'))} | "
            f"{number(primary.get('prefill_tps'))} | {number(primary.get('decode_tps'))} | "
            f"{number(primary.get('sustained_decode_tps'))} | "
            f"{'—' if retention is None else f'{retention:.0%}'} | "
            f"{number(trial.get('peak_temp_c'))} | {gib(trial.get('min_available_bytes'))} | "
            f"{trial.get('power_profile') or '—'} |"
        )
    lines += [
        "",
        "Only trials marked accepted completed safely after cooldown. Stopped or interrupted "
        "samples are never counted as a verified preset.",
        "",
    ]
    recommendations = run.get("recommendations") or {}
    if recommendations:
        lines += [
            "### Verified recommendations",
            "",
        ]
        for key, label in (
            ("fastest_sustainable", "fastest sustainable"),
            ("balanced_cool", "balanced / cool"),
        ):
            choice = recommendations.get(key)
            if not choice:
                continue
            spec = choice.get("spec", {})
            primary = choice.get("metrics") or {}
            lines += [
                f"**{label}**: {spec.get('threads', '—')} generation threads, "
                f"{spec.get('threads_batch', '—')} prompt threads · sustained "
                f"{number(primary.get('sustained_decode_tps'))} tok/s · peak "
                f"{number(choice.get('peak_temp_c'))} °C. {choice.get('basis', '')}",
                "",
            ]
    else:
        lines += [
            "### No verified recommendation",
            "",
            "No completed, cooled and stable trial exists yet. Untested settings are never "
            "labelled optimal.",
            "",
        ]
    return lines


def telemetry_text(telemetry):
    frequency = telemetry.get("cpu_frequency_mhz") or {}
    if frequency.get("observed"):
        frequency_text = (
            f"{frequency.get('min'):.0f}–{frequency.get('max'):.0f} MHz sampled"
        )
    else:
        frequency_text = "CPU frequency not observed"
    stream = telemetry.get("stream") or {}
    if stream.get("observed"):
        rate = stream.get("live_tps")
        rate_text = "missing" if rate is None else f"{rate:.2f} tok/s"
        stream_text = (
            f"stream observed {stream.get('tokens')} tokens, live speed {rate_text}"
        )
    else:
        stream_text = "stream tokens/speed not observed"
    return (
        f"{frequency_text}; {stream_text}; "
        f"{telemetry.get('monitor_samples', 0)} monitor sample(s)"
    )


def render(runs, svg, screening=None):
    runs = sorted(runs, key=lambda r: (r.get("recorded_at", ""), r["run_id"]))
    baseline_runs = [r for r in runs if is_standard_baseline(r)]
    calibration_runs = [r for r in runs if is_calibration(r)]
    experiment_runs = [r for r in runs if is_experimental(r)]
    completed_baselines = sum(
        1 for r in baseline_runs if r.get("outcome", {}).get("status") == "completed"
    )
    completed_calibrations = sum(
        1 for r in calibration_runs if r.get("outcome", {}).get("status") == "completed"
    )
    completed_experiments = sum(
        1 for r in experiment_runs if r.get("outcome", {}).get("status") == "completed"
    )
    lines = [
        "# Local-model lab dashboard",
        "",
        "Generated from the sanitized, append-only lab evidence in [`runs.jsonl`](runs.jsonl). "
        "The frozen v1 results and leaderboards are not changed by this report.",
        "",
        f"**{completed_baselines} completed baseline(s)**, "
        f"**{completed_calibrations} completed short calibration(s)**, "
        f"**{completed_experiments} completed experimental run(s)** of {len(runs)}. "
        "One model at a time; timings and memory belong to the recorded machine and settings.",
        "",
    ]
    if svg and runs:
        lines += ["![Measured prefill and decode throughput](throughput.svg)", ""]
    if not runs:
        lines += ["No lab runs have been recorded yet.", ""]
        return "\n".join(lines)
    if screening:
        lines += screening_lines(screening)
    lines += comparison_lines(runs)
    for run in runs:
        if run.get("kind") == "tuning":
            lines += tuning_lines(run)
            continue
        model = run.get("model", {})
        runtime = run.get("runtime", {})
        device = run.get("device", {})
        settings = run.get("settings", {})
        outcome = run.get("outcome", {}).get("status", "unknown")
        errors = run.get("outcome", {}).get("errors") or []
        if is_experimental(run):
            policy = thermal_policy(run)
            profile_note = (
                f"**Experimental {policy.get('name', 'unknown')} — "
                "not a standard baseline**"
            )
        elif is_calibration(run):
            profile_note = "**Short calibration — not a full baseline**"
        else:
            profile_note = "**Full baseline**"
        limits = run.get("limits", {})
        condition = run.get("baseline_conditions") or {}
        environment = run.get("environment_class") or condition.get("environment_class")
        environment_label = {
            "normal-use": "Normal use", "clean-baseline": "Clean baseline",
        }.get(environment, "Unclassified")
        background = condition.get("background", {})
        yes_no = lambda value: "yes" if value else "no"
        loads = condition.get("cpu_load") or []
        lines += [
            f"## {model.get('name', run['run_id'])} — {run.get('recorded_at', '')}",
            "",
            f"- Run: `{run['run_id']}` · {run.get('kind', 'run')} · **{outcome}**",
            *([f"- Stop/error: {'; '.join(map(str, errors))}"] if errors else []),
            f"- Profile: {profile_note}",
            f"- Model: `{model.get('file', '—')}`, {model.get('bytes', 0):,} bytes, "
            f"sha256 `{model.get('sha256', '—')}`, advertised {model.get('advertised_context', '—')} context tokens",
            f"- Runtime: {runtime.get('name', '—')} {runtime.get('build', '—')}, "
            f"commit `{runtime.get('commit', '—')}`, binary sha256 `{runtime.get('sha256', '—')}`",
            f"- Device: {device.get('cpu', '—')}, {device.get('logical_cpus', '—')} logical CPUs, "
            f"{gib(device.get('ram_bytes'))} RAM, graphics {device.get('graphics', '—')}, "
            f"kernel {device.get('kernel', '—')}",
            f"- Conditions: **{environment_label}**; ChatGPT/browser/voice: "
            f"{yes_no(background.get('chatgpt_browser_voice'))}; OpenCode: "
            f"{yes_no(background.get('opencode'))}; other background processes: "
            f"{background.get('other_count', '—')}; available RAM "
            f"{gib(condition.get('available_ram_bytes'))}; swap used "
            f"{gib(condition.get('swap_used_bytes'))} of {gib(condition.get('swap_total_bytes'))}; "
            f"CPU load {'/'.join(str(x) for x in loads) or '—'}; power profile "
            f"{condition.get('power_profile', '—')}; idle "
            f"{number(condition.get('idle_temp_c'))} °C",
            f"- Safety policy: {thermal_policy(run).get('name', 'standard')}, cutoff "
            f"{number(limits.get('thermal_cutoff_c'))} °C, sustained target below "
            f"{number(limits.get('sustained_target_c'))} °C, cooldown "
            f"{number(limits.get('cooldown_target_c'))} °C",
            *([f"- Live telemetry: {telemetry_text(run.get('live_telemetry'))}"]
              if run.get("live_telemetry") else []),
            "",
            "### Exact settings",
            "",
            "| threads | context | batch | ubatch | other recorded settings |",
            "|---:|---:|---:|---:|---|",
        ]
        extras = ", ".join(
            f"{key}={settings[key]}" for key in sorted(settings)
            if key not in {"threads", "context", "batch", "ubatch"}
        )
        lines += [
            f"| {settings.get('threads', '—')} | {settings.get('context', '—')} | "
            f"{settings.get('batch', '—')} | {settings.get('ubatch', '—')} | {extras or '—'} |",
            "",
        ]
        groups = summarized(run) if outcome == "completed" else {}
        partial = 0 if outcome == "completed" else sum(
            1 for sample in run.get("samples", []) if sample.get("phase") == "measured"
        )
        largest = max((int(k) for k in groups if str(k).isdigit()), default=0)
        if groups:
            context_note = (
                f"Configured context is {settings.get('context', '—')}; the largest deliberately "
                f"sized input in this run was {largest} tokens. This verifies that tested input, "
                "not a practical-context claim."
            )
        else:
            context_note = (
                f"Configured context is {settings.get('context', '—')}. No completed sample set was "
                "recorded, so this run makes no tested-input or practical-context claim."
            )
        lines += [context_note, ""]
        if groups:
            lines += [
                "### Individual measured samples",
                "",
                "| workload | repeat | TTFT ms | prefill tok/s | decode tok/s | total s | min available | peak RSS | max °C | CPU MHz |",
                "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
            ]
            for sample in run.get("samples", []):
                if sample.get("phase") != "measured":
                    continue
                freq_min = sample.get("cpu_frequency_min_mhz")
                freq_max = sample.get("cpu_frequency_max_mhz")
                freq_text = (
                    f"{freq_min:.0f}–{freq_max:.0f}"
                    if isinstance(freq_min, (int, float))
                    and isinstance(freq_max, (int, float)) else "—"
                )
                lines.append(
                    f"| {sample.get('workload', '—')} | {sample.get('repeat', '—')} | "
                    f"{number(sample.get('ttft_ms'))} | {number(sample.get('prefill_tps'))} | "
                    f"{number(sample.get('decode_tps'))} | {number(sample.get('total_s'), 2)} | "
                    f"{gib(sample.get('mem_available_min_bytes'))} | "
                    f"{gib(sample.get('process_rss_peak_bytes'))} | {number(sample.get('temp_max_c'))} | "
                    f"{freq_text} |"
                )
            lines += [
                "",
                "### Medians by input size",
                "",
                "| input tokens | samples | TTFT ms | prefill tok/s | decode tok/s |",
                "|---:|---:|---:|---:|---:|",
            ]
            for workload, samples in sorted(groups.items(), key=lambda x: int(x[0])):
                lines.append(
                    f"| {workload} | {len(samples)} | "
                    f"{number(median([s.get('ttft_ms') for s in samples]))} | "
                    f"{number(median([s.get('prefill_tps') for s in samples]))} | "
                    f"{number(median([s.get('decode_tps') for s in samples]))} |"
                )
        else:
            message = "No measured samples were recorded for this run."
            if partial:
                message = (
                    f"{partial} partial sample(s) remain in the raw record but are not presented "
                    "as a baseline because this run did not complete."
                )
            lines += ["### Measured samples", "", message]
        summary = run.get("summary", {})
        if summary:
            lines += [
                "",
                f"Run wall time {minutes(summary.get('duration_s', 0))}; load "
                f"{number(summary.get('load_s'), 1)} s; lowest available system memory "
                f"{gib(summary.get('mem_available_min_bytes'))}; highest package temperature "
                f"{number(summary.get('temp_max_c'))} °C.",
            ]
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, required=True)
    parser.add_argument("--svg", type=Path, required=True)
    parser.add_argument("--screening", type=Path)
    args = parser.parse_args()
    runs = load_jsonl(args.input)
    screening = None
    screening_path = args.screening or args.input.parent / "screening-ranking.json"
    if screening_path.is_file():
        screening = json.loads(screening_path.read_text())
    svg = chart_svg(runs)
    args.svg.parent.mkdir(parents=True, exist_ok=True)
    args.svg.write_text(svg)
    args.markdown.write_text(render(runs, svg, screening=screening))


if __name__ == "__main__":
    main()
