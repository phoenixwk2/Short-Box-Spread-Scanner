#!/usr/bin/env python3
"""Privacy guard: refuses account data before it is committed or pushed.

Two kinds of rules:
- private: values on the owner's private list (local/privacy-guard.txt, git-ignored). The list holds only
  SHA-256 digests, never the values: account numbers, masked forms (****NNNN), email addresses, balances, and names
  (one to three words, matched as whole words whatever joins them: "Jane Smith", jane_smith, JaneSmith).
  Add one with `privacy_guard.py --add`, take one off with `--remove` (both ask for the value without echoing it).
- shape: things that look like account data whatever the value (an accountNumber that is not a known dummy,
  a Schwab account hash, an email address that is not a noreply one, an image nobody has looked at).

Findings name the file, line and rule but never print the value.
Hooks (.githooks, enabled with `git config core.hooksPath .githooks`): pre-commit scans the staged diff;
pre-push scans every commit the remote does not have yet, messages and author addresses included.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRETS_FILE = ROOT / "local" / "privacy-guard.txt"
REVIEWED_FILE = ROOT / ".privacy-reviewed"

DUMMY_ACCOUNTS = {"12345678", "87654321", "98765432", "00000000", "11111111"}
DUMMY_HASHES = {"A1B2C3D4E5F60718293A4B5C6D7E8F90A1B2C3D4E5F60718293A4B5C6D7E8F90"}
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".heic", ".bmp", ".tif", ".tiff")

NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
RUN = re.compile(r"\d{6,}")
MASKED = re.compile(r"\*{2,}(\d{4})")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ACCOUNT_FIELD = re.compile(r"""accountNumber["']?\s*[:=]\s*["']?(\d{5,})""")
HEX_HASH = re.compile(r"(?<![0-9A-Fa-f])[0-9A-F]{64}(?![0-9A-Fa-f])")
URL_HASH = re.compile(r"/accounts/[0-9A-Za-z]{16,}")

MESSAGES = {
    "private": "a value on your private list (local/privacy-guard.txt)",
    "account-number": "accountNumber is not a known dummy; use 12345678 or 87654321",
    "account-hash": "looks like a Schwab account hash; mask it to its last 4 or use a dummy",
    "email": "an email address that is not a noreply / example address",
    "image": "image added or changed: look at it, then add its blob id to .privacy-reviewed",
}


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.rule}: {MESSAGES[self.rule]}"


def digest(value: str) -> str:
    """The form kept on the private list: lower case, commas removed, runs of spaces made one (a full name), SHA-256."""
    return hashlib.sha256(" ".join(value.lower().replace(",", "").split()).encode()).hexdigest()


def load_secrets(path: Path = SECRETS_FILE) -> set[str]:
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        return set()
    return {s.strip().lower() for s in lines if s.strip() and not s.lstrip().startswith("#")}


def load_reviewed(path: Path = REVIEWED_FILE) -> set[str]:
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        return set()
    return {s.split()[0] for s in lines if s.strip() and not s.lstrip().startswith("#")}


def _email_ok(addr: str) -> bool:
    local, _, domain = addr.lower().rpartition("@")
    if local == "noreply" or domain == "github.com" or domain.endswith("noreply.github.com"):
        return True
    if domain in {"example.com", "example.org", "example.net"} or domain.endswith(
            (".example.com", ".example.org", ".example.net")):
        return True
    return domain.endswith((".example", ".test", ".invalid", ".localhost"))


LETTERS = re.compile(r"[^\W\d_]+")                      # a run of letters (any script)
CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+")
NAME_WORDS = 3                                         # a listed name of up to three words is matched as one entry


def _words(line: str) -> list[str]:
    """The line's words in order: runs of letters, split again at camel-case humps (QuillonTheme: Quillon, Theme), so
    a name matches however code joins it (spaces, underscores, dots, hyphens, camel case); never part of a word."""
    out: list[str] = []
    for m in LETTERS.finditer(line):
        run = m.group(0)
        out += CAMEL.findall(run) if run.isascii() else [run]
    return out


JOINED = re.compile(r"[^\W\d_]+(?:[-'\u2019][^\W\d_]+)+")   # Smith-Jones, O'Brien (a hyphen or an apostrophe inside)


def _windows(words: list[str]):
    for n in range(1, NAME_WORDS + 1):                 # names: each word, and each 2 / 3 neighbouring words
        for i in range(len(words) - n + 1):
            yield " ".join(words[i:i + n])


def _private_tokens(line: str):
    words = _words(line)
    yield from _windows(words)
    # names with an inner capital (McDonald), a hyphen or an apostrophe are listed whole: the unsplit letter runs
    # (and neighbours of them) match too, and so does the run joined across - or ' as written
    runs = [m.group(0) for m in LETTERS.finditer(line)]
    if runs != words:                                  # nothing was split (no camel case): the same windows again
        yield from _windows(runs)
    for m in JOINED.finditer(line):
        yield m.group(0).replace("\u2019", "'")
    for m in NUM.finditer(line):
        yield m.group(0).rstrip(",")
    for m in RUN.finditer(line):
        yield m.group(0)
    for m in MASKED.finditer(line):
        yield "****" + m.group(1)
    for m in EMAIL.finditer(line):
        yield m.group(0)


def scan_line(line: str, secrets: set[str]) -> list[str]:
    found: list[str] = []
    if secrets and any(digest(t) in secrets for t in _private_tokens(line)):
        found.append("private")
    if any(m.group(1) not in DUMMY_ACCOUNTS for m in ACCOUNT_FIELD.finditer(line)):
        found.append("account-number")
    if any(m.group(0) not in DUMMY_HASHES for m in HEX_HASH.finditer(line)) or URL_HASH.search(line):
        found.append("account-hash")
    if any(not _email_ok(m.group(0)) for m in EMAIL.finditer(line)):
        found.append("email")
    return found


def scan_text(text: str, path: str, secrets: set[str]) -> list[Finding]:
    return [Finding(path, i, r) for i, line in enumerate(text.splitlines(), 1) for r in scan_line(line, secrets)]


def _reviewed(blob: str, reviewed: set[str]) -> bool:
    return any(r.startswith(blob) or blob.startswith(r) for r in reviewed if r)


HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def scan_diff(diff: str, secrets: set[str], reviewed: set[str] | None = None, prefix: str = "") -> list[Finding]:
    """Added lines of a unified diff (git diff / git log -p). Removed lines are not scanned."""
    reviewed = reviewed or set()
    out: list[Finding] = []
    path, blob, lineno = "?", "", 0
    for raw in diff.splitlines():
        if raw.startswith("diff --git "):
            path = raw.split(" b/", 1)[-1]
            blob = ""
            out += [Finding(prefix + path, 0, r) for r in scan_line(path, secrets) if r == "private"]
        elif raw.startswith("+++ "):
            if raw != "+++ /dev/null":
                path = raw[6:] if raw.startswith("+++ b/") else raw[4:]
        elif raw.startswith("index "):
            blob = raw.split()[1].split("..")[-1]
        elif raw.startswith("Binary files ") or raw == "GIT binary patch":
            if path.lower().endswith(IMAGE_EXT) and not raw.endswith("/dev/null differ") \
                    and not _reviewed(blob, reviewed):
                out.append(Finding(prefix + path, 0, "image"))
        elif m := HUNK.match(raw):
            lineno = int(m.group(1))
        elif raw.startswith("+"):
            out += [Finding(prefix + path, lineno, r) for r in scan_line(raw[1:], secrets)]
            lineno += 1
        elif raw.startswith(" "):
            lineno += 1
    return list(dict.fromkeys(out))


LOG_FORMAT = "@@COMMIT %H%n@@AUTHOR %ae%n@@COMMITTER %ce%n@@MSG%n%B%n@@ENDMSG"


def scan_log(log: str, secrets: set[str], reviewed: set[str] | None = None) -> list[Finding]:
    """Output of `git log -p --format=LOG_FORMAT`: messages, author / committer addresses and diffs."""
    out: list[Finding] = []
    for block in log.split("@@COMMIT ")[1:]:
        sha, _, rest = block.partition("\n")
        tag = f"commit {sha[:10]}"
        head, _, body = rest.partition("@@MSG\n")
        msg, _, patch = body.partition("@@ENDMSG")
        for line in head.splitlines():
            out += [Finding(f"{tag} address", 0, r) for r in scan_line(line.split(" ", 1)[-1], secrets)]
        out += [Finding(f"{tag} message", f.line, f.rule) for f in scan_text(msg, "", secrets)]
        out += scan_diff(patch, secrets, reviewed, prefix=f"{tag} ")
    return list(dict.fromkeys(out))


def git(*args: str, stdin: str | None = None) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, input=stdin, capture_output=True, text=True,
                          check=True, encoding="utf-8", errors="replace").stdout


def scan_commits(shas: list[str], secrets: set[str], reviewed: set[str]) -> list[Finding]:
    if not shas:
        return []
    log = git("log", "--no-walk=unsorted", "--stdin", "-p", "-U0", "--full-index", "--no-color",
              "--no-ext-diff", "--diff-merges=first-parent", f"--format={LOG_FORMAT}", stdin="\n".join(shas) + "\n")
    return scan_log(log, secrets, reviewed)


def scan_tree(secrets: set[str], reviewed: set[str]) -> list[Finding]:
    out: list[Finding] = []
    for entry in git("ls-files", "-s", "-z").split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        blob = meta.split()[1]
        if path.lower().endswith(IMAGE_EXT):
            if not _reviewed(blob, reviewed):
                out.append(Finding(path, 0, "image"))
            continue
        try:
            data = (ROOT / path).read_bytes()
        except OSError:
            continue
        if b"\0" in data[:8000]:
            continue
        out += scan_text(data.decode("utf-8", "replace"), path, secrets)
    return out


ZERO = "0" * 40


def pre_push_commits(remote: str, lines: list[str]) -> list[str]:
    shas: list[str] = []
    for line in lines:
        parts = line.split()
        if len(parts) != 4 or parts[1].strip("0") == "":
            continue  # malformed, or a branch deletion
        shas += git("rev-list", parts[1], "--not", f"--remotes={remote}").split()
    return list(dict.fromkeys(shas))


def report(findings: list[Finding], what: str) -> int:
    if not findings:
        print(f"privacy guard: {what}: clean")
        return 0
    print(f"privacy guard: {what}: {len(findings)} finding(s); nothing was committed or pushed")
    for f in findings[:200]:
        print("  " + str(f))
    print("Replace real values with dummies (see DUMMY_ACCOUNTS in scripts/privacy_guard.py).\n"
          "Never bypass with --no-verify: once pushed, only recreating the GitHub repository removes it.")
    return 1


def add_values() -> int:
    SECRETS_FILE.parent.mkdir(exist_ok=True)
    added = 0
    while True:
        value = getpass.getpass("Private value to add (input hidden, blank to finish): ").strip()
        if not value:
            break
        with SECRETS_FILE.open("a") as fh:
            fh.write(digest(value) + "\n")
        added += 1
    print(f"added {added} digest(s) to {SECRETS_FILE.relative_to(ROOT)}")
    return 0


def remove_value(path: Path, value: str) -> int:
    """Delete the lines holding this value's digest; comments and other entries stay. Returns how many went."""
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        return 0
    d = digest(value)
    keep = [l for l in lines if l.strip().lower() != d]
    if len(keep) != len(lines):
        path.write_text("".join(l + "\n" for l in keep))
    return len(lines) - len(keep)


def remove_values() -> int:
    removed = 0
    while True:
        value = getpass.getpass("Private value to remove (input hidden, blank to finish): ").strip()
        if not value:
            break
        n = remove_value(SECRETS_FILE, value)
        print("removed" if n else "not on the list (nothing changed)")
        removed += n
    print(f"removed {removed} digest(s) from {SECRETS_FILE.relative_to(ROOT)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true", help="the staged diff (pre-commit hook)")
    mode.add_argument("--pre-push", metavar="REMOTE", help="commits the remote lacks; ref lines on stdin")
    mode.add_argument("--all-history", action="store_true", help="every commit on every local ref")
    mode.add_argument("--range", metavar="A..B", help="commits in a git range")
    mode.add_argument("--tree", action="store_true", help="every tracked file as it is now")
    mode.add_argument("--add", action="store_true", help="add values to the private list (hidden input)")
    mode.add_argument("--remove", action="store_true", help="remove values from the private list (hidden input)")
    ap.add_argument("--no-private", action="store_true", help="shape rules only (CI has no private list)")
    a = ap.parse_args(argv)
    if a.add:
        return add_values()
    if a.remove:
        return remove_values()
    secrets = set() if a.no_private else load_secrets()
    if not a.no_private and not secrets:
        print(f"privacy guard: WARNING {SECRETS_FILE.relative_to(ROOT)} is missing or empty; "
              "only the shape rules ran. Add values with: scripts/privacy_guard.py --add")
    reviewed = load_reviewed()
    if a.staged:
        diff = git("diff", "--cached", "-U0", "--full-index", "--no-color", "--no-ext-diff")
        return report(scan_diff(diff, secrets, reviewed), "staged changes")
    if a.pre_push:
        shas = pre_push_commits(a.pre_push, sys.stdin.read().splitlines())
        return report(scan_commits(shas, secrets, reviewed), f"{len(shas)} commit(s) to push to {a.pre_push}")
    if a.all_history:
        shas = git("rev-list", "--all").split()
        return report(scan_commits(shas, secrets, reviewed), f"all history ({len(shas)} commits)")
    if a.range:
        shas = git("rev-list", a.range).split()
        return report(scan_commits(shas, secrets, reviewed), f"range {a.range} ({len(shas)} commits)")
    return report(scan_tree(secrets, reviewed), "tracked files")


if __name__ == "__main__":
    sys.exit(main())
