"""
Review Service - High-level code review operations.

This service provides a clean API for code review operations,
handling file loading, orchestration, and result persistence.

Service Layer Pattern:
- Orchestrates multiple components
- Handles business logic
- Provides clean API for callers (CLI, API, etc.)

Author: Dibyadyuti Kar
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from ..core.orchestrator import Orchestrator
from ..schemas import CodeFile, ReviewResult

logger = logging.getLogger(__name__)


class ReviewService:
    """Service for managing code reviews.

    This class provides high-level operations for:
    - Loading files from disk
    - Running reviews via orchestrator
    - Saving results
    - Querying review history

    Example:
        >>> service = ReviewService()
        >>> result = await service.review_file("main.py")
        >>> print(result.health_score)
    """

    def __init__(self):
        """Initialize the review service."""
        self.orchestrator = Orchestrator()
        self._review_history: list[ReviewResult] = []

    async def review_file(self, file_path: str | Path) -> ReviewResult:
        """Review a single file.

        Args:
            file_path: Path to the file to review

        Returns:
            ReviewResult with findings

        Raises:
            FileNotFoundError: If file doesn't exist
            ValueError: If file is empty
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {path}")

        content = path.read_text(encoding="utf-8")

        if not content.strip():
            raise ValueError(f"File is empty: {path}")

        code_file = self._create_code_file(path, content)
        result = await self.orchestrator.review_code([code_file])

        self._review_history.append(result)
        logger.info(f"Reviewed {path}: {result.total_issues} issues")

        return result

    async def review_directory(
        self,
        directory: str | Path,
        pattern: str = "*.py",
        recursive: bool = True,
    ) -> ReviewResult:
        """Review all matching files in a directory.

        Args:
            directory: Directory to scan
            pattern: Glob pattern for files
            recursive: Whether to search subdirectories

        Returns:
            Consolidated ReviewResult
        """
        dir_path = Path(directory)

        if recursive:
            files = list(dir_path.rglob(pattern))
        else:
            files = list(dir_path.glob(pattern))

        if not files:
            raise ValueError(f"No files matching '{pattern}' in {directory}")

        code_files = []
        for file in files:
            try:
                content = file.read_text(encoding="utf-8")
                if content.strip():
                    code_files.append(self._create_code_file(file, content))
            except Exception as e:
                logger.warning(f"Skipping {file}: {e}")

        if not code_files:
            raise ValueError("No valid files to review")

        result = await self.orchestrator.review_code(code_files)
        self._review_history.append(result)

        return result

    async def review_content(
        self,
        content: str,
        filename: str = "code.py",
    ) -> ReviewResult:
        """Review code content directly (without file).

        Useful for API or testing.

        Args:
            content: Code content to review
            filename: Virtual filename for context

        Returns:
            ReviewResult
        """
        code_file = CodeFile(
            path=filename,
            content=content,
            language=self._detect_language(filename),
        )

        return await self.orchestrator.review_code([code_file])

    def _create_code_file(self, path: Path, content: str) -> CodeFile:
        """Create a CodeFile from path and content."""
        return CodeFile(
            path=str(path),
            content=content,
            language=self._detect_language(str(path)),
        )

    def _detect_language(self, filename: str) -> str:
        """Detect programming language from filename."""
        ext_map = {
            ".py": "python",
            ".js": "javascript",
            ".ts": "typescript",
            ".java": "java",
            ".go": "go",
            ".rs": "rust",
            ".rb": "ruby",
            ".cpp": "cpp",
            ".c": "c",
        }

        for ext, lang in ext_map.items():
            if filename.endswith(ext):
                return lang

        return "python"

    def get_history(self) -> list[ReviewResult]:
        """Get review history for this session.

        Returns:
            List of past ReviewResults
        """
        return self._review_history.copy()

    def get_statistics(self) -> dict[str, Any]:
        """Get aggregate statistics for all reviews.

        Returns:
            Dictionary with statistics
        """
        if not self._review_history:
            return {
                "total_reviews": 0,
                "total_files": 0,
                "total_issues": 0,
                "average_health_score": 0,
            }

        total_files = sum(r.files_reviewed for r in self._review_history)
        total_issues = sum(r.total_issues for r in self._review_history)
        avg_health = sum(r.health_score for r in self._review_history) / len(self._review_history)

        return {
            "total_reviews": len(self._review_history),
            "total_files": total_files,
            "total_issues": total_issues,
            "average_health_score": round(avg_health, 1),
        }
