"""
Tests for Pydantic models.

These tests verify:
- Model validation works correctly
- Computed fields calculate properly
- Validators enforce business rules

Author: Dibyadyuti Kar
"""

import pytest
from pydantic import ValidationError

from src.schemas import (
    AgentReport,
    AgentType,
    CodeFile,
    CodeIssue,
    IssueCategory,
    IssueSeverity,
    ReviewResult,
    ReviewStatus,
)


class TestCodeFile:
    """Tests for CodeFile model."""

    def test_create_valid_code_file(self):
        """Test creating a valid CodeFile."""
        file = CodeFile(
            path="src/main.py",
            content="print('hello')",
            language="python",
        )

        assert file.path == "src/main.py"
        assert file.language == "python"
        assert file.line_count == 1
        assert file.char_count == 14  # print('hello') = 14 chars

    def test_computed_line_count(self):
        """Test line_count computed field."""
        content = "line 1\nline 2\nline 3"
        file = CodeFile(path="test.py", content=content)

        assert file.line_count == 3

    def test_is_test_file_detection(self):
        """Test is_test_file computed field."""
        test_file = CodeFile(path="tests/test_main.py", content="")
        regular_file = CodeFile(path="src/main.py", content="")

        assert test_file.is_test_file is True
        assert regular_file.is_test_file is False

    def test_default_language(self):
        """Test default language is Python."""
        file = CodeFile(path="unknown.xyz", content="code")
        assert file.language == "python"


class TestCodeIssue:
    """Tests for CodeIssue model."""

    def test_create_valid_issue(self, sample_issue: CodeIssue):
        """Test creating a valid issue."""
        assert sample_issue.category == IssueCategory.SECURITY
        assert sample_issue.severity == IssueSeverity.HIGH
        assert sample_issue.confidence == 0.95

    def test_priority_score_calculation(self):
        """Test priority_score computed field."""
        critical_issue = CodeIssue(
            category=IssueCategory.SECURITY,
            severity=IssueSeverity.CRITICAL,
            message="Critical security issue",
            file_path="test.py",
            confidence=1.0,
        )

        low_issue = CodeIssue(
            category=IssueCategory.STYLE,
            severity=IssueSeverity.LOW,
            message="Minor style issue",
            file_path="test.py",
            confidence=0.5,
        )

        # Critical with 100% confidence = 100
        assert critical_issue.priority_score == 100

        # Low with 50% confidence = 25 * 0.5 = 12
        assert low_issue.priority_score == 12

    def test_message_minimum_length(self):
        """Test message must be at least 10 characters."""
        with pytest.raises(ValidationError):
            CodeIssue(
                category=IssueCategory.BUG,
                severity=IssueSeverity.LOW,
                message="Short",  # Too short
                file_path="test.py",
            )

    def test_confidence_bounds(self):
        """Test confidence must be between 0 and 1."""
        with pytest.raises(ValidationError):
            CodeIssue(
                category=IssueCategory.BUG,
                severity=IssueSeverity.LOW,
                message="Valid message here",
                file_path="test.py",
                confidence=1.5,  # Too high
            )


class TestAgentReport:
    """Tests for AgentReport model."""

    def test_create_completed_report(self):
        """Test creating a completed report."""
        report = AgentReport(
            agent_type=AgentType.ANALYZER,
            status=ReviewStatus.COMPLETED,
            summary="Analysis complete",
        )

        assert report.status == ReviewStatus.COMPLETED
        assert report.issue_count == 0

    def test_failed_report_requires_explanation(self):
        """Test that failed reports must have issues or error details."""
        with pytest.raises(ValidationError):
            AgentReport(
                agent_type=AgentType.SECURITY,
                status=ReviewStatus.FAILED,
                # Missing issues_found and error_details
            )

    def test_critical_count(self, multiple_issues: list[CodeIssue]):
        """Test critical_count computed field."""
        report = AgentReport(
            agent_type=AgentType.SECURITY,
            status=ReviewStatus.COMPLETED,
            issues_found=multiple_issues,
        )

        # One critical issue in the list
        assert report.critical_count == 1


class TestReviewResult:
    """Tests for ReviewResult model."""

    def test_health_score_perfect(self):
        """Test health score is 100 with no issues."""
        result = ReviewResult(
            review_id="test-123",
            status=ReviewStatus.COMPLETED,
            files_reviewed=5,
        )

        assert result.health_score == 100.0

    def test_health_score_with_issues(self, multiple_issues: list[CodeIssue]):
        """Test health score decreases with issues."""
        result = ReviewResult(
            review_id="test-123",
            status=ReviewStatus.COMPLETED,
            files_reviewed=5,
            all_issues=multiple_issues,
        )

        # Should be less than 100
        assert result.health_score < 100.0

    def test_issues_by_severity(self, multiple_issues: list[CodeIssue]):
        """Test issues_by_severity computed field."""
        result = ReviewResult(
            review_id="test-123",
            status=ReviewStatus.COMPLETED,
            files_reviewed=1,
            all_issues=multiple_issues,
        )

        severity_counts = result.issues_by_severity

        assert severity_counts.get("critical", 0) == 1
        assert severity_counts.get("medium", 0) == 1
        assert severity_counts.get("low", 0) == 1
