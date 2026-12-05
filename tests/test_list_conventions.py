"""口径 inventory. Shipped counts were measured on the eval set."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from fin_qa_eval.cli import main
from fin_qa_eval.list_conventions import collect_list_conventions, render_list_conventions_text
from fin_qa_eval.loader import load_jsonl

_ROW_KEYS = [
    "id",
    "company",
    "report_period",
    "metric",
    "scope",
    "basis",
    "profit_view",
    "tax",
]

_SUMMARY_KEYS = [
    "n",
    "n_listed",
    "n_with_convention",
    "n_without_convention",
]

_FILTER_KEYS = [
    "company",
    "metric",
    "period",
    "id",
    "scope",
    "basis",
    "profit_view",
    "tax",
    "kind",
]

_PAYLOAD_KEYS = [
    "data",
    "summary",
    "filters",
    "by_scope",
    "by_basis",
    "by_profit_view",
    "by_tax",
    "by_combo",
    "items",
]

_COMBO_KEYS = ["scope", "basis", "profit_view", "tax", "n"]

_OPEN_FILTERS = {
    "company": None,
    "metric": None,
    "period": None,
    "id": None,
    "scope": None,
    "basis": None,
    "profit_view": None,
    "tax": None,
    "kind": None,
}

_SHIPPED_SUMMARY = {
    "n": 38,
    "n_listed": 38,
    "n_with_convention": 38,
    "n_without_convention": 0,
}

_SHIPPED_HEADER = (
    "list-conventions items=38 listed=38 with_convention=38 without_convention=0"
)

_SHIPPED_BY_SCOPE = [
    {"key": "consolidated", "n": 36},
    {"key": "parent", "n": 2},
]

_SHIPPED_BY_BASIS = [
    {"key": "gaap", "n": 37},
    {"key": "non_gaap", "n": 1},
]

_SHIPPED_BY_PROFIT_VIEW = [
    {"key": None, "n": 24},
    {"key": "attributable", "n": 13},
    {"key": "net", "n": 1},
]

_SHIPPED_BY_TAX = [
    {"key": None, "n": 22},
    {"key": "ex_tax", "n": 16},
]

_SHIPPED_BY_COMBO = [
    {"scope": "consolidated", "basis": "gaap", "profit_view": None, "tax": "ex_tax", "n": 15},
    {"scope": "consolidated", "basis": "gaap", "profit_view": "attributable", "tax": None, "n": 11},
    {"scope": "consolidated", "basis": "gaap", "profit_view": None, "tax": None, "n": 8},
    {"scope": "consolidated", "basis": "gaap", "profit_view": "net", "tax": None, "n": 1},
    {
        "scope": "consolidated",
        "basis": "non_gaap",
        "profit_view": "attributable",
        "tax": None,
        "n": 1,
    },
    {"scope": "parent", "basis": "gaap", "profit_view": None, "tax": "ex_tax", "n": 1},
    {"scope": "parent", "basis": "gaap", "profit_view": "attributable", "tax": None, "n": 1},
]

_FIRST = {
    "id": "xlkj-2024q3-revenue",
    "company": "星澜科技",
    "report_period": "2024Q3",
    "metric": "revenue",
    "scope": "consolidated",
    "basis": "gaap",
    "profit_view": None,
    "tax": "ex_tax",
}

_FIRST_LINE = (
    "xlkj-2024q3-revenue company=星澜科技 period=2024Q3 metric=revenue "
    "scope=consolidated basis=gaap profit_view=(none) tax=ex_tax"
)

_LAST_LINE = (
    "lqwl-2025q1-unit-ambiguous company=岚桥物流 period=2025Q1 metric=net_profit "
    "scope=consolidated basis=gaap profit_view=net tax=(none)"
)

_BANNED = {"question", "source_text", "evidence_span", "distractors", "reference", "value", "display"}

_SOURCE = "【虚构示例，非真实披露】原文"
_EVIDENCE = "不该打印的跨度"
_DISTRACTOR = "干扰项不该出现"
_DISPLAY = "128.6亿元"
_NOTE = "备注也不该当口径"
_QUESTION = "甲公司收入是多少？"

_EMPTY_HISTOGRAMS = (
    "by_scope:\n"
    "by_basis:\n"
    "by_profit_view:\n"
    "by_tax:\n"
    "by_combo:\n"
)


def test_shipped_eval_set_lists_conventions_in_file_order(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)
    report = collect_list_conventions(gold, data_name="data/samples/eval_set.jsonl")
    assert list(report) == _PAYLOAD_KEYS
    assert list(report["summary"]) == _SUMMARY_KEYS
    assert report["summary"] == _SHIPPED_SUMMARY
    assert report["filters"] == _OPEN_FILTERS
    assert list(report["filters"]) == _FILTER_KEYS
    assert [row["id"] for row in report["items"]] == [item["id"] for item in gold]
    _assert_partition(report["summary"])
    assert report["by_scope"] == _SHIPPED_BY_SCOPE
    assert report["by_basis"] == _SHIPPED_BY_BASIS
    assert report["by_profit_view"] == _SHIPPED_BY_PROFIT_VIEW
    assert report["by_tax"] == _SHIPPED_BY_TAX
    assert report["by_combo"] == _SHIPPED_BY_COMBO
    for bucket in (
        report["by_scope"] + report["by_basis"] + report["by_profit_view"] + report["by_tax"]
    ):
        assert list(bucket) == ["key", "n"]
    for combo in report["by_combo"]:
        assert list(combo) == _COMBO_KEYS

    n_profit = 0
    n_tax = 0
    for row, item in zip(report["items"], gold):
        assert list(row) == _ROW_KEYS
        assert _BANNED.isdisjoint(row)
        convention = item["convention"]
        assert isinstance(convention, dict)
        assert row["id"] == item["id"]
        assert row["company"] == item["company"]
        assert row["report_period"] == item["report_period"]
        assert row["metric"] == item["metric"]
        assert row["scope"] == convention["scope"]
        assert row["basis"] == convention["basis"]
        assert row["profit_view"] == convention["profit_view"]
        assert row["tax"] == convention["tax"]
        if _nonempty(row["profit_view"]):
            n_profit += 1
        if _nonempty(row["tax"]):
            n_tax += 1

    assert n_profit == 14
    assert len(report["items"]) - n_profit == 24
    assert n_tax == 16
    assert len(report["items"]) - n_tax == 22
    assert report["items"][0] == _FIRST

    text = render_list_conventions_text(report)
    lines = text.splitlines()
    assert lines[0] == _SHIPPED_HEADER
    assert "filters " not in text
    assert "None" not in text
    assert "【虚构示例" not in text
    assert _DISPLAY not in text
    assert "128.6" not in text
    assert "按合并口径" not in text
    assert "母公司营业收入86.2亿元" not in text
    assert "公司合并口径实现营业收入128.6亿元" not in text
    assert "question=" not in text
    assert "source_text=" not in text
    assert "evidence_span=" not in text
    assert "distractors=" not in text
    assert "reference=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert len(lines) == 60
    assert lines[1:22] == [
        "by_scope:",
        "  consolidated n=36",
        "  parent n=2",
        "by_basis:",
        "  gaap n=37",
        "  non_gaap n=1",
        "by_profit_view:",
        "  (none) n=24",
        "  attributable n=13",
        "  net n=1",
        "by_tax:",
        "  (none) n=22",
        "  ex_tax n=16",
        "by_combo:",
        "  scope=consolidated basis=gaap profit_view=(none) tax=ex_tax n=15",
        "  scope=consolidated basis=gaap profit_view=attributable tax=(none) n=11",
        "  scope=consolidated basis=gaap profit_view=(none) tax=(none) n=8",
        "  scope=consolidated basis=gaap profit_view=net tax=(none) n=1",
        "  scope=consolidated basis=non_gaap profit_view=attributable tax=(none) n=1",
        "  scope=parent basis=gaap profit_view=(none) tax=ex_tax n=1",
        "  scope=parent basis=gaap profit_view=attributable tax=(none) n=1",
    ]
    assert lines[22] == _FIRST_LINE
    assert lines[-1] == _LAST_LINE
    assert [line.split(" ", 1)[0] for line in lines[22:]] == [item["id"] for item in gold]
    _assert_gold_text_omits_payload(text, gold)


def test_json_format_matches_collector(repo_root: Path, gold_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(repo_root)
    code, raw = _run(["list-conventions", "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    assert raw.startswith("{\n  \"data\"")
    assert "None" not in raw
    assert "【虚构示例" not in raw
    assert _DISPLAY not in raw
    assert "128.6" not in raw
    assert "按合并口径" not in raw
    assert '"question"' not in raw
    assert '"source_text"' not in raw
    assert '"evidence_span"' not in raw
    assert '"distractors"' not in raw
    assert '"reference"' not in raw
    assert '"display"' not in raw
    assert '"value"' not in raw
    payload = json.loads(raw)
    expected = collect_list_conventions(
        load_jsonl(gold_path),
        data_name="data/samples/eval_set.jsonl",
    )
    assert payload == expected
    assert payload["data"] == "data/samples/eval_set.jsonl"
    assert list(payload) == _PAYLOAD_KEYS
    assert list(payload["summary"]) == _SUMMARY_KEYS
    assert payload["summary"] == _SHIPPED_SUMMARY
    assert list(payload["filters"]) == _FILTER_KEYS
    assert payload["by_scope"] == _SHIPPED_BY_SCOPE
    assert payload["by_basis"] == _SHIPPED_BY_BASIS
    assert payload["by_profit_view"] == _SHIPPED_BY_PROFIT_VIEW
    assert payload["by_tax"] == _SHIPPED_BY_TAX
    assert payload["by_combo"] == _SHIPPED_BY_COMBO
    assert len(payload["items"]) == 38
    assert list(payload["items"][0]) == _ROW_KEYS
    assert payload["items"][0] == _FIRST
    assert sum(1 for row in payload["items"] if _nonempty(row["profit_view"])) == 14
    assert sum(1 for row in payload["items"] if not _nonempty(row["profit_view"])) == 24
    assert sum(1 for row in payload["items"] if _nonempty(row["tax"])) == 16
    assert sum(1 for row in payload["items"] if not _nonempty(row["tax"])) == 22
    assert "星澜科技" in raw


def test_filters_are_exact_and_anded(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--company", "星澜科技"]
    )
    assert code == 0
    company = json.loads(raw)
    assert company["summary"]["n"] == 38
    assert company["summary"] == {
        "n": 38,
        "n_listed": 6,
        "n_with_convention": 6,
        "n_without_convention": 0,
    }
    assert [row["id"] for row in company["items"]] == [
        item["id"] for item in gold if item["company"] == "星澜科技"
    ]
    assert company["filters"]["company"] == "星澜科技"
    assert all(row["company"] == "星澜科技" for row in company["items"])
    assert company["by_scope"] == [{"key": "consolidated", "n": 6}]
    assert company["by_basis"] == [{"key": "gaap", "n": 5}, {"key": "non_gaap", "n": 1}]
    assert company["by_profit_view"] == [{"key": None, "n": 4}, {"key": "attributable", "n": 2}]
    assert company["by_tax"] == [{"key": None, "n": 4}, {"key": "ex_tax", "n": 2}]
    assert company["by_combo"] == [
        {"scope": "consolidated", "basis": "gaap", "profit_view": None, "tax": None, "n": 2},
        {"scope": "consolidated", "basis": "gaap", "profit_view": None, "tax": "ex_tax", "n": 2},
        {
            "scope": "consolidated",
            "basis": "gaap",
            "profit_view": "attributable",
            "tax": None,
            "n": 1,
        },
        {
            "scope": "consolidated",
            "basis": "non_gaap",
            "profit_view": "attributable",
            "tax": None,
            "n": 1,
        },
    ]

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--metric", "revenue"]
    )
    assert code == 0
    metric = json.loads(raw)
    assert [row["id"] for row in metric["items"]] == [
        item["id"] for item in gold if item["metric"] == "revenue"
    ]
    assert metric["summary"]["n_listed"] == 11
    assert metric["filters"]["metric"] == "revenue"
    assert metric["by_scope"] == [{"key": "consolidated", "n": 10}, {"key": "parent", "n": 1}]
    assert metric["by_profit_view"] == [{"key": None, "n": 11}]
    assert metric["by_tax"] == [{"key": "ex_tax", "n": 11}]
    assert metric["by_combo"] == [
        {"scope": "consolidated", "basis": "gaap", "profit_view": None, "tax": "ex_tax", "n": 10},
        {"scope": "parent", "basis": "gaap", "profit_view": None, "tax": "ex_tax", "n": 1},
    ]

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--period", "2024Q3"]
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
            "list-conventions",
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
    assert one["summary"]["n_with_convention"] == 1
    assert one["summary"]["n_without_convention"] == 0
    assert one["filters"]["id"] == "xlkj-2024q3-revenue"
    assert one["items"][0] == _FIRST
    assert one["by_combo"] == [
        {"scope": "consolidated", "basis": "gaap", "profit_view": None, "tax": "ex_tax", "n": 1}
    ]

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--scope", "consolidated"]
    )
    assert code == 0
    scope = json.loads(raw)
    assert scope["summary"]["n_listed"] == 36
    assert scope["filters"]["scope"] == "consolidated"
    assert {row["scope"] for row in scope["items"]} == {"consolidated"}

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--scope", "parent"]
    )
    assert code == 0
    parent = json.loads(raw)
    assert [row["id"] for row in parent["items"]] == [
        "bcyy-2024fy-parent-revenue",
        "bcyy-2024fy-parent-np",
    ]
    assert parent["summary"]["n_listed"] == 2
    assert parent["by_scope"] == [{"key": "parent", "n": 2}]
    assert parent["by_basis"] == [{"key": "gaap", "n": 2}]
    assert parent["by_profit_view"] == [{"key": None, "n": 1}, {"key": "attributable", "n": 1}]
    assert parent["by_tax"] == [{"key": None, "n": 1}, {"key": "ex_tax", "n": 1}]
    assert parent["by_combo"] == [
        {"scope": "parent", "basis": "gaap", "profit_view": None, "tax": "ex_tax", "n": 1},
        {"scope": "parent", "basis": "gaap", "profit_view": "attributable", "tax": None, "n": 1},
    ]

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--basis", "gaap"]
    )
    assert code == 0
    basis = json.loads(raw)
    assert basis["summary"]["n_listed"] == 37
    assert basis["filters"]["basis"] == "gaap"

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--basis", "non_gaap"]
    )
    assert code == 0
    deducted = json.loads(raw)
    assert [row["id"] for row in deducted["items"]] == ["xlkj-2024q3-deducted-np"]
    assert deducted["items"][0]["basis"] == "non_gaap"
    assert deducted["items"][0]["profit_view"] == "attributable"
    assert deducted["items"][0]["tax"] is None

    code, raw = _run(
        [
            "list-conventions",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--profit-view",
            "attributable",
        ]
    )
    assert code == 0
    attributable = json.loads(raw)
    assert attributable["summary"]["n_listed"] == 13
    assert attributable["filters"]["profit_view"] == "attributable"
    assert {row["profit_view"] for row in attributable["items"]} == {"attributable"}

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--profit-view", "net"]
    )
    assert code == 0
    net = json.loads(raw)
    assert [row["id"] for row in net["items"]] == ["lqwl-2025q1-unit-ambiguous"]
    assert net["items"][0]["profit_view"] == "net"
    assert net["filters"]["profit_view"] == "net"

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--tax", "ex_tax"]
    )
    assert code == 0
    tax = json.loads(raw)
    assert tax["summary"]["n_listed"] == 16
    assert tax["filters"]["tax"] == "ex_tax"
    assert {row["tax"] for row in tax["items"]} == {"ex_tax"}

    code, raw = _run(
        [
            "list-conventions",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--kind",
            "with_convention",
        ]
    )
    assert code == 0
    present = json.loads(raw)
    assert present["summary"]["n_listed"] == 38
    assert present["summary"]["n_with_convention"] == 38
    assert present["summary"]["n_without_convention"] == 0
    assert present["filters"]["kind"] == "with_convention"

    code, raw = _run(
        [
            "list-conventions",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--kind",
            "missing_convention",
        ]
    )
    assert code == 0
    missing = json.loads(raw)
    assert missing["summary"] == {
        "n": 38,
        "n_listed": 0,
        "n_with_convention": 0,
        "n_without_convention": 0,
    }
    assert missing["items"] == []
    assert missing["by_scope"] == []
    assert missing["by_combo"] == []
    assert missing["filters"]["kind"] == "missing_convention"

    code, text = _run(
        ["list-conventions", "--data", str(gold_path), "--kind", "missing_convention"]
    )
    assert code == 0
    assert text == (
        "list-conventions items=38 listed=0 with_convention=0 without_convention=0\n"
        "filters kind=missing_convention\n"
        + _EMPTY_HISTOGRAMS
        + "no conventions\n"
    )

    code, raw = _run(
        [
            "list-conventions",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--kind",
            "has_profit_view",
        ]
    )
    assert code == 0
    has_profit = json.loads(raw)
    assert has_profit["summary"]["n_listed"] == 14
    assert has_profit["summary"]["n_with_convention"] == 14
    assert has_profit["by_profit_view"] == [
        {"key": "attributable", "n": 13},
        {"key": "net", "n": 1},
    ]
    assert all(_nonempty(row["profit_view"]) for row in has_profit["items"])

    code, raw = _run(
        [
            "list-conventions",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--kind",
            "null_profit_view",
        ]
    )
    assert code == 0
    null_profit = json.loads(raw)
    assert null_profit["summary"]["n_listed"] == 24
    assert null_profit["summary"]["n_with_convention"] == 24
    assert null_profit["summary"]["n_without_convention"] == 0
    assert null_profit["by_profit_view"] == [{"key": None, "n": 24}]
    assert all(row["profit_view"] is None for row in null_profit["items"])

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--kind", "has_tax"]
    )
    assert code == 0
    has_tax = json.loads(raw)
    assert has_tax["summary"]["n_listed"] == 16
    assert has_tax["by_tax"] == [{"key": "ex_tax", "n": 16}]
    assert all(row["tax"] == "ex_tax" for row in has_tax["items"])

    code, raw = _run(
        ["list-conventions", "--data", str(gold_path), "--format", "json", "--kind", "null_tax"]
    )
    assert code == 0
    null_tax = json.loads(raw)
    assert null_tax["summary"]["n_listed"] == 22
    assert null_tax["by_tax"] == [{"key": None, "n": 22}]
    assert all(row["tax"] is None for row in null_tax["items"])

    code, raw = _run(
        [
            "list-conventions",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--profit-view",
            "null",
        ]
    )
    assert code == 0
    string_null = json.loads(raw)
    assert string_null["summary"]["n_listed"] == 0
    assert string_null["items"] == []
    assert string_null["filters"]["profit_view"] == "null"

    code, text = _run(
        ["list-conventions", "--data", str(gold_path), "--tax", "(none)", "--scope", "parent"]
    )
    assert code == 0
    assert "listed=0" in text
    assert text.endswith("no conventions\n")
    assert "bcyy-2024fy-parent-revenue" not in text

    code, raw = _run(
        [
            "list-conventions",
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
            "--scope",
            "consolidated",
            "--basis",
            "gaap",
            "--tax",
            "ex_tax",
            "--kind",
            "null_profit_view",
        ]
    )
    assert code == 0
    combined = json.loads(raw)
    assert [row["id"] for row in combined["items"]] == ["xlkj-2024q3-revenue"]
    assert combined["summary"]["n_listed"] == 1
    assert combined["summary"]["n_with_convention"] == 1
    assert combined["filters"] == {
        "company": "星澜科技",
        "metric": "revenue",
        "period": "2024Q3",
        "id": "xlkj-2024q3-revenue",
        "scope": "consolidated",
        "basis": "gaap",
        "profit_view": None,
        "tax": "ex_tax",
        "kind": "null_profit_view",
    }
    assert list(combined["filters"]) == _FILTER_KEYS

    code, text = _run(
        [
            "list-conventions",
            "--data",
            str(gold_path),
            "--company",
            "星澜科技",
            "--scope",
            "consolidated",
            "--kind",
            "has_profit_view",
        ]
    )
    assert code == 0
    assert text.startswith(
        "list-conventions items=38 listed=2 with_convention=2 without_convention=0\n"
    )
    assert "filters company=星澜科技 scope=consolidated kind=has_profit_view\n" in text
    assert "xlkj-2024q3-net-profit " in text
    assert "xlkj-2024q3-deducted-np " in text
    assert "xlkj-2024q3-revenue " not in text

    code, text = _run(
        [
            "list-conventions",
            "--data",
            str(gold_path),
            "--company",
            "星澜科技",
            "--scope",
            "parent",
        ]
    )
    assert code == 0
    assert text == (
        "list-conventions items=38 listed=0 with_convention=0 without_convention=0\n"
        "filters company=星澜科技 scope=parent\n"
        + _EMPTY_HISTOGRAMS
        + "no conventions\n"
    )

    code, text = _run(["list-conventions", "--data", str(gold_path), "--company", "星澜"])
    assert code == 0
    assert "listed=0" in text
    assert "filters company=星澜\n" in text
    assert text.endswith("no conventions\n")
    assert "xlkj-2024q3-revenue" not in text

    code, raw = _run(
        [
            "list-conventions",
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
            "--scope",
            "no-scope",
            "--basis",
            "no-basis",
            "--profit-view",
            "no-view",
            "--tax",
            "no-tax",
            "--kind",
            "with_convention",
        ]
    )
    assert code == 0
    empty = json.loads(raw)
    assert empty["summary"]["n"] == 38
    assert empty["summary"]["n_listed"] == 0
    assert empty["summary"]["n_with_convention"] == 0
    assert empty["summary"]["n_without_convention"] == 0
    assert empty["items"] == []
    assert empty["by_scope"] == []
    assert empty["by_combo"] == []
    assert "None" not in raw

    code, text = _run(
        [
            "list-conventions",
            "--data",
            str(gold_path),
            "--company",
            "no such co",
            "--metric",
            "a=b",
        ]
    )
    assert code == 0
    assert text == (
        "list-conventions items=38 listed=0 with_convention=0 without_convention=0\n"
        'filters company="no such co" metric="a=b"\n'
        + _EMPTY_HISTOGRAMS
        + "no conventions\n"
    )
    assert not text.endswith("\n\n")


def test_schema_flag_is_accepted_and_unused(tmp_path: Path, gold_path: Path, monkeypatch) -> None:
    def fail_schema(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-conventions must not load the schema")

    monkeypatch.setattr("fin_qa_eval.cli.load_schema", fail_schema)
    code, text = _run(
        [
            "list-conventions",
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
    code = main(["list-conventions", "--data", str(tmp_path / "missing.jsonl")])
    assert code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")

    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json}\n", encoding="utf-8")
    assert main(["list-conventions", "--data", str(bad)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")


def test_empty_file_prints_no_conventions(tmp_path: Path) -> None:
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    code, text = _run(["list-conventions", "--data", str(path)])
    assert code == 0
    assert text == (
        "list-conventions items=0 listed=0 with_convention=0 without_convention=0\n"
        + _EMPTY_HISTOGRAMS
        + "no conventions\n"
    )

    code, raw = _run(["list-conventions", "--data", str(path), "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    payload = json.loads(raw)
    assert payload["summary"] == {
        "n": 0,
        "n_listed": 0,
        "n_with_convention": 0,
        "n_without_convention": 0,
    }
    assert payload["items"] == []
    assert payload["by_scope"] == []
    assert payload["by_basis"] == []
    assert payload["by_profit_view"] == []
    assert payload["by_tax"] == []
    assert payload["by_combo"] == []
    assert payload["filters"] == _OPEN_FILTERS
    assert list(payload) == _PAYLOAD_KEYS


def test_missing_non_object_null_and_empty_conventions(tmp_path: Path) -> None:
    path = tmp_path / "tiny.jsonl"
    rows = [
        {
            "id": "ok-1",
            "company": "甲公司",
            "report_period": "2024Q3",
            "metric": "revenue",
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
            "convention": {
                "scope": "consolidated",
                "basis": "gaap",
                "profit_view": None,
                "tax": "ex_tax",
            },
            "notes": _NOTE,
        },
        {
            "id": "missing-c",
            "company": "乙公司",
            "report_period": "2024FY",
            "metric": "net_profit",
            "scope": "parent",
            "basis": "gaap",
            "profit_view": "attributable",
            "tax": "inc_tax",
            "question": "不该当口径",
            "source_text": _SOURCE,
            "reference": {"display": _DISPLAY, "value": 128.6},
        },
        {
            "id": "null-c",
            "company": "丙公司",
            "report_period": "2025Q1",
            "metric": "revenue",
            "convention": None,
        },
        {
            "id": "list-c",
            "company": "丁公司",
            "report_period": "2023FY",
            "metric": "revenue",
            "convention": ["consolidated", "gaap"],
        },
        {
            "id": "str-c",
            "company": "戊公司",
            "report_period": "2022FY",
            "metric": "revenue",
            "convention": "consolidated",
        },
        {
            "id": "empty-c",
            "company": "",
            "report_period": "",
            "metric": "",
            "convention": {},
        },
        {
            "id": "blank-fields",
            "company": "己公司",
            "report_period": "2021FY",
            "metric": "net_profit",
            "convention": {"scope": "", "basis": "", "profit_view": "", "tax": ""},
        },
        {
            "id": "ws-pv",
            "company": "庚公司",
            "report_period": "2020FY",
            "metric": "net_profit",
            "convention": {
                "scope": "consolidated",
                "basis": "gaap",
                "profit_view": "  ",
                "tax": "ex_tax",
            },
        },
        {
            "id": "typed",
            "company": 7,
            "report_period": True,
            "metric": 3.5,
            "convention": {"scope": 1, "basis": False, "profit_view": True, "tax": 0},
        },
        {
            "id": "spaced",
            "company": "甲 公司",
            "report_period": "a=b",
            "metric": "net profit",
            "convention": {
                "scope": "a b",
                "basis": "x=y",
                "profit_view": 'say "hi"\\',
                "tax": "inc tax",
            },
        },
        {
            "id": "partial",
            "convention": {"profit_view": "attributable"},
        },
        {
            "id": 5,
            "convention": {
                "scope": "parent",
                "basis": "gaap",
                "profit_view": "net",
                "tax": "inc_tax",
            },
        },
    ]
    path.write_text(
        "# comment\n\n" + "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    assert len(rows) == 12

    code, text = _run(["list-conventions", "--data", str(path)])
    assert code == 0
    assert text == (
        "list-conventions items=12 listed=12 with_convention=8 without_convention=4\n"
        "by_scope:\n"
        "  (none) n=6\n"
        "  consolidated n=2\n"
        '  "" n=1\n'
        "  1 n=1\n"
        '  "a b" n=1\n'
        "  parent n=1\n"
        "by_basis:\n"
        "  (none) n=6\n"
        "  gaap n=3\n"
        '  "" n=1\n'
        "  False n=1\n"
        '  "x=y" n=1\n'
        "by_profit_view:\n"
        "  (none) n=6\n"
        '  "" n=1\n'
        '  "  " n=1\n'
        "  True n=1\n"
        "  attributable n=1\n"
        "  net n=1\n"
        '  "say \\"hi\\"\\\\" n=1\n'
        "by_tax:\n"
        "  (none) n=6\n"
        "  ex_tax n=2\n"
        '  "" n=1\n'
        "  0 n=1\n"
        '  "inc tax" n=1\n'
        "  inc_tax n=1\n"
        "by_combo:\n"
        "  scope=(none) basis=(none) profit_view=(none) tax=(none) n=5\n"
        '  scope="" basis="" profit_view="" tax="" n=1\n'
        "  scope=(none) basis=(none) profit_view=attributable tax=(none) n=1\n"
        "  scope=1 basis=False profit_view=True tax=0 n=1\n"
        '  scope="a b" basis="x=y" profit_view="say \\"hi\\"\\\\" tax="inc tax" n=1\n'
        "  scope=consolidated basis=gaap profit_view=(none) tax=ex_tax n=1\n"
        '  scope=consolidated basis=gaap profit_view="  " tax=ex_tax n=1\n'
        "  scope=parent basis=gaap profit_view=net tax=inc_tax n=1\n"
        "ok-1 company=甲公司 period=2024Q3 metric=revenue "
        "scope=consolidated basis=gaap profit_view=(none) tax=ex_tax\n"
        "missing-c company=乙公司 period=2024FY metric=net_profit "
        "scope=(none) basis=(none) profit_view=(none) tax=(none)\n"
        "null-c company=丙公司 period=2025Q1 metric=revenue "
        "scope=(none) basis=(none) profit_view=(none) tax=(none)\n"
        "list-c company=丁公司 period=2023FY metric=revenue "
        "scope=(none) basis=(none) profit_view=(none) tax=(none)\n"
        "str-c company=戊公司 period=2022FY metric=revenue "
        "scope=(none) basis=(none) profit_view=(none) tax=(none)\n"
        'empty-c company="" period="" metric="" '
        "scope=(none) basis=(none) profit_view=(none) tax=(none)\n"
        "blank-fields company=己公司 period=2021FY metric=net_profit "
        'scope="" basis="" profit_view="" tax=""\n'
        "ws-pv company=庚公司 period=2020FY metric=net_profit "
        'scope=consolidated basis=gaap profit_view="  " tax=ex_tax\n'
        "typed company=7 period=True metric=3.5 "
        "scope=1 basis=False profit_view=True tax=0\n"
        'spaced company="甲 公司" period="a=b" metric="net profit" '
        'scope="a b" basis="x=y" profit_view="say \\"hi\\"\\\\" tax="inc tax"\n'
        "partial company=(none) period=(none) metric=(none) "
        "scope=(none) basis=(none) profit_view=attributable tax=(none)\n"
        "5 company=(none) period=(none) metric=(none) "
        "scope=parent basis=gaap profit_view=net tax=inc_tax\n"
    )
    assert "None" not in text
    assert "【虚构示例" not in text
    assert _QUESTION not in text
    assert "不该当口径" not in text
    assert _EVIDENCE not in text
    assert _DISTRACTOR not in text
    assert _DISPLAY not in text
    assert "128.6" not in text
    assert "86.2" not in text
    assert _NOTE not in text
    assert "question=" not in text
    assert "source_text=" not in text
    assert "evidence_span=" not in text
    assert "distractors=" not in text
    assert "reference=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert text.index("ok-1 ") < text.index("missing-c ") < text.index("5 ")

    code, raw = _run(["list-conventions", "--data", str(path), "--format", "json"])
    assert code == 0
    assert "None" not in raw
    assert "【虚构示例" not in raw
    assert _QUESTION not in raw
    assert _EVIDENCE not in raw
    assert _DISTRACTOR not in raw
    assert _DISPLAY not in raw
    assert "128.6" not in raw
    assert _NOTE not in raw
    assert '"question"' not in raw
    assert '"source_text"' not in raw
    assert '"evidence_span"' not in raw
    assert '"distractors"' not in raw
    assert '"reference"' not in raw
    assert '"display"' not in raw
    assert '"value"' not in raw
    payload = json.loads(raw)
    assert payload["data"].endswith("tiny.jsonl")
    assert list(payload) == _PAYLOAD_KEYS
    assert list(payload["summary"]) == _SUMMARY_KEYS
    assert payload["summary"] == {
        "n": 12,
        "n_listed": 12,
        "n_with_convention": 8,
        "n_without_convention": 4,
    }
    _assert_partition(payload["summary"])
    assert payload["filters"] == _OPEN_FILTERS
    by_id = {row["id"]: row for row in payload["items"]}
    assert list(by_id) == [
        "ok-1",
        "missing-c",
        "null-c",
        "list-c",
        "str-c",
        "empty-c",
        "blank-fields",
        "ws-pv",
        "typed",
        "spaced",
        "partial",
        "5",
    ]
    for row in payload["items"]:
        assert list(row) == _ROW_KEYS
        assert _BANNED.isdisjoint(row)
    assert by_id["ok-1"]["scope"] == "consolidated"
    assert by_id["ok-1"]["profit_view"] is None
    assert by_id["ok-1"]["tax"] == "ex_tax"
    for missing_id in ("missing-c", "null-c", "list-c", "str-c"):
        assert by_id[missing_id]["scope"] is None
        assert by_id[missing_id]["basis"] is None
        assert by_id[missing_id]["profit_view"] is None
        assert by_id[missing_id]["tax"] is None
    assert by_id["empty-c"]["company"] == ""
    assert by_id["empty-c"]["scope"] is None
    assert by_id["blank-fields"]["scope"] == ""
    assert by_id["blank-fields"]["profit_view"] == ""
    assert by_id["blank-fields"]["tax"] == ""
    assert by_id["ws-pv"]["profit_view"] == "  "
    assert by_id["typed"]["company"] == "7"
    assert by_id["typed"]["report_period"] == "True"
    assert by_id["typed"]["metric"] == "3.5"
    assert by_id["typed"]["scope"] == "1"
    assert by_id["typed"]["basis"] == "False"
    assert by_id["typed"]["profit_view"] == "True"
    assert by_id["typed"]["tax"] == "0"
    assert by_id["spaced"]["profit_view"] == 'say "hi"\\'
    assert by_id["partial"]["profit_view"] == "attributable"
    assert by_id["partial"]["scope"] is None
    assert by_id["partial"]["company"] is None
    assert by_id["5"]["scope"] == "parent"
    assert by_id["5"]["profit_view"] == "net"
    assert by_id["5"]["tax"] == "inc_tax"

    code, raw = _run(
        [
            "list-conventions",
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
            "--scope",
            "consolidated",
            "--basis",
            "gaap",
            "--tax",
            "ex_tax",
            "--kind",
            "null_profit_view",
        ]
    )
    assert code == 0
    kept = json.loads(raw)
    assert [row["id"] for row in kept["items"]] == ["ok-1"]
    assert kept["summary"]["n"] == 12
    assert kept["summary"]["n_listed"] == 1
    assert kept["summary"]["n_with_convention"] == 1
    assert kept["summary"]["n_without_convention"] == 0
    assert kept["filters"] == {
        "company": "甲公司",
        "metric": "revenue",
        "period": "2024Q3",
        "id": "ok-1",
        "scope": "consolidated",
        "basis": "gaap",
        "profit_view": None,
        "tax": "ex_tax",
        "kind": "null_profit_view",
    }

    code, raw = _run(
        [
            "list-conventions",
            "--data",
            str(path),
            "--format",
            "json",
            "--kind",
            "missing_convention",
        ]
    )
    assert code == 0
    absent = json.loads(raw)
    assert [row["id"] for row in absent["items"]] == ["missing-c", "null-c", "list-c", "str-c"]
    assert absent["summary"]["n_listed"] == 4
    assert absent["summary"]["n_with_convention"] == 0
    assert absent["summary"]["n_without_convention"] == 4
    assert absent["by_scope"] == [{"key": None, "n": 4}]
    assert absent["by_combo"] == [
        {"scope": None, "basis": None, "profit_view": None, "tax": None, "n": 4}
    ]

    code, raw = _run(
        ["list-conventions", "--data", str(path), "--format", "json", "--kind", "with_convention"]
    )
    assert code == 0
    present = json.loads(raw)
    assert [row["id"] for row in present["items"]] == [
        "ok-1",
        "empty-c",
        "blank-fields",
        "ws-pv",
        "typed",
        "spaced",
        "partial",
        "5",
    ]
    assert present["summary"]["n_listed"] == 8
    assert present["summary"]["n_with_convention"] == 8
    assert present["summary"]["n_without_convention"] == 0

    code, raw = _run(
        ["list-conventions", "--data", str(path), "--format", "json", "--kind", "has_profit_view"]
    )
    assert code == 0
    has_profit = json.loads(raw)
    assert [row["id"] for row in has_profit["items"]] == [
        "ws-pv",
        "typed",
        "spaced",
        "partial",
        "5",
    ]
    assert has_profit["summary"]["n_listed"] == 5

    code, raw = _run(
        ["list-conventions", "--data", str(path), "--format", "json", "--kind", "null_profit_view"]
    )
    assert code == 0
    null_profit = json.loads(raw)
    assert [row["id"] for row in null_profit["items"]] == [
        "ok-1",
        "missing-c",
        "null-c",
        "list-c",
        "str-c",
        "empty-c",
        "blank-fields",
    ]
    assert null_profit["summary"]["n_listed"] == 7

    code, raw = _run(
        ["list-conventions", "--data", str(path), "--format", "json", "--kind", "has_tax"]
    )
    assert code == 0
    has_tax = json.loads(raw)
    assert [row["id"] for row in has_tax["items"]] == ["ok-1", "ws-pv", "typed", "spaced", "5"]
    assert has_tax["summary"]["n_listed"] == 5

    code, raw = _run(
        ["list-conventions", "--data", str(path), "--format", "json", "--kind", "null_tax"]
    )
    assert code == 0
    null_tax = json.loads(raw)
    assert [row["id"] for row in null_tax["items"]] == [
        "missing-c",
        "null-c",
        "list-c",
        "str-c",
        "empty-c",
        "blank-fields",
        "partial",
    ]
    assert null_tax["summary"]["n_listed"] == 7

    code, raw = _run(
        [
            "list-conventions",
            "--data",
            str(path),
            "--format",
            "json",
            "--company",
            "乙公司",
            "--kind",
            "with_convention",
        ]
    )
    assert code == 0
    missed = json.loads(raw)
    assert missed["items"] == []
    assert missed["summary"]["n_listed"] == 0
    assert missed["summary"]["n"] == 12

    code, raw = _run(
        ["list-conventions", "--data", str(path), "--format", "json", "--profit-view", "null"]
    )
    assert code == 0
    assert json.loads(raw)["items"] == []

    code, raw = _run(
        ["list-conventions", "--data", str(path), "--format", "json", "--scope", "(none)"]
    )
    assert code == 0
    assert json.loads(raw)["items"] == []

    code, raw = _run(
        ["list-conventions", "--data", str(path), "--format", "json", "--profit-view", "attributable"]
    )
    assert code == 0
    only_partial = json.loads(raw)
    assert [row["id"] for row in only_partial["items"]] == ["partial"]

    code, raw = _run(
        ["list-conventions", "--data", str(path), "--format", "json", "--tax", ""]
    )
    assert code == 0
    blanks = json.loads(raw)
    assert [row["id"] for row in blanks["items"]] == ["blank-fields"]

    code, raw = _run(
        ["list-conventions", "--data", str(path), "--format", "json", "--basis", "False"]
    )
    assert code == 0
    typed = json.loads(raw)
    assert [row["id"] for row in typed["items"]] == ["typed"]

    code, text = _run(
        [
            "list-conventions",
            "--data",
            str(path),
            "--company",
            "甲 公司",
            "--period",
            "a=b",
            "--metric",
            "net profit",
            "--scope",
            "a b",
            "--basis",
            "x=y",
        ]
    )
    assert code == 0
    assert text.startswith(
        "list-conventions items=12 listed=1 with_convention=1 without_convention=0\n"
    )
    assert (
        'filters company="甲 公司" metric="net profit" period="a=b" '
        'scope="a b" basis="x=y"\n'
    ) in text
    assert 'spaced company="甲 公司"' in text
    assert text.endswith(
        'spaced company="甲 公司" period="a=b" metric="net profit" '
        'scope="a b" basis="x=y" profit_view="say \\"hi\\"\\\\" tax="inc tax"\n'
    )

    code, text = _run(["list-conventions", "--data", str(path), "--company", "甲"])
    assert code == 0
    assert "listed=0" in text
    assert text.endswith("no conventions\n")
    assert "ok-1 " not in text


def test_histogram_and_combo_sorting() -> None:
    report = collect_list_conventions(
        [
            {"id": "b1", "convention": {"scope": "b", "basis": "m", "profit_view": "p", "tax": "t"}},
            {"id": "b2", "convention": {"scope": "b", "basis": "m", "profit_view": None, "tax": "t"}},
            {"id": "b3", "convention": {"scope": "b", "basis": "a", "profit_view": "p", "tax": None}},
            {"id": "a1", "convention": {"scope": "a", "basis": "m", "profit_view": "p", "tax": "t"}},
            {"id": "a2", "convention": {"scope": "a", "basis": "z", "profit_view": "p", "tax": "t"}},
            {"id": "n1"},
            {"id": "n2", "convention": "not-a-dict"},
            {"id": "z1", "convention": {"scope": "z", "basis": "m", "profit_view": "p", "tax": "a"}},
            {"id": "e1", "convention": {"scope": "", "basis": "q", "profit_view": "p", "tax": "t"}},
        ],
        data_name="mem",
    )
    assert report["summary"] == {
        "n": 9,
        "n_listed": 9,
        "n_with_convention": 7,
        "n_without_convention": 2,
    }
    _assert_partition(report["summary"])
    assert report["by_scope"] == [
        {"key": "b", "n": 3},
        {"key": None, "n": 2},
        {"key": "a", "n": 2},
        {"key": "", "n": 1},
        {"key": "z", "n": 1},
    ]
    assert report["by_basis"] == [
        {"key": "m", "n": 4},
        {"key": None, "n": 2},
        {"key": "a", "n": 1},
        {"key": "q", "n": 1},
        {"key": "z", "n": 1},
    ]
    assert report["by_profit_view"] == [{"key": "p", "n": 6}, {"key": None, "n": 3}]
    assert report["by_tax"] == [
        {"key": "t", "n": 5},
        {"key": None, "n": 3},
        {"key": "a", "n": 1},
    ]
    assert report["by_combo"] == [
        {"scope": None, "basis": None, "profit_view": None, "tax": None, "n": 2},
        {"scope": "", "basis": "q", "profit_view": "p", "tax": "t", "n": 1},
        {"scope": "a", "basis": "m", "profit_view": "p", "tax": "t", "n": 1},
        {"scope": "a", "basis": "z", "profit_view": "p", "tax": "t", "n": 1},
        {"scope": "b", "basis": "a", "profit_view": "p", "tax": None, "n": 1},
        {"scope": "b", "basis": "m", "profit_view": None, "tax": "t", "n": 1},
        {"scope": "b", "basis": "m", "profit_view": "p", "tax": "t", "n": 1},
        {"scope": "z", "basis": "m", "profit_view": "p", "tax": "a", "n": 1},
    ]
    text = render_list_conventions_text(report)
    assert "by_scope:\n  b n=3\n  (none) n=2\n  a n=2\n" in text
    assert (
        "by_combo:\n"
        "  scope=(none) basis=(none) profit_view=(none) tax=(none) n=2\n"
        '  scope="" basis=q profit_view=p tax=t n=1\n'
        "  scope=a basis=m profit_view=p tax=t n=1\n"
    ) in text
    assert "scope=b basis=m profit_view=(none) tax=t n=1\n" in text
    assert text.index("profit_view=(none) tax=t n=1") < text.index(
        "scope=b basis=m profit_view=p tax=t n=1"
    )


def test_normalization_does_not_invent_convention() -> None:
    report = collect_list_conventions(
        [
            {
                "id": 5,
                "company": None,
                "report_period": 2024,
                "metric": True,
                "scope": "consolidated",
                "question": "按合并口径是多少？",
            },
            {"id": "float-id", "company": 1.5, "convention": {"scope": 2, "tax": 2.5}},
            {"id": "same", "convention": {"scope": "2"}},
            {},
        ],
        data_name="mem",
    )
    assert report["summary"] == {
        "n": 4,
        "n_listed": 4,
        "n_with_convention": 2,
        "n_without_convention": 2,
    }
    _assert_partition(report["summary"])
    by_id = {row["id"]: row for row in report["items"]}
    assert list(by_id) == ["5", "float-id", "same", None]
    assert by_id["5"]["company"] is None
    assert by_id["5"]["report_period"] == "2024"
    assert by_id["5"]["metric"] == "True"
    assert by_id["5"]["scope"] is None
    assert by_id["5"]["basis"] is None
    assert by_id["5"]["profit_view"] is None
    assert by_id["5"]["tax"] is None
    assert by_id["float-id"]["company"] == "1.5"
    assert by_id["float-id"]["scope"] == "2"
    assert by_id["float-id"]["tax"] == "2.5"
    assert by_id["float-id"]["basis"] is None
    assert by_id["same"]["scope"] == "2"
    assert by_id[None]["scope"] is None
    assert report["by_scope"] == [{"key": None, "n": 2}, {"key": "2", "n": 2}]
    text = render_list_conventions_text(report)
    assert "按合并口径" not in text
    assert "scope=(none)" in text
    assert "company=1.5" in text
    assert "tax=2.5" in text
    assert "metric=True" in text
    assert "metric=true" not in text


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown kind"):
        collect_list_conventions([], data_name="x", kind="nope")

    with pytest.raises(SystemExit) as exc:
        main(["list-conventions", "--kind", "nope"])
    assert exc.value.code == 2


def test_list_conventions_writes_nothing_and_needs_no_pred(
    tmp_path: Path, gold_path: Path, monkeypatch
) -> None:
    loaded: list[Path] = []
    real_load = load_jsonl

    def spy(path: Path) -> list[dict]:
        loaded.append(Path(path))
        return real_load(path)

    def fail_grade(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-conventions must not grade")

    def fail_qc(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-conventions must not run qc")

    def fail_schema(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-conventions must not load the schema")

    def fail_conventions(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-conventions must not read field_conventions.yaml")

    monkeypatch.setattr("fin_qa_eval.cli.load_jsonl", spy)
    monkeypatch.setattr("fin_qa_eval.cli.grade", fail_grade)
    monkeypatch.setattr("fin_qa_eval.cli.run_qc", fail_qc)
    monkeypatch.setattr("fin_qa_eval.cli.load_schema", fail_schema)
    monkeypatch.setattr("fin_qa_eval.schema.load_conventions", fail_conventions)
    monkeypatch.chdir(tmp_path)
    buf = io.StringIO()
    assert main(["list-conventions", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert text.startswith(_SHIPPED_HEADER + "\n")
    assert loaded == [gold_path]
    assert list(tmp_path.iterdir()) == []


def test_help_lists_convention_filters(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["list-conventions", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "list-conventions" in help_text
    for flag in (
        "--data",
        "--schema",
        "--format",
        "--company",
        "--metric",
        "--period",
        "--id",
        "--scope",
        "--basis",
        "--profit-view",
        "--tax",
        "--kind",
    ):
        assert flag in help_text
    for kind in (
        "with_convention",
        "missing_convention",
        "has_profit_view",
        "null_profit_view",
        "has_tax",
        "null_tax",
    ):
        assert kind in help_text

    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    root = capsys.readouterr().out
    assert "list-conventions" in root
    assert "list-questions" in root


def _assert_partition(summary: dict) -> None:
    assert summary["n_with_convention"] + summary["n_without_convention"] == summary["n_listed"]


def _nonempty(value: object) -> bool:
    return isinstance(value, str) and value != ""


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


def _run(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    code = main(argv, stdout=buf)
    return code, buf.getvalue()
