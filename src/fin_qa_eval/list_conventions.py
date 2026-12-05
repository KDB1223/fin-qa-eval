"""Inventory each gold item's 口径.

No predictions, no grading, and no network. :func:`collect_list_conventions`
walks the loaded JSONL in file order and returns one row per gold item,
including a missing, null, or non-object ``convention``. ``question``,
``source_text``, ``evidence_span``, ``distractors``, and the reference
answer are not copied into the payload. 口径 is not invented from the
question text or from metric defaults in ``field_conventions.yaml``. This
is the 口径 inventory that ``list-items`` and ``stats`` leave incomplete:
``list-items`` prints 口径 on each row but cannot filter it, and ``stats``
histograms the whole file without a per-item list.

- ``data``: display path of the gold file.
- ``summary``:
  - ``n``: loaded item count, before filters.
  - ``n_listed``: rows after filters.
  - ``n_with_convention``: listed rows whose ``convention`` is a dict.
    An empty dict counts as with-convention.
  - ``n_without_convention``: the rest of the listed rows. With
    ``n_with_convention`` this partitions ``n_listed``. A missing, null,
    or non-dict ``convention`` is without a convention.
  With no filters, ``n == n_listed``.
- ``filters``: ``company``, ``metric``, ``period``, ``id``, ``scope``,
  ``basis``, ``profit_view``, ``tax``, and ``kind``. Unset filters are
  JSON ``null``. Filters are ANDed exact matches. ``kind`` is one of
  ``with_convention``, ``missing_convention``, ``has_profit_view``,
  ``null_profit_view``, ``has_tax``, or ``null_tax``.
- ``by_scope``, ``by_basis``, ``by_profit_view``, and ``by_tax``:
  histograms of the listed rows. Each bucket is
  ``{"key": <str or None>, "n": <int>}``, sorted by ``n`` descending, then
  by key ascending. A missing or null key is JSON ``null`` and sorts as
  empty, the same tie-break as ``stats`` and ``list-distractors``.
- ``by_combo``: distinct 口径 tuples among listed rows. Each entry is
  ``{"scope", "basis", "profit_view", "tax", "n"}`` in that key order.
  Field values use the same optional-string rule as the item rows. Sorted
  by ``n`` descending, then ``scope``, ``basis``, ``profit_view``, and
  ``tax`` ascending, with null sorting as empty.
- ``items``: one object per listed row, in file order. Keys, in order:
  id, company, ``report_period``, metric, ``scope``, ``basis``,
  ``profit_view``, and ``tax``.

``id``, ``company``, ``report_period``, and ``metric`` use the same
optional-string rule as ``list-items`` and ``list-questions``: a JSON
string is kept, missing or null is JSON ``null``, and a non-string is
normalized with ``str``. When ``convention`` is a dict, ``scope``,
``basis``, ``profit_view``, and ``tax`` use that same rule. A legitimate
JSON ``null`` for ``profit_view`` or ``tax`` stays ``null``. When
``convention`` is missing, null, or not a dict, all four fields are JSON
``null``.

``has_profit_view`` and ``has_tax`` keep a non-empty string after that
rule. ``null_profit_view`` and ``null_tax`` are the rest, including ``""``
and a missing convention. A null field matches a string filter only when
the filter is unset; the strings ``null`` and ``(none)`` are not special.

This inventory is not a gate. A missing convention stays in the report and
still exits 0. ``qc`` remains the pass/fail check.

:func:`render_list_conventions_text` prints that payload in the compact
style used by ``list-items``. Null fields print as ``(none)``. Histogram
sections are always printed, including when a section has no buckets. An
empty item list ends with ``no conventions``.
"""

from __future__ import annotations

from typing import Any, Optional

KINDS = (
    "with_convention",
    "missing_convention",
    "has_profit_view",
    "null_profit_view",
    "has_tax",
    "null_tax",
)

_FILTER_NAMES = (
    "company",
    "metric",
    "period",
    "id",
    "scope",
    "basis",
    "profit_view",
    "tax",
    "kind",
)

_ROW_KEYS = (
    "id",
    "company",
    "report_period",
    "metric",
    "scope",
    "basis",
    "profit_view",
    "tax",
)

_SUMMARY_KEYS = (
    "n",
    "n_listed",
    "n_with_convention",
    "n_without_convention",
)

_HISTOGRAMS = ("by_scope", "by_basis", "by_profit_view", "by_tax")


def collect_list_conventions(
    items: list[dict[str, Any]],
    *,
    data_name: str,
    company: Optional[str] = None,
    metric: Optional[str] = None,
    period: Optional[str] = None,
    item_id: Optional[str] = None,
    scope: Optional[str] = None,
    basis: Optional[str] = None,
    profit_view: Optional[str] = None,
    tax: Optional[str] = None,
    kind: Optional[str] = None,
) -> dict[str, Any]:
    """Build the 口径 inventory described in the module docstring."""

    if kind is not None and kind not in KINDS:
        raise ValueError(f"unknown kind: {kind}")

    built = [_item_row(item) for item in items]
    listed = [
        pair
        for pair in built
        if _selected(
            pair[0],
            pair[1],
            company=company,
            metric=metric,
            period=period,
            item_id=item_id,
            scope=scope,
            basis=basis,
            profit_view=profit_view,
            tax=tax,
            kind=kind,
        )
    ]
    rows = [row for row, _has in listed]
    n_with_convention = sum(1 for _row, has in listed if has)
    summary = {
        "n": len(items),
        "n_listed": len(rows),
        "n_with_convention": n_with_convention,
        "n_without_convention": len(rows) - n_with_convention,
    }
    return {
        "data": data_name,
        "summary": {key: summary[key] for key in _SUMMARY_KEYS},
        "filters": {
            "company": company,
            "metric": metric,
            "period": period,
            "id": item_id,
            "scope": scope,
            "basis": basis,
            "profit_view": profit_view,
            "tax": tax,
            "kind": kind,
        },
        "by_scope": _histogram([row["scope"] for row in rows]),
        "by_basis": _histogram([row["basis"] for row in rows]),
        "by_profit_view": _histogram([row["profit_view"] for row in rows]),
        "by_tax": _histogram([row["tax"] for row in rows]),
        "by_combo": _combo_histogram(rows),
        "items": rows,
    }


def render_list_conventions_text(report: dict[str, Any]) -> str:
    """Compact inventory. An empty list ends with ``no conventions``."""

    summary = report["summary"]
    lines = [
        (
            "list-conventions items={n} listed={n_listed} "
            "with_convention={with_convention} without_convention={without_convention}"
        ).format(
            n=summary["n"],
            n_listed=summary["n_listed"],
            with_convention=summary["n_with_convention"],
            without_convention=summary["n_without_convention"],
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
        lines.append("no conventions")
        return "\n".join(lines) + "\n"
    for row in items:
        lines.append(_item_line(row))
    return "\n".join(lines) + "\n"


def _item_row(item: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    convention = item.get("convention")
    has_convention = isinstance(convention, dict)
    if has_convention:
        scope = _optional_str(convention.get("scope"))
        basis = _optional_str(convention.get("basis"))
        profit_view = _optional_str(convention.get("profit_view"))
        tax = _optional_str(convention.get("tax"))
    else:
        scope = basis = profit_view = tax = None
    row = {
        "id": _optional_str(item.get("id")),
        "company": _optional_str(item.get("company")),
        "report_period": _optional_str(item.get("report_period")),
        "metric": _optional_str(item.get("metric")),
        "scope": scope,
        "basis": basis,
        "profit_view": profit_view,
        "tax": tax,
    }
    return {key: row[key] for key in _ROW_KEYS}, has_convention


def _nonempty_str(value: Any) -> bool:
    """True when ``value`` is a string and not ``""``."""

    return isinstance(value, str) and value != ""


def _selected(
    row: dict[str, Any],
    has_convention: bool,
    *,
    company: Optional[str],
    metric: Optional[str],
    period: Optional[str],
    item_id: Optional[str],
    scope: Optional[str],
    basis: Optional[str],
    profit_view: Optional[str],
    tax: Optional[str],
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
    if scope is not None and row["scope"] != scope:
        return False
    if basis is not None and row["basis"] != basis:
        return False
    if profit_view is not None and row["profit_view"] != profit_view:
        return False
    if tax is not None and row["tax"] != tax:
        return False
    if kind == "with_convention":
        return has_convention
    if kind == "missing_convention":
        return not has_convention
    if kind == "has_profit_view":
        return _nonempty_str(row["profit_view"])
    if kind == "null_profit_view":
        return not _nonempty_str(row["profit_view"])
    if kind == "has_tax":
        return _nonempty_str(row["tax"])
    if kind == "null_tax":
        return not _nonempty_str(row["tax"])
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
    counts: dict[tuple[Optional[str], Optional[str], Optional[str], Optional[str]], int] = {}
    for row in rows:
        key = (row["scope"], row["basis"], row["profit_view"], row["tax"])
        counts[key] = counts.get(key, 0) + 1
    combos: list[dict[str, Any]] = []
    for (scope, basis, profit_view, tax), n in counts.items():
        combos.append(
            {
                "scope": scope,
                "basis": basis,
                "profit_view": profit_view,
                "tax": tax,
                "n": n,
            }
        )
    combos.sort(key=_combo_sort_key)
    return combos


def _combo_sort_key(row: dict[str, Any]) -> tuple[int, str, str, str, str]:
    """Count descending, then the four fields ascending. Null sorts as empty."""

    return (
        -row["n"],
        _sort_text(row["scope"]),
        _sort_text(row["basis"]),
        _sort_text(row["profit_view"]),
        _sort_text(row["tax"]),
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
            "  scope={scope} basis={basis} profit_view={profit_view} tax={tax} n={n}".format(
                scope=_text_value(row["scope"]),
                basis=_text_value(row["basis"]),
                profit_view=_text_value(row["profit_view"]),
                tax=_text_value(row["tax"]),
                n=row["n"],
            )
        )
    return lines


def _item_line(row: dict[str, Any]) -> str:
    return (
        "{id} company={company} period={period} metric={metric} "
        "scope={scope} basis={basis} profit_view={profit_view} tax={tax}"
    ).format(
        id=_text_value(row["id"]),
        company=_text_value(row["company"]),
        period=_text_value(row["report_period"]),
        metric=_text_value(row["metric"]),
        scope=_text_value(row["scope"]),
        basis=_text_value(row["basis"]),
        profit_view=_text_value(row["profit_view"]),
        tax=_text_value(row["tax"]),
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
