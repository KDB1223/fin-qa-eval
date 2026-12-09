# Examples

`predictions.jsonl` is the offline fixture model **fixture-extractor-v1**. It answers most of the synthetic items correctly and misses the traps on purpose:

| Item | What the fixture does |
| --- | --- |
| `xlkj-2024q3-revenue` | Answers the parent-company figure (口径 / scope) |
| `chry-2024h1-revenue` | Answers tax-inclusive sales instead of ex-tax revenue |
| `bcyy-2024fy-revenue-wanyuan` | Copies 356.2 into 万元 and drops the 亿→万 factor |
| `ccsc-2024q3-revenue` | Treats 18,950 百万元 as 18,950 亿元 |
| `qhne-2024fy-ocf` | Drops the minus sign on operating cash flow |
| `bcyy-2024fy-revenue-yoy` | Reports 4.50% instead of 4.73% |
| `wtjj-2023fy-revenue` | Right number, evidence string that is not in the snippet |
| `blsp-2024fy-net-profit` | Refuses a small but disclosed profit |
| `lqwl-2025q1-ocf` | Invents a cash-flow number that was not disclosed |
| `lqwl-2025q1-unit-ambiguous` | Assumes the unitless 7.6 is 亿元 |

Regenerate the scoreboard from the repo root:

```bash
fin-qa-eval grade --pred examples/predictions.jsonl
fin-qa-eval failures --pred examples/predictions.jsonl
fin-qa-eval report --pred examples/predictions.jsonl --out examples/scoreboard.md
fin-qa-eval compare --pred-a examples/predictions.jsonl --pred-b examples/predictions.jsonl
```

`compare` reports score deltas and primary-error changes. The command above compares the fixture to itself, so the deltas are zero.

`fin-qa-eval failures` lists the rows that missed full credit, including gold versus predicted values. `fin-qa-eval stats` inventories gold-set coverage (companies, 口径, refusal boundaries) and does not grade. `fin-qa-eval list-items` lists each gold item and does not grade. `fin-qa-eval list-distractors` lists the 口径 trap figures in `distractors[]` and does not grade. `fin-qa-eval list-evidence` lists each gold item's evidence span and source binding and does not grade. `fin-qa-eval list-sources` inventories distinct gold source ids and whether items that share a source id share the same `source_text`, and does not grade or print `source_text`. `fin-qa-eval list-references` inventories each gold item's reference answer (value, display, unit, answerable, refusal reason, and whether `requires_calculation` is true) and does not grade or print the question, source text, evidence span, or distractors. `fin-qa-eval list-questions` inventories each gold item's question text and does not grade or print source text, evidence, distractors, or the reference answer. `fin-qa-eval list-conventions` inventories each gold item's 口径 (`scope`, `basis`, `profit_view`, `tax`) and does not grade or print the question, source text, evidence, distractors, or the reference answer. `fin-qa-eval list-units` inventories each gold item's asked unit and `reference.unit`, including whether they differ, and does not grade or print the question, source text, evidence, distractors, or the reference answer. `fin-qa-eval list-tags` inventories each gold item's tags and counts them by tag and by prefix, and does not grade or print the question, source text, evidence, distractors, notes, or the reference answer. `fin-qa-eval list-predictions` inventories prediction coverage, unknown ids, duplicates, and refusals, and does not grade.

`quickstart.sh` installs the package and runs validate, qc, grade, failures, and report.
