import io
import json

from fin_qa_eval.cli import main


def test_validate_qc_grade_and_report(tmp_path, gold_path, bad_path, pred_path) -> None:
    assert main(["validate", "--data", str(gold_path)]) == 0
    assert main(["qc", "--data", str(gold_path)]) == 0
    assert main(["qc", "--data", str(bad_path)]) == 1
    assert main(["validate", "--data", str(bad_path)]) == 1
    assert main(["grade", "--data", str(gold_path), "--pred", str(pred_path)]) == 0
    assert (
        main(
            [
                "grade",
                "--data",
                str(gold_path),
                "--pred",
                str(pred_path),
                "--fail-under",
                "0.99",
            ]
        )
        == 1
    )
    out = tmp_path / "scoreboard.md"
    assert (
        main(
            [
                "report",
                "--data",
                str(gold_path),
                "--pred",
                str(pred_path),
                "--out",
                str(out),
            ]
        )
        == 0
    )
    text = out.read_text(encoding="utf-8")
    assert "综合 overall" in text
    assert "按公司" in text
    assert "按错误类型" in text
    metric_at = text.index("## 按指标 / By metric")
    error_at = text.index("## 按错误类型 / By error type")
    for heading in (
        "## 按口径范围 / By scope",
        "## 按会计基础 / By basis",
        "## 按利润视角 / By profit view",
        "## 按含税口径 / By tax",
        "## 按单位 / By unit",
    ):
        assert metric_at < text.index(heading) < error_at

    buf = io.StringIO()
    assert (
        main(
            [
                "grade",
                "--data",
                str(gold_path),
                "--pred",
                str(pred_path),
                "--format",
                "json",
            ],
            stdout=buf,
        )
        == 0
    )
    payload = json.loads(buf.getvalue())
    assert {"consolidated", "parent"} <= set(payload["summary"]["by_scope"])
    assert "(none)" in payload["summary"]["by_profit_view"]
    by_id = {item["id"]: item for item in payload["items"]}
    assert by_id["xlkj-2024q3-revenue"]["scope"] == "consolidated"
    assert by_id["xlkj-2024q3-revenue"]["profit_view"] == "(none)"
    assert by_id["xlkj-2024q3-revenue"]["unit"] == "CNY_hundred_million"


def test_stats_command(gold_path) -> None:
    buf = io.StringIO()
    assert main(["stats", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert "items=38" in text
    assert "by_scope" in text

    buf = io.StringIO()
    assert main(["stats", "--data", str(gold_path), "--format", "json"], stdout=buf) == 0
    payload = json.loads(buf.getvalue())
    assert payload["n"] == 38


def test_list_distractors_command(gold_path) -> None:
    buf = io.StringIO()
    assert main(["list-distractors", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert "items=38" in text
    assert "listed=6" in text
    assert "with_distractors=6" in text
    assert "without_distractors=32" in text

    buf = io.StringIO()
    assert main(["list-distractors", "--data", str(gold_path), "--format", "json"], stdout=buf) == 0
    payload = json.loads(buf.getvalue())
    assert payload["summary"]["n"] == 38
    assert payload["summary"]["n_listed"] == 6
    assert payload["summary"]["n_with_distractors"] == 6
    assert payload["by_reason"][0]["key"] == "parent_scope"


def test_list_items_command(gold_path) -> None:
    buf = io.StringIO()
    assert main(["list-items", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert "items=38" in text
    assert "listed=38" in text

    buf = io.StringIO()
    assert main(["list-items", "--data", str(gold_path), "--format", "json"], stdout=buf) == 0
    payload = json.loads(buf.getvalue())
    assert payload["summary"]["n"] == 38
    assert payload["summary"]["n_listed"] == 38


def test_list_evidence_command(gold_path) -> None:
    buf = io.StringIO()
    assert main(["list-evidence", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert "items=38" in text
    assert "listed=38" in text
    assert "with_evidence=38" in text
    assert "without_evidence=0" in text
    assert "contained=38" in text
    assert "not_contained=0" in text
    assert "sources=8" in text
    assert "src-bcyy-2024fy n=8" in text
    assert "【虚构示例" not in text

    buf = io.StringIO()
    assert main(["list-evidence", "--data", str(gold_path), "--format", "json"], stdout=buf) == 0
    payload = json.loads(buf.getvalue())
    assert payload["summary"]["n"] == 38
    assert payload["summary"]["n_listed"] == 38
    assert payload["summary"]["n_with_evidence"] == 38
    assert payload["summary"]["n_contained"] == 38
    assert payload["summary"]["n_not_contained"] == 0
    assert payload["summary"]["n_sources"] == 8
    assert payload["by_source"][0] == {"key": "src-bcyy-2024fy", "n": 8}
    assert len(payload["by_source"]) == 8
    assert len(payload["items"]) == 38


def test_list_sources_command(gold_path) -> None:
    buf = io.StringIO()
    assert main(["list-sources", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert "items=38" in text
    assert "listed=8" in text
    assert "bound=38" in text
    assert "consistent=8" in text
    assert "inconsistent=0" in text
    assert "missing_id=0" in text
    assert text.splitlines()[1].startswith("src-xlkj-2024q3 ")
    assert "【虚构示例" not in text
    assert "source_text=" not in text

    buf = io.StringIO()
    assert main(["list-sources", "--data", str(gold_path), "--format", "json"], stdout=buf) == 0
    payload = json.loads(buf.getvalue())
    assert payload["summary"]["n"] == 38
    assert payload["summary"]["n_listed"] == 8
    assert payload["summary"]["n_items"] == 38
    assert payload["summary"]["n_consistent"] == 8
    assert payload["summary"]["n_inconsistent"] == 0
    assert payload["summary"]["n_missing_id"] == 0
    assert payload["sources"][0]["source_id"] == "src-xlkj-2024q3"
    assert len(payload["sources"]) == 8
    assert "source_text" not in payload["sources"][0]


def test_list_references_command(gold_path) -> None:
    buf = io.StringIO()
    assert main(["list-references", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert "items=38" in text
    assert "listed=38" in text
    assert "answerable=32" in text
    assert "unanswerable=6" in text
    assert "calculated=4" in text
    assert "not_calculated=34" in text
    assert "with_value=32" in text
    assert "without_value=6" in text
    assert "by_refusal:" in text
    assert "(none) count=32" in text
    assert "【虚构示例" not in text
    assert "question=" not in text

    buf = io.StringIO()
    assert main(["list-references", "--data", str(gold_path), "--format", "json"], stdout=buf) == 0
    payload = json.loads(buf.getvalue())
    assert payload["summary"]["n"] == 38
    assert payload["summary"]["n_listed"] == 38
    assert payload["summary"]["n_answerable"] == 32
    assert payload["summary"]["n_unanswerable"] == 6
    assert payload["summary"]["n_calculated"] == 4
    assert payload["summary"]["n_with_value"] == 32
    assert payload["by_refusal"][0] == {"refusal_reason": None, "count": 32}
    assert len(payload["items"]) == 38
    assert payload["items"][0]["value"] == 128.6
    assert "question" not in payload["items"][0]


def test_list_questions_command(gold_path) -> None:
    buf = io.StringIO()
    assert main(["list-questions", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert text.startswith(
        "list-questions items=38 listed=38 with_question=38 without_question=0\n"
    )
    assert "xlkj-2024q3-revenue " in text
    assert "按合并口径、不含税，星澜科技2024年第三季度营业收入是多少？" in text
    assert "【虚构示例" not in text
    assert "source_text=" not in text
    assert "evidence_span=" not in text
    assert "distractors=" not in text

    buf = io.StringIO()
    assert main(["list-questions", "--data", str(gold_path), "--format", "json"], stdout=buf) == 0
    payload = json.loads(buf.getvalue())
    assert payload["summary"]["n"] == 38
    assert payload["summary"]["n_listed"] == 38
    assert payload["summary"]["n_with_question"] == 38
    assert payload["summary"]["n_without_question"] == 0
    assert len(payload["items"]) == 38
    assert payload["items"][0]["id"] == "xlkj-2024q3-revenue"
    assert (
        payload["items"][0]["question"]
        == "按合并口径、不含税，星澜科技2024年第三季度营业收入是多少？"
    )
    assert payload["items"][0]["question_chars"] == 31
    assert "source_text" not in payload["items"][0]
    assert "evidence_span" not in payload["items"][0]
    assert "distractors" not in payload["items"][0]
    assert "reference" not in payload["items"][0]


def test_list_conventions_command(gold_path) -> None:
    buf = io.StringIO()
    assert main(["list-conventions", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert text.startswith(
        "list-conventions items=38 listed=38 with_convention=38 without_convention=0\n"
    )
    assert "by_scope:\n  consolidated n=36\n  parent n=2\n" in text
    assert "by_profit_view:\n  (none) n=24\n  attributable n=13\n  net n=1\n" in text
    assert "by_tax:\n  (none) n=22\n  ex_tax n=16\n" in text
    assert "xlkj-2024q3-revenue " in text
    assert "profit_view=(none)" in text
    assert "tax=ex_tax" in text
    assert "【虚构示例" not in text
    assert "question=" not in text
    assert "source_text=" not in text

    buf = io.StringIO()
    assert main(["list-conventions", "--data", str(gold_path), "--format", "json"], stdout=buf) == 0
    payload = json.loads(buf.getvalue())
    assert payload["summary"]["n"] == 38
    assert payload["summary"]["n_listed"] == 38
    assert payload["summary"]["n_with_convention"] == 38
    assert payload["summary"]["n_without_convention"] == 0
    assert payload["by_scope"][0] == {"key": "consolidated", "n": 36}
    assert payload["by_profit_view"][0] == {"key": None, "n": 24}
    assert payload["by_tax"][0] == {"key": None, "n": 22}
    assert len(payload["by_combo"]) == 7
    assert len(payload["items"]) == 38
    assert payload["items"][0]["id"] == "xlkj-2024q3-revenue"
    assert payload["items"][0]["scope"] == "consolidated"
    assert payload["items"][0]["profit_view"] is None
    assert payload["items"][0]["tax"] == "ex_tax"
    assert "question" not in payload["items"][0]
    assert "source_text" not in payload["items"][0]
    assert "evidence_span" not in payload["items"][0]
    assert "distractors" not in payload["items"][0]
    assert "reference" not in payload["items"][0]


def test_list_units_command(gold_path) -> None:
    buf = io.StringIO()
    assert main(["list-units", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert text.startswith(
        "list-units items=38 listed=38 with_unit=38 without_unit=0 "
        "same_unit=32 conversion=0 incomplete=6\n"
    )
    assert "by_unit:\n  CNY_hundred_million n=26\n  percent n=10\n  CNY_ten_thousand n=2\n" in text
    assert (
        "by_reference_unit:\n  CNY_hundred_million n=21\n  percent n=9\n  (none) n=6\n" in text
    )
    assert "xlkj-2024q3-revenue " in text
    assert "unit=CNY_hundred_million" in text
    assert "reference_unit=CNY_hundred_million" in text
    assert "reference_unit=(none)" in text
    assert "【虚构示例" not in text
    assert "question=" not in text
    assert "source_text=" not in text

    buf = io.StringIO()
    assert main(["list-units", "--data", str(gold_path), "--format", "json"], stdout=buf) == 0
    payload = json.loads(buf.getvalue())
    assert payload["summary"]["n"] == 38
    assert payload["summary"]["n_listed"] == 38
    assert payload["summary"]["n_with_unit"] == 38
    assert payload["summary"]["n_without_unit"] == 0
    assert payload["summary"]["n_same_unit"] == 32
    assert payload["summary"]["n_conversion"] == 0
    assert payload["summary"]["n_incomplete"] == 6
    assert payload["by_unit"][0] == {"key": "CNY_hundred_million", "n": 26}
    assert payload["by_reference_unit"][2] == {"key": None, "n": 6}
    assert len(payload["by_combo"]) == 5
    assert len(payload["items"]) == 38
    assert payload["items"][0]["id"] == "xlkj-2024q3-revenue"
    assert payload["items"][0]["unit"] == "CNY_hundred_million"
    assert payload["items"][0]["reference_unit"] == "CNY_hundred_million"
    assert "question" not in payload["items"][0]
    assert "source_text" not in payload["items"][0]
    assert "evidence_span" not in payload["items"][0]
    assert "distractors" not in payload["items"][0]
    assert "reference" not in payload["items"][0]
    assert "value" not in payload["items"][0]
    assert "display" not in payload["items"][0]
    assert "refusal_reason" not in payload["items"][0]


def test_list_tags_command(gold_path) -> None:
    buf = io.StringIO()
    assert main(["list-tags", "--data", str(gold_path)], stdout=buf) == 0
    text = buf.getvalue()
    assert text.startswith(
        "list-tags items=38 listed=38 with_tags=38 without_tags=0 "
        "tag_occurrences=48 distinct_tags=11\n"
    )
    assert "by_tag:\n  core n=21\n" in text
    assert (
        "by_prefix:\n  core n=21\n  boundary n=20\n  calc n=4\n  bilingual n=1\n" in text
    )
    assert "xlkj-2024q3-revenue " in text
    assert "tags=core,boundary:scope_distractor" in text
    assert "【虚构示例" not in text
    assert "question=" not in text
    assert "source_text=" not in text
    assert "notes=" not in text

    buf = io.StringIO()
    assert main(["list-tags", "--data", str(gold_path), "--format", "json"], stdout=buf) == 0
    payload = json.loads(buf.getvalue())
    assert payload["summary"]["n"] == 38
    assert payload["summary"]["n_listed"] == 38
    assert payload["summary"]["n_with_tags"] == 38
    assert payload["summary"]["n_without_tags"] == 0
    assert payload["summary"]["n_tag_occurrences"] == 48
    assert payload["summary"]["n_distinct_tags"] == 11
    assert payload["by_tag"][0] == {"key": "core", "n": 21}
    assert payload["by_prefix"][0] == {"key": "core", "n": 21}
    assert payload["by_prefix"][1] == {"key": "boundary", "n": 20}
    assert len(payload["items"]) == 38
    assert payload["items"][0]["id"] == "xlkj-2024q3-revenue"
    assert payload["items"][0]["tags"] == ["core", "boundary:scope_distractor"]
    assert payload["items"][0]["n_tags"] == 2
    assert "question" not in payload["items"][0]
    assert "source_text" not in payload["items"][0]
    assert "notes" not in payload["items"][0]
    assert "reference" not in payload["items"][0]


def test_list_predictions_command(gold_path, pred_path) -> None:
    buf = io.StringIO()
    assert main(
        ["list-predictions", "--data", str(gold_path), "--pred", str(pred_path)],
        stdout=buf,
    ) == 0
    text = buf.getvalue()
    assert "gold=38" in text
    assert "pred=38" in text
    assert "listed=38" in text
    assert "covered=38" in text
    assert "missing_gold=0" in text

    buf = io.StringIO()
    assert main(
        [
            "list-predictions",
            "--data",
            str(gold_path),
            "--pred",
            str(pred_path),
            "--format",
            "json",
        ],
        stdout=buf,
    ) == 0
    payload = json.loads(buf.getvalue())
    assert payload["summary"]["n_gold"] == 38
    assert payload["summary"]["n_pred"] == 38
    assert payload["summary"]["n_gold_covered"] == 38
    assert payload["summary"]["n_gold_missing"] == 0
    assert payload["missing_gold"] == []
