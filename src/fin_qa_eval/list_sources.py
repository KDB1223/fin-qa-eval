"""Inventory distinct gold-set sources.

No predictions, no grading, and no network. :func:`collect_list_sources`
groups the loaded JSONL by ``source_id`` in first-seen file order and
returns one row per source key. A missing, empty, or non-string
``source_id`` is JSON ``null`` and shares one row. ``source_text`` is not
copied into the payload.

- ``data``: display path of the gold file.
- ``summary``:
  - ``n``: loaded item count, before filters.
  - ``n_listed``: source rows after filters.
  - ``n_items``: gold items bound to the listed sources.
  - ``n_consistent``: listed sources whose items share one ``source_text``
    value, as defined below.
  - ``n_inconsistent``: listed sources that are not consistent.
    With ``n_consistent`` this partitions ``n_listed``.
  - ``n_missing_id``: listed sources whose ``source_id`` is JSON ``null``.
  With no filters, ``n_listed`` is the number of distinct source keys and
  ``n_items == n``.
- ``filters``: ``company``, ``period``, ``source``, ``id``, and ``kind``.
  Unset filters are JSON ``null``. Filters are ANDed exact matches on the
  source row, applied after grouping. ``--source`` and ``--id`` both match
  ``source_id``; when both are set, each must match. ``kind`` is one of
  ``consistent``, ``inconsistent``, or ``missing_id``.
- ``sources``: one object per listed source, in first-seen order. Keys, in
  order: ``source_id``, ``company``, ``report_period``, ``source_chars``,
  ``n``, ``n_answerable``, ``n_unanswerable``, and ``consistent``.

``company`` is the company string when every item in the group has the same
non-null company value, otherwise JSON ``null`` (mixed or missing). A
non-string company is normalized with the same ``str`` rule as the other
inventories. ``report_period`` uses that rule. ``consistent`` is true when
every item's ``source_text`` token is equal. A string token is the string
itself, including ``""``. A missing or non-string ``source_text`` is one
shared token, so two missing texts are consistent with each other and with
a non-string, and a missing text and a string are not. ``source_chars`` is
the length of that shared string when the group is consistent and the token
is a string; otherwise ``0``. ``n_answerable`` counts items whose
``reference.answerable is True``, the same rule as ``list-items``,
``list-evidence``, and ``stats``. ``n_unanswerable`` is ``n - n_answerable``.

This inventory is not a gate. Inconsistent texts and missing ids stay in
the report. ``qc`` remains the pass/fail check.

:func:`render_list_sources_text` prints that payload in the compact style
used by ``list-evidence``. Null fields print as ``(none)``. An empty source
list prints ``no sources``.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

KINDS = ("consistent", "inconsistent", "missing_id")

_FILTER_NAMES = ("company", "period", "source", "id", "kind")

_ROW_KEYS = (
    "source_id",
    "company",
    "report_period",
    "source_chars",
    "n",
    "n_answerable",
    "n_unanswerable",
    "consistent",
)

# Missing, null, and every non-string source_text share this token.
_ABSENT_TEXT = object()


def collect_list_sources(
    items: list[dict[str, Any]],
    *,
    data_name: str,
    company: Optional[str] = None,
    period: Optional[str] = None,
    source: Optional[str] = None,
    source_id: Optional[str] = None,
    kind: Optional[str] = None,
) -> dict[str, Any]:
    """Build the source inventory described in the module docstring."""

    if kind is not None and kind not in KINDS:
        raise ValueError(f"unknown kind: {kind}")

    grouped: dict[Optional[str], list[dict[str, Any]]] = {}
    for item in items:
        key = _source_id(item.get("source_id"))
        grouped.setdefault(key, []).append(item)
    rows = [_source_row(key, group) for key, group in grouped.items()]
    listed = [
        row
        for row in rows
        if _selected(
            row,
            company=company,
            period=period,
            source=source,
            source_id=source_id,
            kind=kind,
        )
    ]
    n_consistent = sum(1 for row in listed if row["consistent"])
    return {
        "data": data_name,
        "summary": {
            "n": len(items),
            "n_listed": len(listed),
            "n_items": sum(row["n"] for row in listed),
            "n_consistent": n_consistent,
            "n_inconsistent": len(listed) - n_consistent,
            "n_missing_id": sum(1 for row in listed if row["source_id"] is None),
        },
        "filters": {
            "company": company,
            "period": period,
            "source": source,
            "id": source_id,
            "kind": kind,
        },
        "sources": listed,
    }


def render_list_sources_text(report: dict[str, Any]) -> str:
    """Compact inventory. An empty list ends with ``no sources``."""

    summary = report["summary"]
    lines = [
        (
            "list-sources items={n} listed={n_listed} bound={bound} "
            "consistent={consistent} inconsistent={inconsistent} missing_id={missing_id}"
        ).format(
            n=summary["n"],
            n_listed=summary["n_listed"],
            bound=summary["n_items"],
            consistent=summary["n_consistent"],
            inconsistent=summary["n_inconsistent"],
            missing_id=summary["n_missing_id"],
        )
    ]
    filters = _filter_line(report.get("filters") or {})
    if filters:
        lines.append(filters)
    sources = report.get("sources") or []
    if not sources:
        lines.append("no sources")
        return "\n".join(lines) + "\n"
    for row in sources:
        lines.append(_source_line(row))
    return "\n".join(lines) + "\n"


def _source_row(source_id: Optional[str], group: list[dict[str, Any]]) -> dict[str, Any]:
    tokens = [_text_token(item.get("source_text")) for item in group]
    consistent = all(token == tokens[0] for token in tokens)
    agreed = tokens[0]
    n_answerable = sum(1 for item in group if _is_answerable(item))
    n = len(group)
    row = {
        "source_id": source_id,
        "company": _agreed_label(item.get("company") for item in group),
        "report_period": _agreed_label(item.get("report_period") for item in group),
        "source_chars": len(agreed) if consistent and isinstance(agreed, str) else 0,
        "n": n,
        "n_answerable": n_answerable,
        "n_unanswerable": n - n_answerable,
        "consistent": consistent,
    }
    return {key: row[key] for key in _ROW_KEYS}


def _text_token(value: Any) -> Any:
    """String as itself. Missing and every non-string share one token."""

    if isinstance(value, str):
        return value
    return _ABSENT_TEXT


def _source_id(value: Any) -> Optional[str]:
    """Non-empty string source id, or ``None``."""

    if isinstance(value, str) and value:
        return value
    return None


def _is_answerable(item: dict[str, Any]) -> bool:
    """True only when ``reference.answerable is True``. Same rule as stats."""

    reference = item.get("reference")
    if not isinstance(reference, dict):
        return False
    return reference.get("answerable") is True


def _agreed_label(values: Iterable[Any]) -> Optional[str]:
    """Shared non-null label, or ``None`` when any value is missing or they differ."""

    labels = [_optional_str(value) for value in values]
    if not labels or any(label is None for label in labels):
        return None
    first = labels[0]
    if all(label == first for label in labels):
        return first
    return None


def _selected(
    row: dict[str, Any],
    *,
    company: Optional[str],
    period: Optional[str],
    source: Optional[str],
    source_id: Optional[str],
    kind: Optional[str],
) -> bool:
    if company is not None and row["company"] != company:
        return False
    if period is not None and row["report_period"] != period:
        return False
    if source is not None and row["source_id"] != source:
        return False
    if source_id is not None and row["source_id"] != source_id:
        return False
    if kind == "consistent":
        return bool(row["consistent"])
    if kind == "inconsistent":
        return not row["consistent"]
    if kind == "missing_id":
        return row["source_id"] is None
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


def _source_line(row: dict[str, Any]) -> str:
    return (
        "{source_id} company={company} period={period} "
        "source_chars={source_chars} n={n} answerable={answerable} "
        "unanswerable={unanswerable} consistent={consistent}"
    ).format(
        source_id=_text_value(row["source_id"]),
        company=_text_value(row["company"]),
        period=_text_value(row["report_period"]),
        source_chars=_text_value(row["source_chars"]),
        n=_text_value(row["n"]),
        answerable=_text_value(row["n_answerable"]),
        unanswerable=_text_value(row["n_unanswerable"]),
        consistent=_text_value(row["consistent"]),
    )


def _text_value(value: Any) -> str:
    if value is None:
        return "(none)"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    return _quote(str(value))


def _quote(text: str) -> str:
    if text == "":
        return '""'
    if any(ch.isspace() for ch in text) or "=" in text:
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return text
