from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from guardrails.check import Violation, check, skip_patterns

HELP = """\
Farhan's rules: no em or en dashes (use a plain hyphen "-"), and no new code comments or
docstrings in any language: make the code clear through naming and structure instead.
Machine-read directives (shebangs, //go:build, noqa, eslint-disable, @ts-expect-error...) are fine.
Fix the lines above. A path that must keep them goes in .guardrails-skip at the repo root."""


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True)


def git_root(directory: Path) -> Path | None:
    done = git(directory, "rev-parse", "--show-toplevel")
    return Path(done.stdout.decode().strip()) if done.returncode == 0 else None


def blob(root: Path, spec: str) -> str | None:
    done = git(root, "show", spec)
    if done.returncode != 0:
        return ""
    try:
        return done.stdout.decode()
    except UnicodeDecodeError:
        return None


def changes(root: Path, diff_args: list[str]) -> list[tuple[str, str]]:
    done = git(root, "diff", "--name-status", "-M", "--diff-filter=ACMR", "-z", *diff_args)
    fields = done.stdout.decode().split("\0")
    pairs, i = [], 0
    while i < len(fields) and fields[i]:
        status = fields[i]
        if status.startswith("R"):
            pairs.append((fields[i + 1], fields[i + 2]))
            i += 3
        else:
            pairs.append((fields[i + 1], fields[i + 1]))
            i += 2
    return pairs


def check_git(root: Path, diff_args: list[str], old_rev: str, new_rev: str) -> list[Violation]:
    patterns = skip_patterns(root)
    found = []
    for old_path, new_path in changes(root, diff_args):
        old = blob(root, f"{old_rev}:{old_path}")
        new = blob(root, f"{new_rev}:{new_path}")
        if old is not None and new is not None:
            found += check(new_path, old, new, patterns)
    return found


def check_files(paths: list[str]) -> list[Violation]:
    found = []
    for name in paths:
        path = Path(name).resolve()
        root = git_root(path.parent)
        try:
            new = path.read_text()
        except (OSError, UnicodeDecodeError):
            continue
        shown = str(path.relative_to(root)) if root else str(path)
        found += check(shown, "", new, skip_patterns(root))
    return found


def check_hook(payload: dict) -> list[Violation]:
    if payload.get("tool_name") not in ("Write", "Edit", "MultiEdit"):
        return []
    response = payload.get("tool_response")
    response = response if isinstance(response, dict) else {}
    name = response.get("filePath") or (payload.get("tool_input") or {}).get("file_path")
    if not name:
        return []
    path = Path(name).resolve()
    try:
        new = path.read_text()
    except (OSError, UnicodeDecodeError):
        new = response.get("content")
    if not isinstance(new, str):
        return []
    old = response.get("originalFile") or ""
    root = git_root(path.parent)
    shown = str(path.relative_to(root)) if root and path.is_relative_to(root) else str(path)
    return check(shown, old, new, skip_patterns(root))


def report(found: list[Violation], stream) -> None:
    for violation in found:
        print(violation, file=stream)
    if found:
        print(HELP, file=stream)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="guard")
    commands = parser.add_subparsers(dest="command", required=True)
    staged = commands.add_parser("staged")
    staged.add_argument("--repo", default=".")
    between = commands.add_parser("range")
    between.add_argument("base")
    between.add_argument("head", nargs="?", default="HEAD")
    between.add_argument("--repo", default=".")
    commands.add_parser("hook")
    files = commands.add_parser("files")
    files.add_argument("paths", nargs="+")
    args = parser.parse_args(argv)

    if args.command == "hook":
        try:
            found = check_hook(json.load(sys.stdin))
        except (json.JSONDecodeError, AttributeError):
            return 0
        report(found, sys.stderr)
        return 2 if found else 0
    if args.command == "files":
        found = check_files(args.paths)
    else:
        root = git_root(Path(args.repo))
        if root is None:
            print("guard: not a git repository", file=sys.stderr)
            return 2
        if args.command == "staged":
            found = check_git(root, ["--cached"], "HEAD", "")
        else:
            base = git(root, "merge-base", args.base, args.head).stdout.decode().strip() or args.base
            found = check_git(root, [base, args.head], base, args.head)
    report(found, sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
