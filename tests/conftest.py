"""
Pytest Configuration and Fixtures.

This file is automatically loaded by pytest and provides:
- Shared fixtures for all tests
- Configuration for async testing
- Mock objects for external services

Reference: https://docs.pytest.org/en/stable/fixture.html

Author: Dibyadyuti Kar
"""

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

from src.schemas import CodeFile, CodeIssue, IssueCategory, IssueSeverity

# Load .env file for tests
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(env_path)


# =============================================================================
# FIXTURES
# =============================================================================
# Fixtures are reusable test data/objects. They're injected into tests
# by parameter name.


@pytest.fixture
def sample_python_code() -> str:
    """Sample Python code for testing."""
    return '''
def hello_world():
    """Print hello world."""
    print("Hello, World!")


def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


class Calculator:
    """Simple calculator class."""

    def multiply(self, x: int, y: int) -> int:
        return x * y
'''


@pytest.fixture
def vulnerable_code() -> str:
    """Code with intentional security issues for testing."""
    return '''
import os

API_KEY = "sk-12345678901234567890"  # Hardcoded key

def get_user(user_id):
    query = "SELECT * FROM users WHERE id = " + user_id  # SQL injection
    return execute_query(query)

def run_command(cmd):
    os.system(cmd)  # Command injection
'''


@pytest.fixture
def complex_code() -> str:
    """Code with complexity issues for testing."""
    return '''
def process(data, flag1, flag2, flag3, flag4, flag5, flag6):
    if flag1:
        if flag2:
            if flag3:
                if flag4:
                    if flag5:
                        if flag6:
                            return data * 2
                        else:
                            return data * 3
                    else:
                        return data * 4
                else:
                    return data * 5
            else:
                return data * 6
        else:
            return data * 7
    else:
        return data
'''


@pytest.fixture
def sample_code_file(sample_python_code: str) -> CodeFile:
    """Create a sample CodeFile fixture."""
    return CodeFile(
        path="test/sample.py",
        content=sample_python_code,
        language="python",
    )


@pytest.fixture
def vulnerable_code_file(vulnerable_code: str) -> CodeFile:
    """Create a CodeFile with vulnerabilities."""
    return CodeFile(
        path="test/vulnerable.py",
        content=vulnerable_code,
        language="python",
    )


@pytest.fixture
def sample_issue() -> CodeIssue:
    """Create a sample CodeIssue fixture."""
    return CodeIssue(
        category=IssueCategory.SECURITY,
        severity=IssueSeverity.HIGH,
        message="SQL injection vulnerability detected in query construction",
        line_number=5,
        file_path="test/sample.py",
        suggestion="Use parameterized queries",
        confidence=0.95,
    )


@pytest.fixture
def multiple_issues() -> list[CodeIssue]:
    """Create multiple issues for testing."""
    return [
        CodeIssue(
            category=IssueCategory.SECURITY,
            severity=IssueSeverity.CRITICAL,
            message="Hardcoded API key detected",
            line_number=3,
            file_path="test/vulnerable.py",
        ),
        CodeIssue(
            category=IssueCategory.COMPLEXITY,
            severity=IssueSeverity.MEDIUM,
            message="Function has too many parameters",
            line_number=1,
            file_path="test/complex.py",
        ),
        CodeIssue(
            category=IssueCategory.STYLE,
            severity=IssueSeverity.LOW,
            message="Missing docstring",
            line_number=10,
            file_path="test/sample.py",
        ),
    ]
