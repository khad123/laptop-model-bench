"""The self-explaining methodology and measurement-limits prose (spec 6.3)."""

from __future__ import annotations

from . import score
from .render_common import (APP_RUNS_PER_MODEL, FORMAT_COMPLIANCE_CEILING,
                            HEADROOM_WARNING_GIB, MISSING, UPPER_BOUND_MARKER)


def _percent(fraction: float) -> str:
    return f"{fraction * 100:.0f}%"


def _swap_sentence(swap: list[float], scores: list[score.ModelScore]) -> str:
    """Return the corrected swap/fit sentence (R48), never a claim the data cannot support."""
    if not swap:
        return ("no run in this store recorded a swap figure, so no fit verdict is asserted "
                "for any model in this dataset; the resource table states the reason per "
                "model rather than naming a verdict.")
    low, high = min(swap), max(swap)
    indeterminate = sum(1 for item in scores
                        if item.fit_verdict == score.FIT_VERDICT_INDETERMINATE)
    not_measured = sum(1 for item in scores
                       if item.fit_verdict == score.FIT_VERDICT_NOT_MEASURED)
    return (f"the measured runs record <code>peak_swap_used_gib</code> between {low:.2f} and "
            f"{high:.2f} GiB, but on this zram machine that figure is kernel housekeeping, not "
            f"memory pressure, so <strong>no fit verdict is asserted for this dataset</strong>: "
            f"{indeterminate} models are indeterminate and {not_measured} are not measured.")


def _verdict_counts(scores: list[score.ModelScore]) -> dict[str, int]:
    """Return the four fit verdicts' counts over the scored rows.

    Derived rather than hard-coded: a second protocol legitimately changes these numbers, and
    a frozen count would turn this prose into a false statement about the store it describes.
    """
    return {verdict: sum(1 for item in scores if item.fit_verdict == verdict)
            for verdict in (score.FIT_VERDICT_FITS, score.FIT_VERDICT_DOES_NOT_FIT,
                            score.FIT_VERDICT_INDETERMINATE, score.FIT_VERDICT_NOT_MEASURED)}


def _fit_criterion_block(scores: list[score.ModelScore]) -> list[str]:
    """Return the corrected fit-criterion prose, the headline correction and the counter-evidence."""
    counts = _verdict_counts(scores)
    withheld = sum(1 for item in scores
                   if item.fit_verdict == score.FIT_VERDICT_NOT_MEASURED
                   and item.quality_index is not None)
    return [
        "<h3>Fit criterion (corrected)</h3>",
        "<p><strong>No fit verdict is asserted for the Standard-100 dataset.</strong> The "
        "Standard-100 artifacts record only <code>peak_swap_used_gib</code> \u2014 peak swap "
        "<em>used</em>. On this machine swap is <strong>zram</strong>: compressed RAM, which "
        "the kernel fills opportunistically with cold anonymous pages <em>because</em> "
        "compressed swap is cheap. Peak swap used therefore conflates kernel housekeeping "
        "with real memory pressure, and <code>pswpout</code> is not a pressure signal here. "
        "Measured live, a 1 GiB model (MiniCPM5-1B) at 1072 MiB peak RSS with 3.9 GiB of RAM "
        "free still produced ~49 MiB of swap-out with only ~1.3 MiB swapped back in \u2014 "
        "housekeeping, not pressure. So the truthful verdict for the models that protocol "
        f"measured is <strong>indeterminate</strong>, not \u201cdoes not fit\u201d; the "
        f"{counts[score.FIT_VERDICT_NOT_MEASURED]} models with no selectable resource "
        "measurement are <strong>not measured</strong>. The two are labelled and explained "
        "differently on the resource table, never collapsed onto one em dash.</p>",
        "<p>A verdict is asserted <strong>only</strong> when a run records swap-<em>in</em> "
        "and run-time available RAM, and the criterion is:</p>",
        f"<pre>fits  iff  peak_rss_gib &lt; {score.RAM_BUDGET_GIB:.1f}\n"
        f"      and  swap_in_gib &le; {score.NEGLIGIBLE_SWAP_IN_FRACTION:.0%} of peak_rss_gib\n"
        f"      and  available_ram_gib at run time &gt; peak_rss_gib</pre>",
        f"<p>Swap-in is judged negligible against peak RSS; the threshold is "
        f"<strong>{score.NEGLIGIBLE_SWAP_IN_FRACTION:.0%} of peak RSS</strong>, an order of "
        f"magnitude above the live measurement (~1.3 MiB swap-in against 1072 MiB RSS, about "
        f"0.1%) so that genuine paging of the working set is still caught. The legacy "
        f"Standard-100 artifacts carry neither <code>swap_in_gib</code> nor "
        f"<code>available_ram_gib</code>, so no Standard-100 model can satisfy this test.</p>",
        "<p><strong>This page now applies that test for real.</strong> The clean-baseline "
        "section measures three models a second time, uncontended, recording swap-in and "
        "run-time available RAM, so it is the first place on this page where a "
        "<strong>fit verdict is asserted at all</strong> \u2014 see that section for the "
        "verdicts and the per-thread figures behind them. Those verdicts belong to that "
        "protocol, not to Standard-100, and are never merged with it. Where both protocols "
        "report the same metric for one model, spec 6.1 refuses to select either, so "
        f"{withheld} models that do have a Standard-100 resource record are shown as "
        "<strong>not measured</strong> here rather than resolved by sort order; the auditor "
        "lists each such conflict. A verdict that is withheld for that reason is a gap in "
        "this table, not a claim that the model does not fit.</p>",
        "<p><strong>Headline corrected.</strong> The honest statement is not that zero of 18 "
        "models fit: it is that <strong>no model fit alongside a ~5 GiB browser, and the "
        "fit test could not tell kernel housekeeping from real pressure</strong>. The original "
        "benchmark ran under memory contention \u2014 Brave held about 5.1 GiB across 13 "
        "processes \u2014 and a 1 GiB model showing 1.6 GiB of swap is a measurement of "
        "co-existing with a browser, not of the model. The counter-evidence: under a clean "
        "baseline MiniCPM5-1B ran cleanly at <strong>147 tok/s prefill / 17.3 tok/s "
        "decode</strong>, so the hardware is contended, not incapable.</p>",
    ]


def methodology_block(scores: list[score.ModelScore]) -> str:
    """Return the self-explaining methodology and measurement-limits section."""
    swap = [item.peak_swap_used_gib for item in scores
            if item.peak_swap_used_gib is not None]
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
        f"{_swap_sentence(swap, scores)}</li>",
        "<li><strong>Second protocol.</strong> The clean-baseline section reports a separate, "
        "uncontended <code>llama-bench</code> protocol with its own "
        "<code>comparable_group</code>. It is shown beside Standard-100 and never merged with "
        "it: no blended index and no combined score. Its records are the only ones on this "
        "page that carry swap-<em>in</em> and run-time available RAM, so they are the only "
        "ones that can support a fit verdict, and that verdict is asserted in that section "
        "alone. Where both protocols report the same metric the value is withheld here and "
        "reported by the auditor as a comparable-group conflict.</li>",
        "</ul>",
        *_fit_criterion_block(scores),
        "<h3>How to read the Pareto, resource, reliability and provenance views</h3>",
        "<ul>",
        "<li><strong>Pareto.</strong> The scatter plots the quality index (y) against "
        "decode tokens/s (x); the two axes are separate and are never combined into a "
        "composite (spec 5.4). Every point is labelled with its speed source (spec 12.4): a "
        "circle is a <code>llama-bench</code> run, a diamond is the Standard-100 in-run "
        "average, and a triangle is the clean-baseline protocol's own "
        "<code>llama-bench</code> run - each registered source has its own shape, so no "
        "traceable measurement is drawn as the unknown-source square. A model with no "
        "llama-bench run is still plotted from its in-run rate; a "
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
        f"{HEADROOM_WARNING_GIB:.1f} GiB is flagged. The <em>Fits</em> column shows the "
        "corrected verdict and, when no verdict can be supported, the reason in full: the "
        "legacy runs record only peak swap <em>used</em>, so their verdict is "
        "<strong>indeterminate</strong> rather than \u201cdoes not fit\u201d, and a model "
        "with no Standard-100 run is <strong>not measured</strong>. The two em dashes mean "
        "different things and carry different labels.</li>",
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
