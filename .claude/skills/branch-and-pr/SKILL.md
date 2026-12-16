---
name: branch-and-pr
description: Create a correctly named branch from dev-layer, commit, and push with a GitHub pull request targeting dev-layer, following the repo's feat/* / fix/* → dev-layer → main flow. User-invoked only because it commits and pushes.
argument-hint: "<feat|fix> <short-description>  |  open-pr"
disable-model-invocation: true
allowed-tools: Bash(git status *), Bash(git diff *), Bash(git log *), Bash(git branch *), Bash(git fetch *), Bash(git checkout *), Bash(git switch *), Bash(git add *), Bash(git commit *), Bash(gh auth status), Bash(.claude/skills/pre-pr-check/run_checks.sh *)
---

# Branch, commit, pull request

The remote is **GitHub** (`origin`); pull requests are opened with the `gh` CLI (check `gh auth status` first). Flow: `feat/*`|`fix/*` → **`dev-layer`** (auto-deploys to Dev) → **`main`** (manual deploy to Prod). Never target `main` from a feature branch; never push to `dev-layer` or `main` directly.

Input: `$ARGUMENTS`

## Start work

1. `git status --short` must be understood (stash or commit unrelated changes; don't discard anything).
2. `git fetch origin dev-layer && git switch -c <type>/<kebab-description> origin/dev-layer`
   - type is `feat` or `fix`; description is short and specific (`feat/user-management`, `fix/rls-dry-run-crash`).
   - If already on a correctly named branch with the work on it, don't create another.

## Commit

- Run `/pre-pr-check` first (`--build` too before the first push). Don't commit with failing checks you caused.
- One focused change per branch/PR; don't bundle unrelated refactors. Stage explicit paths, never `git add -A`; never stage `.env`, credentials, or `.claude/settings.local.json`.
- Message style (matches history): `type: lowercase imperative summary` (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`), body explains **why**. Append the attribution trailer your environment specifies.

## Open the pull request (outward-facing: confirm first)

Show the user the branch, the commit list (`git log --oneline origin/dev-layer..HEAD`) and the drafted PR title/description, then ask for approval before pushing. On approval:

```bash
git push -u origin HEAD
gh pr create --base dev-layer \
  --title "<type>: <summary>" \
  --body-file - <<'EOF'
<description>
EOF
```

(`open-pr` as the argument means the branch is already committed: skip straight to this step.)

### PR description (explain *why*, not just what)

```
## Why
<problem / motivation, link to ticket or Documentation page if any>

## What changed
- <backend> …
- <frontend> …
- Docs: <files, or "n/a">

## Verification
- /pre-pr-check: pytest, ruff (changed files), tsc, vitest, eslint (changed files) [and build]
- Manually verified: <what, where>

## Notes for reviewer
<migrations / control-table changes, new env vars, anything deployed to Dev that needs checking>
```

After the PR merges, Dev deploys automatically (`deploy_dev`); remind the user to verify in `INTERLOCK_DEV` before promoting `dev-layer` → `main` (that PR, and approving the `deploy_prod` run, are the user's call; do not open it unasked).
