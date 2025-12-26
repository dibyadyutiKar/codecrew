"""
Configuration Management using Pydantic Settings.

This module demonstrates:
- Environment variable loading with pydantic-settings
- Type-safe configuration with validation
- Hierarchical settings with defaults

Reference: https://docs.pydantic.dev/latest/concepts/pydantic_settings/

Author: Dibyadyuti Kar
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    Pydantic Settings automatically loads values from:
    1. Environment variables
    2. .env file
    3. Default values

    Environment variables override .env file values.

    Example:
        >>> settings = get_settings()
        >>> print(settings.openai_api_key)
    """

    # -------------------------------------------------------------------------
    # Model Configuration
    # -------------------------------------------------------------------------
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,  # OPENAI_API_KEY == openai_api_key
        extra="ignore",  # Ignore unknown env vars
    )

    # -------------------------------------------------------------------------
    # API Keys (Required)
    # -------------------------------------------------------------------------
    openai_api_key: str = Field(
        ...,  # Required - no default
        description="OpenAI API key for GPT models",
    )

    # -------------------------------------------------------------------------
    # Model Settings
    # -------------------------------------------------------------------------
    openai_model: str = Field(
        default="gpt-4o-mini",
        description="Default OpenAI model to use",
    )
    openai_temperature: float = Field(
        default=0.1,
        ge=0.0,
        le=2.0,
        description="LLM temperature (lower = more deterministic)",
    )

    # -------------------------------------------------------------------------
    # Database Settings
    # -------------------------------------------------------------------------
    database_url: str = Field(
        default="sqlite:///./codecrew.db",
        description="Database connection URL",
    )

    # -------------------------------------------------------------------------
    # Logging Settings
    # -------------------------------------------------------------------------
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR)",
    )

    # -------------------------------------------------------------------------
    # Agent Settings
    # -------------------------------------------------------------------------
    max_concurrent_agents: int = Field(
        default=4,
        ge=1,
        le=10,
        description="Maximum agents running concurrently",
    )
    agent_timeout_seconds: int = Field(
        default=120,
        ge=10,
        le=600,
        description="Timeout for agent execution",
    )

    # -------------------------------------------------------------------------
    # Project Paths
    # -------------------------------------------------------------------------
    @property
    def project_root(self) -> Path:
        """Get project root directory."""
        return Path(__file__).parent.parent

    @property
    def config_dir(self) -> Path:
        """Get configuration directory."""
        return self.project_root / "config"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance.

    Using @lru_cache ensures we only load settings once.
    This is a common pattern for configuration.

    Returns:
        Settings instance
    """
    return Settings()


def get_agent_config(agent_type: str) -> dict[str, Any]:
    """Get configuration for a specific agent type.

    Args:
        agent_type: Type of agent (analyzer, security, etc.)

    Returns:
        Agent configuration dictionary
    """
    settings = get_settings()

    base_config = {
        "model": settings.openai_model,
        "temperature": settings.openai_temperature,
        "timeout": settings.agent_timeout_seconds,
    }

    # Agent-specific overrides
    agent_configs = {
        "analyzer": {
            **base_config,
            "temperature": 0.1,
        },
        "security": {
            **base_config,
            "temperature": 0.1,
        },
        "reviewer": {
            **base_config,
            "temperature": 0.2,  # Slightly creative for suggestions
        },
        "reporter": {
            **base_config,
            "model": "none",  # Reporter doesn't use LLM
            "timeout": 30,
        },
    }

    return agent_configs.get(agent_type, base_config)
