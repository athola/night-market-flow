"""Unit tests for the makefile review skill.

Tests build system analysis, makefile optimization,
and dependency management validation.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import Mock

import pytest

# Import the skill we're testing
from pensive.skills.makefile_review import MakefileReviewSkill


class TestMakefileReviewSkill:
    """Test suite for MakefileReviewSkill business logic."""

    def setup_method(self) -> None:
        """Set up test fixtures before each test."""
        self.skill = MakefileReviewSkill()
        self.mock_context = Mock()
        self.mock_context.repo_path = Path(tempfile.gettempdir()) / "test_repo"
        self.mock_context.working_dir = Path(tempfile.gettempdir()) / "test_repo"

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_analyzes_dependency_management(self, mock_skill_context) -> None:
        """Given makefile deps, skill checks dependency correctness."""
        # Arrange
        dependency_makefile = """
CC = gcc
CFLAGS = -Wall -Wextra -O2

# Bad: Missing automatic dependencies
main: main.c utils.c
	$(CC) $(CFLAGS) -o main main.c utils.c

# Bad: Manual dependency listing is error-prone
utils.o: utils.c utils.h
	$(CC) $(CFLAGS) -c utils.c

main.o: main.c main.h utils.h common.h
	$(CC) $(CFLAGS) -c main.c

# Bad: Missing dependencies on header files
parser.o: parser.c
	$(CC) $(CFLAGS) -c parser.c

# Good: Using automatic dependency generation
%.o: %.c
	$(CC) $(CFLAGS) -MMD -MF $@.d -c $<
	@mv $@.d $*.d

# Include dependency files
-include $(wildcard *.d)

# Bad: Circular dependency
debug: test
	$(MAKE) test

test: debug
	./test_runner

# Bad: Missing intermediate file declaration
format_code:
	astyle *.c *.h
	git add *.c *.h
        """

        mock_skill_context.get_file_content.return_value = dependency_makefile

        # Act
        dependency_analysis = self.skill.analyze_dependencies(mock_skill_context)

        # Assert
        assert "missing_dependencies" in dependency_analysis
        assert "circular_dependencies" in dependency_analysis
        assert "automatic_dependencies" in dependency_analysis
        assert "header_dependencies" in dependency_analysis
        assert len(dependency_analysis["missing_dependencies"]) >= 2

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_detects_performance_issues(self, mock_skill_context) -> None:
        """Given makefile, skill identifies performance bottlenecks."""
        # Arrange
        performance_makefile = """
# Bad: No parallel execution
all: build1 build2 build3 build4 build5

build1:
	gcc -o program1 program1.c
build2:
	gcc -o program2 program2.c
build3:
	gcc -o program3 program3.c
build4:
	gcc -o program4 program4.c
build5:
	gcc -o program5 program5.c

# Bad: Sequential compilation
build_lib: source1.o source2.o source3.o source4.o source5.o
	ar rcs lib.a *.o

source1.o: source1.c
	gcc -c source1.c
source2.o: source2.c
	gcc -c source2.c
source3.o: source3.c
	gcc -c source3.c
source4.o: source4.c
	gcc -c source4.c
source5.o: source5.c
	gcc -c source5.c

# Bad: Unnecessary rebuilds
timestamp:
	date > timestamp.txt

all_with_timestamp: timestamp build
	@echo "Build completed"

# Bad: Inefficient file operations
backup:
	cp -r src/ backup/src/
	cp -r include/ backup/include/
	cp -r tests/ backup/tests/
	tar czf backup.tar.gz backup/

# Good: Parallel execution support
.PHONY: all
all: $(PROGRAMS)

# Bad: Missing -j flag optimization
        """

        mock_skill_context.get_file_content.return_value = performance_makefile

        # Act
        performance_analysis = self.skill.analyze_performance(mock_skill_context)

        # Assert
        assert "parallelization_issues" in performance_analysis
        assert "unnecessary_rebuilds" in performance_analysis
        assert "inefficient_operations" in performance_analysis
        assert "file_operations" in performance_analysis
        assert len(performance_analysis["parallelization_issues"]) >= 2
