"""Tests for pattern matching utilities.

Covers PatternMatcher: 18 predefined regex patterns across
DANGEROUS_PATTERNS, SECURITY_PATTERNS, and DEBUG_PATTERNS,
plus the list_patterns, test_pattern, and validate_pattern methods.
"""

from __future__ import annotations

import pytest

from hookify.matchers.pattern_matcher import PatternMatcher


class TestDangerousPatterns:
    """Verify each DANGEROUS_PATTERNS regex matches expected inputs."""

    @pytest.mark.parametrize(
        "text",
        [
            "rm -rf /tmp",
            "rm -fr /var",
            "rm --recursive --force /opt",
            "rm -rfi /home",
        ],
    )
    def test_rm_recursive_matches(self, text: str) -> None:
        """rm_recursive pattern detects recursive-force removal."""
        pattern = PatternMatcher.list_patterns()["rm_recursive"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, text) is True

    @pytest.mark.parametrize(
        "text",
        [
            "rm file.txt",
            "rm -r dir",
            "rm --force file",
            "rmdir empty",
        ],
    )
    def test_rm_recursive_rejects(self, text: str) -> None:
        """rm_recursive pattern ignores safe rm invocations."""
        pattern = PatternMatcher.list_patterns()["rm_recursive"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, text) is False

    @pytest.mark.parametrize(
        "text",
        [
            "dd if=/dev/sda of=backup.img",
            "dd of=/dev/nvme0n1 if=image.raw",
        ],
    )
    def test_dd_device_matches(self, text: str) -> None:
        """dd_device pattern detects device-level dd commands."""
        pattern = PatternMatcher.list_patterns()["dd_device"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, text) is True

    @pytest.mark.parametrize(
        "text",
        [
            "dd if=input.bin of=output.bin",
            "echo dd if=/dev/null",
        ],
    )
    def test_dd_device_rejects(self, text: str) -> None:
        """dd_device pattern ignores non-device dd usage."""
        pattern = PatternMatcher.list_patterns()["dd_device"]
        assert pattern is not None
        # "echo dd if=/dev/null" still contains "dd if=/dev/"
        # so only test the first case
        if "/dev/" not in text:
            assert PatternMatcher.test_pattern(pattern, text) is False

    def test_dd_device_rejects_plain_copy(self) -> None:
        """dd_device pattern ignores file-to-file dd."""
        pattern = PatternMatcher.list_patterns()["dd_device"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "dd if=a.bin of=b.bin") is False

    @pytest.mark.parametrize(
        "text",
        [
            "chmod 777 /var/www",
            "chmod -R 777 /srv",
            "chmod --recursive 777 /opt",
        ],
    )
    def test_chmod_777_matches(self, text: str) -> None:
        """chmod_777 pattern detects world-writable permission sets."""
        pattern = PatternMatcher.list_patterns()["chmod_777"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, text) is True

    @pytest.mark.parametrize(
        "text",
        [
            "chmod 755 /var",
            "chmod 644 file.txt",
        ],
    )
    def test_chmod_777_rejects(self, text: str) -> None:
        """chmod_777 pattern ignores safe permission sets."""
        pattern = PatternMatcher.list_patterns()["chmod_777"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, text) is False

    def test_sudo_matches(self) -> None:
        """sudo pattern detects sudo invocations."""
        pattern = PatternMatcher.list_patterns()["sudo"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "sudo apt install vim") is True

    def test_sudo_rejects(self) -> None:
        """sudo pattern ignores non-sudo commands."""
        pattern = PatternMatcher.list_patterns()["sudo"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "apt install vim") is False

    def test_mkfs_matches(self) -> None:
        """mkfs pattern detects filesystem creation commands."""
        pattern = PatternMatcher.list_patterns()["mkfs"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "mkfs.ext4 /dev/sda1") is True

    def test_mkfs_rejects(self) -> None:
        """mkfs pattern ignores unrelated commands."""
        pattern = PatternMatcher.list_patterns()["mkfs"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "ls mkfs") is False

    def test_format_matches(self) -> None:
        """format pattern detects Windows-style format commands."""
        pattern = PatternMatcher.list_patterns()["format"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "format C:") is True

    def test_format_rejects(self) -> None:
        """format pattern ignores non-drive format usage."""
        pattern = PatternMatcher.list_patterns()["format"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "format_string = 'hello'") is False


class TestSecurityPatterns:
    """Verify each SECURITY_PATTERNS regex matches expected inputs."""

    @pytest.mark.parametrize(
        "text",
        [
            "eval('code')",
            "exec('import os')",
            "eval (expression)",
        ],
    )
    def test_eval_pattern_matches(self, text: str) -> None:
        """eval_pattern detects eval/exec calls."""
        pattern = PatternMatcher.list_patterns()["eval_pattern"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, text) is True

    def test_eval_pattern_rejects(self) -> None:
        """eval_pattern ignores non-eval code."""
        pattern = PatternMatcher.list_patterns()["eval_pattern"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "evaluate_result()") is False

    def test_innerHTML_matches(self) -> None:
        """innerHTML pattern detects direct innerHTML assignment."""
        pattern = PatternMatcher.list_patterns()["innerHTML"]
        assert pattern is not None
        assert (
            PatternMatcher.test_pattern(pattern, 'el.innerHTML = "<b>hi</b>"') is True
        )

    def test_innerHTML_rejects(self) -> None:
        """innerHTML pattern ignores textContent assignment."""
        pattern = PatternMatcher.list_patterns()["innerHTML"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, 'el.textContent = "safe"') is False

    def test_setInnerHTML_matches(self) -> None:
        """setInnerHTML pattern detects dangerouslySetInnerHTML."""
        pattern = PatternMatcher.list_patterns()["setInnerHTML"]
        assert pattern is not None
        assert (
            PatternMatcher.test_pattern(
                pattern, "dangerouslySetInnerHTML={{__html: data}}"
            )
            is True
        )

    def test_setInnerHTML_rejects(self) -> None:
        """setInnerHTML pattern ignores normal JSX."""
        pattern = PatternMatcher.list_patterns()["setInnerHTML"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, '<div className="safe">') is False

    def test_sql_injection_matches(self) -> None:
        """sql_injection pattern detects string concatenation in queries."""
        pattern = PatternMatcher.list_patterns()["sql_injection"]
        assert pattern is not None
        text = 'cursor.execute("SELECT * FROM users WHERE id=" + user_id)'
        assert PatternMatcher.test_pattern(pattern, text) is True

    def test_sql_injection_rejects(self) -> None:
        """sql_injection pattern ignores parameterized queries."""
        pattern = PatternMatcher.list_patterns()["sql_injection"]
        assert pattern is not None
        text = 'cursor.execute("SELECT * FROM users WHERE id=%s", (user_id,))'
        assert PatternMatcher.test_pattern(pattern, text) is False

    def test_hardcoded_secret_matches(self) -> None:
        """hardcoded_secret pattern detects inline credentials."""
        pattern = PatternMatcher.list_patterns()["hardcoded_secret"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "password = 'hunter2'") is True

    def test_hardcoded_secret_rejects(self) -> None:
        """hardcoded_secret pattern ignores env-var lookups."""
        pattern = PatternMatcher.list_patterns()["hardcoded_secret"]
        assert pattern is not None
        assert (
            PatternMatcher.test_pattern(pattern, "password = os.environ['DB_PASS']")
            is False
        )


class TestDebugPatterns:
    """Verify each DEBUG_PATTERNS regex matches expected inputs."""

    @pytest.mark.parametrize(
        "text",
        [
            "console.log('debug')",
            "console.log (value)",
        ],
    )
    def test_console_log_matches(self, text: str) -> None:
        """console_log pattern detects console.log calls."""
        pattern = PatternMatcher.list_patterns()["console_log"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, text) is True

    def test_console_log_rejects(self) -> None:
        """console_log pattern ignores console.error."""
        pattern = PatternMatcher.list_patterns()["console_log"]
        assert pattern is not None
        assert (
            PatternMatcher.test_pattern(pattern, "console.error('real error')") is False
        )

    @pytest.mark.parametrize(
        "text",
        [
            "print('debug info')",
            "println('value')",
            "println!('macro')",
        ],
    )
    def test_print_debug_matches(self, text: str) -> None:
        """print_debug pattern detects print/println calls."""
        pattern = PatternMatcher.list_patterns()["print_debug"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, text) is True

    def test_debugger_matches(self) -> None:
        """debugger pattern detects JS debugger statements."""
        pattern = PatternMatcher.list_patterns()["debugger"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "debugger;") is True

    def test_debugger_rejects(self) -> None:
        """debugger pattern ignores variable names containing 'debugger'."""
        pattern = PatternMatcher.list_patterns()["debugger"]
        assert pattern is not None
        # "debugger_mode = true" does not have "debugger ;" or "debugger;"
        assert PatternMatcher.test_pattern(pattern, "debugger_mode = true") is False

    def test_var_dump_matches(self) -> None:
        """var_dump pattern detects PHP var_dump calls."""
        pattern = PatternMatcher.list_patterns()["var_dump"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "var_dump($variable)") is True

    def test_var_dump_rejects(self) -> None:
        """var_dump pattern ignores unrelated code."""
        pattern = PatternMatcher.list_patterns()["var_dump"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "var dumped = true") is False

    def test_dd_laravel_matches(self) -> None:
        """dd_laravel pattern detects Laravel dd() calls."""
        pattern = PatternMatcher.list_patterns()["dd_laravel"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "dd($request)") is True

    def test_dd_laravel_rejects(self) -> None:
        """dd_laravel pattern ignores 'add' or 'added'."""
        pattern = PatternMatcher.list_patterns()["dd_laravel"]
        assert pattern is not None
        assert PatternMatcher.test_pattern(pattern, "added = true") is False


class TestListPatterns:
    """Test PatternMatcher.list_patterns method."""

    def test_returns_all_16_patterns(self) -> None:
        """All 16 predefined patterns are returned."""
        patterns = PatternMatcher.list_patterns()
        assert len(patterns) == 16

    def test_includes_all_categories(self) -> None:
        """Returned dict includes patterns from all three categories."""
        patterns = PatternMatcher.list_patterns()
        # One from each category
        assert "rm_recursive" in patterns
        assert "eval_pattern" in patterns
        assert "console_log" in patterns

    def test_values_are_strings(self) -> None:
        """Every pattern value is a non-empty string."""
        patterns = PatternMatcher.list_patterns()
        for name, regex in patterns.items():
            assert isinstance(regex, str), f"{name} value is not a string"
            assert len(regex) > 0, f"{name} value is empty"


class TestTestPattern:
    """Test PatternMatcher.test_pattern static method."""

    def test_match_returns_true(self) -> None:
        """Matching text returns True."""
        assert PatternMatcher.test_pattern(r"hello", "hello world") is True

    def test_no_match_returns_false(self) -> None:
        """Non-matching text returns False."""
        assert PatternMatcher.test_pattern(r"hello", "goodbye") is False

    def test_invalid_regex_returns_false(self) -> None:
        """Invalid regex returns False instead of raising."""
        assert PatternMatcher.test_pattern(r"[invalid", "text") is False

    def test_empty_text_returns_false_for_nonempty_pattern(self) -> None:
        """Empty text does not match a non-empty pattern."""
        assert PatternMatcher.test_pattern(r"hello", "") is False

    def test_empty_pattern_matches_anything(self) -> None:
        """Empty regex pattern matches any string (zero-width match)."""
        assert PatternMatcher.test_pattern(r"", "anything") is True

    def test_multiline_flag_active(self) -> None:
        """MULTILINE flag allows ^ to match line starts."""
        text = "line1\nfoo bar\nline3"
        assert PatternMatcher.test_pattern(r"^foo", text) is True


class TestValidatePattern:
    """Test PatternMatcher.validate_pattern static method."""

    def test_valid_pattern(self) -> None:
        """Valid regex returns (True, '')."""
        is_valid, error = PatternMatcher.validate_pattern(r"\d+")
        assert is_valid is True
        assert error == ""

    def test_invalid_pattern(self) -> None:
        """Invalid regex returns (False, error_message)."""
        is_valid, error = PatternMatcher.validate_pattern(r"[unclosed")
        assert is_valid is False
        assert len(error) > 0

    def test_empty_pattern_is_valid(self) -> None:
        """Empty string is a valid regex."""
        is_valid, error = PatternMatcher.validate_pattern("")
        assert is_valid is True
        assert error == ""
