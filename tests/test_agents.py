"""
Tests for agent functionality.

These tests verify:
- Agent initialization
- Agent protocol compliance
- Basic analysis flow (with mocked LLM)

Note: Full integration tests require API keys.

Author: Dibyadyuti Kar
"""

import pytest
from unittest.mock import AsyncMock, patch

from src.agents import AnalyzerAgent, SecurityAgent, ReviewerAgent, ReporterAgent
from src.core.protocol import AgentProtocol, AgentConfig
from src.schemas import AgentType, CodeFile, ReviewStatus


class TestAgentProtocol:
    """Tests for agent protocol compliance."""

    def test_analyzer_implements_protocol(self):
        """Test AnalyzerAgent implements AgentProtocol."""
        agent = AnalyzerAgent.create_default()

        # Check it implements the protocol
        assert isinstance(agent, AgentProtocol)
        assert hasattr(agent, "analyze")
        assert hasattr(agent, "validate_input")
        assert hasattr(agent, "get_health_status")

    def test_all_agents_have_required_attributes(self):
        """Test all agents have name, agent_type, config."""
        agents = [
            AnalyzerAgent.create_default(),
            SecurityAgent.create_default(),
            ReviewerAgent.create_default(),
            ReporterAgent.create_default(),
        ]

        for agent in agents:
            assert hasattr(agent, "name")
            assert hasattr(agent, "agent_type")
            assert hasattr(agent, "config")
            assert isinstance(agent.config, AgentConfig)


class TestAnalyzerAgent:
    """Tests for AnalyzerAgent."""

    def test_create_default(self):
        """Test default agent creation."""
        agent = AnalyzerAgent.create_default()

        assert agent.name == "analyzer"
        assert agent.agent_type == AgentType.ANALYZER
        assert agent.config.enabled is True

    def test_custom_name(self):
        """Test creating agent with custom name."""
        agent = AnalyzerAgent.create_default(name="my_analyzer")
        assert agent.name == "my_analyzer"

    def test_health_status(self):
        """Test health status returns correct structure."""
        agent = AnalyzerAgent.create_default()
        status = agent.get_health_status()

        assert "name" in status
        assert "healthy" in status
        assert "current_tasks" in status
        assert status["healthy"] is True

    @pytest.mark.asyncio
    async def test_validate_empty_files(self):
        """Test validation rejects empty file list."""
        agent = AnalyzerAgent.create_default()

        result = await agent.validate_input([])
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_empty_content(self):
        """Test validation rejects files with no content."""
        agent = AnalyzerAgent.create_default()
        empty_file = CodeFile(path="empty.py", content="")

        result = await agent.validate_input([empty_file])
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_valid_file(self, sample_code_file: CodeFile):
        """Test validation accepts valid files."""
        agent = AnalyzerAgent.create_default()

        result = await agent.validate_input([sample_code_file])
        assert result is True


class TestSecurityAgent:
    """Tests for SecurityAgent."""

    def test_create_default(self):
        """Test default agent creation."""
        agent = SecurityAgent.create_default()

        assert agent.name == "security"
        assert agent.agent_type == AgentType.SECURITY

    def test_secret_detection_patterns(self, vulnerable_code: str):
        """Test that secret patterns are detected by regex scan."""
        agent = SecurityAgent.create_default()
        file = CodeFile(path="vuln.py", content=vulnerable_code)

        # Call the internal secret scanning method
        issues = agent._scan_for_secrets(file)

        # Should find at least the hardcoded API key
        assert len(issues) >= 1

        # Check severity is critical for secrets
        for issue in issues:
            assert issue["severity"] == "critical"


class TestReporterAgent:
    """Tests for ReporterAgent."""

    def test_create_default(self):
        """Test default agent creation."""
        agent = ReporterAgent.create_default()

        assert agent.name == "reporter"
        assert agent.agent_type == AgentType.REPORTER
        # Reporter doesn't use LLM
        assert agent.config.model == "none"

    def test_generate_report_empty_issues(self, sample_code_file: CodeFile):
        """Test report generation with no issues."""
        agent = ReporterAgent.create_default()

        result = agent.generate_report(
            review_id="test-123",
            files=[sample_code_file],
            agent_reports=[],
        )

        assert result.review_id == "test-123"
        assert result.total_issues == 0
        assert result.health_score == 100.0

    def test_markdown_format(self, sample_code_file: CodeFile):
        """Test markdown report generation."""
        agent = ReporterAgent.create_default()

        result = agent.generate_report(
            review_id="test-123",
            files=[sample_code_file],
            agent_reports=[],
        )

        markdown = agent.format_markdown(result)

        assert "# Code Review Report" in markdown
        assert "test-123" in markdown
        assert "Health Score" in markdown

    def test_json_format(self, sample_code_file: CodeFile):
        """Test JSON report generation."""
        agent = ReporterAgent.create_default()

        result = agent.generate_report(
            review_id="test-123",
            files=[sample_code_file],
            agent_reports=[],
        )

        json_output = agent.format_json(result)

        assert "review_id" in json_output
        assert json_output["review_id"] == "test-123"


class TestAgentConfig:
    """Tests for AgentConfig model."""

    def test_default_values(self):
        """Test config has sensible defaults."""
        config = AgentConfig(
            name="test",
            agent_type=AgentType.ANALYZER,
        )

        assert config.enabled is True
        assert config.temperature == 0.1
        assert config.timeout_seconds == 120
        assert config.max_retries == 2

    def test_temperature_bounds(self):
        """Test temperature validation."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            AgentConfig(
                name="test",
                agent_type=AgentType.ANALYZER,
                temperature=3.0,  # Too high
            )

    def test_extra_fields_allowed(self):
        """Test that extra fields are allowed for agent-specific config."""
        config = AgentConfig(
            name="test",
            agent_type=AgentType.REPORTER,
            output_format="markdown",  # Extra field
        )

        assert config.model_extra.get("output_format") == "markdown"
