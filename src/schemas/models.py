"""
Core Pydantic Models for CodeCrew.

This module demonstrates modern Pydantic v2 patterns:
- StrEnum for type-safe enumerations
- computed_field for derived properties
- model_validator for cross-field validation
- Field with constraints and descriptions
- ConfigDict for model behavior configuration

Reference: https://docs.pydantic.dev/latest/

Author: Dibyadyuti Kar
"""

from datetime import datetime
from enum import StrEnum
from functools import cached_property
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)


# =============================================================================
# ENUMS - Using StrEnum (Python 3.11+)
# =============================================================================
# StrEnum gives us string serialization by default, which is cleaner than
# regular Enum for JSON/API responses.

class ReviewStatus(StrEnum):
    """Status of a code review.

    State machine:
        PENDING -> IN_PROGRESS -> COMPLETED
                              -> FAILED
                              -> CANCELLED
    """
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class IssueSeverity(StrEnum):
    """Severity level for code issues.

    Used for prioritizing fixes:
        CRITICAL: Security vulnerabilities, crashes - fix immediately
        HIGH: Major bugs, performance issues - fix before release
        MEDIUM: Code smells, minor bugs - fix when possible
        LOW: Style issues, suggestions - nice to have
        INFO: Informational notes - no action required
    """
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class IssueCategory(StrEnum):
    """Category of code issue.

    Maps to our specialized agents:
        SECURITY -> Security Agent
        PERFORMANCE, COMPLEXITY -> Analyzer Agent
        STYLE, BEST_PRACTICE -> Reviewer Agent
    """
    SECURITY = "security"
    PERFORMANCE = "performance"
    COMPLEXITY = "complexity"
    STYLE = "style"
    BEST_PRACTICE = "best_practice"
    BUG = "bug"
    DOCUMENTATION = "documentation"


class AgentType(StrEnum):
    """Types of agents in our system."""
    ANALYZER = "analyzer"
    SECURITY = "security"
    REVIEWER = "reviewer"
    REPORTER = "reporter"
    ORCHESTRATOR = "orchestrator"


# =============================================================================
# BASE MODELS - Reusable configurations
# =============================================================================

class BaseSchema(BaseModel):
    """Base model with common configuration.

    ConfigDict options explained:
        - strict=True: Enforce type coercion rules
        - frozen=False: Allow mutation after creation
        - validate_assignment=True: Re-validate on attribute change
        - extra="forbid": Raise error on unknown fields
        - from_attributes=True: Allow ORM model conversion
    """
    model_config = ConfigDict(
        strict=True,
        frozen=False,
        validate_assignment=True,
        extra="forbid",
        from_attributes=True,
    )


# =============================================================================
# DOMAIN MODELS
# =============================================================================

class CodeFile(BaseSchema):
    """Represents a code file to be reviewed.

    Example:
        >>> file = CodeFile(
        ...     path="src/main.py",
        ...     content="def hello(): pass",
        ...     language="python"
        ... )
        >>> file.line_count
        1
    """
    path: str = Field(
        ...,  # Required field
        description="Relative path to the file",
        examples=["src/main.py", "tests/test_main.py"],
    )
    content: str = Field(
        ...,
        description="Full content of the file",
    )
    language: str = Field(
        default="python",
        description="Programming language",
    )

    # -------------------------------------------------------------------------
    # computed_field: Derived property that's included in serialization
    # This is a Pydantic v2 feature - in v1 you'd use @property + schema tricks
    # -------------------------------------------------------------------------
    @computed_field
    @cached_property  # Cache the result for performance
    def line_count(self) -> int:
        """Number of lines in the file."""
        return len(self.content.splitlines())

    @computed_field
    @cached_property
    def char_count(self) -> int:
        """Number of characters in the file."""
        return len(self.content)

    @computed_field
    @property
    def is_test_file(self) -> bool:
        """Check if this is a test file."""
        return "test" in self.path.lower()


class CodeIssue(BaseSchema):
    """Represents an issue found during code review.

    Example:
        >>> issue = CodeIssue(
        ...     category=IssueCategory.SECURITY,
        ...     severity=IssueSeverity.CRITICAL,
        ...     message="SQL injection vulnerability detected",
        ...     line_number=42,
        ...     file_path="src/db.py",
        ...     suggestion="Use parameterized queries"
        ... )
    """
    category: IssueCategory
    severity: IssueSeverity
    message: str = Field(
        ...,
        min_length=10,  # Ensure meaningful messages
        max_length=500,
        description="Description of the issue",
    )
    line_number: int | None = Field(
        default=None,
        ge=1,  # Line numbers start at 1
        description="Line number where issue was found",
    )
    file_path: str = Field(
        ...,
        description="Path to the file with the issue",
    )
    code_snippet: str | None = Field(
        default=None,
        description="Relevant code snippet",
    )
    suggestion: str | None = Field(
        default=None,
        description="Suggested fix for the issue",
    )
    agent_source: AgentType = Field(
        default=AgentType.ANALYZER,
        description="Which agent found this issue",
    )
    confidence: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="Confidence score (0-1)",
    )

    # -------------------------------------------------------------------------
    # field_validator: Validate individual fields
    # mode="before" runs before Pydantic's internal validation
    # -------------------------------------------------------------------------
    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, v: str) -> str:
        """Strip whitespace from message."""
        if isinstance(v, str):
            return v.strip()
        return v

    # -------------------------------------------------------------------------
    # computed_field with logic
    # -------------------------------------------------------------------------
    @computed_field
    @property
    def priority_score(self) -> int:
        """Calculate priority score for sorting issues.

        Higher score = higher priority.
        Combines severity and confidence.
        """
        severity_weights = {
            IssueSeverity.CRITICAL: 100,
            IssueSeverity.HIGH: 75,
            IssueSeverity.MEDIUM: 50,
            IssueSeverity.LOW: 25,
            IssueSeverity.INFO: 10,
        }
        base_score = severity_weights.get(self.severity, 0)
        return int(base_score * self.confidence)


class ReviewRequest(BaseSchema):
    """Request to review code files.

    Example:
        >>> request = ReviewRequest(
        ...     files=[CodeFile(path="main.py", content="...")],
        ...     review_types=["security", "style"]
        ... )
    """
    files: list[CodeFile] = Field(
        ...,
        min_length=1,  # At least one file required
        description="Files to review",
    )
    review_types: list[str] = Field(
        default_factory=lambda: ["all"],
        description="Types of review to perform",
    )
    context: str | None = Field(
        default=None,
        description="Additional context for the review",
    )
    requested_at: datetime = Field(
        default_factory=datetime.now,
        description="When the review was requested",
    )

    @computed_field
    @property
    def total_lines(self) -> int:
        """Total lines across all files."""
        return sum(f.line_count for f in self.files)


class AgentReport(BaseSchema):
    """Report from an agent after processing.

    This is what each agent returns after completing its task.
    The orchestrator collects these from all agents.
    """
    agent_type: AgentType
    status: ReviewStatus
    issues_found: list[CodeIssue] = Field(default_factory=list)
    summary: str = Field(
        default="",
        description="Brief summary of findings",
    )
    execution_time_seconds: float = Field(
        default=0.0,
        ge=0.0,
        description="How long the agent took",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional agent-specific data",
    )
    created_at: datetime = Field(default_factory=datetime.now)

    # -------------------------------------------------------------------------
    # model_validator: Validate across multiple fields
    # mode="after" runs after all fields are set
    # -------------------------------------------------------------------------
    @model_validator(mode="after")
    def validate_report_consistency(self) -> "AgentReport":
        """Ensure report is internally consistent.

        - COMPLETED status should have a summary
        - FAILED status should explain what went wrong
        """
        if self.status == ReviewStatus.COMPLETED and not self.summary:
            self.summary = f"Review completed. Found {len(self.issues_found)} issues."

        if self.status == ReviewStatus.FAILED and not self.summary:
            raise ValueError("Failed reports must include a summary explaining the failure")

        return self

    @computed_field
    @property
    def issue_count(self) -> int:
        """Number of issues found."""
        return len(self.issues_found)

    @computed_field
    @property
    def critical_count(self) -> int:
        """Number of critical issues."""
        return len([i for i in self.issues_found if i.severity == IssueSeverity.CRITICAL])


class ReviewResult(BaseSchema):
    """Final consolidated review result.

    Combines reports from all agents into a single result.
    This is what the user ultimately receives.
    """
    review_id: str = Field(
        ...,
        description="Unique identifier for this review",
    )
    status: ReviewStatus
    files_reviewed: int = Field(ge=0)
    agent_reports: list[AgentReport] = Field(default_factory=list)
    all_issues: list[CodeIssue] = Field(default_factory=list)
    overall_summary: str = Field(default="")
    started_at: datetime = Field(default_factory=datetime.now)
    completed_at: datetime | None = None

    @computed_field
    @property
    def total_issues(self) -> int:
        """Total issues from all agents."""
        return len(self.all_issues)

    @computed_field
    @property
    def issues_by_severity(self) -> dict[str, int]:
        """Count of issues grouped by severity."""
        counts: dict[str, int] = {}
        for issue in self.all_issues:
            severity = issue.severity.value
            counts[severity] = counts.get(severity, 0) + 1
        return counts

    @computed_field
    @property
    def duration_seconds(self) -> float | None:
        """Total review duration in seconds."""
        if self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None

    @computed_field
    @property
    def health_score(self) -> float:
        """Overall code health score (0-100).

        Simple scoring:
            - Start at 100
            - Deduct based on issue severity
        """
        if not self.all_issues:
            return 100.0

        deductions = {
            IssueSeverity.CRITICAL: 25,
            IssueSeverity.HIGH: 15,
            IssueSeverity.MEDIUM: 5,
            IssueSeverity.LOW: 2,
            IssueSeverity.INFO: 0,
        }

        total_deduction = sum(
            deductions.get(issue.severity, 0)
            for issue in self.all_issues
        )

        return max(0.0, 100.0 - total_deduction)
