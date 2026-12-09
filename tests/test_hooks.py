import io
import json
import os
import subprocess
from pathlib import Path

from guardrails.claude_settings import install
from guardrails.cli import main

ROOT = Path(__file__).resolve().parent.parent


def hook(monkeypatch, payload):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    return main(["hook"])


def test_hook_blocks_a_new_comment(tmp_path, monkeypatch, capsys):
    path = tmp_path / "a.py"
    path.write_text("x = 2  # two\n")
    payload = {
        "tool_name": "Edit",
        "tool_input": {"file_path": str(path)},
        "tool_response": {"filePath": str(path), "originalFile": "x = 1\n"},
    }
    assert hook(monkeypatch, payload) == 2
    assert "a.py:1: comment: # two" in capsys.readouterr().err


def test_hook_passes_an_edit_near_an_old_comment(tmp_path, monkeypatch):
    path = tmp_path / "a.py"
    path.write_text("# old\nx = 2\n")
    payload = {
        "tool_name": "Write",
        "tool_response": {"filePath": str(path), "originalFile": "# old\nx = 1\n"},
    }
    assert hook(monkeypatch, payload) == 0


def test_hook_checks_a_new_file_whole(tmp_path, monkeypatch):
    path = tmp_path / "a.md"
    path.write_text("one \u2014 two\n")
    payload = {"tool_name": "Write", "tool_response": {"type": "create", "filePath": str(path)}}
    assert hook(monkeypatch, payload) == 2


def test_hook_ignores_other_tools_and_bad_input(monkeypatch):
    assert hook(monkeypatch, {"tool_name": "Bash", "tool_input": {"command": "ls"}}) == 0
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert main(["hook"]) == 0


def test_claude_settings_install_keeps_other_settings(tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"attribution": {"commit": ""}}))
    assert install(settings, "guard hook") is True
    assert install(settings, "guard hook") is False
    saved = json.loads(settings.read_text())
    assert saved["attribution"] == {"commit": ""}
    assert saved["hooks"]["PostToolUse"] == [
        {"matcher": "Write|Edit|MultiEdit", "hooks": [{"type": "command", "command": "guard hook"}]}
    ]


def test_git_hooks_guard_commits_and_chain_the_repo_own(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    env = {**os.environ, "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo), "-c", f"core.hooksPath={ROOT / 'githooks'}", *args],
            env=env,
            capture_output=True,
            text=True,
        )

    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    own = repo / ".git" / "hooks" / "commit-msg"
    own.write_text('#!/bin/sh\ntouch "$(git rev-parse --show-toplevel)/chained"\n')
    own.chmod(0o755)

    (repo / "a.js").write_text("const a = 1 // one\n")
    git("add", "a.js")
    blocked = git("commit", "-qm", "add a")
    assert blocked.returncode != 0
    assert "a.js:1: comment: // one" in blocked.stderr

    (repo / "a.js").write_text("const a = 1\n")
    git("add", "a.js")
    assert git("commit", "-qm", "add a").returncode == 0
    assert (repo / "chained").exists()
