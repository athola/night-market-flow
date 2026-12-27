"""The Antigravity CLI contract, as measured on agy 1.6.4 on 2026-12-27.

``agy -p`` with no flags edits files and runs commands unasked, so most
of this file pins the flags that stop it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

from delegation_executor import Delegator  # noqa: E402 - sys.path set above
from delegation_services import SERVICES, ServiceConfig  # noqa: E402 - see above
from delegation_setup import _probe_version as probe_version  # noqa: E402 - see above
from delegation_verify import verify_service  # noqa: E402 - sys.path set above

AGY = SERVICES["antigravity"]
WRITERS = {"write_file(*)", "command(*)", "mcp(*)", "execute_url(*)"}


@pytest.fixture
def delegator(tmp_path: Path) -> Delegator:
    """Build a delegator that writes no log to the user's home."""
    return Delegator(config_dir=tmp_path)


def _settings(argv: list[str]) -> dict:
    return json.loads(argv[argv.index("--settings") + 1])


class TestReadOnlyUnlessNamed:
    """Every route that names no mode gets the enforced read-only run."""

    def test_a_bare_call_denies_every_tool_that_writes_or_runs(self, delegator) -> None:
        """Given no options, then deny rules go out rather than plan mode.

        Plan mode is an instruction to the model. A deny rule outranks
        every mode and every saved allow rule.
        """
        argv = delegator.build_command("antigravity", "review this")

        assert set(_settings(argv)["permissions"]["deny"]) >= WRITERS
        assert "plan" not in argv
        # Without this a read-only run read a file in the home directory
        # and sent it (measured 2026-12-27).
        assert _settings(argv)["allowNonWorkspaceAccess"] is False
        assert "accept-edits" not in argv

    @pytest.mark.parametrize(
        "requirements", [{}, {"code_execution": True}, {"read_only": True}]
    )
    def test_the_chain_never_sends_it_a_writing_run(
        self, delegator, requirements
    ) -> None:
        """Given automatic selection, then the spawned argv holds the deny rules."""
        answer = json.dumps({"status": "SUCCESS", "response": "ok"})
        done = SimpleNamespace(returncode=0, stdout=answer, stderr="")
        spawned = []

        def run(cmd, **_kwargs):
            spawned.append(cmd)
            return done

        delegator.services = {"antigravity": AGY}
        with patch("subprocess.run", side_effect=run):
            result = delegator.smart_delegate(
                "go", requirements={"antigravity_available": True, **requirements}
            )

        launched = [cmd for cmd in spawned if cmd[0] == "agy"]
        assert result.success
        assert result.stdout == "ok"
        assert len(launched) == 1
        assert set(_settings(launched[0])["permissions"]["deny"]) >= WRITERS

    def test_write_is_sandboxed_and_stays_in_the_workspace(self, delegator) -> None:
        """Given an explicit write, then edits are accepted and home is not open."""
        argv = delegator.build_command(
            "antigravity", "fix it", options={"access": "write"}
        )

        assert argv[argv.index("--mode") + 1] == "accept-edits"
        assert "--sandbox" in argv
        assert _settings(argv) == {"allowNonWorkspaceAccess": False}

    def test_nothing_skips_permissions(self) -> None:
        """Given every declared flag, then none turns the permission check off."""
        declared = [*AGY.subcommand, *AGY.read_only_args, *AGY.write_args]
        assert not [flag for flag in declared if "dangerous" in flag]


class TestPromptDelivery:
    """The prompt arrives as text, whatever it starts with."""

    def test_slash_commands_are_off(self, delegator) -> None:
        """Given "/usage ...", then it is not run as agy's own command."""
        argv = delegator.build_command("antigravity", "/usage of this function")

        assert "--disable-slash-commands" in argv
        assert argv[-2:] == ["-p", "/usage of this function"]

    def test_a_dash_leading_prompt_is_attached(self, delegator) -> None:
        """Given "--help", then it is a prompt and not a flag."""
        argv = delegator.build_command("antigravity", "--help")
        assert argv[-1] == "--print=--help"

    def test_file_context_is_inlined(self, delegator, tmp_path) -> None:
        """Given a file, then its text is sent: print mode leaves @path as is."""
        source = tmp_path / "a.py"
        source.write_text("MARKER = 1\n")

        argv = delegator.build_command("antigravity", "read", files=[str(source)])

        assert "MARKER = 1" in argv[-1]


class TestTimeout:
    """The CLI stops itself first, so its report survives."""

    @pytest.mark.parametrize(("ours", "theirs"), [(300, "290s"), (5, "1s")])
    def test_its_own_limit_is_shorter_than_ours(self, delegator, ours, theirs) -> None:
        """Given our timeout, then agy reports partial text and a session id."""
        argv = delegator.build_command("antigravity", "go", options={"timeout": ours})
        assert argv[argv.index("--print-timeout") + 1] == theirs

    def test_execute_passes_its_timeout_down(self, delegator) -> None:
        """Given execute(timeout=60), then the flag is derived from it."""
        done = SimpleNamespace(returncode=0, stdout="", stderr="")
        with patch("subprocess.run", return_value=done) as spawned:
            delegator.execute("antigravity", "go", timeout=60)

        argv = next(c.args[0] for c in spawned.call_args_list if c.args[0][0] == "agy")
        assert argv[argv.index("--print-timeout") + 1] == "50s"

    def test_other_providers_get_no_such_flag(self, delegator) -> None:
        """Given a CLI that declares none, then its argv is unchanged."""
        argv = delegator.build_command("gemini", "go", options={"timeout": 60})
        assert argv == ["gemini", "-p", "go"]


class TestMinimumVersion:
    """An older CLI is refused before it is asked a question it bills for."""

    @staticmethod
    def _verify(version: str) -> tuple[bool, list[str], list[list[str]]]:
        asked = []

        def run(cmd, **_kwargs):
            asked.append(cmd[1:])
            return SimpleNamespace(returncode=0, stdout=version, stderr="")

        with (
            patch("shutil.which", return_value="/bin/agy"),
            patch("subprocess.run", side_effect=run),
        ):
            ok, issues = verify_service(AGY)
        return ok, issues, asked

    @pytest.mark.parametrize("version", ["1.5.28", "1.6.4\n", "agy 1.10.0", "2.0"])
    def test_a_new_enough_version_reaches_the_login_check(self, version) -> None:
        """Given the floor or later, compared as numbers, then login is asked."""
        ok, _, asked = self._verify(version)

        assert ok
        assert asked[-1] == ["login", "--status"]

    @pytest.mark.parametrize("version", ["1.2.12", "1.5.9", "", "unknown"])
    def test_an_old_or_unreadable_version_stops_there(self, version) -> None:
        """Given 1.2.12, which has no login command, then the remedy is named."""
        ok, issues, asked = self._verify(version)

        assert not ok
        assert "agy update" in issues[0]
        assert asked == [["--version"]]

    def test_a_floor_without_a_version_probe_is_refused(self) -> None:
        """Given min_version and no probe, then nothing would ever check it."""
        with pytest.raises(ValueError, match="min_version"):
            ServiceConfig(
                name="x",
                command="x",
                auth_method="none",
                version_probe=(),
                min_version="1.0",
            )


def test_the_child_does_not_update_itself() -> None:
    """Given a delegation, then the user's binary is not replaced during it."""
    assert AGY.env["AGY_CLI_DISABLE_AUTO_UPDATE"] == "true"


def test_the_doctor_asks_for_a_version_without_an_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Given the setup report, then its probe carries the same environment."""
    seen = {}

    def run(cmd, **kwargs):
        seen.update(kwargs["env"])
        return SimpleNamespace(returncode=0, stdout="1.6.4\n", stderr="")

    monkeypatch.setattr("subprocess.run", run)

    assert probe_version(AGY) == "1.6.4"
    assert seen["AGY_CLI_DISABLE_AUTO_UPDATE"] == "true"
