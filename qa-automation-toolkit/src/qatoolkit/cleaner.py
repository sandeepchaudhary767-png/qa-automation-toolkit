"""Clean messy project reports into a tidy, ready-to-share dataset.

Python re-implementation of a common reporting chore: take a raw export with
inconsistent headers, stray whitespace, mixed date formats, duplicate rows and
free-text statuses, and produce (1) a clean table, (2) a rejects table with a
reason for every dropped row, and (3) a short summary for line managers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

STATUS_MAP = {
    "done": "completed",
    "complete": "completed",
    "completed": "completed",
    "closed": "completed",
    "wip": "in_progress",
    "in progress": "in_progress",
    "inprogress": "in_progress",
    "pending": "pending",
    "on hold": "on_hold",
    "hold": "on_hold",
    "cancelled": "cancelled",
    "canceled": "cancelled",
}
REQUIRED_COLUMNS = ["task_id", "project", "owner", "status"]
DATE_COLUMNS = ["due_date", "delivered_date"]


@dataclass
class CleanResult:
    clean: pd.DataFrame
    rejected: pd.DataFrame
    summary: pd.DataFrame


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """'Task ID ' -> 'task_id', 'QA Score' -> 'qa_score'."""
    out = df.copy()
    out.columns = [
        re.sub(r"[^a-z0-9]+", "_", str(c).strip().lower()).strip("_") for c in out.columns
    ]
    return out


def _strip_text(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_object_dtype(out[col]) or pd.api.types.is_string_dtype(out[col]):
            out[col] = out[col].map(lambda v: v.strip() if isinstance(v, str) else v)
            out[col] = out[col].replace("", pd.NA)
    return out


_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def parse_dates(series: pd.Series, dayfirst: bool = True) -> pd.Series:
    """Parse mixed date formats safely.

    ISO strings (2026-11-03) are always year-month-day. Only the remaining
    ambiguous formats (03/11/2026) use `dayfirst`. Passing everything through a
    single dayfirst=True call would silently swap day and month on ISO dates.
    """
    def one(value):
        if not isinstance(value, str) or not value.strip():
            return pd.NaT
        text = value.strip()
        if _ISO_DATE.match(text):
            return pd.to_datetime(text, errors="coerce", format="ISO8601")
        return pd.to_datetime(text, errors="coerce", dayfirst=dayfirst)

    return pd.to_datetime(series.map(one), errors="coerce")


def _normalize_status(value):
    if not isinstance(value, str):
        return pd.NA
    return STATUS_MAP.get(re.sub(r"\s+", " ", value.strip().lower()), pd.NA)


def clean_report(df: pd.DataFrame, dayfirst: bool = True) -> CleanResult:
    """Return clean rows, rejected rows (with reasons) and a summary table."""
    raw_rows = len(df)
    df = _strip_text(normalize_columns(df))

    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Report is missing required columns: {missing_cols}")

    for col in DATE_COLUMNS:
        if col in df.columns:
            df[col] = parse_dates(df[col], dayfirst=dayfirst)
    for col in ("volume", "qa_score"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df["status_raw"] = df["status"]
    df["status"] = df["status"].map(_normalize_status)
    if "task_id" in df.columns:
        df["task_id"] = df["task_id"].map(lambda v: v.upper() if isinstance(v, str) else v)

    df["reject_reason"] = pd.NA

    def flag(mask, reason):
        mask = mask & df["reject_reason"].isna()
        df.loc[mask, "reject_reason"] = reason

    exact_dupes = df.drop(columns=["reject_reason"]).duplicated(keep="first")
    flag(exact_dupes, "exact_duplicate_row")

    for col in REQUIRED_COLUMNS:
        if col == "status":
            continue
        flag(df[col].isna(), f"missing_{col}")
    flag(df["status_raw"].notna() & df["status"].isna(), "unrecognised_status")
    flag(df["status_raw"].isna(), "missing_status")

    if "qa_score" in df.columns:
        flag(df["qa_score"].notna() & ~df["qa_score"].between(0, 100), "qa_score_out_of_range")

    # Later rows win when the same task appears twice with different content.
    live = df["reject_reason"].isna()
    stale_dupe = live & df.duplicated(subset="task_id", keep="last")
    flag(stale_dupe, "superseded_by_later_row")

    rejected = df[df["reject_reason"].notna()].drop(columns=["status"]).rename(
        columns={"status_raw": "status"}
    )
    clean = df[df["reject_reason"].isna()].drop(columns=["reject_reason", "status_raw"])
    clean = clean.sort_values("task_id").reset_index(drop=True)

    summary_rows = [
        ("raw_rows", raw_rows),
        ("clean_rows", len(clean)),
        ("rejected_rows", len(rejected)),
    ]
    if len(rejected):
        for reason, n in rejected["reject_reason"].value_counts().items():
            summary_rows.append((f"rejected: {reason}", int(n)))
    for status, n in clean["status"].value_counts().items():
        summary_rows.append((f"status: {status}", int(n)))
    if "qa_score" in clean.columns and clean["qa_score"].notna().any():
        summary_rows.append(("avg_qa_score", round(float(clean["qa_score"].mean()), 2)))
    summary = pd.DataFrame(summary_rows, columns=["metric", "value"], dtype=object)

    return CleanResult(clean=clean, rejected=rejected, summary=summary)


def write_excel(result: CleanResult, path: str) -> None:
    """Write summary / clean / rejected sheets to one workbook."""
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        result.summary.to_excel(xw, sheet_name="summary", index=False)
        result.clean.to_excel(xw, sheet_name="clean", index=False)
        result.rejected.to_excel(xw, sheet_name="rejected", index=False)
        for ws in xw.book.worksheets:
            ws.freeze_panes = "A2"
            for column_cells in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in column_cells)
                ws.column_dimensions[column_cells[0].column_letter].width = min(width + 2, 45)
