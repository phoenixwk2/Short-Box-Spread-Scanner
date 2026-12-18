"""The Claude Code guard hook (scripts/claude_guard.py): blocks what CLAUDE.md reserves for the user."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "claude_guard.py"
spec = importlib.util.spec_from_file_location("claude_guard", SCRIPT)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def blocked(cmd, tool="Bash"):
    return guard.check(tool, {"command": cmd}) is not None


BLOCK = [
    "git push", "git push origin main", "git push --force", "git push origin --delete old", "git -C repo push",
    'git -C "my repo" push', "git -c core.x=1 push", "cd x && git push", "echo hi; git push", "(git push)",
    "git merge feature", "git pull", "git rebase main", "git reset --hard", "git reset --hard HEAD~1",
    "git clean -fd", "git clean -f", "git clean -xdf", "git restore .", "git restore file.py",
    "git restore --worktree file", "git checkout .", "git checkout -- file", "git checkout -f main",
    "git switch -f main", "git switch --discard-changes main", "git branch -D x", "git branch -d x",
    "git branch --delete x", "git branch -m new", "git stash drop", "git stash clear", "git commit --amend",
    "git commit -m x --amend", "git filter-branch", "git filter-repo", "git reflog expire --all", "git gc --prune=now",
    "git update-ref -d refs/heads/x", "git tag -d v1", "git add -f ignored.txt", "git add --force x", "git add -Af x",
    "git remote add o url", "git remote set-url origin x", "GIT push", "sudo git push",
    "gh pr merge 5", "gh pr merge --squash", "gh repo delete x", "gh repo edit --visibility private",
    "gh secret set X", "gh variable delete X", "gh run delete 1", "gh release create v1", "gh workflow run ci.yml",
    "gh api -X DELETE repos/o/r", "gh api --method PATCH repos/o/r -f a=b", "gh api repos/o/r/x -f a=b",
    "gh api repos/o/r --input body.json",
    "echo x >> .gitignore", "echo x > .git/info/exclude", "bash -c \"git push\"", "sh -c 'git branch -D x'", "sed -i 's/a/b/' .gitignore", "rm .gitignore",
    "python -c \"open('.gitignore','a').write('x')\"", "Add-Content .gitignore x", "cat x | tee .gitignore",
    "echo {} > .claude/settings.json", "mv a scripts/claude_guard.py",
]
ALLOW = [
    "git status", "git diff", "git log --oneline", "git add -A", "git add file.py", "git commit -m 'msg'",
    "git checkout -b new", "git checkout main", "git switch main", "git switch -c new", "git branch", "git branch -a",
    "git branch --list", "git stash", "git stash list", "git stash pop", "git tag", "git tag v1", "git fetch",
    "git clean -n", "git clean --dry-run", "git restore --staged file", "git remote -v", "git remote show origin",
    "git reset HEAD file", "git reset --soft HEAD~1", "git reflog", "git gc", "git diff --stat",
    "gh run list", "gh run view 1", "gh run watch 1", "gh pr view 3", "gh pr list", "gh api repos/o/r", "gh api -X GET repos/o/r",
    "gh api repos/o/r --jq .name", "gh repo view", "gh auth status", "gh secret list",
    "cat .gitignore", "grep x .gitignore", "git check-ignore -v x", "sed -n 1,5p .gitignore",
    "pytest -q", "node --test tests/js/page.test.mjs", "python scripts/privacy_guard.py --staged",
    "git commit -q -m \"Track files\"", "echo 'we never run git push ourselves'", "cat CLAUDE.md",
]


@pytest.mark.parametrize("cmd", BLOCK)
def test_blocks(cmd):
    assert blocked(cmd), cmd


@pytest.mark.parametrize("cmd", ALLOW)
def test_allows(cmd):
    assert not blocked(cmd), cmd


def test_powershell_tool_is_checked_too():
    assert blocked("git push", tool="PowerShell")


@pytest.mark.parametrize("path", [".gitignore", "C:\\x\\repo\\.gitignore", "/r/.git/info/exclude", "/r/.claude/settings.json",
                                  "/r/.claude/settings.local.json", "/r/scripts/claude_guard.py"])
def test_edit_and_write_to_protected_files_are_blocked(path):
    for tool in ("Edit", "Write"):
        assert guard.check(tool, {"file_path": path}), (tool, path)


@pytest.mark.parametrize("path", ["README.md", "CLAUDE.md", "docs/gitignore-notes.md", "backend/app.py", "scripts/privacy_guard.py"])
def test_other_edits_are_allowed(path):
    assert guard.check("Edit", {"file_path": path}) is None


def test_other_tools_are_ignored():
    assert guard.check("Read", {"file_path": ".gitignore"}) is None


def run_hook(payload):
    return subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(payload), capture_output=True, text=True)


def test_hook_process_exit_codes():
    bad = run_hook({"tool_name": "Bash", "tool_input": {"command": "git push origin main"}})
    assert bad.returncode == 2 and "BLOCKED" in bad.stderr and "CLAUDE.md" in bad.stderr
    ok = run_hook({"tool_name": "Bash", "tool_input": {"command": "git status"}})
    assert ok.returncode == 0 and ok.stderr == ""
    junk = subprocess.run([sys.executable, str(SCRIPT)], input="not json", capture_output=True, text=True)
    assert junk.returncode == 0
