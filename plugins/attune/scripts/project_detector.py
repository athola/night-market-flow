"""Detect and validate project types."""

from __future__ import annotations

import argparse
from pathlib import Path


class ProjectDetector:
    """Detect project type and existing configurations."""

    def __init__(self, project_path: Path):
        """Initialize detector for a project path.

        Args:
            project_path: Path to project directory

        """
        self.project_path = Path(project_path)

    def detect_language(self) -> str | None:
        """Detect primary language of the project.

        Returns:
            Language name ("python", "rust", "typescript") or None

        """
        # Python indicators
        python_files = [
            "pyproject.toml",
            "setup.py",
            "requirements.txt",
            "Pipfile",
        ]

        # Rust indicators
        rust_files = ["Cargo.toml", "Cargo.lock"]

        # Check for language-specific files
        if any((self.project_path / f).exists() for f in python_files):
            return "python"

        if any((self.project_path / f).exists() for f in rust_files):
            return "rust"

        # A package.json alone may be plain JavaScript, so tsconfig.json decides.
        if (self.project_path / "tsconfig.json").exists():
            return "typescript"

        # Check for source files with a single directory walk
        src_path = self.project_path / "src"
        if src_path.exists():
            suffixes: set = set()
            for f in src_path.rglob("*"):
                if f.is_file():
                    suffixes.add(f.suffix)

            if ".py" in suffixes:
                return "python"
            if ".rs" in suffixes:
                return "rust"
            if ".ts" in suffixes or ".tsx" in suffixes:
                return "typescript"

        return None

    def check_git_initialized(self) -> bool:
        """Check if git repository is initialized.

        Returns:
            True if .git directory exists

        """
        return (self.project_path / ".git").exists()

    def check_existing_files(self) -> dict[str, bool]:
        """Check which configuration files already exist.

        Returns:
            Dictionary mapping file names to existence status

        """
        files_to_check = [
            ".gitignore",
            "Makefile",
            ".pre-commit-config.yaml",
            "pyproject.toml",
            "Cargo.toml",
            "package.json",
            ".github/workflows/test.yml",
            ".github/workflows/lint.yml",
            ".github/workflows/typecheck.yml",
        ]

        return {
            filename: (self.project_path / filename).exists()
            for filename in files_to_check
        }

    def get_missing_configurations(self, language: str) -> list[str]:
        """Get list of missing configuration files for a language.

        Args:
            language: Target language ("python", "rust", "typescript")

        Returns:
            List of missing configuration file names

        """
        language_configs = {
            "python": [
                ".gitignore",
                "pyproject.toml",
                "Makefile",
                ".pre-commit-config.yaml",
                ".github/workflows/test.yml",
                ".github/workflows/lint.yml",
                ".github/workflows/typecheck.yml",
            ],
            "rust": [
                ".gitignore",
                "Cargo.toml",
                "Makefile",
                ".github/workflows/ci.yml",
            ],
            "typescript": [
                ".gitignore",
                "package.json",
                "tsconfig.json",
                ".github/workflows/test.yml",
                ".github/workflows/lint.yml",
            ],
        }

        required_files = language_configs.get(language, [])
        return [f for f in required_files if not (self.project_path / f).exists()]


def main() -> None:
    """Print a project's language and which configuration files it has."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("project", nargs="?", type=Path, default=Path())
    project = parser.parse_args().project.resolve()
    if not project.is_dir():
        parser.error(f"not a directory: {project}")

    detector = ProjectDetector(project)
    language = detector.detect_language()
    print(f"Project: {project.name} ({language or 'language not detected'})")
    for name, exists in detector.check_existing_files().items():
        if exists:
            print(f"present: {name}")
    for name in detector.get_missing_configurations(language) if language else []:
        print(f"missing: {name}")


if __name__ == "__main__":
    main()
