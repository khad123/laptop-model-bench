"""The scoring seam: a generated response in, a four-key measurement out.

This module is the boundary between acquisition and measurement. It is the §10 plan's swap point:
:data:`SCORERS` maps every suite in :data:`capability_suite.manifest.SUITES` to a callable, and the
returned dict is *exactly* the four keys ``{"correct", "parsed_answer", "expected_answer",
"failure_type"}`` -- :func:`standard100.scoring.score_task`'s shape -- so the §10 plan replaces
callables and changes nothing else. Two things are deliberately **not** here: acquisition
(``tool_parse_mode`` is ``engine``'s, and a scorer that guessed it would be a second implementation
of §6.3's rule) and a ``status`` parameter (:func:`score_item` takes only ``(suite, task,
response)``, so it cannot judge a transport failure -- that judgement is the runner's, below).

**Scored here: MMLU-Pro.** §10.2's comparison is a letter comparison. :func:`score_item` extracts the
letter with :func:`standard100.scoring.parse_choice` -- the tree's one choice-letter extractor, reused
by import, never re-derived -- against :data:`MMLU_PRO_CHOICES`, and compares it to the task's gold
**letter**. Ambiguity resolved this way because Task 1's ``data.materialize_tasks`` exposes
``answer_index`` as a letter (``8 -> "I"``), so the letter is the form the task carries; comparing
letters is the one comparison both sides already speak. A response with no extractable letter is a
**failure, not an exclusion** (§5.5): ``correct: False`` with ``failure_type: "unparseable_answer"``.
Dropping it would silently raise the score by removing the model's worst behaviour, which is the §4
anti-goal. §10.2's aggregate is :func:`mmlu_pro_summary`.

**Deliberately not scored here: IFEval and BFCL.** They return ``correct: None`` with
``failure_type: "awaiting_scorer"`` -- never ``False`` and never ``0``. A ``False`` would be a scoring
claim no checker supports, and ``0`` a measurement never taken (the Global Constraint: missing data is
never coerced to zero). Two facts a partially-implemented scorer would get wrong:

* **A partially-correct BFCL matcher is worse than none.** §6.3's matching is name +
  required-parameter + normalised value against the acceptable-value lists the frozen items carry as
  ``ground_truth``. A substring approximation accepts ``get_weather`` for ``get_weather_forecast`` and
  rejects ``"Paris"`` for ``"paris"``; both are wrong, and either would put a wrong number on a page
  that claims to be measured. The seam returns ``None`` until the real matcher exists, so the
  *absence* is visible rather than hidden.
* **``correct: False`` for a transport failure is the runner's, not the scorer's.** §5.5's
  failures-count-as-wrong is a property of *generation*: ``engine.run_one_item`` writes
  ``status: "failed"``, ``correct: False`` and a ``failure_type`` naming the transport cause, and
  never calls :func:`score_item`. ``checkpoint.completed_task_ids`` accepts both ``"generated"`` and
  ``"failed"``, so a failure is durable and not retried forever. Four states, four reasons:
  ``False`` (failed, the runner's), ``False`` + ``"unparseable_answer"`` (generated, the scorer's),
  ``None`` + ``"awaiting_scorer"`` (generated, no checker exists), ``None`` +
  ``"requires_sandbox_score"`` (Standard-100's marker, a different cause and a different protocol).
  :func:`mmlu_pro_summary` counts a failure as wrong but keeps it visible in ``n``, and never folds a
  ``correct: None`` item in as wrong.

**The §10 plan may not touch** :func:`score_item`'s signature, the four-key return shape or
:func:`artifact_marker`. It **replaces** :data:`SCORERS`'s two no-op entries (``ifeval`` and ``bfcl``)
and bumps :data:`SCORER_VERSION`. :data:`SCORER_VERSION` and :data:`CHECKER_VERSION` are recorded in
the frozen manifest and inside ``manifest.suite_digest``, so a scorer or checker change is a **new
protocol** (§6.1) rather than a re-run; they live *only* here -- ``scripts/fetch_capability_suite_data.py``
imports both from this module in ``main`` and defines neither -- because a second home is how a
version silently stops matching.
"""

from __future__ import annotations

from typing import Any, Callable

from capability_suite.manifest import MMLU_PRO_NUM_CHOICES, SUITES
from dashboard.stats import chance_corrected_score
from standard100.scoring import parse_choice

#: The scorer protocol version, recorded in the manifest and inside ``suite_digest``. The §10 plan
#: bumps it when it lands IFEval's and BFCL's real checkers (design §6.1: a new comparability group).
SCORER_VERSION = "capability-suite-mmlu-pro-v1"
#: The checker protocol version, recorded beside the scorer version and, like it, part of
#: ``suite_digest``. One home: this module.
CHECKER_VERSION = "capability-suite-checkers-v0"

#: The ``failure_type`` an item carries when no checker for its suite exists yet. Distinct from the
#: runner's transport causes and from Standard-100's ``"requires_sandbox_score"``.
UNSCORED_FAILURE_TYPE = "awaiting_scorer"

#: MMLU-Pro's ten-option baseline (§6.2), the one ``chance_corrected_score`` is applied with. It is
#: **reused from** ``capability_suite.manifest`` (the eligibility rule's single home) rather than
#: redeclared, so the eligibility floor and the chance baseline cannot drift apart.
MMLU_PRO_CHOICES: tuple[str, ...] = tuple("ABCDEFGHIJ")

#: The three acquisition modes ``engine`` may record for a BFCL call. Defined here because the seam
#: is their only vocabulary, and ``engine`` records one of them; a scorer never sees them.
TOOL_PARSE_MODES: tuple[str, ...] = ("native", "fallback", "none")

#: The exact dict IFEval and BFCL return. ``correct`` is ``None`` -- never ``False``, never ``0``.
UNSCORED: dict[str, Any] = {
    "correct": None,
    "parsed_answer": None,
    "expected_answer": None,
    "failure_type": UNSCORED_FAILURE_TYPE,
}

#: The suites this module actually measures. Every other suite in ``SUITES`` is unscored by design.
_SCORED_SUITES: tuple[str, ...] = ("mmlu_pro",)

#: The per-item signature every scorer obeys: ``(task, response) -> four-key dict``.
Scorer = Callable[[dict[str, Any], str], dict[str, Any]]

__all__ = [
    "CHECKER_VERSION",
    "MMLU_PRO_CHOICES",
    "MMLU_PRO_NUM_CHOICES",
    "SCORER_VERSION",
    "SCORERS",
    "Scorer",
    "TOOL_PARSE_MODES",
    "UNSCORED",
    "UNSCORED_FAILURE_TYPE",
    "artifact_marker",
    "chance_corrected_score",
    "is_scored",
    "mmlu_pro_summary",
    "parse_choice",
    "score_item",
]


def _score_mmlu_pro(task: dict[str, Any], response: str) -> dict[str, Any]:
    """Score one MMLU-Pro item by letter; an unparseable response is a failure (§5.5)."""
    gold = task.get("gold")
    expected = str(gold).upper() if gold is not None else None
    parsed = parse_choice(response, MMLU_PRO_CHOICES)
    if parsed is None:
        return {
            "correct": False,
            "parsed_answer": None,
            "expected_answer": expected,
            "failure_type": "unparseable_answer",
        }
    return {
        "correct": parsed == expected,
        "parsed_answer": parsed,
        "expected_answer": expected,
        "failure_type": None,
    }


def _score_unscored(task: dict[str, Any], response: str) -> dict[str, Any]:
    """Return the unscored dict; a fresh copy so a caller cannot mutate :data:`UNSCORED`."""
    return dict(UNSCORED)


#: One entry per suite in ``SUITES``, built from ``SUITES`` itself so a new suite cannot be forgotten.
SCORERS: dict[str, Scorer] = {
    suite: (_score_mmlu_pro if suite in _SCORED_SUITES else _score_unscored) for suite in SUITES
}


def score_item(suite: str, task: dict[str, Any], response: str) -> dict[str, Any]:
    """Return the four-key measurement of one item, or refuse an unknown suite.

    Refusing (R43) rather than scoring nothing: a typo must not look like a suite whose items are
    all unscored, and a suite this seam does not measure must not silently return ``None``.
    """
    scorer = SCORERS.get(suite)
    if scorer is None:
        raise ValueError(f"Unknown suite: {suite!r}")
    return scorer(task, response)


def is_scored(suite: str) -> bool:
    """Return whether this seam measures ``suite``; refuse an unknown suite (R43)."""
    if suite not in SCORERS:
        raise ValueError(f"Unknown suite: {suite!r}")
    return suite in _SCORED_SUITES


def mmlu_pro_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate the MMLU-Pro records into §10.2's one capability number (and its reliability).

    Only ``suite == "mmlu_pro"`` records with a **durable** status (``"generated"`` or ``"failed"``,
    the two ``checkpoint.completed_task_ids`` accepts) form the denominator ``n`` -- no second
    denominator is invented. ``correct`` counts ``correct is True``; a failed or unparseable item
    counts as **wrong** (``§5.5``) but stays inside ``n`` so it cannot vanish from the score, and
    ``extraction_failures`` records it separately as §10.2's own reliability figure.
    ``chance_corrected`` is the reused ten-choice correction, unchanged; ``raw_rate`` is
    ``correct / n``. A ``correct: None`` item is counted under ``unscored`` and never as wrong. With
    no eligible record, ``n`` is ``0`` and both rates are ``None`` -- never ``0``, because a sample
    that was never taken is absent rather than perfectly wrong.
    """
    considered = [
        record
        for record in records
        if record.get("suite") == "mmlu_pro" and record.get("status") in ("generated", "failed")
    ]
    n = len(considered)
    correct = sum(1 for record in considered if record.get("correct") is True)
    extraction_failures = sum(
        1 for record in considered if record.get("failure_type") == "unparseable_answer"
    )
    unscored = sum(1 for record in considered if record.get("correct") is None)
    return {
        "n": n,
        "correct": correct,
        "raw_rate": (correct / n) if n > 0 else None,
        "chance_corrected": chance_corrected_score(correct, n, MMLU_PRO_NUM_CHOICES),
        "extraction_failures": extraction_failures,
        "unscored": unscored,
    }


def artifact_marker() -> dict[str, Any]:
    """Return what every ``model.json``/``resource.json`` records about this run's scoring.

    ``scored`` is one boolean -- ``True`` only when *every* suite in ``SUITES`` is scored, which is
    ``False`` here -- and is deliberately **not** the whole answer: with MMLU-Pro scored, ``False``
    alone would hide the one number the pilot exists to produce, and ``True`` would claim two
    checkers this plan does not have. The per-suite lists are why a downstream reader can compute an
    MMLU-Pro accuracy *and* see that IFEval and BFCL have none. The two versions travel beside them
    so the marker names the protocol it was scored under.
    """
    scored = [suite for suite in SUITES if suite in _SCORED_SUITES]
    unscored = [suite for suite in SUITES if suite not in _SCORED_SUITES]
    return {
        "scored": len(scored) == len(SUITES),
        "scored_suites": scored,
        "unscored_suites": unscored,
        "scorer_version": SCORER_VERSION,
        "checker_version": CHECKER_VERSION,
    }
