# Project Rules

## Process Management & Stopping Servers

Strict rules so Claude never terminates its own session, subshells, or the editor.

1. Never run broad process-killing commands such as `pkill node`, `killall node`, or unescaped `pkill -f <pattern>`.
2. Stop servers by their specific port, not by searching process names:
   - macOS/Linux: `lsof -ti :PORT | xargs kill -9`
   - Windows (PowerShell 5.1): `Get-NetTCPConnection -LocalPort PORT -State Listen | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force }` (piping straight into `Stop-Process` fails: it needs `-Id`)
3. If `pkill -f` is strictly necessary on macOS/Linux, use the regex bracket trick on the pattern's first character (e.g. `pkill -f '[s]erver.js'`) so the command does not match its own shell wrapper.
4. Put flags before the pattern argument (e.g. `pkill -n -f '[p]attern'`); macOS BSD `pkill` treats trailing flags as search patterns.
5. Prefer running dev servers as managed background tasks (or via `preview_start`) so they can be stopped cleanly by task/server ID.

## Workflow

- Work in phases. Commit at the end of each phase (never push). After each phase update `docs/dev/PROGRESS.md` with status, commit hash, deviations from the plan, and open questions.
- All new code and logic is tested before commit. Verify an existing behavior (reproduce or read it) before changing it, then re-verify after.
- Keep commits small and focused; commit messages describe the change only, never account data.
- Ask before adding a dependency, and say why it is needed. Pin versions and prefer well-maintained, widely used packages.
- Do not refactor or reformat code outside the current phase's scope.
- Merging or deleting a branch (local or remote, including PR merges and `git branch -d/-D`, `git push --delete`, `gh pr merge`) is done only by the user. Claude may write a script or give the exact commands for the user to run, with checks first (clean tree, tests, privacy guard), but never runs the merge or delete itself.
- Destructive git is the user's to run: `git reset --hard`, `git clean`, `git restore`/`git checkout`/`git switch` that discard changes, `git stash drop/clear`, rebases, `--amend`, history rewrites (`filter-repo`, `filter-branch`), reflog/gc pruning, tag deletion, `git add -f`, and remote changes. Claude gives the commands instead.
- GitHub settings are the user's: no changes to repo visibility, secrets/variables, rulesets or branch protection, security settings, collaborators or releases, and no deleting or triggering workflow runs, via `gh` or `gh api`. Reads (`gh run view`, `gh api` GET) are fine.
- Guardrails stay on: never edit `scripts/privacy_guard.py`, `.githooks/`, `.privacy-reviewed`, `scripts/claude_guard.py`, `.claude/settings*.json` or the CI workflows just to make a check pass or a block go away. Fix the content, or ask. Adding a `.privacy-reviewed` entry needs the image to have been viewed and the user told.
- The same ask-first rule covers GitHub Actions, CI steps, and installing software on the user's machine. Pin exact versions (Actions by commit SHA).
- Credentials and live accounts: never read environment variables, shell history or credential stores for secrets. This project never uses the broker connectors available in a Claude session (IBKR, Robinhood, Alpaca, Schwab or others); only the user starts a live connection, from their own terminal.
- A Claude Code hook (`scripts/claude_guard.py`, enabled in `.claude/settings.json`) blocks the commands above. If it blocks something, do not look for a way around it: tell the user what you wanted and why, and hand them the command.

## Secrets & Account Data

- Secrets and data stay local. Never read, print, or `cat` `.env`, `data/`, or token files (e.g. Schwabdev token DBs, IBKR session files). No credentials anywhere in this repo.
- Never run anything against a live account API. Develop against mocks, recorded dummy fixtures, or paper/sandbox endpoints only, and only when the user has set that up.
- Account data never enters git: no real account number, account hash (even partially), balance, position size, or email address in any file, test, doc, commit message, log, or screenshot. Tests use obviously fake dummy data.
- Keep `.env`, `data/`, token files, and exports in `.gitignore`; only `.env.example` with placeholder values is committed.
- `.gitignore` (and any other ignore file, such as `.git/info/exclude`) is changed only by the user. Never add, remove or edit an ignore rule, and never `git add -f` an ignored file. If a change seems to need one, say which rule and why, and let the user make the edit.
- Run `scripts/privacy_guard.py` (and the git hooks in `.githooks/`) before committing. Never bypass hooks with `--no-verify`.
- Redact secrets, tokens, account identifiers, and auth headers from logs, error messages, and tracebacks. Never log full request/response bodies from broker APIs.
- Don't paste real broker responses into chats, issues, docs, or fixtures; sanitize or synthesize them first.

## Trading Safety Boundaries

- The app is read-only: quotes, chains, and benchmarks only. Never add order placement, modification, cancellation, or transfer code paths. Generated order strings (e.g. ThinkorSwim) are copy-only text.
- Broker adapters expose a read-only interface. Request the minimum API scopes and permissions, and never enable trading permissions on any key or app registration used here.
- Treat all external data as untrusted: validate and bounds-check quotes, strikes, and rates; handle missing, stale, or crossed markets explicitly instead of guessing.
- Show data source and timestamp with results so stale or delayed quotes are visible. Never present results as financial advice.
- Network access: local backend binds to `127.0.0.1` only, with no CORS wildcard. Tokens are stored locally and never sent to the browser page.

## Public Repo Hygiene

- Assume everything committed will be public. Review `git diff --staged` for personal or account data before each commit.
- Third-party licenses (Schwabdev, IBKR SDKs) must be compatible and noted in the README. Don't vendor or copy their code without checking the license.
- Document setup for users to bring their own credentials (`.env.example`, README), never shared ones.
