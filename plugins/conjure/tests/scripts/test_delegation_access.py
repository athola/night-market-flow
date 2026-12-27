"""What a delegate may touch, and the caller's own check of what it did.

The delegate here is a real script in a real repository, because a mocked
``subprocess.run`` would also mock the git calls that do the measuring.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

from delegation_executor import (  # noqa: E402 - sys.path set above
    Delegator,
    ExecutionResult,
    _create_parser,
    _print_result,
    main,
)
from delegation_services import SERVICES, ServiceConfig  # noqa: E402 - see above


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Enter an empty repository with a fake CLI on PATH."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    cli = bin_dir / "fakecli"
    cli.write_text(
        '#!/bin/sh\n[ -n "$FAKE_WRITES" ] && echo x > "$FAKE_WRITES"\necho "$@"\n'
    )
    cli.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.chdir(repo)
    return repo


@pytest.fixture
def delegator(tmp_path: Path, workspace: Path) -> Delegator:
    """Build a delegator whose fake service can promise both modes."""
    made = Delegator(config_dir=tmp_path / "config")
    made.services = {
        "fake": ServiceConfig(
            name="fake",
            command="fakecli",
            auth_method="none",
            read_only_args=("--ro",),
            write_args=("--rw",),
        ),
        "loose": ServiceConfig(
            name="loose", command="fakecli", auth_method="none", priority=1
        ),
    }
    return made


class TestAccessReachesTheCommand:
    """A stated authority becomes a flag, or the request is refused."""

    @pytest.mark.parametrize(("access", "flag"), [("read", "--ro"), ("write", "--rw")])
    def test_each_mode_sends_its_own_flags(self, delegator, access, flag) -> None:
        """Given a mode, then its flags precede the prompt."""
        argv = delegator.build_command("fake", "go", options={"access": access})

        assert argv == ["fakecli", flag, "-p", "go"]

    def test_no_stated_mode_changes_nothing(self, delegator) -> None:
        """Given no mode and no default, then argv is what it always was."""
        assert delegator.build_command("fake", "go") == ["fakecli", "-p", "go"]

    def test_a_provider_that_cannot_promise_the_mode_is_refused(
        self, delegator
    ) -> None:
        """Given no known flag for it, then nothing runs under a false promise."""
        with pytest.raises(ValueError, match="cannot promise"):
            delegator.execute("loose", "go", options={"access": "read"})

    def test_an_unknown_mode_is_refused(self, delegator) -> None:
        """Given a typo, then it does not fall back to the CLI's default."""
        with pytest.raises(ValueError, match="readonly"):
            delegator.execute("fake", "go", options={"access": "readonly"})

    def test_a_default_the_provider_cannot_promise_is_refused(self) -> None:
        """Given default_access with no flags for it, then construction fails."""
        with pytest.raises(ValueError, match="default_access"):
            ServiceConfig(
                name="x", command="x", auth_method="none", default_access="read"
            )


class TestRegisteredModes:
    """The flags each shipped provider is given for a mode."""

    def test_glm_read_only_leaves_only_read_tools(self) -> None:
        """Given glm, then connectors go too: --tools alone leaves them."""
        assert SERVICES["glm"].read_only_args == (
            "--tools=Read,Grep,Glob",
            "--strict-mcp-config",
        )

    def test_codex_names_its_sandbox(self) -> None:
        """Given codex, then each mode names a sandbox."""
        assert SERVICES["codex"].read_only_args == ("--sandbox", "read-only")
        assert SERVICES["codex"].write_args == ("--sandbox", "workspace-write")

    @pytest.mark.parametrize("name", ["gemini", "qwen", "muse", "opencode"])
    def test_an_unmeasured_provider_promises_nothing(self, name: str) -> None:
        """Given no checked flag, then the provider says it cannot promise."""
        assert SERVICES[name].read_only_args is None
        assert SERVICES[name].write_args is None

    @pytest.mark.parametrize("name", ["minimax", "glimmer"])
    def test_a_text_only_provider_is_read_only_already(self, name: str) -> None:
        """Given no file tools, then read-only holds and write cannot."""
        assert SERVICES[name].read_only_args == ()
        assert SERVICES[name].write_args is None


class TestTheCallerMeasures:
    """Changes come from git, whatever the delegate says."""

    def test_a_read_only_run_that_changed_a_file_is_named(
        self, delegator, monkeypatch, capsys
    ) -> None:
        """Given a promise that did not hold, then the file is on stderr."""
        monkeypatch.setenv("FAKE_WRITES", "surprise.txt")

        result = delegator.execute("fake", "go", options={"access": "read"})
        _print_result(result)

        assert result.changed_files == ("surprise.txt",)
        assert "surprise.txt" in capsys.readouterr().err

    def test_a_write_run_that_changed_nothing_says_so(self, delegator, capsys) -> None:
        """Given a confident answer over an untouched tree, then that is said."""
        result = delegator.execute("fake", "go", options={"access": "write"})
        _print_result(result)

        assert result.changed_files == ()
        assert "No tracked or untracked file changed" in capsys.readouterr().err

    def test_a_run_with_no_stated_mode_is_not_measured(self, delegator) -> None:
        """Given no mode, then None says "not measured" and not "nothing"."""
        assert delegator.execute("fake", "go").changed_files is None

    def test_outside_a_repository_the_caller_is_told(
        self, delegator, tmp_path, monkeypatch, capsys
    ) -> None:
        """Given no repository, then silence does not pass for a clean run."""
        monkeypatch.chdir(tmp_path)
        _print_result(delegator.execute("fake", "go", options={"access": "write"}))

        assert "not measured" in capsys.readouterr().err


class TestTheChainStaysReadOnly:
    """No automatic choice of provider can hand out write access."""

    def test_a_read_only_requirement_skips_who_cannot_promise_it(
        self, delegator
    ) -> None:
        """Given a preferred provider with no such flag, then the next answers."""
        result = delegator.smart_delegate("go", requirements={"read_only": True})

        assert result.service == "fake"
        assert "--ro" in result.stdout
        assert result.attempts[0].service == "loose"
        assert "read-only" in result.attempts[0].reason

    @pytest.mark.parametrize("key", ["access", "write", "write_args"])
    def test_no_requirement_reaches_write(self, delegator, key) -> None:
        """Given any spelling of a write request, then no write flag goes out."""
        result = delegator.smart_delegate(
            "go", requirements={key: "write", "fake_available": True}
        )

        assert "--rw" not in result.stdout

    def test_auto_with_write_is_an_argument_error(self, monkeypatch) -> None:
        """Given auto and --write, then the command stops before any provider."""
        monkeypatch.setattr(sys, "argv", ["x", "auto", "go", "--write"])

        with pytest.raises(SystemExit) as stopped:
            main()
        assert stopped.value.code == 2

    def test_the_two_modes_exclude_each_other(self) -> None:
        """Given both flags, then the parser refuses."""
        with pytest.raises(SystemExit):
            _create_parser().parse_args(["fake", "go", "--write", "--read-only"])


def test_a_session_can_be_resumed_by_id(delegator) -> None:
    """Given a session id, then the provider's own flag carries it."""
    argv = Delegator().build_command("glm", "go on", options={"resume": "9a72"})
    assert argv[argv.index("--resume") + 1] == "9a72"

    with pytest.raises(ValueError, match="resume"):
        delegator.build_command("fake", "go on", options={"resume": "9a72"})


def test_a_service_default_applies_when_the_caller_names_no_mode(delegator) -> None:
    """Given default_access, then the bare call gets it and an explicit one wins."""
    delegator.services["fake"] = replace(
        delegator.services["fake"], default_access="read"
    )

    assert "--ro" in delegator.build_command("fake", "go")
    argv = delegator.build_command("fake", "go", options={"access": "write"})
    assert "--rw" in argv
    assert "--ro" not in argv


class TestTheCommandLine:
    """The flags an operator types reach the delegator."""

    def test_auto_read_only_becomes_the_requirement(self, monkeypatch) -> None:
        """Given auto and --read-only, then the chain is told."""
        asked = {}

        def answer(self, prompt, files, requirements, **_kwargs):
            asked.update(requirements)
            return ExecutionResult(True, "ok", "", 0, 0.0)

        monkeypatch.setattr(Delegator, "smart_delegate", answer)
        monkeypatch.setattr(sys, "argv", ["x", "auto", "go", "--read-only"])
        main()

        assert asked == {"read_only": True}

    def test_a_refused_mode_is_a_usage_error(self, monkeypatch, capsys) -> None:
        """Given a service that cannot promise it, then no traceback."""
        monkeypatch.setattr(sys, "argv", ["x", "gemini", "go", "--read-only"])

        with pytest.raises(SystemExit) as stopped:
            main()

        assert stopped.value.code == 2
        assert "gemini cannot promise a read run" in capsys.readouterr().err
