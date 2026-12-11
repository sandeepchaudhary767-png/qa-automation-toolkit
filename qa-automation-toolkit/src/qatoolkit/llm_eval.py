"""Evaluate AI-generated answers against a test set of known-correct facts.

Two layers:
1. Deterministic checks (always on): required facts must appear, forbidden
   claims must not, answer must not be empty or hedge-only.
2. Optional LLM-as-judge: a second model grades fluency/helpfulness using a
   rubric. It never overrides the deterministic checks; human review stays in
   the loop before any AI check becomes a hard gate.

Failures are grouped by error pattern so fixes go back to the prompt owner as
one actionable pattern instead of many one-off tickets.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field

HEDGES = ("i'm not sure", "i am not sure", "i cannot", "i can't", "as an ai")


@dataclass
class TestCase:
    __test__ = False  # stop pytest trying to collect this as a test class

    id: str
    question: str
    must_include: list[str] = field(default_factory=list)
    must_not_include: list[str] = field(default_factory=list)
    category: str = "general"


@dataclass
class CaseResult:
    case_id: str
    category: str
    score: float
    passed: bool
    failures: list[str]
    judge_score: float | None = None
    judge_notes: str | None = None


def load_cases(raw: list[dict]) -> list[TestCase]:
    return [TestCase(**item) for item in raw]


def _contains(text: str, needle: str) -> bool:
    return re.search(re.escape(needle.lower()), text.lower()) is not None


def check_answer(case: TestCase, answer: str) -> CaseResult:
    """Deterministic checks. Score = share of checks passed."""
    failures: list[str] = []
    checks = 0

    checks += 1
    if not answer or not answer.strip():
        failures.append("empty_answer")
    elif any(h in answer.lower() for h in HEDGES) and len(answer.split()) < 15:
        failures.append("hedge_only_answer")

    for fact in case.must_include:
        checks += 1
        if not _contains(answer or "", fact):
            failures.append(f"missing_fact: {fact}")
    for bad in case.must_not_include:
        checks += 1
        if _contains(answer or "", bad):
            failures.append(f"forbidden_claim: {bad}")

    score = round((checks - len(failures)) / checks, 3)
    return CaseResult(case.id, case.category, score, not failures, failures)


JUDGE_RUBRIC = (
    "You are a strict QA reviewer. Grade the ANSWER to the QUESTION from 1 (poor) to 5 (excellent) "
    "for clarity and helpfulness. Do not reward confident tone; penalise unsupported claims. "
    'Reply with JSON only: {"score": <1-5>, "notes": "<one sentence>"}'
)


def parse_judge_reply(text: str) -> tuple[float | None, str | None]:
    """Pull the JSON verdict out of a model reply, tolerating code fences."""
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        return None, None
    try:
        data = json.loads(match.group(0))
        return float(data["score"]), str(data.get("notes", ""))
    except (ValueError, KeyError, TypeError):
        return None, None


def judge_with_llm(client, model: str, case: TestCase, answer: str) -> tuple[float | None, str | None]:
    """Grade one answer with an Anthropic client (`anthropic.Anthropic()`).

    `client` is injected so the function can be unit-tested with a stub.
    """
    reply = client.messages.create(
        model=model,
        max_tokens=200,
        system=JUDGE_RUBRIC,
        messages=[{"role": "user", "content": f"QUESTION: {case.question}\n\nANSWER: {answer}"}],
    )
    text = "".join(block.text for block in reply.content if getattr(block, "type", "") == "text")
    return parse_judge_reply(text)


def evaluate(cases: list[TestCase], answers: dict[str, str], judge=None) -> list[CaseResult]:
    """Run all cases. `judge` is an optional callable (case, answer) -> (score, notes)."""
    results = []
    for case in cases:
        answer = answers.get(case.id, "")
        result = check_answer(case, answer)
        if judge is not None and answer.strip():
            result.judge_score, result.judge_notes = judge(case, answer)
        results.append(result)
    return results


def error_patterns(results: list[CaseResult]) -> Counter:
    """Count failure types (e.g. missing_fact, forbidden_claim) across all cases."""
    return Counter(f.split(":")[0] for r in results for f in r.failures)


def summarize(results: list[CaseResult]) -> str:
    total = len(results)
    passed = sum(r.passed for r in results)
    avg = sum(r.score for r in results) / total if total else 0
    lines = [f"Cases: {total} | passed: {passed} | pass rate: {passed / total:.0%} | avg score: {avg:.2f}"]
    patterns = error_patterns(results)
    if patterns:
        lines.append("Error patterns (send these back to the prompt owner):")
        for name, n in patterns.most_common():
            lines.append(f"  - {name}: {n}")
    for r in results:
        if not r.passed:
            lines.append(f"  FAIL {r.case_id} [{r.category}] -> {'; '.join(r.failures)}")
    return "\n".join(lines)
