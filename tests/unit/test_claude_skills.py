"""Drift checks for the repo's Claude skills in .claude/skills/.

The skills hard-code facts about this repo (file paths, scripts, commands, sibling
skills). Nothing else notices when code moves and a skill goes stale, so these tests
fail loudly instead: broken frontmatter, references to files that no longer exist,
bundled scripts that are missing or not executable, scaffold scripts that no longer
run, and links to skills that were renamed or removed.

What they cannot check: prose claims and numbers (e.g. lint baselines). Re-read the
skills when a related convention changes.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = ROOT / ".claude" / "skills"

pytestmark = pytest.mark.skipif(
    not SKILLS_DIR.is_dir(), reason="no .claude/skills directory in this checkout"
)

#: Top-level locations a backticked path in a skill may start from.
REPO_ROOTS = ("src/", "tests/", "frontend/", "docs/", ".claude/", "development/")
REPO_FILES = (
    "README.md", "CONTRIBUTING.md", "Dockerfile", "service_spec.yml", "setup_script.sql",
    "deploy-app-package.py", "pyproject.toml", "requirements.txt", ".github/workflows/deploy.yml",
)
SCAFFOLDS = (
    (".claude/skills/add-backend-feature/scaffold_backend.py", ("zz_probe", "ProbeThing")),
    (".claude/skills/add-frontend-page/scaffold_frontend.py", ("zz-probe",)),
)


def skill_dirs() -> list[Path]:
    """Every skill directory."""
    return sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())


def read_skill(path: Path) -> tuple[dict, str]:
    """Return (frontmatter, body) for a skill directory."""
    text = (path / "SKILL.md").read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    assert match, f"{path.name}: SKILL.md has no frontmatter"
    return yaml.safe_load(match.group(1)), match.group(2)


@pytest.mark.parametrize("skill", skill_dirs(), ids=lambda p: p.name)
def test_frontmatter_is_valid(skill: Path) -> None:
    """Name matches the folder; text fields are strings (an unquoted [..] hint is a list)."""
    meta, body = read_skill(skill)
    assert meta["name"] == skill.name
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", meta["name"]) and len(meta["name"]) <= 64
    description = meta["description"]
    assert isinstance(description, str) and description.strip()
    assert len(description) <= 1024, "description over the 1024-character limit"
    assert "<" not in description and ">" not in description, "no angle brackets in description"
    if "argument-hint" in meta:
        hint = meta["argument-hint"]
        assert isinstance(hint, str), "quote argument-hint: YAML reads an unquoted [] as a list"
    if "allowed-tools" in meta:
        assert isinstance(meta["allowed-tools"], str)
    assert len(body.splitlines()) <= 500, "SKILL.md over 500 lines: split into references/"


def referenced_paths(text: str) -> set[str]:
    """Backticked repo paths in a skill (placeholders and globs excluded)."""
    found = set()
    for raw in re.findall(r"`([^`\s]+)`", text):
        token = raw.rstrip(".,:;")
        if any(ch in token for ch in "<>{}*$|"):
            continue
        if token.startswith(REPO_ROOTS) or token in REPO_FILES:
            found.add(token)
    return found


@pytest.mark.parametrize("skill", skill_dirs(), ids=lambda p: p.name)
def test_referenced_paths_exist(skill: Path) -> None:
    """Every repo path a skill names still exists."""
    _, body = read_skill(skill)
    missing = sorted(p for p in referenced_paths(body) if not (ROOT / p).exists())
    assert not missing, f"{skill.name} references paths that do not exist: {missing}"


@pytest.mark.parametrize("skill", skill_dirs(), ids=lambda p: p.name)
def test_bundled_scripts_exist_and_are_executable(skill: Path) -> None:
    """Scripts a skill tells Claude to run exist; shell scripts are executable."""
    meta, body = read_skill(skill)
    text = body + " " + str(meta.get("allowed-tools", ""))
    scripts = set(re.findall(r"\.claude/skills/[\w-]+/[\w.-]+\.(?:py|sh)", text))
    for rel in scripts:
        path = ROOT / rel
        assert path.is_file(), f"{skill.name}: {rel} is missing"
        if rel.endswith(".sh"):
            assert os.access(path, os.X_OK), f"{rel} is not executable"


def test_skill_links_resolve() -> None:
    """A `/skill-name` mentioned in a skill is a real skill."""
    names = {p.name for p in skill_dirs()}
    bad = []
    for skill in skill_dirs():
        _, body = read_skill(skill)
        for token in re.findall(r"`/([a-z][a-z0-9]*(?:-[a-z0-9]+)+)`", body):
            if token not in names:
                bad.append((skill.name, token))
    assert not bad, f"links to skills that do not exist: {bad}"


def test_shell_script_parses() -> None:
    """The pre-PR check script is valid bash."""
    script = SKILLS_DIR / "pre-pr-check" / "run_checks.sh"
    result = subprocess.run(
        ["bash", "-n", str(script)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(("script", "args"), SCAFFOLDS, ids=lambda v: str(v)[:40])
def test_scaffold_dry_run_still_works(script: str, args: tuple[str, ...]) -> None:
    """Scaffolders run end to end in --dry-run mode and write nothing."""
    before = subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout
    result = subprocess.run(
        [sys.executable, str(ROOT / script), *args, "--dry-run"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "would create" in result.stdout
    after = subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout
    assert before == after, "--dry-run modified the working tree"
