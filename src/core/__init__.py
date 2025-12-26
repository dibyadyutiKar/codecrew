"""
Core package - Agent infrastructure and orchestration.

This package contains:
- BaseAgent: Abstract base class for all agents
- AgentProtocol: Protocol (interface) definition
- Orchestrator: Coordinates multiple agents using LangGraph
- State: Shared state between agents
"""

from .protocol import AgentProtocol, BaseAgent, AgentConfig
from .state import AgentState, ReviewState

__all__ = [
    "AgentProtocol",
    "BaseAgent",
    "AgentConfig",
    "AgentState",
    "ReviewState",
]
