"""Source inventory. Counts and lengths come from the shipped eval set."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from fin_qa_eval.cli import main
from fin_qa_eval.list_sources import collect_list_sources, render_list_sources_text
from fin_qa_eval.loader import load_jsonl

_ROW_KEYS = [
    "source_id",
    "company",
    "report_period",
    "source_chars",
    "n",
    "n_answerable",
    "n_unanswerable",
    "consistent",
]

_SUMMARY_KEYS = [
    "n",
    "n_listed",
    "n_items",
    "n_consistent",
    "n_inconsistent",
    "n_missing_id",
]

_FILTER_KEYS = ["company", "period", "source", "id", "kind"]

_OPEN_FILTERS = {
    "company": None,
    "period": None,
    "source": None,
    "id": None,
    "kind": None,
}

_SHIPPED_HEADER = (
    "list-sources items=38 listed=8 bound=38 consistent=8 inconsistent=0 missing_id=0"
)

_TEXT_A = "营业收入128.6亿元。"
_TEXT_B1 = "净利率12.5%。"
_TEXT_B2 = "净利率12.6%。"
_TEXT_D = "数字12.5亿元"
_TEXT_NONE_A = "收入1亿元"
_TEXT_NONE_B = "另一段"
_TEXT_MIX = "同一段"
_TEXT_PERIOD = "期间甲"
_TEXT_PARTIAL = "部分公司"
_TEXT_QUOTE = '他说"甲 乙"。'
_TEXT_BANNER = "【虚构示例，非真实披露】营业收入1亿元"
_TEXT_NUM = "x"
_TEXT_EMPTY = "空"
_QUESTION = "这道题不该出现在清单里"
_EVIDENCE = "不该打印的跨度"


def _answerable(item: dict) -> bool:
    reference = item.get("reference")
    return isinstance(reference, dict) and reference.get("answerable") is True


def _source_key(value: object) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None


def test_shipped_eval_set_lists_sources_in_first_seen_order(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)
    report = collect_list_sources(gold, data_name="data/samples/eval_set.jsonl")
    assert list(report) == ["data", "summary", "filters", "sources"]
    assert list(report["summary"]) == _SUMMARY_KEYS
    assert report["summary"] == {
        "n": 38,
        "n_listed": 8,
        "n_items": 38,
        "n_consistent": 8,
        "n_inconsistent": 0,
        "n_missing_id": 0,
    }
    assert report["filters"] == _OPEN_FILTERS

    groups: dict[str | None, list[dict]] = {}
    for item in gold:
        groups.setdefault(_source_key(item.get("source_id")), []).append(item)
    assert [row["source_id"] for row in report["sources"]] == list(groups)
    assert report["sources"][0]["source_id"] == "src-xlkj-2024q3"
    assert report["sources"][0]["n"] < max(row["n"] for row in report["sources"])
    assert [row["source_id"] for row in report["sources"]] != sorted(
        (row["source_id"] for row in report["sources"]),
        key=lambda key: (-groups[key].__len__(), key or ""),
    )

    for row, (key, group) in zip(report["sources"], groups.items()):
        assert list(row) == _ROW_KEYS
        texts = [item.get("source_text") for item in group]
        assert all(isinstance(text, str) and text == texts[0] for text in texts)
        assert row["consistent"] is True
        assert row["source_chars"] == len(texts[0])
        assert row["n"] == len(group)
        n_answerable = sum(1 for item in group if _answerable(item))
        assert row["n_answerable"] == n_answerable
        assert row["n_unanswerable"] == len(group) - n_answerable
        assert row["company"] == group[0]["company"]
        assert row["report_period"] == group[0]["report_period"]
        assert "source_text" not in row
        assert "question" not in row
        assert "evidence_span" not in row

    first = groups["src-xlkj-2024q3"]
    assert report["sources"][0]["source_chars"] == len(first[0]["source_text"])
    assert report["sources"][0]["n"] == 6
    assert report["sources"][0]["n_answerable"] == sum(1 for item in first if _answerable(item))
    assert report["sources"][0]["n_answerable"] == 5
    assert report["sources"][0]["n_unanswerable"] == 1
    assert sum(row["n"] for row in report["sources"]) == 38
    assert sum(row["n_answerable"] for row in report["sources"]) == 32

    text = render_list_sources_text(report)
    lines = text.splitlines()
    assert lines[0] == _SHIPPED_HEADER
    assert "filters " not in text
    assert "None" not in text
    assert "【虚构示例" not in text
    assert "source_text=" not in text
    assert "n_items=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert len(lines) == 9
    first_row = report["sources"][0]
    assert lines[1] == (
        "src-xlkj-2024q3 company=星澜科技 period=2024Q3 "
        f"source_chars={first_row['source_chars']} n=6 "
        f"answerable={first_row['n_answerable']} "
        f"unanswerable={first_row['n_unanswerable']} consistent=true"
    )
    assert lines[1].startswith("src-xlkj-2024q3 ")
    assert "src-bcyy-2024fy " in text
    assert text.index("src-xlkj-2024q3 ") < text.index("src-bcyy-2024fy ")


def test_json_format_matches_collector(repo_root: Path, gold_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(repo_root)
    code, raw = _run(["list-sources", "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    assert "None" not in raw
    assert "【虚构示例" not in raw
    assert '"source_text"' not in raw
    payload = json.loads(raw)
    expected = collect_list_sources(
        load_jsonl(gold_path),
        data_name="data/samples/eval_set.jsonl",
    )
    assert payload == expected
    assert payload["data"] == "data/samples/eval_set.jsonl"
    assert list(payload) == ["data", "summary", "filters", "sources"]
    assert list(payload["summary"]) == _SUMMARY_KEYS
    assert list(payload["filters"]) == _FILTER_KEYS
    assert list(payload["sources"][0]) == _ROW_KEYS
    assert payload["sources"][0]["source_id"] == "src-xlkj-2024q3"
    assert payload["sources"][0]["source_chars"] == len(load_jsonl(gold_path)[0]["source_text"])
    assert payload["sources"][0]["n_answerable"] == 5
    assert "source_text" not in payload["sources"][0]
    assert "星澜科技" in raw


def test_filters_are_exact_and_anded(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)
    xinglan = [item for item in gold if item["company"] == "星澜科技"]
    xinglan_chars = len(xinglan[0]["source_text"])
    xinglan_answerable = sum(1 for item in xinglan if _answerable(item))

    code, raw = _run(
        ["list-sources", "--data", str(gold_path), "--format", "json", "--company", "星澜科技"]
    )
    assert code == 0
    company = json.loads(raw)
    assert company["summary"]["n"] == 38
    assert company["summary"]["n_listed"] == 1
    assert company["summary"]["n_items"] == len(xinglan)
    assert company["summary"]["n_items"] == 6
    assert company["summary"]["n_consistent"] == 1
    assert company["summary"]["n_inconsistent"] == 0
    assert company["summary"]["n_missing_id"] == 0
    assert [row["source_id"] for row in company["sources"]] == ["src-xlkj-2024q3"]
    assert company["sources"][0]["source_chars"] == xinglan_chars
    assert company["sources"][0]["n_answerable"] == xinglan_answerable
    assert company["sources"][0]["n"] == 6
    assert company["filters"]["company"] == "星澜科技"
    assert company["filters"]["source"] is None
    assert company["filters"]["id"] is None

    code, raw = _run(
        ["list-sources", "--data", str(gold_path), "--format", "json", "--period", "2024Q3"]
    )
    assert code == 0
    period = json.loads(raw)
    seen: list[str] = []
    for item in gold:
        if item["report_period"] == "2024Q3" and item["source_id"] not in seen:
            seen.append(item["source_id"])
    assert [row["source_id"] for row in period["sources"]] == seen
    assert seen == ["src-xlkj-2024q3", "src-ccsc-2024q3"]
    assert period["summary"]["n_listed"] == 2
    assert period["summary"]["n_items"] == sum(1 for item in gold if item["report_period"] == "2024Q3")
    assert period["summary"]["n_items"] == 9
    assert period["summary"]["n"] == 38
    assert period["filters"]["period"] == "2024Q3"
    assert period["sources"][0]["n"] == 6
    assert period["sources"][1]["n"] == 3

    code, raw = _run(
        [
            "list-sources",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--source",
            "src-bcyy-2024fy",
        ]
    )
    assert code == 0
    source = json.loads(raw)
    assert source["summary"]["n_listed"] == 1
    assert source["summary"]["n_items"] == 8
    assert source["sources"][0]["source_id"] == "src-bcyy-2024fy"
    assert source["sources"][0]["n"] == 8
    assert source["sources"][0]["company"] == "北辰医药"
    assert source["filters"]["source"] == "src-bcyy-2024fy"
    assert source["filters"]["id"] is None

    code, raw = _run(
        ["list-sources", "--data", str(gold_path), "--format", "json", "--id", "src-bcyy-2024fy"]
    )
    assert code == 0
    by_id = json.loads(raw)
    assert [row["source_id"] for row in by_id["sources"]] == ["src-bcyy-2024fy"]
    assert by_id["summary"]["n_items"] == 8
    assert by_id["filters"]["id"] == "src-bcyy-2024fy"
    assert by_id["filters"]["source"] is None

    code, raw = _run(
        ["list-sources", "--data", str(gold_path), "--format", "json", "--kind", "consistent"]
    )
    assert code == 0
    consistent = json.loads(raw)
    assert consistent["summary"]["n_listed"] == 8
    assert consistent["summary"]["n_items"] == 38
    assert consistent["summary"]["n_consistent"] == 8
    assert consistent["summary"]["n_inconsistent"] == 0
    assert consistent["filters"]["kind"] == "consistent"

    code, raw = _run(
        [
            "list-sources",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--company",
            "星澜科技",
            "--period",
            "2024Q3",
            "--source",
            "src-xlkj-2024q3",
            "--id",
            "src-xlkj-2024q3",
            "--kind",
            "consistent",
        ]
    )
    assert code == 0
    combined = json.loads(raw)
    assert [row["source_id"] for row in combined["sources"]] == ["src-xlkj-2024q3"]
    assert combined["summary"]["n_listed"] == 1
    assert combined["summary"]["n_items"] == 6
    assert combined["filters"] == {
        "company": "星澜科技",
        "period": "2024Q3",
        "source": "src-xlkj-2024q3",
        "id": "src-xlkj-2024q3",
        "kind": "consistent",
    }

    code, raw = _run(
        [
            "list-sources",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--source",
            "src-xlkj-2024q3",
            "--id",
            "src-bcyy-2024fy",
        ]
    )
    assert code == 0
    disagree = json.loads(raw)
    assert disagree["summary"]["n"] == 38
    assert disagree["summary"]["n_listed"] == 0
    assert disagree["summary"]["n_items"] == 0
    assert disagree["sources"] == []
    assert disagree["filters"]["source"] == "src-xlkj-2024q3"
    assert disagree["filters"]["id"] == "src-bcyy-2024fy"

    code, text = _run(["list-sources", "--data", str(gold_path), "--company", "星澜科技"])
    assert code == 0
    assert text == (
        "list-sources items=38 listed=1 bound=6 consistent=1 inconsistent=0 missing_id=0\n"
        "filters company=星澜科技\n"
        "src-xlkj-2024q3 company=星澜科技 period=2024Q3 "
        f"source_chars={xinglan_chars} n=6 answerable={xinglan_answerable} "
        f"unanswerable={6 - xinglan_answerable} consistent=true\n"
    )
    assert "【虚构示例" not in text
    assert "source_text=" not in text

    code, text = _run(
        [
            "list-sources",
            "--data",
            str(gold_path),
            "--company",
            "星澜科技",
            "--source",
            "src-bcyy-2024fy",
        ]
    )
    assert code == 0
    assert text == (
        "list-sources items=38 listed=0 bound=0 consistent=0 inconsistent=0 missing_id=0\n"
        "filters company=星澜科技 source=src-bcyy-2024fy\n"
        "no sources\n"
    )

    code, text = _run(["list-sources", "--data", str(gold_path), "--kind", "inconsistent"])
    assert code == 0
    assert text == (
        "list-sources items=38 listed=0 bound=0 consistent=0 inconsistent=0 missing_id=0\n"
        "filters kind=inconsistent\n"
        "no sources\n"
    )

    code, text = _run(["list-sources", "--data", str(gold_path), "--kind", "missing_id"])
    assert code == 0
    assert "listed=0" in text
    assert "filters kind=missing_id\n" in text
    assert text.endswith("no sources\n")
    assert "src-xlkj-2024q3" not in text

    code, text = _run(["list-sources", "--data", str(gold_path), "--company", "星澜"])
    assert code == 0
    assert "listed=0" in text
    assert "filters company=星澜\n" in text
    assert text.endswith("no sources\n")
    assert "src-xlkj-2024q3" not in text

    code, text = _run(["list-sources", "--data", str(gold_path), "--source", "src-xlkj"])
    assert code == 0
    assert "listed=0" in text
    assert "filters source=src-xlkj\n" in text
    assert "src-xlkj-2024q3" not in text

    code, text = _run(["list-sources", "--data", str(gold_path), "--id", "src-xlkj"])
    assert code == 0
    assert "listed=0" in text
    assert "filters id=src-xlkj\n" in text

    code, raw = _run(
        [
            "list-sources",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--company",
            "不存在公司",
            "--period",
            "1999Q1",
            "--source",
            "src-missing",
            "--id",
            "src-also-missing",
            "--kind",
            "consistent",
        ]
    )
    assert code == 0
    empty = json.loads(raw)
    assert empty["summary"]["n"] == 38
    assert empty["summary"]["n_listed"] == 0
    assert empty["summary"]["n_items"] == 0
    assert empty["summary"]["n_consistent"] == 0
    assert empty["summary"]["n_inconsistent"] == 0
    assert empty["summary"]["n_missing_id"] == 0
    assert empty["sources"] == []
    assert "None" not in raw

    code, text = _run(
        [
            "list-sources",
            "--data",
            str(gold_path),
            "--company",
            "no such co",
            "--period",
            "a=b",
        ]
    )
    assert code == 0
    assert text.startswith(
        "list-sources items=38 listed=0 bound=0 consistent=0 inconsistent=0 missing_id=0\n"
    )
    assert 'filters company="no such co" period="a=b"\n' in text
    assert text.endswith("no sources\n")
    assert not text.endswith("\n\n")
    assert "None" not in text


def test_schema_flag_is_accepted_and_unused(tmp_path: Path, gold_path: Path) -> None:
    code, text = _run(
        [
            "list-sources",
            "--data",
            str(gold_path),
            "--schema",
            str(tmp_path / "no-such-schema.json"),
        ]
    )
    assert code == 0
    assert text.startswith(_SHIPPED_HEADER + "\n")


def test_missing_data_file_exits_2(tmp_path: Path, capsys) -> None:
    code = main(["list-sources", "--data", str(tmp_path / "missing.jsonl")])
    assert code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")

    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json}\n", encoding="utf-8")
    assert main(["list-sources", "--data", str(bad)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")


def test_empty_file_prints_no_sources(tmp_path: Path) -> None:
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    code, text = _run(["list-sources", "--data", str(path)])
    assert code == 0
    assert text == (
        "list-sources items=0 listed=0 bound=0 consistent=0 inconsistent=0 missing_id=0\n"
        "no sources\n"
    )

    code, raw = _run(["list-sources", "--data", str(path), "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    payload = json.loads(raw)
    assert payload["summary"] == {
        "n": 0,
        "n_listed": 0,
        "n_items": 0,
        "n_consistent": 0,
        "n_inconsistent": 0,
        "n_missing_id": 0,
    }
    assert payload["sources"] == []
    assert payload["filters"] == _OPEN_FILTERS
    assert list(payload) == ["data", "summary", "filters", "sources"]


def test_inconsistent_missing_id_and_typography(tmp_path: Path) -> None:
    path = tmp_path / "tiny.jsonl"
    rows = [
        {
            "id": "a1",
            "company": "甲公司",
            "report_period": "2024FY",
            "source_id": "src-a",
            "source_text": _TEXT_A,
            "question": _QUESTION,
            "evidence_span": _EVIDENCE,
            "reference": {"answerable": True},
        },
        {
            "id": "a2",
            "company": "甲公司",
            "report_period": "2024FY",
            "source_id": "src-a",
            "source_text": _TEXT_A,
            "reference": {"answerable": True},
        },
        {
            "id": "b1",
            "company": "乙公司",
            "report_period": "2024H1",
            "source_id": "src-b",
            "source_text": _TEXT_B1,
            "reference": {"answerable": True},
        },
        {
            "id": "b2",
            "company": "乙公司",
            "report_period": "2024H1",
            "source_id": "src-b",
            "source_text": _TEXT_B2,
            "reference": {"answerable": False},
        },
        {
            "id": "m1",
            "company": "丙公司",
            "report_period": "2025Q1",
            "source_id": "src-c",
            "reference": {"answerable": False, "refusal_reason": "insufficient_evidence"},
        },
        {
            "id": "m2",
            "company": "丙公司",
            "report_period": "2025Q1",
            "source_id": "src-c",
            "source_text": None,
            "reference": {"answerable": True},
        },
        {
            "id": "d1",
            "company": "丁公司",
            "report_period": "2023FY",
            "source_id": "src-d",
            "source_text": _TEXT_D,
            "reference": {"answerable": True},
        },
        {
            "id": "d2",
            "company": "丁公司",
            "report_period": "2023FY",
            "source_id": "src-d",
            "reference": {"answerable": "true"},
        },
        {
            "id": "e1",
            "company": "戊公司",
            "source_id": "src-e",
            "source_text": "",
            "reference": {"answerable": True},
        },
        {
            "id": "e2",
            "company": "戊公司",
            "source_id": "src-e",
            "source_text": "",
        },
        {
            "id": "n1",
            "company": "己公司",
            "report_period": "2024Q3",
            "source_id": "",
            "source_text": _TEXT_NONE_A,
            "reference": {"answerable": True},
        },
        {
            "id": "n2",
            "company": "己公司",
            "report_period": "2024Q3",
            "source_id": None,
            "source_text": _TEXT_NONE_A,
        },
        {
            "id": "n3",
            "company": "己公司",
            "report_period": "2024Q3",
            "source_text": _TEXT_NONE_A,
            "reference": {"answerable": True},
        },
        {
            "id": "n4",
            "company": "己公司",
            "report_period": "2024Q3",
            "source_id": 7,
            "source_text": _TEXT_NONE_B,
        },
        {
            "id": "x1",
            "company": "甲公司",
            "report_period": "2024FY",
            "source_id": "src-mix",
            "source_text": _TEXT_MIX,
            "reference": {"answerable": True},
        },
        {
            "id": "x2",
            "company": "乙公司",
            "report_period": "2024FY",
            "source_id": "src-mix",
            "source_text": _TEXT_MIX,
            "reference": {"answerable": False},
        },
        {
            "id": "p1",
            "company": "庚公司",
            "report_period": "2024FY",
            "source_id": "src-period",
            "source_text": _TEXT_PERIOD,
            "reference": {"answerable": True},
        },
        {
            "id": "p2",
            "company": "庚公司",
            "report_period": "2024H1",
            "source_id": "src-period",
            "source_text": _TEXT_PERIOD,
        },
        {
            "id": "c1",
            "company": "辛公司",
            "report_period": "2024FY",
            "source_id": "src-partial",
            "source_text": _TEXT_PARTIAL,
            "reference": {"answerable": True},
        },
        {
            "id": "c2",
            "report_period": "2024FY",
            "source_id": "src-partial",
            "source_text": _TEXT_PARTIAL,
        },
        {
            "id": "w1",
            "company": "甲 公司",
            "report_period": "a=b",
            "source_id": "src space",
            "source_text": _TEXT_QUOTE,
            "reference": {"answerable": True},
        },
        {
            "id": "s1",
            "company": "壬公司",
            "report_period": "2022FY",
            "source_id": "src-obj",
            "source_text": {"text": "nope"},
            "reference": {"answerable": True},
        },
        {
            "id": "s2",
            "company": "壬公司",
            "report_period": "2022FY",
            "source_id": "src-obj",
            "source_text": ["nope"],
        },
        {
            "id": "t1",
            "company": "癸公司",
            "report_period": "2021FY",
            "source_id": "src-bad",
            "source_text": "原文",
            "reference": {"answerable": True},
        },
        {
            "id": "t2",
            "company": "癸公司",
            "report_period": "2021FY",
            "source_id": "src-bad",
            "source_text": 12.5,
        },
        {
            "id": "ban",
            "company": "星澜科技",
            "report_period": "2024Q3",
            "source_id": "src-banner",
            "source_text": _TEXT_BANNER,
            "reference": {"answerable": True},
        },
        {
            "id": "numco",
            "company": 7,
            "report_period": 2024,
            "source_id": "src-num",
            "source_text": _TEXT_NUM,
            "reference": {"answerable": True},
        },
        {
            "id": "numco2",
            "company": 7,
            "report_period": 2024,
            "source_id": "src-num",
            "source_text": _TEXT_NUM,
        },
        {
            "id": "emptyco",
            "company": "",
            "report_period": "",
            "source_id": "src-empty-label",
            "source_text": _TEXT_EMPTY,
            "reference": {"answerable": True},
        },
        {
            "id": "g1",
            "company": "子公司",
            "report_period": "2020FY",
            "source_id": "src-gap",
        },
        {
            "id": "g2",
            "company": "子公司",
            "report_period": "2020FY",
            "source_id": "src-gap",
            "source_text": {"text": "nope"},
        },
    ]
    path.write_text(
        "# comment\n\n" + "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    assert len(rows) == 31

    code, text = _run(["list-sources", "--data", str(path)])
    assert code == 0
    assert text == (
        "list-sources items=31 listed=16 bound=31 consistent=12 inconsistent=4 missing_id=1\n"
        f"src-a company=甲公司 period=2024FY source_chars={len(_TEXT_A)} "
        "n=2 answerable=2 unanswerable=0 consistent=true\n"
        "src-b company=乙公司 period=2024H1 source_chars=0 "
        "n=2 answerable=1 unanswerable=1 consistent=false\n"
        "src-c company=丙公司 period=2025Q1 source_chars=0 "
        "n=2 answerable=1 unanswerable=1 consistent=true\n"
        "src-d company=丁公司 period=2023FY source_chars=0 "
        "n=2 answerable=1 unanswerable=1 consistent=false\n"
        "src-e company=戊公司 period=(none) source_chars=0 "
        "n=2 answerable=1 unanswerable=1 consistent=true\n"
        "(none) company=己公司 period=2024Q3 source_chars=0 "
        "n=4 answerable=2 unanswerable=2 consistent=false\n"
        f"src-mix company=(none) period=2024FY source_chars={len(_TEXT_MIX)} "
        "n=2 answerable=1 unanswerable=1 consistent=true\n"
        f"src-period company=庚公司 period=(none) source_chars={len(_TEXT_PERIOD)} "
        "n=2 answerable=1 unanswerable=1 consistent=true\n"
        f"src-partial company=(none) period=2024FY source_chars={len(_TEXT_PARTIAL)} "
        "n=2 answerable=1 unanswerable=1 consistent=true\n"
        f'"src space" company="甲 公司" period="a=b" source_chars={len(_TEXT_QUOTE)} '
        "n=1 answerable=1 unanswerable=0 consistent=true\n"
        "src-obj company=壬公司 period=2022FY source_chars=0 "
        "n=2 answerable=1 unanswerable=1 consistent=true\n"
        "src-bad company=癸公司 period=2021FY source_chars=0 "
        "n=2 answerable=1 unanswerable=1 consistent=false\n"
        f"src-banner company=星澜科技 period=2024Q3 source_chars={len(_TEXT_BANNER)} "
        "n=1 answerable=1 unanswerable=0 consistent=true\n"
        f"src-num company=7 period=2024 source_chars={len(_TEXT_NUM)} "
        "n=2 answerable=1 unanswerable=1 consistent=true\n"
        f'src-empty-label company="" period="" source_chars={len(_TEXT_EMPTY)} '
        "n=1 answerable=1 unanswerable=0 consistent=true\n"
        "src-gap company=子公司 period=2020FY source_chars=0 "
        "n=2 answerable=0 unanswerable=2 consistent=true\n"
    )
    assert "None" not in text
    assert "source_text=" not in text
    assert "【虚构示例" not in text
    assert _TEXT_A not in text
    assert _TEXT_QUOTE not in text
    assert _TEXT_NONE_A not in text
    assert _TEXT_NONE_B not in text
    assert _QUESTION not in text
    assert _EVIDENCE not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")

    code, raw = _run(["list-sources", "--data", str(path), "--format", "json"])
    assert code == 0
    assert "None" not in raw
    assert "【虚构示例" not in raw
    assert '"source_text"' not in raw
    assert _QUESTION not in raw
    assert _EVIDENCE not in raw
    payload = json.loads(raw)
    assert payload["data"].endswith("tiny.jsonl")
    assert list(payload) == ["data", "summary", "filters", "sources"]
    assert payload["summary"] == {
        "n": 31,
        "n_listed": 16,
        "n_items": 31,
        "n_consistent": 12,
        "n_inconsistent": 4,
        "n_missing_id": 1,
    }
    assert payload["summary"]["n_consistent"] + payload["summary"]["n_inconsistent"] == 16
    assert payload["filters"] == _OPEN_FILTERS
    by_id = {row["source_id"]: row for row in payload["sources"]}
    assert list(by_id) == [
        "src-a",
        "src-b",
        "src-c",
        "src-d",
        "src-e",
        None,
        "src-mix",
        "src-period",
        "src-partial",
        "src space",
        "src-obj",
        "src-bad",
        "src-banner",
        "src-num",
        "src-empty-label",
        "src-gap",
    ]
    for row in payload["sources"]:
        assert list(row) == _ROW_KEYS
        assert "source_text" not in row
        assert "question" not in row
        assert "evidence_span" not in row
    assert by_id["src-a"]["consistent"] is True
    assert by_id["src-a"]["source_chars"] == len(_TEXT_A)
    assert by_id["src-a"]["n_answerable"] == 2
    assert by_id["src-b"]["consistent"] is False
    assert by_id["src-b"]["source_chars"] == 0
    assert by_id["src-b"]["n_answerable"] == 1
    assert by_id["src-c"]["consistent"] is True
    assert by_id["src-c"]["source_chars"] == 0
    assert by_id["src-d"]["consistent"] is False
    assert by_id["src-d"]["source_chars"] == 0
    assert by_id["src-d"]["n_answerable"] == 1
    assert by_id["src-e"]["consistent"] is True
    assert by_id["src-e"]["source_chars"] == 0
    assert by_id["src-e"]["report_period"] is None
    assert by_id[None]["source_id"] is None
    assert by_id[None]["consistent"] is False
    assert by_id[None]["source_chars"] == 0
    assert by_id[None]["n"] == 4
    assert by_id[None]["n_answerable"] == 2
    assert "7" not in {row["source_id"] for row in payload["sources"]}
    assert "" not in {row["source_id"] for row in payload["sources"]}
    assert by_id["src-mix"]["company"] is None
    assert by_id["src-mix"]["report_period"] == "2024FY"
    assert by_id["src-mix"]["consistent"] is True
    assert by_id["src-mix"]["source_chars"] == len(_TEXT_MIX)
    assert by_id["src-period"]["company"] == "庚公司"
    assert by_id["src-period"]["report_period"] is None
    assert by_id["src-partial"]["company"] is None
    assert by_id["src-partial"]["report_period"] == "2024FY"
    assert by_id["src-obj"]["consistent"] is True
    assert by_id["src-obj"]["source_chars"] == 0
    assert by_id["src-bad"]["consistent"] is False
    assert by_id["src-bad"]["source_chars"] == 0
    assert by_id["src-banner"]["source_chars"] == len(_TEXT_BANNER)
    assert by_id["src-banner"]["consistent"] is True
    assert by_id["src-num"]["company"] == "7"
    assert by_id["src-num"]["report_period"] == "2024"
    assert by_id["src-empty-label"]["company"] == ""
    assert by_id["src-empty-label"]["report_period"] == ""
    assert by_id["src-empty-label"]["source_chars"] == len(_TEXT_EMPTY)
    assert by_id["src-gap"]["consistent"] is True
    assert by_id["src-gap"]["source_chars"] == 0
    assert by_id["src-gap"]["n_answerable"] == 0
    assert by_id["src-gap"]["n_unanswerable"] == 2

    code, raw = _run(
        ["list-sources", "--data", str(path), "--format", "json", "--company", "甲公司"]
    )
    assert code == 0
    kept = json.loads(raw)
    assert [row["source_id"] for row in kept["sources"]] == ["src-a"]
    assert kept["summary"]["n"] == 31
    assert kept["summary"]["n_listed"] == 1
    assert kept["summary"]["n_items"] == 2
    assert kept["sources"][0]["n"] == 2

    code, raw = _run(
        ["list-sources", "--data", str(path), "--format", "json", "--period", "2024FY"]
    )
    assert code == 0
    fy = json.loads(raw)
    assert [row["source_id"] for row in fy["sources"]] == ["src-a", "src-mix", "src-partial"]
    assert fy["summary"]["n_items"] == 6
    assert fy["summary"]["n_listed"] == 3
    assert "src-period" not in {row["source_id"] for row in fy["sources"]}

    code, raw = _run(
        [
            "list-sources",
            "--data",
            str(path),
            "--format",
            "json",
            "--company",
            "乙公司",
            "--kind",
            "inconsistent",
            "--period",
            "2024H1",
        ]
    )
    assert code == 0
    both = json.loads(raw)
    assert [row["source_id"] for row in both["sources"]] == ["src-b"]
    assert both["summary"]["n"] == 31
    assert both["summary"]["n_listed"] == 1
    assert both["summary"]["n_items"] == 2
    assert both["summary"]["n_inconsistent"] == 1
    assert both["summary"]["n_consistent"] == 0
    assert both["filters"] == {
        "company": "乙公司",
        "period": "2024H1",
        "source": None,
        "id": None,
        "kind": "inconsistent",
    }

    code, raw = _run(
        ["list-sources", "--data", str(path), "--format", "json", "--kind", "missing_id"]
    )
    assert code == 0
    missing = json.loads(raw)
    assert [row["source_id"] for row in missing["sources"]] == [None]
    assert missing["summary"]["n_listed"] == 1
    assert missing["summary"]["n_items"] == 4
    assert missing["summary"]["n_missing_id"] == 1
    assert missing["summary"]["n_consistent"] == 0
    assert missing["summary"]["n_inconsistent"] == 1
    assert missing["sources"][0]["consistent"] is False

    code, raw = _run(
        ["list-sources", "--data", str(path), "--format", "json", "--kind", "inconsistent"]
    )
    assert code == 0
    inconsistent = json.loads(raw)
    assert [row["source_id"] for row in inconsistent["sources"]] == [
        "src-b",
        "src-d",
        None,
        "src-bad",
    ]
    assert inconsistent["summary"]["n_listed"] == 4
    assert inconsistent["summary"]["n_consistent"] == 0
    assert inconsistent["summary"]["n_inconsistent"] == 4
    assert inconsistent["summary"]["n_missing_id"] == 1

    code, raw = _run(
        ["list-sources", "--data", str(path), "--format", "json", "--kind", "consistent"]
    )
    assert code == 0
    consistent = json.loads(raw)
    assert None not in {row["source_id"] for row in consistent["sources"]}
    assert "src-b" not in {row["source_id"] for row in consistent["sources"]}
    assert consistent["summary"]["n_listed"] == 12
    assert consistent["summary"]["n_consistent"] == 12
    assert consistent["summary"]["n_inconsistent"] == 0
    assert consistent["summary"]["n_missing_id"] == 0
    assert "src-c" in {row["source_id"] for row in consistent["sources"]}
    assert "src-gap" in {row["source_id"] for row in consistent["sources"]}

    code, raw = _run(
        [
            "list-sources",
            "--data",
            str(path),
            "--format",
            "json",
            "--source",
            "src-a",
            "--id",
            "src-b",
        ]
    )
    assert code == 0
    clash = json.loads(raw)
    assert clash["sources"] == []
    assert clash["summary"]["n_listed"] == 0
    assert clash["summary"]["n"] == 31
    assert clash["filters"]["source"] == "src-a"
    assert clash["filters"]["id"] == "src-b"

    code, raw = _run(
        [
            "list-sources",
            "--data",
            str(path),
            "--format",
            "json",
            "--source",
            "src-a",
            "--id",
            "src-a",
        ]
    )
    assert code == 0
    same = json.loads(raw)
    assert [row["source_id"] for row in same["sources"]] == ["src-a"]
    assert same["filters"]["source"] == "src-a"
    assert same["filters"]["id"] == "src-a"

    code, raw = _run(
        ["list-sources", "--data", str(path), "--format", "json", "--source", ""]
    )
    assert code == 0
    blank_id = json.loads(raw)
    assert blank_id["sources"] == []
    assert blank_id["summary"]["n_missing_id"] == 0

    code, text = _run(
        [
            "list-sources",
            "--data",
            str(path),
            "--company",
            "甲 公司",
            "--period",
            "a=b",
            "--source",
            "src space",
        ]
    )
    assert code == 0
    assert text == (
        "list-sources items=31 listed=1 bound=1 consistent=1 inconsistent=0 missing_id=0\n"
        'filters company="甲 公司" period="a=b" source="src space"\n'
        f'"src space" company="甲 公司" period="a=b" source_chars={len(_TEXT_QUOTE)} '
        "n=1 answerable=1 unanswerable=0 consistent=true\n"
    )
    assert _TEXT_QUOTE not in text
    assert "None" not in text

    code, text = _run(["list-sources", "--data", str(path), "--company", "甲"])
    assert code == 0
    assert "listed=0" in text
    assert "no sources" in text
    assert "src-a " not in text

    code, text = _run(
        [
            "list-sources",
            "--data",
            str(path),
            "--company",
            "乙公司",
            "--kind",
            "consistent",
        ]
    )
    assert code == 0
    assert text == (
        "list-sources items=31 listed=0 bound=0 consistent=0 inconsistent=0 missing_id=0\n"
        "filters company=乙公司 kind=consistent\n"
        "no sources\n"
    )


def test_consistent_missing_id_is_its_own_row() -> None:
    report = collect_list_sources(
        [
            {"source_id": "", "source_text": "同", "company": "甲公司", "reference": {"answerable": True}},
            {"source_id": None, "source_text": "同", "company": "甲公司"},
            {"source_text": "同", "company": "甲公司"},
            {"source_id": 7, "source_text": "同", "company": "甲公司"},
        ],
        data_name="mem",
    )
    assert report["summary"]["n"] == 4
    assert report["summary"]["n_listed"] == 1
    assert report["summary"]["n_items"] == 4
    assert report["summary"]["n_consistent"] == 1
    assert report["summary"]["n_inconsistent"] == 0
    assert report["summary"]["n_missing_id"] == 1
    assert report["sources"] == [
        {
            "source_id": None,
            "company": "甲公司",
            "report_period": None,
            "source_chars": len("同"),
            "n": 4,
            "n_answerable": 1,
            "n_unanswerable": 3,
            "consistent": True,
        }
    ]
    text = render_list_sources_text(report)
    assert text == (
        "list-sources items=4 listed=1 bound=4 consistent=1 inconsistent=0 missing_id=1\n"
        f"(none) company=甲公司 period=(none) source_chars={len('同')} "
        "n=4 answerable=1 unanswerable=3 consistent=true\n"
    )
    assert "同" not in text
    assert "None" not in text

    inconsistent = collect_list_sources(
        [
            {"source_id": "src", "source_text": "甲"},
            {"source_id": "src", "source_text": "乙"},
        ],
        data_name="mem",
        kind="inconsistent",
    )
    assert inconsistent["sources"][0]["consistent"] is False
    assert inconsistent["sources"][0]["source_chars"] == 0
    assert inconsistent["summary"]["n_inconsistent"] == 1


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown kind"):
        collect_list_sources([], data_name="x", kind="nope")

    with pytest.raises(SystemExit) as exc:
        main(["list-sources", "--kind", "nope"])
    assert exc.value.code == 2


def test_list_sources_writes_nothing_and_needs_no_pred(
    tmp_path: Path, gold_path: Path, monkeypatch
) -> None:
    loaded: list[Path] = []
    real_load = load_jsonl

    def spy(path: Path) -> list[dict]:
        loaded.append(Path(path))
        return real_load(path)

    def fail_grade(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-sources must not grade")

    def fail_qc(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-sources must not run qc")

    monkeypatch.setattr("fin_qa_eval.cli.load_jsonl", spy)
    monkeypatch.setattr("fin_qa_eval.cli.grade", fail_grade)
    monkeypatch.setattr("fin_qa_eval.cli.run_qc", fail_qc)
    monkeypatch.chdir(tmp_path)
    buf = io.StringIO()
    assert main(["list-sources", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert text.startswith(_SHIPPED_HEADER + "\n")
    assert loaded == [gold_path]
    assert list(tmp_path.iterdir()) == []


def test_help_lists_source_filters(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["list-sources", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "list-sources" in help_text
    for flag in ("--data", "--schema", "--format", "--company", "--period", "--source", "--id", "--kind"):
        assert flag in help_text
    assert "consistent" in help_text
    assert "inconsistent" in help_text
    assert "missing_id" in help_text
    assert "source_id" in help_text

    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    root = capsys.readouterr().out
    assert "list-sources" in root
    assert "list-evidence" in root


def _run(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    code = main(argv, stdout=buf)
    return code, buf.getvalue()
