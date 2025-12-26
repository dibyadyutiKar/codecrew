"""
Analyzer Agent - Static code analysis and complexity metrics.

This agent focuses on:
- Code complexity (cyclomatic complexity, cognitive complexity)
- Code smells (long methods, deep nesting, too many parameters)
- Duplicate code detection
- Dead code identification

It uses GPT to analyze code structure and identify issues.

Key LangChain Concepts Used:
1. ChatPromptTemplate: Structured prompts with variables
2. StructuredOutput: Parse LLM output into Pydantic models
3. Async execution: Non-blocking LLM calls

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


class AnalyzerAgent(BaseAgent):
    """Agent for static code analysis and complexity detection.

    Responsibilities:
    - Measure code complexity
    - Detect code smells
    - Identify maintainability issues
    - Flag potential bugs from static analysis

    Example:
        >>> agent = AnalyzerAgent.create_default()
        >>> report = await agent.analyze([code_file])
        >>> print(report.issues_found)
    """

    def __init__(self, config: AgentConfig):
        """Initialize analyzer with LLM client.

        Args:
            config: Agent configuration
        """
        super().__init__(config)

        # Initialize OpenAI client
        # ChatOpenAI is LangChain's wrapper around OpenAI's API
        self.llm = ChatOpenAI(
            model=config.model,
            temperature=config.temperature,
            api_key=os.getenv("OPENAI_API_KEY"),
        )

        # Create the analysis prompt template
        self.prompt = self._create_prompt()

    def _create_prompt(self) -> ChatPromptTemplate:
        """Create the prompt template for code analysis.

        ChatPromptTemplate allows us to:
        - Define system/human message structure
        - Use variables like {code} and {file_path}
        - Ensure consistent prompt formatting

        Returns:
            Configured prompt template
        """
        return ChatPromptTemplate.from_messages([
            ("system", self._get_system_prompt()),
            ("human", """Analyze this code file for complexity and code smells:

**File:** {file_path}
**Language:** {language}
**Lines:** {line_count}

```{language}
{code}
```

Respond with a JSON array of issues found. Each issue should have:
- category: "complexity" | "performance" | "bug"
- severity: "critical" | "high" | "medium" | "low" | "info"
- message: Description of the issue (10-200 chars)
- line_number: Line number if applicable (null if general)
- suggestion: How to fix it

Example response:
```json
[
  {{
    "category": "complexity",
    "severity": "medium",
    "message": "Function 'process_data' has cyclomatic complexity of 15, consider breaking into smaller functions",
    "line_number": 42,
    "suggestion": "Extract nested conditions into separate helper functions"
  }}
]
```

If no issues found, return an empty array: []
"""),
        ])

    def _get_system_prompt(self) -> str:
        """Return the system prompt for the analyzer.

        This defines the agent's persona and expertise.
        A good system prompt significantly improves LLM output quality.
        """
        return """You are an expert static code analyzer specializing in Python.
Your job is to identify code quality issues including:

1. **Complexity Issues**
   - High cyclomatic complexity (many branches/conditions)
   - Deep nesting (more than 3-4 levels)
   - Long functions (over 50 lines)
   - Too many parameters (more than 5)

2. **Code Smells**
   - God classes (classes doing too much)
   - Feature envy (method using other class's data too much)
   - Duplicate code patterns
   - Magic numbers/strings

3. **Maintainability**
   - Missing docstrings on public functions
   - Unclear variable names
   - Complex boolean expressions
   - Deeply nested comprehensions

Be specific about line numbers when possible.
Focus on actionable issues with clear suggestions.
Don't report style issues (that's another agent's job).
Return valid JSON only."""

    async def _process_file(self, file: CodeFile) -> list[dict[str, Any]]:
        """Analyze a single file for complexity issues.

        This is called by BaseAgent.analyze() for each file.

        Args:
            file: Code file to analyze

        Returns:
            List of issue dictionaries
        """
        logger.info(f"Analyzer processing: {file.path}")

        try:
            # Format the prompt with file data
            # This substitutes {code}, {file_path}, etc.
            messages = self.prompt.format_messages(
                file_path=file.path,
                language=file.language,
                line_count=file.line_count,
                code=file.content,
            )

            # Call the LLM asynchronously
            # ainvoke is the async version of invoke
            response = await self.llm.ainvoke(messages)

            # Parse the JSON response
            issues = self._parse_response(response.content, file.path)

            logger.info(f"Analyzer found {len(issues)} issues in {file.path}")
            return issues

        except Exception as e:
            logger.error(f"Analyzer error on {file.path}: {e}")
            return [{
                "category": "bug",
                "severity": "low",
                "message": f"Analysis failed: {str(e)[:100]}",
                "file_path": file.path,
                "line_number": None,
                "suggestion": "Manual review recommended",
            }]

    def _parse_response(self, content: str, file_path: str) -> list[dict[str, Any]]:
        """Parse LLM response into issue dictionaries.

        LLMs sometimes return markdown-wrapped JSON or add extra text.
        This method handles those cases.

        Args:
            content: Raw LLM response
            file_path: Path to add to each issue

        Returns:
            Parsed list of issues
        """
        # Remove markdown code blocks if present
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

            # Ensure it's a list
            if not isinstance(issues, list):
                issues = [issues] if issues else []

            # Add file_path to each issue if missing
            for issue in issues:
                if "file_path" not in issue:
                    issue["file_path"] = file_path

            return issues

        except json.JSONDecodeError:
            # If JSON parsing fails, try to extract any useful info
            logger.warning(f"Failed to parse analyzer response as JSON")
            return []

    @classmethod
    def create_default(cls, name: str | None = None) -> "AnalyzerAgent":
        """Create analyzer with default configuration.

        Factory method for easy agent creation.

        Args:
            name: Optional custom name

        Returns:
            Configured AnalyzerAgent
        """
        config = AgentConfig(
            name=name or "analyzer",
            agent_type=AgentType.ANALYZER,
            enabled=True,
            model="gpt-4o-mini",  # Fast and cheap for analysis
            temperature=0.1,  # Low temp for consistent output
            timeout_seconds=120,
            max_retries=2,
        )
        return cls(config)
