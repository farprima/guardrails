# guardrails

Farhan's writing rules, checked by code instead of by prompt:

- no em or en dashes, a plain hyphen instead (data files like .json and .csv are exempt)
- no new code comments or docstrings, in any language; machine-read directives stay
  (shebangs, `//go:build`, `noqa`, `eslint-disable`, `@ts-expect-error`, template markers...)

Only what a change adds is checked: an old comment kept, moved or next to an edit passes.

## Where it runs

1. Claude Code hook (per machine): after every Write, Edit or MultiEdit the agent gets the
   violations back and fixes them at once, in every repo and outside repos too.
2. Global git hook (per machine): `core.hooksPath` points at `githooks/`, so every commit on the
   machine is checked, the agent's and his own. Each repo's own `.git/hooks` still run after it.
   A repo that sets its own `core.hooksPath` (husky) skips this layer.
3. CI (per repo, his own repos only): `guard range <base>` on the PR's diff, through the reusable
   workflow `.github/workflows/guard.yml`. A repo opts in with `.github/workflows/guardrails.yml`:

   ```yaml
   name: guardrails
   on: pull_request
   jobs:
     guard:
       uses: farprima/guardrails/.github/workflows/guard.yml@main
   ```

   Private repos pass `with: runs-on: '["self-hosted", "ovh-syd"]'` (or `rc-sg` in Rumah-Clipper) so the check runs on the self-hosted runners of farprima/gh-runner instead of using Actions minutes.

Newus repos get layers 1 and 2 only: their code is the Newus devs', so their CI is not touched.

## Install

```
git clone https://github.com/farprima/guardrails ~/guardrails
~/guardrails/install.sh
```

It sets `git config --global core.hooksPath`, links `guard` into `~/.local/bin` and adds the
PostToolUse hook to `~/.claude/settings.json` (a copy of the old one is kept as
`settings.json.bak-guardrails`).

## Commands

```
guard staged [--repo DIR]      the staged change, as pre-commit runs it
guard range BASE [HEAD]        a branch's change since it left BASE, as CI runs it
guard hook                     a Claude Code PostToolUse payload on stdin
guard files PATH...            whole files, as if new
```

## Skipping paths

Vendored and generated files are skipped already (`node_modules/`, `*.min.*`, lock files,
`CHANGELOG.md`, files marked `@generated` or `DO NOT EDIT`). More globs go one per line in
`.guardrails-skip` at a repo's root, or in `~/.config/guardrails/skip` for the whole machine;
a pattern ending in `/` is a folder. `git commit --no-verify` skips the git hook once.

## Develop

```
python3 -m venv .venv && .venv/bin/pip install pytest ruff
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest -q
```
