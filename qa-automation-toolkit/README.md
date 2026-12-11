# QA Automation Toolkit

Small Python toolkit for three quality-operations jobs I do by hand in real projects:

1. **Clean messy project reports** into a tidy, ready-to-share workbook.
2. **Validate results against final delivery data** before a project is signed off.
3. **Evaluate AI-generated answers** against known-correct facts, and group failures into error patterns that can be sent back to whoever owns the prompt.

Everything runs locally on synthetic data. No real client, employer or customer data is included.

## Why I built it

In my day job as a Quality Lead I used VBA macros to turn large, inconsistent project reports into clean data for line managers, signed projects off by checking result data against delivery data, and reviewed AI-assisted output for errors. This repository is a clean-room Python version of those ideas, written to be readable, tested and reusable.

## What it does

| Command | Input | Output |
|---|---|---|
| `sample` | none | synthetic messy report, delivery file, AI test cases and answers |
| `clean` | messy CSV report | `clean_report.csv` and `report_summary.xlsx` (summary, clean, rejected sheets) |
| `signoff` | report CSV + delivery CSV | APPROVED / BLOCKED verdict with every issue listed (exit code 0 or 1) |
| `eval` | test cases JSON + AI answers JSON | pass rate, error patterns, failing cases (optional LLM-as-judge) |

### Cleaning rules

- Headers are normalised (`" Task ID "` becomes `task_id`) and text is trimmed.
- Free-text statuses (`Done`, `COMPLETED`, `WIP`) are mapped to a fixed set.
- Mixed date formats are parsed safely. ISO dates are never day/month swapped.
- Nothing is silently dropped. Every rejected row lands in a `rejected` sheet with a reason: exact duplicate, missing required field, unrecognised status, QA score out of range, or superseded by a later row for the same task.

### Sign-off rules

Critical (blocks sign-off): task missing from delivery, unexpected task in delivery, quantity mismatch, task not completed. Warning (reported only): delivered after the due date.

### AI output evaluation

Deterministic checks always run: required facts must appear, forbidden claims must not, answers can't be empty or hedge-only. An optional LLM-as-judge adds a 1-5 helpfulness score but **never overrides the deterministic checks**, so a human still decides before any AI check becomes a hard gate.

## Quick start

```bash
git clone https://github.com/<sandeepchaudhary767-png>/qa-automation-toolkit.git
cd qa-automation-toolkit
pip install -r requirements.txt

export PYTHONPATH=src            # Windows PowerShell: $env:PYTHONPATH="src"
python -m qatoolkit sample --out data
python -m qatoolkit clean data/messy_report.csv --out output
python -m qatoolkit signoff data/messy_report.csv data/delivery.csv
python -m qatoolkit eval data/eval_cases.json data/ai_answers.json
```

### Example output

```text
$ python -m qatoolkit clean data/messy_report.csv
                           metric value
                         raw_rows    42
                       clean_rows    36
                    rejected_rows     6
rejected: superseded_by_later_row     2
          rejected: missing_owner     1
    rejected: unrecognised_status     1
  rejected: qa_score_out_of_range     1
    rejected: exact_duplicate_row     1
                status: completed    17
                     avg_qa_score 85.37

$ python -m qatoolkit signoff data/messy_report.csv data/delivery.csv
Sign-off result : BLOCKED - fix critical issues
Tasks checked   : 36
Critical issues : 4
Warnings        : 7
  [critical] T-003: missing_in_delivery - task exists in results but was not delivered
  [critical] T-999: unexpected_in_delivery - task delivered but not in results
  [critical] T-010: volume_mismatch - results=1159, delivery=1279
  [critical] T-015: not_completed - delivery status is 'in_progress'
  ...

$ python -m qatoolkit eval data/eval_cases.json data/ai_answers.json
Cases: 5 | passed: 2 | pass rate: 40% | avg score: 0.55
Error patterns (send these back to the prompt owner):
  - missing_fact: 5
  - forbidden_claim: 2
  - empty_answer: 1
```

### Optional: LLM-as-judge

```bash
pip install anthropic
export ANTHROPIC_API_KEY=...        # never commit this
python -m qatoolkit eval data/eval_cases.json data/ai_answers.json --judge
```

The model name is a flag (`--model`) so you can change it without touching code. The judge is tested with a stub client; the live API call itself is not exercised in the test suite.

## Project layout

```text
src/qatoolkit/
  cleaner.py      report cleaning, rejects with reasons, Excel export
  signoff.py      results vs delivery validation
  llm_eval.py     deterministic checks, error patterns, optional judge
  sample_data.py  synthetic data generator
  cli.py          command line interface
tests/            20 unit tests (python -m unittest discover -s tests)
data/             generated sample data
```

## Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

One test exists because the demo caught a real bug: parsing everything with `dayfirst=True` silently turned `2026-11-03` into 11 March, producing fake 90-day delays. Dates are now parsed per value.

## Roadmap

- Configurable column mapping and status map via a YAML file
- HTML sign-off report
- Inter-reviewer agreement metrics for human review of AI output
- Prompt-fix suggestions generated from the error patterns

## License

MIT
