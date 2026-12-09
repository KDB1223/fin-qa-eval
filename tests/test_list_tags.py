"""Tag inventory. Shipped counts were measured on the eval set."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from fin_qa_eval.cli import main
from fin_qa_eval.list_tags import collect_list_tags, render_list_tags_text
from fin_qa_eval.loader import load_jsonl

_ROW_KEYS = [
    "id",
    "company",
    "report_period",
    "metric",
    "tags",
    "n_tags",
]

_SUMMARY_KEYS = [
    "n",
    "n_listed",
    "n_with_tags",
    "n_without_tags",
    "n_tag_occurrences",
    "n_distinct_tags",
]

_FILTER_KEYS = [
    "company",
    "metric",
    "period",
    "id",
    "tag",
    "prefix",
    "kind",
]

_PAYLOAD_KEYS = [
    "data",
    "summary",
    "filters",
    "by_tag",
    "by_prefix",
    "items",
]

_OPEN_FILTERS = {
    "company": None,
    "metric": None,
    "period": None,
    "id": None,
    "tag": None,
    "prefix": None,
    "kind": None,
}

_SHIPPED_SUMMARY = {
    "n": 38,
    "n_listed": 38,
    "n_with_tags": 38,
    "n_without_tags": 0,
    "n_tag_occurrences": 48,
    "n_distinct_tags": 11,
}

_SHIPPED_HEADER = (
    "list-tags items=38 listed=38 with_tags=38 without_tags=0 "
    "tag_occurrences=48 distinct_tags=11"
)

_SHIPPED_BY_TAG = [
    {"key": "core", "n": 21},
    {"key": "boundary:negative_value", "n": 5},
    {"key": "boundary:scope_distractor", "n": 5},
    {"key": "boundary:unit_conversion", "n": 5},
    {"key": "calc:yoy", "n": 4},
    {"key": "boundary:insufficient_evidence", "n": 3},
    {"key": "bilingual", "n": 1},
    {"key": "boundary:convention_conflict", "n": 1},
    {"key": "boundary:out_of_scope", "n": 1},
    {"key": "boundary:tax_distractor", "n": 1},
    {"key": "boundary:unit_ambiguous", "n": 1},
]

_SHIPPED_BY_PREFIX = [
    {"key": "core", "n": 21},
    {"key": "boundary", "n": 20},
    {"key": "calc", "n": 4},
    {"key": "bilingual", "n": 1},
]

_FIRST = {
    "id": "xlkj-2024q3-revenue",
    "company": "星澜科技",
    "report_period": "2024Q3",
    "metric": "revenue",
    "tags": ["core", "boundary:scope_distractor"],
    "n_tags": 2,
}

_FIRST_LINE = (
    "xlkj-2024q3-revenue company=星澜科技 period=2024Q3 metric=revenue "
    "tags=core,boundary:scope_distractor n_tags=2"
)

_LAST_LINE = (
    "lqwl-2025q1-unit-ambiguous company=岚桥物流 period=2025Q1 metric=net_profit "
    "tags=boundary:unit_ambiguous n_tags=1"
)

_CORE_AND_BOUNDARY = [
    "xlkj-2024q3-revenue",
    "bcyy-2024fy-revenue",
    "bcyy-2024fy-net-profit-yoy",
    "chry-2024h1-revenue",
    "qhne-2024fy-net-profit-yoy",
    "wtjj-2023fy-revenue",
]

_NEGATIVE = [
    "bcyy-2024fy-net-profit-yoy",
    "qhne-2024fy-net-profit-yoy",
    "qhne-2024fy-ocf",
    "qhne-2024fy-ocf-yoy",
    "blsp-2024fy-net-profit-yoy",
]

_CALC = [
    "xlkj-2024q3-revenue-yoy",
    "xlkj-2024q3-ocf-yoy",
    "blsp-2024fy-revenue-yoy",
    "blsp-2024fy-net-profit-yoy",
]

_BANNED = {
    "question",
    "source_text",
    "evidence_span",
    "distractors",
    "notes",
    "reference",
    "value",
    "display",
    "refusal_reason",
}

_SOURCE = "【虚构示例，非真实披露】原文"
_EVIDENCE = "不该打印的跨度"
_DISTRACTOR = "干扰项不该出现"
_DISPLAY = "128.6亿元"
_NOTE = "备注里的 boundary:out_of_scope 不该当标签"
_QUESTION = "甲公司收入是多少？core"

_EMPTY_HISTOGRAMS = "by_tag:\nby_prefix:\n"

_SYNTHETIC_TEXT = """\
list-tags items=12 listed=12 with_tags=8 without_tags=4 tag_occurrences=14 distinct_tags=9
by_tag:
  "" n=2
  core n=2
  "  " n=1
  "a b" n=1
  bilingual n=1
  boundary n=1
  boundary:scope_distractor n=1
  calc:yoy n=1
  core:extra n=1
  "x=y" n=1
by_prefix:
  core n=3
  "" n=2
  boundary n=2
  "  " n=1
  "a b" n=1
  bilingual n=1
  calc n=1
  "x=y" n=1
multi company=甲公司 period=2024Q3 metric=revenue tags=core,boundary:scope_distractor n_tags=2
dup company=乙公司 period=2024FY metric=revenue tags=core,core n_tags=2
blanks company=丙公司 period=2025Q1 metric=net_profit tags="","" n_tags=2
missing company=丁公司 period=2023FY metric=revenue tags=(none) n_tags=0
null-t company=戊公司 period=2022FY metric=revenue tags=(none) n_tags=0
not-list company=己公司 period=2021FY metric=revenue tags=(none) n_tags=0
skipped company=庚公司 period=2020FY metric=net_profit tags=calc:yoy,"" n_tags=2
ws company=辛公司 period=2019FY metric=revenue tags="  " n_tags=1
5 company=7 period=True metric=3.5 tags=boundary n_tags=1
spaced company="甲 公司" period="a=b" metric="net profit" tags="a b","x=y" n_tags=2
core-extra company=壬公司 period=2018FY metric=revenue tags=core:extra n_tags=1
partial company=(none) period=(none) metric=(none) tags=bilingual n_tags=1
"""


def test_shipped_eval_set_lists_tags_in_file_order(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)
    report = collect_list_tags(gold, data_name="data/samples/eval_set.jsonl")
    assert list(report) == _PAYLOAD_KEYS
    assert list(report["summary"]) == _SUMMARY_KEYS
    assert report["summary"] == _SHIPPED_SUMMARY
    assert report["summary"] == _measure(gold)
    assert report["filters"] == _OPEN_FILTERS
    assert list(report["filters"]) == _FILTER_KEYS
    assert [row["id"] for row in report["items"]] == [item["id"] for item in gold]
    _assert_partition(report["summary"])
    assert report["summary"]["n"] == report["summary"]["n_listed"]
    assert report["by_tag"] == _SHIPPED_BY_TAG
    assert report["by_prefix"] == _SHIPPED_BY_PREFIX
    assert report["by_tag"] == _measure_histogram(gold, prefix=False)
    assert report["by_prefix"] == _measure_histogram(gold, prefix=True)
    assert sum(bucket["n"] for bucket in report["by_tag"]) == 48
    assert sum(bucket["n"] for bucket in report["by_prefix"]) == 46
    for bucket in report["by_tag"] + report["by_prefix"]:
        assert list(bucket) == ["key", "n"]
        assert isinstance(bucket["key"], str) and bucket["key"] != ""

    multi = 0
    for row, item in zip(report["items"], gold):
        assert list(row) == _ROW_KEYS
        assert _BANNED.isdisjoint(row)
        assert row["id"] == item["id"]
        assert row["company"] == item["company"]
        assert row["report_period"] == item["report_period"]
        assert row["metric"] == item["metric"]
        assert row["tags"] == item["tags"]
        assert row["n_tags"] == len(item["tags"])
        assert len(row["tags"]) == len(set(row["tags"]))
        assert row["n_tags"] >= 1
        if row["n_tags"] > 1:
            multi += 1
    assert multi == 10
    assert report["items"][0] == _FIRST
    assert report["items"][-1]["id"] == "lqwl-2025q1-unit-ambiguous"
    assert report["items"][-1]["tags"] == ["boundary:unit_ambiguous"]
    boundary_ids = [
        row["id"]
        for row in report["items"]
        if any(tag == "boundary" or tag.startswith("boundary:") for tag in row["tags"])
    ]
    assert len(boundary_ids) == 20
    assert sum(1 for row in report["items"] if "core" in row["tags"]) == 21
    assert sum(
        1
        for row in report["items"]
        if any(tag == "calc" or tag.startswith("calc:") for tag in row["tags"])
    ) == 4

    text = render_list_tags_text(report)
    lines = text.splitlines()
    assert lines[0] == _SHIPPED_HEADER
    assert "filters " not in text
    assert "None" not in text
    assert "【虚构示例" not in text
    assert _DISPLAY not in text
    assert "128.6" not in text
    assert "question=" not in text
    assert "source_text=" not in text
    assert "evidence_span=" not in text
    assert "distractors=" not in text
    assert "notes=" not in text
    assert "reference=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert len(lines) == 56
    assert lines[1:18] == [
        "by_tag:",
        "  core n=21",
        "  boundary:negative_value n=5",
        "  boundary:scope_distractor n=5",
        "  boundary:unit_conversion n=5",
        "  calc:yoy n=4",
        "  boundary:insufficient_evidence n=3",
        "  bilingual n=1",
        "  boundary:convention_conflict n=1",
        "  boundary:out_of_scope n=1",
        "  boundary:tax_distractor n=1",
        "  boundary:unit_ambiguous n=1",
        "by_prefix:",
        "  core n=21",
        "  boundary n=20",
        "  calc n=4",
        "  bilingual n=1",
    ]
    assert lines[18] == _FIRST_LINE
    assert lines[-1] == _LAST_LINE
    assert [line.split(" ", 1)[0] for line in lines[18:]] == [item["id"] for item in gold]
    _assert_gold_text_omits_payload(text, gold)


def test_json_format_matches_collector(repo_root: Path, gold_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(repo_root)
    code, raw = _run(["list-tags", "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    assert raw.startswith("{\n  \"data\"")
    assert "None" not in raw
    assert "【虚构示例" not in raw
    assert _DISPLAY not in raw
    assert "128.6" not in raw
    _assert_json_omits_banned_keys(raw)
    payload = json.loads(raw)
    expected = collect_list_tags(
        load_jsonl(gold_path),
        data_name="data/samples/eval_set.jsonl",
    )
    assert payload == expected
    assert payload["data"] == "data/samples/eval_set.jsonl"
    assert list(payload) == _PAYLOAD_KEYS
    assert list(payload["summary"]) == _SUMMARY_KEYS
    assert payload["summary"] == _SHIPPED_SUMMARY
    assert list(payload["filters"]) == _FILTER_KEYS
    assert payload["by_tag"] == _SHIPPED_BY_TAG
    assert payload["by_prefix"] == _SHIPPED_BY_PREFIX
    assert len(payload["items"]) == 38
    assert list(payload["items"][0]) == _ROW_KEYS
    assert payload["items"][0] == _FIRST
    assert "星澜科技" in raw
    assert "母公司营业收入86.2亿元是合并口径的干扰项" not in raw


def test_filters_are_exact_and_anded(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--company", "星澜科技"]
    )
    assert code == 0
    company = json.loads(raw)
    assert company["summary"]["n"] == 38
    assert company["summary"]["n_listed"] == 6
    assert company["summary"]["n_with_tags"] == 6
    assert company["summary"]["n_without_tags"] == 0
    assert company["summary"]["n_tag_occurrences"] == 7
    assert company["summary"]["n_distinct_tags"] == 4
    _assert_partition(company["summary"])
    assert [row["id"] for row in company["items"]] == [
        item["id"] for item in gold if item["company"] == "星澜科技"
    ]
    assert company["filters"]["company"] == "星澜科技"
    assert company["by_tag"] == [
        {"key": "core", "n": 3},
        {"key": "calc:yoy", "n": 2},
        {"key": "boundary:insufficient_evidence", "n": 1},
        {"key": "boundary:scope_distractor", "n": 1},
    ]
    assert company["by_prefix"] == [
        {"key": "core", "n": 3},
        {"key": "boundary", "n": 2},
        {"key": "calc", "n": 2},
    ]

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--metric", "revenue"]
    )
    assert code == 0
    metric = json.loads(raw)
    assert [row["id"] for row in metric["items"]] == [
        item["id"] for item in gold if item["metric"] == "revenue"
    ]
    assert metric["summary"]["n_listed"] == 11
    assert metric["filters"]["metric"] == "revenue"
    assert metric["summary"]["n"] == 38

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--period", "2024Q3"]
    )
    assert code == 0
    period = json.loads(raw)
    assert [row["id"] for row in period["items"]] == [
        item["id"] for item in gold if item["report_period"] == "2024Q3"
    ]
    assert period["summary"]["n_listed"] == 9
    assert period["filters"]["period"] == "2024Q3"

    code, raw = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--id",
            "xlkj-2024q3-revenue",
        ]
    )
    assert code == 0
    one = json.loads(raw)
    assert [row["id"] for row in one["items"]] == ["xlkj-2024q3-revenue"]
    assert one["summary"]["n"] == 38
    assert one["summary"]["n_listed"] == 1
    assert one["summary"]["n_tag_occurrences"] == 2
    assert one["summary"]["n_distinct_tags"] == 2
    assert one["filters"]["id"] == "xlkj-2024q3-revenue"
    assert one["items"][0] == _FIRST
    assert one["by_tag"] == [
        {"key": "boundary:scope_distractor", "n": 1},
        {"key": "core", "n": 1},
    ]
    assert one["by_prefix"] == [
        {"key": "boundary", "n": 1},
        {"key": "core", "n": 1},
    ]

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--tag", "core"]
    )
    assert code == 0
    core = json.loads(raw)
    assert core["summary"]["n_listed"] == 21
    assert core["summary"]["n_with_tags"] == 21
    assert core["filters"]["tag"] == "core"
    assert all("core" in row["tags"] for row in core["items"])
    assert "xlkj-2024q3-revenue-yoy" not in [row["id"] for row in core["items"]]

    code, raw = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--tag",
            "boundary:negative_value",
        ]
    )
    assert code == 0
    negative = json.loads(raw)
    assert [row["id"] for row in negative["items"]] == _NEGATIVE
    assert negative["summary"]["n_listed"] == 5
    assert negative["filters"]["tag"] == "boundary:negative_value"

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--tag", "boundary"]
    )
    assert code == 0
    exact_boundary = json.loads(raw)
    assert exact_boundary["summary"]["n_listed"] == 0
    assert exact_boundary["items"] == []
    assert exact_boundary["by_tag"] == []
    assert exact_boundary["by_prefix"] == []
    assert exact_boundary["filters"]["tag"] == "boundary"

    code, text = _run(["list-tags", "--data", str(gold_path), "--tag", "boundary"])
    assert code == 0
    assert text == (
        "list-tags items=38 listed=0 with_tags=0 without_tags=0 "
        "tag_occurrences=0 distinct_tags=0\n"
        "filters tag=boundary\n"
        + _EMPTY_HISTOGRAMS
        + "no tags\n"
    )

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--prefix", "boundary"]
    )
    assert code == 0
    boundary = json.loads(raw)
    assert boundary["summary"]["n_listed"] == 20
    assert boundary["summary"]["n_with_tags"] == 20
    assert boundary["filters"]["prefix"] == "boundary"
    assert {row["id"] for row in boundary["items"]} == set(
        item["id"]
        for item in gold
        if any(
            tag == "boundary" or tag.startswith("boundary:") for tag in item["tags"]
        )
    )
    assert "bcyy-2024fy-parent-np" in [row["id"] for row in boundary["items"]]
    assert "qhne-2024fy-ocf-yoy" in [row["id"] for row in boundary["items"]]

    code, raw = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--prefix",
            "boundary:scope",
        ]
    )
    assert code == 0
    short_prefix = json.loads(raw)
    assert short_prefix["summary"]["n_listed"] == 0
    assert short_prefix["items"] == []

    code, raw = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--prefix",
            "boundary:scope_distractor",
        ]
    )
    assert code == 0
    exact_prefix = json.loads(raw)
    assert exact_prefix["summary"]["n_listed"] == 5
    assert all(
        "boundary:scope_distractor" in row["tags"] for row in exact_prefix["items"]
    )

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--kind", "with_tags"]
    )
    assert code == 0
    present = json.loads(raw)
    assert present["summary"]["n_listed"] == 38
    assert present["summary"]["n_with_tags"] == 38
    assert present["summary"]["n_without_tags"] == 0
    assert present["filters"]["kind"] == "with_tags"

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--kind", "missing_tags"]
    )
    assert code == 0
    missing = json.loads(raw)
    assert missing["summary"]["n"] == 38
    assert missing["summary"]["n_listed"] == 0
    assert missing["items"] == []
    assert missing["by_tag"] == []
    assert missing["by_prefix"] == []
    assert missing["filters"]["kind"] == "missing_tags"

    code, text = _run(["list-tags", "--data", str(gold_path), "--kind", "missing_tags"])
    assert code == 0
    assert text == (
        "list-tags items=38 listed=0 with_tags=0 without_tags=0 "
        "tag_occurrences=0 distinct_tags=0\n"
        "filters kind=missing_tags\n"
        + _EMPTY_HISTOGRAMS
        + "no tags\n"
    )

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--kind", "boundary"]
    )
    assert code == 0
    kind_boundary = json.loads(raw)
    assert kind_boundary["summary"]["n_listed"] == 20
    assert kind_boundary["filters"]["kind"] == "boundary"
    assert [row["id"] for row in kind_boundary["items"]] == [
        row["id"] for row in boundary["items"]
    ]

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--kind", "core"]
    )
    assert code == 0
    kind_core = json.loads(raw)
    assert kind_core["summary"]["n_listed"] == 21
    assert [row["id"] for row in kind_core["items"]] == [row["id"] for row in core["items"]]
    assert kind_core["filters"]["kind"] == "core"

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--kind", "calc"]
    )
    assert code == 0
    kind_calc = json.loads(raw)
    assert [row["id"] for row in kind_calc["items"]] == _CALC
    assert kind_calc["summary"]["n_listed"] == 4
    assert kind_calc["summary"]["n_tag_occurrences"] == 5
    assert kind_calc["by_prefix"] == [
        {"key": "calc", "n": 4},
        {"key": "boundary", "n": 1},
    ]
    assert kind_calc["filters"]["kind"] == "calc"

    code, raw = _run(
        ["list-tags", "--data", str(gold_path), "--format", "json", "--tag", "null"]
    )
    assert code == 0
    string_null = json.loads(raw)
    assert string_null["summary"]["n_listed"] == 0
    assert string_null["items"] == []
    assert string_null["filters"]["tag"] == "null"

    code, text = _run(
        ["list-tags", "--data", str(gold_path), "--prefix", "(none)", "--tag", "core"]
    )
    assert code == 0
    assert "listed=0" in text
    assert text.endswith("no tags\n")
    assert "xlkj-2024q3-revenue" not in text

    code, raw = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--company",
            "星澜科技",
            "--metric",
            "revenue",
            "--period",
            "2024Q3",
            "--id",
            "xlkj-2024q3-revenue",
            "--tag",
            "core",
            "--prefix",
            "boundary",
            "--kind",
            "core",
        ]
    )
    assert code == 0
    combined = json.loads(raw)
    assert [row["id"] for row in combined["items"]] == ["xlkj-2024q3-revenue"]
    assert combined["summary"]["n_listed"] == 1
    assert combined["summary"]["n_tag_occurrences"] == 2
    assert combined["filters"] == {
        "company": "星澜科技",
        "metric": "revenue",
        "period": "2024Q3",
        "id": "xlkj-2024q3-revenue",
        "tag": "core",
        "prefix": "boundary",
        "kind": "core",
    }
    assert list(combined["filters"]) == _FILTER_KEYS

    code, raw = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--tag",
            "core",
            "--prefix",
            "boundary",
        ]
    )
    assert code == 0
    both = json.loads(raw)
    assert [row["id"] for row in both["items"]] == _CORE_AND_BOUNDARY
    assert both["summary"]["n_listed"] == 6

    code, text = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--company",
            "星澜科技",
            "--tag",
            "core",
            "--kind",
            "boundary",
        ]
    )
    assert code == 0
    assert text.startswith(
        "list-tags items=38 listed=1 with_tags=1 without_tags=0 "
        "tag_occurrences=2 distinct_tags=2\n"
    )
    assert "filters company=星澜科技 tag=core kind=boundary\n" in text
    assert "xlkj-2024q3-revenue " in text
    assert "xlkj-2024q3-net-profit " not in text

    code, text = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--company",
            "星澜科技",
            "--tag",
            "no-such-tag",
        ]
    )
    assert code == 0
    assert text == (
        "list-tags items=38 listed=0 with_tags=0 without_tags=0 "
        "tag_occurrences=0 distinct_tags=0\n"
        "filters company=星澜科技 tag=no-such-tag\n"
        + _EMPTY_HISTOGRAMS
        + "no tags\n"
    )

    code, text = _run(["list-tags", "--data", str(gold_path), "--company", "星澜"])
    assert code == 0
    assert "listed=0" in text
    assert "filters company=星澜\n" in text
    assert text.endswith("no tags\n")
    assert "xlkj-2024q3-revenue" not in text

    code, raw = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--company",
            "不存在公司",
            "--metric",
            "not-a-metric",
            "--period",
            "1999Q1",
            "--id",
            "missing-id",
            "--tag",
            "no-tag",
            "--prefix",
            "no-prefix",
            "--kind",
            "with_tags",
        ]
    )
    assert code == 0
    empty = json.loads(raw)
    assert empty["summary"]["n"] == 38
    assert empty["summary"]["n_listed"] == 0
    assert empty["summary"]["n_with_tags"] == 0
    assert empty["summary"]["n_without_tags"] == 0
    assert empty["summary"]["n_tag_occurrences"] == 0
    assert empty["summary"]["n_distinct_tags"] == 0
    assert empty["items"] == []
    assert empty["by_tag"] == []
    assert empty["by_prefix"] == []
    assert "None" not in raw

    code, text = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--company",
            "no such co",
            "--tag",
            "a=b",
        ]
    )
    assert code == 0
    assert text == (
        "list-tags items=38 listed=0 with_tags=0 without_tags=0 "
        "tag_occurrences=0 distinct_tags=0\n"
        'filters company="no such co" tag="a=b"\n'
        + _EMPTY_HISTOGRAMS
        + "no tags\n"
    )
    assert not text.endswith("\n\n")


def test_schema_flag_is_accepted_and_unused(tmp_path: Path, gold_path: Path, monkeypatch) -> None:
    def fail_schema(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-tags must not load the schema")

    monkeypatch.setattr("fin_qa_eval.cli.load_schema", fail_schema)
    code, text = _run(
        [
            "list-tags",
            "--data",
            str(gold_path),
            "--schema",
            str(tmp_path / "no-such-schema.json"),
        ]
    )
    assert code == 0
    assert text.startswith(_SHIPPED_HEADER + "\n")
    assert _FIRST_LINE in text


def test_missing_data_file_exits_2(tmp_path: Path, capsys) -> None:
    code = main(["list-tags", "--data", str(tmp_path / "missing.jsonl")])
    assert code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")

    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json}\n", encoding="utf-8")
    assert main(["list-tags", "--data", str(bad)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")


def test_empty_file_prints_no_tags(tmp_path: Path) -> None:
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    code, text = _run(["list-tags", "--data", str(path)])
    assert code == 0
    assert text == (
        "list-tags items=0 listed=0 with_tags=0 without_tags=0 "
        "tag_occurrences=0 distinct_tags=0\n"
        + _EMPTY_HISTOGRAMS
        + "no tags\n"
    )

    code, raw = _run(["list-tags", "--data", str(path), "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    payload = json.loads(raw)
    assert payload["summary"] == {
        "n": 0,
        "n_listed": 0,
        "n_with_tags": 0,
        "n_without_tags": 0,
        "n_tag_occurrences": 0,
        "n_distinct_tags": 0,
    }
    assert payload["items"] == []
    assert payload["by_tag"] == []
    assert payload["by_prefix"] == []
    assert payload["filters"] == _OPEN_FILTERS
    assert list(payload) == _PAYLOAD_KEYS


def test_missing_null_non_list_and_skipped_tag_entries(tmp_path: Path) -> None:
    path = tmp_path / "tiny.jsonl"
    rows = _synthetic_rows()
    path.write_text(
        "# comment\n\n" + "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    assert len(rows) == 12

    code, text = _run(["list-tags", "--data", str(path)])
    assert code == 0
    assert text == _SYNTHETIC_TEXT
    assert "None" not in text
    assert "【虚构示例" not in text
    assert _QUESTION not in text
    assert _NOTE not in text
    assert "不该当标签" not in text
    assert _EVIDENCE not in text
    assert _DISTRACTOR not in text
    assert _DISPLAY not in text
    assert "128.6" not in text
    assert "question=" not in text
    assert "source_text=" not in text
    assert "evidence_span=" not in text
    assert "distractors=" not in text
    assert "notes=" not in text
    assert "reference=" not in text
    assert "display=" not in text
    assert "value=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert text.index("multi ") < text.index("dup ") < text.index("partial ")

    code, raw = _run(["list-tags", "--data", str(path), "--format", "json"])
    assert code == 0
    assert "None" not in raw
    assert "【虚构示例" not in raw
    assert _QUESTION not in raw
    assert _NOTE not in raw
    assert _EVIDENCE not in raw
    assert _DISTRACTOR not in raw
    assert _DISPLAY not in raw
    assert "128.6" not in raw
    _assert_json_omits_banned_keys(raw)
    payload = json.loads(raw)
    assert payload["data"].endswith("tiny.jsonl")
    assert list(payload) == _PAYLOAD_KEYS
    assert list(payload["summary"]) == _SUMMARY_KEYS
    assert payload["summary"] == {
        "n": 12,
        "n_listed": 12,
        "n_with_tags": 8,
        "n_without_tags": 4,
        "n_tag_occurrences": 14,
        "n_distinct_tags": 9,
    }
    _assert_partition(payload["summary"])
    assert payload["filters"] == _OPEN_FILTERS
    by_id = {row["id"]: row for row in payload["items"]}
    assert list(by_id) == [
        "multi",
        "dup",
        "blanks",
        "missing",
        "null-t",
        "not-list",
        "skipped",
        "ws",
        "5",
        "spaced",
        "core-extra",
        "partial",
    ]
    for row in payload["items"]:
        assert list(row) == _ROW_KEYS
        assert _BANNED.isdisjoint(row)
    assert by_id["multi"]["tags"] == ["core", "boundary:scope_distractor"]
    assert by_id["multi"]["n_tags"] == 2
    assert by_id["dup"]["tags"] == ["core", "core"]
    assert by_id["dup"]["n_tags"] == 2
    assert by_id["blanks"]["tags"] == ["", ""]
    assert by_id["blanks"]["n_tags"] == 2
    for missing_id in ("missing", "null-t", "not-list"):
        assert by_id[missing_id]["tags"] == []
        assert by_id[missing_id]["n_tags"] == 0
    assert by_id["skipped"]["tags"] == ["calc:yoy", ""]
    assert "True" not in by_id["skipped"]["tags"]
    assert "1" not in by_id["skipped"]["tags"]
    assert "None" not in by_id["skipped"]["tags"]
    assert by_id["ws"]["tags"] == ["  "]
    assert by_id["5"]["company"] == "7"
    assert by_id["5"]["report_period"] == "True"
    assert by_id["5"]["metric"] == "3.5"
    assert by_id["5"]["tags"] == ["boundary"]
    assert by_id["spaced"]["company"] == "甲 公司"
    assert by_id["spaced"]["tags"] == ["a b", "x=y"]
    assert by_id["core-extra"]["tags"] == ["core:extra"]
    assert by_id["partial"]["company"] is None
    assert by_id["partial"]["report_period"] is None
    assert by_id["partial"]["metric"] is None
    assert by_id["partial"]["tags"] == ["bilingual"]
    core_bucket = next(bucket for bucket in payload["by_tag"] if bucket["key"] == "core")
    assert core_bucket["n"] == 2
    assert payload["by_prefix"][0] == {"key": "core", "n": 3}

    code, raw = _run(
        [
            "list-tags",
            "--data",
            str(path),
            "--format",
            "json",
            "--company",
            "甲公司",
            "--metric",
            "revenue",
            "--period",
            "2024Q3",
            "--id",
            "multi",
            "--tag",
            "core",
            "--prefix",
            "boundary",
            "--kind",
            "with_tags",
        ]
    )
    assert code == 0
    kept = json.loads(raw)
    assert [row["id"] for row in kept["items"]] == ["multi"]
    assert kept["summary"]["n"] == 12
    assert kept["summary"]["n_listed"] == 1
    assert kept["summary"]["n_tag_occurrences"] == 2
    assert kept["filters"] == {
        "company": "甲公司",
        "metric": "revenue",
        "period": "2024Q3",
        "id": "multi",
        "tag": "core",
        "prefix": "boundary",
        "kind": "with_tags",
    }

    code, raw = _run(
        ["list-tags", "--data", str(path), "--format", "json", "--kind", "missing_tags"]
    )
    assert code == 0
    missing = json.loads(raw)
    assert [row["id"] for row in missing["items"]] == ["blanks", "missing", "null-t", "not-list"]
    assert missing["summary"]["n_listed"] == 4
    assert missing["summary"]["n_with_tags"] == 0
    assert missing["summary"]["n_tag_occurrences"] == 2

    code, text = _run(["list-tags", "--data", str(path), "--kind", "missing_tags"])
    assert code == 0
    assert "blanks " in text
    assert "not-list " in text
    assert "multi " not in text
    assert not text.endswith("no tags\n")

    code, raw = _run(
        ["list-tags", "--data", str(path), "--format", "json", "--kind", "with_tags"]
    )
    assert code == 0
    with_tags = json.loads(raw)
    assert "blanks" not in [row["id"] for row in with_tags["items"]]
    assert "ws" in [row["id"] for row in with_tags["items"]]
    assert with_tags["summary"]["n_listed"] == 8

    code, raw = _run(
        ["list-tags", "--data", str(path), "--format", "json", "--kind", "boundary"]
    )
    assert code == 0
    boundary = json.loads(raw)
    assert [row["id"] for row in boundary["items"]] == ["multi", "5"]

    code, raw = _run(
        ["list-tags", "--data", str(path), "--format", "json", "--kind", "core"]
    )
    assert code == 0
    core = json.loads(raw)
    assert [row["id"] for row in core["items"]] == ["multi", "dup"]
    assert "core-extra" not in [row["id"] for row in core["items"]]

    code, raw = _run(
        ["list-tags", "--data", str(path), "--format", "json", "--prefix", "core"]
    )
    assert code == 0
    prefix_core = json.loads(raw)
    assert [row["id"] for row in prefix_core["items"]] == ["multi", "dup", "core-extra"]

    code, raw = _run(
        ["list-tags", "--data", str(path), "--format", "json", "--kind", "calc"]
    )
    assert code == 0
    calc = json.loads(raw)
    assert [row["id"] for row in calc["items"]] == ["skipped"]

    code, raw = _run(
        ["list-tags", "--data", str(path), "--format", "json", "--tag", "core"]
    )
    assert code == 0
    tag_core = json.loads(raw)
    assert [row["id"] for row in tag_core["items"]] == ["multi", "dup"]
    assert "not-list" not in [row["id"] for row in tag_core["items"]]
    assert "core-extra" not in [row["id"] for row in tag_core["items"]]

    code, raw = _run(["list-tags", "--data", str(path), "--format", "json", "--tag", ""])
    assert code == 0
    blanks = json.loads(raw)
    assert [row["id"] for row in blanks["items"]] == ["blanks", "skipped"]

    code, raw = _run(["list-tags", "--data", str(path), "--format", "json", "--prefix", ""])
    assert code == 0
    empty_prefix = json.loads(raw)
    assert [row["id"] for row in empty_prefix["items"]] == ["blanks", "skipped"]

    code, raw = _run(
        ["list-tags", "--data", str(path), "--format", "json", "--tag", "1"]
    )
    assert code == 0
    assert json.loads(raw)["items"] == []

    code, raw = _run(
        ["list-tags", "--data", str(path), "--format", "json", "--tag", "True"]
    )
    assert code == 0
    assert json.loads(raw)["items"] == []

    code, raw = _run(
        [
            "list-tags",
            "--data",
            str(path),
            "--format",
            "json",
            "--company",
            "乙公司",
            "--kind",
            "boundary",
        ]
    )
    assert code == 0
    missed = json.loads(raw)
    assert missed["items"] == []
    assert missed["summary"]["n_listed"] == 0
    assert missed["summary"]["n"] == 12

    code, text = _run(
        ["list-tags", "--data", str(path), "--company", "乙公司", "--kind", "boundary"]
    )
    assert code == 0
    assert text.endswith("no tags\n")
    assert "listed=0" in text

    code, text = _run(
        [
            "list-tags",
            "--data",
            str(path),
            "--company",
            "甲 公司",
            "--period",
            "a=b",
            "--metric",
            "net profit",
            "--tag",
            "a b",
        ]
    )
    assert code == 0
    assert text.startswith(
        "list-tags items=12 listed=1 with_tags=1 without_tags=0 "
        "tag_occurrences=2 distinct_tags=2\n"
    )
    assert (
        'filters company="甲 公司" metric="net profit" period="a=b" tag="a b"\n'
    ) in text
    assert text.endswith(
        'spaced company="甲 公司" period="a=b" metric="net profit" '
        'tags="a b","x=y" n_tags=2\n'
    )

    code, text = _run(["list-tags", "--data", str(path), "--company", "甲"])
    assert code == 0
    assert "listed=0" in text
    assert text.endswith("no tags\n")
    assert "multi " not in text


def test_histogram_sorting_and_prefix_rules() -> None:
    report = collect_list_tags(
        [
            {"id": "b1", "tags": ["b", "b"]},
            {"id": "b2", "tags": ["b", "a"]},
            {"id": "a1", "tags": ["a:b:c"]},
            {"id": "lead", "tags": [":lead", ""]},
            {"id": "bare", "tags": ["boundary", "calc"]},
            {"id": "near", "tags": ["boundary-x", "core:boundary", "calc:yoy"]},
            {"id": "empty", "tags": []},
            {"id": "blank", "tags": ["", ""]},
            {"id": "comma", "tags": ["a,b", "(none)", 'say "hi"', "p\\q"]},
        ],
        data_name="mem",
    )
    assert report["summary"] == {
        "n": 9,
        "n_listed": 9,
        "n_with_tags": 7,
        "n_without_tags": 2,
        "n_tag_occurrences": 18,
        "n_distinct_tags": 13,
    }
    _assert_partition(report["summary"])
    assert report["by_tag"] == [
        {"key": "", "n": 2},
        {"key": "b", "n": 2},
        {"key": "(none)", "n": 1},
        {"key": ":lead", "n": 1},
        {"key": "a", "n": 1},
        {"key": "a,b", "n": 1},
        {"key": "a:b:c", "n": 1},
        {"key": "boundary", "n": 1},
        {"key": "boundary-x", "n": 1},
        {"key": "calc", "n": 1},
        {"key": "calc:yoy", "n": 1},
        {"key": "core:boundary", "n": 1},
        {"key": "p\\q", "n": 1},
        {"key": 'say "hi"', "n": 1},
    ]
    assert report["by_prefix"] == [
        {"key": "", "n": 2},
        {"key": "a", "n": 2},
        {"key": "b", "n": 2},
        {"key": "calc", "n": 2},
        {"key": "(none)", "n": 1},
        {"key": "a,b", "n": 1},
        {"key": "boundary", "n": 1},
        {"key": "boundary-x", "n": 1},
        {"key": "core", "n": 1},
        {"key": "p\\q", "n": 1},
        {"key": 'say "hi"', "n": 1},
    ]
    assert report["items"][0]["tags"] == ["b", "b"]
    assert report["items"][0]["n_tags"] == 2
    assert next(bucket["n"] for bucket in report["by_tag"] if bucket["key"] == "b") == 2
    text = render_list_tags_text(report)
    assert 'by_tag:\n  "" n=' in text
    assert 'tags="a,b","(none)","say \\"hi\\"","p\\\\q"' in text
    assert "empty " in text
    assert "tags=(none)" in text
    core = collect_list_tags(
        [
            {"id": "exact", "tags": ["core"]},
            {"id": "extra", "tags": ["core:extra"]},
            {"id": "word", "tags": ["core-extra"]},
        ],
        data_name="mem",
        kind="core",
    )
    assert [row["id"] for row in core["items"]] == ["exact"]
    prefixed = collect_list_tags(
        [
            {"id": "exact", "tags": ["core"]},
            {"id": "extra", "tags": ["core:extra"]},
            {"id": "word", "tags": ["core-extra"]},
        ],
        data_name="mem",
        prefix="core",
    )
    assert [row["id"] for row in prefixed["items"]] == ["exact", "extra"]
    boundary = collect_list_tags(
        [
            {"id": "bare", "tags": ["boundary"]},
            {"id": "sliced", "tags": ["boundary:x"]},
            {"id": "colon", "tags": ["boundary:"]},
            {"id": "near", "tags": ["boundary-x"]},
            {"id": "other", "tags": ["core:boundary"]},
        ],
        data_name="mem",
        kind="boundary",
    )
    assert [row["id"] for row in boundary["items"]] == ["bare", "sliced", "colon"]


def test_normalization_does_not_invent_tags() -> None:
    report = collect_list_tags(
        [
            {
                "id": 5,
                "company": None,
                "report_period": 2024,
                "metric": True,
                "question": "收入是128.6亿元吗？",
                "notes": "boundary:out_of_scope",
                "tags": "core",
            },
            {"id": "float-id", "company": 1.5, "tags": {"core": True}},
            {"id": "num", "tags": 1},
            {"id": "skipped", "tags": [None, True, False, 1, 1.5, {"a": "core"}, ["core"], "kept"]},
            {"id": "same", "tags": ["kept", "kept"]},
            {},
        ],
        data_name="mem",
    )
    assert report["summary"]["n"] == 6
    assert report["summary"]["n_with_tags"] == 2
    assert report["summary"]["n_without_tags"] == 4
    assert report["summary"]["n_tag_occurrences"] == 3
    assert report["summary"]["n_distinct_tags"] == 1
    _assert_partition(report["summary"])
    by_id = {row["id"]: row for row in report["items"]}
    assert list(by_id) == ["5", "float-id", "num", "skipped", "same", None]
    assert by_id["5"]["company"] is None
    assert by_id["5"]["report_period"] == "2024"
    assert by_id["5"]["metric"] == "True"
    assert by_id["5"]["tags"] == []
    assert by_id["float-id"]["company"] == "1.5"
    assert by_id["float-id"]["tags"] == []
    assert by_id["num"]["tags"] == []
    assert by_id["skipped"]["tags"] == ["kept"]
    assert by_id["same"]["tags"] == ["kept", "kept"]
    assert by_id["same"]["n_tags"] == 2
    assert by_id[None]["tags"] == []
    assert report["by_tag"] == [{"key": "kept", "n": 2}]
    assert report["by_prefix"] == [{"key": "kept", "n": 2}]
    text = render_list_tags_text(report)
    assert "128.6" not in text
    assert "收入是" not in text
    assert "boundary:out_of_scope" not in text
    assert "tags=(none)" in text
    assert "company=1.5" in text
    assert "metric=True" in text
    assert "metric=true" not in text
    assert "tags=kept,kept" in text


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown kind"):
        collect_list_tags([], data_name="x", kind="nope")

    with pytest.raises(SystemExit) as exc:
        main(["list-tags", "--kind", "nope"])
    assert exc.value.code == 2


def test_list_tags_writes_nothing_and_needs_no_pred(
    tmp_path: Path, gold_path: Path, monkeypatch
) -> None:
    loaded: list[Path] = []
    real_load = load_jsonl

    def spy(path: Path) -> list[dict]:
        loaded.append(Path(path))
        return real_load(path)

    def fail_grade(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-tags must not grade")

    def fail_qc(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-tags must not run qc")

    def fail_schema(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-tags must not load the schema")

    def fail_conventions(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-tags must not read field_conventions.yaml")

    monkeypatch.setattr("fin_qa_eval.cli.load_jsonl", spy)
    monkeypatch.setattr("fin_qa_eval.cli.grade", fail_grade)
    monkeypatch.setattr("fin_qa_eval.cli.run_qc", fail_qc)
    monkeypatch.setattr("fin_qa_eval.cli.load_schema", fail_schema)
    monkeypatch.setattr("fin_qa_eval.schema.load_conventions", fail_conventions)
    monkeypatch.chdir(tmp_path)
    buf = io.StringIO()
    assert main(["list-tags", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert text.startswith(_SHIPPED_HEADER + "\n")
    assert loaded == [gold_path]
    assert list(tmp_path.iterdir()) == []


def test_help_lists_tag_filters(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["list-tags", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "list-tags" in help_text
    for flag in (
        "--data",
        "--schema",
        "--format",
        "--company",
        "--metric",
        "--period",
        "--id",
        "--tag",
        "--prefix",
        "--kind",
    ):
        assert flag in help_text
    for kind in ("with_tags", "missing_tags", "boundary", "core", "calc"):
        assert kind in help_text

    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    root = capsys.readouterr().out
    assert "list-tags" in root
    assert "each gold item's tags" in root
    assert "list-units" in root


def _assert_partition(summary: dict) -> None:
    assert summary["n_with_tags"] + summary["n_without_tags"] == summary["n_listed"]


def _measure(gold: list[dict]) -> dict:
    """Independent count of the shipped file, using the tag rules."""

    n_with_tags = 0
    n_tag_occurrences = 0
    distinct: set[str] = set()
    for item in gold:
        tags = _stored_tags(item.get("tags"))
        n_tag_occurrences += len(tags)
        if any(tag != "" for tag in tags):
            n_with_tags += 1
        distinct.update(tag for tag in tags if tag != "")
    n = len(gold)
    return {
        "n": n,
        "n_listed": n,
        "n_with_tags": n_with_tags,
        "n_without_tags": n - n_with_tags,
        "n_tag_occurrences": n_tag_occurrences,
        "n_distinct_tags": len(distinct),
    }


def _measure_histogram(gold: list[dict], *, prefix: bool) -> list[dict]:
    """Independent histogram. An item contributes each key once."""

    counts: dict[str, int] = {}
    for item in gold:
        tags = _stored_tags(item.get("tags"))
        seen: set[str] = set()
        for tag in tags:
            key = tag.split(":", 1)[0] if prefix and ":" in tag else tag
            if key in seen:
                continue
            seen.add(key)
            counts[key] = counts.get(key, 0) + 1
    rows = [{"key": key, "n": n} for key, n in counts.items()]
    rows.sort(key=lambda row: (-row["n"], row["key"]))
    return rows


def _stored_tags(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [element for element in value if isinstance(element, str)]


def _assert_json_omits_banned_keys(raw: str) -> None:
    for key in (
        "question",
        "source_text",
        "evidence_span",
        "distractors",
        "notes",
        "display",
        "refusal_reason",
    ):
        assert f'"{key}"' not in raw
    assert '"reference":' not in raw
    assert '"value":' not in raw


def _assert_gold_text_omits_payload(text: str, gold: list[dict]) -> None:
    for item in gold:
        question = item.get("question")
        if isinstance(question, str) and question:
            assert question not in text
        source = item.get("source_text")
        if isinstance(source, str) and source:
            assert source not in text
        evidence = item.get("evidence_span")
        if isinstance(evidence, str) and evidence:
            assert evidence not in text
        notes = item.get("notes")
        if isinstance(notes, str) and notes:
            assert notes not in text
        for distractor in item.get("distractors") or []:
            if isinstance(distractor, dict):
                span = distractor.get("span")
                if isinstance(span, str) and span:
                    assert span not in text
        reference = item.get("reference")
        if isinstance(reference, dict):
            display = reference.get("display")
            if isinstance(display, str) and display:
                assert display not in text


def _synthetic_rows() -> list[dict]:
    return [
        {
            "id": "multi",
            "company": "甲公司",
            "report_period": "2024Q3",
            "metric": "revenue",
            "tags": ["core", "boundary:scope_distractor"],
            "question": _QUESTION,
            "source_text": _SOURCE,
            "evidence_span": _EVIDENCE,
            "distractors": [
                {"span": _DISTRACTOR, "reason": "parent_scope", "value": 86.2, "unit": "CNY"}
            ],
            "reference": {
                "answerable": True,
                "value": 128.6,
                "unit": "CNY_hundred_million",
                "display": _DISPLAY,
                "refusal_reason": None,
            },
            "notes": _NOTE,
        },
        {
            "id": "dup",
            "company": "乙公司",
            "report_period": "2024FY",
            "metric": "revenue",
            "tags": ["core", "core"],
        },
        {
            "id": "blanks",
            "company": "丙公司",
            "report_period": "2025Q1",
            "metric": "net_profit",
            "tags": ["", ""],
        },
        {
            "id": "missing",
            "company": "丁公司",
            "report_period": "2023FY",
            "metric": "revenue",
            "question": _QUESTION,
            "notes": _NOTE,
            "source_text": _SOURCE,
        },
        {
            "id": "null-t",
            "company": "戊公司",
            "report_period": "2022FY",
            "metric": "revenue",
            "tags": None,
        },
        {
            "id": "not-list",
            "company": "己公司",
            "report_period": "2021FY",
            "metric": "revenue",
            "tags": "core",
        },
        {
            "id": "skipped",
            "company": "庚公司",
            "report_period": "2020FY",
            "metric": "net_profit",
            "tags": [None, 1, True, "calc:yoy", ""],
        },
        {
            "id": "ws",
            "company": "辛公司",
            "report_period": "2019FY",
            "metric": "revenue",
            "tags": ["  "],
        },
        {
            "id": 5,
            "company": 7,
            "report_period": True,
            "metric": 3.5,
            "tags": ["boundary"],
        },
        {
            "id": "spaced",
            "company": "甲 公司",
            "report_period": "a=b",
            "metric": "net profit",
            "tags": ["a b", "x=y"],
        },
        {
            "id": "core-extra",
            "company": "壬公司",
            "report_period": "2018FY",
            "metric": "revenue",
            "tags": ["core:extra"],
        },
        {
            "id": "partial",
            "tags": ["bilingual"],
            "question": "题面不该出现",
            "notes": _NOTE,
        },
    ]


def _run(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    code = main(argv, stdout=buf)
    return code, buf.getvalue()
