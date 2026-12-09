"""Inventory each gold item's tags.

No predictions, no grading, and no network. :func:`collect_list_tags`
walks the loaded JSONL in file order and returns one row per gold item,
including a missing, null, or non-list ``tags``. ``question``,
``source_text``, ``evidence_span``, ``distractors``, ``notes``, and the
reference answer are not copied into the payload. A tag is not invented
from the question text, the notes, or any other field. This is the tag
inventory that ``list-items`` and ``stats`` leave incomplete: neither
prints ``tags`` nor filters them.

- ``data``: display path of the gold file.
- ``summary``:
  - ``n``: loaded item count, before filters.
  - ``n_listed``: rows after filters.
  - ``n_with_tags``: listed rows with at least one non-empty tag string.
  - ``n_without_tags``: the rest of the listed rows. An empty array, or
    an array of only empty strings, is without tags. With ``n_with_tags``
    this partitions ``n_listed``.
  - ``n_tag_occurrences``: tag entries on the listed rows. Duplicates
    inside one item count, and so do empty strings.
  - ``n_distinct_tags``: distinct non-empty tag strings on the listed rows.
  With no filters, ``n == n_listed``.
- ``filters``: ``company``, ``metric``, ``period``, ``id``, ``tag``,
  ``prefix``, and ``kind``. Unset filters are JSON ``null``. Filters are
  ANDed exact matches on the already-normalized fields. A null field does
  not match the strings ``null`` or ``(none)``. ``--tag`` keeps a row
  whose ``tags`` contain that exact string. ``--prefix`` keeps a row if
  any tag equals the prefix or starts with ``prefix + ":"``. ``kind`` is
  one of ``with_tags``, ``missing_tags``, ``boundary``, ``core``, or
  ``calc``. ``boundary`` is a tag equal to ``boundary`` or starting with
  ``boundary:``. ``core`` is a tag equal to ``core``. ``calc`` is a tag
  equal to ``calc`` or starting with ``calc:``.
- ``by_tag``: listed items that contain each distinct tag at least once.
  An item that repeats a tag counts once for that tag. Empty strings are
  a tag when stored. Items with no tags do not add a null bucket. Each
  bucket is ``{"key": <str>, "n": <int>}``, sorted by ``n`` descending,
  then by tag ascending.
- ``by_prefix``: the same item count, grouped by prefix. The prefix is
  the substring before the first ``:`` when the tag contains ``:``, and
  the whole tag otherwise. ``boundary``, ``calc``, and ``core`` are the
  slice labels this histogram is for. Same bucket shape and sort.
- ``items``: one object per listed row, in file order. Keys, in order:
  id, company, ``report_period``, metric, ``tags``, and ``n_tags``.

``id``, ``company``, ``report_period``, and ``metric`` use the same
optional-string rule as ``list-units``: a JSON string is kept, missing or
null is JSON ``null``, and a non-string is normalized with ``str``.
``tags`` is a JSON array in stored order. If ``tags`` is missing, null,
or not a list, the row's ``tags`` is ``[]``. Inside a list, each JSON
string is kept as written, including an empty string. A null element or a
non-string element is not a tag: it is skipped and not stringified.
Duplicate strings inside one item stay duplicated. ``n_tags`` is the
length of that array.

This inventory is not a gate. Missing tags stay in the report and still
exit 0. ``qc`` remains the pass/fail check.

:func:`render_list_tags_text` prints that payload in the compact style
used by ``list-units``. Null text fields print as ``(none)``. An empty
``tags`` array prints as ``(none)``. Tags are comma-separated. A tag is
quoted when it is empty, contains whitespace, ``=``, ``,``, a quote, or
a backslash, or when the text is ``(none)``. Histogram sections are
always printed, including when a section has no buckets. An empty item
list ends with ``no tags``.
"""

from __future__ import annotations

from typing import Any, Optional

KINDS = (
    "with_tags",
    "missing_tags",
    "boundary",
    "core",
    "calc",
)

_FILTER_NAMES = (
    "company",
    "metric",
    "period",
    "id",
    "tag",
    "prefix",
    "kind",
)

_ROW_KEYS = (
    "id",
    "company",
    "report_period",
    "metric",
    "tags",
    "n_tags",
)

_SUMMARY_KEYS = (
    "n",
    "n_listed",
    "n_with_tags",
    "n_without_tags",
    "n_tag_occurrences",
    "n_distinct_tags",
)

_HISTOGRAMS = ("by_tag", "by_prefix")


def collect_list_tags(
    items: list[dict[str, Any]],
    *,
    data_name: str,
    company: Optional[str] = None,
    metric: Optional[str] = None,
    period: Optional[str] = None,
    item_id: Optional[str] = None,
    tag: Optional[str] = None,
    prefix: Optional[str] = None,
    kind: Optional[str] = None,
) -> dict[str, Any]:
    """Build the tag inventory described in the module docstring."""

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
            tag=tag,
            prefix=prefix,
            kind=kind,
        )
    ]
    n_listed = len(rows)
    n_with_tags = sum(1 for row in rows if _has_tags(row))
    distinct: set[str] = set()
    for row in rows:
        for stored in row["tags"]:
            if stored != "":
                distinct.add(stored)
    summary = {
        "n": len(items),
        "n_listed": n_listed,
        "n_with_tags": n_with_tags,
        "n_without_tags": n_listed - n_with_tags,
        "n_tag_occurrences": sum(row["n_tags"] for row in rows),
        "n_distinct_tags": len(distinct),
    }
    return {
        "data": data_name,
        "summary": {key: summary[key] for key in _SUMMARY_KEYS},
        "filters": {
            "company": company,
            "metric": metric,
            "period": period,
            "id": item_id,
            "tag": tag,
            "prefix": prefix,
            "kind": kind,
        },
        "by_tag": _histogram(_tag_keys(rows)),
        "by_prefix": _histogram(_prefix_keys(rows)),
        "items": rows,
    }


def render_list_tags_text(report: dict[str, Any]) -> str:
    """Compact inventory. An empty list ends with ``no tags``."""

    summary = report["summary"]
    lines = [
        (
            "list-tags items={n} listed={n_listed} "
            "with_tags={with_tags} without_tags={without_tags} "
            "tag_occurrences={tag_occurrences} distinct_tags={distinct_tags}"
        ).format(
            n=summary["n"],
            n_listed=summary["n_listed"],
            with_tags=summary["n_with_tags"],
            without_tags=summary["n_without_tags"],
            tag_occurrences=summary["n_tag_occurrences"],
            distinct_tags=summary["n_distinct_tags"],
        )
    ]
    filters = _filter_line(report.get("filters") or {})
    if filters:
        lines.append(filters)
    for name in _HISTOGRAMS:
        lines.extend(_histogram_lines(name, report.get(name) or []))
    items = report.get("items") or []
    if not items:
        lines.append("no tags")
        return "\n".join(lines) + "\n"
    for row in items:
        lines.append(_item_line(row))
    return "\n".join(lines) + "\n"


def _item_row(item: dict[str, Any]) -> dict[str, Any]:
    tags = _tag_list(item.get("tags"))
    row = {
        "id": _optional_str(item.get("id")),
        "company": _optional_str(item.get("company")),
        "report_period": _optional_str(item.get("report_period")),
        "metric": _optional_str(item.get("metric")),
        "tags": tags,
        "n_tags": len(tags),
    }
    return {key: row[key] for key in _ROW_KEYS}


def _tag_list(value: Any) -> list[str]:
    """Stored tag strings, in order. Non-strings are not tags."""

    if not isinstance(value, list):
        return []
    return [element for element in value if isinstance(element, str)]


def _has_tags(row: dict[str, Any]) -> bool:
    """True when the row has at least one non-empty tag string."""

    return any(tag != "" for tag in row["tags"])


def _tag_prefix(tag: str) -> str:
    """Substring before the first ``:``, or the whole tag when it has none."""

    if ":" in tag:
        return tag.split(":", 1)[0]
    return tag


def _has_prefix(tags: list[str], prefix: str) -> bool:
    """True when a tag equals ``prefix`` or starts with ``prefix + ":"``."""

    head = prefix + ":"
    return any(tag == prefix or tag.startswith(head) for tag in tags)


def _tag_keys(rows: list[dict[str, Any]]) -> list[str]:
    """One copy of each tag per item, including an empty string."""

    keys: list[str] = []
    for row in rows:
        seen: set[str] = set()
        for tag in row["tags"]:
            if tag in seen:
                continue
            seen.add(tag)
            keys.append(tag)
    return keys


def _prefix_keys(rows: list[dict[str, Any]]) -> list[str]:
    """One copy of each tag prefix per item."""

    keys: list[str] = []
    for row in rows:
        seen: set[str] = set()
        for tag in row["tags"]:
            prefix = _tag_prefix(tag)
            if prefix in seen:
                continue
            seen.add(prefix)
            keys.append(prefix)
    return keys


def _selected(
    row: dict[str, Any],
    *,
    company: Optional[str],
    metric: Optional[str],
    period: Optional[str],
    item_id: Optional[str],
    tag: Optional[str],
    prefix: Optional[str],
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
    tags = row["tags"]
    if tag is not None and tag not in tags:
        return False
    if prefix is not None and not _has_prefix(tags, prefix):
        return False
    if kind == "with_tags":
        return _has_tags(row)
    if kind == "missing_tags":
        return not _has_tags(row)
    if kind == "boundary":
        return _has_prefix(tags, "boundary")
    if kind == "core":
        return "core" in tags
    if kind == "calc":
        return _has_prefix(tags, "calc")
    return True


def _histogram(keys: list[str]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for key in keys:
        counts[key] = counts.get(key, 0) + 1
    rows = [{"key": key, "n": n} for key, n in counts.items()]
    rows.sort(key=_histogram_sort_key)
    return rows


def _histogram_sort_key(row: dict[str, Any]) -> tuple[int, str]:
    """Count descending, then tag ascending."""

    return (-row["n"], row["key"])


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
        lines.append(f"  {_quote_tag(row['key'])} n={row['n']}")
    return lines


def _item_line(row: dict[str, Any]) -> str:
    return (
        "{id} company={company} period={period} metric={metric} "
        "tags={tags} n_tags={n_tags}"
    ).format(
        id=_text_value(row["id"]),
        company=_text_value(row["company"]),
        period=_text_value(row["report_period"]),
        metric=_text_value(row["metric"]),
        tags=_tags_text(row["tags"]),
        n_tags=row["n_tags"],
    )


def _tags_text(tags: list[str]) -> str:
    """Comma-separated tags. An empty array prints as ``(none)``."""

    if not tags:
        return "(none)"
    return ",".join(_quote_tag(tag) for tag in tags)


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


def _quote_tag(text: str) -> str:
    """Quote a tag so a comma-separated list stays unambiguous."""

    if text == "":
        return '""'
    if (
        any(ch.isspace() for ch in text)
        or "=" in text
        or "," in text
        or '"' in text
        or "\\" in text
        or text == "(none)"
    ):
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return text
