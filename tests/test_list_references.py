"""Reference-answer inventory. Shipped counts were measured on the eval set."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from fin_qa_eval.cli import main
from fin_qa_eval.list_references import collect_list_references, render_list_references_text
from fin_qa_eval.loader import load_jsonl

_ROW_KEYS = [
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
]

_SUMMARY_KEYS = [
    "n",
    "n_listed",
    "n_answerable",
    "n_unanswerable",
    "n_calculated",
    "n_not_calculated",
    "n_with_value",
    "n_without_value",
]

_FILTER_KEYS = ["company", "metric", "period", "id", "refusal", "kind"]

_OPEN_FILTERS = {
    "company": None,
    "metric": None,
    "period": None,
    "id": None,
    "refusal": None,
    "kind": None,
}

_SHIPPED_SUMMARY = {
    "n": 38,
    "n_listed": 38,
    "n_answerable": 32,
    "n_unanswerable": 6,
    "n_calculated": 4,
    "n_not_calculated": 34,
    "n_with_value": 32,
    "n_without_value": 6,
}

_SHIPPED_HEADER = (
    "list-references items=38 listed=38 answerable=32 unanswerable=6 "
    "calculated=4 not_calculated=34 with_value=32 without_value=6"
)

_SHIPPED_BY_REFUSAL = [
    {"refusal_reason": None, "count": 32},
    {"refusal_reason": "insufficient_evidence", "count": 3},
    {"refusal_reason": "convention_conflict", "count": 1},
    {"refusal_reason": "out_of_scope", "count": 1},
    {"refusal_reason": "unit_ambiguous", "count": 1},
]

_BANNED = {"question", "source_text", "evidence_span", "distractors"}

_QUESTION = "这道题不该出现"
_SOURCE = "【虚构示例，非真实披露】原文"
_EVIDENCE = "不该打印的跨度"
_DISTRACTOR = "干扰项不该出现"


def _answerable(item: dict) -> bool:
    reference = item.get("reference")
    return isinstance(reference, dict) and reference.get("answerable") is True


def _calculated(item: dict) -> bool:
    return item.get("requires_calculation") is True


def _has_value(item: dict) -> bool:
    reference = item.get("reference")
    if not isinstance(reference, dict):
        return False
    value = reference.get("value")
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _refusal(item: dict) -> str | None:
    reference = item.get("reference")
    if not isinstance(reference, dict):
        return None
    value = reference.get("refusal_reason")
    if value is None:
        return None
    return value if isinstance(value, str) else str(value)


def test_shipped_eval_set_lists_references_in_file_order(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)
    report = collect_list_references(gold, data_name="data/samples/eval_set.jsonl")
    assert list(report) == ["data", "summary", "filters", "by_refusal", "items"]
    assert list(report["summary"]) == _SUMMARY_KEYS
    assert report["summary"] == _SHIPPED_SUMMARY
    assert report["filters"] == _OPEN_FILTERS
    assert report["by_refusal"] == _SHIPPED_BY_REFUSAL
    assert [row["id"] for row in report["items"]] == [item["id"] for item in gold]
    assert sum(row["count"] for row in report["by_refusal"]) == 38
    _assert_partitions(report["summary"])

    for row, item in zip(report["items"], gold):
        assert list(row) == _ROW_KEYS
        assert _BANNED.isdisjoint(row)
        assert row["answerable"] is _answerable(item)
        assert row["requires_calculation"] is _calculated(item)
        assert (row["value"] is not None) is _has_value(item)
        assert row["refusal_reason"] == _refusal(item)
        assert row["item_unit"] == item.get("unit")

    first = report["items"][0]
    assert first == {
        "id": "xlkj-2024q3-revenue",
        "company": "星澜科技",
        "report_period": "2024Q3",
        "metric": "revenue",
        "item_unit": "CNY_hundred_million",
        "answerable": True,
        "value": 128.6,
        "unit": "CNY_hundred_million",
        "display": "128.6亿元",
        "refusal_reason": None,
        "requires_calculation": False,
    }
    yoy = _by_id(report, "xlkj-2024q3-revenue-yoy")
    assert yoy["answerable"] is True
    assert yoy["requires_calculation"] is True
    assert yoy["value"] == 14.41
    assert yoy["unit"] == "percent"
    assert yoy["item_unit"] == "percent"
    assert yoy["display"] == "同比+14.41%"
    assert yoy["refusal_reason"] is None
    wanyuan = _by_id(report, "bcyy-2024fy-revenue-wanyuan")
    assert wanyuan["value"] == 3562000
    assert isinstance(wanyuan["value"], int)
    assert wanyuan["item_unit"] == "CNY_ten_thousand"
    assert wanyuan["unit"] == "CNY_ten_thousand"
    assert wanyuan["display"] == "3,562,000万元"
    whole = _by_id(report, "bcyy-2024fy-ocf")
    assert whole["value"] == 53.0
    assert isinstance(whole["value"], float)
    negative = _by_id(report, "qhne-2024fy-ocf")
    assert negative["value"] == -3.8
    assert negative["display"] == "-3.8亿元"
    assert negative["requires_calculation"] is False
    refused = _by_id(report, "xlkj-2024q3-deducted-np")
    assert refused["answerable"] is False
    assert refused["value"] is None
    assert refused["unit"] is None
    assert refused["item_unit"] == "CNY_hundred_million"
    assert refused["display"] == "拒答：片段未披露扣除非经常性损益后的净利润"
    assert refused["refusal_reason"] == "insufficient_evidence"
    assert refused["requires_calculation"] is False
    assert sum(1 for row in report["items"] if row["requires_calculation"]) == 4
    assert [row["id"] for row in report["items"] if row["requires_calculation"]] == [
        "xlkj-2024q3-revenue-yoy",
        "xlkj-2024q3-ocf-yoy",
        "blsp-2024fy-revenue-yoy",
        "blsp-2024fy-net-profit-yoy",
    ]

    text = render_list_references_text(report)
    lines = text.splitlines()
    assert lines[0] == _SHIPPED_HEADER
    assert "filters " not in text
    assert "None" not in text
    assert "【虚构示例" not in text
    assert "按合并口径、不含税" not in text
    assert "母公司营业收入86.2亿元" not in text
    assert "公司合并口径实现营业收入128.6亿元" not in text
    assert "question=" not in text
    assert "source_text=" not in text
    assert "evidence_span=" not in text
    assert "distractors=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert lines[1:7] == [
        "by_refusal:",
        "  (none) count=32",
        "  insufficient_evidence count=3",
        "  convention_conflict count=1",
        "  out_of_scope count=1",
        "  unit_ambiguous count=1",
    ]
    assert len(lines) == 45
    assert lines[7] == (
        "xlkj-2024q3-revenue company=星澜科技 period=2024Q3 metric=revenue "
        "item_unit=CNY_hundred_million answerable=true value=128.6 "
        "unit=CNY_hundred_million display=128.6亿元 refusal_reason=(none) "
        "requires_calculation=false"
    )
    assert (
        "xlkj-2024q3-revenue-yoy company=星澜科技 period=2024Q3 metric=revenue_yoy "
        "item_unit=percent answerable=true value=14.41 unit=percent "
        "display=同比+14.41% refusal_reason=(none) requires_calculation=true"
    ) in lines
    assert (
        "xlkj-2024q3-deducted-np company=星澜科技 period=2024Q3 metric=net_profit "
        "item_unit=CNY_hundred_million answerable=false value=(none) unit=(none) "
        "display=拒答：片段未披露扣除非经常性损益后的净利润 "
        "refusal_reason=insufficient_evidence requires_calculation=false"
    ) in lines
    assert any("value=3562000 " in line and "display=3,562,000万元 " in line for line in lines)
    assert any("value=53.0 " in line for line in lines)
    assert any("value=-3.8 " in line and "display=-3.8亿元 " in line for line in lines)
    assert text.index("xlkj-2024q3-revenue ") < text.index("bcyy-2024fy-revenue-wanyuan ")


def test_json_format_matches_collector(repo_root: Path, gold_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(repo_root)
    code, raw = _run(["list-references", "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    assert raw.startswith("{\n  \"data\"")
    assert "None" not in raw
    assert "【虚构示例" not in raw
    assert "按合并口径、不含税" not in raw
    assert '"question"' not in raw
    assert '"source_text"' not in raw
    assert '"evidence_span"' not in raw
    assert '"distractors"' not in raw
    payload = json.loads(raw)
    expected = collect_list_references(
        load_jsonl(gold_path),
        data_name="data/samples/eval_set.jsonl",
    )
    assert payload == expected
    assert payload["data"] == "data/samples/eval_set.jsonl"
    assert list(payload) == ["data", "summary", "filters", "by_refusal", "items"]
    assert list(payload["summary"]) == _SUMMARY_KEYS
    assert payload["summary"] == _SHIPPED_SUMMARY
    assert list(payload["filters"]) == _FILTER_KEYS
    assert list(payload["by_refusal"][0]) == ["refusal_reason", "count"]
    assert payload["by_refusal"] == _SHIPPED_BY_REFUSAL
    assert list(payload["items"][0]) == _ROW_KEYS
    assert payload["items"][0]["value"] == 128.6
    assert "星澜科技" in raw
    assert "128.6亿元" in raw


def test_filters_are_exact_and_anded(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)

    code, raw = _run(
        ["list-references", "--data", str(gold_path), "--format", "json", "--company", "星澜科技"]
    )
    assert code == 0
    company = json.loads(raw)
    assert company["summary"]["n"] == 38
    assert company["summary"] == {
        "n": 38,
        "n_listed": 6,
        "n_answerable": 5,
        "n_unanswerable": 1,
        "n_calculated": 2,
        "n_not_calculated": 4,
        "n_with_value": 5,
        "n_without_value": 1,
    }
    assert [row["id"] for row in company["items"]] == [
        item["id"] for item in gold if item["company"] == "星澜科技"
    ]
    assert company["filters"]["company"] == "星澜科技"
    assert company["by_refusal"] == [
        {"refusal_reason": None, "count": 5},
        {"refusal_reason": "insufficient_evidence", "count": 1},
    ]
    assert all(row["company"] == "星澜科技" for row in company["items"])

    code, raw = _run(
        ["list-references", "--data", str(gold_path), "--format", "json", "--metric", "revenue"]
    )
    assert code == 0
    metric = json.loads(raw)
    assert [row["id"] for row in metric["items"]] == [
        item["id"] for item in gold if item["metric"] == "revenue"
    ]
    assert metric["summary"]["n_listed"] == 11
    assert metric["filters"]["metric"] == "revenue"

    code, raw = _run(
        ["list-references", "--data", str(gold_path), "--format", "json", "--period", "2024Q3"]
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
            "list-references",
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
    assert one["summary"]["n_answerable"] == 1
    assert one["summary"]["n_with_value"] == 1
    assert one["summary"]["n_calculated"] == 0
    assert one["filters"]["id"] == "xlkj-2024q3-revenue"
    assert one["items"][0]["value"] == 128.6

    code, raw = _run(
        [
            "list-references",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--refusal",
            "unit_ambiguous",
        ]
    )
    assert code == 0
    refused = json.loads(raw)
    assert [row["id"] for row in refused["items"]] == ["lqwl-2025q1-unit-ambiguous"]
    assert refused["items"][0]["answerable"] is False
    assert refused["items"][0]["value"] is None
    assert refused["items"][0]["refusal_reason"] == "unit_ambiguous"
    assert refused["summary"]["n_listed"] == 1
    assert refused["summary"]["n_unanswerable"] == 1
    assert refused["summary"]["n_without_value"] == 1
    assert refused["by_refusal"] == [{"refusal_reason": "unit_ambiguous", "count": 1}]

    code, raw = _run(
        [
            "list-references",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--refusal",
            "insufficient_evidence",
        ]
    )
    assert code == 0
    insufficient = json.loads(raw)
    assert insufficient["summary"]["n_listed"] == 3
    assert insufficient["summary"]["n_answerable"] == 0
    assert {row["id"] for row in insufficient["items"]} == {
        "xlkj-2024q3-deducted-np",
        "bcyy-2024fy-parent-np",
        "lqwl-2025q1-ocf",
    }

    code, raw = _run(
        ["list-references", "--data", str(gold_path), "--format", "json", "--kind", "calculated"]
    )
    assert code == 0
    calculated = json.loads(raw)
    assert calculated["summary"]["n_listed"] == 4
    assert calculated["summary"]["n_calculated"] == 4
    assert calculated["summary"]["n_not_calculated"] == 0
    assert calculated["summary"]["n_answerable"] == 4
    assert calculated["summary"]["n_with_value"] == 4
    assert [row["id"] for row in calculated["items"]] == [
        "xlkj-2024q3-revenue-yoy",
        "xlkj-2024q3-ocf-yoy",
        "blsp-2024fy-revenue-yoy",
        "blsp-2024fy-net-profit-yoy",
    ]
    assert all(row["requires_calculation"] is True for row in calculated["items"])
    assert calculated["filters"]["kind"] == "calculated"

    code, raw = _run(
        [
            "list-references",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--kind",
            "not_calculated",
        ]
    )
    assert code == 0
    plain = json.loads(raw)
    assert plain["summary"]["n_listed"] == 34
    assert plain["summary"]["n_calculated"] == 0
    assert plain["summary"]["n_not_calculated"] == 34
    assert all(row["requires_calculation"] is False for row in plain["items"])

    code, raw = _run(
        ["list-references", "--data", str(gold_path), "--format", "json", "--kind", "answerable"]
    )
    assert code == 0
    answerable = json.loads(raw)
    assert answerable["summary"]["n_listed"] == 32
    assert answerable["summary"]["n_answerable"] == 32
    assert answerable["summary"]["n_unanswerable"] == 0
    assert answerable["summary"]["n_with_value"] == 32

    code, raw = _run(
        ["list-references", "--data", str(gold_path), "--format", "json", "--kind", "unanswerable"]
    )
    assert code == 0
    unanswerable = json.loads(raw)
    assert unanswerable["summary"]["n_listed"] == 6
    assert unanswerable["summary"]["n_answerable"] == 0
    assert unanswerable["summary"]["n_unanswerable"] == 6
    assert unanswerable["summary"]["n_with_value"] == 0
    assert unanswerable["summary"]["n_without_value"] == 6
    assert all(row["value"] is None for row in unanswerable["items"])

    code, raw = _run(
        [
            "list-references",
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
            "--kind",
            "answerable",
        ]
    )
    assert code == 0
    combined = json.loads(raw)
    assert [row["id"] for row in combined["items"]] == ["xlkj-2024q3-revenue"]
    assert combined["summary"]["n_listed"] == 1
    assert combined["filters"]["company"] == "星澜科技"
    assert combined["filters"]["metric"] == "revenue"
    assert combined["filters"]["period"] == "2024Q3"
    assert combined["filters"]["kind"] == "answerable"
    assert combined["filters"]["refusal"] is None

    code, raw = _run(
        [
            "list-references",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--company",
            "星澜科技",
            "--kind",
            "calculated",
        ]
    )
    assert code == 0
    xinglan_calc = json.loads(raw)
    assert [row["id"] for row in xinglan_calc["items"]] == [
        "xlkj-2024q3-revenue-yoy",
        "xlkj-2024q3-ocf-yoy",
    ]
    assert xinglan_calc["summary"]["n_listed"] == 2
    assert xinglan_calc["summary"]["n"] == 38

    code, text = _run(
        [
            "list-references",
            "--data",
            str(gold_path),
            "--refusal",
            "insufficient_evidence",
            "--company",
            "星澜科技",
        ]
    )
    assert code == 0
    assert text.startswith(
        "list-references items=38 listed=1 answerable=0 unanswerable=1 "
        "calculated=0 not_calculated=1 with_value=0 without_value=1\n"
    )
    assert "filters company=星澜科技 refusal=insufficient_evidence\n" in text
    assert "by_refusal:\n  insufficient_evidence count=1\n" in text
    assert "xlkj-2024q3-deducted-np " in text
    assert "lqwl-2025q1-ocf" not in text

    code, text = _run(
        [
            "list-references",
            "--data",
            str(gold_path),
            "--refusal",
            "unit_ambiguous",
            "--company",
            "星澜科技",
        ]
    )
    assert code == 0
    assert text == (
        "list-references items=38 listed=0 answerable=0 unanswerable=0 "
        "calculated=0 not_calculated=0 with_value=0 without_value=0\n"
        "filters company=星澜科技 refusal=unit_ambiguous\n"
        "no references\n"
    )
    assert "by_refusal:" not in text

    code, text = _run(["list-references", "--data", str(gold_path), "--company", "星澜"])
    assert code == 0
    assert "listed=0" in text
    assert "filters company=星澜\n" in text
    assert text.endswith("no references\n")
    assert "xlkj-2024q3-revenue" not in text

    code, raw = _run(
        [
            "list-references",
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
            "--refusal",
            "not-a-reason",
            "--kind",
            "answerable",
        ]
    )
    assert code == 0
    empty = json.loads(raw)
    assert empty["summary"]["n"] == 38
    assert empty["summary"]["n_listed"] == 0
    assert empty["summary"]["n_answerable"] == 0
    assert empty["summary"]["n_unanswerable"] == 0
    assert empty["summary"]["n_calculated"] == 0
    assert empty["summary"]["n_not_calculated"] == 0
    assert empty["summary"]["n_with_value"] == 0
    assert empty["summary"]["n_without_value"] == 0
    assert empty["items"] == []
    assert empty["by_refusal"] == []
    assert "None" not in raw

    code, text = _run(
        [
            "list-references",
            "--data",
            str(gold_path),
            "--company",
            "no such co",
            "--metric",
            "a=b",
        ]
    )
    assert code == 0
    assert text.startswith(
        "list-references items=38 listed=0 answerable=0 unanswerable=0 "
        "calculated=0 not_calculated=0 with_value=0 without_value=0\n"
    )
    assert 'filters company="no such co" metric="a=b"\n' in text
    assert text.endswith("no references\n")
    assert not text.endswith("\n\n")
    assert "by_refusal:" not in text


def test_schema_flag_is_accepted_and_unused(tmp_path: Path, gold_path: Path) -> None:
    code, text = _run(
        [
            "list-references",
            "--data",
            str(gold_path),
            "--schema",
            str(tmp_path / "no-such-schema.json"),
        ]
    )
    assert code == 0
    assert text.startswith(_SHIPPED_HEADER + "\n")


def test_missing_data_file_exits_2(tmp_path: Path, capsys) -> None:
    code = main(["list-references", "--data", str(tmp_path / "missing.jsonl")])
    assert code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")

    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json}\n", encoding="utf-8")
    assert main(["list-references", "--data", str(bad)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")


def test_empty_file_prints_no_references(tmp_path: Path) -> None:
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    code, text = _run(["list-references", "--data", str(path)])
    assert code == 0
    assert text == (
        "list-references items=0 listed=0 answerable=0 unanswerable=0 "
        "calculated=0 not_calculated=0 with_value=0 without_value=0\n"
        "no references\n"
    )
    assert "by_refusal:" not in text

    code, raw = _run(["list-references", "--data", str(path), "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    payload = json.loads(raw)
    assert payload["summary"] == {
        "n": 0,
        "n_listed": 0,
        "n_answerable": 0,
        "n_unanswerable": 0,
        "n_calculated": 0,
        "n_not_calculated": 0,
        "n_with_value": 0,
        "n_without_value": 0,
    }
    assert payload["items"] == []
    assert payload["by_refusal"] == []
    assert payload["filters"] == _OPEN_FILTERS
    assert list(payload) == ["data", "summary", "filters", "by_refusal", "items"]


def test_partial_missing_and_non_numeric_references(tmp_path: Path) -> None:
    path = tmp_path / "tiny.jsonl"
    rows = [
        {
            "id": "yoy-1",
            "company": "甲公司",
            "report_period": "2024Q3",
            "metric": "revenue_yoy",
            "unit": "percent",
            "question": _QUESTION,
            "source_text": _SOURCE,
            "evidence_span": _EVIDENCE,
            "distractors": [
                {"span": _DISTRACTOR, "reason": "parent_scope", "value": 1, "unit": "CNY"}
            ],
            "reference": {
                "answerable": True,
                "value": 14.41,
                "unit": "percent",
                "display": "同比+14.41%",
                "refusal_reason": None,
            },
            "requires_calculation": True,
        },
        {
            "id": "wan-1",
            "company": "甲公司",
            "report_period": "2024FY",
            "metric": "revenue",
            "unit": "CNY_hundred_million",
            "reference": {
                "answerable": True,
                "value": 3562000,
                "unit": "CNY_ten_thousand",
                "display": "3,562,000万元",
                "refusal_reason": None,
            },
            "requires_calculation": False,
        },
        {
            "id": "partial-1",
            "company": "乙公司",
            "report_period": "2024H1",
            "metric": "net_profit",
            "unit": "CNY",
            "reference": {"answerable": True},
        },
        {
            "id": "missing-ref",
            "company": "丙公司",
            "report_period": "2025Q1",
            "metric": "operating_cashflow",
            "unit": "CNY_hundred_million",
        },
        {
            "id": "null-ref",
            "company": "丙公司",
            "report_period": "2025Q1",
            "metric": "revenue",
            "unit": None,
            "reference": None,
            "requires_calculation": False,
        },
        {
            "id": "bad-ref",
            "company": "丁公司",
            "report_period": "2023FY",
            "metric": "revenue",
            "reference": "nope",
            "requires_calculation": "true",
        },
        {
            "id": "list-ref",
            "company": "丁公司",
            "report_period": "2023FY",
            "metric": "net_profit",
            "reference": [{"answerable": True, "value": 1}],
            "requires_calculation": 1,
        },
        {
            "id": "str-val",
            "company": "甲 公司",
            "report_period": "a=b",
            "metric": "net profit",
            "unit": "CNY",
            "reference": {
                "answerable": False,
                "value": "128.6",
                "unit": "CNY",
                "display": "a=b 拒答",
                "refusal_reason": "unit ambiguous",
            },
            "requires_calculation": False,
        },
        {
            "id": "bool-val",
            "company": "戊公司",
            "report_period": "2022FY",
            "metric": "revenue",
            "unit": "CNY",
            "reference": {
                "answerable": True,
                "value": True,
                "unit": "CNY",
                "display": "true",
                "refusal_reason": None,
            },
            "requires_calculation": False,
        },
        {
            "id": "zero-val",
            "company": "己公司",
            "report_period": "2021FY",
            "metric": "net_profit",
            "unit": "CNY",
            "reference": {
                "answerable": True,
                "value": 0,
                "unit": "CNY",
                "display": "0元",
                "refusal_reason": None,
            },
            "requires_calculation": False,
        },
        {
            "id": "neg-yoy",
            "company": "庚公司",
            "report_period": "2020FY",
            "metric": "net_profit_yoy",
            "unit": "percent",
            "reference": {
                "answerable": True,
                "value": -31.67,
                "unit": "percent",
                "display": "同比-31.67%",
                "refusal_reason": None,
            },
            "requires_calculation": True,
        },
        {
            "id": "float-whole",
            "company": "辛公司",
            "report_period": "2019FY",
            "metric": "operating_cashflow",
            "unit": "CNY_hundred_million",
            "reference": {
                "answerable": True,
                "value": 53.0,
                "unit": "CNY_hundred_million",
                "display": "53.0亿元",
                "refusal_reason": None,
            },
            "requires_calculation": False,
        },
        {
            "id": "strict-ans",
            "company": "壬公司",
            "report_period": "2018FY",
            "metric": "revenue",
            "reference": {
                "answerable": "true",
                "value": 1.5,
                "unit": 7,
                "display": 8,
                "refusal_reason": "insufficient_evidence",
            },
            "requires_calculation": False,
        },
        {
            "id": "empty-str",
            "company": "",
            "report_period": "",
            "metric": "",
            "unit": "",
            "reference": {
                "answerable": False,
                "value": [1],
                "unit": "",
                "display": "",
                "refusal_reason": "",
            },
            "requires_calculation": False,
        },
        {
            "id": "tie-a1",
            "company": "癸公司",
            "report_period": "2017FY",
            "metric": "revenue",
            "unit": "CNY",
            "reference": {"answerable": False, "refusal_reason": "a-reason"},
        },
        {
            "id": "tie-a2",
            "company": "癸公司",
            "report_period": "2017FY",
            "metric": "revenue",
            "unit": "CNY",
            "reference": {"answerable": False, "refusal_reason": "a-reason"},
        },
        {
            "id": "tie-b1",
            "company": "癸公司",
            "report_period": "2017FY",
            "metric": "revenue",
            "unit": "CNY",
            "reference": {"answerable": False, "refusal_reason": "b-reason"},
        },
        {
            "id": "tie-b2",
            "company": "癸公司",
            "report_period": "2017FY",
            "metric": "revenue",
            "unit": "CNY",
            "reference": {"answerable": False, "refusal_reason": "b-reason"},
        },
    ]
    path.write_text(
        "# comment\n\n" + "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    assert len(rows) == 18

    code, text = _run(["list-references", "--data", str(path)])
    assert code == 0
    assert text == (
        "list-references items=18 listed=18 answerable=7 unanswerable=11 "
        "calculated=2 not_calculated=16 with_value=6 without_value=12\n"
        "by_refusal:\n"
        "  (none) count=11\n"
        "  a-reason count=2\n"
        "  b-reason count=2\n"
        '  "" count=1\n'
        "  insufficient_evidence count=1\n"
        '  "unit ambiguous" count=1\n'
        "yoy-1 company=甲公司 period=2024Q3 metric=revenue_yoy "
        "item_unit=percent answerable=true value=14.41 unit=percent "
        "display=同比+14.41% refusal_reason=(none) requires_calculation=true\n"
        "wan-1 company=甲公司 period=2024FY metric=revenue "
        "item_unit=CNY_hundred_million answerable=true value=3562000 "
        "unit=CNY_ten_thousand display=3,562,000万元 refusal_reason=(none) "
        "requires_calculation=false\n"
        "partial-1 company=乙公司 period=2024H1 metric=net_profit "
        "item_unit=CNY answerable=true value=(none) unit=(none) display=(none) "
        "refusal_reason=(none) requires_calculation=false\n"
        "missing-ref company=丙公司 period=2025Q1 metric=operating_cashflow "
        "item_unit=CNY_hundred_million answerable=false value=(none) unit=(none) "
        "display=(none) refusal_reason=(none) requires_calculation=false\n"
        "null-ref company=丙公司 period=2025Q1 metric=revenue "
        "item_unit=(none) answerable=false value=(none) unit=(none) display=(none) "
        "refusal_reason=(none) requires_calculation=false\n"
        "bad-ref company=丁公司 period=2023FY metric=revenue "
        "item_unit=(none) answerable=false value=(none) unit=(none) display=(none) "
        "refusal_reason=(none) requires_calculation=false\n"
        "list-ref company=丁公司 period=2023FY metric=net_profit "
        "item_unit=(none) answerable=false value=(none) unit=(none) display=(none) "
        "refusal_reason=(none) requires_calculation=false\n"
        'str-val company="甲 公司" period="a=b" metric="net profit" '
        "item_unit=CNY answerable=false value=(none) unit=CNY "
        'display="a=b 拒答" refusal_reason="unit ambiguous" requires_calculation=false\n'
        "bool-val company=戊公司 period=2022FY metric=revenue "
        "item_unit=CNY answerable=true value=(none) unit=CNY display=true "
        "refusal_reason=(none) requires_calculation=false\n"
        "zero-val company=己公司 period=2021FY metric=net_profit "
        "item_unit=CNY answerable=true value=0 unit=CNY display=0元 "
        "refusal_reason=(none) requires_calculation=false\n"
        "neg-yoy company=庚公司 period=2020FY metric=net_profit_yoy "
        "item_unit=percent answerable=true value=-31.67 unit=percent "
        "display=同比-31.67% refusal_reason=(none) requires_calculation=true\n"
        "float-whole company=辛公司 period=2019FY metric=operating_cashflow "
        "item_unit=CNY_hundred_million answerable=true value=53.0 "
        "unit=CNY_hundred_million display=53.0亿元 refusal_reason=(none) "
        "requires_calculation=false\n"
        "strict-ans company=壬公司 period=2018FY metric=revenue "
        "item_unit=(none) answerable=false value=1.5 unit=7 display=8 "
        "refusal_reason=insufficient_evidence requires_calculation=false\n"
        'empty-str company="" period="" metric="" item_unit="" '
        'answerable=false value=(none) unit="" display="" refusal_reason="" '
        "requires_calculation=false\n"
        "tie-a1 company=癸公司 period=2017FY metric=revenue "
        "item_unit=CNY answerable=false value=(none) unit=(none) display=(none) "
        "refusal_reason=a-reason requires_calculation=false\n"
        "tie-a2 company=癸公司 period=2017FY metric=revenue "
        "item_unit=CNY answerable=false value=(none) unit=(none) display=(none) "
        "refusal_reason=a-reason requires_calculation=false\n"
        "tie-b1 company=癸公司 period=2017FY metric=revenue "
        "item_unit=CNY answerable=false value=(none) unit=(none) display=(none) "
        "refusal_reason=b-reason requires_calculation=false\n"
        "tie-b2 company=癸公司 period=2017FY metric=revenue "
        "item_unit=CNY answerable=false value=(none) unit=(none) display=(none) "
        "refusal_reason=b-reason requires_calculation=false\n"
    )
    assert "None" not in text
    assert _QUESTION not in text
    assert "【虚构示例" not in text
    assert _EVIDENCE not in text
    assert _DISTRACTOR not in text
    assert "question=" not in text
    assert "source_text=" not in text
    assert "evidence_span=" not in text
    assert "distractors=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")

    code, raw = _run(["list-references", "--data", str(path), "--format", "json"])
    assert code == 0
    assert "None" not in raw
    assert _QUESTION not in raw
    assert "【虚构示例" not in raw
    assert _EVIDENCE not in raw
    assert _DISTRACTOR not in raw
    assert '"question"' not in raw
    assert '"source_text"' not in raw
    assert '"evidence_span"' not in raw
    assert '"distractors"' not in raw
    payload = json.loads(raw)
    assert payload["data"].endswith("tiny.jsonl")
    assert list(payload) == ["data", "summary", "filters", "by_refusal", "items"]
    assert payload["summary"] == {
        "n": 18,
        "n_listed": 18,
        "n_answerable": 7,
        "n_unanswerable": 11,
        "n_calculated": 2,
        "n_not_calculated": 16,
        "n_with_value": 6,
        "n_without_value": 12,
    }
    _assert_partitions(payload["summary"])
    assert payload["filters"] == _OPEN_FILTERS
    assert payload["by_refusal"] == [
        {"refusal_reason": None, "count": 11},
        {"refusal_reason": "a-reason", "count": 2},
        {"refusal_reason": "b-reason", "count": 2},
        {"refusal_reason": "", "count": 1},
        {"refusal_reason": "insufficient_evidence", "count": 1},
        {"refusal_reason": "unit ambiguous", "count": 1},
    ]
    by_id = {row["id"]: row for row in payload["items"]}
    assert list(by_id) == [row["id"] for row in rows]
    for row in payload["items"]:
        assert list(row) == _ROW_KEYS
        assert _BANNED.isdisjoint(row)
    assert by_id["wan-1"]["item_unit"] == "CNY_hundred_million"
    assert by_id["wan-1"]["unit"] == "CNY_ten_thousand"
    assert by_id["wan-1"]["value"] == 3562000
    assert by_id["partial-1"]["answerable"] is True
    assert by_id["partial-1"]["value"] is None
    assert by_id["partial-1"]["display"] is None
    assert by_id["partial-1"]["requires_calculation"] is False
    assert by_id["missing-ref"]["answerable"] is False
    assert by_id["missing-ref"]["value"] is None
    assert by_id["missing-ref"]["refusal_reason"] is None
    assert by_id["null-ref"]["item_unit"] is None
    assert by_id["null-ref"]["answerable"] is False
    assert by_id["bad-ref"]["requires_calculation"] is False
    assert by_id["bad-ref"]["answerable"] is False
    assert by_id["list-ref"]["requires_calculation"] is False
    assert by_id["list-ref"]["value"] is None
    assert by_id["str-val"]["value"] is None
    assert by_id["str-val"]["display"] == "a=b 拒答"
    assert by_id["str-val"]["refusal_reason"] == "unit ambiguous"
    assert by_id["bool-val"]["value"] is None
    assert by_id["bool-val"]["answerable"] is True
    assert by_id["zero-val"]["value"] == 0
    assert by_id["neg-yoy"]["value"] == -31.67
    assert by_id["neg-yoy"]["requires_calculation"] is True
    assert by_id["float-whole"]["value"] == 53.0
    assert by_id["strict-ans"]["answerable"] is False
    assert by_id["strict-ans"]["value"] == 1.5
    assert by_id["strict-ans"]["unit"] == "7"
    assert by_id["strict-ans"]["display"] == "8"
    assert by_id["empty-str"]["value"] is None
    assert by_id["empty-str"]["unit"] == ""
    assert by_id["empty-str"]["display"] == ""
    assert by_id["empty-str"]["refusal_reason"] == ""
    assert by_id["empty-str"]["company"] == ""

    code, raw = _run(
        [
            "list-references",
            "--data",
            str(path),
            "--format",
            "json",
            "--company",
            "甲公司",
            "--metric",
            "revenue",
            "--period",
            "2024FY",
            "--id",
            "wan-1",
            "--kind",
            "answerable",
        ]
    )
    assert code == 0
    kept = json.loads(raw)
    assert [row["id"] for row in kept["items"]] == ["wan-1"]
    assert kept["summary"]["n"] == 18
    assert kept["summary"]["n_listed"] == 1
    assert kept["summary"]["n_answerable"] == 1
    assert kept["summary"]["n_calculated"] == 0
    assert kept["summary"]["n_with_value"] == 1
    assert kept["items"][0]["item_unit"] != kept["items"][0]["unit"]
    assert kept["filters"] == {
        "company": "甲公司",
        "metric": "revenue",
        "period": "2024FY",
        "id": "wan-1",
        "refusal": None,
        "kind": "answerable",
    }

    code, raw = _run(
        [
            "list-references",
            "--data",
            str(path),
            "--format",
            "json",
            "--company",
            "甲公司",
            "--kind",
            "unanswerable",
        ]
    )
    assert code == 0
    missed = json.loads(raw)
    assert missed["items"] == []
    assert missed["summary"]["n_listed"] == 0
    assert missed["by_refusal"] == []

    code, raw = _run(
        ["list-references", "--data", str(path), "--format", "json", "--kind", "calculated"]
    )
    assert code == 0
    calculated = json.loads(raw)
    assert [row["id"] for row in calculated["items"]] == ["yoy-1", "neg-yoy"]
    assert calculated["summary"]["n_listed"] == 2
    assert calculated["summary"]["n_calculated"] == 2
    assert calculated["summary"]["n_with_value"] == 2

    code, raw = _run(
        ["list-references", "--data", str(path), "--format", "json", "--kind", "not_calculated"]
    )
    assert code == 0
    plain = json.loads(raw)
    assert plain["summary"]["n_listed"] == 16
    assert "partial-1" in {row["id"] for row in plain["items"]}
    assert "bad-ref" in {row["id"] for row in plain["items"]}
    assert "list-ref" in {row["id"] for row in plain["items"]}
    assert "yoy-1" not in {row["id"] for row in plain["items"]}

    code, raw = _run(
        ["list-references", "--data", str(path), "--format", "json", "--kind", "unanswerable"]
    )
    assert code == 0
    unanswerable = json.loads(raw)
    assert unanswerable["summary"]["n_listed"] == 11
    assert "missing-ref" in {row["id"] for row in unanswerable["items"]}
    assert "null-ref" in {row["id"] for row in unanswerable["items"]}
    assert "bad-ref" in {row["id"] for row in unanswerable["items"]}
    assert "list-ref" in {row["id"] for row in unanswerable["items"]}
    assert "partial-1" not in {row["id"] for row in unanswerable["items"]}

    code, raw = _run(
        ["list-references", "--data", str(path), "--format", "json", "--kind", "answerable"]
    )
    assert code == 0
    answerable = json.loads(raw)
    assert answerable["summary"]["n_listed"] == 7
    assert answerable["summary"]["n_with_value"] == 5
    assert answerable["summary"]["n_without_value"] == 2
    assert "bool-val" in {row["id"] for row in answerable["items"]}
    assert "partial-1" in {row["id"] for row in answerable["items"]}

    code, raw = _run(
        ["list-references", "--data", str(path), "--format", "json", "--refusal", "a-reason"]
    )
    assert code == 0
    reason = json.loads(raw)
    assert [row["id"] for row in reason["items"]] == ["tie-a1", "tie-a2"]
    assert reason["by_refusal"] == [{"refusal_reason": "a-reason", "count": 2}]
    assert reason["summary"]["n_unanswerable"] == 2

    code, raw = _run(
        ["list-references", "--data", str(path), "--format", "json", "--refusal", "a"]
    )
    assert code == 0
    prefix = json.loads(raw)
    assert prefix["items"] == []
    assert prefix["summary"]["n"] == 18

    code, text = _run(
        [
            "list-references",
            "--data",
            str(path),
            "--company",
            "甲 公司",
            "--period",
            "a=b",
            "--metric",
            "net profit",
            "--refusal",
            "unit ambiguous",
        ]
    )
    assert code == 0
    assert text == (
        "list-references items=18 listed=1 answerable=0 unanswerable=1 "
        "calculated=0 not_calculated=1 with_value=0 without_value=1\n"
        'filters company="甲 公司" metric="net profit" period="a=b" '
        'refusal="unit ambiguous"\n'
        "by_refusal:\n"
        '  "unit ambiguous" count=1\n'
        'str-val company="甲 公司" period="a=b" metric="net profit" '
        "item_unit=CNY answerable=false value=(none) unit=CNY "
        'display="a=b 拒答" refusal_reason="unit ambiguous" requires_calculation=false\n'
    )

    code, text = _run(["list-references", "--data", str(path), "--company", "甲"])
    assert code == 0
    assert "listed=0" in text
    assert "no references" in text
    assert "yoy-1 " not in text


def test_null_refusal_sorts_as_empty_and_numbers_stay_numbers() -> None:
    report = collect_list_references(
        [
            {"id": "b", "reference": {"refusal_reason": "b", "answerable": False}},
            {"id": "n"},
            {"id": "a", "reference": {"refusal_reason": "a", "answerable": False}},
            {
                "id": "t",
                "reference": {"answerable": True, "value": True, "display": None},
                "requires_calculation": True,
            },
            {"id": "f", "reference": {"answerable": True, "value": False}},
            {"id": "z", "reference": {"answerable": True, "value": 0, "unit": "CNY"}},
            {"id": "z2", "reference": {"answerable": True, "value": 0.0}},
        ],
        data_name="mem",
    )
    assert report["by_refusal"] == [
        {"refusal_reason": None, "count": 5},
        {"refusal_reason": "a", "count": 1},
        {"refusal_reason": "b", "count": 1},
    ]
    tied = collect_list_references(
        [
            {"id": "b", "reference": {"refusal_reason": "b"}},
            {"id": "n"},
            {"id": "a", "reference": {"refusal_reason": "a"}},
        ],
        data_name="mem",
    )
    assert tied["by_refusal"] == [
        {"refusal_reason": None, "count": 1},
        {"refusal_reason": "a", "count": 1},
        {"refusal_reason": "b", "count": 1},
    ]
    by_id = {row["id"]: row for row in report["items"]}
    assert by_id["t"]["value"] is None
    assert by_id["t"]["display"] is None
    assert by_id["t"]["requires_calculation"] is True
    assert by_id["t"]["answerable"] is True
    assert by_id["f"]["value"] is None
    assert by_id["z"]["value"] == 0
    assert by_id["z2"]["value"] == 0.0
    assert report["summary"]["n_with_value"] == 2
    assert report["summary"]["n_without_value"] == 5
    assert report["summary"]["n_calculated"] == 1
    assert report["summary"]["n_not_calculated"] == 6
    assert report["summary"]["n_answerable"] == 4
    assert report["summary"]["n_unanswerable"] == 3
    text = render_list_references_text(report)
    assert "value=0 " in text
    assert "value=0.0 " in text
    assert "value=true" not in text
    assert "value=false" not in text
    assert "display=(none)" in text
    assert "128.6亿元" not in text


def test_display_quote_escapes_backslash_and_quotes() -> None:
    report = collect_list_references(
        [
            {
                "id": "q",
                "reference": {"answerable": True, "display": 'say "hi"\\'},
                "requires_calculation": False,
            }
        ],
        data_name="mem",
    )
    text = render_list_references_text(report)
    assert 'display="say \\"hi\\"\\\\"' in text
    assert report["items"][0]["display"] == 'say "hi"\\'


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown kind"):
        collect_list_references([], data_name="x", kind="nope")

    with pytest.raises(SystemExit) as exc:
        main(["list-references", "--kind", "nope"])
    assert exc.value.code == 2


def test_list_references_writes_nothing_and_needs_no_pred(
    tmp_path: Path, gold_path: Path, monkeypatch
) -> None:
    loaded: list[Path] = []
    real_load = load_jsonl

    def spy(path: Path) -> list[dict]:
        loaded.append(Path(path))
        return real_load(path)

    def fail_grade(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-references must not grade")

    def fail_qc(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-references must not run qc")

    monkeypatch.setattr("fin_qa_eval.cli.load_jsonl", spy)
    monkeypatch.setattr("fin_qa_eval.cli.grade", fail_grade)
    monkeypatch.setattr("fin_qa_eval.cli.run_qc", fail_qc)
    monkeypatch.chdir(tmp_path)
    buf = io.StringIO()
    assert main(["list-references", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert text.startswith(_SHIPPED_HEADER + "\n")
    assert loaded == [gold_path]
    assert list(tmp_path.iterdir()) == []


def test_help_lists_reference_filters(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["list-references", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "list-references" in help_text
    for flag in (
        "--data",
        "--schema",
        "--format",
        "--company",
        "--metric",
        "--period",
        "--id",
        "--refusal",
        "--kind",
    ):
        assert flag in help_text
    assert "answerable" in help_text
    assert "unanswerable" in help_text
    assert "calculated" in help_text
    assert "not_calculated" in help_text
    assert "reference.refusal_reason" in help_text

    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    root = capsys.readouterr().out
    assert "list-references" in root
    assert "list-sources" in root


def _assert_partitions(summary: dict) -> None:
    assert summary["n_answerable"] + summary["n_unanswerable"] == summary["n_listed"]
    assert summary["n_calculated"] + summary["n_not_calculated"] == summary["n_listed"]
    assert summary["n_with_value"] + summary["n_without_value"] == summary["n_listed"]


def _by_id(report: dict, item_id: str) -> dict:
    for row in report["items"]:
        if row["id"] == item_id:
            return row
    raise AssertionError(f"missing item {item_id}")


def _run(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    code = main(argv, stdout=buf)
    return code, buf.getvalue()
