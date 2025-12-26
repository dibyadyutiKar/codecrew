"""
Reporter Agent - Generates final review reports.

This agent differs from others - it doesn't analyze code directly.
Instead, it consolidates findings from all other agents into
a comprehensive, readable report.

Output formats:
- Markdown (for GitHub PRs, documentation)
- JSON (for programmatic processing)
- Console (for CLI output)

Author: Dibyadyuti Kar
"""

import logging
from datetime import datetime
from typing import Any

from ..core.protocol import AgentConfig, BaseAgent
from ..schemas import (
    AgentReport,
    AgentType,
    CodeFile,
    CodeIssue,
    IssueSeverity,
    ReviewResult,
    ReviewStatus,
)

logger = logging.getLogger(__name__)


class ReporterAgent(BaseAgent):
    """Agent for generating consolidated review reports.

    Unlike other agents, the Reporter:
    - Doesn't call an LLM for analysis
    - Takes other agents' reports as input
    - Formats and consolidates findings
    - Produces human-readable output

    This agent shows that not all agents need LLM calls!

    Example:
        >>> reporter = ReporterAgent.create_default()
        >>> result = reporter.generate_report(
        ...     review_id="review-123",
        ...     files=files,
        ...     agent_reports=reports,
        ... )
    """

    def __init__(self, config: AgentConfig):
        """Initialize reporter agent."""
        super().__init__(config)
        self.output_format = config.model_extra.get("output_format", "markdown")

    def _get_system_prompt(self) -> str:
        """Not used - reporter doesn't use LLM."""
        return ""

    async def _process_file(self, file: CodeFile) -> list[dict[str, Any]]:
        """Not used - reporter consolidates other agents' work."""
        return []

    def generate_report(
        self,
        review_id: str,
        files: list[CodeFile],
        agent_reports: list[AgentReport],
    ) -> ReviewResult:
        """Generate consolidated review report.

        This is the main method for the reporter.
        It combines all agent findings into a single result.

        Args:
            review_id: Unique review identifier
            files: Files that were reviewed
            agent_reports: Reports from all agents

        Returns:
            Consolidated ReviewResult
        """
        logger.info(f"Generating report for review {review_id}")

        # Collect all issues from all agents
        all_issues: list[CodeIssue] = []
        for report in agent_reports:
            all_issues.extend(report.issues_found)

        # Sort issues by priority (critical first)
        all_issues.sort(key=lambda i: i.priority_score, reverse=True)

        # Generate summary
        summary = self._generate_summary(files, all_issues, agent_reports)

        # Create the final result
        result = ReviewResult(
            review_id=review_id,
            status=ReviewStatus.COMPLETED,
            files_reviewed=len(files),
            agent_reports=agent_reports,
            all_issues=all_issues,
            overall_summary=summary,
            completed_at=datetime.now(),
        )

        logger.info(
            f"Report generated: {result.total_issues} issues, "
            f"health score: {result.health_score:.1f}"
        )

        return result

    def _generate_summary(
        self,
        files: list[CodeFile],
        issues: list[CodeIssue],
        reports: list[AgentReport],
    ) -> str:
        """Generate a human-readable summary.

        Args:
            files: Reviewed files
            issues: All issues found
            reports: Agent reports

        Returns:
            Summary string
        """
        total_lines = sum(f.line_count for f in files)

        # Count by severity
        severity_counts = {s: 0 for s in IssueSeverity}
        for issue in issues:
            severity_counts[issue.severity] += 1

        # Build summary
        parts = [
            f"Reviewed {len(files)} files ({total_lines:,} lines)",
            f"Found {len(issues)} issues:",
        ]

        for severity in [IssueSeverity.CRITICAL, IssueSeverity.HIGH,
                         IssueSeverity.MEDIUM, IssueSeverity.LOW, IssueSeverity.INFO]:
            count = severity_counts[severity]
            if count > 0:
                parts.append(f"  - {severity.value.upper()}: {count}")

        # Add agent breakdown
        parts.append("\nAgent Analysis:")
        for report in reports:
            parts.append(
                f"  - {report.agent_type.value}: {report.issue_count} issues "
                f"({report.execution_time_seconds:.1f}s)"
            )

        return "\n".join(parts)

    def format_markdown(self, result: ReviewResult) -> str:
        """Format result as Markdown.

        Perfect for GitHub PRs, documentation, etc.

        Args:
            result: Review result to format

        Returns:
            Markdown string
        """
        lines = [
            f"# Code Review Report",
            f"",
            f"**Review ID:** `{result.review_id}`",
            f"**Date:** {result.started_at.strftime('%Y-%m-%d %H:%M')}",
            f"**Files Reviewed:** {result.files_reviewed}",
            f"**Health Score:** {result.health_score:.1f}/100",
            f"",
            f"## Summary",
            f"",
            result.overall_summary,
            f"",
        ]

        # Group issues by severity
        if result.all_issues:
            lines.extend([
                f"## Issues Found",
                f"",
            ])

            for severity in [IssueSeverity.CRITICAL, IssueSeverity.HIGH,
                             IssueSeverity.MEDIUM, IssueSeverity.LOW]:
                severity_issues = [
                    i for i in result.all_issues
                    if i.severity == severity
                ]

                if severity_issues:
                    emoji = {
                        IssueSeverity.CRITICAL: "🔴",
                        IssueSeverity.HIGH: "🟠",
                        IssueSeverity.MEDIUM: "🟡",
                        IssueSeverity.LOW: "🟢",
                    }.get(severity, "⚪")

                    lines.append(f"### {emoji} {severity.value.upper()} ({len(severity_issues)})")
                    lines.append("")

                    for issue in severity_issues:
                        location = f"Line {issue.line_number}" if issue.line_number else "General"
                        lines.append(f"- **{issue.file_path}** ({location})")
                        lines.append(f"  - {issue.message}")
                        if issue.suggestion:
                            lines.append(f"  - 💡 *{issue.suggestion}*")
                        lines.append("")

        else:
            lines.extend([
                f"## ✅ No Issues Found",
                f"",
                f"Great job! The code passed all checks.",
                f"",
            ])

        # Agent details
        lines.extend([
            f"## Agent Details",
            f"",
            f"| Agent | Issues | Time |",
            f"|-------|--------|------|",
        ])

        for report in result.agent_reports:
            lines.append(
                f"| {report.agent_type.value} | {report.issue_count} | "
                f"{report.execution_time_seconds:.1f}s |"
            )

        lines.append("")
        lines.append("---")
        lines.append("*Generated by CodeCrew*")

        return "\n".join(lines)

    def format_json(self, result: ReviewResult) -> dict[str, Any]:
        """Format result as JSON-serializable dict.

        Args:
            result: Review result

        Returns:
            Dictionary ready for JSON serialization
        """
        return result.model_dump(mode="json")

    @classmethod
    def create_default(cls, name: str | None = None) -> "ReporterAgent":
        """Create reporter with default config."""
        config = AgentConfig(
            name=name or "reporter",
            agent_type=AgentType.REPORTER,
            enabled=True,
            model="none",  # Reporter doesn't use LLM
            temperature=0.0,
            timeout_seconds=30,  # Fast, no LLM calls
            max_retries=1,
            output_format="markdown",  # Extra config
        )
        return cls(config)
