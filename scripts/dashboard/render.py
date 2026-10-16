"""Self-contained HTML rendering: the page shell and every section builder (spec 6.3).

Each section is a small pure function of the scored rows: the recommendation strip, the
quality table, the Pareto scatter, the resource-fit table, the two per-protocol reliability
tables, the provenance table and the label-only historical/separate-protocol section. The
static page material (``CSS``/``JS``) and the page-wide
display constants live in :mod:`dashboard.render_common`; the methodology prose lives in
:mod:`dashboard.render_methodology`. This module stays the composition root and re-exports
the names it itself uses (``methodology_block``, ``MISSING``, ``TIED_MARKER``, ``FITS_YES``,
``FITS_NO``, ``HEADROOM_WARNING_GIB``, ``APP_PROTOCOL``, ``STANDARD_PROTOCOL``,
``APP_RUNS_PER_MODEL``, ``CSS``, ``JS``). ``UPPER_BOUND_MARKER`` and
``FORMAT_COMPLIANCE_CEILING`` are not re-exported here; they are used only by the methodology
and live in :mod:`dashboard.render_common`.

Conventions this module exists to keep honest:

* The tie claim is **pairwise** (R36). ``ModelScore.tied_with`` is the tie marker, the tie
  cluster from ``score.tie_groups`` is display grouping only, and ``competition_rank`` is a
  display ordinal computed once over the **full** model set - never over a filtered subset,
  where it silently renumbers.
* ``quality_index_se`` is a **95% half-width**, not a standard error, despite the field name
  (R35). The page renders ``index +- quality_index_se`` and never says "SE".
* ``format_compliance`` is bounded above by 0.70 because the 30 EvalPlus tasks never
  populate ``parsed_answer`` (R26/R28). The methodology block states the ceiling and that
  the 12.6 threshold is applied against the bounded metric.
* The fit verdict is the four-way ``fit_verdict`` discriminator, not the raw swap figure
  (R48): the legacy artifacts record only peak swap *used*, which is kernel housekeeping on
  this zram machine, so their verdict is ``indeterminate`` and its reason is shown in the
  cell - never ``does not fit``, and never collapsed with the ``not measured`` em dash.
* The ``fits`` boolean is kept only for compatibility. It is ``None`` for every row in this
  dataset because no row carries a supportable verdict, so it is deliberately empty in the
  CSV/JSON; a reader should read ``fit_verdict`` and treat a blank ``fits`` as "no verdict
  asserted", not as "fits = no".
* ``audit.find_audit_findings`` returns defects **and** reassurance rows in one list,
  distinguished only by ``kind``; ``candidate_cleared`` is routed to its own section (R40).
* A missing measurement renders as an em dash and is never coerced to zero (12.1).
* Truncation is **inferred**, not measured (spec 12.5): a task counts when its
  ``completion_tokens`` equal the category's cap or its elapsed time reaches the per-task
  timeout, and the column header says "inferred".
* Spec 6.1: a metric whose records span more than one ``comparable_group`` is never
  aggregated; ``score._sole_record`` selects none and ``audit`` reports the conflict.
* Spec 13 keeps v1.1 and Phase 9 as separate, labelled, unmerged groups, and spec 12.3 keeps
  the EvalPlus-164 runs as their own labelled group; none enters a composite.

The HTML is a single self-contained file - no CDN, no external asset, no JS library - and
is byte-identical across runs on unchanged inputs; ``generated_at`` is passed in by the
caller and is the only time-dependent value on the page.
"""

from __future__ import annotations

import csv
import html
import json
import math
import re
from pathlib import Path

from . import audit, score, stats
from .evidence import (CLEAN_BASELINE, UNKNOWN_SOURCE, CleanBaseline, CleanBaselineMeasurement,
                       HistoricalGroup, SPEED_SOURCE_CLEAN_BASELINE, SPEED_SOURCE_IN_RUN,
                       SPEED_SOURCE_LLAMA_BENCH, EvidenceRecord)
from .render_common import (APP_PROTOCOL, APP_RUNS_PER_MODEL, CSS, FITS_NO, FITS_YES,
                            HEADROOM_WARNING_GIB, JS, MISSING, STANDARD_PROTOCOL,
                            TIED_MARKER)
from .render_methodology import methodology_block

SVG_MARGIN_LEFT = 66
SVG_MARGIN_RIGHT = 26
SVG_MARGIN_TOP = 26
SVG_MARGIN_BOTTOM = 52
POINT_RADIUS = 5.0
KNOWLEDGE_CATEGORIES: tuple[str, ...] = ("arc_challenge", "hellaswag")
CATEGORY_COLUMNS: tuple[tuple[str, str], ...] = (
    ("evalplus", "Coding"),
    ("gsm8k", "Math reasoning"),
    ("knowledge", "Knowledge (MCQ)"),
    ("practical", "Practical"),
)
_CATEGORY_AXIS: dict[str, str] = {"coder": "evalplus", "reasoner": "gsm8k"}
AXIS_TITLES: tuple[tuple[str, str], ...] = (
    ("coder", "Best coder"),
    ("reasoner", "Best reasoner"),
    ("knowledge", "Best knowledge & Q&A (proxy)"),
    ("fastest", "Fastest usable"),
    ("lightest", "Lightest usable"),
)
TIED_MARKER_CLASS = "tied"
TIEBREAK_NOTE = ("These models are statistically indistinguishable at these sample sizes; "
                 "the order shown is a tiebreak (reliability first, then speed), not a "
                 "ranking.")

_QUANT = re.compile(r"(?i)\b(i?q[0-9]+(?:_[a-z0-9]+)*)\b")
_SEVERITY_ORDER = {severity: index for index, severity in enumerate(audit.SEVERITIES)}
_CLUSTER_PREFIX = "C"
_PERCENT_PLACES = 2

CSV_FIELDS: tuple[str, ...] = (
    "model_key", "model_label", "quant", "installed", "size_gib", "quality_index",
    "quality_index_half_width_95", "contributing_categories", "is_partial",
    "low_power", "low_power_categories",
    "coding", "coding_n", "math", "math_n", "knowledge_mcq", "knowledge_mcq_n",
    "practical", "practical_n", "display_rank", "tie_group", "tie_group_size",
    "tied_with_count", "tied_with", "decode_tokens_per_second", "speed_source",
    "peak_rss_gib", "peak_swap_used_gib", "headroom_gib", "fits", "fit_verdict",
    "fit_reason", "loop_stop_rate",
    "format_compliance", "truncation_rate", "unusable", "unusable_reason",
)


def render_html(scores: list[score.ModelScore], groups: list[list[str]],
                findings: list[audit.AuditFinding], generated_at: str,
                records: list[EvidenceRecord] | None = None,
                historical: list[HistoricalGroup] | None = None,
                clean_baseline: CleanBaseline | None = None,
                clean_repeats: tuple[CleanBaseline, ...] = ()) -> str:
    """Return the whole self-contained dashboard page for the given inputs.

    ``records`` is optional for backward compatibility with callers that only hold scored
    rows, but acceptance criterion 4 needs it: without the evidence records the page cannot
    trace a single score to its source artifact, so the provenance view states that it was
    not supplied rather than silently showing an empty table. ``historical`` carries spec
    13's label-only groups and spec 12.3's separate coding protocol; when it is not supplied
    the section states so rather than rendering a silent blank. ``clean_baseline`` is the
    second measurement protocol (R48's follow-up) and is rendered **beside** Standard-100,
    never merged into it; when it is not supplied the section says so.
    """
    parts = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Laptop model bench — consolidated dashboard</title>",
        f"<style>{CSS}</style>",
        "</head>",
        "<body>",
        "<h1>Laptop model bench</h1>",
        f'<p class="meta">Consolidated dashboard. Generated '
        f'<time datetime="{_esc(generated_at)}">{_esc(generated_at)}</time> — the newest '
        f"input artifact's mtime, not wall-clock. Byte-identical across runs on unchanged "
        f"inputs.</p>",
        '<section id="recommendations">',
        "<h2>Recommendation strip</h2>",
        '<p class="note">Winner eligibility is restricted to models that are '
        "<strong>installed and usable</strong> (spec 12.1). The tied-with lists name the "
        "models that are statistically indistinguishable from the winner; the full pairwise "
        "tie set for every model is in the quality table.</p>",
        recommendation_strip(scores, groups),
        "</section>",
        '<section id="quality">',
        "<h2>Quality table</h2>",
        '<p class="note">Every score cell shows its n. Missing measurements render as '
        f"{MISSING} and are never coerced to zero. Rank is a display ordinal; the tie claim "
        "is the pairwise tied-with column.</p>",
        quality_table(scores, groups),
        "</section>",
        '<section id="pareto">',
        "<h2>Pareto: quality against speed</h2>",
        '<p class="note">Quality index (y) against decode tokens/s (x) as two separate '
        "axes, never blended into a composite (spec 5.4). Each point is labelled with its "
        "speed source (spec 12.4): there is no quality+speed score here. Filled points are "
        "Pareto-optimal; hollow points are dominated by another plotted model.</p>",
        pareto_svg(scores),
        _pareto_note(scores),
        "</section>",
        '<section id="resources">',
        "<h2>Resource fit</h2>",
        resource_table(scores),
        "</section>",
        '<section id="clean-baseline">',
        "<h2>Clean baseline — the second protocol</h2>",
        clean_baseline_section(clean_baseline, scores, clean_repeats),
        "</section>",
        '<section id="reliability">',
        "<h2>Reliability, by protocol</h2>",
        reliability_table(scores, records),
        "</section>",
        '<section id="provenance">',
        "<h2>Provenance</h2>",
        provenance_table(records),
        "</section>",
        '<section id="historical">',
        "<h2>Historical and separate protocols (label-only)</h2>",
        historical_section(historical),
        "</section>",
        '<section id="audit">',
        "<h2>Audit</h2>",
        _audit_section(findings),
        "</section>",
        '<section id="methodology">',
        "<h2>Methodology and limits</h2>",
        methodology_block(scores),
        "</section>",
        f"<script>{JS}</script>",
        "</body>",
        "</html>",
        "",
    ]
    return "\n".join(parts)


def recommendation_strip(scores: list[score.ModelScore], groups: list[list[str]]) -> str:
    """Return one card per axis, restricted to installed and usable models (spec 12.1).

    ``groups`` is accepted for the plan's fixed signature. The tie claim shown on a card is
    the pairwise ``tied_with`` of the winner, so the display cluster is deliberately not
    used here: rendering it would present display grouping as if it were the tie claim.
    """
    pool = [item for item in scores if item.installed and not item.unusable]
    cards = [
        _axis_card("coder", "Best coder", pool, _coder_value, True, True),
        _axis_card("reasoner", "Best reasoner", pool, _reasoner_value, True, True),
        _axis_card("knowledge", "Best knowledge & Q&A (proxy)", pool, _knowledge_value,
                   True, True),
        _axis_card("fastest", "Fastest usable", pool, _speed_value, True, False),
        _axis_card("lightest", "Lightest usable", pool, _size_value, False, False),
    ]
    return '<div class="strip">' + "".join(cards) + "</div>"


def quality_table(scores: list[score.ModelScore], groups: list[list[str]]) -> str:
    """Return the HF-style quality table; failures and missing data stay visible."""
    ranks = score.competition_rank(scores)
    clusters = _clusters(groups)
    header = "".join(
        f'<th data-col="{column}" tabindex="0" scope="col">{_esc(title)}</th>'
        for column, title in (
            ("model", "Model"), ("quant", "Quant"), ("size", "Size GiB"),
            ("index", "Quality index"), ("evalplus", "Coding"),
            ("gsm8k", "Math reasoning"), ("knowledge", "Knowledge (MCQ)"),
            ("practical", "Practical"), ("rank", "Rank (display order)"),
            ("group", "Display cluster (connected component)"),
            ("ties", "Tied with (pairwise)"),
        ))
    rows = "".join(_quality_row(item, ranks.get(item.model_key), clusters)
                   for item in _ordered(scores))
    caption = ('<caption>Per-model quality index and category scores; every score cell shows '
               "its n, missing values render as the em dash and are never zero, and the "
               "tied-with column carries the pairwise tie claim.</caption>")
    return (f'<div class="scroll"><table id="quality-table">{caption}<thead><tr>{header}'
            f"</tr></thead><tbody>{rows}</tbody></table></div>")


def pareto_svg(scores: list[score.ModelScore], width: int = 900,
               height: int = 480) -> str:
    """Return an inline SVG scatter of quality index (y) against decode tokens/s (x).

    Two axes, two units, no composite (spec 5.4). Every point carries its speed source - a
    circle for ``llama-bench``, a diamond for the Standard-100 in-run panel (spec 12.4) - so
    a model without a llama-bench run is plotted from in-run data and never dropped. Only a
    model holding both a quality index and a decode rate can be placed on the axes; the rest
    are named below the plot rather than silently omitted. Pareto-optimal points are filled,
    dominated points are hollow rings. The axes scale to the data, with a guard so an empty
    or single-point input cannot divide by zero.
    """
    width = max(int(width), 320)
    height = max(int(height), 200)
    points = sorted(
        (item for item in scores
         if item.quality_index is not None and item.decode_tokens_per_second is not None),
        key=lambda item: (item.decode_tokens_per_second, item.model_key))
    if not points:
        return (f'<svg class="pareto" viewBox="0 0 {width} {height}" width="{width}" '
                f'height="{height}" role="img" aria-label="No plotted model">'
                f'<text class="empty" x="{width // 2}" y="{height // 2}" '
                f'text-anchor="middle">No model has both a quality index and a decode rate '
                f"to plot.</text></svg>")
    left, top = SVG_MARGIN_LEFT, SVG_MARGIN_TOP
    plot_w = width - left - SVG_MARGIN_RIGHT
    plot_h = height - top - SVG_MARGIN_BOTTOM
    x0, x1 = _axis_domain([item.decode_tokens_per_second for item in points])
    y0, y1 = _axis_domain([item.quality_index for item in points])

    def sx(value: float) -> float:
        return left + (value - x0) / (x1 - x0) * plot_w

    def sy(value: float) -> float:
        return top + (y1 - value) / (y1 - y0) * plot_h

    frontier = {item.model_key for item in points if not _dominated(item, points)}
    parts = [
        f'<svg class="pareto" viewBox="0 0 {width} {height}" width="{width}" '
        f'height="{height}" role="img" aria-label="Quality index against decode tokens per '
        f'second; each point labelled by speed source">',
        f'<rect class="plot" x="{left}" y="{top}" width="{plot_w}" height="{plot_h}"/>',
        f'<line class="axis" x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" '
        f'y2="{top + plot_h}"/>',
        f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}"/>',
    ]
    for value in (y0, y1):
        parts.append(f'<text class="tick" x="{left - 6}" y="{sy(value) + 4:.2f}" '
                     f'text-anchor="end">{value:.1f}</text>')
    for value in (x0, x1):
        parts.append(f'<text class="tick" x="{sx(value):.2f}" y="{top + plot_h + 18}" '
                     f'text-anchor="middle">{value:.1f}</text>')
    parts.append(f'<text class="axis-label" x="{left + plot_w / 2:.2f}" y="{height - 8}" '
                 f'text-anchor="middle">Decode tokens/s (higher is better) — source '
                 f"labelled per point</text>")
    parts.append(f'<text class="axis-label" x="14" y="{top + plot_h / 2:.2f}" '
                 f'transform="rotate(-90 14 {top + plot_h / 2:.2f})" text-anchor="middle">'
                 f"Quality index (higher is better)</text>")
    for item in points:
        source = item.speed_source or UNKNOWN_SOURCE
        state = "frontier" if item.model_key in frontier else "dominated"
        summary = "Pareto-optimal" if item.model_key in frontier else "dominated"
        title = _esc(f"{item.model_key} — quality index {item.quality_index:.2f}, "
                     f"{item.decode_tokens_per_second:.2f} tokens/s "
                     f"(source {source}); {summary}")
        x, y = sx(item.decode_tokens_per_second), sy(item.quality_index)
        shape = _pareto_shape(source)
        extra = (f' data-model="{_esc(item.model_key)}" data-source="{_esc(source)}"'
                 f' data-shape="{shape}"')
        parts.append(_swatch(shape, x, y, f"pt {state}", extra, f"<title>{title}</title>"))
    parts.extend(_pareto_legend(left, top, plot_w))
    parts.append("</svg>")
    return "\n".join(parts)


def _pareto_legend(left: int, top: int, plot_w: int) -> list[str]:
    """Return the visible source key (spec 12.4/R20): a swatch per speed source.

    Without this the shape difference is invisible and the caption's claim that every point
    is labelled by source would be unverifiable on the page.
    """
    x = max(left + 8, left + plot_w - 190)
    y = top + 14
    entries = (
        ("circle", f"{SPEED_SOURCE_LLAMA_BENCH} (circle)"),
        ("diamond", f"{SPEED_SOURCE_IN_RUN} (diamond)"),
        ("triangle", f"{SPEED_SOURCE_CLEAN_BASELINE} (triangle)"),
        ("square", "source unknown (square)"),
    )
    parts = []
    for index, (shape, label) in enumerate(entries):
        cy = y + index * 18
        parts.append(_swatch(shape, x, cy, "legend"))
        parts.append(f'<text class="legend-label" x="{x + 12}" y="{cy + 4}">'
                     f"{_esc(label)}</text>")
    return parts


def resource_table(scores: list[score.ModelScore]) -> str:
    """Return the resource-fit table, with the swap figure beside the fit flag (spec 5.7).

    Peak RSS is measured non-swapped physical memory; the KV cache is not added because the
    4096-token peak already includes it. ``elapsed_seconds`` is a resource record too (R18),
    but it is a duration and is deliberately never read as memory or shown here.
    """
    header = "".join(
        f"<th scope=\"col\">{_esc(title)}</th>"
        for title in ("Model", "Peak RSS GiB", "Size GiB",
                      f"Headroom vs {score.RAM_BUDGET_GIB:.1f} GiB", "Fits", "Swap observed"))
    rows = "".join(_resource_row(item)
                   for item in sorted(scores, key=lambda item: item.model_key))
    note = (f'<p class="note">Peak RSS is the highest measured non-swapped physical memory '
            f"(spec 5.7); it already includes the KV cache for the 4096-token runs, so the KV "
            f"cache is not added again. Headroom is {score.RAM_BUDGET_GIB:.1f} GiB minus peak "
            f"RSS; headroom below {HEADROOM_WARNING_GIB:.1f} GiB is flagged. <strong>No fit "
            f"verdict is asserted for the legacy data</strong>: those runs record only peak "
            f"swap <em>used</em>, and on a zram machine that figure is kernel housekeeping, "
            f"not memory pressure, so their verdict is <strong>indeterminate</strong> and the "
            f"reason is stated in the cell. A verdict is asserted only when a run records "
            f"swap-in and run-time available RAM: peak RSS under "
            f"{score.RAM_BUDGET_GIB:.1f} GiB, swap-in at most "
            f"{score.NEGLIGIBLE_SWAP_IN_FRACTION:.0%} of peak RSS, and available RAM above "
            f"peak RSS. A model with no Standard-100 run is <strong>not measured</strong>, "
            f"which is a different thing from indeterminate. A metric reported by "
            f"<strong>two protocols</strong> for one model is also withheld rather than "
            f"resolved by sort order (spec 6.1), so such a row reads <strong>not measured</strong> "
            f"and the audit lists the cross-group conflict; the clean-baseline section below "
            f"carries that protocol's own verdicts and is never merged into this table.</p>")
    return (note + '<div class="scroll"><table id="resource-table"><thead><tr>'
            f"{header}</tr></thead><tbody>{rows}</tbody></table></div>")


def reliability_table(scores: list[score.ModelScore],
                      records: list[EvidenceRecord] | None = None) -> str:
    """Return reliability grouped per source protocol, never blended (spec 12.5).

    The app-generation panel shows loop-stops as ``N of M`` counts and the fraction as a
    plain number: with five runs a rate moves in 20-point steps, so a percentage would claim
    precision the sample does not carry. The Standard-100 panel shows format compliance
    against all 100 tasks plus the per-``failure_type`` counts. Every model has a row in both
    panels, so a model with no reliability data is shown explicitly rather than omitted.
    ``records`` is optional: without it the app HTML rate and the failure counts are ``—``.
    """
    app_html = _records_by_metric(records, "app_html_complete_rate")
    compliance = _records_by_metric(records, "format_compliance")
    ordered = sorted(scores, key=lambda item: item.model_key)
    app_rows = "".join(_reliability_app_row(item, app_html.get(item.model_key))
                       for item in ordered)
    standard_rows = "".join(
        _reliability_standard_row(item, compliance.get(item.model_key))
        for item in ordered)
    count_header = "".join(
        f"<th scope=\"col\">{_esc(title)}</th>"
        for title in ("Model", "Loop-stops (count of runs)", "Loop-stop fraction",
                      "App HTML complete"))
    compliance_header = "".join(
        f"<th scope=\"col\">{_esc(title)}</th>"
        for title in ("Model", "Format compliance (of 100 tasks)", "Truncation (inferred)",
                      "Failure categories"))
    parts = []
    if records is None:
        parts.append('<p class="note"><strong>The evidence records were not supplied to the '
                     "renderer</strong>, so the App HTML complete and Failure categories "
                     "columns show an em dash for every model. That em dash means \"not "
                     "supplied here\", not \"not measured\": it is distinguished from a "
                     "missing run so the two cannot be read as the same thing.</p>")
    parts.extend((
        f'<h3 class="proto">{_esc(APP_PROTOCOL)} panel — {APP_RUNS_PER_MODEL} runs per '
        f"model</h3>",
        '<p class="note">Loop-stops are shown as counts. With five runs a rate moves in '
        "<strong>20-point steps</strong>, so the fraction column is a plain number, never a "
        "confident percentage. Rows with no recorded run show an em dash.</p>",
        '<div class="scroll"><table id="reliability-app-table"><thead><tr>'
        f"{count_header}</tr></thead><tbody>{app_rows}</tbody></table></div>",
        f'<h3 class="proto">{_esc(STANDARD_PROTOCOL)} panel — 100 tasks per model</h3>',
        '<p class="note">Format compliance is the fraction of all 100 tasks that produced a '
        "parseable answer, bounded above by 0.70 because the 30 EvalPlus tasks are scored by "
        "executing their tests. <strong>Truncation is inferred, not measured</strong> "
        "(spec 12.5): a task counts when its <code>completion_tokens</code> equal its "
        "category's output cap or its elapsed time reaches the per-task timeout, both read "
        "from the run's own settings. Failure categories are the per-<code>failure_type</code> "
        "counts recorded in the run.</p>",
        '<div class="scroll"><table id="reliability-standard-table"><thead><tr>'
        f"{compliance_header}</tr></thead><tbody>{standard_rows}</tbody></table></div>",
    ))
    return "\n".join(parts)


def provenance_table(records: list[EvidenceRecord] | None) -> str:
    """Return one row per ``EvidenceRecord``: the page's own proof for criterion 4.

    Each row carries model, axis, metric, value, n, protocol, source path and source date, so
    every score on the page resolves to the artifact and date it came from. Rows are sorted
    deterministically so the file stays byte-identical across runs.
    """
    if not records:
        return ('<p class="note">No evidence records were supplied, so no score can be '
                "traced to a source artifact here. Every score resolves to a source path and "
                "date when the evidence store is passed to the renderer.</p>")
    ordered = sorted(records, key=lambda record: (record.model_key, record.axis,
                                                  record.metric, record.source_path,
                                                  record.source_mtime))
    header = "".join(
        f"<th scope=\"col\">{_esc(title)}</th>"
        for title in ("Model", "Axis", "Metric", "Value", "n", "Protocol", "Source path",
                      "Source date"))
    rows = "".join(_provenance_row(record) for record in ordered)
    return (f'<p class="note">One row per evidence record. Selection is by '
            f"<strong>metric name</strong>, never by position: a resource axis carries "
            f"<code>peak_rss_gib</code>, <code>peak_swap_used_gib</code> and "
            f"<code>elapsed_seconds</code>, and the elapsed figure is never read as RAM "
            f"(R18).</p>"
            + _source_artifact_list(ordered)
            + f'<details class="prov" open><summary>Show all {len(ordered)} evidence records '
            f"(expandable; the page carries them unconditionally so a printed or archived "
            f"capture keeps them)</summary>"
            f'<div class="scroll"><table id="provenance-table"><thead><tr>{header}</tr>'
            f"</thead><tbody>{rows}</tbody></table></div></details>")


def _source_artifact_list(records: list[EvidenceRecord]) -> str:
    """Return the distinct (source path, source date) pairs as a compact visible list.

    The table below is wide and wraps badly in a printed or archived capture; this list is
    narrow enough to survive one, so the path-and-date proof for criterion 4 is readable
    even before the table.
    """
    counts: dict[tuple[str, str], int] = {}
    for record in records:
        key = (record.source_path, record.source_mtime)
        counts[key] = counts.get(key, 0) + 1
    items = "".join(
        f'<li><code>{_esc(path)}</code> — <time datetime="{_esc(date)}">{_esc(date)}</time> '
        f'<span class="n">{n} record{"s" if n != 1 else ""}</span></li>'
        for (path, date), n in sorted(counts.items()))
    pairs = "pair" if len(counts) == 1 else "pairs"
    return (f'<p class="note">Source path and date for each artifact this page is built from '
            f"({len(counts)} distinct path-and-date {pairs}, "
            f"{len(records)} records):</p>"
            f'<ul class="sources">{items}</ul>')


def historical_section(groups: list[HistoricalGroup] | None) -> str:
    """Return spec 13's label-only groups and spec 12.3's separate coding protocol.

    Each group is its own labelled table with its own protocol and the stated reason it is
    not comparable with Standard-100. Nothing here is merged, re-scored or fed into a
    composite: the groups exist so the two historical score systems and the 164-item coding
    runs are visible rather than silently absent from a dashboard whose stated purpose is to
    reconcile the disagreeing score systems.
    """
    if not groups:
        return ('<p class="note">No historical or separate-protocol artifacts were supplied '
                "to the renderer. v1.1, Phase 9 and the EvalPlus-164 runs are shown here as "
                "separate labelled groups when their artifacts are present; this note means "
                '"not supplied here", not "not measured".</p>')
    parts = ['<p class="note">Label-only (spec 13): each system below is a separate, unmerged '
             "group with its own protocol label and the reason it disagrees with "
             "Standard-100. Nothing here is re-scored and no composite is formed across "
             "groups.</p>"]
    for index, group in enumerate(groups, start=1):
        header = "".join(
            f'<th scope="col">{_esc(title)}</th>' for title in ("Model", "Score"))
        rows = "".join(
            f'<tr><td data-col="model">{_esc(label)}</td>'
            f'<td data-col="score">{value:.2f}</td></tr>'
            for label, value in group.entries)
        parts.append(f'<h3 class="proto">{_esc(group.label)}</h3>')
        parts.append(f'<p class="note">Protocol: {_esc(group.protocol)}. '
                     f"{_esc(group.disagreement)}</p>")
        parts.append(f'<div class="scroll"><table id="historical-table-{index}">'
                     f'<caption>{_esc(group.label)}</caption>'
                     f"<thead><tr>{header}</tr></thead><tbody>{rows}</tbody></table></div>")
    return "\n".join(parts)


def clean_baseline_section(clean: CleanBaseline | None,
                           scores: list[score.ModelScore],
                           repeats: tuple[CleanBaseline, ...] = ()) -> str:
    """Return the second protocol's section, rendered beside Standard-100 and never merged.

    The clean baseline exists because the Standard-100 run was contended and recorded no
    swap-in, so it could not support a fit verdict (R48). Everything here comes from the
    artifacts or from the same rule the scorer uses - :func:`dashboard.score._fit_verdict` -
    so the two protocol views can never disagree about the criterion. Nothing in this section
    is combined with a Standard-100 number: they are separate protocols with separate
    ``comparable_group``s, and the audit names every metric both of them report.

    ``repeats`` are further runs of the same protocol. A verdict that two runs of the same
    committed tool disagree about is presented as **both** runs with both figures, because a
    quantity that moved is a measurement of uncertainty, not something to be summarised in
    prose as a possibility.
    """
    if clean is None:
        return ('<p class="note">The clean-baseline artifact was not supplied to the renderer, '
                "so the second measurement protocol is not shown here. This means \"not "
                'supplied here\", not "not measured": the section appears whenever '
                "<code>results/clean-baseline-20261015</code> is readable.</p>")
    installed = sum(1 for item in scores if item.installed)
    measured = len(clean.models)
    runs = clean.measurement_count()
    threads = ", ".join(f"-t {item}" for item in clean.threads) or MISSING
    parts = [
        '<p class="note"><strong>A second, independent measurement protocol.</strong> Its '
        f"records carry <code>comparable_group</code> <code>{_esc(clean.comparable_group)}"
        f"</code> and <code>protocol</code> <code>{_esc(clean.protocol)}</code>, both distinct "
        "from <code>standard-100-v1</code>, and they are <strong>never merged</strong> with "
        "Standard-100: no blended index, no combined score and no shared ranking. Where both "
        "protocols report the same metric for the same model, <code>score</code> refuses to "
        "select either (spec 6.1) and the audit reports the conflict, so the Standard-100 "
        "tables above show that metric as missing rather than letting one protocol win by sort "
        f"order. This is a <strong>partial</strong> run \u2014 {measured} of {installed} "
        "installed models \u2014 not a re-measurement of the suite.</p>",
        f'<h3 class="proto">Protocol {_esc(clean.protocol_version)} \u2014 {measured} models '
        f"\u00d7 {len(clean.threads)} thread counts ({runs} runs)</h3>",
        f'<p class="note">Measured <time datetime="{_esc(clean.measured_at)}">'
        f"{_esc(clean.measured_at)}</time> with <code>llama-bench</code> build "
        f"<code>{_esc(clean.build or MISSING)}</code>. Settings: "
        f"<code>{_esc(_clean_settings(clean))}</code>, threads {_esc(threads)}; the frozen "
        f"profile is <code>-t {clean.frozen_threads}</code>. Source artifact "
        f"<code>{_esc(clean.source_path)}</code>.</p>",
        _clean_repeats_note(clean, repeats),
        _clean_measurements_table(clean),
        _clean_provenance(clean),
        "<h3>Fit verdicts \u2014 the first this project can actually support</h3>",
        '<p class="note">A verdict is asserted only when a run records swap-<em>in</em> and '
        "run-time available RAM, and the criterion is the one the scorer applies, read from "
        "the same function so the two protocols cannot drift apart:</p>",
        "<pre>fits  iff  peak RSS &lt; " + f"{score.RAM_BUDGET_GIB:.1f} GiB"
        f"\n      and  swap-in &le; {score.NEGLIGIBLE_SWAP_IN_FRACTION:.0%} of peak RSS"
        "\n      and  available RAM at run time &gt; peak RSS</pre>",
        _clean_fit_table(clean, repeats),
        _clean_repeat_table(clean, repeats),
        _clean_disagreement_note(clean, repeats),
        f"<h3>The most actionable finding: <code>-t {comparison_threads(clean)[0]}</code> "
        f"beats <code>-t {comparison_threads(clean)[1]}</code></h3>",
        _clean_threads_table(clean),
        _clean_threads_finding(clean),
        "<h3>Why this run is the clean one, and the old one was not</h3>",
        _clean_contention_note(clean),
        "<h3>Swap-out without swap-in: the discrimination the corrected rule makes</h3>",
        _clean_swap_discrimination(clean),
    ]
    return "\n".join(parts)


def _clean_repeats_note(clean: CleanBaseline, repeats: tuple[CleanBaseline, ...]) -> str:
    """Return the run inventory: the primary artifact plus every repeat and its timestamp."""
    if not repeats:
        return ('<p class="note">This protocol has been run once. A second run would be written '
                f"beside it as <code>{_esc(clean.protocol_version)}/repeat-&lt;date&gt;/</code> "
                "and rendered here as well.</p>")
    items = "".join(
        f'<li><code>{_esc(repeat.label)}</code> \u2014 measured <time datetime="'
        f'{_esc(repeat.measured_at)}">{_esc(repeat.measured_at)}</time>, '
        f"{repeat.measurement_count()} runs, source <code>{_esc(repeat.source_path)}</code></li>"
        for repeat in repeats)
    return (f'<p class="note"><strong>{len(repeats)} repeat run'
            f'{"" if len(repeats) == 1 else "s"} of the same committed runner</strong> exists '
            "beside the primary artifact; each is the same schema, the same protocol and the "
            "same recorded settings, and each is rendered here rather than averaged into the "
            "primary record:</p>"
            f'<ul class="sources">{items}</ul>')


def _clean_settings(clean: CleanBaseline) -> str:
    flags = {"ngl": "-ngl", "p": "-p", "n": "-n", "repetitions": "-r", "delay": "--delay"}
    return " ".join(f"{flags.get(name, name)} {value}" for name, value in clean.settings)


def _clean_measurements_table(clean: CleanBaseline) -> str:
    """Return one row per ``(model, threads)`` run: memory, pressure and both rates."""
    header = "".join(
        f'<th scope="col">{_esc(title)}</th>'
        for title in ("Model", "Threads", "Peak RSS GiB", "Swap-out GiB", "Swap-in GiB",
                      "Swap-in % of peak RSS", "Available RAM min GiB", "Prefill tok/s",
                      "Decode tok/s", "Fits (this run)"))
    rows = "".join(_clean_measurement_row(model, run)
                   for model in clean.models for run in model.measurements)
    note = ('<p class="note">One row per measured run. Memory figures are GiB; the swap-in '
            'percentage is the corrected criterion\'s second limb, shown against the '
            f'<strong>{score.NEGLIGIBLE_SWAP_IN_FRACTION:.0%} of peak RSS</strong> '
            'threshold. <em>Available RAM min</em> is the lowest <code>MemAvailable</code> '
            'seen <strong>during</strong> the run and falls as the benchmark itself holds '
            'memory; it is not the pre-run reading the contention floor is checked against. A '
            f'missing value renders as {MISSING} and is never zero.</p>')
    return (note + '<div class="scroll"><table id="clean-baseline-table">'
                   f"<thead><tr>{header}</tr></thead><tbody>{rows}</tbody></table></div>")


def _clean_measurement_row(model, run: CleanBaselineMeasurement) -> str:
    _, verdict, reason = score._fit_verdict(run.peak_rss_gib, run.swap_in_gib,
                                            run.available_ram_gib)
    share = run.swap_in_share()
    cells = [
        _td("model", _esc(model.model_key)),
        _td("threads", f"-t {run.threads}" if run.threads >= 0 else MISSING, run.threads),
        _td("rss", _clean_gib(run.peak_rss_gib), run.peak_rss_gib),
        _td("swap-out", _clean_gib(run.swap_out_gib), run.swap_out_gib),
        _td("swap-in", _clean_gib(run.swap_in_gib), run.swap_in_gib),
        _td("share", MISSING if share is None else f"{share * 100:.2f}%", share),
        _td("available", _clean_gib(run.available_ram_gib), run.available_ram_gib),
        _td("prefill", _clean_rate(run.prefill_tokens_per_second),
            run.prefill_tokens_per_second),
        _td("decode", _clean_rate(run.decode_tokens_per_second), run.decode_tokens_per_second),
        _td("fits", _clean_verdict_cell(verdict, reason), _clean_verdict_sort(verdict)),
    ]
    attribute = ' class="nofit-row"' if verdict == score.FIT_VERDICT_DOES_NOT_FIT else ""
    return (f'<tr data-model="{_esc(model.model_key)}" data-threads="{run.threads}"'
            f"{attribute}>" + "".join(cells) + "</tr>")


def _clean_verdict_sort(verdict: str) -> str:
    order = {score.FIT_VERDICT_FITS: "0", score.FIT_VERDICT_DOES_NOT_FIT: "1"}
    return order.get(verdict, "2")


def _clean_verdict_cell(verdict: str, reason: str) -> str:
    if verdict == score.FIT_VERDICT_FITS:
        return f'<span class="fit yes">{FITS_YES}</span>'
    if verdict == score.FIT_VERDICT_DOES_NOT_FIT:
        detail = f' <span class="n">{_esc(reason)}</span>' if reason else ""
        return f'<span class="fit no">{FITS_NO}</span>{detail}'
    if verdict == score.FIT_VERDICT_INDETERMINATE:
        return f'{MISSING} <span class="fit indet">indeterminate</span>'
    return f'{MISSING} <span class="n">not measured</span>'


def _clean_gib(value: float | None) -> str:
    return MISSING if value is None else f"{value:.3f}"


def _clean_rate(value: float | None) -> str:
    return MISSING if value is None else f"{value:.2f}"


def _clean_provenance(clean: CleanBaseline) -> str:
    """Return the artifact's own provenance: file name, size and SHA-256 per model."""
    items = "".join(
        f"<li><code>{_esc(model.model_file)}</code> \u2014 "
        f"{MISSING if model.size_gib is None else f'{model.size_gib:.4f} GiB'}, sha256 "
        f"<code>{_esc(model.sha256 or MISSING)}</code></li>"
        for model in clean.models)
    entries = "".join(f"<li><code>{_esc(name)}</code> = {_esc(value)}</li>"
                      for name, value in clean.settings)
    return ('<p class="note">Provenance recorded per model (name, size, SHA-256) and the '
            "settings as recorded:</p>"
            f'<ul class="sources">{items}</ul>'
            f'<ul class="sources">{entries}</ul>')


def _clean_fit_table(clean: CleanBaseline, repeats: tuple[CleanBaseline, ...] = ()) -> str:
    """Return the per-model verdict at the frozen profile, with the contrast to Standard-100.

    When repeats exist, each model's cell also carries every repeat's own verdict and share, so
    the reader sees that the verdict is not settled rather than reading a caveat that hedges it.
    """
    header = "".join(
        f'<th scope="col">{_esc(title)}</th>'
        for title in ("Model", f"Fit verdict (frozen -t {clean.frozen_threads})", "Reason",
                      "Why it differs from the Standard-100 rows"))
    rows = []
    for model in clean.models:
        run = model.frozen(clean.frozen_threads)
        if run is None:
            rows.append(f'<tr data-model="{_esc(model.model_key)}">'
                        f'<td data-col="model">{_esc(model.model_key)}</td>'
                        f'<td data-col="fit">{MISSING} <span class="n">no run recorded at '
                        f'-t {clean.frozen_threads}</span></td>'
                        f'<td data-col="reason">{MISSING}</td>'
                        f'<td data-col="contrast">{MISSING}</td></tr>')
            continue
        _, verdict, reason = score._fit_verdict(run.peak_rss_gib, run.swap_in_gib,
                                                run.available_ram_gib)
        others = _repeat_verdicts(model.model_key, clean, repeats)
        cell = _clean_verdict_cell(verdict, reason)
        for label, other_verdict, other_run in others:
            cell += (f'<br><span class="n">+ {_esc(label)}: '
                     f"{_esc(other_verdict)} at swap-in "
                     f"{_clean_share(other_run)} of peak RSS</span>")
        agrees = "yes" if all(item[1] == verdict for item in others) else "no"
        rows.append(
            f'<tr data-model="{_esc(model.model_key)}" data-verdict="{_esc(verdict)}"'
            f' data-repeats-agree="{agrees}">'
            f'<td data-col="model">{_esc(model.model_key)}</td>'
            f'<td data-col="fit">{cell}</td>'
            f'<td data-col="reason">{_esc(reason)}</td>'
            f'<td data-col="contrast">{_esc(_clean_contrast(run))}</td></tr>')
    note = ('<p class="note">The verdict is taken at the frozen profile, <code>-t '
            f"{clean.frozen_threads}</code>, selected by the thread count the artifact records "
            "and never by row position. The per-run column in the table above shows each "
            "thread count's own verdict, which can differ: a run that pages real working-set "
            "pages back in is judged on that, at that thread count. This verdict is the "
            f"<strong>{_esc(clean.label)}</strong> run's; any other run of the same protocol is "
            "shown beneath it rather than averaged into it.</p>")
    return (note + '<div class="scroll"><table id="clean-fit-table">'
                   f"<thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>")


def _clean_share(run: CleanBaselineMeasurement | None) -> str:
    if run is None:
        return MISSING
    share = run.swap_in_share()
    return MISSING if share is None else f"{share * 100:.2f}%"


def _repeat_verdicts(model_key: str, clean: CleanBaseline,
                     repeats: tuple[CleanBaseline, ...]
                     ) -> list[tuple[str, str, CleanBaselineMeasurement | None]]:
    """Return ``(label, verdict, run)`` for every repeat that measured ``model_key``."""
    found = []
    for repeat in repeats:
        model = next((item for item in repeat.models if item.model_key == model_key), None)
        if model is None:
            continue
        run = model.frozen(repeat.frozen_threads)
        if run is None:
            continue
        _, verdict, _ = score._fit_verdict(run.peak_rss_gib, run.swap_in_gib,
                                           run.available_ram_gib)
        found.append((repeat.label, verdict, run))
    return found


def _clean_repeat_table(clean: CleanBaseline, repeats: tuple[CleanBaseline, ...]) -> str:
    """Return one row per run of the frozen profile, so a disagreement is data, not prose."""
    if not repeats:
        return ""
    header = "".join(
        f'<th scope="col">{_esc(title)}</th>'
        for title in ("Run", "Model", "Peak RSS GiB", "Swap-in GiB", "Swap-in % of peak RSS",
                      f"Fit verdict (frozen -t {clean.frozen_threads})"))
    rows = []
    for artifact in (clean,) + repeats:
        for model in artifact.models:
            run = model.frozen(artifact.frozen_threads)
            if run is None:
                continue
            _, verdict, _ = score._fit_verdict(run.peak_rss_gib, run.swap_in_gib,
                                               run.available_ram_gib)
            rows.append(
                f'<tr data-run="{_esc(artifact.label)}" data-model="{_esc(model.model_key)}"'
                f' data-verdict="{_esc(verdict)}">'
                f'<td data-col="run">{_esc(artifact.label)}</td>'
                f'<td data-col="model">{_esc(model.model_key)}</td>'
                f'<td data-col="rss">{_clean_gib(run.peak_rss_gib)}</td>'
                f'<td data-col="swap-in">{_clean_gib(run.swap_in_gib)}</td>'
                f'<td data-col="share">{_clean_share(run)}</td>'
                f'<td data-col="fit">{_clean_verdict_cell(verdict, "")}</td></tr>')
    note = ('<p class="note">Every run of the frozen profile, primary and repeats, with the '
            "figure each verdict turned on. Nothing here is averaged: two runs of the same "
            "committed tool that disagree are two measurements, and the page shows both.</p>")
    return (note + '<div class="scroll"><table id="clean-repeat-table">'
                   f"<thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>")


def _disagreeing_models(clean: CleanBaseline, repeats: tuple[CleanBaseline, ...]
                        ) -> list[tuple[str, str, CleanBaselineMeasurement,
                                       list[tuple[str, str, CleanBaselineMeasurement | None]]]]:
    """Return the models whose frozen-profile verdict is not the same across every run."""
    found = []
    for model in clean.models:
        run = model.frozen(clean.frozen_threads)
        if run is None:
            continue
        _, verdict, _ = score._fit_verdict(run.peak_rss_gib, run.swap_in_gib,
                                          run.available_ram_gib)
        others = _repeat_verdicts(model.model_key, clean, repeats)
        if any(other_verdict != verdict for _, other_verdict, _ in others):
            found.append((model.model_key, verdict, run, others))
    return found


def _clean_disagreement_note(clean: CleanBaseline, repeats: tuple[CleanBaseline, ...]) -> str:
    """State verdict disagreements between runs as data, and only speculate when there is none.

    With a repeat in hand, "a repeat could plausibly land on the other side" would understate
    evidence the project already holds, so the observed figures are named instead.
    """
    parts = []
    for model_key, verdict, run, others in _disagreeing_models(clean, repeats):
        listed = "; ".join(f'<strong>{_esc(label)}</strong> recorded '
                           f"{_clean_gib(other_run.swap_in_gib if other_run else None)} GiB "
                           f"swap-in = {_clean_share(other_run)} of peak RSS \u21d2 "
                           f"<strong>{_esc(other_verdict)}</strong>"
                           for label, other_verdict, other_run in others)
        parts.append(
            "<p><strong>Two runs of the same committed runner disagree, so this verdict is "
            f"not settled.</strong> <strong>{_esc(model_key)}</strong> at <code>-t "
            f"{clean.frozen_threads}</code>: <code>{_esc(clean.label)}</code> recorded "
            f"{_clean_gib(run.swap_in_gib)} GiB swap-in = {_clean_share(run)} of "
            f"{_clean_gib(run.peak_rss_gib)} GiB peak RSS \u21d2 <strong>{_esc(verdict)}"
            f"</strong>; {listed}. Both runs are in this repository. Neither is presented as "
            "the answer, and the figures behind both are in the table above.</p>")
    if parts:
        return "\n".join(parts)
    marginal = _marginal_rows(clean)
    if not marginal:
        return ""
    listed = "; ".join(f"<strong>{_esc(key)}</strong> at <code>-t {run.threads}</code> "
                       f"(swap-in {_clean_share(run)} of peak RSS)"
                       for key, run in marginal)
    return ("<p><strong>Marginal:</strong> "
            f"{listed}. Swap-in on a single run is a small quantity, and this is within one "
            f"percentage point of the {score.NEGLIGIBLE_SWAP_IN_FRACTION:.0%} limb, and this "
            "protocol has not been repeated, so the verdict above is what this artifact "
            "recorded rather than a claim that the model is stably over the line.</p>")


def _marginal_rows(clean: CleanBaseline) -> list[tuple[str, CleanBaselineMeasurement]]:
    """Return the runs whose swap-in share sits within a point of the 2% limb.

    A verdict decided by a share that close to the threshold is the one a repeat could
    plausibly reverse, so it is named rather than presented as a firm result.
    """
    found = []
    for model in clean.models:
        for run in model.measurements:
            share = run.swap_in_share()
            if share is None or share <= 0:
                continue
            if abs(share - score.NEGLIGIBLE_SWAP_IN_FRACTION) < 0.01:
                found.append((model.model_key, run))
    return found


def _clean_contrast(run: CleanBaselineMeasurement) -> str:
    """Return why Standard-100 cannot state a verdict this protocol can."""
    detail = ("this protocol recorded swap-in "
              f"{MISSING if run.swap_in_gib is None else f'{run.swap_in_gib:.3f}'} GiB and "
              f"run-time available RAM "
              f"{MISSING if run.available_ram_gib is None else f'{run.available_ram_gib:.3f}'}"
              " GiB, the two inputs the criterion needs")
    return ("the Standard-100 artifacts record only peak swap used, never swap-in or "
            f"run-time available RAM, so that protocol cannot state a verdict for this model "
            f"at all; {detail}. Its Standard-100 peak RSS is additionally withheld above, "
            "because both protocols report it and spec 6.1 refuses to choose between two "
            "comparable groups - the audit lists that conflict.")


def comparison_threads(clean: CleanBaseline) -> tuple[int | None, int | None]:
    """Return the two thread counts the comparison table presents, in artifact order.

    The columns are the artifact's own recorded thread counts, never the literal numbers 4
    and 8 and never "the first two rows": a run taken with ``--threads 2 4 8`` must not have
    its ``-t 2`` figure printed under a ``-t 4`` header, which is what asserting a measurement
    at a thread count it was never taken at would be.
    """
    if len(clean.threads) < 2:
        return (clean.threads[0] if clean.threads else None, None)
    return clean.threads[0], clean.threads[1]


def _clean_threads_table(clean: CleanBaseline) -> str:
    """Return the frozen profile against the alternate thread count, per model."""
    first, second = comparison_threads(clean)
    if first is None or second is None:
        return ('<p class="note">This artifact records fewer than two thread counts, so there '
                "is no thread comparison to show.</p>")
    header = "".join(
        f'<th scope="col">{_esc(title)}</th>'
        for title in ("Model", f"Decode -t {first} tok/s", f"Decode -t {second} tok/s",
                      f"-t {first} advantage (decode)", f"Prefill -t {first} tok/s",
                      f"Prefill -t {second} tok/s", f"-t {first} advantage (prefill)"))
    rows = []
    for model in clean.models:
        left = model.frozen(first)
        right = model.frozen(second)
        rows.append(
            f'<tr data-model="{_esc(model.model_key)}">'
            f'<td data-col="model">{_esc(model.model_key)}</td>'
            f'<td data-col="decode4">{_clean_rate(None if left is None else left.decode_tokens_per_second)}</td>'
            f'<td data-col="decode8">{_clean_rate(None if right is None else right.decode_tokens_per_second)}</td>'
            f'<td data-col="decode-advantage">{_advantage(None if left is None else left.decode_tokens_per_second, None if right is None else right.decode_tokens_per_second)}</td>'
            f'<td data-col="prefill4">{_clean_rate(None if left is None else left.prefill_tokens_per_second)}</td>'
            f'<td data-col="prefill8">{_clean_rate(None if right is None else right.prefill_tokens_per_second)}</td>'
            f'<td data-col="prefill-advantage">{_advantage(None if left is None else left.prefill_tokens_per_second, None if right is None else right.prefill_tokens_per_second)}</td>'
            f"</tr>")
    note = ('<p class="note">Both columns are the same model, the same binary, the same '
            "settings and the same repetition count; only the thread count differs, and each "
            "column is selected by the thread count its own run records. The advantage column "
            f"is <code>-t {first}</code> divided by <code>-t {second}</code>, so a positive "
            "figure means the frozen profile is <em>faster</em>.</p>")
    return (note + '<div class="scroll"><table id="clean-threads-table">'
                   f"<thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>")


def _advantage(four: float | None, eight: float | None) -> str:
    if four is None or eight is None or eight <= 0:
        return MISSING
    return f"{100 * (four / eight - 1):+.1f}%"


def _clean_threads_finding(clean: CleanBaseline) -> str:
    """State the thread-count finding, derived from the artifact rather than asserted."""
    first, second = comparison_threads(clean)
    if first is None or second is None:
        return ('<p class="note">No model in this artifact carries two thread counts, so no '
                "comparison can be stated here.</p>")
    decode, prefill = [], []
    for model in clean.models:
        left, right = model.frozen(first), model.frozen(second)
        if left is None or right is None:
            continue
        if (left.decode_tokens_per_second is not None
                and right.decode_tokens_per_second is not None
                and right.decode_tokens_per_second > 0):
            decode.append(100 * (left.decode_tokens_per_second
                                 / right.decode_tokens_per_second - 1))
        if (left.prefill_tokens_per_second is not None
                and right.prefill_tokens_per_second is not None
                and right.prefill_tokens_per_second > 0):
            prefill.append(100 * (left.prefill_tokens_per_second
                                  / right.prefill_tokens_per_second - 1))
    if not decode:
        return ('<p class="note">No model in this artifact carries both thread counts with a '
                "decode rate, so no comparison can be stated here.</p>")
    wins = sum(1 for value in decode if value > 0)
    if wins == len(decode):
        verdict = (f'<strong><code>-t {first}</code> beats <code>-t {second}</code> on every '
                   "model in this run</strong>")
    else:
        verdict = (f'<strong><code>-t {first}</code> beats <code>-t {second}</code> on '
                   f"{wins} of {len(decode)} models in this run</strong>")
    return (f"<p>{verdict} \u2014 by "
            f"{min(decode):+.0f}% to {max(decode):+.0f}% on decode. This "
            "<strong>contradicts the published figures</strong> for the same CPU family, which "
            "report roughly +13% decode for eight threads over four. The likely cause is this "
            "machine's <strong>15 W TDP</strong>: eight threads share one power budget and drop "
            "clocks, so the extra parallelism costs more clock than it returns. The project's "
            "frozen <code>-t 4</code> profile is therefore confirmed by measurement rather than "
            "by convention \u2014 and that is a measurement on this machine, not a claim about "
            "the CPU family.</p>")


def _clean_contention_note(clean: CleanBaseline) -> str:
    floor = (MISSING if clean.contention_floor_gib is None
             else f"{clean.contention_floor_gib:.1f} GiB")
    return ('<p>The runner refuses to start unless <code>MemAvailable</code> is at least '
            f"<strong>{_esc(floor)}</strong>, so a contended machine produces no artifact at "
            "all rather than another contended run. The legacy Standard-100 benchmark had no "
            "such guard: <strong>Brave held about 5.1 GiB across 13 processes</strong>, leaving "
            "roughly 2.4 GiB available, and the decisive evidence is in this page's own table "
            "\u2014 MiniCPM5-1B, a 1 GiB model, recorded 1.6 GiB of swap. A model that small "
            "cannot spill unless something else is squeezing it, so those swap figures measure "
            "co-existing with a browser as much as they measure the model. That is why the "
            "Standard-100 fit column is shallow: it is not that the models failed, it is that "
            "the run could not tell kernel housekeeping from real pressure.</p>")


def _clean_swap_discrimination(clean: CleanBaseline) -> str:
    rows = [(model.model_key, run) for model in clean.models
            for run in model.measurements
            if run.swap_out_gib is not None and run.swap_in_gib is not None
            and run.swap_out_gib > 0 and run.swap_in_gib == 0]
    if not rows:
        return ('<p class="note">No run in this artifact pushed memory out and pulled nothing '
                "back, so there is no housekeeping case to show.</p>")
    listed = "; ".join(f"<strong>{_esc(key)}</strong> at <code>-t {run.threads}</code> pushed "
                       f"{run.swap_out_gib:.3f} GiB out and pulled 0 GiB back"
                       for key, run in rows)
    return ("<p>" + listed + ". On this machine swap is <strong>zram</strong>, which the "
            "kernel fills opportunistically with cold anonymous pages <em>because</em> "
            "compressed swap is cheap. Swap-<em>out</em> therefore tracks housekeeping; a model "
            "that had spilled real working-set pages would show swap-<em>in</em>, because those "
            "pages must come back to be used. K2-Horizon's 141 MiB out against 0 back is "
            "exactly that case, and it is the discrimination the corrected criterion exists to "
            "make \u2014 which is why swap-out alone can never support a verdict here.</p>")


def write_outputs(scores: list[score.ModelScore], groups: list[list[str]],
                  findings: list[audit.AuditFinding], output_dir: Path,
                  generated_at: str,
                  records: list[EvidenceRecord],
                  historical: list[HistoricalGroup] | None = None,
                  clean_baseline: CleanBaseline | None = None,
                  clean_repeats: tuple[CleanBaseline, ...] = ()
                  ) -> tuple[Path, Path, Path, Path]:
    """Write ``index.html``, ``scores.csv``, ``scores.json`` and ``audit.md``.

    ``records`` is required: the build path must not be able to emit an ``index.html``
    without the provenance table that acceptance criterion 4 depends on. Only
    :func:`render_html` keeps it optional, so unit tests can render cheaply. ``historical``
    and ``clean_baseline`` are optional for the same reason; the build path always supplies
    them.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    html_path = output_dir / "index.html"
    csv_path = output_dir / "scores.csv"
    json_path = output_dir / "scores.json"
    audit_path = output_dir / "audit.md"
    html_path.write_text(render_html(scores, groups, findings, generated_at, records,
                                     historical, clean_baseline, clean_repeats),
                         encoding="utf-8")
    ranks = score.competition_rank(scores)
    clusters = _clusters(groups)
    table = [_row(ranks, clusters, item) for item in _ordered(scores)]
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(CSV_FIELDS))
        writer.writeheader()
        for record in table:
            writer.writerow({field: _csv_value(record[field]) for field in CSV_FIELDS})
    json_path.write_text(json.dumps({"generated_at": generated_at,
                                     "model_count": len(scores),
                                     "models": table}, indent=2) + "\n", encoding="utf-8")
    audit_path.write_text(audit.render_audit_markdown(findings), encoding="utf-8")
    return html_path, csv_path, json_path, audit_path


def _axis_card(axis: str, title: str, pool: list[score.ModelScore], value_of,
               prefer_high: bool, tie_claim: bool) -> str:
    """Return one recommendation card.

    ``value_of`` returns ``(value, cell_html)``. ``tie_claim`` selects what "also
    indistinguishable" means: on the quality axes it is the winner's pairwise ``tied_with``
    (spec 12.7's tie claim), split into the models whose intervals on **this axis** overlap
    the winner's and those tied only on the index or another category; on the speed and size
    axes it is an exact equality on the axis value, because the index-level tie relation says
    nothing about those axes.
    """
    eligible = [(item, value_of(item)[0]) for item in pool]
    eligible = [(item, value) for item, value in eligible if value is not None]
    if not eligible:
        return _card(axis, title, '<p class="empty">No installed, usable model has a '
                                  "measurement for this axis.</p>")
    best = (max if prefer_high else min)(value for _, value in eligible)
    leaders = sorted((item for item, value in eligible if value == best), key=_tiebreak)
    winner = leaders[0]
    leader_names = ", ".join(f'<span class="tw winner">{_esc(item.model_key)}</span>'
                             for item in leaders)
    exact = " (exact tie on this axis)" if len(leaders) > 1 else ""
    body = [f'<p class="winner">{leader_names} — {value_of(winner)[1]}{exact}</p>']
    if not tie_claim:
        return _card(axis, title, "".join(body))
    leader_keys = {item.model_key for item in leaders}
    ties = [item for item in pool
            if item.model_key in winner.tied_with and item.model_key not in leader_keys]
    on_axis = [item for item in ties if _axis_tied(item, winner, axis)]
    on_axis_keys = {item.model_key for item in on_axis}
    off_axis = [item for item in ties if item.model_key not in on_axis_keys]
    if on_axis:
        body.append(f'<p class="ties">Statistically indistinguishable from the winner — '
                    f"the tie is an overlap of 95% intervals on this axis "
                    f"(spec 12.7): {_names(on_axis, winner)}.</p>")
    if off_axis:
        body.append(f'<p class="ties">Also indistinguishable from the winner, tied on the '
                    f"index or another category rather than this axis: "
                    f"{_names(off_axis, winner)}.</p>")
    tail = []
    if len(winner.tied_with) > 3:
        tail.append(TIEBREAK_NOTE)
    hidden = len(winner.tied_with) - len(ties) - len(leaders) + 1
    if hidden > 0:
        tail.append(f"Of the winner's {len(winner.tied_with)} pairwise ties, {hidden} are not "
                    f"eligible here (not installed or flagged unusable) and are shown in the "
                    f"quality table.")
    if tail:
        body.append(f'<p class="ties">{" ".join(tail)}</p>')
    return _card(axis, title, "".join(body))


def _names(items: list[score.ModelScore], winner: score.ModelScore) -> str:
    """Return the model keys as inline spans, in tiebreak order for large sets."""
    ordered = (sorted(items, key=_tiebreak) if len(winner.tied_with) > 3
               else sorted(items, key=lambda item: item.model_key))
    return ", ".join(f'<span class="tw">{_esc(item.model_key)}</span>' for item in ordered)


def _axis_tied(first: score.ModelScore, second: score.ModelScore, axis: str) -> bool:
    """Return True when the two models' intervals on ``axis`` overlap.

    ``axis`` is a quality axis key (``coder``/``reasoner``/``knowledge``); speed and size
    axes do not use the tie claim.
    """
    return any(stats.intervals_overlap(left, right)
               for left in _axis_intervals(first, axis)
               for right in _axis_intervals(second, axis))


def _axis_intervals(item: score.ModelScore, axis: str) -> list[tuple[float, float]]:
    names = KNOWLEDGE_CATEGORIES if axis == "knowledge" else (_CATEGORY_AXIS[axis],)
    return [item.categories[name].interval for name in names
            if item.categories.get(name) is not None
            and item.categories[name].interval is not None]


def _coder_value(item: score.ModelScore) -> tuple[float | None, str]:
    return (_cell_value(item, "evalplus"),
            "Coding (EvalPlus pass@1) " + _cell_html(item, "evalplus"))


def _reasoner_value(item: score.ModelScore) -> tuple[float | None, str]:
    return (_cell_value(item, "gsm8k"),
            "Math reasoning (GSM8K) " + _cell_html(item, "gsm8k"))


def _knowledge_value(item: score.ModelScore) -> tuple[float | None, str]:
    value, cell = _knowledge(item)
    return value, "Knowledge / MCQ (ARC-Challenge + HellaSwag) " + cell


def _speed_value(item: score.ModelScore) -> tuple[float | None, str]:
    if item.decode_tokens_per_second is None:
        return None, ""
    source = item.speed_source or UNKNOWN_SOURCE
    return (item.decode_tokens_per_second,
            f"Decode rate {item.decode_tokens_per_second:.2f} tokens/s "
            f"<span class=\"n\">source {_esc(source)}</span>")


def _size_value(item: score.ModelScore) -> tuple[float | None, str]:
    if item.size_gib is None:
        return None, ""
    return item.size_gib, f"Model size on disk {item.size_gib:.2f} GiB"


def _card(axis: str, title: str, body: str) -> str:
    return (f'<article class="card" data-axis="{axis}"><h3>{_esc(title)}</h3>{body}'
            f"</article>")


def _quality_row(item: score.ModelScore, rank: int | None,
                 clusters: dict[str, tuple[str, int]]) -> str:
    contributing = _contributing(item)
    classes = []
    if item.unusable:
        classes.append("unusable-row")
    if item.is_partial and item.quality_index is not None:
        classes.append("partial-row")
    attribute = f' class="{" ".join(classes)}"' if classes else ""
    cells = [
        _td("model", _model_cell(item)),
        _td("quant", _esc(_quant(item.model_label)), _quant(item.model_label)),
        _td("size", _number_cell(item.size_gib), item.size_gib),
        _td("index", _index_cell(item, contributing), item.quality_index),
        _td("evalplus", _cell_html(item, "evalplus"), _cell_value(item, "evalplus")),
        _td("gsm8k", _cell_html(item, "gsm8k"), _cell_value(item, "gsm8k")),
        _td("knowledge", _knowledge_html(item), _knowledge(item)[0]),
        _td("practical", _cell_html(item, "practical"), _cell_value(item, "practical")),
        _td("rank", _rank_cell(item, rank), rank),
        _td("group", _group_cell(clusters.get(item.model_key)), None),
        _td("ties", _ties_cell(item), len(item.tied_with)),
    ]
    return (f'<tr data-model="{_esc(item.model_key)}"{attribute}>' + "".join(cells) + "</tr>")


def _td(column: str, content: str, sort_value=None) -> str:
    attribute = "" if sort_value is None else f' data-sort="{_esc(_sort_text(sort_value))}"'
    return f'<td data-col="{column}"{attribute}>{content}</td>'


def _sort_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return f"{value}"
    return str(value)


def _model_cell(item: score.ModelScore) -> str:
    label = item.model_label or item.model_key
    parts = [f'<span class="label">{_esc(label)}</span>']
    if item.model_label and item.model_label != item.model_key:
        parts.append(f'<br><span class="n">{_esc(item.model_key)}</span>')
    if item.unusable:
        reason = f" — {_esc(item.unusable_reason)}" if item.unusable_reason else ""
        parts.append(f'<br><span class="badge unusable">unusable</span>'
                     f'<span class="n">{reason}</span>')
    if not item.installed:
        parts.append('<br><span class="badge notinstalled">not installed</span>')
    if item.quality_index is None:
        parts.append('<br><span class="n">not measured</span>')
    return "".join(parts)


def _number_cell(value: float | None) -> str:
    return MISSING if value is None else f"{value:.2f}"


def _cell_html(item: score.ModelScore, name: str) -> str:
    category = item.categories.get(name)
    if category is None or category.score is None:
        if category is not None and category.n is not None:
            marker = _low_power(category.n, category.notes)
            return f'{MISSING} <span class="n">n={category.n}</span>{marker}'
        return MISSING
    suffix = "" if category.n is None else f' <span class="n">n={category.n}</span>'
    return f"{category.score:.2f}{suffix}{_low_power(category.n, category.notes)}"


def _low_power(n: int | None, notes: str) -> str:
    """Return the low-power marker for a sample below ``score.LOW_POWER_N``, else "".

    ``score._category`` already computes the caveat into ``CategoryScore.notes``; rendering
    it here is what makes the methodology's claim that such cells are marked true. An n=25
    cell cannot resolve differences under about 18 percentage points, so it must never look
    like an ordinary measurement.
    """
    if n is None or n >= score.LOW_POWER_N:
        return ""
    title = _esc(notes or score.LOW_POWER_NOTE)
    return f' <span class="badge lowpower" title="{title}">low power</span>'


def _cell_value(item: score.ModelScore, name: str) -> float | None:
    category = item.categories.get(name)
    return None if category is None else category.score


def _knowledge(item: score.ModelScore) -> tuple[float | None, str]:
    """Return the Knowledge (MCQ) display value and cell.

    The column groups the two chance-corrected components of spec 5.3 (ARC-Challenge and
    HellaSwag). The index weighs them separately, so this display mean is not an index
    input; the cell's title keeps each component's own n visible.
    """
    present = [name for name in KNOWLEDGE_CATEGORIES
               if item.categories.get(name) is not None
               and item.categories[name].score is not None]
    if not present:
        return None, MISSING
    value = round(sum(item.categories[name].score for name in present) / len(present),
                  _PERCENT_PLACES)
    components = " + ".join(f"{_category_title(name)} n={item.categories[name].n}"
                            for name in present)
    n = sum(item.categories[name].n or 0 for name in present)
    low_power = min((item.categories[name].n for name in present
                     if item.categories[name].n is not None), default=None)
    marker = _low_power(low_power, score.LOW_POWER_NOTE)
    return value, (f'{value:.2f} <span class="n" title="{_esc(components)}">n={n}</span>'
                   f"{marker}")


def _knowledge_html(item: score.ModelScore) -> str:
    return _knowledge(item)[1]


def _category_title(name: str) -> str:
    return {"arc_challenge": "ARC-Challenge", "hellaswag": "HellaSwag"}.get(name, name)


def _contributing(item: score.ModelScore) -> int:
    return sum(1 for category in item.categories.values() if category.score is not None)


def _low_power_categories(item: score.ModelScore) -> list[str]:
    """Return the sorted category names whose sample is below ``score.LOW_POWER_N``."""
    return sorted(name for name, category in item.categories.items()
                  if category.score is not None
                  and category.n is not None and category.n < score.LOW_POWER_N)


def _index_cell(item: score.ModelScore, contributing: int) -> str:
    if item.quality_index is None:
        return MISSING
    total = len(score.INDEX_CATEGORIES)
    parts = [f"{item.quality_index:.2f}"]
    if item.quality_index_se is not None:
        parts.append(f'<span class="ci">\u00b1 {item.quality_index_se:.2f}</span>')
    parts.append(f'<span class="n">n={contributing} of {total} categories</span>')
    if item.is_partial:
        parts.append(f'<span class="badge partial">partial ({contributing} of '
                     f"{total} categories)</span>")
    return " ".join(parts)


def _rank_cell(item: score.ModelScore, rank: int | None) -> str:
    if rank is None:
        return MISSING
    if not item.tied_with:
        return f'<span class="r">{rank}</span>'
    title = _esc("pairwise tied with: " + ", ".join(item.tied_with))
    return (f'<span class="r">{rank}</span> '
            f'<span class="{TIED_MARKER_CLASS}" title="{title}">{TIED_MARKER}</span>')


def _group_cell(cluster: tuple[str, int] | None) -> str:
    if cluster is None or cluster[1] < 2:
        return MISSING
    return f'{cluster[0]} <span class="n">({cluster[1]} members)</span>'


def _ties_cell(item: score.ModelScore) -> str:
    if not item.tied_with:
        return MISSING
    names = ", ".join(_esc(key) for key in item.tied_with)
    return (f'<details class="ties"><summary>{len(item.tied_with)}</summary>'
            f'<span class="twlist">{names}</span></details>')


def _clusters(groups: list[list[str]]) -> dict[str, tuple[str, int]]:
    found: dict[str, tuple[str, int]] = {}
    for index, group in enumerate(groups):
        members = sorted(group)
        for key in members:
            found.setdefault(key, (f"{_CLUSTER_PREFIX}{index + 1}", len(members)))
    return found


def _ordered(scores: list[score.ModelScore]) -> list[score.ModelScore]:
    return sorted(scores, key=lambda item: (item.quality_index is None,
                                            -(item.quality_index or 0.0), item.model_key))


def _tiebreak(item: score.ModelScore) -> tuple[float, float, float, str]:
    """Return the documented deterministic tiebreak: reliability, then speed, then key.

    Reliability is the loop-stop rate (lower is better), then format compliance (higher is
    better). Speed is decode tokens/s (higher is better). Missing values sort last, and the
    model key is the final total-order tiebreak.
    """
    return (
        math.inf if item.loop_stop_rate is None else item.loop_stop_rate,
        -(item.format_compliance if item.format_compliance is not None else -1.0),
        -(item.decode_tokens_per_second if item.decode_tokens_per_second is not None else -1.0),
        item.model_key,
    )


def _quant(label: str) -> str:
    match = _QUANT.search(label or "")
    return match.group(1) if match else MISSING


def _row(ranks: dict[str, int], clusters: dict[str, tuple[str, int]],
         item: score.ModelScore) -> dict[str, object]:
    cluster = clusters.get(item.model_key) or (None, 0)
    knowledge, _ = _knowledge(item)
    return {
        "model_key": item.model_key,
        "model_label": item.model_label or "",
        "quant": _quant(item.model_label),
        "installed": item.installed,
        "size_gib": item.size_gib,
        "quality_index": item.quality_index,
        "quality_index_half_width_95": item.quality_index_se,
        "contributing_categories": _contributing(item),
        "is_partial": item.is_partial,
        "low_power": bool(_low_power_categories(item)),
        "low_power_categories": "|".join(_low_power_categories(item)),
        "coding": _cell_value(item, "evalplus"),
        "coding_n": _category_n(item, "evalplus"),
        "math": _cell_value(item, "gsm8k"),
        "math_n": _category_n(item, "gsm8k"),
        "knowledge_mcq": knowledge,
        "knowledge_mcq_n": _knowledge_n(item),
        "practical": _cell_value(item, "practical"),
        "practical_n": _category_n(item, "practical"),
        "display_rank": ranks.get(item.model_key),
        "tie_group": cluster[0] if cluster[1] > 1 else None,
        "tie_group_size": cluster[1] or None,
        "tied_with_count": len(item.tied_with),
        "tied_with": "|".join(item.tied_with),
        "decode_tokens_per_second": item.decode_tokens_per_second,
        "speed_source": item.speed_source,
        "peak_rss_gib": item.peak_rss_gib,
        "peak_swap_used_gib": item.peak_swap_used_gib,
        "headroom_gib": item.headroom_gib,
        "fits": item.fits,
        "fit_verdict": item.fit_verdict,
        "fit_reason": item.fit_reason,
        "loop_stop_rate": item.loop_stop_rate,
        "format_compliance": item.format_compliance,
        "truncation_rate": item.truncation_rate,
        "unusable": item.unusable,
        "unusable_reason": item.unusable_reason,
    }


def _category_n(item: score.ModelScore, name: str) -> int | None:
    category = item.categories.get(name)
    return None if category is None else category.n


def _knowledge_n(item: score.ModelScore) -> int | None:
    ns = [item.categories[name].n for name in KNOWLEDGE_CATEGORIES
          if item.categories.get(name) is not None
          and item.categories[name].score is not None]
    values = [n for n in ns if n is not None]
    return sum(values) if values else None


def _csv_value(value: object) -> object:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    return value


def _audit_section(findings: list[audit.AuditFinding]) -> str:
    """Render defects in their own table and ``candidate_cleared`` rows separately (R40)."""
    defects = sorted((finding for finding in findings
                      if finding.kind != audit.CANDIDATE_CLEARED), key=_finding_order)
    cleared = sorted((finding for finding in findings
                      if finding.kind == audit.CANDIDATE_CLEARED), key=_finding_order)
    parts = ['<p class="note">The auditor reports; it never discards. Findings annotate '
             "rows that stay visible in every table.</p>"]
    if defects:
        rows = "".join(
            f'<tr><td data-col="severity">{_esc(finding.severity)}</td>'
            f'<td data-col="model">{_esc(finding.model_key)}</td>'
            f'<td data-col="kind">{_esc(finding.kind)}</td>'
            f'<td data-col="detail">{_esc(finding.detail)}</td></tr>'
            for finding in defects)
        parts.append('<div class="scroll"><table id="audit-table"><thead><tr>'
                     '<th scope="col">Severity</th><th scope="col">Model</th>'
                     '<th scope="col">Kind</th><th scope="col">Detail</th>'
                     f"</tr></thead><tbody>{rows}</tbody></table></div>")
    else:
        parts.append(f"<p>{_esc(audit.NO_FINDINGS)}</p>")
    if cleared:
        parts.append("<h3>Examined and cleared</h3>")
        parts.append('<p class="note">Spec 6.4 candidates that were examined and produced '
                     "no defect finding. Silence would be indistinguishable from never "
                     "looking.</p>")
        parts.append("<ul>")
        for finding in cleared:
            parts.append(f"<li><strong>{_esc(finding.model_key)}</strong> — "
                         f"{_esc(finding.detail)}</li>")
        parts.append("</ul>")
    return "\n".join(parts)


def _finding_order(finding: audit.AuditFinding) -> tuple[int, str, str, str]:
    return (_SEVERITY_ORDER.get(finding.severity, len(audit.SEVERITIES)), finding.model_key,
            finding.kind, finding.detail)


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _axis_domain(values: list[float], floor: float = 0.0) -> tuple[float, float]:
    """Return a padded axis domain; a flat or single-valued axis is widened, never zero.

    ``floor`` clamps the lower bound: a decode rate and a quality index are both
    non-negative by construction, so a negative tick would invite a misreading this page
    exists to prevent.
    """
    low, high = min(values), max(values)
    if high <= low:
        low, high = low - 1.0, high + 1.0
    else:
        pad = (high - low) * 0.08
        low, high = low - pad, high + pad
    return max(floor, low), high


def _dominated(item: score.ModelScore, points: list[score.ModelScore]) -> bool:
    """Return True when another plotted point is at least as fast and at least as good."""
    for other in points:
        if other is item:
            continue
        if (other.decode_tokens_per_second >= item.decode_tokens_per_second
                and other.quality_index >= item.quality_index
                and (other.decode_tokens_per_second > item.decode_tokens_per_second
                     or other.quality_index > item.quality_index)):
            return True
    return False


def _pareto_shape(source: str) -> str:
    """Map a speed source to its shape, or a square when the label is unrecognised.

    Every **registered** source needs its own shape, because a registered source drawn as the
    fallback square is indistinguishable in the legend from an unlabelled point - the page
    would label a real, traceable measurement "source unknown". Only a genuinely unrecognised
    label falls through.
    """
    if source == SPEED_SOURCE_IN_RUN:
        return "diamond"
    if source == SPEED_SOURCE_LLAMA_BENCH:
        return "circle"
    if source == SPEED_SOURCE_CLEAN_BASELINE:
        return "triangle"
    return "square"


def _triangle(x: float, y: float, radius: float = POINT_RADIUS) -> str:
    return " ".join(f"{px:.2f},{py:.2f}"
                    for px, py in ((x, y - radius), (x + radius, y + radius),
                                   (x - radius, y + radius)))


def _swatch(shape: str, x: float, y: float, css_class: str, extra: str = "",
            title: str = "") -> str:
    """Return one marker: a point on the plot or a key in the legend, by shape.

    ``extra`` carries the point's data attributes and ``title`` its accessible description, so
    every shape is drawn through one code path and a new source cannot be plottable but
    un-drawable.
    """
    attributes = f'class="{css_class}"{extra}'
    if shape == "diamond":
        return f'<polygon {attributes} points="{_diamond(x, y)}">{title}</polygon>'
    if shape == "triangle":
        return f'<polygon {attributes} points="{_triangle(x, y)}">{title}</polygon>'
    if shape == "square":
        side = POINT_RADIUS * 1.8
        return (f'<rect {attributes} x="{x - side / 2:.2f}" y="{y - side / 2:.2f}" '
                f'width="{side}" height="{side}">{title}</rect>')
    return f'<circle {attributes} cx="{x:.2f}" cy="{y:.2f}" r="{POINT_RADIUS}">{title}</circle>'


def _diamond(x: float, y: float, radius: float = POINT_RADIUS) -> str:
    return " ".join(f"{px:.2f},{py:.2f}"
                    for px, py in ((x, y - radius), (x + radius, y), (x, y + radius),
                                   (x - radius, y)))


def _pareto_note(scores: list[score.ModelScore]) -> str:
    """Name every model that cannot be plotted, so none is silently omitted (spec 12.4)."""
    missing: list[str] = []
    for item in sorted(scores, key=lambda row: row.model_key):
        if item.quality_index is None and item.decode_tokens_per_second is None:
            missing.append(f"{item.model_key} (no quality index and no decode rate)")
        elif item.quality_index is None:
            missing.append(f"{item.model_key} (no quality index)")
        elif item.decode_tokens_per_second is None:
            missing.append(f"{item.model_key} (no decode rate)")
    if not missing:
        return ('<p class="note">Every model that carries a quality index and a decode rate '
                "is plotted.</p>")
    return ('<p class="note">Not plottable and named here rather than dropped: '
            + "; ".join(_esc(entry) for entry in missing) + ".</p>")


def _resource_row(item: score.ModelScore) -> str:
    attribute = ' class="nofit-row"' if item.fits is False else ""
    cells = [
        _td("model", _esc(item.model_key)),
        _td("rss", _number_cell(item.peak_rss_gib), item.peak_rss_gib),
        _td("size", _number_cell(item.size_gib), item.size_gib),
        _td("headroom", _headroom_cell(item), item.headroom_gib),
        _td("fits", _fits_cell(item), item.fits),
        _td("swap", _swap_cell(item), item.peak_swap_used_gib),
    ]
    return f'<tr data-model="{_esc(item.model_key)}"{attribute}>' + "".join(cells) + "</tr>"


def _headroom_cell(item: score.ModelScore) -> str:
    if item.headroom_gib is None:
        return MISSING
    cell = f"{item.headroom_gib:.2f}"
    if item.headroom_gib < HEADROOM_WARNING_GIB:
        cell += (f' <span class="badge tight" title="headroom below '
                 f'{HEADROOM_WARNING_GIB:.1f} GiB">tight</span>')
    return cell


def _fits_cell(item: score.ModelScore) -> str:
    """Return the fit verdict with its reason visible, never a hover-only explanation.

    The verdict comes from ``fit_verdict`` (R48), not from the swap figure: a legacy model
    whose run recorded only peak swap *used* is **indeterminate**, because that figure
    conflates kernel housekeeping with memory pressure on this zram host. "Indeterminate"
    and "not measured" render with different labels and different reasons, so the two em
    dashes are not read as the same thing.
    """
    if item.fit_verdict == score.FIT_VERDICT_FITS:
        return f'<span class="fit yes">{FITS_YES}</span>'
    if item.fit_verdict == score.FIT_VERDICT_DOES_NOT_FIT:
        return (f'<span class="fit no">{FITS_NO}</span> '
                f'<span class="n">{_esc(item.fit_reason)}</span>')
    if item.fit_verdict == score.FIT_VERDICT_INDETERMINATE:
        return (f'{MISSING} <span class="fit indet">indeterminate</span> '
                f'<span class="n">\u2014 {_esc(item.fit_reason)}</span>')
    if item.fit_verdict == score.FIT_VERDICT_NOT_MEASURED:
        return (f'{MISSING} <span class="n">not measured \u2014 {_esc(item.fit_reason)}</span>')
    raise ValueError(f"unknown fit_verdict: {item.fit_verdict!r}")


def _swap_cell(item: score.ModelScore) -> str:
    if item.peak_swap_used_gib is None:
        return MISSING
    cell = f"{item.peak_swap_used_gib:.2f}"
    if item.peak_swap_used_gib > 0:
        cell += ' <span class="badge swap">spilled</span>'
    return cell


def _records_by_metric(records: list[EvidenceRecord] | None, metric: str
                       ) -> dict[str, EvidenceRecord]:
    """Return one record per model for ``metric``, or none where groups conflict (spec 6.1).

    A model whose ``metric`` records span more than one ``comparable_group`` is skipped
    rather than resolved by order, mirroring ``score._sole_record`` so the reliability view
    cannot show a value the scoring path refused to aggregate.
    """
    grouped: dict[str, list[EvidenceRecord]] = {}
    for record in records or []:
        if record.metric == metric:
            grouped.setdefault(record.model_key, []).append(record)
    found: dict[str, EvidenceRecord] = {}
    for key, group in grouped.items():
        if len({record.comparable_group for record in group}) > 1:
            continue
        found[key] = group[0]
    return found


def _loop_denominator(counts: str | None) -> int | None:
    match = re.search(r"of\s+(\d+)", counts or "")
    return int(match.group(1)) if match else None


def _reliability_app_row(item: score.ModelScore,
                         html_record: EvidenceRecord | None = None) -> str:
    counts = item.loop_stop_counts or MISSING
    if item.loop_stop_rate is None:
        fraction = MISSING
    else:
        denominator = _loop_denominator(item.loop_stop_counts)
        note = f"n={denominator}; 20-point steps" if denominator else "20-point steps"
        fraction = f'{item.loop_stop_rate:.2f} <span class="n">{_esc(note)}</span>'
    complete = (f"{html_record.value:.2f}"
                if html_record is not None and html_record.value is not None else MISSING)
    cells = [
        _td("model", _esc(item.model_key)),
        _td("loop_counts", _esc(counts)),
        _td("loop_fraction", fraction, item.loop_stop_rate),
        _td("html_complete", complete,
            html_record.value if html_record is not None else None),
    ]
    return f'<tr data-model="{_esc(item.model_key)}">' + "".join(cells) + "</tr>"


def _reliability_standard_row(item: score.ModelScore,
                              record: EvidenceRecord | None = None) -> str:
    compliance = (f"{item.format_compliance:.2f}"
                  if item.format_compliance is not None else MISSING)
    if item.truncation_rate is None:
        truncated = MISSING
    else:
        truncated = f"{item.truncation_rate:.2f}"
        if item.truncation_note:
            truncated += (f' <span class="n" title="{_esc(item.truncation_note)}">'
                          f"inferred</span>")
    failures = (record.notes or MISSING) if record is not None else MISSING
    cells = [
        _td("model", _esc(item.model_key)),
        _td("compliance", compliance, item.format_compliance),
        _td("truncation", truncated, item.truncation_rate),
        _td("failures", _esc(failures)),
    ]
    return f'<tr data-model="{_esc(item.model_key)}">' + "".join(cells) + "</tr>"


def _provenance_row(record: EvidenceRecord) -> str:
    protocol_title = f"{record.protocol} {record.protocol_version}".strip()
    cells = [
        _td("model", _esc(record.model_key)),
        _td("axis", _esc(record.axis)),
        _td("metric", _esc(record.metric)),
        _td("value", _format_metric_value(record), record.value),
        _td("n", _esc(record.n) if record.n is not None else MISSING, record.n),
        _td("protocol",
            f'<span title="{_esc(protocol_title)}">{_esc(record.protocol)}</span>'),
        _td("source-path", f"<code>{_esc(record.source_path)}</code>"),
        _td("source-date", _esc(record.source_mtime)),
    ]
    return f'<tr data-model="{_esc(record.model_key)}">' + "".join(cells) + "</tr>"


def _format_metric_value(record: EvidenceRecord) -> str:
    if record.value is None:
        return MISSING
    if record.unit == "count":
        return str(int(record.value))
    return f"{record.value:.2f}"
