"""Command line interface: python -m qatoolkit <command> ..."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

from . import cleaner, llm_eval, sample_data, signoff

DEFAULT_MODEL = "claude-sonnet-5-5"


def cmd_sample(args) -> int:
    paths = sample_data.write_all(args.out)
    for name, path in paths.items():
        print(f"wrote {name:<9} -> {path}")
    return 0


def cmd_clean(args) -> int:
    result = cleaner.clean_report(pd.read_csv(args.report, dtype=str))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    result.clean.to_csv(out / "clean_report.csv", index=False)
    cleaner.write_excel(result, str(out / "report_summary.xlsx"))
    print(result.summary.to_string(index=False))
    print(f"\nwrote {out / 'clean_report.csv'} and {out / 'report_summary.xlsx'}")
    return 0


def cmd_signoff(args) -> int:
    results = cleaner.clean_report(pd.read_csv(args.report, dtype=str)).clean
    delivery = pd.read_csv(args.delivery, dtype=str)
    delivery["volume"] = pd.to_numeric(delivery["volume"], errors="coerce")
    delivery["delivered_date"] = pd.to_datetime(delivery["delivered_date"], errors="coerce")
    report = signoff.validate_signoff(results, delivery, volume_tolerance=args.tolerance)
    print(report.to_text())
    return 0 if report.passed else 1


def cmd_eval(args) -> int:
    cases = llm_eval.load_cases(json.loads(Path(args.cases).read_text(encoding="utf-8")))
    answers = json.loads(Path(args.answers).read_text(encoding="utf-8"))
    judge = None
    if args.judge:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("--judge needs ANTHROPIC_API_KEY in the environment", file=sys.stderr)
            return 2
        import anthropic  # optional dependency

        client = anthropic.Anthropic()
        judge = lambda case, answer: llm_eval.judge_with_llm(client, args.model, case, answer)  # noqa: E731
    results = llm_eval.evaluate(cases, answers, judge=judge)
    print(llm_eval.summarize(results))
    return 0 if all(r.passed for r in results) else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="qatoolkit", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("sample", help="generate synthetic sample data")
    s.add_argument("--out", default="data")
    s.set_defaults(func=cmd_sample)

    c = sub.add_parser("clean", help="clean a messy report CSV")
    c.add_argument("report")
    c.add_argument("--out", default="output")
    c.set_defaults(func=cmd_clean)

    g = sub.add_parser("signoff", help="validate results against delivery data")
    g.add_argument("report")
    g.add_argument("delivery")
    g.add_argument("--tolerance", type=float, default=0)
    g.set_defaults(func=cmd_signoff)

    e = sub.add_parser("eval", help="evaluate AI answers against known-correct facts")
    e.add_argument("cases")
    e.add_argument("answers")
    e.add_argument("--judge", action="store_true", help="add LLM-as-judge scoring (needs API key)")
    e.add_argument("--model", default=DEFAULT_MODEL)
    e.set_defaults(func=cmd_eval)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
