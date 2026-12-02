"""Inventory each gold item's question text.

No predictions, no grading, and no network. :func:`collect_list_questions`
walks the loaded JSONL in file order and returns one row per gold item,
including a missing, non-string, empty, or whitespace-only question.
``source_text``, ``evidence_span``, ``distractors``, and the reference
answer are not copied into the payload. Question text is not invented
from those fields. This is the question inventory that ``list-items`` and
``list-references`` leave out.

- ``data``: display path of the gold file.
- ``summary``:
  - ``n``: loaded item count, before filters.
  - ``n_listed``: rows after filters.
  - ``n_with_question``: listed rows whose question is a string and whose
    stripped text is non-empty.
  - ``n_without_question``: the rest of the listed rows. With
    ``n_with_question`` this partitions ``n_listed``. A missing, null,
    empty, or whitespace-only question is without a question. A non-string
    is normalized with ``str`` first, then judged by that same strip rule.
  With no filters, ``n == n_listed``.
- ``filters``: ``company``, ``metric``, ``period``, ``id``, and ``kind``.
  Unset filters are JSON ``null``. Filters are ANDed exact matches.
  ``kind`` is one of ``with_question`` or ``missing_question`` (the latter
  is the without-question set).
- ``items``: one object per listed row, in file order. Keys, in order:
  id, company, ``report_period``, metric, language, question, and
  ``question_chars``.

``id``, ``company``, ``report_period``, and ``metric`` use the same
optional-string rule as ``list-items`` and ``list-references``: a JSON
string is kept, missing or null is JSON ``null``, and a non-string is
normalized with ``str``. ``language`` follows ``list-items``: optional
string when the key is present, JSON ``null`` when the key is absent.
``question`` keeps a string as written, including an empty string. Missing
or null is JSON ``null``. A non-string is normalized with ``str``.
``question_chars`` is the length of that raw string, not the stripped
length, and JSON ``null`` when ``question`` is null.

This inventory is not a gate. A missing or empty question stays in the
report and still exits 0. ``qc`` remains the pass/fail check.

:func:`render_list_questions_text` prints that payload in the compact
style used by ``list-items``. Null fields print as ``(none)``. An empty
item list prints ``no questions``.
"""

from __future__ import annotations

from typing import Any, Optional

KINDS = ("with_question", "missing_question")

_FILTER_NAMES = ("company", "metric", "period", "id", "kind")

_ROW_KEYS = (
    "id",
    "company",
    "report_period",
    "metric",
    "language",
    "question",
    "question_chars",
)

_SUMMARY_KEYS = (
    "n",
    "n_listed",
    "n_with_question",
    "n_without_question",
)


def collect_list_questions(
    items: list[dict[str, Any]],
    *,
    data_name: str,
    company: Optional[str] = None,
    metric: Optional[str] = None,
    period: Optional[str] = None,
    item_id: Optional[str] = None,
    kind: Optional[str] = None,
) -> dict[str, Any]:
    """Build the question inventory described in the module docstring."""

    if kind is not None and kind not in KINDS:
        raise ValueError(f"unknown kind: {kind}")

    rows = [_item_row(item) for item in items]
    listed = [
        row
        for row in rows
        if _selected(
            row,
            company=company,
            metric=metric,
            period=period,
            item_id=item_id,
            kind=kind,
        )
    ]
    n_with_question = sum(1 for row in listed if _has_question(row["question"]))
    summary = {
        "n": len(items),
        "n_listed": len(listed),
        "n_with_question": n_with_question,
        "n_without_question": len(listed) - n_with_question,
    }
    return {
        "data": data_name,
        "summary": {key: summary[key] for key in _SUMMARY_KEYS},
        "filters": {
            "company": company,
            "metric": metric,
            "period": period,
            "id": item_id,
            "kind": kind,
        },
        "items": listed,
    }


def render_list_questions_text(report: dict[str, Any]) -> str:
    """Compact inventory. An empty list ends with ``no questions``."""

    summary = report["summary"]
    lines = [
        (
            "list-questions items={n} listed={n_listed} "
            "with_question={with_question} without_question={without_question}"
        ).format(
            n=summary["n"],
            n_listed=summary["n_listed"],
            with_question=summary["n_with_question"],
            without_question=summary["n_without_question"],
        )
    ]
    filters = _filter_line(report.get("filters") or {})
    if filters:
        lines.append(filters)
    items = report.get("items") or []
    if not items:
        lines.append("no questions")
        return "\n".join(lines) + "\n"
    for row in items:
        lines.append(_item_line(row))
    return "\n".join(lines) + "\n"


def _item_row(item: dict[str, Any]) -> dict[str, Any]:
    question = _optional_str(item.get("question"))
    row = {
        "id": _optional_str(item.get("id")),
        "company": _optional_str(item.get("company")),
        "report_period": _optional_str(item.get("report_period")),
        "metric": _optional_str(item.get("metric")),
        "language": _optional_str(item["language"]) if "language" in item else None,
        "question": question,
        "question_chars": None if question is None else len(question),
    }
    return {key: row[key] for key in _ROW_KEYS}


def _has_question(question: Any) -> bool:
    """True when question is a string and ``strip()`` is non-empty."""

    return isinstance(question, str) and question.strip() != ""


def _selected(
    row: dict[str, Any],
    *,
    company: Optional[str],
    metric: Optional[str],
    period: Optional[str],
    item_id: Optional[str],
    kind: Optional[str],
) -> bool:
    if company is not None and row["company"] != company:
        return False
    if metric is not None and row["metric"] != metric:
        return False
    if period is not None and row["report_period"] != period:
        return False
    if item_id is not None and row["id"] != item_id:
        return False
    if kind == "with_question":
        return _has_question(row["question"])
    if kind == "missing_question":
        return not _has_question(row["question"])
    return True


def _optional_str(value: Any) -> Optional[str]:
    """JSON string, or ``None`` when the field is missing or null."""

    if value is None:
        return None
    if isinstance(value, str):
        return value
    return str(value)


def _filter_line(filters: dict[str, Any]) -> Optional[str]:
    parts: list[str] = []
    for name in _FILTER_NAMES:
        value = filters.get(name)
        if value is None:
            continue
        parts.append(f"{name}={_text_value(value)}")
    if not parts:
        return None
    return "filters " + " ".join(parts)


def _item_line(row: dict[str, Any]) -> str:
    return (
        "{id} company={company} period={period} metric={metric} "
        "language={language} chars={chars} question={question}"
    ).format(
        id=_text_value(row["id"]),
        company=_text_value(row["company"]),
        period=_text_value(row["report_period"]),
        metric=_text_value(row["metric"]),
        language=_text_value(row["language"]),
        chars=_text_value(row["question_chars"]),
        question=_text_value(row["question"]),
    )


def _text_value(value: Any) -> str:
    if value is None:
        return "(none)"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(value)
    return _quote(str(value))


def _quote(text: str) -> str:
    if text == "":
        return '""'
    if any(ch.isspace() for ch in text) or "=" in text:
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return text
