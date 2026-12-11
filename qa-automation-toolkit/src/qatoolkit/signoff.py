"""Validate project result data against final delivery data before sign-off.

A project can only be signed off when every task in the results is present in
the delivery, quantities match, and everything is marked completed. Late
deliveries are reported as warnings, not blockers.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

CRITICAL = "critical"
WARNING = "warning"


@dataclass
class SignoffReport:
    passed: bool
    issues: pd.DataFrame
    checked_tasks: int

    @property
    def critical_count(self) -> int:
        return int((self.issues["severity"] == CRITICAL).sum()) if len(self.issues) else 0

    @property
    def warning_count(self) -> int:
        return int((self.issues["severity"] == WARNING).sum()) if len(self.issues) else 0

    def to_text(self) -> str:
        verdict = "APPROVED FOR SIGN-OFF" if self.passed else "BLOCKED - fix critical issues"
        lines = [
            f"Sign-off result : {verdict}",
            f"Tasks checked   : {self.checked_tasks}",
            f"Critical issues : {self.critical_count}",
            f"Warnings        : {self.warning_count}",
        ]
        for _, row in self.issues.iterrows():
            lines.append(f"  [{row['severity']:<8}] {row['task_id']}: {row['issue']} - {row['detail']}")
        return "\n".join(lines)


def _issue(task_id, issue, detail, severity):
    return {"task_id": task_id, "issue": issue, "detail": detail, "severity": severity}


def validate_signoff(results: pd.DataFrame, delivery: pd.DataFrame, volume_tolerance: float = 0) -> SignoffReport:
    """Compare cleaned result data with the final delivery file."""
    for name, frame, needed in (
        ("results", results, ["task_id", "volume", "due_date"]),
        ("delivery", delivery, ["task_id", "volume", "status", "delivered_date"]),
    ):
        missing = [c for c in needed if c not in frame.columns]
        if missing:
            raise ValueError(f"{name} data is missing columns: {missing}")

    res = results.set_index("task_id")
    dlv = delivery.drop_duplicates("task_id", keep="last").set_index("task_id")
    issues: list[dict] = []

    for task_id in sorted(set(res.index) - set(dlv.index)):
        issues.append(_issue(task_id, "missing_in_delivery", "task exists in results but was not delivered", CRITICAL))
    for task_id in sorted(set(dlv.index) - set(res.index)):
        issues.append(_issue(task_id, "unexpected_in_delivery", "task delivered but not in results", CRITICAL))

    for task_id in sorted(set(res.index) & set(dlv.index)):
        r, d = res.loc[task_id], dlv.loc[task_id]
        if pd.notna(r["volume"]) and pd.notna(d["volume"]) and abs(r["volume"] - d["volume"]) > volume_tolerance:
            issues.append(_issue(task_id, "volume_mismatch", f"results={r['volume']:g}, delivery={d['volume']:g}", CRITICAL))
        if str(d["status"]).strip().lower() != "completed":
            issues.append(_issue(task_id, "not_completed", f"delivery status is '{d['status']}'", CRITICAL))
        if pd.notna(r["due_date"]) and pd.notna(d["delivered_date"]) and d["delivered_date"] > r["due_date"]:
            days = (d["delivered_date"] - r["due_date"]).days
            issues.append(_issue(task_id, "late_delivery", f"{days} day(s) after due date", WARNING))

    issues_df = pd.DataFrame(issues, columns=["task_id", "issue", "detail", "severity"])
    passed = not (issues_df["severity"] == CRITICAL).any() if len(issues_df) else True
    return SignoffReport(passed=passed, issues=issues_df, checked_tasks=len(res))
