# CodeCrew - AI-Powered Code Review Pipeline

A multi-agent system for automated code review using LangGraph orchestration, demonstrating modern Python patterns and AI agent architecture.

## Overview

CodeCrew uses multiple specialized AI agents to analyze code from different perspectives:

| Agent | Focus Area |
|-------|------------|
| **Analyzer** | Static analysis, complexity metrics, code smells |
| **Security** | Vulnerability scanning, secrets detection, OWASP checks |
| **Reviewer** | Style, best practices, Pythonic patterns |
| **Reporter** | Consolidates findings into comprehensive reports |

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      ORCHESTRATOR                           │
│           (LangGraph StateGraph Workflow)                   │
└───────────────────────┬─────────────────────────────────────┘
                        │
     ┌──────────────────┼──────────────────┬──────────────────┐
     ▼                  ▼                  ▼                  ▼
┌──────────┐     ┌───────────┐     ┌──────────┐      ┌──────────┐
│ Analyzer │ --> │ Security  │ --> │ Reviewer │ -->  │ Reporter │
│  Agent   │     │   Agent   │     │  Agent   │      │  Agent   │
└──────────┘     └───────────┘     └──────────┘      └──────────┘
```

## Tech Stack

| Technology | Purpose |
|------------|---------|
| **LangGraph** | Multi-agent workflow orchestration |
| **Pydantic v2** | Data validation with computed fields |
| **OpenAI GPT** | LLM-powered code analysis |
| **Typer + Rich** | Beautiful CLI interface |
| **pytest** | Comprehensive testing |

## Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/codecrew.git
cd codecrew

# Install dependencies (using uv)
uv sync

# Or using pip
pip install -e .
```

## Configuration

Create a `.env` file:

```env
OPENAI_API_KEY=sk-your-key-here
OPENAI_MODEL=gpt-4o-mini
LOG_LEVEL=INFO
```

## Usage

### Review a file
```bash
codecrew review src/main.py
```

### Review a directory
```bash
codecrew review-dir src/ --pattern "*.py"
```

### Run demo
```bash
codecrew demo
```

### Check agent status
```bash
codecrew status
```

## Key Features

### Multi-Agent Orchestration
- LangGraph-based workflow with conditional routing
- Shared state with reducers for merging agent outputs
- Parallel-ready architecture

### Comprehensive Code Analysis
- **Complexity detection**: Cyclomatic complexity, deep nesting
- **Security scanning**: SQL injection, hardcoded secrets, command injection
- **Style review**: PEP 8 compliance, Pythonic patterns
- **Health scoring**: 0-100 score based on issue severity

### Modern Python Patterns
- **Pydantic v2**: `computed_field`, `model_validator`, `field_validator`
- **Protocols**: Structural subtyping for agent interfaces
- **ABC + Template Method**: Extensible agent architecture
- **Async/await**: Non-blocking LLM operations

## Project Structure

```
codecrew/
├── src/
│   ├── agents/           # Specialized AI agents
│   │   ├── analyzer.py   # Complexity & code smell detection
│   │   ├── security.py   # Vulnerability scanning
│   │   ├── reviewer.py   # Style & best practices
│   │   └── reporter.py   # Report generation
│   ├── core/             # Core infrastructure
│   │   ├── orchestrator.py  # LangGraph workflow
│   │   ├── protocol.py   # Agent interface & base class
│   │   └── state.py      # Shared state definitions
│   ├── schemas/          # Pydantic models
│   │   └── models.py     # CodeFile, CodeIssue, ReviewResult
│   ├── services/         # Business logic layer
│   ├── cli.py            # Command-line interface
│   └── config.py         # Configuration management
├── tests/                # pytest test suite
├── pyproject.toml        # Project configuration
└── README.md
```

## Development

### Run tests
```bash
pytest tests/ -v
```

### Format code
```bash
ruff format .
ruff check . --fix
```

### Type checking
```bash
mypy src/
```

## Example Output

```
📊 Review Summary
─────────────────────────────
Review ID: review-abc123
Files Reviewed: 3
Total Issues: 8
Health Score: 72.5/100

┌──────────┬────────────────┬──────┬─────────────────────────────┐
│ Severity │ File           │ Line │ Message                     │
├──────────┼────────────────┼──────┼─────────────────────────────┤
│ CRITICAL │ auth.py        │ 42   │ SQL injection vulnerability │
│ HIGH     │ config.py      │ 15   │ Hardcoded API key detected  │
│ MEDIUM   │ utils.py       │ 78   │ Function too complex        │
└──────────┴────────────────┴──────┴─────────────────────────────┘
```

## License

MIT License - see [LICENSE](LICENSE) for details.

---

**Author:** Dibyadyuti Kar
