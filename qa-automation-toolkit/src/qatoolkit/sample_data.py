"""Generate synthetic sample data. Nothing here comes from a real employer or client."""
from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

OWNERS = ["Asha", "Ravi", "Meera", "Karan", "Neha"]
PROJECTS = ["Project Alpha", "Project Beta", "Project Gamma"]
CATEGORIES = ["Marketing", "Software", "Legal", "E-learning"]
STATUS_VARIANTS = ["Done", "done ", "COMPLETED", "Complete", "WIP", "In Progress", "pending", "On Hold"]


def _fmt_date(d: date, rng: random.Random) -> str:
    style = rng.choice(["iso", "slash", "text"])
    if style == "iso":
        return d.isoformat()
    if style == "slash":
        return d.strftime("%d/%m/%Y")
    return d.strftime("%d %b %Y").lstrip("0")


def make_messy_report(n: int = 40, seed: int = 7) -> pd.DataFrame:
    rng = random.Random(seed)
    start = date(2026, 11, 1)
    rows = []
    for i in range(1, n + 1):
        due = start + timedelta(days=rng.randint(0, 20))
        delivered = due + timedelta(days=rng.choice([-1, 0, 0, 0, 1, 2]))
        rows.append({
            " Task ID ": f"t-{i:03d}",
            "Project": rng.choice(PROJECTS) + rng.choice(["", " "]),
            "Category": rng.choice(CATEGORIES),
            "Owner": rng.choice(OWNERS),
            "Volume": rng.randint(200, 5000),
            "Status": rng.choice(STATUS_VARIANTS),
            "Due Date": _fmt_date(due, rng),
            "Delivered Date": _fmt_date(delivered, rng),
            "QA Score": round(rng.uniform(70, 100), 1),
        })
    df = pd.DataFrame(rows)
    # Inject realistic mess.
    df.loc[3, "Owner"] = None                      # missing owner
    df.loc[8, "Status"] = "Reviewing??"            # unknown status
    df.loc[12, "QA Score"] = 140                   # impossible score
    df = pd.concat([df, df.iloc[[5]]], ignore_index=True)           # exact duplicate row
    updated = df.iloc[[10]].copy()
    updated["QA Score"] = 91.0
    df = pd.concat([df, updated], ignore_index=True)                # later row supersedes
    return df


def make_delivery(clean: pd.DataFrame, seed: int = 11) -> pd.DataFrame:
    """Build a delivery file from the clean report, then break a few rows."""
    rng = random.Random(seed)
    delivery = clean[["task_id", "volume", "delivered_date"]].copy()
    delivery["status"] = "completed"
    delivery = delivery.reset_index(drop=True)
    delivery = delivery.drop(index=[2]).reset_index(drop=True)                    # a task never delivered
    delivery.loc[5, "volume"] = int(delivery.loc[5, "volume"]) + 120              # quantity mismatch
    delivery.loc[9, "status"] = "in_progress"                                     # not finished
    extra = delivery.iloc[[0]].copy()
    extra["task_id"] = "T-999"                                                    # unexpected task
    delivery = pd.concat([delivery, extra], ignore_index=True)
    return delivery


EVAL_CASES = [
    {"id": "q1", "category": "billing", "question": "How long is the free trial?",
     "must_include": ["14 days"], "must_not_include": ["30 days"]},
    {"id": "q2", "category": "billing", "question": "Can I get a refund after 45 days?",
     "must_include": ["30 days", "refund"], "must_not_include": ["anytime"]},
    {"id": "q3", "category": "security", "question": "Does the product support SSO?",
     "must_include": ["SAML", "Enterprise"], "must_not_include": []},
    {"id": "q4", "category": "security", "question": "Where is customer data stored?",
     "must_include": ["EU", "India"], "must_not_include": ["US only"]},
    {"id": "q5", "category": "setup", "question": "How do I invite a teammate?",
     "must_include": ["Settings", "Invite"], "must_not_include": []},
]

# Fictional product "Acme Helpdesk". Answers deliberately contain mistakes.
EVAL_ANSWERS = {
    "q1": "Acme Helpdesk offers a 14 days free trial, no card required.",
    "q2": "Yes, you can get a refund anytime, no questions asked.",
    "q3": "Yes, SAML single sign-on is available on the Enterprise plan.",
    "q4": "Customer data is stored in the US only.",
    "q5": "",
}


def write_all(out_dir: str | Path) -> dict[str, Path]:
    """Write messy_report.csv, delivery.csv, eval_cases.json, ai_answers.json."""
    from .cleaner import clean_report

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "report": out / "messy_report.csv",
        "delivery": out / "delivery.csv",
        "cases": out / "eval_cases.json",
        "answers": out / "ai_answers.json",
    }
    messy = make_messy_report()
    messy.to_csv(paths["report"], index=False)
    delivery = make_delivery(clean_report(messy).clean)
    delivery.to_csv(paths["delivery"], index=False)
    paths["cases"].write_text(json.dumps(EVAL_CASES, indent=2), encoding="utf-8")
    paths["answers"].write_text(json.dumps(EVAL_ANSWERS, indent=2), encoding="utf-8")
    return paths
