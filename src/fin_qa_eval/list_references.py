"""Inventory each gold item's reference answer.

No predictions, no grading, and no network. :func:`collect_list_references`
walks the loaded JSONL in file order and returns one row per gold item,
including a missing, non-object, or partial ``reference``. Question text,
``source_text``, ``evidence_span``, and ``distractors`` are not copied into
the payload. This is the gold-number inventory that ``list-items`` leaves
out.

- ``data``: display path of the gold file.
- ``summary``:
  - ``n``: loaded item count, before filters.
  - ``n_listed``: rows after filters.
  - ``n_answerable``: listed rows whose ``reference.answerable is True``.
  - ``n_unanswerable``: the rest of the listed rows. With
    ``n_answerable`` this partitions ``n_listed``. A missing or non-object
    ``reference`` is unanswerable.
  - ``n_calculated``: listed rows whose item field ``requires_calculation
    is True``.
  - ``n_not_calculated``: the rest of the listed rows. A missing or
    non-true flag is not calculated.
  - ``n_with_value``: listed rows whose ``reference.value`` is an int or
    float. ``bool`` is not a number.
  - ``n_without_value``: the rest of the listed rows, including a missing,
    null, or non-numeric value.
  With no filters, ``n == n_listed``.
- ``filters``: ``company``, ``metric``, ``period``, ``id``, ``refusal``,
  and ``kind``. Unset filters are JSON ``null``. Filters are ANDed exact
  matches. ``kind`` is one of ``answerable``, ``unanswerable``,
  ``calculated``, or ``not_calculated``.
- ``by_refusal``: counts of listed rows by ``refusal_reason``. Each object
  is ``{"refusal_reason": <str or None>, "count": <int>}``, sorted by count
  descending, then by reason ascending. A missing reason is JSON ``null``
  and sorts as empty, the same tie-break as ``list-evidence`` ``by_source``.
- ``items``: one object per listed row, in file order. Keys, in order:
  id, company, period (``report_period``), metric, ``item_unit`` (the
  item-level ``unit``), ``answerable``, ``value``, ``unit``
  (``reference.unit``), ``display``, ``refusal_reason``, and
  ``requires_calculation``.

``answerable`` is true only when ``reference.answerable is True``, the same
rule as ``list-items`` and ``stats``. ``value`` is that number, otherwise
JSON ``null``. ``unit``, ``display``, and ``refusal_reason`` are strings,
or JSON ``null`` when missing or null. A non-string is normalized with the
same ``str`` rule as the other inventories. ``display`` is not invented
from the value. ``requires_calculation`` is true only when the item field
is ``True``; otherwise it is false. If ``reference`` is missing or not a
dict, its fields are missing.

This inventory is not a gate. A missing reference, a null value, or a
refusal stays in the report and still exits 0. ``qc`` remains the
pass/fail check.

:func:`render_list_references_text` prints that payload in the compact
style used by ``list-items``. Null fields print as ``(none)``. An empty
item list prints ``no references``. When rows remain, a ``by_refusal``
section in the same bucket order sits between the filters line and the
item lines.
"""

from __future__ import annotations

from typing import Any, Optional

KINDS = ("answerable", "unanswerable", "calculated", "not_calculated")

_FILTER_NAMES = ("company", "metric", "period", "id", "refusal", "kind")

_ROW_KEYS = (
    "id",
    "company",
    "report_period",
    "metric",
    "item_unit",
    "answerable",
    "value",
    "unit",
    "display",
    "refusal_reason",
    "requires_calculation",
)

_SUMMARY_KEYS = (
    "n",
    "n_listed",
    "n_answerable",
    "n_unanswerable",
    "n_calculated",
    "n_not_calculated",
    "n_with_value",
    "n_without_value",
)


def collect_list_references(
    items: list[dict[str, Any]],
    *,
    data_name: str,
    company: Optional[str] = None,
    metric: Optional[str] = None,
    period: Optional[str] = None,
    item_id: Optional[str] = None,
    refusal: Optional[str] = None,
    kind: Optional[str] = None,
) -> dict[str, Any]:
    """Build the reference inventory described in the module docstring."""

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
            refusal=refusal,
            kind=kind,
        )
    ]
    n_answerable = sum(1 for row in listed if row["answerable"])
    n_calculated = sum(1 for row in listed if row["requires_calculation"])
    n_with_value = sum(1 for row in listed if row["value"] is not None)
    summary = {
        "n": len(items),
        "n_listed": len(listed),
        "n_answerable": n_answerable,
        "n_unanswerable": len(listed) - n_answerable,
        "n_calculated": n_calculated,
        "n_not_calculated": len(listed) - n_calculated,
        "n_with_value": n_with_value,
        "n_without_value": len(listed) - n_with_value,
    }
    return {
        "data": data_name,
        "summary": {key: summary[key] for key in _SUMMARY_KEYS},
        "filters": {
            "company": company,
            "metric": metric,
            "period": period,
            "id": item_id,
            "refusal": refusal,
            "kind": kind,
        },
        "by_refusal": _refusal_histogram([row["refusal_reason"] for row in listed]),
        "items": listed,
    }


def render_list_references_text(report: dict[str, Any]) -> str:
    """Compact inventory. An empty list ends with ``no references``."""

    summary = report["summary"]
    lines = [
        (
            "list-references items={n} listed={n_listed} "
            "answerable={answerable} unanswerable={unanswerable} "
            "calculated={calculated} not_calculated={not_calculated} "
            "with_value={with_value} without_value={without_value}"
        ).format(
            n=summary["n"],
            n_listed=summary["n_listed"],
            answerable=summary["n_answerable"],
            unanswerable=summary["n_unanswerable"],
            calculated=summary["n_calculated"],
            not_calculated=summary["n_not_calculated"],
            with_value=summary["n_with_value"],
            without_value=summary["n_without_value"],
        )
    ]
    filters = _filter_line(report.get("filters") or {})
    if filters:
        lines.append(filters)
    items = report.get("items") or []
    if not items:
        lines.append("no references")
        return "\n".join(lines) + "\n"
    lines.extend(_by_refusal_lines(report.get("by_refusal") or []))
    for row in items:
        lines.append(_item_line(row))
    return "\n".join(lines) + "\n"


def _item_row(item: dict[str, Any]) -> dict[str, Any]:
    reference = item.get("reference")
    if not isinstance(reference, dict):
        reference = {}
    row = {
        "id": _optional_str(item.get("id")),
        "company": _optional_str(item.get("company")),
        "report_period": _optional_str(item.get("report_period")),
        "metric": _optional_str(item.get("metric")),
        "item_unit": _optional_str(item.get("unit")),
        "answerable": _is_answerable(item),
        "value": _numeric_value(reference.get("value")),
        "unit": _optional_str(reference.get("unit")),
        "display": _optional_str(reference.get("display")),
        "refusal_reason": _optional_str(reference.get("refusal_reason")),
        "requires_calculation": item.get("requires_calculation") is True,
    }
    return {key: row[key] for key in _ROW_KEYS}


def _is_answerable(item: dict[str, Any]) -> bool:
    """True only when ``reference.answerable is True``. Same rule as stats."""

    reference = item.get("reference")
    if not isinstance(reference, dict):
        return False
    return reference.get("answerable") is True


def _numeric_value(value: Any) -> Any:
    """An int or float, otherwise ``None``. ``bool`` is not a number."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _selected(
    row: dict[str, Any],
    *,
    company: Optional[str],
    metric: Optional[str],
    period: Optional[str],
    item_id: Optional[str],
    refusal: Optional[str],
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
    if refusal is not None and row["refusal_reason"] != refusal:
        return False
    if kind == "answerable":
        return row["answerable"] is True
    if kind == "unanswerable":
        return row["answerable"] is not True
    if kind == "calculated":
        return row["requires_calculation"] is True
    if kind == "not_calculated":
        return row["requires_calculation"] is not True
    return True


def _refusal_histogram(reasons: list[Optional[str]]) -> list[dict[str, Any]]:
    counts: dict[Optional[str], int] = {}
    for reason in reasons:
        counts[reason] = counts.get(reason, 0) + 1
    rows = [{"refusal_reason": key, "count": n} for key, n in counts.items()]
    rows.sort(key=_refusal_sort_key)
    return rows


def _refusal_sort_key(row: dict[str, Any]) -> tuple[int, str]:
    """Count descending, then reason ascending. A null reason sorts as empty."""

    key = row["refusal_reason"]
    return (-row["count"], "" if key is None else str(key))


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


def _by_refusal_lines(rows: list[dict[str, Any]]) -> list[str]:
    lines = ["by_refusal:"]
    for row in rows:
        lines.append(f"  {_text_value(row['refusal_reason'])} count={row['count']}")
    return lines


def _item_line(row: dict[str, Any]) -> str:
    return (
        "{id} company={company} period={period} metric={metric} "
        "item_unit={item_unit} answerable={answerable} value={value} "
        "unit={unit} display={display} refusal_reason={reason} "
        "requires_calculation={calculated}"
    ).format(
        id=_text_value(row["id"]),
        company=_text_value(row["company"]),
        period=_text_value(row["report_period"]),
        metric=_text_value(row["metric"]),
        item_unit=_text_value(row["item_unit"]),
        answerable=_text_value(row["answerable"]),
        value=_text_value(row["value"]),
        unit=_text_value(row["unit"]),
        display=_text_value(row["display"]),
        reason=_text_value(row["refusal_reason"]),
        calculated=_text_value(row["requires_calculation"]),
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
