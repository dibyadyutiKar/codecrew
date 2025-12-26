"""
Agent Protocol - Interface definition and base implementation.

This module demonstrates several key OOP and Python patterns:

1. Protocol (Structural Subtyping / Duck Typing)
   - Defines what an agent MUST be able to do
   - Any class with matching methods is considered compatible
   - Reference: https://peps.python.org/pep-0544/

2. Abstract Base Class (ABC)
   - Provides default implementations for common behavior
   - Forces subclasses to implement abstract methods
   - Reference: https://docs.python.org/3/library/abc.html

3. Template Method Pattern
   - BaseAgent.run() defines the skeleton algorithm
   - Subclasses override specific steps (analyze, process)

4. Dependency Injection
   - Agents receive configuration at construction time
   - Makes testing and customization easy

Author: Dibyadyuti Kar
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from ..schemas import AgentReport, AgentType, CodeFile, ReviewStatus


# =============================================================================
# CONFIGURATION MODEL
# =============================================================================

class AgentConfig(BaseModel):
    """Configuration for an agent.

    This uses Pydantic for validation, ensuring agents get valid config.

    Example:
        >>> config = AgentConfig(
        ...     name="security_agent",
        ...     agent_type=AgentType.SECURITY,
        ...     model="gpt-4o-mini",
        ... )
    """
    name: str = Field(
        ...,
        description="Unique name for this agent instance",
    )
    agent_type: AgentType = Field(
        ...,
        description="Type of agent",
    )
    enabled: bool = Field(
        default=True,
        description="Whether agent is active",
    )
    model: str = Field(
        default="gpt-4o-mini",
        description="LLM model to use",
    )
    temperature: float = Field(
        default=0.1,
        ge=0.0,
        le=2.0,
        description="LLM temperature (lower = more deterministic)",
    )
    timeout_seconds: int = Field(
        default=120,
        ge=10,
        le=600,
        description="Maximum execution time",
    )
    max_retries: int = Field(
        default=2,
        ge=0,
        le=5,
        description="Retry attempts on failure",
    )

    class Config:
        """Allow extra fields for agent-specific config."""
        extra = "allow"


# =============================================================================
# PROTOCOL DEFINITION (Interface)
# =============================================================================

@runtime_checkable  # Allows isinstance() checks at runtime
class AgentProtocol(Protocol):
    """Protocol defining the agent interface.

    This is a structural subtyping mechanism (duck typing with type hints).
    Any class that has these methods/attributes is considered compatible,
    even without explicit inheritance.

    Why Protocol over ABC?
        - More Pythonic (duck typing)
        - Works with external classes you can't modify
        - Better for dependency injection and testing

    Example:
        >>> def process_with_agent(agent: AgentProtocol):
        ...     # This accepts ANY object with the right methods
        ...     return agent.analyze(files)
    """

    name: str
    agent_type: AgentType
    config: AgentConfig

    async def analyze(self, files: list[CodeFile]) -> AgentReport:
        """Analyze code files and return findings.

        This is the main entry point for agent work.

        Args:
            files: List of code files to analyze

        Returns:
            AgentReport with findings and status
        """
        ...

    async def validate_input(self, files: list[CodeFile]) -> bool:
        """Validate that agent can process these files.

        Returns:
            True if agent can handle the input
        """
        ...

    def get_health_status(self) -> dict[str, Any]:
        """Return agent health and readiness status.

        Used by orchestrator for load balancing.
        """
        ...


# =============================================================================
# ABSTRACT BASE CLASS (Template Implementation)
# =============================================================================

class BaseAgent(ABC):
    """Abstract base class providing common agent functionality.

    This uses the Template Method pattern:
    - run() is the template method defining the algorithm skeleton
    - Subclasses override _process_file() for specific behavior

    Design Patterns Used:
        1. Template Method: run() defines steps, subclasses customize
        2. Factory Method: create_default() for standardized creation
        3. Strategy: Different agents provide different analysis strategies

    Example:
        >>> class SecurityAgent(BaseAgent):
        ...     async def _process_file(self, file):
        ...         # Security-specific analysis
        ...         return issues
    """

    def __init__(self, config: AgentConfig):
        """Initialize agent with configuration.

        Args:
            config: Agent configuration (validated by Pydantic)
        """
        self.config = config
        self.name = config.name
        self.agent_type = config.agent_type
        self._is_healthy = True
        self._current_tasks = 0
        self._total_processed = 0
        self._last_run: datetime | None = None

    # -------------------------------------------------------------------------
    # Abstract Methods (MUST be implemented by subclasses)
    # -------------------------------------------------------------------------

    @abstractmethod
    async def _process_file(self, file: CodeFile) -> list[dict[str, Any]]:
        """Process a single file and return issues.

        This is where each agent implements its specific logic.
        The base class handles the orchestration.

        Args:
            file: Code file to analyze

        Returns:
            List of issue dictionaries
        """
        pass

    @abstractmethod
    def _get_system_prompt(self) -> str:
        """Return the system prompt for this agent's LLM.

        Each agent type has a specialized prompt that guides
        the LLM's analysis focus.
        """
        pass

    # -------------------------------------------------------------------------
    # Template Method - The Algorithm Skeleton
    # -------------------------------------------------------------------------

    async def analyze(self, files: list[CodeFile]) -> AgentReport:
        """Analyze files and produce a report.

        This is the TEMPLATE METHOD:
        1. Validate input
        2. Process each file (delegated to subclass)
        3. Collect results
        4. Format report

        Subclasses customize step 2 via _process_file().

        Args:
            files: Code files to analyze

        Returns:
            AgentReport with all findings
        """
        start_time = datetime.now()
        self._current_tasks += 1

        try:
            # Step 1: Validate
            if not await self.validate_input(files):
                return AgentReport(
                    agent_type=self.agent_type,
                    status=ReviewStatus.FAILED,
                    summary="Invalid input - no processable files",
                )

            # Step 2: Process each file (calls abstract method)
            all_issues = []
            for file in files:
                try:
                    issues = await self._process_file(file)
                    all_issues.extend(issues)
                except Exception as e:
                    # Log but continue with other files
                    all_issues.append({
                        "category": "bug",
                        "severity": "medium",
                        "message": f"Error processing {file.path}: {str(e)}",
                        "file_path": file.path,
                    })

            # Step 3: Convert to CodeIssue objects
            from ..schemas import CodeIssue, IssueCategory, IssueSeverity

            code_issues = []
            for issue_dict in all_issues:
                try:
                    code_issues.append(CodeIssue(
                        category=IssueCategory(issue_dict.get("category", "bug")),
                        severity=IssueSeverity(issue_dict.get("severity", "medium")),
                        message=issue_dict.get("message", "Issue detected"),
                        line_number=issue_dict.get("line_number"),
                        file_path=issue_dict.get("file_path", "unknown"),
                        code_snippet=issue_dict.get("code_snippet"),
                        suggestion=issue_dict.get("suggestion"),
                        agent_source=self.agent_type,
                        confidence=issue_dict.get("confidence", 0.8),
                    ))
                except Exception:
                    # Skip malformed issues
                    continue

            # Step 4: Create report
            execution_time = (datetime.now() - start_time).total_seconds()
            self._total_processed += len(files)
            self._last_run = datetime.now()

            return AgentReport(
                agent_type=self.agent_type,
                status=ReviewStatus.COMPLETED,
                issues_found=code_issues,
                summary=f"Analyzed {len(files)} files, found {len(code_issues)} issues",
                execution_time_seconds=execution_time,
                metadata={
                    "files_processed": [f.path for f in files],
                    "total_lines": sum(f.line_count for f in files),
                },
            )

        except Exception as e:
            # Handle unexpected errors
            return AgentReport(
                agent_type=self.agent_type,
                status=ReviewStatus.FAILED,
                summary=f"Agent failed: {str(e)}",
                execution_time_seconds=(datetime.now() - start_time).total_seconds(),
            )

        finally:
            self._current_tasks -= 1

    # -------------------------------------------------------------------------
    # Common Methods (Shared Implementation)
    # -------------------------------------------------------------------------

    async def validate_input(self, files: list[CodeFile]) -> bool:
        """Validate that we can process the input files.

        Override in subclass for additional validation.

        Args:
            files: Files to validate

        Returns:
            True if valid
        """
        if not files:
            return False

        if not self._is_healthy:
            return False

        # Check if any files have content
        return any(f.content.strip() for f in files)

    def get_health_status(self) -> dict[str, Any]:
        """Return agent health status for monitoring.

        Used by orchestrator for:
        - Load balancing (don't overload busy agents)
        - Health monitoring (skip unhealthy agents)
        - Metrics collection
        """
        return {
            "name": self.name,
            "agent_type": self.agent_type.value,
            "healthy": self._is_healthy,
            "enabled": self.config.enabled,
            "current_tasks": self._current_tasks,
            "total_processed": self._total_processed,
            "last_run": self._last_run.isoformat() if self._last_run else None,
            "model": self.config.model,
        }

    def set_healthy(self, healthy: bool) -> None:
        """Set agent health status."""
        self._is_healthy = healthy

    # -------------------------------------------------------------------------
    # Factory Method Pattern
    # -------------------------------------------------------------------------

    @classmethod
    def create_default(cls, name: str | None = None) -> "BaseAgent":
        """Factory method for creating agent with default config.

        This is a Factory Method pattern - subclasses can override
        to provide different default configurations.

        Args:
            name: Optional custom name

        Returns:
            Configured agent instance
        """
        # This will be overridden by each specific agent
        raise NotImplementedError("Subclasses must implement create_default")


# =============================================================================
# EXCEPTION CLASSES
# =============================================================================

class AgentError(Exception):
    """Base exception for agent errors."""

    def __init__(self, agent_name: str, message: str):
        self.agent_name = agent_name
        super().__init__(f"[{agent_name}] {message}")


class AgentExecutionError(AgentError):
    """Raised when agent execution fails."""

    def __init__(self, agent_name: str, file_path: str, message: str):
        self.file_path = file_path
        super().__init__(agent_name, f"Error processing {file_path}: {message}")


class AgentTimeoutError(AgentError):
    """Raised when agent exceeds timeout."""

    def __init__(self, agent_name: str, timeout: int):
        self.timeout = timeout
        super().__init__(agent_name, f"Execution exceeded timeout of {timeout}s")
