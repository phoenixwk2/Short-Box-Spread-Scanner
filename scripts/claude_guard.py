#!/usr/bin/env python3
"""Claude Code PreToolUse hook: blocks actions that CLAUDE.md reserves for the human.

Reads the hook JSON on stdin. Exit 2 (with a reason on stderr) blocks the tool call; exit 0 allows it.
It is a seat belt, not a sandbox: it matches command text, so it stops mistakes and careless
wording, not a determined bypass. The rules themselves live in CLAUDE.md.

Blocked for the human to run instead:
  git:  push, merge, pull, rebase, reset --hard/--merge, clean (not dry run), restore (worktree),
        checkout/switch that discards changes, branch delete/force/rename, stash drop/clear,
        commit --amend, history rewrites, reflog/gc pruning, tag delete, add -f, remote changes
  gh:   pr merge, repo delete/edit/archive, secret/variable/ruleset changes, run delete, release
        create/delete, workflow run/enable/disable, `gh api` calls that are not plain reads
  edits: .gitignore, .git/info/exclude, .claude/settings*.json, this hook (Edit/Write tools, and
         shell commands that write to the ignore files)
No dependencies beyond the Python standard library.
"""
from __future__ import annotations

import json
import re
import sys

# A command position: start of a segment (after ; && || | newline, a subshell, backtick or a quote).
_START = r"""(?:^|[;&|\n(`'"]|\$\()\s*(?:(?:sudo|command|exec|nohup|time)\s+|\w+=\S*\s+)*"""
_GIT = _START + r"git(?:\s+(?:-C\s+(?:\"[^\"]*\"|'[^']*'|\S+)|-c\s+\S+|--[\w-]+(?:=\S+)?|-[pP]))*\s+"
_GH = _START + r"gh\s+"
_REST = r"([^;&|\n]*)"           # the arguments of that one command
_I = re.IGNORECASE


def _git(sub: str) -> re.Pattern:
    return re.compile(_GIT + sub + r"(?![\w-])" + _REST, _I)


def _has(rest: str, flags: str) -> bool:
    return re.search(r"(?:^|\s)(?:" + flags + r")(?=\s|$|=)", rest) is not None


def _short(rest: str, letters: str) -> bool:
    """True when a short-flag cluster such as -fd or -Df contains one of `letters` (case sensitive)."""
    for m in re.finditer(r"(?:^|\s)-([A-Za-z]+)(?=\s|$)", rest):
        if any(c in m.group(1) for c in letters):
            return True
    return False


def _git_rules():
    always = {
        "push": "git push",
        "merge": "git merge",
        "pull": "git pull (it merges)",
        "rebase": "git rebase",
        "filter-branch": "git filter-branch",
        "filter-repo": "git filter-repo",
        "prune": "git prune",
    }
    for sub, label in always.items():
        yield _git(sub), (lambda rest, label=label: label)
    yield _git("reset"), lambda r: "git reset --hard/--merge" if _has(r, r"--hard|--merge|--keep") else None
    yield _git("clean"), lambda r: None if (_has(r, r"--dry-run|-n") or _short(r, "n")) and not _has(r, r"--force|-f") and not _short(r, "f") else "git clean"
    yield _git("restore"), lambda r: None if _has(r, r"--staged|-S") and not _has(r, r"--worktree|-W") else "git restore (discards working-tree changes)"
    yield _git("checkout"), lambda r: "git checkout that discards changes" if (_has(r, r"\.|--|-f|--force|-B|--ours|--theirs") or _short(r, "fB")) else None
    yield _git("switch"), lambda r: "git switch that discards changes" if (_has(r, r"-f|--force|--discard-changes|-C|--force-create") or _short(r, "fC")) else None
    yield _git("branch"), lambda r: "git branch delete/force/rename" if (_has(r, r"--delete|--force|--move|-d|-D|-f|-m|-M") or _short(r, "dDfmM")) else None
    yield _git("stash"), lambda r: "git stash drop/clear" if re.match(r"\s*(drop|clear)\b", r, _I) else None
    yield _git("commit"), lambda r: "git commit --amend" if _has(r, r"--amend") else None
    yield _git("reflog"), lambda r: "git reflog expire/delete" if re.match(r"\s*(expire|delete)\b", r, _I) else None
    yield _git("gc"), lambda r: "git gc --prune" if _has(r, r"--prune(?:=\S+)?|--aggressive") else None
    yield _git("update-ref"), lambda r: "git update-ref -d" if (_has(r, r"-d|--delete")) else None
    yield _git("tag"), lambda r: "git tag delete/force" if (_has(r, r"--delete|--force|-d|-f") or _short(r, "df")) else None
    yield _git("add"), lambda r: "git add --force" if (_has(r, r"--force|-f") or _short(r, "f")) else None
    yield _git("remote"), lambda r: "git remote change" if re.match(r"\s*(add|set-url|remove|rm|rename|set-head|prune)\b", r, _I) else None


GIT_RULES = list(_git_rules())

GH_RULES = [
    (re.compile(_GH + r"pr\s+merge\b" + _REST, _I), lambda r: "gh pr merge"),
    (re.compile(_GH + r"repo\s+(delete|edit|archive|unarchive|rename|transfer)\b" + _REST, _I), lambda r: "gh repo change"),
    (re.compile(_GH + r"(secret|variable|ruleset)\s+(set|delete|remove|create|edit)\b" + _REST, _I), lambda r: "gh secret/variable/ruleset change"),
    (re.compile(_GH + r"run\s+delete\b" + _REST, _I), lambda r: "gh run delete"),
    (re.compile(_GH + r"release\s+(create|delete|edit|upload)\b" + _REST, _I), lambda r: "gh release change"),
    (re.compile(_GH + r"workflow\s+(run|enable|disable)\b" + _REST, _I), lambda r: "gh workflow run/enable/disable"),
    (re.compile(_GH + r"api\b" + _REST, _I), lambda r: None if _gh_api_is_read(r) else "gh api call that is not a plain GET"),
]


def _gh_api_is_read(rest: str) -> bool:
    m = re.search(r"(?:^|\s)(?:-X|--method)[=\s]+(\S+)", rest, _I)
    if m and m.group(1).strip("\"'").upper() != "GET":
        return False
    # -f/-F/--field/--raw-field/--input make gh send a request body (POST) unless the method is GET.
    if re.search(r"(?:^|\s)(?:-f|-F|--field|--raw-field|--input)(?=[\s=]|$)", rest) and not (m and m.group(1).strip("\"'").upper() == "GET"):
        return False
    return True


# Writing to the ignore files from the shell (Edit/Write are checked separately).
_IGNORE_FILE = re.compile(r"(?:\.gitignore|info[/\\]exclude)\b", _I)
_WRITEISH = re.compile(
    r"(?:>>?|\btee\b|\bsed\s+(?:-\w*i|--in-place)|\b(?:mv|cp|rm|del|erase|move|copy|truncate|ni|ri|mi)\b|"
    r"Set-Content|Add-Content|Out-File|Clear-Content|Remove-Item|Move-Item|Copy-Item|New-Item|"
    r"\bopen\s*\(|\.write|writeFile|appendFile|git\s+update-index|git\s+rm\b)",
    _I,
)
_CONFIG_WRITE = re.compile(
    r"(?:\.claude[/\\]settings[\w.]*\.json|claude_guard\.py)", _I)

PROTECTED_PATHS = re.compile(
    r"(?:(?:^|[/\\])\.gitignore$|[/\\]\.git[/\\]info[/\\]exclude$|[/\\]\.claude[/\\]settings[\w.]*\.json$|"
    r"[/\\]scripts[/\\]claude_guard\.py$)", _I)

WHY = ("The user has reserved this for themselves (see CLAUDE.md). Tell the user what you wanted to do and why, "
       "and give them the exact command or a script to run.")


def check(tool_name: str, tool_input: dict) -> str | None:
    """Return a reason string to block the call, or None to allow it."""
    if tool_name in ("Edit", "Write", "NotebookEdit", "MultiEdit"):
        path = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "").replace("\\", "/")
        if PROTECTED_PATHS.search(path):
            return f"editing '{path}'. {WHY}"
        return None
    if tool_name not in ("Bash", "PowerShell"):
        return None
    cmd = str(tool_input.get("command") or "")
    for pattern, describe in GIT_RULES + GH_RULES:
        for m in pattern.finditer(cmd):
            label = describe(m.group(1))
            if label:
                return f"{label}. {WHY}"
    if (_IGNORE_FILE.search(cmd) or _CONFIG_WRITE.search(cmd)) and _WRITEISH.search(cmd):
        return f"writing to an ignore file, Claude settings or this hook. {WHY}"
    return None


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0                      # not hook input; do not block
    reason = check(str(data.get("tool_name") or ""), data.get("tool_input") or {})
    if reason:
        print(f"BLOCKED by scripts/claude_guard.py: {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
