from __future__ import annotations

import re
from dataclasses import dataclass

from app.parsing.cleaner import clean_log
from app.parsing.steps import split_into_steps
from app.schemas import ClassificationResult, CleanedLine, EvidenceLine, LogStep

CATEGORIES = (
    "config_or_secret",
    "lint",
    "dependency",
    "build",
    "test_failure",
    "unknown",
)


@dataclass(frozen=True)
class RuleSpec:
    category: str
    rule_name: str
    pattern: re.Pattern[str]
    confidence: float
    context_before: int = 0
    context_after: int = 0


RULES: tuple[RuleSpec, ...] = (
    # 1. Config or secret
    RuleSpec(
        category="config_or_secret",
        rule_name="env_var_missing_or_empty",
        pattern=re.compile(r"is missing or empty|\$\{[A-Z0-9_]+:\?", re.IGNORECASE),
        confidence=0.95,
        context_before=1,
    ),
    RuleSpec(
        category="config_or_secret",
        rule_name="missing_secret_or_env",
        pattern=re.compile(
            r"\b(?:missing|unset|not set|required)\b.*\b(?:secret|env|environment variable|api[_-]?key|token|credentials)\b",
            re.IGNORECASE,
        ),
        confidence=0.90,
    ),
    # 2. Lint or syntax error
    RuleSpec(
        category="lint",
        rule_name="python_syntax_or_indent_error",
        pattern=re.compile(r"\b(?:SyntaxError|IndentationError|TabError):\s*"),
        confidence=0.92,
        context_before=1,
        context_after=3,
    ),
    RuleSpec(
        category="lint",
        rule_name="linter_file_diagnostic",
        pattern=re.compile(
            r"^[^\s:]+\.py:\d+:\d+:\s+(?:SyntaxError|[A-Z]{1,4}\d{2,4})\b"
        ),
        confidence=0.95,
        context_after=3,
    ),
    RuleSpec(
        category="lint",
        rule_name="lint_error_summary",
        pattern=re.compile(r"^Found \d+ errors?\.$"),
        confidence=0.80,
    ),
    # 3. Missing or broken dependency
    RuleSpec(
        category="dependency",
        rule_name="python_module_or_import_error",
        pattern=re.compile(r"\b(?:ModuleNotFoundError|ImportError):\s*"),
        confidence=0.95,
        context_before=3,
    ),
    RuleSpec(
        category="dependency",
        rule_name="pip_invalid_or_missing_pkg",
        pattern=re.compile(
            r"(?:ERROR:\s+Invalid requirement:|No matching distribution found for|Could not find a version that satisfies the requirement|ERROR: Failed building wheel for)",
            re.IGNORECASE,
        ),
        confidence=0.95,
        context_after=2,
    ),
    # 4. Build / Docker / Action resolution failure
    RuleSpec(
        category="build",
        rule_name="action_resolution_failed",
        pattern=re.compile(
            r"Unable to resolve action\s+[^\s,]+,\s*repository not found", re.IGNORECASE
        ),
        confidence=0.98,
    ),
    RuleSpec(
        category="build",
        rule_name="docker_or_build_failure",
        pattern=re.compile(
            r"(?:failed to solve:|Dockerfile:\d+|ERROR \[[^\]]*\]|COPY failed:|returned a non-zero code)",
            re.IGNORECASE,
        ),
        confidence=0.90,
        context_before=2,
        context_after=2,
    ),
    # 5. Failing tests
    RuleSpec(
        category="test_failure",
        rule_name="pytest_failures_section_or_node",
        pattern=re.compile(r"(?:={2,}\s*FAILURES\s*={2,}|^FAILED\s+\S+::\S+)"),
        confidence=0.95,
        context_after=5,
    ),
    RuleSpec(
        category="test_failure",
        rule_name="assertion_error",
        pattern=re.compile(r"\bAssertionError\b"),
        confidence=0.85,
        context_before=2,
        context_after=2,
    ),
    RuleSpec(
        category="test_failure",
        rule_name="pytest_failed_count_summary",
        pattern=re.compile(r"=+.*\b\d+\s+failed\b.*=+"),
        confidence=0.90,
    ),
)

PRIORITY_ORDER: dict[str, int] = {cat: idx for idx, cat in enumerate(CATEGORIES)}


def _collect_window(
    step_lines: list[CleanedLine],
    step_name: str,
    center_idx: int,
    before: int,
    after: int,
) -> list[EvidenceLine]:
    start = max(0, center_idx - before)
    end = min(len(step_lines), center_idx + after + 1)
    return [
        EvidenceLine(
            line_number=step_lines[i].line_number,
            step_name=step_name,
            text=step_lines[i].text,
        )
        for i in range(start, end)
        if step_lines[i].text.strip()
    ]


def _dedupe_evidence(items: list[EvidenceLine]) -> list[EvidenceLine]:
    seen: set[tuple[int, str, str]] = set()
    unique: list[EvidenceLine] = []
    for item in items:
        key = (item.line_number, item.step_name, item.text)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def classify_steps(steps: list[LogStep]) -> ClassificationResult:
    """Classify parsed LogStep items into a single failure category with evidence."""
    candidate_steps = [s for s in steps if s.failed] or steps

    hits_by_category: dict[str, list[EvidenceLine]] = {cat: [] for cat in CATEGORIES}
    rules_by_category: dict[str, list[str]] = {cat: [] for cat in CATEGORIES}

    for step in candidate_steps:
        for idx, line in enumerate(step.lines):
            text = line.text.strip()
            if not text:
                continue
            for rule in RULES:
                if rule.pattern.search(text):
                    if rule.rule_name not in rules_by_category[rule.category]:
                        rules_by_category[rule.category].append(rule.rule_name)
                    window = _collect_window(
                        step.lines,
                        step.name,
                        idx,
                        rule.context_before,
                        rule.context_after,
                    )
                    hits_by_category[rule.category].extend(window)

    for category in CATEGORIES:
        if category == "unknown":
            continue
        if hits_by_category[category]:
            evidence = _dedupe_evidence(hits_by_category[category])
            matched = rules_by_category[category]
            confidence = min(0.99, 0.85 + 0.03 * len(matched))
            return ClassificationResult(
                category=category,
                confidence=round(confidence, 2),
                matched_rules=matched,
                evidence=evidence,
            )

    # Fallback: attach runner error lines or tail lines from failed steps
    fallback_evidence: list[EvidenceLine] = []
    for step in candidate_steps:
        non_empty = [
            ln
            for ln in step.lines
            if ln.text.strip() and not ln.text.startswith("##[endgroup]")
        ]
        for ln in non_empty[-6:]:
            fallback_evidence.append(
                EvidenceLine(
                    line_number=ln.line_number, step_name=step.name, text=ln.text
                )
            )

    return ClassificationResult(
        category="unknown",
        confidence=0.25,
        matched_rules=["fallback_tail_lines"],
        evidence=_dedupe_evidence(fallback_evidence),
    )


def classify_raw_log(raw_log: str) -> ClassificationResult:
    """Convenience helper: clean, split into steps, and classify a raw GitHub Actions log."""
    return classify_steps(split_into_steps(clean_log(raw_log)))
