"""The self-explaining methodology and measurement-limits prose (spec 6.3)."""

from __future__ import annotations

from . import score
from .render_common import (APP_RUNS_PER_MODEL, FORMAT_COMPLIANCE_CEILING,
                            HEADROOM_WARNING_GIB, MISSING, UPPER_BOUND_MARKER)


def _percent(fraction: float) -> str:
    return f"{fraction * 100:.0f}%"


def _swap_sentence(swap: list[float], fits: int) -> str:
    if not swap:
        return ("no run in this store recorded a swap figure, so the fits flag is unknown "
                "rather than true.")
    low, high = min(swap), max(swap)
    return (f"every Standard-100 run records <code>peak_swap_used_gib</code>. The measured "
            f"runs spilled between {low:.2f} and {high:.2f} GiB of swap, and {fits} of "
            f"{len(swap)} models fit (peak RSS below {score.RAM_BUDGET_GIB:.1f} GiB and zero "
            f"swap). Any swap activity flags the model as not fitting (spec 5.7).")


def methodology_block(scores: list[score.ModelScore]) -> str:
    """Return the self-explaining methodology and measurement-limits section."""
    swap = [item.peak_swap_used_gib for item in scores
            if item.peak_swap_used_gib is not None]
    fits = sum(1 for item in scores if item.fits)
    parts = [
        "<h3>Headline quality index</h3>",
        "<p>The headline is the <strong>quality index</strong>: the equal-weight mean of "
        "the chance-corrected category scores (spec 5.3). Multiple-choice categories "
        "(ARC-Challenge, HellaSwag) are chance-corrected per spec 5.1:</p>",
        "<pre>norm = (raw \u2212 1/num_choices) / (1 \u2212 1/num_choices) \u00d7 100\n"
        "if raw &lt; random baseline: norm = 0</pre>",
        "<p>Generative categories (Coding, Math reasoning, Practical) have no chance "
        "baseline, so norm = raw \u00d7 100 (spec 5.2). The index is the mean of the five "
        "chance-corrected components, with ARC-Challenge and HellaSwag weighted "
        "separately; the Knowledge (MCQ) column groups those two components for reading, "
        "so the four displayed category columns do not themselves average to the index. "
        "Each index cell reports how many of the five categories contributed to it.</p>",
        "<p><strong>Instruction-following is omitted because no data source exists</strong> "
        "for it: Phase 5 holds only 2-4 models on the current task set, the rest on an "
        "incompatible version, so spec 12.2 excludes it from the index. It is left out "
        "explicitly, not silently.</p>",
        "<h3>Uncertainty and ties</h3>",
        "<p>Every score cell shows its n. Category intervals are 95% intervals from the "
        "lm-evaluation-harness accuracy SEM, SE = sqrt(p \u00d7 (1 \u2212 p) / n), scaled "
        "onto the chance-corrected scale. The index interval is rendered as "
        "<code>index \u00b1 quality_index_se</code>, where <strong>quality_index_se is a "
        "95% half-width and not a standard error</strong>, despite the field name.</p>",
        "<p><strong>The tie claim is pairwise</strong> (spec 12.7): two models are tied "
        "when their index intervals overlap <em>or</em> any shared category's intervals "
        "overlap. The <em>Tied with</em> column lists exactly the models mutually tied "
        "with that row, and a recommendation card splits the same set into the models tied "
        "on that axis and those tied only on the index or another category. The "
        "<em>Display cluster</em> column is a connected component: rows that share a "
        "cluster are chained by overlapping intervals, and rows in one cluster can carry "
        "different ranks, so cluster membership is display grouping only and is not a "
        "claim that every member is tied to every other. The <em>Rank</em> column is a "
        "display ordinal computed once over the full model set, labelled as such, and is "
        "never the tie claim.</p>",
        f"<p>Subsets below n={score.LOW_POWER_N} are marked low power: a \"low power\" "
        "badge is rendered in the affected score cells, and the affected categories are "
        "listed in the CSV as <code>low_power_categories</code>. Such a sample cannot "
        "resolve differences under about 18 percentage points, so it is never presented "
        "as an ordinary measurement.</p>",
        "<h3>No blended quality+speed headline (spec 5.4)</h3>",
        "<p>No accepted composite of quality and speed exists in the field, so quality, "
        "speed, fit and size are separate axes on this page. No quality+speed composite is "
        "the headline, and none is computed.</p>",
        "<h3>Usability threshold (spec 12.6)</h3>",
        "<p>A model is flagged <strong>unusable</strong> when either its app-generation "
        f"loop-stop rate is \u2265 {_percent(score.UNUSABLE_LOOP_RATE)} or its "
        "Standard-100 format compliance is &lt; "
        f"{_percent(score.UNUSABLE_FORMAT_COMPLIANCE)}. The flag annotates; it never "
        "deletes a row, and unusable and unmeasured models stay visible.</p>",
        f"<p><strong>format_compliance is bounded above by "
        f"{FORMAT_COMPLIANCE_CEILING:.2f}, not 1.00</strong> ({UPPER_BOUND_MARKER} "
        f"{FORMAT_COMPLIANCE_CEILING:.2f}): the 30 EvalPlus tasks never populate "
        "<code>parsed_answer</code> because they are scored by executing their tests, so 30 "
        "of 100 tasks can never count as parseable. The spec 12.6 threshold is applied "
        "against this bounded metric as measured, not against an unbounded 0-1 range.</p>",
        "<h3>Measurement conditions and their limits</h3>",
        "<p>Stated because a confident number with hidden conditions is the failure this "
        "page exists to avoid.</p>",
        "<ul>",
        "<li>The llama-bench artifacts on disk were recorded with <code>-t 4</code> "
        "(4 threads) and <code>-r 3</code> (3 repetitions), <code>-p 512 -n 128</code>, on "
        "a machine with 7.4 GiB of RAM and no GPU offload (<code>-ngl 0</code>). Spec 5.7 "
        "expected <code>-r 5</code>; the artifacts say 3, so the page reports what was "
        "measured.</li>",
        "<li><code>llama-bench --delay</code> defaults to 0, so there is "
        "<strong>no cooldown between repetitions</strong>. Every repetition is averaged "
        "and none is discarded, so any thermal drift between repetitions is uncontrolled "
        "and folded into the mean.</li>",
        "<li>Decode rates taken from the Standard-100 in-run panel are a "
        "<strong>single-run average</strong> over that run's completed tasks, not a "
        "repeated measurement; each speed cell names its source.</li>",
        f"<li>Swap telemetry <strong>{'exists' if swap else 'is absent'}</strong>: "
        f"{_swap_sentence(swap, fits)}</li>",
        "</ul>",
        "<h3>How to read the Pareto, resource, reliability and provenance views</h3>",
        "<ul>",
        "<li><strong>Pareto.</strong> The scatter plots the quality index (y) against "
        "decode tokens/s (x); the two axes are separate and are never combined into a "
        "composite (spec 5.4). Every point is labelled with its speed source (spec 12.4): a "
        "circle is a <code>llama-bench</code> run and a diamond is the Standard-100 in-run "
        "average. A model with no llama-bench run is still plotted from its in-run rate; a "
        "model that has no quality index or no decode rate cannot be placed on the axes and "
        "is named under the plot rather than dropped silently. Filled points are "
        "Pareto-optimal; hollow points are dominated, meaning another plotted model is at "
        "least as fast and at least as good on the <strong>measured point estimates</strong> "
        "— a dominance relation, not a statistical claim; the interval-based tie relation is "
        "in the quality table.</li>",
        "<li><strong>Resource fit.</strong> Peak RSS is the highest measured "
        "<strong>non-swapped</strong> physical memory. The KV cache is already inside that "
        "measurement for the 4096-token runs, so it is not added again (spec 5.7). Headroom "
        f"is {score.RAM_BUDGET_GIB:.1f} GiB minus peak RSS, and headroom below "
        f"{HEADROOM_WARNING_GIB:.1f} GiB is flagged. A model fits only when peak RSS is "
        f"under {score.RAM_BUDGET_GIB:.1f} GiB <em>and</em> no swap was used, so a positive "
        "headroom with a failing fit is explained on the page by the swap figure beside it; "
        "any swap activity is the conservative not-fitting signal. Swap telemetry is absent "
        "for models with no Standard-100 run, and their fit is 'not measured' rather than "
        "true.</li>",
        "<li><strong>Reliability.</strong> Rendered per source protocol and never blended "
        "(spec 12.5). The app-generation panel reports loop-stops as <em>N of M</em> counts "
        f"because with {APP_RUNS_PER_MODEL} runs a rate can only move in 20-point steps; the "
        "fraction is given as a plain number with no percentage and no decimal precision it "
        "does not have. The Standard-100 panel reports format compliance against all 100 "
        "tasks, the <strong>inferred</strong> truncation share (a task whose "
        "<code>completion_tokens</code> equal its category cap, or whose elapsed time reaches "
        "the per-task timeout, per spec 12.5), and the recorded per-failure_type counts; "
        "unparseable answers and execution failures count as wrong and are never retried "
        "(spec 5.5).</li>",
        "<li><strong>Provenance.</strong> One row per evidence record lists the model, axis, "
        "metric, value, n, protocol and protocol version, source path and source date, so "
        "every score on this page resolves to the artifact it came from (acceptance "
        "criterion 4).</li>",
        "<li><strong>Historical and separate protocols.</strong> v1.1 and Phase 9 are shown "
        "as separate, unmerged, labelled groups with their own protocol and the reason they "
        "disagree with Standard-100 (spec 13); the 164-item EvalPlus runs are a separate "
        "labelled group for the same reason (spec 12.3). Nothing there is re-scored, merged "
        "or combined into a composite.</li>",
        "</ul>",
        "<h3>Reading rules</h3>",
        "<p>Missing data renders as "
        f"{MISSING}, never as 0. Failed, incomplete and unusable models remain visible and "
        "labelled. Every score resolves to a source artifact through provenance in the "
        "evidence store. This page is one self-contained file: no network, no CDN and no "
        "external asset, so it opens from <code>file://</code>.</p>",
    ]
    return "\n".join(parts)
