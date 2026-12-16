"""Tests for skills auditing functionality."""

import json

import pytest

from abstract.skills_eval import SkillsAuditor

# Test constants
EXPECTED_TOTAL_SKILLS = 3
WELL_STRUCTURED_MIN_SCORE = 80
NEEDS_IMPROVEMENT_MAX_SCORE = 70
MAX_SCORE = 100


class TestSkillsAuditor:
    """Test cases for SkillsAuditor."""

    @pytest.fixture
    def sample_skills_dir(self, tmp_path):
        """Create a temporary directory with multiple skill files."""
        skills_data = {
            "well-structured-skill": """---
name: well-structured-skill
description: A properly structured skill
category: testing
dependencies: []
---

# Well Structured Skill

## Overview
This skill follows best practices.

## Quick Start
Use it by running the command.

## Detailed Resources
More information available.
""",
            "needs-improvement-skill": """---
name: needs-improvement-skill
---

# Needs Improvement Skill

This skill needs work on structure and completeness.
""",
            # Repeat enough that the body clears the ``token_acceptable``
            # threshold (2500) under any estimator -- the char-ratio
            # heuristic AND leyline's tiktoken-backed estimator, which
            # compresses repeated text.  A borderline size made this test
            # depend on which estimator happened to be installed.
            "large-skill": """---
name: large-skill
description: A very large skill
category: detailed
---

# Large Skill

"""
            + "This skill has a lot of content that makes it hard to manage "
            "effectively. " * 400,
        }

        for skill_name, content in skills_data.items():
            skill_dir = tmp_path / skill_name
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(content)

        return tmp_path

    def test_auditor_initialization(self, sample_skills_dir) -> None:
        """Test auditor initializes correctly."""
        auditor = SkillsAuditor(sample_skills_dir)
        assert auditor.skills_dir == sample_skills_dir
        assert len(auditor.skill_files) == EXPECTED_TOTAL_SKILLS

    def test_discover_skills(self, sample_skills_dir) -> None:
        """Test skill discovery."""
        auditor = SkillsAuditor(sample_skills_dir)
        discovered_skills = auditor.discover_skills()

        assert len(discovered_skills) == EXPECTED_TOTAL_SKILLS
        # discover_skills returns a list of skill names (strings), not dictionaries
        assert "well-structured-skill" in discovered_skills
        assert "needs-improvement-skill" in discovered_skills
        assert "large-skill" in discovered_skills

    def test_audit_all_skills(self, sample_skills_dir) -> None:
        """Test detailed auditing of all skills."""
        auditor = SkillsAuditor(sample_skills_dir)
        audit_results = auditor.audit_all_skills()

        assert "total_skills" in audit_results
        assert "skill_metrics" in audit_results
        assert audit_results["total_skills"] == EXPECTED_TOTAL_SKILLS
        assert len(audit_results["skill_metrics"]) == EXPECTED_TOTAL_SKILLS

    def test_generate_audit_report(self, sample_skills_dir) -> None:
        """Test detailed audit report generation."""
        auditor = SkillsAuditor(sample_skills_dir)
        audit_results = auditor.audit_all_skills()
        report = auditor.generate_report(audit_results)

        assert "Skills Audit Report" in report
        assert "Total Skills" in report
        assert "Summary" in report
        assert "well-structured-skill" in report
        assert "needs-improvement-skill" in report

    def test_calculate_overall_metrics(self, sample_skills_dir) -> None:
        """Test calculation of overall audit metrics."""
        auditor = SkillsAuditor(sample_skills_dir)
        audit_results = auditor.audit_all_skills()

        summary = audit_results["summary"]
        assert "average_completeness" in summary
        assert "average_structure" in summary
        assert "average_overall" in summary
        assert "skills_needing_improvement" in summary
        assert "high_priority_issues" in summary

        # Metrics should be in valid ranges
        assert 0 <= summary["average_completeness"] <= MAX_SCORE
        assert 0 <= summary["average_structure"] <= MAX_SCORE
        assert 0 <= summary["average_overall"] <= MAX_SCORE

    def test_export_audit_results(self, sample_skills_dir, tmp_path) -> None:
        """Test exporting audit results to file."""
        auditor = SkillsAuditor(sample_skills_dir)
        audit_results = auditor.audit_all_skills()

        export_file = tmp_path / "audit_results.json"
        auditor.export_results(audit_results, export_file)

        assert export_file.exists()

        # Verify exported data
        with open(export_file) as f:
            exported_data = json.load(f)

        assert "total_skills" in exported_data
        assert exported_data["total_skills"] == EXPECTED_TOTAL_SKILLS
        assert "skills" in exported_data
        assert "summary" in exported_data

    def test_track_improvement_over_time(self, tmp_path) -> None:
        """Test tracking skill improvements across multiple audits."""
        # Create initial audit
        initial_skills_dir = tmp_path / "initial"
        initial_skills_dir.mkdir()

        skill_dir = initial_skills_dir / "improving-skill"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text("""---
name: improving-skill
---

# Improving Skill
Basic content.
""")

        auditor = SkillsAuditor(initial_skills_dir)
        initial_audit = auditor.audit_all_skills()

        # Simulate improvement
        improved_content = """---
name: improving-skill
description: Improved skill
category: testing
---

# Improving Skill

## Overview
This skill has been improved.

## Quick Start
Usage instructions.

## Detailed Resources
More details.
"""
        (skill_dir / "SKILL.md").write_text(improved_content)

        improved_audit = auditor.audit_all_skills()

        # Overall scores should improve
        initial_score = next(s["overall_score"] for s in initial_audit["skills"])
        improved_score = next(s["overall_score"] for s in improved_audit["skills"])
        assert improved_score > initial_score
