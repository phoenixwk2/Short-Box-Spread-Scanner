# Claude Code guard hook

`scripts/claude_guard.py` is a Claude Code `PreToolUse` hook that blocks the actions `CLAUDE.md` reserves for the human
(pushing, merging, deleting branches, destructive git, GitHub settings, editing ignore files and the guard itself). It
is a seat belt that matches command text, not a sandbox. Tests: `tests/test_claude_guard.py` (patterns and the hook's
exit codes).

`.claude/` is gitignored (personal settings), so each clone enables the hook itself. Put this in `.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|PowerShell|Edit|Write|MultiEdit|NotebookEdit",
        "hooks": [{ "type": "command", "command": "python \"$CLAUDE_PROJECT_DIR/scripts/claude_guard.py\"" }]
      }
    ]
  }
}
```

Needs `python` on the PATH. Restart the Claude session after changing settings.

Known limits: it can be fooled by obfuscated commands (variables, encoded strings), and a command that merely quotes a
blocked command at the start of a quoted string (for example an `echo` or a commit message) is blocked too. Reword it,
or run the command yourself.
