"""
Shared State Definitions for Multi-Agent Orchestration.

This module defines the state that flows between agents in LangGraph.

Key Concepts:
1. TypedDict: Defines the shape of state (what keys exist, what types)
2. Annotated: Adds reducer functions for merging state updates
3. Reducers: Define HOW to combine state when multiple agents update it

LangGraph State Flow:
    Agent A updates state -> Reducer merges -> Agent B gets merged state

Reference: https://langchain-ai.github.io/langgraph/concepts/low_level/

Author: Dibyadyuti Kar
"""

from datetime import datetime
from typing import Annotated, Any, TypedDict

from langchain_core.messages import BaseMessage

from ..schemas import AgentReport, CodeFile, CodeIssue, ReviewStatus


# =============================================================================
# REDUCER FUNCTIONS
# =============================================================================
# Reducers define how to merge state updates when multiple agents
# modify the same field. Without reducers, later updates overwrite earlier ones.

def merge_messages(existing: list[BaseMessage], new: list[BaseMessage]) -> list[BaseMessage]:
    """Reducer: Append new messages to existing ones.

    This preserves conversation history as agents communicate.

    Args:
        existing: Current messages in state
        new: New messages to add

    Returns:
        Combined message list
    """
    return existing + new


def merge_issues(existing: list[CodeIssue], new: list[CodeIssue]) -> list[CodeIssue]:
    """Reducer: Combine issues from multiple agents.

    Deduplicates based on file_path + line_number + message.

    Args:
        existing: Current issues in state
        new: New issues to add

    Returns:
        Combined, deduplicated issue list
    """
    # Create a set of existing issue signatures
    existing_signatures = {
        (i.file_path, i.line_number, i.message[:50])
        for i in existing
    }

    # Add only new unique issues
    result = list(existing)
    for issue in new:
        signature = (issue.file_path, issue.line_number, issue.message[:50])
        if signature not in existing_signatures:
            result.append(issue)
            existing_signatures.add(signature)

    return result


def merge_reports(existing: list[AgentReport], new: list[AgentReport]) -> list[AgentReport]:
    """Reducer: Append agent reports.

    Each agent produces one report, so we just append.
    """
    return existing + new


def merge_metadata(existing: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Reducer: Deep merge metadata dictionaries.

    Later values override earlier ones for the same key.
    """
    result = existing.copy()
    result.update(new)
    return result


# =============================================================================
# STATE DEFINITIONS
# =============================================================================

class AgentState(TypedDict):
    """State passed between individual agent nodes.

    This is the low-level state each agent works with.
    Fields use Annotated to specify reducer functions.
    """
    # Messages for agent communication (uses merge_messages reducer)
    messages: Annotated[list[BaseMessage], merge_messages]

    # Current file being processed
    current_file: CodeFile | None

    # Issues found (uses merge_issues reducer)
    issues: Annotated[list[CodeIssue], merge_issues]

    # Metadata (uses merge_metadata reducer)
    metadata: Annotated[dict[str, Any], merge_metadata]


class ReviewState(TypedDict):
    """Top-level state for the review workflow.

    This contains all information needed for a complete code review:
    - Input files to review
    - Accumulated reports from agents
    - Final consolidated results

    LangGraph passes this between nodes (agents) in the workflow.
    """
    # -------------------------------------------------------------------------
    # Input Data
    # -------------------------------------------------------------------------
    review_id: str  # Unique ID for this review session
    files: list[CodeFile]  # Files to review
    review_types: list[str]  # Which types of review to perform

    # -------------------------------------------------------------------------
    # Agent Communication (with reducers)
    # -------------------------------------------------------------------------
    messages: Annotated[list[BaseMessage], merge_messages]

    # -------------------------------------------------------------------------
    # Accumulated Results (with reducers)
    # -------------------------------------------------------------------------
    agent_reports: Annotated[list[AgentReport], merge_reports]
    all_issues: Annotated[list[CodeIssue], merge_issues]

    # -------------------------------------------------------------------------
    # Workflow Control
    # -------------------------------------------------------------------------
    current_agent: str | None  # Which agent is currently processing
    next_agent: str | None  # Which agent should process next
    status: ReviewStatus  # Overall review status

    # -------------------------------------------------------------------------
    # Metadata & Timing
    # -------------------------------------------------------------------------
    started_at: datetime
    completed_at: datetime | None
    error: str | None  # Error message if failed
    metadata: Annotated[dict[str, Any], merge_metadata]


# =============================================================================
# STATE FACTORY FUNCTIONS
# =============================================================================

def create_initial_review_state(
    review_id: str,
    files: list[CodeFile],
    review_types: list[str] | None = None,
) -> ReviewState:
    """Create initial state for a new review.

    Factory function that ensures all required fields are set.

    Args:
        review_id: Unique identifier for this review
        files: Code files to review
        review_types: Types of review (default: all)

    Returns:
        Initialized ReviewState

    Example:
        >>> state = create_initial_review_state(
        ...     review_id="review-123",
        ...     files=[CodeFile(path="main.py", content="...")],
        ... )
    """
    return ReviewState(
        review_id=review_id,
        files=files,
        review_types=review_types or ["all"],
        messages=[],
        agent_reports=[],
        all_issues=[],
        current_agent=None,
        next_agent="analyzer",  # Start with analyzer
        status=ReviewStatus.PENDING,
        started_at=datetime.now(),
        completed_at=None,
        error=None,
        metadata={
            "total_files": len(files),
            "total_lines": sum(f.line_count for f in files),
        },
    )


def finalize_review_state(state: ReviewState) -> ReviewState:
    """Mark review as complete and set final timestamps.

    Args:
        state: Current review state

    Returns:
        Updated state with completion info
    """
    state["completed_at"] = datetime.now()
    state["status"] = ReviewStatus.COMPLETED
    state["current_agent"] = None
    state["next_agent"] = None

    # Calculate summary stats
    total_issues = len(state["all_issues"])
    critical_issues = len([
        i for i in state["all_issues"]
        if i.severity.value == "critical"
    ])

    state["metadata"]["total_issues"] = total_issues
    state["metadata"]["critical_issues"] = critical_issues
    state["metadata"]["agents_run"] = len(state["agent_reports"])

    return state
