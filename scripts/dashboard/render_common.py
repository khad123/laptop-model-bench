"""Static page material and display constants shared by the render modules.

CSS and JS live here rather than in ``render.py`` because they are the same for every model:
a system font stack, tabular-numeric tables, sticky headers and one vanilla click-to-sort
handler scoped to ``#quality-table``. No external asset, no CDN, no JS library.

The display constants are the page-wide vocabulary of missing and uncertain data: a missing
measurement is an em dash and is never zero, a tie is the pairwise marker, and the compliance
ceiling is the bounded metric spec 12.6's threshold is applied against.
"""

from __future__ import annotations

from .score import HEADROOM_WARNING_GIB  # noqa: F401  re-exported; sibling of score.RAM_BUDGET_GIB

MISSING = "\u2014"
TIED_MARKER = "\u2248"
UPPER_BOUND_MARKER = "\u2264"
FITS_YES = "\u2713"
FITS_NO = "\u2717"
FORMAT_COMPLIANCE_CEILING = 0.70
# HEADROOM_WARNING_GIB is defined in score.py, beside its sibling RAM_BUDGET_GIB (both are
# spec 5.7 thresholds) and re-exported here so the render modules keep one import site.
APP_PROTOCOL = "app-generation"
STANDARD_PROTOCOL = "standard-100-v1"
APP_RUNS_PER_MODEL = 5

CSS = """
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
.pareto{max-width:100%;height:auto;background:#fbfcfc;border:1px solid #e5e7e9;border-radius:6px}
.pareto .plot{fill:#fdfefe;stroke:#e5e7e9}
.pareto .axis{stroke:#566573;stroke-width:1}
.pareto .tick{fill:#5d6d7e;font-size:11px}
.pareto .axis-label{fill:#283747;font-size:12px}
.pareto .pt.frontier{fill:#1a5276;stroke:#1a5276;stroke-width:1}
.pareto .pt.dominated{fill:none;stroke:#1a5276;stroke-width:1.5}
.pareto .legend{fill:none;stroke:#566573;stroke-width:1.5}
.pareto .legend-label{fill:#566573;font-size:11px}
.pareto .empty{fill:#566573;font-size:13px}
.badge.swap{background:#fdedec;color:#922b21;border:1px solid #f1948a}
.badge.tight{background:#fef5e7;color:#9c640c;border:1px solid #f5cba7}
.fit{font-weight:600}
.fit.no{color:#922b21}
.fit.yes{color:#196f3d}
.fit.indet{color:#9c640c}
.nofit-row td[data-col="model"]{border-left:3px solid #e74c3c}
td[data-col="model"],#resource-table td[data-col="model"],
#reliability-app-table td[data-col="model"],
#reliability-standard-table td[data-col="model"],
#provenance-table td[data-col="model"],
#provenance-table td[data-col="source-path"],
#reliability-standard-table td[data-col="failures"],
#provenance-table td[data-col="metric"],
#provenance-table td[data-col="axis"],
#provenance-table td[data-col="protocol"],
#provenance-table td[data-col="source-date"]{text-align:left}
#resource-table td[data-col="fits"],#reliability-app-table td[data-col="loop_counts"]{
text-align:left}
#provenance-table td[data-col="source-path"]{font-size:.85rem;white-space:normal}
#provenance-table td[data-col="source-date"]{white-space:nowrap}
details.prov{margin-top:.4rem}
details.prov summary{cursor:pointer;color:#1a5276;font-size:.9rem}
ul.sources{font-size:.8rem;columns:2;max-width:none}
ul.sources li{break-inside:avoid}
ul.sources code{word-break:break-all}
h3.proto{margin-top:.9rem}
"""

JS = """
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
