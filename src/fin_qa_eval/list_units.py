"""Inventory each gold item's asked unit and reference unit.

No predictions, no grading, and no network. :func:`collect_list_units`
walks the loaded JSONL in file order and returns one row per gold item,
including a missing, null, or non-string item unit, and a missing,
non-object, or partial ``reference``. ``question``, ``source_text``,
``evidence_span``, ``distractors``, and the reference answer
(value, display, refusal) are not copied into the payload. A unit is not
invented from the question text, the display string, or amount parsing in
``units.py``. This is the unit inventory that ``list-items``,
``list-references``, and ``stats`` leave incomplete: ``list-items`` prints
the item unit but cannot filter it or compare it to ``reference.unit``,
``list-references`` places the two units side by side but cannot filter
conversion versus same unit or histogram them, and ``stats`` histograms
the item unit for the whole file without a per-item list.

- ``data``: display path of the gold file.
- ``summary``:
  - ``n``: loaded item count, before filters.
  - ``n_listed``: rows after filters.
  - ``n_with_unit``: listed rows whose item-level unit is a non-empty
    string after the optional-string rule.
  - ``n_without_unit``: the rest of the listed rows. With ``n_with_unit``
    this partitions ``n_listed``.
  - ``n_with_reference_unit``: listed rows whose ``reference_unit`` is a
    non-empty string.
  - ``n_without_reference_unit``: the rest of the listed rows. With
    ``n_with_reference_unit`` this partitions ``n_listed``.
  - ``n_same_unit``: listed rows where both units are non-empty strings
    and they are equal.
  - ``n_conversion``: listed rows where both are non-empty strings and
    they differ (a 亿元 figure asked in 万元).
  - ``n_incomplete``: listed rows where ``unit`` or ``reference_unit`` is
    missing or empty. With ``n_same_unit`` and ``n_conversion`` this
    partitions ``n_listed``.
  With no filters, ``n == n_listed``.
- ``filters``: ``company``, ``metric``, ``period``, ``id``, ``unit``,
  ``reference_unit``, and ``kind``. Unset filters are JSON ``null``.
  Filters are ANDed exact matches on the already-normalized fields. A
  null field does not match the strings ``null`` or ``(none)``. ``kind``
  is one of ``with_unit``, ``missing_unit``, ``with_reference_unit``,
  ``missing_reference_unit``, ``same_unit``, ``conversion``,
  ``incomplete``, ``money``, or ``percent``. ``money`` and ``percent``
  use :func:`fin_qa_eval.units.is_money` and
  :func:`fin_qa_eval.units.is_percent` on the item unit. A missing,
  empty, or unknown item unit is neither.
- ``by_unit`` and ``by_reference_unit``: histograms of the listed rows.
  Each bucket is ``{"key": <str or None>, "n": <int>}``, sorted by ``n``
  descending, then by key ascending. A missing or null key is JSON
  ``null`` and sorts as empty, the same tie-break as ``list-conventions``
  and ``stats``.
- ``by_combo``: distinct (``unit``, ``reference_unit``) tuples among
  listed rows. Each entry is ``{"unit", "reference_unit", "n"}`` in that
  key order. Sorted by ``n`` descending, then ``unit``, then
  ``reference_unit`` ascending, with null sorting as empty.
- ``items``: one object per listed row, in file order. Keys, in order:
  id, company, ``report_period``, metric, ``unit``, and
  ``reference_unit``.

``id``, ``company``, ``report_period``, ``metric``, ``unit``, and
``reference_unit`` use the same optional-string rule as
``list-conventions``: a JSON string is kept, missing or null is JSON
``null``, and a non-string is normalized with ``str``. If ``reference``
is missing, null, or not a dict, ``reference_unit`` is JSON ``null``.

This inventory is not a gate. A missing unit, a missing reference, or a
conversion item stays in the report and still exits 0. ``qc`` remains the
pass/fail check.

:func:`render_list_units_text` prints that payload in the compact style
used by ``list-conventions``. Null fields print as ``(none)``. Histogram
sections are always printed, including when a section has no buckets. An
empty item list ends with ``no units``.
"""

from __future__ import annotations

from typing import Any, Optional

from fin_qa_eval.units import is_money, is_percent

KINDS = (
    "with_unit",
    "missing_unit",
    "with_reference_unit",
    "missing_reference_unit",
    "same_unit",
    "conversion",
    "incomplete",
    "money",
    "percent",
)

_FILTER_NAMES = (
    "company",
    "metric",
    "period",
    "id",
    "unit",
    "reference_unit",
    "kind",
)

_ROW_KEYS = (
    "id",
    "company",
    "report_period",
    "metric",
    "unit",
    "reference_unit",
)

_SUMMARY_KEYS = (
    "n",
    "n_listed",
    "n_with_unit",
    "n_without_unit",
    "n_with_reference_unit",
    "n_without_reference_unit",
    "n_same_unit",
    "n_conversion",
    "n_incomplete",
)

_HISTOGRAMS = ("by_unit", "by_reference_unit")

_COMBO_KEYS = ("unit", "reference_unit", "n")


def collect_list_units(
    items: list[dict[str, Any]],
    *,
    data_name: str,
    company: Optional[str] = None,
    metric: Optional[str] = None,
    period: Optional[str] = None,
    item_id: Optional[str] = None,
    unit: Optional[str] = None,
    reference_unit: Optional[str] = None,
    kind: Optional[str] = None,
) -> dict[str, Any]:
    """Build the unit inventory described in the module docstring."""

    if kind is not None and kind not in KINDS:
        raise ValueError(f"unknown kind: {kind}")

    built = [_item_row(item) for item in items]
    rows = [
        row
        for row in built
        if _selected(
            row,
            company=company,
            metric=metric,
            period=period,
            item_id=item_id,
            unit=unit,
            reference_unit=reference_unit,
            kind=kind,
        )
    ]
    n_listed = len(rows)
    n_with_unit = 0
    n_with_reference_unit = 0
    n_same_unit = 0
    n_conversion = 0
    n_incomplete = 0
    for row in rows:
        has_unit, has_reference_unit, relation = _relation(row)
        if has_unit:
            n_with_unit += 1
        if has_reference_unit:
            n_with_reference_unit += 1
        if relation == "same":
            n_same_unit += 1
        elif relation == "conversion":
            n_conversion += 1
        else:
            n_incomplete += 1
    summary = {
        "n": len(items),
        "n_listed": n_listed,
        "n_with_unit": n_with_unit,
        "n_without_unit": n_listed - n_with_unit,
        "n_with_reference_unit": n_with_reference_unit,
        "n_without_reference_unit": n_listed - n_with_reference_unit,
        "n_same_unit": n_same_unit,
        "n_conversion": n_conversion,
        "n_incomplete": n_incomplete,
    }
    return {
        "data": data_name,
        "summary": {key: summary[key] for key in _SUMMARY_KEYS},
        "filters": {
            "company": company,
            "metric": metric,
            "period": period,
            "id": item_id,
            "unit": unit,
            "reference_unit": reference_unit,
            "kind": kind,
        },
        "by_unit": _histogram([row["unit"] for row in rows]),
        "by_reference_unit": _histogram([row["reference_unit"] for row in rows]),
        "by_combo": _combo_histogram(rows),
        "items": rows,
    }


def render_list_units_text(report: dict[str, Any]) -> str:
    """Compact inventory. An empty list ends with ``no units``."""

    summary = report["summary"]
    lines = [
        (
            "list-units items={n} listed={n_listed} "
            "with_unit={with_unit} without_unit={without_unit} "
            "same_unit={same_unit} conversion={conversion} incomplete={incomplete}"
        ).format(
            n=summary["n"],
            n_listed=summary["n_listed"],
            with_unit=summary["n_with_unit"],
            without_unit=summary["n_without_unit"],
            same_unit=summary["n_same_unit"],
            conversion=summary["n_conversion"],
            incomplete=summary["n_incomplete"],
        )
    ]
    filters = _filter_line(report.get("filters") or {})
    if filters:
        lines.append(filters)
    for name in _HISTOGRAMS:
        lines.extend(_histogram_lines(name, report.get(name) or []))
    lines.extend(_combo_lines(report.get("by_combo") or []))
    items = report.get("items") or []
    if not items:
        lines.append("no units")
        return "\n".join(lines) + "\n"
    for row in items:
        lines.append(_item_line(row))
    return "\n".join(lines) + "\n"


def _item_row(item: dict[str, Any]) -> dict[str, Any]:
    reference = item.get("reference")
    if isinstance(reference, dict):
        reference_unit = _optional_str(reference.get("unit"))
    else:
        reference_unit = None
    row = {
        "id": _optional_str(item.get("id")),
        "company": _optional_str(item.get("company")),
        "report_period": _optional_str(item.get("report_period")),
        "metric": _optional_str(item.get("metric")),
        "unit": _optional_str(item.get("unit")),
        "reference_unit": reference_unit,
    }
    return {key: row[key] for key in _ROW_KEYS}


def _relation(row: dict[str, Any]) -> tuple[bool, bool, str]:
    """Item-unit presence, reference-unit presence, and same/conversion/incomplete."""

    has_unit = _nonempty_str(row["unit"])
    has_reference_unit = _nonempty_str(row["reference_unit"])
    if has_unit and has_reference_unit and row["unit"] == row["reference_unit"]:
        return has_unit, has_reference_unit, "same"
    if has_unit and has_reference_unit:
        return has_unit, has_reference_unit, "conversion"
    return has_unit, has_reference_unit, "incomplete"


def _nonempty_str(value: Any) -> bool:
    """True when ``value`` is a string and not ``""``."""

    return isinstance(value, str) and value != ""


def _is_money_unit(unit: Any) -> bool:
    """Canonical money code. Missing, empty, and unknown strings are not."""

    return _nonempty_str(unit) and is_money(unit)


def _is_percent_unit(unit: Any) -> bool:
    """Canonical percent code. Missing, empty, and unknown strings are not."""

    return _nonempty_str(unit) and is_percent(unit)


def _selected(
    row: dict[str, Any],
    *,
    company: Optional[str],
    metric: Optional[str],
    period: Optional[str],
    item_id: Optional[str],
    unit: Optional[str],
    reference_unit: Optional[str],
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
    if unit is not None and row["unit"] != unit:
        return False
    if reference_unit is not None and row["reference_unit"] != reference_unit:
        return False
    has_unit, has_reference_unit, relation = _relation(row)
    if kind == "with_unit":
        return has_unit
    if kind == "missing_unit":
        return not has_unit
    if kind == "with_reference_unit":
        return has_reference_unit
    if kind == "missing_reference_unit":
        return not has_reference_unit
    if kind == "same_unit":
        return relation == "same"
    if kind == "conversion":
        return relation == "conversion"
    if kind == "incomplete":
        return relation == "incomplete"
    if kind == "money":
        return _is_money_unit(row["unit"])
    if kind == "percent":
        return _is_percent_unit(row["unit"])
    return True


def _histogram(keys: list[Optional[str]]) -> list[dict[str, Any]]:
    counts: dict[Optional[str], int] = {}
    for key in keys:
        counts[key] = counts.get(key, 0) + 1
    rows = [{"key": key, "n": n} for key, n in counts.items()]
    rows.sort(key=_histogram_sort_key)
    return rows


def _histogram_sort_key(row: dict[str, Any]) -> tuple[int, str]:
    """Count descending, then key ascending. A null key sorts as empty."""

    return (-row["n"], _sort_text(row["key"]))


def _combo_histogram(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: dict[tuple[Optional[str], Optional[str]], int] = {}
    for row in rows:
        key = (row["unit"], row["reference_unit"])
        counts[key] = counts.get(key, 0) + 1
    combos: list[dict[str, Any]] = []
    for (unit, reference_unit), n in counts.items():
        combos.append(
            {
                "unit": unit,
                "reference_unit": reference_unit,
                "n": n,
            }
        )
    combos.sort(key=_combo_sort_key)
    return [{key: combo[key] for key in _COMBO_KEYS} for combo in combos]


def _combo_sort_key(row: dict[str, Any]) -> tuple[int, str, str]:
    """Count descending, then the two units ascending. Null sorts as empty."""

    return (
        -row["n"],
        _sort_text(row["unit"]),
        _sort_text(row["reference_unit"]),
    )


def _sort_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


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


def _histogram_lines(name: str, rows: list[dict[str, Any]]) -> list[str]:
    lines = [f"{name}:"]
    for row in rows:
        lines.append(f"  {_text_value(row['key'])} n={row['n']}")
    return lines


def _combo_lines(rows: list[dict[str, Any]]) -> list[str]:
    lines = ["by_combo:"]
    for row in rows:
        lines.append(
            "  unit={unit} reference_unit={reference_unit} n={n}".format(
                unit=_text_value(row["unit"]),
                reference_unit=_text_value(row["reference_unit"]),
                n=row["n"],
            )
        )
    return lines


def _item_line(row: dict[str, Any]) -> str:
    return (
        "{id} company={company} period={period} metric={metric} "
        "unit={unit} reference_unit={reference_unit}"
    ).format(
        id=_text_value(row["id"]),
        company=_text_value(row["company"]),
        period=_text_value(row["report_period"]),
        metric=_text_value(row["metric"]),
        unit=_text_value(row["unit"]),
        reference_unit=_text_value(row["reference_unit"]),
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
