"""Strict, deterministic answer parsers; no model-based judging."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any


_NUMBER = re.compile(r"^[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")


def _normalize_number(value: str) -> str | None:
    candidate = value.strip().replace(",", "")
    try:
        number = Decimal(candidate)
    except InvalidOperation:
        return None
    if not number.is_finite():
        return None
    normalized = format(number.normalize(), "f")
    return "0" if normalized in ("-0", "") else normalized


def parse_gsm8k_answer(text: str) -> str | None:
    """Read one numeric answer after the requested GSM8K #### marker."""
    markers = list(re.finditer(r"####", text))
    if len(markers) != 1:
        return None
    tail = text[markers[0].end():].strip()
    match = _NUMBER.match(tail)
    if not match:
        return None
    rest = tail[match.end():].strip()
    if rest and not re.fullmatch(r"(?:dollars?|units?|items?)\.?", rest, flags=re.IGNORECASE):
        return None
    return _normalize_number(match.group(0))


def parse_choice(text: str, labels: tuple[str, ...]) -> str | None:
    valid = {label.upper() for label in labels}
    markers = re.findall(
        r"\b(?:final\s+answer|answer)\s*(?:is\s+|[:=]\s*)([A-Z])\b",
        text,
        flags=re.IGNORECASE,
    )
    if markers:
        normalized = [item.upper() for item in markers]
        return normalized[0] if len(set(normalized)) == 1 and normalized[0] in valid else None
    bare = text.strip().upper()
    if bare in valid:
        return bare
    return None


def _json_value(text: str) -> Any:
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", candidate, flags=re.IGNORECASE).strip()
    return json.loads(candidate)


def score_task(task: dict[str, Any], response: str) -> dict[str, Any]:
    category = task["category"]
    gold = task.get("gold_answer")
    if category == "gsm8k":
        parsed = parse_gsm8k_answer(response)
        expected = _normalize_number(str(gold)) if gold is not None else None
    elif category == "arc_challenge":
        parsed = parse_choice(response, tuple("ABCD"))
        expected = str(gold).upper() if gold is not None else None
    elif category == "hellaswag":
        parsed = parse_choice(response, tuple("ABCD"))
        expected = str(gold).upper() if gold is not None else None
    elif category == "practical":
        expected = task.get("payload", {}).get("expected", task.get("expected"))
        if isinstance(expected, (dict, list)):
            try:
                parsed = _json_value(response)
            except (json.JSONDecodeError, TypeError):
                parsed = None
        elif isinstance(expected, str) and _NUMBER.fullmatch(expected):
            parsed = _normalize_number(response) if _NUMBER.fullmatch(response.strip()) else None
            expected = _normalize_number(expected)
        else:
            parsed = response.strip()
    else:
        return {"correct": None, "parsed_answer": None, "expected_answer": None,
                "failure_type": "requires_sandbox_score"}
    return {
        "correct": parsed is not None and parsed == expected,
        "parsed_answer": parsed,
        "expected_answer": expected,
        "failure_type": None if parsed is not None else "unparseable_answer",
    }
