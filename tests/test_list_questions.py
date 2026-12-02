"""Question-text inventory. Shipped counts were measured on the eval set."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from fin_qa_eval.cli import main
from fin_qa_eval.list_questions import collect_list_questions, render_list_questions_text
from fin_qa_eval.loader import load_jsonl

_ROW_KEYS = [
    "id",
    "company",
    "report_period",
    "metric",
    "language",
    "question",
    "question_chars",
]

_SUMMARY_KEYS = [
    "n",
    "n_listed",
    "n_with_question",
    "n_without_question",
]

_FILTER_KEYS = ["company", "metric", "period", "id", "kind"]

_OPEN_FILTERS = {
    "company": None,
    "metric": None,
    "period": None,
    "id": None,
    "kind": None,
}

_SHIPPED_SUMMARY = {
    "n": 38,
    "n_listed": 38,
    "n_with_question": 38,
    "n_without_question": 0,
}

_SHIPPED_HEADER = "list-questions items=38 listed=38 with_question=38 without_question=0"

_FIRST_QUESTION = "按合并口径、不含税，星澜科技2024年第三季度营业收入是多少？"

_BANNED = {"source_text", "evidence_span", "distractors", "reference", "value", "display"}

_SOURCE = "【虚构示例，非真实披露】原文"
_EVIDENCE = "不该打印的跨度"
_DISTRACTOR = "干扰项不该出现"
_DISPLAY = "128.6亿元"
_NOTE = "备注也不该当题面"


def _question_text(item: dict) -> str | None:
    if "question" not in item or item["question"] is None:
        return None
    value = item["question"]
    return value if isinstance(value, str) else str(value)


def _with_question(question: str | None) -> bool:
    return isinstance(question, str) and question.strip() != ""


def test_shipped_eval_set_lists_questions_in_file_order(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)
    report = collect_list_questions(gold, data_name="data/samples/eval_set.jsonl")
    assert list(report) == ["data", "summary", "filters", "items"]
    assert list(report["summary"]) == _SUMMARY_KEYS
    assert report["summary"] == _SHIPPED_SUMMARY
    assert report["filters"] == _OPEN_FILTERS
    assert [row["id"] for row in report["items"]] == [item["id"] for item in gold]
    _assert_partition(report["summary"])

    for row, item in zip(report["items"], gold):
        assert list(row) == _ROW_KEYS
        assert _BANNED.isdisjoint(row)
        question = _question_text(item)
        assert row["question"] == question
        assert row["question_chars"] == (None if question is None else len(question))
        assert _with_question(row["question"])
        assert row["language"] == item["language"]
        assert row["company"] == item["company"]
        assert row["report_period"] == item["report_period"]
        assert row["metric"] == item["metric"]

    first = report["items"][0]
    assert first == {
        "id": "xlkj-2024q3-revenue",
        "company": "星澜科技",
        "report_period": "2024Q3",
        "metric": "revenue",
        "language": "zh",
        "question": _FIRST_QUESTION,
        "question_chars": 31,
    }
    assert len(_FIRST_QUESTION) == 31
    english = _by_id(report, "ccsc-2024q3-revenue")
    assert english["language"] == "en"
    assert english["question_chars"] == len(english["question"])
    assert " " in english["question"]

    text = render_list_questions_text(report)
    lines = text.splitlines()
    assert lines[0] == _SHIPPED_HEADER
    assert "filters " not in text
    assert "None" not in text
    assert "【虚构示例" not in text
    assert _DISPLAY not in text
    assert "母公司营业收入86.2亿元" not in text
    assert "公司合并口径实现营业收入128.6亿元" not in text
    assert "source_text=" not in text
    assert "evidence_span=" not in text
    assert "distractors=" not in text
    assert "reference=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert len(lines) == 39
    assert lines[1] == (
        "xlkj-2024q3-revenue company=星澜科技 period=2024Q3 metric=revenue "
        f"language=zh chars=31 question={_FIRST_QUESTION}"
    )
    assert [line.split(" ", 1)[0] for line in lines[1:]] == [item["id"] for item in gold]
    assert (
        'ccsc-2024q3-revenue company=赤川半导体 period=2024Q3 metric=revenue '
        'language=en chars=96 question="What was Chichuan Semiconductor\'s '
        'consolidated revenue in 2024 Q3, in hundred million yuan (亿元)?"'
    ) in lines
    for item in gold:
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


def test_json_format_matches_collector(repo_root: Path, gold_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(repo_root)
    code, raw = _run(["list-questions", "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    assert raw.startswith("{\n  \"data\"")
    assert "None" not in raw
    assert "【虚构示例" not in raw
    assert _DISPLAY not in raw
    assert '"source_text"' not in raw
    assert '"evidence_span"' not in raw
    assert '"distractors"' not in raw
    assert '"reference"' not in raw
    assert '"display"' not in raw
    payload = json.loads(raw)
    expected = collect_list_questions(
        load_jsonl(gold_path),
        data_name="data/samples/eval_set.jsonl",
    )
    assert payload == expected
    assert payload["data"] == "data/samples/eval_set.jsonl"
    assert list(payload) == ["data", "summary", "filters", "items"]
    assert list(payload["summary"]) == _SUMMARY_KEYS
    assert payload["summary"] == _SHIPPED_SUMMARY
    assert list(payload["filters"]) == _FILTER_KEYS
    assert len(payload["items"]) == 38
    assert list(payload["items"][0]) == _ROW_KEYS
    assert payload["items"][0]["id"] == "xlkj-2024q3-revenue"
    assert payload["items"][0]["question"] == _FIRST_QUESTION
    assert payload["items"][0]["question_chars"] == 31
    assert payload["items"][0]["language"] == "zh"
    assert "星澜科技" in raw
    assert _FIRST_QUESTION in raw


def test_filters_are_exact_and_anded(gold_path: Path) -> None:
    gold = load_jsonl(gold_path)

    code, raw = _run(
        ["list-questions", "--data", str(gold_path), "--format", "json", "--company", "星澜科技"]
    )
    assert code == 0
    company = json.loads(raw)
    assert company["summary"]["n"] == 38
    assert company["summary"] == {
        "n": 38,
        "n_listed": 6,
        "n_with_question": 6,
        "n_without_question": 0,
    }
    assert [row["id"] for row in company["items"]] == [
        item["id"] for item in gold if item["company"] == "星澜科技"
    ]
    assert company["filters"]["company"] == "星澜科技"
    assert all(row["company"] == "星澜科技" for row in company["items"])
    assert all(row["question"] for row in company["items"])

    code, raw = _run(
        ["list-questions", "--data", str(gold_path), "--format", "json", "--metric", "revenue"]
    )
    assert code == 0
    metric = json.loads(raw)
    assert [row["id"] for row in metric["items"]] == [
        item["id"] for item in gold if item["metric"] == "revenue"
    ]
    assert metric["summary"]["n_listed"] == 11
    assert metric["filters"]["metric"] == "revenue"

    code, raw = _run(
        ["list-questions", "--data", str(gold_path), "--format", "json", "--period", "2024Q3"]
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
            "list-questions",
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
    assert one["summary"]["n_with_question"] == 1
    assert one["summary"]["n_without_question"] == 0
    assert one["filters"]["id"] == "xlkj-2024q3-revenue"
    assert one["items"][0]["question"] == _FIRST_QUESTION
    assert one["items"][0]["question_chars"] == 31

    code, raw = _run(
        ["list-questions", "--data", str(gold_path), "--format", "json", "--kind", "with_question"]
    )
    assert code == 0
    present = json.loads(raw)
    assert present["summary"]["n_listed"] == 38
    assert present["summary"]["n_with_question"] == 38
    assert present["summary"]["n_without_question"] == 0
    assert present["filters"]["kind"] == "with_question"
    assert len(present["items"]) == 38

    code, raw = _run(
        [
            "list-questions",
            "--data",
            str(gold_path),
            "--format",
            "json",
            "--kind",
            "missing_question",
        ]
    )
    assert code == 0
    missing = json.loads(raw)
    assert missing["summary"]["n"] == 38
    assert missing["summary"]["n_listed"] == 0
    assert missing["summary"]["n_with_question"] == 0
    assert missing["summary"]["n_without_question"] == 0
    assert missing["items"] == []
    assert missing["filters"]["kind"] == "missing_question"

    code, text = _run(
        ["list-questions", "--data", str(gold_path), "--kind", "missing_question"]
    )
    assert code == 0
    assert text == (
        "list-questions items=38 listed=0 with_question=0 without_question=0\n"
        "filters kind=missing_question\n"
        "no questions\n"
    )

    code, raw = _run(
        [
            "list-questions",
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
            "with_question",
        ]
    )
    assert code == 0
    combined = json.loads(raw)
    assert [row["id"] for row in combined["items"]] == ["xlkj-2024q3-revenue"]
    assert combined["summary"]["n_listed"] == 1
    assert combined["summary"]["n_with_question"] == 1
    assert combined["filters"] == {
        "company": "星澜科技",
        "metric": "revenue",
        "period": "2024Q3",
        "id": "xlkj-2024q3-revenue",
        "kind": "with_question",
    }

    code, text = _run(
        [
            "list-questions",
            "--data",
            str(gold_path),
            "--kind",
            "with_question",
            "--company",
            "星澜科技",
        ]
    )
    assert code == 0
    assert text.startswith(
        "list-questions items=38 listed=6 with_question=6 without_question=0\n"
    )
    assert "filters company=星澜科技 kind=with_question\n" in text
    assert "xlkj-2024q3-revenue " in text
    assert _FIRST_QUESTION in text

    code, text = _run(
        [
            "list-questions",
            "--data",
            str(gold_path),
            "--company",
            "星澜科技",
            "--kind",
            "missing_question",
        ]
    )
    assert code == 0
    assert text == (
        "list-questions items=38 listed=0 with_question=0 without_question=0\n"
        "filters company=星澜科技 kind=missing_question\n"
        "no questions\n"
    )

    code, text = _run(["list-questions", "--data", str(gold_path), "--company", "星澜"])
    assert code == 0
    assert "listed=0" in text
    assert "filters company=星澜\n" in text
    assert text.endswith("no questions\n")
    assert "xlkj-2024q3-revenue" not in text

    code, raw = _run(
        [
            "list-questions",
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
            "--kind",
            "with_question",
        ]
    )
    assert code == 0
    empty = json.loads(raw)
    assert empty["summary"]["n"] == 38
    assert empty["summary"]["n_listed"] == 0
    assert empty["summary"]["n_with_question"] == 0
    assert empty["summary"]["n_without_question"] == 0
    assert empty["items"] == []
    assert "None" not in raw

    code, text = _run(
        [
            "list-questions",
            "--data",
            str(gold_path),
            "--company",
            "no such co",
            "--metric",
            "a=b",
        ]
    )
    assert code == 0
    assert text.startswith("list-questions items=38 listed=0 with_question=0 without_question=0\n")
    assert 'filters company="no such co" metric="a=b"\n' in text
    assert text.endswith("no questions\n")
    assert not text.endswith("\n\n")


def test_schema_flag_is_accepted_and_unused(tmp_path: Path, gold_path: Path, monkeypatch) -> None:
    def fail_schema(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-questions must not load the schema")

    monkeypatch.setattr("fin_qa_eval.cli.load_schema", fail_schema)
    code, text = _run(
        [
            "list-questions",
            "--data",
            str(gold_path),
            "--schema",
            str(tmp_path / "no-such-schema.json"),
        ]
    )
    assert code == 0
    assert text.startswith(_SHIPPED_HEADER + "\n")
    assert _FIRST_QUESTION in text


def test_missing_data_file_exits_2(tmp_path: Path, capsys) -> None:
    code = main(["list-questions", "--data", str(tmp_path / "missing.jsonl")])
    assert code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")

    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json}\n", encoding="utf-8")
    assert main(["list-questions", "--data", str(bad)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")


def test_empty_file_prints_no_questions(tmp_path: Path) -> None:
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    code, text = _run(["list-questions", "--data", str(path)])
    assert code == 0
    assert text == (
        "list-questions items=0 listed=0 with_question=0 without_question=0\n"
        "no questions\n"
    )

    code, raw = _run(["list-questions", "--data", str(path), "--format", "json"])
    assert code == 0
    assert raw.endswith("\n")
    assert not raw.endswith("\n\n")
    payload = json.loads(raw)
    assert payload["summary"] == {
        "n": 0,
        "n_listed": 0,
        "n_with_question": 0,
        "n_without_question": 0,
    }
    assert payload["items"] == []
    assert payload["filters"] == _OPEN_FILTERS
    assert list(payload) == ["data", "summary", "filters", "items"]


def test_missing_empty_whitespace_and_non_string_questions(tmp_path: Path) -> None:
    path = tmp_path / "tiny.jsonl"
    rows = [
        {
            "id": "ok-1",
            "company": "甲公司",
            "report_period": "2024Q3",
            "metric": "revenue",
            "language": "zh",
            "question": "甲公司收入是多少？",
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
        },
        {
            "id": "missing-q",
            "company": "乙公司",
            "report_period": "2024FY",
            "metric": "net_profit",
            "source_text": _SOURCE,
            "evidence_span": _EVIDENCE,
            "notes": _NOTE,
            "reference": {"display": _DISPLAY, "value": 128.6},
        },
        {
            "id": "null-q",
            "company": "丙公司",
            "report_period": "2025Q1",
            "metric": "revenue",
            "language": None,
            "question": None,
        },
        {
            "id": "empty-q",
            "company": "",
            "report_period": "",
            "metric": "",
            "language": "",
            "question": "",
        },
        {
            "id": "ws-q",
            "company": "丁公司",
            "report_period": "2023FY",
            "metric": "revenue",
            "language": "zh",
            "question": "  \t",
        },
        {
            "id": "num-q",
            "company": "戊公司",
            "report_period": "2022FY",
            "metric": "revenue",
            "language": 7,
            "question": 128,
        },
        {
            "id": "bool-q",
            "company": "己公司",
            "report_period": "2021FY",
            "metric": "net_profit",
            "question": True,
        },
        {
            "id": "spaced",
            "company": "甲 公司",
            "report_period": "a=b",
            "metric": "net profit",
            "language": "en",
            "question": 'say "hi"\\',
        },
        {
            "id": "pad-q",
            "question": "  x",
        },
    ]
    path.write_text(
        "# comment\n\n" + "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    assert len(rows) == 9

    code, text = _run(["list-questions", "--data", str(path)])
    assert code == 0
    assert text == (
        "list-questions items=9 listed=9 with_question=5 without_question=4\n"
        "ok-1 company=甲公司 period=2024Q3 metric=revenue "
        "language=zh chars=9 question=甲公司收入是多少？\n"
        "missing-q company=乙公司 period=2024FY metric=net_profit "
        "language=(none) chars=(none) question=(none)\n"
        "null-q company=丙公司 period=2025Q1 metric=revenue "
        "language=(none) chars=(none) question=(none)\n"
        'empty-q company="" period="" metric="" language="" chars=0 question=""\n'
        "ws-q company=丁公司 period=2023FY metric=revenue "
        'language=zh chars=3 question="  \t"\n'
        "num-q company=戊公司 period=2022FY metric=revenue "
        "language=7 chars=3 question=128\n"
        "bool-q company=己公司 period=2021FY metric=net_profit "
        "language=(none) chars=4 question=True\n"
        'spaced company="甲 公司" period="a=b" metric="net profit" '
        'language=en chars=9 question="say \\"hi\\"\\\\"\n'
        'pad-q company=(none) period=(none) metric=(none) '
        'language=(none) chars=3 question="  x"\n'
    )
    assert "None" not in text
    assert "【虚构示例" not in text
    assert _EVIDENCE not in text
    assert _DISTRACTOR not in text
    assert _DISPLAY not in text
    assert _NOTE not in text
    assert "source_text=" not in text
    assert "evidence_span=" not in text
    assert "distractors=" not in text
    assert "reference=" not in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert text.index("ok-1 ") < text.index("missing-q ") < text.index("pad-q ")

    code, raw = _run(["list-questions", "--data", str(path), "--format", "json"])
    assert code == 0
    assert "None" not in raw
    assert "【虚构示例" not in raw
    assert _EVIDENCE not in raw
    assert _DISTRACTOR not in raw
    assert _DISPLAY not in raw
    assert _NOTE not in raw
    assert '"source_text"' not in raw
    assert '"evidence_span"' not in raw
    assert '"distractors"' not in raw
    assert '"reference"' not in raw
    assert '"display"' not in raw
    payload = json.loads(raw)
    assert payload["data"].endswith("tiny.jsonl")
    assert list(payload) == ["data", "summary", "filters", "items"]
    assert list(payload["summary"]) == _SUMMARY_KEYS
    assert payload["summary"] == {
        "n": 9,
        "n_listed": 9,
        "n_with_question": 5,
        "n_without_question": 4,
    }
    _assert_partition(payload["summary"])
    assert payload["filters"] == _OPEN_FILTERS
    by_id = {row["id"]: row for row in payload["items"]}
    assert list(by_id) == [row["id"] for row in rows]
    for row in payload["items"]:
        assert list(row) == _ROW_KEYS
        assert _BANNED.isdisjoint(row)
    assert by_id["ok-1"]["question"] == "甲公司收入是多少？"
    assert by_id["ok-1"]["question_chars"] == 9
    assert by_id["ok-1"]["language"] == "zh"
    assert by_id["missing-q"]["question"] is None
    assert by_id["missing-q"]["question_chars"] is None
    assert by_id["missing-q"]["language"] is None
    assert by_id["null-q"]["question"] is None
    assert by_id["null-q"]["language"] is None
    assert by_id["empty-q"]["question"] == ""
    assert by_id["empty-q"]["question_chars"] == 0
    assert by_id["empty-q"]["language"] == ""
    assert by_id["empty-q"]["company"] == ""
    assert by_id["ws-q"]["question"] == "  \t"
    assert by_id["ws-q"]["question_chars"] == 3
    assert by_id["num-q"]["question"] == "128"
    assert by_id["num-q"]["question_chars"] == 3
    assert by_id["num-q"]["language"] == "7"
    assert by_id["bool-q"]["question"] == "True"
    assert by_id["bool-q"]["question_chars"] == 4
    assert by_id["bool-q"]["language"] is None
    assert by_id["spaced"]["question"] == 'say "hi"\\'
    assert by_id["spaced"]["question_chars"] == 9
    assert by_id["pad-q"]["question"] == "  x"
    assert by_id["pad-q"]["question_chars"] == 3
    assert by_id["pad-q"]["company"] is None
    assert by_id["pad-q"]["report_period"] is None
    assert by_id["pad-q"]["metric"] is None

    code, raw = _run(
        [
            "list-questions",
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
            "--kind",
            "with_question",
        ]
    )
    assert code == 0
    kept = json.loads(raw)
    assert [row["id"] for row in kept["items"]] == ["ok-1"]
    assert kept["summary"]["n"] == 9
    assert kept["summary"]["n_listed"] == 1
    assert kept["summary"]["n_with_question"] == 1
    assert kept["summary"]["n_without_question"] == 0
    assert kept["filters"] == {
        "company": "甲公司",
        "metric": "revenue",
        "period": "2024Q3",
        "id": "ok-1",
        "kind": "with_question",
    }

    code, raw = _run(
        ["list-questions", "--data", str(path), "--format", "json", "--kind", "missing_question"]
    )
    assert code == 0
    absent = json.loads(raw)
    assert [row["id"] for row in absent["items"]] == ["missing-q", "null-q", "empty-q", "ws-q"]
    assert absent["summary"]["n_listed"] == 4
    assert absent["summary"]["n_with_question"] == 0
    assert absent["summary"]["n_without_question"] == 4
    assert all(not _with_question(row["question"]) for row in absent["items"])

    code, raw = _run(
        ["list-questions", "--data", str(path), "--format", "json", "--kind", "with_question"]
    )
    assert code == 0
    present = json.loads(raw)
    assert [row["id"] for row in present["items"]] == [
        "ok-1",
        "num-q",
        "bool-q",
        "spaced",
        "pad-q",
    ]
    assert present["summary"]["n_listed"] == 5
    assert present["summary"]["n_with_question"] == 5
    assert present["summary"]["n_without_question"] == 0

    code, raw = _run(
        [
            "list-questions",
            "--data",
            str(path),
            "--format",
            "json",
            "--company",
            "乙公司",
            "--kind",
            "with_question",
        ]
    )
    assert code == 0
    missed = json.loads(raw)
    assert missed["items"] == []
    assert missed["summary"]["n_listed"] == 0
    assert missed["summary"]["n"] == 9

    code, text = _run(
        [
            "list-questions",
            "--data",
            str(path),
            "--company",
            "甲 公司",
            "--period",
            "a=b",
            "--metric",
            "net profit",
        ]
    )
    assert code == 0
    assert text == (
        "list-questions items=9 listed=1 with_question=1 without_question=0\n"
        'filters company="甲 公司" metric="net profit" period="a=b"\n'
        'spaced company="甲 公司" period="a=b" metric="net profit" '
        'language=en chars=9 question="say \\"hi\\"\\\\"\n'
    )

    code, text = _run(["list-questions", "--data", str(path), "--company", "甲"])
    assert code == 0
    assert "listed=0" in text
    assert text.endswith("no questions\n")
    assert "ok-1 " not in text


def test_normalization_keeps_non_strings_and_raw_lengths() -> None:
    report = collect_list_questions(
        [
            {
                "id": 5,
                "company": None,
                "report_period": 2024,
                "metric": True,
                "language": False,
                "question": False,
            },
            {"id": "blank", "question": "  ", "language": "zh"},
            {"id": "float-q", "question": 53.0},
            {"id": "eq", "question": "a=b"},
            {},
        ],
        data_name="mem",
    )
    assert report["summary"] == {
        "n": 5,
        "n_listed": 5,
        "n_with_question": 3,
        "n_without_question": 2,
    }
    _assert_partition(report["summary"])
    by_id = {row["id"]: row for row in report["items"]}
    assert list(by_id) == ["5", "blank", "float-q", "eq", None]
    assert by_id["5"]["company"] is None
    assert by_id["5"]["report_period"] == "2024"
    assert by_id["5"]["metric"] == "True"
    assert by_id["5"]["language"] == "False"
    assert by_id["5"]["question"] == "False"
    assert by_id["5"]["question_chars"] == 5
    assert by_id["blank"]["question"] == "  "
    assert by_id["blank"]["question_chars"] == 2
    assert by_id["float-q"]["question"] == "53.0"
    assert by_id["float-q"]["question_chars"] == 4
    assert by_id["float-q"]["language"] is None
    assert by_id["eq"]["question"] == "a=b"
    assert by_id["eq"]["question_chars"] == 3
    assert by_id[None]["question"] is None
    assert by_id[None]["question_chars"] is None
    assert by_id[None]["language"] is None
    text = render_list_questions_text(report)
    assert "chars=5 question=False" in text
    assert 'chars=2 question="  "' in text
    assert "chars=4 question=53.0" in text
    assert 'chars=3 question="a=b"' in text
    assert "chars=(none) question=(none)" in text
    assert "question=true" not in text
    assert "question=false" not in text
    assert _DISPLAY not in text


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown kind"):
        collect_list_questions([], data_name="x", kind="nope")

    with pytest.raises(SystemExit) as exc:
        main(["list-questions", "--kind", "nope"])
    assert exc.value.code == 2


def test_list_questions_writes_nothing_and_needs_no_pred(
    tmp_path: Path, gold_path: Path, monkeypatch
) -> None:
    loaded: list[Path] = []
    real_load = load_jsonl

    def spy(path: Path) -> list[dict]:
        loaded.append(Path(path))
        return real_load(path)

    def fail_grade(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-questions must not grade")

    def fail_qc(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-questions must not run qc")

    def fail_schema(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("list-questions must not load the schema")

    monkeypatch.setattr("fin_qa_eval.cli.load_jsonl", spy)
    monkeypatch.setattr("fin_qa_eval.cli.grade", fail_grade)
    monkeypatch.setattr("fin_qa_eval.cli.run_qc", fail_qc)
    monkeypatch.setattr("fin_qa_eval.cli.load_schema", fail_schema)
    monkeypatch.chdir(tmp_path)
    buf = io.StringIO()
    assert main(["list-questions", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert text.startswith(_SHIPPED_HEADER + "\n")
    assert loaded == [gold_path]
    assert list(tmp_path.iterdir()) == []


def test_help_lists_question_filters(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["list-questions", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "list-questions" in help_text
    for flag in (
        "--data",
        "--schema",
        "--format",
        "--company",
        "--metric",
        "--period",
        "--id",
        "--kind",
    ):
        assert flag in help_text
    assert "with_question" in help_text
    assert "missing_question" in help_text

    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    root = capsys.readouterr().out
    assert "list-questions" in root
    assert "list-references" in root


def _assert_partition(summary: dict) -> None:
    assert summary["n_with_question"] + summary["n_without_question"] == summary["n_listed"]


def _by_id(report: dict, item_id: str) -> dict:
    for row in report["items"]:
        if row["id"] == item_id:
            return row
    raise AssertionError(f"missing item {item_id}")


def _run(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    code = main(argv, stdout=buf)
    return code, buf.getvalue()
