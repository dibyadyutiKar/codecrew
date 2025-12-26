#!/usr/bin/env python3
"""
CodeCrew CLI - Command-line interface for code review.

This module provides a beautiful CLI using Typer and Rich.

Key Libraries:
- Typer: Modern CLI framework (by FastAPI author)
- Rich: Beautiful terminal formatting

Commands:
- codecrew review <file>: Review a single file
- codecrew review-dir <dir>: Review all files in directory
- codecrew status: Show agent status

Reference:
- Typer: https://typer.tiangolo.com/
- Rich: https://rich.readthedocs.io/

Author: Dibyadyuti Kar
"""

import asyncio
import sys
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.syntax import Syntax
from rich.table import Table

from .core.orchestrator import Orchestrator
from .schemas import CodeFile, IssueSeverity

# =============================================================================
# CLI APP SETUP
# =============================================================================

# Create Typer app
# Typer is like Click but with type hints
app = typer.Typer(
    name="codecrew",
    help="AI-powered code review pipeline",
    add_completion=False,  # Disable shell completion for simplicity
)

# Rich console for beautiful output
console = Console()


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def load_file(path: Path) -> CodeFile:
    """Load a file and create CodeFile object.

    Args:
        path: Path to the file

    Returns:
        CodeFile with content loaded
    """
    content = path.read_text(encoding="utf-8")

    # Detect language from extension
    language_map = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".java": "java",
        ".go": "go",
    }

    language = language_map.get(path.suffix, "python")

    return CodeFile(
        path=str(path),
        content=content,
        language=language,
    )


def print_result_summary(result) -> None:
    """Print a summary of the review result.

    Uses Rich for beautiful formatting.

    Args:
        result: ReviewResult from orchestrator
    """
    # Health score color
    if result.health_score >= 80:
        health_color = "green"
    elif result.health_score >= 60:
        health_color = "yellow"
    else:
        health_color = "red"

    # Summary panel
    summary = Panel(
        f"""[bold]Review ID:[/bold] {result.review_id}
[bold]Files Reviewed:[/bold] {result.files_reviewed}
[bold]Total Issues:[/bold] {result.total_issues}
[bold]Health Score:[/bold] [{health_color}]{result.health_score:.1f}/100[/{health_color}]
""",
        title="📊 Review Summary",
        border_style="blue",
    )
    console.print(summary)


def print_issues_table(result) -> None:
    """Print issues in a formatted table.

    Args:
        result: ReviewResult with issues
    """
    if not result.all_issues:
        console.print("[green]✅ No issues found![/green]")
        return

    # Create table
    table = Table(title="Issues Found", show_lines=True)
    table.add_column("Severity", style="bold", width=10)
    table.add_column("File", width=30)
    table.add_column("Line", width=6)
    table.add_column("Message", width=50)

    # Severity colors
    severity_styles = {
        IssueSeverity.CRITICAL: "red bold",
        IssueSeverity.HIGH: "red",
        IssueSeverity.MEDIUM: "yellow",
        IssueSeverity.LOW: "green",
        IssueSeverity.INFO: "blue",
    }

    for issue in result.all_issues[:20]:  # Limit to 20 for display
        style = severity_styles.get(issue.severity, "white")
        table.add_row(
            f"[{style}]{issue.severity.value.upper()}[/{style}]",
            issue.file_path,
            str(issue.line_number) if issue.line_number else "-",
            issue.message[:50] + "..." if len(issue.message) > 50 else issue.message,
        )

    console.print(table)

    if len(result.all_issues) > 20:
        console.print(f"\n[dim]...and {len(result.all_issues) - 20} more issues[/dim]")


# =============================================================================
# CLI COMMANDS
# =============================================================================

@app.command()
def review(
    file_path: Path = typer.Argument(
        ...,
        help="Path to the file to review",
        exists=True,
        file_okay=True,
        dir_okay=False,
    ),
    output: Optional[str] = typer.Option(
        None,
        "--output", "-o",
        help="Output format: console, markdown, json",
    ),
    save: Optional[Path] = typer.Option(
        None,
        "--save", "-s",
        help="Save report to file",
    ),
) -> None:
    """Review a single code file.

    Example:
        codecrew review src/main.py
        codecrew review src/main.py --output markdown --save report.md
    """
    console.print(f"\n🔍 [bold]Reviewing:[/bold] {file_path}\n")

    # Load the file
    try:
        code_file = load_file(file_path)
    except Exception as e:
        console.print(f"[red]Error loading file: {e}[/red]")
        raise typer.Exit(1)

    # Show progress while reviewing
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Running code review...", total=None)

        # Run the review
        orchestrator = Orchestrator()
        result = asyncio.run(orchestrator.review_code([code_file]))

        progress.update(task, completed=True)

    # Print results
    print_result_summary(result)
    print_issues_table(result)

    # Handle output format
    if output == "markdown" or (save and str(save).endswith(".md")):
        from .agents.reporter import ReporterAgent
        reporter = ReporterAgent.create_default()
        markdown = reporter.format_markdown(result)

        if save:
            save.write_text(markdown)
            console.print(f"\n[green]Report saved to {save}[/green]")
        else:
            console.print("\n" + markdown)

    elif output == "json":
        import json
        json_output = result.model_dump_json(indent=2)

        if save:
            save.write_text(json_output)
            console.print(f"\n[green]Report saved to {save}[/green]")
        else:
            console.print(json_output)


@app.command()
def review_dir(
    directory: Path = typer.Argument(
        ...,
        help="Directory to review",
        exists=True,
        file_okay=False,
        dir_okay=True,
    ),
    pattern: str = typer.Option(
        "*.py",
        "--pattern", "-p",
        help="File pattern to match (e.g., '*.py', '*.js')",
    ),
    recursive: bool = typer.Option(
        True,
        "--recursive/--no-recursive", "-r/-R",
        help="Search recursively",
    ),
) -> None:
    """Review all matching files in a directory.

    Example:
        codecrew review-dir src/ --pattern "*.py"
        codecrew review-dir . --pattern "*.js" --no-recursive
    """
    # Find matching files
    if recursive:
        files = list(directory.rglob(pattern))
    else:
        files = list(directory.glob(pattern))

    if not files:
        console.print(f"[yellow]No files matching '{pattern}' found[/yellow]")
        raise typer.Exit(0)

    console.print(f"\n🔍 [bold]Found {len(files)} files to review[/bold]\n")

    # Load all files
    code_files = []
    for f in files:
        try:
            code_files.append(load_file(f))
        except Exception as e:
            console.print(f"[yellow]Skipping {f}: {e}[/yellow]")

    if not code_files:
        console.print("[red]No valid files to review[/red]")
        raise typer.Exit(1)

    # Run review with progress
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task(
            f"Reviewing {len(code_files)} files...",
            total=None,
        )

        orchestrator = Orchestrator()
        result = asyncio.run(orchestrator.review_code(code_files))

        progress.update(task, completed=True)

    # Print results
    print_result_summary(result)
    print_issues_table(result)


@app.command()
def status() -> None:
    """Show status of all agents.

    Example:
        codecrew status
    """
    console.print("\n📊 [bold]Agent Status[/bold]\n")

    orchestrator = Orchestrator()
    agent_status = orchestrator.get_agent_status()

    table = Table(title="Agents")
    table.add_column("Agent", style="bold")
    table.add_column("Type")
    table.add_column("Status")
    table.add_column("Model")

    for name, status in agent_status.items():
        health = "[green]Healthy[/green]" if status["healthy"] else "[red]Unhealthy[/red]"
        table.add_row(
            status["name"],
            status["agent_type"],
            health,
            status["model"],
        )

    console.print(table)


@app.command()
def demo() -> None:
    """Run a demo review on sample code.

    Example:
        codecrew demo
    """
    console.print("\n🎮 [bold]Running Demo Review[/bold]\n")

    # Sample code with intentional issues
    sample_code = '''
def process_user_data(user_input):
    # TODO: Add input validation
    query = "SELECT * FROM users WHERE id = " + user_input  # SQL injection!

    password = "admin123"  # Hardcoded password!

    result = []
    for i in range(len(data)):  # Should use enumerate
        if data[i] != None:  # Should use 'is not None'
            result.append(data[i])

    return result


class UserManager:
    def __init__(self):
        self.api_key = "sk-1234567890abcdef"  # Exposed API key!

    def get_user(self, id):
        # Missing docstring
        pass
'''

    code_file = CodeFile(
        path="demo/sample.py",
        content=sample_code,
        language="python",
    )

    # Show the sample code
    console.print(Panel(
        Syntax(sample_code, "python", theme="monokai", line_numbers=True),
        title="Sample Code (with intentional issues)",
        border_style="blue",
    ))

    # Run review
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Analyzing sample code...", total=None)

        orchestrator = Orchestrator()
        result = asyncio.run(orchestrator.review_code([code_file]))

        progress.update(task, completed=True)

    console.print("\n")
    print_result_summary(result)
    print_issues_table(result)


# =============================================================================
# ENTRY POINTS
# =============================================================================

def main() -> None:
    """Main entry point for CLI."""
    app()


def review_command() -> None:
    """Entry point for 'review' command shortcut."""
    # If called directly, run review on first argument
    if len(sys.argv) > 1:
        sys.argv = ["codecrew", "review"] + sys.argv[1:]
    app()


if __name__ == "__main__":
    main()
