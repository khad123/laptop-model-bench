"""Self-contained HTML rendering: shell, quality table and recommendation strip (spec 6.3).

Task 7 appends the Pareto, resource, reliability and provenance views to this module, so
every section builder here is a small pure function of the scored rows.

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
* ``audit.find_audit_findings`` returns defects **and** reassurance rows in one list,
  distinguished only by ``kind``; ``candidate_cleared`` is routed to its own section (R40).
* A missing measurement renders as an em dash and is never coerced to zero (12.1).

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

MISSING = "\u2014"
TIED_MARKER = "\u2248"
UPPER_BOUND_MARKER = "\u2264"
FORMAT_COMPLIANCE_CEILING = 0.70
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
    "peak_rss_gib", "peak_swap_used_gib", "headroom_gib", "fits", "loop_stop_rate",
    "format_compliance", "unusable", "unusable_reason",
)

_CSS = """
:root{color-scheme:light}
*{box-sizing:border-box}
body{font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",sans-serif;
margin:0;padding:1.25rem;color:#17202a;background:#fff}
h1{font-size:1.45rem;margin:0 0 .2rem}
h2{font-size:1.1rem;margin:1.6rem 0 .5rem;padding-bottom:.2rem;border-bottom:1px solid #d5d8dc}
h3{font-size:.85rem;margin:.9rem 0 .3rem;text-transform:uppercase;letter-spacing:.03em;color:#566573}
p{margin:.35rem 0;max-width:90ch}
ul{margin:.35rem 0;padding-left:1.1rem;max-width:90ch}
li{margin:.2rem 0}
.meta{color:#566573;font-size:.85rem}
.note{color:#283747;font-size:.87rem}
code,pre{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.85em}
pre{background:#f4f6f7;border:1px solid #e5e7e9;border-radius:4px;padding:.45rem .6rem;
overflow-x:auto;max-width:90ch}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto}
th,td{padding:.4rem .45rem;border-bottom:1px solid #e5e7e9;text-align:right;vertical-align:top}
th{position:sticky;top:0;background:#f4f6f7;z-index:1;font-size:.78rem;white-space:nowrap}
#quality-table th{cursor:pointer}
#quality-table th:hover{background:#e8ebed}
#quality-table th:focus-visible{outline:2px solid #2874a6;outline-offset:-2px}
td[data-col="model"],th[data-col="model"],td[data-col="ties"],th[data-col="ties"],
td[data-col="quant"],th[data-col="quant"]{text-align:left}
#audit-table th,#audit-table td{text-align:left}
td[data-col="model"]{min-width:13rem;white-space:normal}
.n{color:#5d6d7e;font-size:.78rem;white-space:nowrap}
.ci{color:#5d6d7e;font-size:.82rem;white-space:nowrap}
.badge{display:inline-block;padding:.05rem .35rem;border-radius:.6rem;font-size:.72rem;
white-space:nowrap}
.badge.partial{background:#fef5e7;color:#9c640c;border:1px solid #f5cba7}
.badge.unusable{background:#fdedec;color:#922b21;border:1px solid #f1948a}
.badge.notinstalled{background:#eceff1;color:#455a64;border:1px solid #b0bec5}
.badge.lowpower{background:#eaf2f8;color:#21618c;border:1px solid #a9cce3}
.unusable-row td[data-col="model"]{border-left:3px solid #e74c3c}
.partial-row td[data-col="index"]{background:#fffaf0}
.tied{color:#1a5276;font-weight:600}
details.ties{display:inline}
details.ties summary{cursor:pointer;color:#1a5276;font-size:.82rem}
.twlist{font-size:.78rem;color:#283747;white-space:normal}
.strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(15rem,1fr));gap:.6rem}
.card{border:1px solid #e5e7e9;border-radius:6px;padding:.55rem .65rem;background:#fbfcfc}
.card .winner{margin:.2rem 0 0;font-weight:600}
.card .ties{margin:.35rem 0 0;font-size:.82rem;color:#283747}
.card .empty{margin:.2rem 0 0;color:#566573;font-style:italic}
.tw{font-variant-numeric:normal}
.axis{color:#566573;font-weight:400;text-transform:none;letter-spacing:0}
section{margin-bottom:.6rem}
"""

_JS = """
document.querySelectorAll('#quality-table th').forEach((h, i) => {
  h.title = 'Click, or focus and press Enter, to sort';
  h.tabIndex = 0;
  const sort = () => {
    const body = document.querySelector('#quality-table tbody');
    const rows = [...body.rows];
    const asc = h.dataset.dir !== 'asc';
    document.querySelectorAll('#quality-table th').forEach(o => o.removeAttribute('aria-sort'));
    h.dataset.dir = asc ? 'asc' : 'desc';
    h.setAttribute('aria-sort', asc ? 'ascending' : 'descending');
    rows.sort((x, y) => {
      const a = x.cells[i].dataset.sort ?? x.cells[i].textContent.trim();
      const c = y.cells[i].dataset.sort ?? y.cells[i].textContent.trim();
      let value;
      if (a === '' || c === '') { value = a.localeCompare(c); }
      else {
        const left = Number(a), right = Number(c);
        value = Number.isFinite(left) && Number.isFinite(right)
          ? left - right : a.localeCompare(c);
      }
      return asc ? value : -value;
    });
    rows.forEach(row => body.appendChild(row));
  };
  h.addEventListener('click', sort);
  h.addEventListener('keydown', event => {
    if (event.key === 'Enter' || event.key === ' ' || event.key === 'Spacebar') {
      event.preventDefault();
      sort();
    }
  });
});
"""


def render_html(scores: list[score.ModelScore], groups: list[list[str]],
                findings: list[audit.AuditFinding], generated_at: str) -> str:
    """Return the whole self-contained dashboard page for the given inputs."""
    parts = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Laptop model bench — consolidated dashboard</title>",
        f"<style>{_CSS}</style>",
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
        '<section id="audit">',
        "<h2>Audit</h2>",
        _audit_section(findings),
        "</section>",
        '<section id="methodology">',
        "<h2>Methodology and limits</h2>",
        methodology_block(scores),
        "</section>",
        f"<script>{_JS}</script>",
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
    return (f'<div class="scroll"><table id="quality-table"><thead><tr>{header}</tr></thead>'
            f"<tbody>{rows}</tbody></table></div>")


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
        "<h3>Reading rules</h3>",
        "<p>Missing data renders as "
        f"{MISSING}, never as 0. Failed, incomplete and unusable models remain visible and "
        "labelled. Every score resolves to a source artifact through provenance in the "
        "evidence store. This page is one self-contained file: no network, no CDN and no "
        "external asset, so it opens from <code>file://</code>.</p>",
    ]
    return "\n".join(parts)


def write_outputs(scores: list[score.ModelScore], groups: list[list[str]],
                  findings: list[audit.AuditFinding], output_dir: Path,
                  generated_at: str) -> tuple[Path, Path, Path, Path]:
    """Write ``index.html``, ``scores.csv``, ``scores.json`` and ``audit.md``."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    html_path = output_dir / "index.html"
    csv_path = output_dir / "scores.csv"
    json_path = output_dir / "scores.json"
    audit_path = output_dir / "audit.md"
    html_path.write_text(render_html(scores, groups, findings, generated_at),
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
    source = item.speed_source or "source unlabelled"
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


def _swap_sentence(swap: list[float], fits: int) -> str:
    if not swap:
        return ("no run in this store recorded a swap figure, so the fits flag is unknown "
                "rather than true.")
    low, high = min(swap), max(swap)
    return (f"every Standard-100 run records <code>peak_swap_used_gib</code>. The measured "
            f"runs spilled between {low:.2f} and {high:.2f} GiB of swap, and {fits} of "
            f"{len(swap)} models fit (peak RSS below {score.RAM_BUDGET_GIB:.1f} GiB and zero "
            f"swap). Any swap activity flags the model as not fitting (spec 5.7).")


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
        "loop_stop_rate": item.loop_stop_rate,
        "format_compliance": item.format_compliance,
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
                     "<th>Severity</th><th>Model</th><th>Kind</th><th>Detail</th>"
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


def _percent(fraction: float) -> str:
    return f"{fraction * 100:.0f}%"


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)
