#!/usr/bin/env python3
"""Migration guard: blocks unsafe database changes before they reach any environment.

Checks
  1. NAMING       Files must be V<number>__<snake_case>.sql, numbered 1..N with no gaps or duplicates.
  2. IMMUTABLE    A migration that already exists on the base branch must never be edited, renamed or deleted
                  (Flyway stores a checksum; editing it breaks every environment that already ran it).
  3. DESTRUCTIVE  DROP TABLE/COLUMN/SCHEMA/DATABASE, TRUNCATE and DELETE without WHERE are rejected unless the
                  file contains the line:  -- guard:allow-destructive <reason>
  4. EMPTY        Empty migration files are rejected.

Usage
  python scripts/migration_guard.py [--migrations db/migrations] [--base <git-ref>]
Exit code 0 = safe, 1 = problems found.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

NAME_RE = re.compile(r"^V(\d+)__([a-z0-9_]+)\.sql$")
ALLOW_RE = re.compile(r"^[ \t]*--[ \t]*guard:allow-destructive[ \t]+\S", re.IGNORECASE | re.MULTILINE)
ZERO_SHA = "0" * 40

DESTRUCTIVE_PATTERNS = [
    (re.compile(r"\bDROP\s+(TABLE|COLUMN|SCHEMA|DATABASE)\b", re.I), "DROP {0}"),
    (re.compile(r"\bTRUNCATE\b", re.I), "TRUNCATE"),
]
DELETE_RE = re.compile(r"^\s*DELETE\s+FROM\b", re.I)


def strip_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"--[^\n]*", " ", sql)


def check_naming(filenames: list[str]) -> list[str]:
    errors, versions = [], []
    for name in sorted(filenames):
        m = NAME_RE.match(name)
        if not m:
            errors.append(f"NAMING: '{name}' does not match V<number>__<snake_case>.sql")
            continue
        versions.append(int(m.group(1)))
    for v in sorted(set(versions)):
        if versions.count(v) > 1:
            errors.append(f"NAMING: version V{v} is used by more than one file")
    expected = list(range(1, len(set(versions)) + 1))
    if versions and sorted(set(versions)) != expected:
        errors.append(
            f"NAMING: versions must be consecutive from 1; found {sorted(set(versions))}, expected {expected}"
        )
    return errors


def find_destructive(sql: str) -> list[str]:
    if ALLOW_RE.search(sql):
        return []
    body = strip_comments(sql)
    found = []
    for pattern, label in DESTRUCTIVE_PATTERNS:
        for m in pattern.finditer(body):
            found.append(label.format(m.group(1).upper()) if m.groups() else label)
    for statement in body.split(";"):
        if DELETE_RE.match(statement) and not re.search(r"\bWHERE\b", statement, re.I):
            found.append("DELETE without WHERE")
    return found


def check_immutability(changes: list[tuple[str, str]]) -> list[str]:
    """`changes` is (git status letter, path) for files under the migrations dir versus the base ref."""
    errors = []
    for status, path in changes:
        if status.startswith(("M", "D", "R")):
            kind = {"M": "modified", "D": "deleted", "R": "renamed"}[status[0]]
            errors.append(f"IMMUTABLE: existing migration '{path}' was {kind}. Add a new migration instead.")
    return errors


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--migrations", default="db/migrations")
    ap.add_argument("--base", default="", help="git ref to compare against (skips diff checks when empty)")
    args = ap.parse_args()

    mdir = Path(args.migrations)
    files = sorted(p for p in mdir.glob("*") if p.is_file())
    errors = check_naming([p.name for p in files])

    new_files = {p.name for p in files}
    base = args.base.strip()
    if base and base != ZERO_SHA:
        try:
            out = git("diff", "--name-status", "--find-renames", f"{base}...HEAD", "--", str(mdir))
            changes = [tuple(line.split("\t")[:2]) for line in out.splitlines() if line.strip()]
            errors += check_immutability(changes)
            new_files = {Path(p).name for s, p in changes if s.startswith("A")}
        except subprocess.CalledProcessError as exc:
            print(f"::warning::Could not diff against '{base}' ({exc.stderr.strip()}); checking all files.")
    else:
        print("No base ref given: skipping immutability check, scanning every migration.")

    for p in files:
        text = p.read_text(encoding="utf-8")
        if not text.strip():
            errors.append(f"EMPTY: '{p.name}' has no content")
        if p.name in new_files:
            for issue in find_destructive(text):
                errors.append(
                    f"DESTRUCTIVE: '{p.name}' contains {issue}. If this is intentional add a line "
                    f"'-- guard:allow-destructive <reason>' and get it reviewed."
                )

    if errors:
        print(f"Migration guard FAILED with {len(errors)} problem(s):")
        for e in errors:
            print(f"  x {e}")
            print(f"::error::{e}")
        return 1
    print(f"Migration guard passed: {len(files)} migration(s) checked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
