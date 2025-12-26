"""
Reviewer Agent - Code style and best practices.

This agent focuses on:
- PEP 8 style compliance
- Pythonic code patterns
- Best practices and idioms
- Code readability
- Naming conventions

This is the "polish" agent that makes code cleaner.

Author: Dibyadyuti Kar
"""

import json
import logging
import os
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from ..core.protocol import AgentConfig, BaseAgent
from ..schemas import AgentType, CodeFile

logger = logging.getLogger(__name__)


class ReviewerAgent(BaseAgent):
    """Agent for code style and best practice review.

    Unlike the Analyzer (complexity) and Security agents,
    this agent focuses on code quality and maintainability
    from a stylistic perspective.

    Example:
        >>> agent = ReviewerAgent.create_default()
        >>> report = await agent.analyze([code_file])
        >>> style_issues = report.issues_found
    """

    def __init__(self, config: AgentConfig):
        """Initialize reviewer agent."""
        super().__init__(config)

        self.llm = ChatOpenAI(
            model=config.model,
            temperature=config.temperature,
            api_key=os.getenv("OPENAI_API_KEY"),
        )

        self.prompt = self._create_prompt()

    def _create_prompt(self) -> ChatPromptTemplate:
        """Create code review prompt."""
        return ChatPromptTemplate.from_messages([
            ("system", self._get_system_prompt()),
            ("human", """Review this Python code for style and best practices:

**File:** {file_path}
**Lines:** {line_count}

```python
{code}
```

Identify issues with:
- Naming conventions (variables, functions, classes)
- Code organization and structure
- Pythonic patterns (use list comprehensions, f-strings, etc.)
- Error handling patterns
- Documentation quality

Respond with JSON array:
```json
[
  {{
    "category": "style" | "best_practice",
    "severity": "low" | "info" | "medium",
    "message": "Description of the issue",
    "line_number": <number or null>,
    "suggestion": "Better alternative"
  }}
]
```

Return [] if no issues found.
"""),
        ])

    def _get_system_prompt(self) -> str:
        """System prompt for code review."""
        return """You are a senior Python developer doing code review.
Focus on making code more readable, maintainable, and Pythonic.

Review categories:

1. **NAMING (style)**
   - snake_case for functions and variables
   - PascalCase for classes
   - UPPER_CASE for constants
   - Descriptive, meaningful names

2. **PYTHONIC PATTERNS (best_practice)**
   - Use list/dict/set comprehensions
   - Use f-strings over .format() or %
   - Use context managers (with) for resources
   - Use enumerate() instead of range(len())
   - Use zip() for parallel iteration

3. **CODE ORGANIZATION (style)**
   - Imports at top, organized
   - Logical function ordering
   - Appropriate line length (88-120)
   - Consistent indentation

4. **ERROR HANDLING (best_practice)**
   - Specific exception types
   - Meaningful error messages
   - Don't catch bare Exception

5. **DOCUMENTATION (best_practice)**
   - Docstrings on public functions
   - Type hints on function signatures
   - Inline comments for complex logic

Severity guidelines:
- LOW: Minor style preference
- INFO: Suggestion for improvement
- MEDIUM: Should be fixed for maintainability

Don't report security or complexity issues (other agents handle those).
Return valid JSON only."""

    async def _process_file(self, file: CodeFile) -> list[dict[str, Any]]:
        """Review file for style and best practices.

        Args:
            file: Code file to review

        Returns:
            List of style/best practice issues
        """
        logger.info(f"Reviewing style: {file.path}")

        try:
            messages = self.prompt.format_messages(
                file_path=file.path,
                line_count=file.line_count,
                code=file.content,
            )

            response = await self.llm.ainvoke(messages)
            issues = self._parse_response(response.content, file.path)

            logger.info(f"Reviewer found {len(issues)} issues in {file.path}")
            return issues

        except Exception as e:
            logger.error(f"Reviewer error on {file.path}: {e}")
            return []

    def _parse_response(self, content: str, file_path: str) -> list[dict[str, Any]]:
        """Parse LLM response into issues."""
        if "```json" in content:
            start = content.find("```json") + 7
            end = content.find("```", start)
            content = content[start:end].strip()
        elif "```" in content:
            start = content.find("```") + 3
            end = content.find("```", start)
            content = content[start:end].strip()

        try:
            issues = json.loads(content)
            if not isinstance(issues, list):
                issues = [issues] if issues else []

            for issue in issues:
                issue["file_path"] = file_path

            return issues

        except json.JSONDecodeError:
            logger.warning("Failed to parse reviewer response")
            return []

    @classmethod
    def create_default(cls, name: str | None = None) -> "ReviewerAgent":
        """Create reviewer with default config."""
        config = AgentConfig(
            name=name or "reviewer",
            agent_type=AgentType.REVIEWER,
            enabled=True,
            model="gpt-4o-mini",
            temperature=0.2,  # Slightly higher for style suggestions
            timeout_seconds=120,
            max_retries=2,
        )
        return cls(config)
