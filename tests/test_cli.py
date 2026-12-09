import subprocess
from pathlib import Path

import pytest

from guardrails.cli import main


def run(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    root = tmp_path / "repo"
    root.mkdir()
    run(root, "init", "-q", "-b", "main")
    run(root, "config", "user.email", "t@example.com")
    run(root, "config", "user.name", "t")
    return root


def test_staged_without_any_commit(repo, capsys):
    (repo / "a.py").write_text("x = 1  # one\n")
    run(repo, "add", "a.py")
    assert main(["staged", "--repo", str(repo)]) == 1
    assert "a.py:1: comment: # one" in capsys.readouterr().err


def test_staged_checks_only_the_change(repo):
    (repo / "a.py").write_text("x = 1  # old\n")
    run(repo, "add", "a.py")
    run(repo, "commit", "-qm", "base")
    (repo / "a.py").write_text("x = 1  # old\ny = 2\n")
    run(repo, "add", "a.py")
    assert main(["staged", "--repo", str(repo)]) == 0


def test_range_follows_renames(repo, capsys):
    (repo / "a.py").write_text("x = 1  # old\n")
    run(repo, "add", "a.py")
    run(repo, "commit", "-qm", "base")
    run(repo, "switch", "-qc", "topic")
    run(repo, "mv", "a.py", "b.py")
    (repo / "b.py").write_text("x = 1  # old\ny = '\u2014'\n")
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "move")
    assert main(["range", "main", "--repo", str(repo)]) == 1
    assert capsys.readouterr().err.splitlines()[0] == "b.py:2: dash: y = '\u2014'"


def test_repo_skip_file(repo):
    (repo / ".guardrails-skip").write_text("legacy/\n")
    (repo / "legacy").mkdir()
    (repo / "legacy" / "a.js").write_text("// old\n")
    run(repo, "add", "-A")
    assert main(["staged", "--repo", str(repo)]) == 0


def test_files_mode(tmp_path, capsys):
    path = tmp_path / "a.sh"
    path.write_text("echo hi # hi\n")
    assert main(["files", str(path)]) == 1
