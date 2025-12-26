"""
Orchestrator - Multi-agent workflow coordination using LangGraph.

This is the CORE of the multi-agent system. It:
1. Defines the workflow graph (which agents run, in what order)
2. Manages state flow between agents
3. Handles conditional routing (skip agents if not needed)
4. Collects and consolidates results

Key LangGraph Concepts:
- StateGraph: Graph where nodes operate on shared state
- Nodes: Functions/agents that process state
- Edges: Connections between nodes (can be conditional)
- Compilation: Converts graph to runnable workflow

Reference: https://langchain-ai.github.io/langgraph/

Author: Dibyadyuti Kar
"""

import logging
import uuid
from datetime import datetime
from typing import Literal

from langgraph.graph import END, START, StateGraph

from ..agents import AnalyzerAgent, ReporterAgent, ReviewerAgent, SecurityAgent
from ..schemas import CodeFile, ReviewResult, ReviewStatus
from .state import ReviewState, create_initial_review_state, finalize_review_state

logger = logging.getLogger(__name__)


class Orchestrator:
    """Multi-agent orchestrator using LangGraph.

    The orchestrator coordinates specialized agents through a defined
    workflow graph. Each agent processes the shared state and adds
    its findings.

    Workflow:
        START -> Analyzer -> Security -> Reviewer -> Reporter -> END

    The graph can be modified to add:
    - Parallel execution (run agents concurrently)
    - Conditional routing (skip agents based on file type)
    - Loops (re-run agents if issues found)

    Example:
        >>> orchestrator = Orchestrator()
        >>> result = await orchestrator.review_code([code_file])
        >>> print(result.health_score)
    """

    def __init__(self):
        """Initialize orchestrator with agents and workflow.

        Creates agent instances and compiles the LangGraph workflow.
        """
        # Initialize all agents
        self.analyzer = AnalyzerAgent.create_default()
        self.security = SecurityAgent.create_default()
        self.reviewer = ReviewerAgent.create_default()
        self.reporter = ReporterAgent.create_default()

        # Build and compile the workflow graph
        self.workflow = self._build_workflow()

        logger.info("Orchestrator initialized with 4 agents")

    def _build_workflow(self) -> StateGraph:
        """Build the LangGraph workflow.

        This creates a graph where:
        - Each node is an agent or function
        - Edges define the flow between nodes
        - State flows through all nodes

        Returns:
            Compiled StateGraph workflow
        """
        # Create a StateGraph with our ReviewState type
        # The type parameter tells LangGraph what state shape to expect
        workflow = StateGraph(ReviewState)

        # =====================================================================
        # ADD NODES
        # =====================================================================
        # Each node is a function that takes state and returns updated state
        # The node name is used for routing

        workflow.add_node("analyzer", self._run_analyzer)
        workflow.add_node("security", self._run_security)
        workflow.add_node("reviewer", self._run_reviewer)
        workflow.add_node("reporter", self._run_reporter)

        # =====================================================================
        # ADD EDGES
        # =====================================================================
        # Edges define the flow. We have two types:
        # 1. Regular edges: Always follow this path
        # 2. Conditional edges: Choose path based on state

        # Start -> Analyzer (always run analyzer first)
        workflow.add_edge(START, "analyzer")

        # Analyzer -> Security (conditional based on review types)
        workflow.add_conditional_edges(
            "analyzer",
            self._should_run_security,
            {
                "run_security": "security",
                "skip_security": "reviewer",
            }
        )

        # Security -> Reviewer
        workflow.add_edge("security", "reviewer")

        # Reviewer -> Reporter (always generate report)
        workflow.add_edge("reviewer", "reporter")

        # Reporter -> END
        workflow.add_edge("reporter", END)

        # =====================================================================
        # COMPILE
        # =====================================================================
        # Compilation validates the graph and creates a runnable
        return workflow.compile()

    # =========================================================================
    # NODE FUNCTIONS
    # =========================================================================
    # Each function takes state, processes it, and returns updated state

    async def _run_analyzer(self, state: ReviewState) -> dict:
        """Run the analyzer agent.

        Node function for the analyzer step.

        Args:
            state: Current workflow state

        Returns:
            State updates (merged with existing state)
        """
        logger.info("Running analyzer agent")

        state["current_agent"] = "analyzer"
        state["status"] = ReviewStatus.IN_PROGRESS

        # Run analysis on all files
        report = await self.analyzer.analyze(state["files"])

        # Return updates (LangGraph merges these with state)
        return {
            "agent_reports": [report],
            "all_issues": report.issues_found,
            "current_agent": None,
            "next_agent": "security",
        }

    async def _run_security(self, state: ReviewState) -> dict:
        """Run the security agent."""
        logger.info("Running security agent")

        state["current_agent"] = "security"

        report = await self.security.analyze(state["files"])

        return {
            "agent_reports": [report],
            "all_issues": report.issues_found,
            "current_agent": None,
            "next_agent": "reviewer",
        }

    async def _run_reviewer(self, state: ReviewState) -> dict:
        """Run the reviewer agent."""
        logger.info("Running reviewer agent")

        state["current_agent"] = "reviewer"

        report = await self.reviewer.analyze(state["files"])

        return {
            "agent_reports": [report],
            "all_issues": report.issues_found,
            "current_agent": None,
            "next_agent": "reporter",
        }

    async def _run_reporter(self, state: ReviewState) -> dict:
        """Run the reporter agent to generate final report."""
        logger.info("Running reporter agent")

        state["current_agent"] = "reporter"

        # Reporter consolidates all previous reports
        # Note: We call generate_report, not analyze
        result = self.reporter.generate_report(
            review_id=state["review_id"],
            files=state["files"],
            agent_reports=state["agent_reports"],
        )

        # Finalize the state
        state = finalize_review_state(state)

        return {
            "status": ReviewStatus.COMPLETED,
            "completed_at": datetime.now(),
            "current_agent": None,
            "next_agent": None,
            "metadata": {
                "health_score": result.health_score,
                "total_issues": result.total_issues,
            },
        }

    # =========================================================================
    # CONDITIONAL ROUTING FUNCTIONS
    # =========================================================================

    def _should_run_security(
        self, state: ReviewState
    ) -> Literal["run_security", "skip_security"]:
        """Determine if security agent should run.

        Conditional edge function. Returns a string that maps
        to one of the defined edge destinations.

        Args:
            state: Current workflow state

        Returns:
            Route key ("run_security" or "skip_security")
        """
        review_types = state.get("review_types", ["all"])

        # Run security if "all" or "security" in review types
        if "all" in review_types or "security" in review_types:
            return "run_security"

        # Skip if explicitly excluded
        if "no_security" in review_types:
            return "skip_security"

        return "run_security"

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    async def review_code(
        self,
        files: list[CodeFile],
        review_types: list[str] | None = None,
    ) -> ReviewResult:
        """Run a complete code review.

        This is the main entry point for the orchestrator.
        It runs all agents and returns a consolidated result.

        Args:
            files: Code files to review
            review_types: Types of review to perform
                         ["all"] - run all agents (default)
                         ["security"] - only security
                         ["style"] - only style review

        Returns:
            Consolidated ReviewResult

        Example:
            >>> files = [CodeFile(path="main.py", content="...")]
            >>> result = await orchestrator.review_code(files)
            >>> print(f"Health: {result.health_score}")
        """
        # Generate unique review ID
        review_id = f"review-{uuid.uuid4().hex[:8]}"
        logger.info(f"Starting review {review_id} for {len(files)} files")

        # Create initial state
        initial_state = create_initial_review_state(
            review_id=review_id,
            files=files,
            review_types=review_types or ["all"],
        )

        try:
            # Run the workflow
            # ainvoke runs the graph asynchronously
            final_state = await self.workflow.ainvoke(initial_state)

            # Generate final report
            result = self.reporter.generate_report(
                review_id=review_id,
                files=files,
                agent_reports=final_state["agent_reports"],
            )

            logger.info(
                f"Review {review_id} complete: "
                f"{result.total_issues} issues, "
                f"health score {result.health_score:.1f}"
            )

            return result

        except Exception as e:
            logger.error(f"Review {review_id} failed: {e}")

            # Return error result
            return ReviewResult(
                review_id=review_id,
                status=ReviewStatus.FAILED,
                files_reviewed=len(files),
                overall_summary=f"Review failed: {str(e)}",
                completed_at=datetime.now(),
            )

    async def review_file(self, file_path: str, content: str) -> ReviewResult:
        """Convenience method to review a single file.

        Args:
            file_path: Path to the file
            content: File content

        Returns:
            ReviewResult
        """
        file = CodeFile(
            path=file_path,
            content=content,
            language=self._detect_language(file_path),
        )
        return await self.review_code([file])

    def _detect_language(self, file_path: str) -> str:
        """Detect programming language from file extension."""
        ext_map = {
            ".py": "python",
            ".js": "javascript",
            ".ts": "typescript",
            ".java": "java",
            ".go": "go",
            ".rs": "rust",
            ".rb": "ruby",
        }

        for ext, lang in ext_map.items():
            if file_path.endswith(ext):
                return lang

        return "python"  # Default

    def get_agent_status(self) -> dict:
        """Get status of all agents.

        Useful for monitoring and debugging.

        Returns:
            Dictionary with agent health status
        """
        return {
            "analyzer": self.analyzer.get_health_status(),
            "security": self.security.get_health_status(),
            "reviewer": self.reviewer.get_health_status(),
            "reporter": self.reporter.get_health_status(),
        }
