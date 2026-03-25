"""Pytest tests for LLM-based report validation."""

import pytest
from app.llm_client import LLMClient
from app.validator import ReportRuleCase, validate_rule


def test_validate_rule(report_rule_case: ReportRuleCase, llm_client: LLMClient, prompt_template: str) -> None:
    """Validate one report against one rule using an LLM judge."""
    report_content = report_rule_case.report_path.read_text(encoding="utf-8")
    result = validate_rule(
        report_content=report_content,
        rule=report_rule_case.rule,
        prompt_template=prompt_template,
        client=llm_client,
    )
    if result.severity == "warning" and not result.passed:
        pytest.xfail(f"[{result.rule_id}] warning rule failed for {report_rule_case.report_path}: {result.explanation}")

    assert result.passed, (
        f"[{result.rule_id}] validation failed for {report_rule_case.report_path}. "
        f"Criteria: {report_rule_case.rule.criteria}. "
        f"Explanation: {result.explanation}"
    )
