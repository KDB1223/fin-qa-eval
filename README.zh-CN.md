# fin-qa-eval

[![CI](https://github.com/KDB1223/fin-qa-eval/actions/workflows/ci.yml/badge.svg)](https://github.com/KDB1223/fin-qa-eval/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

**面向中文财务报告问答的离线评测集和打分器。** 三个维度：数值准确、证据一致、拒答合理。口径（合并/母公司、GAAP/扣非、含税/不含税、归母净利润）写在字段里，混用会被单独记成 `convention_mismatch`，而不是含糊的“算错了”。

不需要 API key。同一份预测文件，分数永远一样。

English: [README.md](README.md) · 课程实验：[docs/lab-zh.md](docs/lab-zh.md)

> **虚构示例数据。** 公司、代码和数字都是编的。每段原文以 `【虚构示例，非真实披露】` 开头，每条样本 `"synthetic": true`。这里没有真实年报摘录。

## 一分钟跑通

在仓库根目录：

```bash
python3 -m pip install -e ".[dev]"
python3 -m fin_qa_eval validate
python3 -m fin_qa_eval qc
python3 -m fin_qa_eval grade --pred examples/predictions.jsonl
python3 -m fin_qa_eval report --pred examples/predictions.jsonl --out examples/scoreboard.md
```

安装进 `PATH` 之后，命令就是 `fin-qa-eval`。`examples/quickstart.sh` 会再确认坏样本的退出码是 1。

| 命令 | 做什么 |
| --- | --- |
| `validate` | 只做 JSON Schema |
| `qc` | 再加上重复题、缺字段、证据不在原文、单位把亿元标成万元 |
| `grade` | 对预测 JSONL 打三维分 |
| `report` | 按公司 / 报告期 / 指标 / 口径 / 单位 / 错误类型写 Markdown，并给数据和提示词清单 |
| `failures` | 列出未满分的题目，带上金标和预测的数值、单位与原始答案 |
| `compare` | 对比两份预测的分数差、提升/退步题目，以及主错误变化 |
| `stats` | 清点金标覆盖（公司、指标、期间、单位、口径、拒答边界），不打分 |
| `list-items` | 逐条列出金标（id、口径、能否作答和拒答原因），不打分，也不读预测 |
| `list-distractors` | 列出 `distractors[]` 里的口径陷阱（原因、数值、单位、原文跨度），不打分，也不读预测 |
| `list-evidence` | 逐条列出金标的证据跨度和来源绑定（是否包含在原文中），不打分，也不读预测 |
| `list-sources` | 按 `source_id` 列出去重后的来源（题数、原文是否一致），不打分，也不打印 `source_text` |
| `list-references` | 逐条列出金标参考答案（数值、展示文本、单位、能否作答、拒答原因、是否需要计算），不打分，也不读预测 |
| `list-questions` | 逐条列出金标的题目原文和字符数，不打分，也不读预测 |
| `list-conventions` | 逐条列出金标口径（scope、basis、profit_view、tax）及计数，不打分，也不读预测 |
| `list-units` | 逐条列出金标要的单位和参考答案单位，并标明是否换算，不打分，也不读预测 |
| `list-tags` | 逐条列出金标标签（tags）及按标签、前缀的计数，不打分，也不读预测 |
| `list-predictions` | 对照金标清点预测文件的覆盖、未知 id、重复 id 和拒答，不打分 |

```bash
python3 -m fin_qa_eval compare --pred-a examples/predictions.jsonl --pred-b examples/predictions.jsonl
```

`compare` 用同一套离线评分比较两份预测，输出分数差、提升或退步的题目，以及主错误从哪类变成哪类。上面这条是自己比自己，分数差为 0。

`grade --format json` 和 `report` 在公司、报告期、指标之外，再按口径（`scope`、`basis`、`profit_view`、`tax`）和单位汇总分数。`stats` 是金标的覆盖清单，不是打分：公司、指标、期间、单位、口径（`scope`、`basis`、`profit_view`、`tax`）、语言和拒答原因。它不读预测文件。

`failures` 列出综合分不到 1 的题目，并接上金标参考答案和实际参与评分的预测（数值、单位、原始答案）。半分也算错例。它是清单，不是门禁：有错例也退出 0。`--fail-under` 仍在 `grade` 上。读文件失败仍退出 2。`--error`、`--company`、`--id` 同时给出时取交集；筛完没有题目也退出 0，并打印 `no failures`。`--format json` 只输出汇总计数和错例，不倒出满分题。

`list-items` 逐条列出金标（id、公司、期间、指标、口径、单位，以及能否作答或拒答原因），不打分，也不读预测文件。`--company`、`--metric`、`--period`、`--id`、`--refusal` 同时给出时取交集；筛完没有题目也退出 0，并打印 `no items`。`--format json` 输出汇总和列出的题目。读文件失败退出 2。

`list-distractors` 按文件顺序逐条列出 `distractors[]` 里的口径陷阱（题目 id、公司、期间、指标、原因、数值、单位、原文跨度），不打分，也不读预测文件。字段缺失、不是数组，或空数组，都不产生行。数组里不是对象的条目会跳过，单靠它不算一条陷阱。`n` 是读入的题目数。`n_with_distractors` 和 `n_without_distractors` 把这些题目分成有陷阱和没有陷阱，筛选不会改变这两个数。`n_listed` 和 `by_reason` 统计筛完后的行；原因按次数从高到低、次数相同再按原因名排序。`--reason`、`--company`、`--metric`、`--id` 同时给出时取交集；筛完没有陷阱也退出 0，并打印 `no distractors`。`--format json` 输出汇总、筛选条件、原因计数和列出的陷阱。读文件失败退出 2。

`list-evidence` 按文件顺序逐条列出金标的证据绑定（来源 id、证据跨度，以及这段跨度是否包含在 `source_text` 里），不打分，也不读预测文件。它不打印 `source_text`。证据跨度缺失或为空的题目也会占一行。是否包含直接用 `qc` 里的 `evidence_contained`：字段缺失或不是字符串时按 `""` 处理，空跨度不算包含。`n` 是读入的题目数。`n_listed`、`n_with_evidence`、`n_without_evidence`、`n_contained`、`n_not_contained`、`n_sources` 统计筛完后的行。`n_with_evidence` 和 `n_without_evidence` 把列出的行分成有证据和没有证据，`n_contained` 和 `n_not_contained` 把它们分成包含和未包含。`n_sources` 只数非空的 `source_id`。`by_source` 按来源 id 计数，次数从高到低，次数相同再按来源 id 排序；缺失的来源 id 是 JSON `null`。`--company`、`--metric`、`--period`、`--id`、`--source`、`--kind`（`with_evidence`、`missing_evidence`、`contained`、`not_contained`）同时给出时取交集。`not_contained` 是非空跨度但没有包含在原文里；空跨度或缺失跨度是 `missing_evidence`。筛完没有题目也退出 0，并打印 `no items`。这是清单，不是门禁：跨度缺失或未包含仍退出 0，门禁仍是 `qc`。读文件失败退出 2。`--format json` 输出汇总、筛选条件、来源计数和列出的题目。`--schema` 可以传入，但这条命令不用它。

`list-references` 按文件顺序逐条列出金标参考答案（数值、单位、展示文本、能否作答、拒答原因，以及 `requires_calculation` 是否为真），不打分，也不读预测文件。它不打印 `question`、`source_text`、`evidence_span` 和 `distractors`。`reference` 缺失、不是对象，或只写了一部分的题目也会占一行。`answerable` 仅当 `reference.answerable is True`。`requires_calculation` 仅当题目上的这个字段是 `True`，缺了或是别的值都算不需要计算。`reference.value` 是整数或浮点数才算有数值，布尔值不算。`n` 是读入的题目数。`n_listed`、`n_answerable`、`n_unanswerable`、`n_calculated`、`n_not_calculated`、`n_with_value`、`n_without_value` 统计筛完后的行。可作答和不可作答把列出的行分成两半，需要计算和不需要计算、有数值和没有数值也一样。不加筛选时，`n` 等于 `n_listed`。`by_refusal` 按拒答原因计数，次数从高到低，次数相同再按原因名排序；缺失的原因是 JSON `null`，排序时当作空字符串。`item_unit` 是题目自己的 `unit`，和 `reference.unit` 并排，方便看单位换算题。`--company`、`--metric`、`--period`、`--id`、`--refusal`、`--kind`（`answerable`、`unanswerable`、`calculated`、`not_calculated`）同时给出时取交集。筛完没有题目也退出 0，并打印 `no references`。这是清单，不是门禁：参考答案缺失、数值为空或拒答仍退出 0，门禁仍是 `qc`。读文件失败退出 2。`--format json` 输出汇总、筛选条件、拒答计数和列出的题目。`--schema` 可以传入，但这条命令不用它。

`list-questions` 按文件顺序逐条列出金标的题目原文，不打分，也不读预测文件。它不打印 `source_text`、`evidence_span`、`distractors` 和参考答案。题目缺失、不是字符串、为空，或只有空白的题也会占一行。`question` 是字符串时原样保留，包括空字符串。缺失或 `null` 是 JSON `null`。不是字符串时用 `str` 转成字符串，转完就是字符串，不从别的字段编造题面。`question_chars` 是这个原始字符串的字符数，不去掉首尾空白；`question` 为 `null` 时它也是 `null`。只有 `question` 是字符串且去掉首尾空白后非空，才算有题面。只含空白算没有题面。`n` 是读入的题目数。`n_listed`、`n_with_question`、`n_without_question` 统计筛完后的行。有题面和没有题面把列出的行分成两半。不加筛选时，`n` 等于 `n_listed`。`--company`、`--metric`、`--period`、`--id`、`--kind`（`with_question`、`missing_question`）同时给出时取交集。`missing_question` 就是没有题面的那一组。筛完没有题目也退出 0，并打印 `no questions`。这是清单，不是门禁：题面缺失或为空仍退出 0，门禁仍是 `qc`。读文件失败退出 2。`--format json` 输出汇总、筛选条件和列出的题目。`--schema` 可以传入，但这条命令不用它。

`list-conventions` 按文件顺序逐条列出金标的口径（`scope`、`basis`、`profit_view`、`tax`），不打分，也不读预测文件。它不打印 `question`、`source_text`、`evidence_span`、`distractors` 和参考答案，也不从题目原文或 `field_conventions.yaml` 里的指标默认值编造口径。`convention` 缺失、为 `null`，或不是对象的题目也会占一行。`convention` 是对象时，这四个字段沿用可选字符串规则：JSON 字符串原样保留，缺失或 `null` 是 JSON `null`，不是字符串时用 `str` 转成字符串。空对象也算有口径。`convention` 缺失、为 `null` 或不是对象时，四个字段都是 JSON `null`，这一行算没有口径。`n` 是读入的题目数。`n_listed`、`n_with_convention`、`n_without_convention` 统计筛完后的行。有口径和没有口径把列出的行分成两半。不加筛选时，`n` 等于 `n_listed`。`by_scope`、`by_basis`、`by_profit_view`、`by_tax` 只统计列出的行，次数从高到低，次数相同再按键名排序；缺失的键是 JSON `null`，排序时当作空字符串。`by_combo` 统计列出的行里不同的口径四元组，字段顺序是 `scope`、`basis`、`profit_view`、`tax`、`n`，排序同样是次数从高到低，然后按这四个字段升序，`null` 当作空字符串。`--company`、`--metric`、`--period`、`--id`、`--scope`、`--basis`、`--profit-view`、`--tax`、`--kind`（`with_convention`、`missing_convention`、`has_profit_view`、`null_profit_view`、`has_tax`、`null_tax`）同时给出时取交集，比较的是已经规范化的字段。`has_profit_view` 和 `has_tax` 只保留非空字符串；`null_profit_view` 和 `null_tax` 是其余行，包括口径缺失。字段为 `null` 时，不会匹配字符串 `null` 或 `(none)`，要用上面的 kind 来选空的 `profit_view` 或 `tax`。筛完没有题目也退出 0，并打印 `no conventions`。这是清单，不是门禁：口径缺失仍退出 0，门禁仍是 `qc`。读文件失败退出 2。`--format json` 输出汇总、筛选条件、直方图和列出的题目。`--schema` 可以传入，但这条命令不用它。

`list-units` 按文件顺序逐条列出金标要的单位（题目上的 `unit`）和参考答案的 `reference.unit`，并标明两者是否相同，不打分，也不读预测文件。它不打印 `question`、`source_text`、`evidence_span`、`distractors` 和参考答案（数值、展示文本、拒答原因），也不从题目原文、展示字符串或 `units.py` 的金额解析里编造单位。题目单位缺失、为 `null` 或不是字符串，以及 `reference` 缺失、不是对象或只写了一部分的题目，也会占一行。`id`、`company`、`report_period`、`metric`、`unit`、`reference_unit` 沿用可选字符串规则：JSON 字符串原样保留，缺失或 `null` 是 JSON `null`，不是字符串时用 `str` 转成字符串。`reference` 缺失、为 `null` 或不是对象时，`reference_unit` 是 JSON `null`。只有规范化之后是非空字符串，才算有单位。`n` 是读入的题目数。`n_listed`、`n_with_unit`、`n_without_unit`、`n_with_reference_unit`、`n_without_reference_unit`、`n_same_unit`、`n_conversion`、`n_incomplete` 统计筛完后的行。有单位和没有单位把列出的行分成两半，有参考单位和没有参考单位也一样。`n_same_unit` 是两个单位都是非空字符串且相等。`n_conversion` 是两个都非空且不同，例如题目问万元、参考答案是亿元。`n_incomplete` 是题目单位或参考单位缺失或为空。这三项把列出的行分成三份。不加筛选时，`n` 等于 `n_listed`。`by_unit` 和 `by_reference_unit` 只统计列出的行，次数从高到低，次数相同再按键名排序；缺失的键是 JSON `null`，排序时当作空字符串。`by_combo` 统计列出的行里不同的（`unit`，`reference_unit`）组合，字段顺序是 `unit`、`reference_unit`、`n`，排序同样是次数从高到低，然后按这两个字段升序，`null` 当作空字符串。`--company`、`--metric`、`--period`、`--id`、`--unit`、`--reference-unit`、`--kind`（`with_unit`、`missing_unit`、`with_reference_unit`、`missing_reference_unit`、`same_unit`、`conversion`、`incomplete`、`money`、`percent`）同时给出时取交集，比较的是已经规范化的字段。`money` 和 `percent` 用 `is_money`、`is_percent` 判断题目单位；缺失、空字符串或未知单位两边都不是。字段为 `null` 时，不会匹配字符串 `null` 或 `(none)`。筛完没有题目也退出 0，并打印 `no units`。这是清单，不是门禁：单位缺失、参考答案缺失，或这是一道单位换算题，仍退出 0，门禁仍是 `qc`。读文件失败退出 2。`--format json` 输出汇总、筛选条件、直方图和列出的题目。`--schema` 可以传入，但这条命令不用它。

`list-tags` 按文件顺序逐条列出金标的 `tags`，不打分，也不读预测文件。它不打印 `question`、`source_text`、`evidence_span`、`distractors`、`notes` 和参考答案，也不从题目原文、备注或其他字段编造标签。`tags` 缺失、为 `null` 或不是数组的题目也会占一行。`id`、`company`、`report_period`、`metric` 沿用可选字符串规则：JSON 字符串原样保留，缺失或 `null` 是 JSON `null`，不是字符串时用 `str` 转成字符串。`tags` 是按存储顺序排列的 JSON 数组。`tags` 缺失、为 `null` 或不是数组时，这一行的 `tags` 是 `[]`。数组里的 JSON 字符串原样保留，包括空字符串。`null` 或不是字符串的元素不是标签：跳过，不用 `str` 编造成标签。同一题里重复的字符串仍按原样重复留在该行的数组里。`n_tags` 是这个数组的长度。只有至少有一个非空标签字符串，这一行才算有标签。空数组，或只含空字符串的数组，算没有标签。`n` 是读入的题目数。`n_listed`、`n_with_tags`、`n_without_tags`、`n_tag_occurrences`、`n_distinct_tags` 统计筛完后的行。有标签和没有标签把列出的行分成两半。`n_tag_occurrences` 是这些行上的标签条目总数，同一题里的重复标签和空字符串也计入。`n_distinct_tags` 是非空标签字符串的不同个数。不加筛选时，`n` 等于 `n_listed`。`by_tag` 统计列出的题目里，每个不同标签至少出现一次的题数；同一题把同一个标签写了多次，这个标签只计一次。次数从高到低，次数相同再按标签名升序。没有标签的题目不另开一个 null 桶。`by_prefix` 用同样的方式按前缀计数。标签含有 `:` 时，前缀是第一个 `:` 之前的子串，否则前缀就是整个标签，因此 `boundary`、`calc`、`core` 这些切片仍然看得见。`--company`、`--metric`、`--period`、`--id`、`--tag`、`--prefix`、`--kind`（`with_tags`、`missing_tags`、`boundary`、`core`、`calc`）同时给出时取交集，比较的是已经规范化的字段。`--tag` 保留行内标签数组含有这个精确字符串的题目。`--prefix` 保留任一标签等于该前缀，或以 `前缀 + ":"` 开头的题目。`boundary` 是任一标签等于 `boundary`，或以 `boundary:` 开头。`core` 是任一标签等于 `core`。`calc` 是任一标签等于 `calc`，或以 `calc:` 开头。字段为 `null` 时，不会匹配字符串 `null` 或 `(none)`。筛完没有题目也退出 0，并打印 `no tags`。这是清单，不是门禁：标签缺失仍退出 0，门禁仍是 `qc`。读文件失败退出 2。`--format json` 输出汇总、筛选条件、直方图和列出的题目。`--schema` 可以传入，但这条命令不用它。

`list-sources` 按金标里第一次出现的顺序，为每个不同的 `source_id` 列一行，不打分，也不读预测文件。它不打印 `source_text`，也不打印虚构横幅，只报告 `source_chars`。`source_id` 缺失、为空或不是字符串时并成一行，JSON 里是 `null`，文本里打印 `(none)`。`company` 和 `report_period` 仅当这一组每道题的值都是同一个非空值时才写出，混用或缺失则是 JSON `null`。`consistent` 表示这一组每道题的 `source_text` 相同。缺失或不是字符串的 `source_text` 算同一个值，所以两道都缺原文仍然一致，缺原文和一段字符串则不一致。组内一致且原文是字符串时，`source_chars` 是这段原文的字符数，否则是 `0`。`n` 是读入的题目数。`n_listed`、`n_items`、`n_consistent`、`n_inconsistent`、`n_missing_id` 统计筛完后的来源。`n_items` 是这些来源绑住的金标题数（文本里写作 `bound`）。不加筛选时，`n_listed` 是不同来源的个数，`n_items` 等于 `n`。`n_consistent` 和 `n_inconsistent` 把列出的来源分成一致和不一致。`n_missing_id` 是列出的来源里没有 `source_id` 的行数。`--company`、`--period`、`--source`、`--id`、`--kind`（`consistent`、`inconsistent`、`missing_id`）同时给出时取交集，比较的是来源行。`--source` 和 `--id` 都匹配 `source_id`；两个都给时，必须都对上。筛完没有来源也退出 0，并打印 `no sources`。这是清单，不是门禁，门禁仍是 `qc`。读文件失败退出 2。`--format json` 输出汇总、筛选条件和来源行。`--schema` 可以传入，但这条命令不用它。

`list-predictions` 把预测 JSONL 对照金标做覆盖清单，不打分。它不调用模型，不写文件，也不跑评分器，分数不变。预测行按文件顺序全部保留，包括没有 id 的行和重复 id。`grade` 会丢掉没有可用 id 的行，同一个 id 只留最后一行；这条命令每一行都列出，只把后出现的标成重复。可用 id 是非空字符串。`in_gold` 仅当这个 id 出现在金标上。`unknown` 是有可用 id、但不在金标里。`missing_gold` 按金标文件顺序列出没有任何可用预测的金标 id，行筛选不会把它藏起来。`n_gold`、`n_pred`、`n_gold_covered`、`n_gold_missing`、`n_missing_id`、`n_unknown`、`n_duplicate` 统计读入的文件。`n_listed`、`n_refused`、`n_with_value`、`n_with_evidence`、`n_in_gold` 统计筛完后的行。拒答直接用评分器里的 `prediction_refused`，不另写规则。`--id`、`--company`、`--kind`（`in_gold`、`unknown`、`missing_id`、`duplicate`、`refused`）同时给出时取交集。筛完没有行也退出 0，并打印 `no predictions`。清单成功就退出 0，空预测文件、未知 id 或重复 id 也一样。`--fail-under` 仍在 `grade` 上。读文件失败退出 2。`--format json` 输出汇总、筛选条件、缺预测的金标 id 和列出的行。

```bash
python3 -m fin_qa_eval stats
python3 -m fin_qa_eval list-items
python3 -m fin_qa_eval list-items --company 星澜科技
python3 -m fin_qa_eval list-distractors
python3 -m fin_qa_eval list-distractors --reason parent_scope
python3 -m fin_qa_eval list-evidence
python3 -m fin_qa_eval list-evidence --source src-xlkj-2024q3
python3 -m fin_qa_eval list-evidence --kind not_contained
python3 -m fin_qa_eval list-sources
python3 -m fin_qa_eval list-sources --source src-xlkj-2024q3
python3 -m fin_qa_eval list-sources --kind inconsistent
python3 -m fin_qa_eval list-references
python3 -m fin_qa_eval list-references --company 星澜科技
python3 -m fin_qa_eval list-references --kind calculated
python3 -m fin_qa_eval list-questions
python3 -m fin_qa_eval list-questions --company 星澜科技
python3 -m fin_qa_eval list-questions --kind missing_question
python3 -m fin_qa_eval list-conventions
python3 -m fin_qa_eval list-conventions --scope consolidated
python3 -m fin_qa_eval list-conventions --kind null_profit_view
python3 -m fin_qa_eval list-units
python3 -m fin_qa_eval list-units --unit CNY_ten_thousand
python3 -m fin_qa_eval list-units --kind conversion
python3 -m fin_qa_eval list-tags
python3 -m fin_qa_eval list-tags --tag core
python3 -m fin_qa_eval list-tags --prefix boundary
python3 -m fin_qa_eval list-tags --kind calc
python3 -m fin_qa_eval list-predictions --pred examples/predictions.jsonl
python3 -m fin_qa_eval list-predictions --pred examples/predictions.jsonl --kind unknown
python3 -m fin_qa_eval failures --pred examples/predictions.jsonl
python3 -m fin_qa_eval failures --pred examples/predictions.jsonl --error convention_mismatch
```

## 示例记分板

`examples/predictions.jsonl` 是写死的 **fixture-extractor-v1**，用来展示陷阱，不是某个在线模型的输出。完整报告在 [examples/scoreboard.md](examples/scoreboard.md)。

| 维度 | 得分 |
| --- | ---: |
| 数值准确 | 0.7632 |
| 证据一致 | 0.8421 |
| 拒答合理 | 0.9211 |
| **综合** | **0.8421** |

38 题，28 题满分。综合分是三个维度的算术平均。

| 公司 | 题数 | 综合 | 主要错误 |
| --- | ---: | ---: | --- |
| 北辰医药 | 8 | 0.9167 | unit_scale_error |
| 岚桥物流 | 4 | 0.5000 | under_refusal |
| 星澜科技 | 6 | 0.8889 | convention_mismatch |
| 梧桐家居 | 2 | 0.8333 | evidence_not_in_source |
| 澄海乳业 | 4 | 0.8333 | convention_mismatch |
| 白露食品 | 5 | 0.8000 | over_refusal |
| 赤川半导体 | 3 | 0.8889 | unit_scale_error |
| 青禾新能源 | 6 | 0.9444 | sign_error |

| 错误类型 | 条数 | 在本数据集里的意思 |
| --- | ---: | --- |
| convention_mismatch | 2 | 答了另一种口径：母公司收入，或含税销售额 |
| unit_scale_error | 2 | 数字搬过去了，万/亿/百万没有换算 |
| under_refusal | 2 | 该拒答时编了一个数 |
| evidence_overclaim | 2 | 拒答题却拿片段里的字当证据 |
| sign_error | 1 | 经营现金流 −3.8 被答成 +3.8 |
| over_refusal | 1 | 0.82 亿元已经写明，却拒答 |
| numeric_mismatch | 1 | 同比 4.73% 被答成 4.50% |
| evidence_not_in_source | 1 | 数字对，证据不是原文子串 |

## 口径怎么写进数据

每道题的 `convention` 固定四件事：

| 字段 | 取值 | 不写清楚时会抓错的数 |
| --- | --- | --- |
| `scope` | 合并 `consolidated` / 母公司 `parent` | 128.6 亿元 vs 86.2 亿元 |
| `basis` | GAAP `gaap` / 扣非 `non_gaap` | 归母净利润 vs 扣非未披露 |
| `profit_view` | 归母 `attributable` / 净利润 `net` / 营业利润 `operating` | 利润口径 |
| `tax` | 不含税 `ex_tax` / 含税 `inc_tax` | 92.4 亿元 vs 104.4 亿元 |

邻近的错误数字放在 `distractors` 里，并标上原因（`parent_scope`、`tax_inclusive`、`overseas_only`、`prior_period` 等）。预测值在单位换算后贴上干扰项，就记 `convention_mismatch`。字段说明见 [`data/schema/field_conventions.yaml`](data/schema/field_conventions.yaml)。

同比是百分数本身：`+14.41` 表示增长 14.41%，不是 0.1441。四舍五入（half-up）到 0.01 个百分点。证据里先写本期、再写比较期。比较期小于等于 0 时，本项目不计算百分比，样本标成拒答，原因是 `convention_conflict`。

金额先换到元再比较，相对误差 0.1% 或绝对误差 1 元以内算对。同比绝对误差 0.05 个百分点以内算对。差 10、100、1千、1万、1百万、1亿倍，记 `unit_scale_error`。

## 一条样本长什么样

```json
{
  "id": "xlkj-2024q3-revenue",
  "company": "星澜科技",
  "report_period": "2024Q3",
  "metric": "revenue",
  "convention": {"scope": "consolidated", "basis": "gaap", "profit_view": null, "tax": "ex_tax"},
  "unit": "CNY_hundred_million",
  "question": "按合并口径、不含税，星澜科技2024年第三季度营业收入是多少？",
  "evidence_span": "公司合并口径实现营业收入128.6亿元",
  "reference": {"answerable": true, "value": 128.6, "unit": "CNY_hundred_million", "display": "128.6亿元", "refusal_reason": null},
  "synthetic": true
}
```

评测集 38 题，覆盖营业收入、净利润、经营现金流以及同比，并包含单位换算和拒答边界：证据不足、单位不明、口径冲突、期间超出片段。Schema 在 [`data/schema/eval_item.schema.json`](data/schema/eval_item.schema.json)。

预测文件同样是 JSONL。给了 `value` 和 `unit` 就用它们；否则从 `answer` 里解析第一个带单位的数字。拒答可以设 `refused: true`，或在答案里写「拒答 / 未披露 / 证据不足」。证据必须是 `source_text` 的连续片段。

```json
{"id": "xlkj-2024q3-revenue", "answer": "128.6亿元", "value": 128.6, "unit": "CNY_hundred_million", "evidence": "公司合并口径实现营业收入128.6亿元", "refused": false}
```

## 质检会拦住什么

`data/fixtures/bad_samples.jsonl` 是故意写坏的，`qc` 必须失败（退出码 1）。里面有：

- 重复 `id`、重复问法
- 缺 `question`
- 证据不在原文里
- 证据写「18.3亿元」，参考答案却标成 18.3 万元
- 拒答题还填着数值、没有拒答原因
- 干扰项和金标一样，陷阱失效
- `synthetic` 不是 `true`
- 未知指标 `ebitda`

正式评测集 `data/samples/eval_set.jsonl` 上，`validate` 和 `qc` 都应该通过。

## 代码地图

```
data/schema/          JSON Schema 与口径说明
data/samples/         38 条虚构评测题
data/fixtures/        质检必须失败的坏样本
data/materialize.py   可读的数据源，用来重新生成 JSONL
examples/             fixture 预测与评分报告
src/fin_qa_eval/
  units.py            解析亿元、万元、百分比，换算并标记数量级/符号错误
  schema.py           读 Schema
  qc.py               重复、缺失、证据、单位异常
  graders.py          三个评分维度，并按口径和单位汇总
  report.py           公司 / 期间 / 指标 / 口径 / 单位归因表和改进清单
  failures.py         未满分题目，带金标和预测值
  compare.py          两份预测的分数差和主错误变化
  stats.py            金标覆盖：公司、口径、拒答边界
  list_items.py       金标逐条清单：id、口径、能否作答和拒答原因
  list_distractors.py 金标口径陷阱清单：原因、数值、单位、原文跨度
  list_evidence.py    金标证据清单：来源 id、证据跨度、是否包含在原文中
  list_sources.py     金标来源清单：来源 id、公司、期间、原文长度、原文是否一致
  list_references.py  金标参考答案清单：数值、展示文本、单位、拒答原因、是否需要计算
  list_questions.py   金标题面清单：题目原文和字符数
  list_conventions.py 金标口径清单：scope、basis、profit_view、tax
  list_units.py       金标单位清单：题目单位、参考答案单位、是否换算
  list_tags.py        金标标签清单：tags，以及 boundary、core、calc 前缀切片
  list_predictions.py 预测覆盖清单：是否在金标中、未知 id、重复 id、拒答
  cli.py              validate / qc / grade / report / failures / compare / stats / list-items / list-distractors / list-evidence / list-sources / list-references / list-questions / list-conventions / list-units / list-tags / list-predictions
```

报告末尾的改进清单按本次出现的错误类型生成，分成「数据」和「提示词」两节。例如单位错误会要求提示词写出「1亿元 = 10,000万元 = 100百万元」。

## 测试

GitHub Actions 在 Python 3.10、3.11、3.12 上跑 `pytest`，再跑 `validate`、`qc`、`stats`、`list-evidence`、`list-sources`、`list-references`、`list-questions`、`list-conventions`、`list-units`、`list-tags`、`grade`、`failures`、`list-predictions`，并检查坏样本的退出码是 1。CI 不需要密钥。

```bash
pytest
```

新增题目改 `data/materialize.py`，然后 `python3 data/materialize.py`。约定见 [CONTRIBUTING.md](CONTRIBUTING.md)。想把这套题当一次实验课，看 [docs/lab-zh.md](docs/lab-zh.md)。

## 许可

MIT。数据集是为本仓库写的虚构文本。
