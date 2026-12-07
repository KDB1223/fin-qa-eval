"""Unit inventory. Shipped counts were measured on the eval set."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from fin_qa_eval.cli import main
from fin_qa_eval.list_units import collect_list_units, render_list_units_text
from fin_qa_eval.loader import load_jsonl
from fin_qa_eval.units import is_money, is_percent

_ROW_KEYS = [
    "id",
    "company",
    "report_period",
    "metric",
    "unit",
    "reference_unit",
]

_SUMMARY_KEYS = [
    "n",
    "n_listed",
    "n_with_unit",
    "n_without_unit",
    "n_with_reference_unit",
    "n_without_reference_unit",
    "n_same_unit",
    "n_conversion",
    "n_incomplete",
]

_FILTER_KEYS = [
    "company",
    "metric",
    "period",
    "id",
    "unit",
    "reference_unit",
    "kind",
]

_PAYLOAD_KEYS = [
    "data",
    "summary",
    "filters",
    "by_unit",
    "by_reference_unit",
    "by_combo",
    "items",
]

_COMBO_KEYS = ["unit", "reference_unit", "n"]

_OPEN_FILTERS = {
    "company": None,
    "metric": None,
    "period": None,
    "id": None,
    "unit": None,
    "reference_unit": None,
    "kind": None,
}

_SHIPPED_SUMMARY = {
    "n": 38,
    "n_listed": 38,
    "n_with_unit": 38,
    "n_without_unit": 0,
    "n_with_reference_unit": 32,
    "n_without_reference_unit": 6,
    "n_same_unit": 32,
    "n_conversion": 0,
    "n_incomplete": 6,
}

_SHIPPED_HEADER = (
    "list-units items=38 listed=38 with_unit=38 without_unit=0 "
    "same_unit=32 conversion=0 incomplete=6"
)

_SHIPPED_BY_UNIT = [
    {"key": "CNY_hundred_million", "n": 26},
    {"key": "percent", "n": 10},
    {"key": "CNY_ten_thousand", "n": 2},
]

_SHIPPED_BY_REFERENCE_UNIT = [
    {"key": "CNY_hundred_million", "n": 21},
    {"key": "percent", "n": 9},
    {"key": None, "n": 6},
    {"key": "CNY_ten_thousand", "n": 2},
]

_SHIPPED_BY_COMBO = [
    {"unit": "CNY_hundred_million", "reference_unit": "CNY_hundred_million", "n": 21},
    {"unit": "percent", "reference_unit": "percent", "n": 9},
    {"unit": "CNY_hundred_million", "reference_unit": None, "n": 5},
    {"unit": "CNY_ten_thousand", "reference_unit": "CNY_ten_thousand", "n": 2},
    {"unit": "percent", "reference_unit": None, "n": 1},
]

_FIRST = {
    "id": "xlkj-2024q3-revenue",
    "company": "星澜科技",
    "report_period": "2024Q3",
    "metric": "revenue",
    "unit": "CNY_hundred_million",
    "reference_unit": "CNY_hundred_million",
}

_FIRST_LINE = (
    "xlkj-2024q3-revenue company=星澜科技 period=2024Q3 metric=revenue "
    "unit=CNY_hundred_million reference_unit=CNY_hundred_million"
)

_LAST_LINE = (
    "lqwl-2025q1-unit-ambiguous company=岚桥物流 period=2025Q1 metric=net_profit "
    "unit=CNY_hundred_million reference_unit=(none)"
)

_INCOMPLETE_IDS = [
    "xlkj-2024q3-deducted-np",
    "bcyy-2024fy-parent-np",
    "qhne-2024fy-ocf-yoy",
    "lqwl-2025q1-ocf",
    "lqwl-2025q1-annual-revenue",
    "lqwl-2025q1-unit-ambiguous",
]

_BANNED = {
    "question",
    "source_text",
    "evidence_span",
    "distractors",
    "reference",
    "value",
    "display",
    "refusal_reason",
}

_SOURCE = "【虚构示例，非真实披露】原文"
_EVIDENCE = "不该打印的跨度"
_DISTRACTOR = "干扰项不该出现"
_DISPLAY = "128.6亿元"
_NOTE = "备注也不该当单位"
_QUESTION = "甲公司收入是多少？"

_EMPTY_HISTOGRAMS = "by_unit:\nby_reference_unit:\nby_combo:\n"

_SYNTHETIC_TEXT = """\
list-units items=12 listed=12 with_unit=10 without_unit=2 same_unit=2 conversion=3 incomplete=7
by_unit:
  percent n=3
  "" n=1
  (none) n=1
  "  " n=1
  1 n=1
  CNY n=1
  CNY_hundred_million n=1
  CNY_million n=1
  CNY_ten_thousand n=1
  "a b" n=1
by_reference_unit:
  (none) n=5
  CNY_hundred_million n=2
  "" n=1
  "  " n=1
  CNY n=1
  False n=1
  "x=y" n=1
by_combo:
  unit=percent reference_unit=(none) n=3
  unit="" reference_unit="" n=1
  unit=(none) reference_unit=CNY n=1
  unit="  " reference_unit="  " n=1
  unit=1 reference_unit=False n=1
  unit=CNY reference_unit=(none) n=1
  unit=CNY_hundred_million reference_unit=CNY_hundred_million n=1
  unit=CNY_million reference_unit=(none) n=1
  unit=CNY_ten_thousand reference_unit=CNY_hundred_million n=1
  unit="a b" reference_unit="x=y" n=1
ok-1 company=甲公司 period=2024Q3 metric=revenue unit=CNY_hundred_million reference_unit=CNY_hundred_million
conv-1 company=乙公司 period=2024FY metric=revenue unit=CNY_ten_thousand reference_unit=CNY_hundred_million
missing-r company=丙公司 period=2025Q1 metric=net_profit unit=CNY reference_unit=(none)
null-r company=丁公司 period=2023FY metric=revenue_yoy unit=percent reference_unit=(none)
list-r company=戊公司 period=2022FY metric=revenue unit=CNY_million reference_unit=(none)
str-r company=己公司 period=2021FY metric=revenue unit=percent reference_unit=(none)
empty-u company="" period="" metric="" unit="" reference_unit=""
ws-u company=庚公司 period=2020FY metric=net_profit unit="  " reference_unit="  "
typed company=7 period=True metric=3.5 unit=1 reference_unit=False
spaced company="甲 公司" period="a=b" metric="net profit" unit="a b" reference_unit="x=y"
partial company=(none) period=(none) metric=(none) unit=percent reference_unit=(none)
5 company=(none) period=(none) metric=(none) unit=(none) reference_unit=CNY
"""


def test_shipped_eval_set_lists_units_in_file_order(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)
    report = collect_list_units(gold, data_name="data/samples/eval_set.jsonl")
    assert list(report) == _PAYLOAD_KEYS
    assert list(report["summary"]) == _SUMMARY_KEYS
    assert report["summary"] == _SHIPPED_SUMMARY
    assert report["summary"] == _measure(gold)
    assert report["filters"] == _OPEN_FILTERS
    assert list(report["filters"]) == _FILTER_KEYS
    assert [row["id"] for row in report["items"]] == [item["id"] for item in gold]
    _assert_partition(report["summary"])
    assert report["summary"]["n"] == report["summary"]["n_listed"]
    assert report["by_unit"] == _SHIPPED_BY_UNIT
    assert report["by_reference_unit"] == _SHIPPED_BY_REFERENCE_UNIT
    assert report["by_combo"] == _SHIPPED_BY_COMBO
    assert sum(bucket["n"] for bucket in report["by_unit"]) == 38
    assert sum(bucket["n"] for bucket in report["by_reference_unit"]) == 38
    assert sum(combo["n"] for combo in report["by_combo"]) == 38
    for bucket in report["by_unit"] + report["by_reference_unit"]:
        assert list(bucket) == ["key", "n"]
    for combo in report["by_combo"]:
        assert list(combo) == _COMBO_KEYS

    for row, item in zip(report["items"], gold):
        assert list(row) == _ROW_KEYS
        assert _BANNED.isdisjoint(row)
        assert row["id"] == item["id"]
        assert row["company"] == item["company"]
        assert row["report_period"] == item["report_period"]
        assert row["metric"] == item["metric"]
        assert row["unit"] == item["unit"]
        reference = item["reference"]
        assert isinstance(reference, dict)
        assert row["reference_unit"] == reference.get("unit")
    assert report["items"][0] == _FIRST
    assert [row["id"] for row in report["items"] if not _nonempty(row["reference_unit"])] == (
        _INCOMPLETE_IDS
    )
    assert sum(1 for row in report["items"] if _is_money(row["unit"])) == 28
    assert sum(1 for row in report["items"] if _is_percent(row["unit"])) == 10

    text = render_list_units_text(report)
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
    assert "reference=" not in text
    assert "value=" not in text
    assert "display=" not in text
    assert "refusal_reason=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert len(lines) == 54
    assert lines[1:16] == [
        "by_unit:",
        "  CNY_hundred_million n=26",
        "  percent n=10",
        "  CNY_ten_thousand n=2",
        "by_reference_unit:",
        "  CNY_hundred_million n=21",
        "  percent n=9",
        "  (none) n=6",
        "  CNY_ten_thousand n=2",
        "by_combo:",
        "  unit=CNY_hundred_million reference_unit=CNY_hundred_million n=21",
        "  unit=percent reference_unit=percent n=9",
        "  unit=CNY_hundred_million reference_unit=(none) n=5",
        "  unit=CNY_ten_thousand reference_unit=CNY_ten_thousand n=2",
        "  unit=percent reference_unit=(none) n=1",
    ]
    assert lines[16] == _FIRST_LINE
    assert lines[-1] == _LAST_LINE
    assert [line.split(" ", 1)[0] for line in lines[16:]] == [item["id"] for item in gold]
    _assert_gold_text_omits_payload(text, gold)


def test_json_format_matches_collector(repo_root: Path, gold_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(repo_root)
    code, raw = _run(["list-units", "--format", "json"])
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
    expected = collect_list_units(
        load_jsonl(gold_path),
        data_name="data/samples/eval_set.jsonl",
    )
    assert payload == expected
    assert payload["data"] == "data/samples/eval_set.jsonl"
    assert list(payload) == _PAYLOAD_KEYS
    assert list(payload["summary"]) == _SUMMARY_KEYS
    assert payload["summary"] == _SHIPPED_SUMMARY
    assert list(payload["filters"]) == _FILTER_KEYS
    assert payload["by_unit"] == _SHIPPED_BY_UNIT
    assert payload["by_reference_unit"] == _SHIPPED_BY_REFERENCE_UNIT
    assert payload["by_combo"] == _SHIPPED_BY_COMBO
    assert len(payload["items"]) == 38
    assert list(payload["items"][0]) == _ROW_KEYS
    assert payload["items"][0] == _FIRST
    assert "星澜科技" in raw


def test_filters_are_exact_and_anded(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--company", "星澜科技"]
    )
    assert code == 0
    company = json.loads(raw)
    assert company["summary"]["n"] == 38
    assert company["summary"] == {
        "n": 38,
        "n_listed": 6,
        "n_with_unit": 6,
        "n_without_unit": 0,
        "n_with_reference_unit": 5,
        "n_without_reference_unit": 1,
        "n_same_unit": 5,
        "n_conversion": 0,
        "n_incomplete": 1,
    }
    _assert_partition(company["summary"])
    assert [row["id"] for row in company["items"]] == [
        item["id"] for item in gold if item["company"] == "星澜科技"
    ]
    assert company["filters"]["company"] == "星澜科技"
    assert all(row["company"] == "星澜科技" for row in company["items"])
    assert company["by_unit"] == [
        {"key": "CNY_hundred_million", "n": 4},
        {"key": "percent", "n": 2},
    ]
    assert company["by_reference_unit"] == [
        {"key": "CNY_hundred_million", "n": 3},
        {"key": "percent", "n": 2},
        {"key": None, "n": 1},
    ]
    assert company["by_combo"] == [
        {"unit": "CNY_hundred_million", "reference_unit": "CNY_hundred_million", "n": 3},
        {"unit": "percent", "reference_unit": "percent", "n": 2},
        {"unit": "CNY_hundred_million", "reference_unit": None, "n": 1},
    ]

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--metric", "revenue"]
    )
    assert code == 0
    metric = json.loads(raw)
    assert [row["id"] for row in metric["items"]] == [
        item["id"] for item in gold if item["metric"] == "revenue"
    ]
    assert metric["summary"]["n_listed"] == 11
    assert metric["summary"]["n_same_unit"] == 10
    assert metric["summary"]["n_incomplete"] == 1
    assert metric["summary"]["n_conversion"] == 0
    assert metric["filters"]["metric"] == "revenue"
    assert metric["by_unit"] == [
        {"key": "CNY_hundred_million", "n": 10},
        {"key": "CNY_ten_thousand", "n": 1},
    ]
    assert metric["by_reference_unit"] == [
        {"key": "CNY_hundred_million", "n": 9},
        {"key": None, "n": 1},
        {"key": "CNY_ten_thousand", "n": 1},
    ]
    assert metric["by_combo"] == [
        {"unit": "CNY_hundred_million", "reference_unit": "CNY_hundred_million", "n": 9},
        {"unit": "CNY_hundred_million", "reference_unit": None, "n": 1},
        {"unit": "CNY_ten_thousand", "reference_unit": "CNY_ten_thousand", "n": 1},
    ]

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--period", "2024Q3"]
    )
    assert code == 0
    period = json.loads(raw)
    assert [row["id"] for row in period["items"]] == [
        item["id"] for item in gold if item["report_period"] == "2024Q3"
    ]
    assert period["summary"]["n_listed"] == 9
    assert period["summary"]["n_same_unit"] == 8
    assert period["summary"]["n_incomplete"] == 1
    assert period["filters"]["period"] == "2024Q3"

    code, raw = _run(
        [
            "list-units",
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
    assert one["summary"]["n_same_unit"] == 1
    assert one["summary"]["n_conversion"] == 0
    assert one["summary"]["n_incomplete"] == 0
    assert one["filters"]["id"] == "xlkj-2024q3-revenue"
    assert one["items"][0] == _FIRST
    assert one["by_combo"] == [
        {"unit": "CNY_hundred_million", "reference_unit": "CNY_hundred_million", "n": 1}
    ]

    code, raw = _run(
        [
            "list-units",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--unit",
            "CNY_ten_thousand",
        ]
    )
    assert code == 0
    ten_thousand = json.loads(raw)
    assert [row["id"] for row in ten_thousand["items"]] == [
        "bcyy-2024fy-revenue-wanyuan",
        "blsp-2024fy-net-profit-wanyuan",
    ]
    assert ten_thousand["summary"]["n_listed"] == 2
    assert ten_thousand["summary"]["n_same_unit"] == 2
    assert ten_thousand["filters"]["unit"] == "CNY_ten_thousand"
    assert ten_thousand["by_unit"] == [{"key": "CNY_ten_thousand", "n": 2}]
    assert ten_thousand["by_combo"] == [
        {"unit": "CNY_ten_thousand", "reference_unit": "CNY_ten_thousand", "n": 2}
    ]

    code, raw = _run(
        [
            "list-units",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--reference-unit",
            "percent",
        ]
    )
    assert code == 0
    ref_percent = json.loads(raw)
    assert ref_percent["summary"]["n_listed"] == 9
    assert ref_percent["summary"]["n_same_unit"] == 9
    assert ref_percent["filters"]["reference_unit"] == "percent"
    assert {row["reference_unit"] for row in ref_percent["items"]} == {"percent"}
    assert "qhne-2024fy-ocf-yoy" not in [row["id"] for row in ref_percent["items"]]

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--kind", "with_unit"]
    )
    assert code == 0
    present = json.loads(raw)
    assert present["summary"]["n_listed"] == 38
    assert present["summary"]["n_with_unit"] == 38
    assert present["summary"]["n_without_unit"] == 0
    assert present["filters"]["kind"] == "with_unit"

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--kind", "missing_unit"]
    )
    assert code == 0
    missing = json.loads(raw)
    assert missing["summary"]["n"] == 38
    assert missing["summary"]["n_listed"] == 0
    assert missing["items"] == []
    assert missing["by_unit"] == []
    assert missing["by_combo"] == []
    assert missing["filters"]["kind"] == "missing_unit"

    code, text = _run(["list-units", "--data", str(gold_path), "--kind", "missing_unit"])
    assert code == 0
    assert text == (
        "list-units items=38 listed=0 with_unit=0 without_unit=0 "
        "same_unit=0 conversion=0 incomplete=0\n"
        "filters kind=missing_unit\n"
        + _EMPTY_HISTOGRAMS
        + "no units\n"
    )

    code, raw = _run(
        [
            "list-units",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--kind",
            "with_reference_unit",
        ]
    )
    assert code == 0
    with_ref = json.loads(raw)
    assert with_ref["summary"]["n_listed"] == 32
    assert with_ref["summary"]["n_with_reference_unit"] == 32
    assert with_ref["summary"]["n_without_reference_unit"] == 0
    assert with_ref["summary"]["n_same_unit"] == 32
    assert all(_nonempty(row["reference_unit"]) for row in with_ref["items"])

    code, raw = _run(
        [
            "list-units",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--kind",
            "missing_reference_unit",
        ]
    )
    assert code == 0
    missing_ref = json.loads(raw)
    assert [row["id"] for row in missing_ref["items"]] == _INCOMPLETE_IDS
    assert missing_ref["summary"]["n_listed"] == 6
    assert missing_ref["summary"]["n_incomplete"] == 6
    assert missing_ref["by_reference_unit"] == [{"key": None, "n": 6}]

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--kind", "same_unit"]
    )
    assert code == 0
    same = json.loads(raw)
    assert same["summary"]["n_listed"] == 32
    assert same["summary"]["n_same_unit"] == 32
    assert same["summary"]["n_conversion"] == 0
    assert same["summary"]["n_incomplete"] == 0
    assert all(row["unit"] == row["reference_unit"] for row in same["items"])

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--kind", "conversion"]
    )
    assert code == 0
    conversion = json.loads(raw)
    assert conversion["summary"]["n_listed"] == 0
    assert conversion["summary"]["n_conversion"] == 0
    assert conversion["items"] == []
    assert conversion["filters"]["kind"] == "conversion"

    code, text = _run(["list-units", "--data", str(gold_path), "--kind", "conversion"])
    assert code == 0
    assert text == (
        "list-units items=38 listed=0 with_unit=0 without_unit=0 "
        "same_unit=0 conversion=0 incomplete=0\n"
        "filters kind=conversion\n"
        + _EMPTY_HISTOGRAMS
        + "no units\n"
    )

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--kind", "incomplete"]
    )
    assert code == 0
    incomplete = json.loads(raw)
    assert [row["id"] for row in incomplete["items"]] == _INCOMPLETE_IDS
    assert incomplete["summary"]["n_listed"] == 6
    assert incomplete["summary"]["n_incomplete"] == 6
    assert incomplete["summary"]["n_same_unit"] == 0

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--kind", "money"]
    )
    assert code == 0
    money = json.loads(raw)
    assert money["summary"]["n_listed"] == 28
    assert money["summary"]["n_with_unit"] == 28
    assert money["summary"]["n_without_unit"] == 0
    assert money["summary"]["n_with_reference_unit"] == 23
    assert money["summary"]["n_same_unit"] == 23
    assert money["summary"]["n_incomplete"] == 5
    assert money["filters"]["kind"] == "money"
    assert money["by_unit"] == [
        {"key": "CNY_hundred_million", "n": 26},
        {"key": "CNY_ten_thousand", "n": 2},
    ]
    assert all(is_money(row["unit"]) for row in money["items"])
    assert all(not is_percent(row["unit"]) for row in money["items"])

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--kind", "percent"]
    )
    assert code == 0
    percent = json.loads(raw)
    assert percent["summary"]["n_listed"] == 10
    assert percent["summary"]["n_same_unit"] == 9
    assert percent["summary"]["n_incomplete"] == 1
    assert percent["by_unit"] == [{"key": "percent", "n": 10}]
    assert percent["by_reference_unit"] == [{"key": "percent", "n": 9}, {"key": None, "n": 1}]
    assert all(is_percent(row["unit"]) for row in percent["items"])
    assert [row["id"] for row in percent["items"] if row["reference_unit"] is None] == [
        "qhne-2024fy-ocf-yoy"
    ]

    code, raw = _run(
        ["list-units", "--data", str(gold_path), "--format", "json", "--unit", "null"]
    )
    assert code == 0
    string_null = json.loads(raw)
    assert string_null["summary"]["n_listed"] == 0
    assert string_null["items"] == []
    assert string_null["filters"]["unit"] == "null"

    code, text = _run(
        ["list-units", "--data", str(gold_path), "--reference-unit", "(none)", "--unit", "percent"]
    )
    assert code == 0
    assert "listed=0" in text
    assert text.endswith("no units\n")
    assert "qhne-2024fy-ocf-yoy" not in text

    code, raw = _run(
        [
            "list-units",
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
            "--unit",
            "CNY_hundred_million",
            "--reference-unit",
            "CNY_hundred_million",
            "--kind",
            "same_unit",
        ]
    )
    assert code == 0
    combined = json.loads(raw)
    assert [row["id"] for row in combined["items"]] == ["xlkj-2024q3-revenue"]
    assert combined["summary"]["n_listed"] == 1
    assert combined["summary"]["n_same_unit"] == 1
    assert combined["filters"] == {
        "company": "星澜科技",
        "metric": "revenue",
        "period": "2024Q3",
        "id": "xlkj-2024q3-revenue",
        "unit": "CNY_hundred_million",
        "reference_unit": "CNY_hundred_million",
        "kind": "same_unit",
    }
    assert list(combined["filters"]) == _FILTER_KEYS

    code, text = _run(
        [
            "list-units",
            "--data",
            str(gold_path),
            "--company",
            "星澜科技",
            "--unit",
            "percent",
            "--kind",
            "same_unit",
        ]
    )
    assert code == 0
    assert text.startswith(
        "list-units items=38 listed=2 with_unit=2 without_unit=0 "
        "same_unit=2 conversion=0 incomplete=0\n"
    )
    assert "filters company=星澜科技 unit=percent kind=same_unit\n" in text
    assert "xlkj-2024q3-revenue-yoy " in text
    assert "xlkj-2024q3-ocf-yoy " in text
    assert "xlkj-2024q3-revenue " not in text

    code, text = _run(
        [
            "list-units",
            "--data",
            str(gold_path),
            "--company",
            "星澜科技",
            "--unit",
            "CNY",
        ]
    )
    assert code == 0
    assert text == (
        "list-units items=38 listed=0 with_unit=0 without_unit=0 "
        "same_unit=0 conversion=0 incomplete=0\n"
        "filters company=星澜科技 unit=CNY\n"
        + _EMPTY_HISTOGRAMS
        + "no units\n"
    )

    code, text = _run(["list-units", "--data", str(gold_path), "--company", "星澜"])
    assert code == 0
    assert "listed=0" in text
    assert "filters company=星澜\n" in text
    assert text.endswith("no units\n")
    assert "xlkj-2024q3-revenue" not in text

    code, raw = _run(
        [
            "list-units",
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
            "--unit",
            "no-unit",
            "--reference-unit",
            "no-ref",
            "--kind",
            "with_unit",
        ]
    )
    assert code == 0
    empty = json.loads(raw)
    assert empty["summary"]["n"] == 38
    assert empty["summary"]["n_listed"] == 0
    assert empty["summary"]["n_with_unit"] == 0
    assert empty["summary"]["n_same_unit"] == 0
    assert empty["summary"]["n_conversion"] == 0
    assert empty["summary"]["n_incomplete"] == 0
    assert empty["items"] == []
    assert empty["by_unit"] == []
    assert empty["by_combo"] == []
    assert "None" not in raw

    code, text = _run(
        [
            "list-units",
            "--data",
            str(gold_path),
            "--company",
            "no such co",
            "--unit",
            "a=b",
        ]
    )
    assert code == 0
    assert text == (
        "list-units items=38 listed=0 with_unit=0 without_unit=0 "
        "same_unit=0 conversion=0 incomplete=0\n"
        'filters company="no such co" unit="a=b"\n'
        + _EMPTY_HISTOGRAMS
        + "no units\n"
    )
    assert not text.endswith("\n\n")


def test_schema_flag_is_accepted_and_unused(tmp_path: Path, gold_path: Path, monkeypatch) -> None:
    def fail_schema(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-units must not load the schema")

    monkeypatch.setattr("fin_qa_eval.cli.load_schema", fail_schema)
    code, text = _run(
        [
            "list-units",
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
    code = main(["list-units", "--data", str(tmp_path / "missing.jsonl")])
    assert code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")

    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json}\n", encoding="utf-8")
    assert main(["list-units", "--data", str(bad)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")


def test_empty_file_prints_no_units(tmp_path: Path) -> None:
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    code, text = _run(["list-units", "--data", str(path)])
    assert code == 0
    assert text == (
        "list-units items=0 listed=0 with_unit=0 without_unit=0 "
        "same_unit=0 conversion=0 incomplete=0\n"
        + _EMPTY_HISTOGRAMS
        + "no units\n"
    )

    code, raw = _run(["list-units", "--data", str(path), "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    payload = json.loads(raw)
    assert payload["summary"] == {
        "n": 0,
        "n_listed": 0,
        "n_with_unit": 0,
        "n_without_unit": 0,
        "n_with_reference_unit": 0,
        "n_without_reference_unit": 0,
        "n_same_unit": 0,
        "n_conversion": 0,
        "n_incomplete": 0,
    }
    assert payload["items"] == []
    assert payload["by_unit"] == []
    assert payload["by_reference_unit"] == []
    assert payload["by_combo"] == []
    assert payload["filters"] == _OPEN_FILTERS
    assert list(payload) == _PAYLOAD_KEYS


def test_missing_non_object_null_and_empty_units(tmp_path: Path) -> None:
    path = tmp_path / "tiny.jsonl"
    rows = _synthetic_rows()
    path.write_text(
        "# comment\n\n" + "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    assert len(rows) == 12

    code, text = _run(["list-units", "--data", str(path)])
    assert code == 0
    assert text == _SYNTHETIC_TEXT
    assert "None" not in text
    assert "【虚构示例" not in text
    assert _QUESTION not in text
    assert "不该当单位" not in text
    assert "换算成万元是多少？" not in text
    assert "按亿元是多少？" not in text
    assert "同比是多少？" not in text
    assert _EVIDENCE not in text
    assert _DISTRACTOR not in text
    assert _DISPLAY not in text
    assert "128.6" not in text
    assert "356.2" not in text
    assert "12.5" not in text
    assert "86.2" not in text
    assert _NOTE not in text
    assert "question=" not in text
    assert "source_text=" not in text
    assert "evidence_span=" not in text
    assert "distractors=" not in text
    assert "reference=" not in text
    assert "display=" not in text
    assert "value=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert text.index("ok-1 ") < text.index("conv-1 ") < text.index("5 ")

    code, raw = _run(["list-units", "--data", str(path), "--format", "json"])
    assert code == 0
    assert "None" not in raw
    assert "【虚构示例" not in raw
    assert _QUESTION not in raw
    assert _EVIDENCE not in raw
    assert _DISTRACTOR not in raw
    assert _DISPLAY not in raw
    assert "128.6" not in raw
    assert "356.2" not in raw
    assert "12.5" not in raw
    assert _NOTE not in raw
    _assert_json_omits_banned_keys(raw)
    payload = json.loads(raw)
    assert payload["data"].endswith("tiny.jsonl")
    assert list(payload) == _PAYLOAD_KEYS
    assert list(payload["summary"]) == _SUMMARY_KEYS
    assert payload["summary"] == {
        "n": 12,
        "n_listed": 12,
        "n_with_unit": 10,
        "n_without_unit": 2,
        "n_with_reference_unit": 6,
        "n_without_reference_unit": 6,
        "n_same_unit": 2,
        "n_conversion": 3,
        "n_incomplete": 7,
    }
    _assert_partition(payload["summary"])
    assert payload["filters"] == _OPEN_FILTERS
    by_id = {row["id"]: row for row in payload["items"]}
    assert list(by_id) == [
        "ok-1",
        "conv-1",
        "missing-r",
        "null-r",
        "list-r",
        "str-r",
        "empty-u",
        "ws-u",
        "typed",
        "spaced",
        "partial",
        "5",
    ]
    for row in payload["items"]:
        assert list(row) == _ROW_KEYS
        assert _BANNED.isdisjoint(row)
    assert by_id["ok-1"]["unit"] == "CNY_hundred_million"
    assert by_id["ok-1"]["reference_unit"] == "CNY_hundred_million"
    assert by_id["conv-1"]["unit"] == "CNY_ten_thousand"
    assert by_id["conv-1"]["reference_unit"] == "CNY_hundred_million"
    assert by_id["missing-r"]["unit"] == "CNY"
    assert by_id["missing-r"]["reference_unit"] is None
    for missing_id in ("null-r", "list-r", "str-r", "partial"):
        assert by_id[missing_id]["reference_unit"] is None
    assert by_id["empty-u"]["company"] == ""
    assert by_id["empty-u"]["unit"] == ""
    assert by_id["empty-u"]["reference_unit"] == ""
    assert by_id["ws-u"]["unit"] == "  "
    assert by_id["ws-u"]["reference_unit"] == "  "
    assert by_id["typed"]["company"] == "7"
    assert by_id["typed"]["report_period"] == "True"
    assert by_id["typed"]["metric"] == "3.5"
    assert by_id["typed"]["unit"] == "1"
    assert by_id["typed"]["reference_unit"] == "False"
    assert by_id["spaced"]["unit"] == "a b"
    assert by_id["spaced"]["reference_unit"] == "x=y"
    assert by_id["partial"]["unit"] == "percent"
    assert by_id["partial"]["company"] is None
    assert by_id["5"]["unit"] is None
    assert by_id["5"]["reference_unit"] == "CNY"
    assert by_id["5"]["company"] is None

    code, raw = _run(
        [
            "list-units",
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
            "ok-1",
            "--unit",
            "CNY_hundred_million",
            "--reference-unit",
            "CNY_hundred_million",
            "--kind",
            "same_unit",
        ]
    )
    assert code == 0
    kept = json.loads(raw)
    assert [row["id"] for row in kept["items"]] == ["ok-1"]
    assert kept["summary"]["n"] == 12
    assert kept["summary"]["n_listed"] == 1
    assert kept["summary"]["n_same_unit"] == 1
    assert kept["summary"]["n_conversion"] == 0
    assert kept["filters"] == {
        "company": "甲公司",
        "metric": "revenue",
        "period": "2024Q3",
        "id": "ok-1",
        "unit": "CNY_hundred_million",
        "reference_unit": "CNY_hundred_million",
        "kind": "same_unit",
    }

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--kind", "conversion"]
    )
    assert code == 0
    converted = json.loads(raw)
    assert [row["id"] for row in converted["items"]] == ["conv-1", "typed", "spaced"]
    assert converted["summary"]["n_listed"] == 3
    assert converted["summary"]["n_conversion"] == 3
    assert converted["summary"]["n_same_unit"] == 0
    assert converted["summary"]["n_incomplete"] == 0
    assert converted["by_combo"] == [
        {"unit": "1", "reference_unit": "False", "n": 1},
        {"unit": "CNY_ten_thousand", "reference_unit": "CNY_hundred_million", "n": 1},
        {"unit": "a b", "reference_unit": "x=y", "n": 1},
    ]

    code, text = _run(["list-units", "--data", str(path), "--kind", "conversion"])
    assert code == 0
    assert text.startswith(
        "list-units items=12 listed=3 with_unit=3 without_unit=0 "
        "same_unit=0 conversion=3 incomplete=0\n"
    )
    assert "conv-1 " in text
    assert "typed " in text
    assert "spaced " in text
    assert "ok-1 " not in text
    assert not text.endswith("no units\n")

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--kind", "same_unit"]
    )
    assert code == 0
    same = json.loads(raw)
    assert [row["id"] for row in same["items"]] == ["ok-1", "ws-u"]
    assert same["summary"]["n_listed"] == 2

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--kind", "incomplete"]
    )
    assert code == 0
    incomplete = json.loads(raw)
    assert [row["id"] for row in incomplete["items"]] == [
        "missing-r",
        "null-r",
        "list-r",
        "str-r",
        "empty-u",
        "partial",
        "5",
    ]
    assert incomplete["summary"]["n_listed"] == 7

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--kind", "money"]
    )
    assert code == 0
    money = json.loads(raw)
    assert [row["id"] for row in money["items"]] == ["ok-1", "conv-1", "missing-r", "list-r"]
    assert money["summary"]["n_listed"] == 4
    assert all(is_money(row["unit"]) for row in money["items"])

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--kind", "percent"]
    )
    assert code == 0
    percent = json.loads(raw)
    assert [row["id"] for row in percent["items"]] == ["null-r", "str-r", "partial"]
    assert percent["summary"]["n_listed"] == 3
    assert "ws-u" not in [row["id"] for row in percent["items"]]

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--kind", "with_unit"]
    )
    assert code == 0
    with_unit = json.loads(raw)
    assert "empty-u" not in [row["id"] for row in with_unit["items"]]
    assert "5" not in [row["id"] for row in with_unit["items"]]
    assert with_unit["summary"]["n_listed"] == 10

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--kind", "missing_unit"]
    )
    assert code == 0
    missing_unit = json.loads(raw)
    assert [row["id"] for row in missing_unit["items"]] == ["empty-u", "5"]
    assert missing_unit["summary"]["n_listed"] == 2

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--kind", "with_reference_unit"]
    )
    assert code == 0
    with_ref = json.loads(raw)
    assert [row["id"] for row in with_ref["items"]] == [
        "ok-1",
        "conv-1",
        "ws-u",
        "typed",
        "spaced",
        "5",
    ]

    code, raw = _run(
        [
            "list-units",
            "--data",
            str(path),
            "--format",
            "json",
            "--kind",
            "missing_reference_unit",
        ]
    )
    assert code == 0
    missing_ref = json.loads(raw)
    assert [row["id"] for row in missing_ref["items"]] == [
        "missing-r",
        "null-r",
        "list-r",
        "str-r",
        "empty-u",
        "partial",
    ]

    code, raw = _run(
        [
            "list-units",
            "--data",
            str(path),
            "--format",
            "json",
            "--company",
            "乙公司",
            "--kind",
            "same_unit",
        ]
    )
    assert code == 0
    missed = json.loads(raw)
    assert missed["items"] == []
    assert missed["summary"]["n_listed"] == 0
    assert missed["summary"]["n"] == 12

    code, text = _run(
        ["list-units", "--data", str(path), "--company", "乙公司", "--kind", "same_unit"]
    )
    assert code == 0
    assert text.endswith("no units\n")
    assert "listed=0" in text

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--unit", "null"]
    )
    assert code == 0
    assert json.loads(raw)["items"] == []

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--reference-unit", "(none)"]
    )
    assert code == 0
    assert json.loads(raw)["items"] == []

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--unit", ""]
    )
    assert code == 0
    blanks = json.loads(raw)
    assert [row["id"] for row in blanks["items"]] == ["empty-u"]

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--reference-unit", "False"]
    )
    assert code == 0
    typed = json.loads(raw)
    assert [row["id"] for row in typed["items"]] == ["typed"]

    code, raw = _run(
        ["list-units", "--data", str(path), "--format", "json", "--unit", "percent", "--kind", "money"]
    )
    assert code == 0
    assert json.loads(raw)["items"] == []

    code, text = _run(
        [
            "list-units",
            "--data",
            str(path),
            "--company",
            "甲 公司",
            "--period",
            "a=b",
            "--metric",
            "net profit",
            "--unit",
            "a b",
            "--reference-unit",
            "x=y",
        ]
    )
    assert code == 0
    assert text.startswith(
        "list-units items=12 listed=1 with_unit=1 without_unit=0 "
        "same_unit=0 conversion=1 incomplete=0\n"
    )
    assert (
        'filters company="甲 公司" metric="net profit" period="a=b" '
        'unit="a b" reference_unit="x=y"\n'
    ) in text
    assert text.endswith(
        'spaced company="甲 公司" period="a=b" metric="net profit" '
        'unit="a b" reference_unit="x=y"\n'
    )

    code, text = _run(["list-units", "--data", str(path), "--company", "甲"])
    assert code == 0
    assert "listed=0" in text
    assert text.endswith("no units\n")
    assert "ok-1 " not in text


def test_histogram_and_combo_sorting() -> None:
    report = collect_list_units(
        [
            {"id": "b1", "unit": "b", "reference": {"unit": "m"}},
            {"id": "b2", "unit": "b", "reference": {"unit": None}},
            {"id": "b3", "unit": "b", "reference": {"unit": "a"}},
            {"id": "a1", "unit": "a", "reference": {"unit": "m"}},
            {"id": "a2", "unit": "a", "reference": {"unit": "z"}},
            {"id": "n1"},
            {"id": "n2", "reference": "not-a-dict"},
            {"id": "z1", "unit": "z", "reference": {"unit": "m"}},
            {"id": "e1", "unit": "", "reference": {"unit": "q"}},
        ],
        data_name="mem",
    )
    assert report["summary"] == {
        "n": 9,
        "n_listed": 9,
        "n_with_unit": 6,
        "n_without_unit": 3,
        "n_with_reference_unit": 6,
        "n_without_reference_unit": 3,
        "n_same_unit": 0,
        "n_conversion": 5,
        "n_incomplete": 4,
    }
    _assert_partition(report["summary"])
    assert report["by_unit"] == [
        {"key": "b", "n": 3},
        {"key": None, "n": 2},
        {"key": "a", "n": 2},
        {"key": "", "n": 1},
        {"key": "z", "n": 1},
    ]
    assert report["by_reference_unit"] == [
        {"key": None, "n": 3},
        {"key": "m", "n": 3},
        {"key": "a", "n": 1},
        {"key": "q", "n": 1},
        {"key": "z", "n": 1},
    ]
    assert report["by_combo"] == [
        {"unit": None, "reference_unit": None, "n": 2},
        {"unit": "", "reference_unit": "q", "n": 1},
        {"unit": "a", "reference_unit": "m", "n": 1},
        {"unit": "a", "reference_unit": "z", "n": 1},
        {"unit": "b", "reference_unit": None, "n": 1},
        {"unit": "b", "reference_unit": "a", "n": 1},
        {"unit": "b", "reference_unit": "m", "n": 1},
        {"unit": "z", "reference_unit": "m", "n": 1},
    ]
    text = render_list_units_text(report)
    assert "by_unit:\n  b n=3\n  (none) n=2\n  a n=2\n" in text
    assert "by_reference_unit:\n  (none) n=3\n  m n=3\n" in text
    assert (
        "by_combo:\n"
        "  unit=(none) reference_unit=(none) n=2\n"
        '  unit="" reference_unit=q n=1\n'
        "  unit=a reference_unit=m n=1\n"
    ) in text
    assert "unit=b reference_unit=(none) n=1\n" in text
    assert text.index("unit=b reference_unit=(none) n=1") < text.index(
        "unit=b reference_unit=a n=1"
    )
    assert text.index("unit=b reference_unit=a n=1") < text.index("unit=b reference_unit=m n=1")


def test_normalization_does_not_invent_unit() -> None:
    report = collect_list_units(
        [
            {
                "id": 5,
                "company": None,
                "report_period": 2024,
                "metric": True,
                "question": "收入是128.6亿元吗？",
                "reference": {"display": "128.6亿元", "value": 128.6},
            },
            {"id": "float-id", "company": 1.5, "unit": 2, "reference": {"unit": 2.5}},
            {"id": "same", "unit": "2", "reference": {"unit": "2"}},
            {
                "id": "yuan",
                "unit": "万元",
                "question": "1亿元",
                "reference": {"unit": "亿元", "display": "1亿元"},
            },
            {},
        ],
        data_name="mem",
    )
    assert report["summary"] == {
        "n": 5,
        "n_listed": 5,
        "n_with_unit": 3,
        "n_without_unit": 2,
        "n_with_reference_unit": 3,
        "n_without_reference_unit": 2,
        "n_same_unit": 1,
        "n_conversion": 2,
        "n_incomplete": 2,
    }
    _assert_partition(report["summary"])
    by_id = {row["id"]: row for row in report["items"]}
    assert list(by_id) == ["5", "float-id", "same", "yuan", None]
    assert by_id["5"]["company"] is None
    assert by_id["5"]["report_period"] == "2024"
    assert by_id["5"]["metric"] == "True"
    assert by_id["5"]["unit"] is None
    assert by_id["5"]["reference_unit"] is None
    assert by_id["float-id"]["company"] == "1.5"
    assert by_id["float-id"]["unit"] == "2"
    assert by_id["float-id"]["reference_unit"] == "2.5"
    assert by_id["same"]["unit"] == "2"
    assert by_id["same"]["reference_unit"] == "2"
    assert by_id["yuan"]["unit"] == "万元"
    assert by_id["yuan"]["reference_unit"] == "亿元"
    assert by_id[None]["unit"] is None
    assert by_id[None]["reference_unit"] is None
    assert report["by_unit"] == [
        {"key": None, "n": 2},
        {"key": "2", "n": 2},
        {"key": "万元", "n": 1},
    ]
    money = collect_list_units(
        [
            {
                "id": 5,
                "company": None,
                "report_period": 2024,
                "metric": True,
                "question": "收入是128.6亿元吗？",
                "reference": {"display": "128.6亿元", "value": 128.6},
            },
            {"id": "float-id", "company": 1.5, "unit": 2, "reference": {"unit": 2.5}},
            {"id": "same", "unit": "2", "reference": {"unit": "2"}},
            {
                "id": "yuan",
                "unit": "万元",
                "question": "1亿元",
                "reference": {"unit": "亿元", "display": "1亿元"},
            },
            {},
        ],
        data_name="mem",
        kind="money",
    )
    assert money["items"] == []
    percent = collect_list_units(
        [
            {"id": "yuan", "unit": "万元", "reference": {"unit": "亿元"}},
            {"id": "blank", "unit": "", "reference": {"unit": "percent"}},
            {"id": "ws", "unit": " percent ", "reference": {"unit": "percent"}},
        ],
        data_name="mem",
        kind="percent",
    )
    assert percent["items"] == []
    text = render_list_units_text(report)
    assert "128.6" not in text
    assert "收入是" not in text
    assert "1亿元" not in text
    assert "unit=(none)" in text
    assert "company=1.5" in text
    assert "reference_unit=2.5" in text
    assert "metric=True" in text
    assert "metric=true" not in text
    assert "unit=万元" in text
    assert "reference_unit=亿元" in text


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown kind"):
        collect_list_units([], data_name="x", kind="nope")

    with pytest.raises(SystemExit) as exc:
        main(["list-units", "--kind", "nope"])
    assert exc.value.code == 2


def test_list_units_writes_nothing_and_needs_no_pred(
    tmp_path: Path, gold_path: Path, monkeypatch
) -> None:
    loaded: list[Path] = []
    real_load = load_jsonl

    def spy(path: Path) -> list[dict]:
        loaded.append(Path(path))
        return real_load(path)

    def fail_grade(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-units must not grade")

    def fail_qc(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-units must not run qc")

    def fail_schema(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-units must not load the schema")

    def fail_conventions(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-units must not read field_conventions.yaml")

    def fail_parse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-units must not parse amounts")

    monkeypatch.setattr("fin_qa_eval.cli.load_jsonl", spy)
    monkeypatch.setattr("fin_qa_eval.cli.grade", fail_grade)
    monkeypatch.setattr("fin_qa_eval.cli.run_qc", fail_qc)
    monkeypatch.setattr("fin_qa_eval.cli.load_schema", fail_schema)
    monkeypatch.setattr("fin_qa_eval.schema.load_conventions", fail_conventions)
    monkeypatch.setattr("fin_qa_eval.units.parse_amounts", fail_parse)
    monkeypatch.setattr("fin_qa_eval.units.parse_first_amount", fail_parse)
    monkeypatch.chdir(tmp_path)
    buf = io.StringIO()
    assert main(["list-units", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert text.startswith(_SHIPPED_HEADER + "\n")
    assert loaded == [gold_path]
    assert list(tmp_path.iterdir()) == []


def test_help_lists_unit_filters(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["list-units", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "list-units" in help_text
    for flag in (
        "--data",
        "--schema",
        "--format",
        "--company",
        "--metric",
        "--period",
        "--id",
        "--unit",
        "--reference-unit",
        "--kind",
    ):
        assert flag in help_text
    for kind in (
        "with_unit",
        "missing_unit",
        "with_reference_unit",
        "missing_reference_unit",
        "same_unit",
        "conversion",
        "incomplete",
        "money",
        "percent",
    ):
        assert kind in help_text

    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    root = capsys.readouterr().out
    assert "list-units" in root
    assert "asked unit and reference unit" in root
    assert "including conversion items" in root
    assert "list-conventions" in root


def _assert_partition(summary: dict) -> None:
    assert summary["n_with_unit"] + summary["n_without_unit"] == summary["n_listed"]
    assert (
        summary["n_with_reference_unit"] + summary["n_without_reference_unit"]
        == summary["n_listed"]
    )
    assert (
        summary["n_same_unit"] + summary["n_conversion"] + summary["n_incomplete"]
        == summary["n_listed"]
    )


def _measure(gold: list[dict]) -> dict:
    """Independent count of the shipped file, using the optional-string rule."""

    n_with_unit = 0
    n_with_reference_unit = 0
    n_same_unit = 0
    n_conversion = 0
    n_incomplete = 0
    for item in gold:
        unit = item.get("unit")
        has_unit = isinstance(unit, str) and unit != ""
        reference = item.get("reference")
        reference_unit = reference.get("unit") if isinstance(reference, dict) else None
        has_reference_unit = isinstance(reference_unit, str) and reference_unit != ""
        if has_unit:
            n_with_unit += 1
        if has_reference_unit:
            n_with_reference_unit += 1
        if has_unit and has_reference_unit and unit == reference_unit:
            n_same_unit += 1
        elif has_unit and has_reference_unit:
            n_conversion += 1
        else:
            n_incomplete += 1
    n = len(gold)
    return {
        "n": n,
        "n_listed": n,
        "n_with_unit": n_with_unit,
        "n_without_unit": n - n_with_unit,
        "n_with_reference_unit": n_with_reference_unit,
        "n_without_reference_unit": n - n_with_reference_unit,
        "n_same_unit": n_same_unit,
        "n_conversion": n_conversion,
        "n_incomplete": n_incomplete,
    }


def _is_money(unit: object) -> bool:
    return isinstance(unit, str) and unit != "" and is_money(unit)


def _is_percent(unit: object) -> bool:
    return isinstance(unit, str) and unit != "" and is_percent(unit)


def _nonempty(value: object) -> bool:
    return isinstance(value, str) and value != ""


def _assert_json_omits_banned_keys(raw: str) -> None:
    for key in (
        "question",
        "source_text",
        "evidence_span",
        "distractors",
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
            refusal = reference.get("refusal_reason")
            if isinstance(refusal, str) and refusal:
                assert refusal not in text


def _synthetic_rows() -> list[dict]:
    return [
        {
            "id": "ok-1",
            "company": "甲公司",
            "report_period": "2024Q3",
            "metric": "revenue",
            "unit": "CNY_hundred_million",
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
            "id": "conv-1",
            "company": "乙公司",
            "report_period": "2024FY",
            "metric": "revenue",
            "unit": "CNY_ten_thousand",
            "question": "换算成万元是多少？",
            "reference": {
                "value": 356.2,
                "unit": "CNY_hundred_million",
                "display": "356.2亿元",
            },
        },
        {
            "id": "missing-r",
            "company": "丙公司",
            "report_period": "2025Q1",
            "metric": "net_profit",
            "unit": "CNY",
            "reference_unit": "CNY_million",
            "question": "不该当单位",
            "source_text": _SOURCE,
        },
        {
            "id": "null-r",
            "company": "丁公司",
            "report_period": "2023FY",
            "metric": "revenue_yoy",
            "unit": "percent",
            "reference": None,
        },
        {
            "id": "list-r",
            "company": "戊公司",
            "report_period": "2022FY",
            "metric": "revenue",
            "unit": "CNY_million",
            "reference": ["CNY"],
        },
        {
            "id": "str-r",
            "company": "己公司",
            "report_period": "2021FY",
            "metric": "revenue",
            "unit": "percent",
            "reference": "percent",
        },
        {
            "id": "empty-u",
            "company": "",
            "report_period": "",
            "metric": "",
            "unit": "",
            "reference": {"unit": ""},
        },
        {
            "id": "ws-u",
            "company": "庚公司",
            "report_period": "2020FY",
            "metric": "net_profit",
            "unit": "  ",
            "reference": {"unit": "  "},
        },
        {
            "id": "typed",
            "company": 7,
            "report_period": True,
            "metric": 3.5,
            "unit": 1,
            "reference": {"unit": False},
        },
        {
            "id": "spaced",
            "company": "甲 公司",
            "report_period": "a=b",
            "metric": "net profit",
            "unit": "a b",
            "reference": {"unit": "x=y"},
        },
        {
            "id": "partial",
            "unit": "percent",
            "reference": {"value": 12.5, "display": "12.5%"},
            "question": "同比是多少？",
        },
        {
            "id": 5,
            "reference": {"unit": "CNY"},
            "question": "按亿元是多少？",
        },
    ]


def _run(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    code = main(argv, stdout=buf)
    return code, buf.getvalue()
