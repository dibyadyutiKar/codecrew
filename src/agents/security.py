"""
Security Agent - Vulnerability scanning and secrets detection.

This agent focuses on:
- OWASP Top 10 vulnerabilities
- SQL injection, XSS, command injection
- Hardcoded secrets and credentials
- Insecure dependencies patterns
- Authentication/authorization issues

Security scanning is CRITICAL for production code.

Author: Dibyadyuti Kar
"""

import json
import logging
import os
import re
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from ..core.protocol import AgentConfig, BaseAgent
from ..schemas import AgentType, CodeFile

logger = logging.getLogger(__name__)


# Common patterns for secrets (used for pre-LLM scanning)
SECRET_PATTERNS = [
    (r'(?i)(api[_-]?key|apikey)\s*[=:]\s*["\']?[\w-]{20,}', "API key detected"),
    (r'(?i)(secret|password|passwd|pwd)\s*[=:]\s*["\'][^"\']{8,}', "Hardcoded secret"),
    (r'(?i)(aws|azure|gcp)[_-]?(access|secret)[_-]?key', "Cloud credential pattern"),
    (r'-----BEGIN (RSA |DSA |EC )?PRIVATE KEY-----', "Private key detected"),
    (r'(?i)bearer\s+[a-zA-Z0-9\-_]+\.[a-zA-Z0-9\-_]+', "JWT token detected"),
    (r'sk-[a-zA-Z0-9]{48}', "OpenAI API key pattern"),
    (r'ghp_[a-zA-Z0-9]{36}', "GitHub personal access token"),
]


class SecurityAgent(BaseAgent):
    """Agent for security vulnerability scanning.

    This agent performs two types of analysis:
    1. Pattern-based scanning (fast, regex-based)
    2. LLM-based analysis (deeper, context-aware)

    The combination catches both obvious issues (hardcoded keys)
    and subtle vulnerabilities (logic flaws, injection points).

    Example:
        >>> agent = SecurityAgent.create_default()
        >>> report = await agent.analyze([code_file])
        >>> critical = [i for i in report.issues_found
        ...             if i.severity == "critical"]
    """

    def __init__(self, config: AgentConfig):
        """Initialize security agent.

        Args:
            config: Agent configuration
        """
        super().__init__(config)

        self.llm = ChatOpenAI(
            model=config.model,
            temperature=config.temperature,
            api_key=os.getenv("OPENAI_API_KEY"),
        )

        self.prompt = self._create_prompt()

    def _create_prompt(self) -> ChatPromptTemplate:
        """Create security analysis prompt."""
        return ChatPromptTemplate.from_messages([
            ("system", self._get_system_prompt()),
            ("human", """Perform a security audit on this code:

**File:** {file_path}
**Language:** {language}

```{language}
{code}
```

**Pre-scan findings (already detected):**
{prescan_findings}

Look for additional vulnerabilities not caught by pattern matching.
Focus on:
- Injection vulnerabilities (SQL, command, XSS)
- Authentication/authorization flaws
- Insecure data handling
- Cryptographic issues

Respond with JSON array of issues:
```json
[
  {{
    "category": "security",
    "severity": "critical" | "high" | "medium" | "low",
    "message": "Description of vulnerability",
    "line_number": <number or null>,
    "code_snippet": "relevant code",
    "suggestion": "How to fix"
  }}
]
```

Return [] if no additional issues found.
"""),
        ])

    def _get_system_prompt(self) -> str:
        """System prompt for security analysis."""
        return """You are an expert application security engineer.
Your job is to find security vulnerabilities in code.

Focus on these vulnerability categories:

1. **INJECTION (CRITICAL)**
   - SQL injection (string concatenation in queries)
   - Command injection (os.system, subprocess with user input)
   - XSS (unsanitized output in web responses)
   - Path traversal (user input in file paths)

2. **AUTHENTICATION/AUTHORIZATION**
   - Hardcoded credentials
   - Weak password handling
   - Missing authentication checks
   - Broken access control

3. **DATA EXPOSURE**
   - Sensitive data in logs
   - Unencrypted storage of secrets
   - Excessive data in error messages
   - PII handling issues

4. **CRYPTOGRAPHY**
   - Weak algorithms (MD5, SHA1 for passwords)
   - Hardcoded keys/IVs
   - Insecure random number generation

5. **CONFIGURATION**
   - Debug mode in production
   - Missing security headers
   - Permissive CORS

Severity guidelines:
- CRITICAL: Directly exploitable, leads to data breach or RCE
- HIGH: Exploitable with some conditions
- MEDIUM: Security weakness, indirect risk
- LOW: Best practice violation

Be specific with line numbers and provide actionable fixes.
Return valid JSON only."""

    async def _process_file(self, file: CodeFile) -> list[dict[str, Any]]:
        """Analyze file for security issues.

        Two-phase analysis:
        1. Fast pattern matching (regex)
        2. Deep LLM analysis

        Args:
            file: Code file to analyze

        Returns:
            Combined list of security issues
        """
        logger.info(f"Security scanning: {file.path}")

        all_issues = []

        # Phase 1: Pattern-based scanning (fast)
        pattern_issues = self._scan_for_secrets(file)
        all_issues.extend(pattern_issues)

        # Phase 2: LLM-based analysis (deep)
        try:
            prescan_summary = self._format_prescan_findings(pattern_issues)

            messages = self.prompt.format_messages(
                file_path=file.path,
                language=file.language,
                code=file.content,
                prescan_findings=prescan_summary,
            )

            response = await self.llm.ainvoke(messages)
            llm_issues = self._parse_response(response.content, file.path)
            all_issues.extend(llm_issues)

        except Exception as e:
            logger.error(f"Security LLM analysis failed: {e}")

        logger.info(f"Security found {len(all_issues)} issues in {file.path}")
        return all_issues

    def _scan_for_secrets(self, file: CodeFile) -> list[dict[str, Any]]:
        """Scan for hardcoded secrets using regex patterns.

        This is a fast first pass before LLM analysis.
        Catches obvious issues like API keys in code.

        Args:
            file: Code file to scan

        Returns:
            List of secret/credential issues
        """
        issues = []
        lines = file.content.splitlines()

        for line_num, line in enumerate(lines, start=1):
            for pattern, description in SECRET_PATTERNS:
                if re.search(pattern, line):
                    # Don't report if it's in a comment or example
                    stripped = line.strip()
                    if stripped.startswith('#') or 'example' in stripped.lower():
                        continue

                    issues.append({
                        "category": "security",
                        "severity": "critical",
                        "message": f"{description} on line {line_num}",
                        "line_number": line_num,
                        "file_path": file.path,
                        "code_snippet": line.strip()[:100],
                        "suggestion": "Move to environment variable or secrets manager",
                        "confidence": 0.95,
                    })

        return issues

    def _format_prescan_findings(self, issues: list[dict[str, Any]]) -> str:
        """Format pre-scan findings for LLM context.

        Args:
            issues: Issues from pattern scanning

        Returns:
            Formatted string summary
        """
        if not issues:
            return "No issues detected in pattern pre-scan."

        findings = []
        for issue in issues:
            findings.append(
                f"- Line {issue.get('line_number', '?')}: {issue.get('message', '')}"
            )

        return "\n".join(findings)

    def _parse_response(self, content: str, file_path: str) -> list[dict[str, Any]]:
        """Parse LLM response into issues."""
        # Extract JSON from potential markdown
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
                issue["category"] = "security"  # Ensure category

            return issues

        except json.JSONDecodeError:
            logger.warning("Failed to parse security response as JSON")
            return []

    @classmethod
    def create_default(cls, name: str | None = None) -> "SecurityAgent":
        """Create security agent with default config."""
        config = AgentConfig(
            name=name or "security",
            agent_type=AgentType.SECURITY,
            enabled=True,
            model="gpt-4o-mini",
            temperature=0.1,
            timeout_seconds=120,
            max_retries=2,
        )
        return cls(config)
