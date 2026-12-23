"""Keeps the published schemas in site/.

    uv run registry.py add <schema file>...   copy schemas to the place their $id names
    uv run registry.py check [<commit>]       check all; with a commit, also that no
                                              schema published there was changed or removed

A published schema is never changed. A correction gets a new version. The
sources are in the repositories of the packages that own the schemas.

Below vendor/<name>/ are schemas of formats that others define and henri only
observes. A schema can have an example.json beside it; it is invented, and it
is checked against the schema.
"""

# /// script
# requires-python = ">=3.12"
# dependencies = ["jsonschema>=4.18,<5"]
# ///

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

BASE = "https://schemas.henri.cpmforge.de/"
PLACE = re.compile(r"(vendor/)?[a-z]+(-[a-z]+)*/[a-z]+(-[a-z]+)*/\d+\.\d+\.\d+/schema\.json")
ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"


def place_of(content: bytes) -> str:
    """The path below site/ that a schema belongs to. Raises ValueError."""
    if b"\r" in content:
        raise ValueError("has Windows line endings")
    schema = json.loads(content.decode("utf-8"))
    Draft202012Validator.check_schema(schema)
    address = schema.get("$id", "")
    place = address.removeprefix(BASE)
    if not address.startswith(BASE) or not PLACE.fullmatch(place):
        raise ValueError(f"$id is not an address of this registry: {address!r}")
    return place


def add(files: list[str]) -> list[str]:
    problems = []
    for name in files:
        content = Path(name).read_bytes().replace(b"\r\n", b"\n")
        try:
            target = SITE / place_of(content)
        except Exception as problem:
            problems.append(f"{name}: {problem}")
            continue
        if target.exists():
            if target.read_bytes() != content:
                problems.append(f"{name}: {target.relative_to(SITE).as_posix()} is there with other content")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        print(f"added {target.relative_to(SITE).as_posix()}")
    return problems


def check(commit: str | None) -> list[str]:
    problems = []
    # The start page and the list for language models are the only files that are not schemas.
    files = [p for p in SITE.rglob("*") if p.is_file() and p not in (SITE / "index.html", SITE / "llms.txt")]
    for file in files:
        name = file.relative_to(SITE).as_posix()
        try:
            if file.name == "example.json":
                schema = json.loads(file.with_name("schema.json").read_text("utf-8"))
                Draft202012Validator(schema).validate(json.loads(file.read_text("utf-8")))
                continue
            place = place_of(file.read_bytes())
            if place != name:
                problems.append(f"{name}: its $id belongs to {place}")
        except Exception as problem:
            problems.append(f"{name}: {problem}")
    if commit:
        changed = subprocess.run(
            ["git", "diff", "--name-status", "--no-renames", "--diff-filter=a", commit, "--", "site", ":!site/index.html", ":!site/llms.txt"],
            cwd=ROOT, check=True, capture_output=True, text=True,
        ).stdout  # fmt: skip
        problems += [f"published before, must not change: {line}" for line in changed.splitlines()]
    print(f"{sum(f.name == 'schema.json' for f in files)} schemas")
    return problems


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["add", *files] if files:
            found = add(files)
        case ["check"]:
            found = check(None)
        case ["check", commit]:
            found = check(commit)
        case _:
            sys.exit(__doc__)
    for line in found:
        print(f"error: {line}", file=sys.stderr)
    sys.exit(1 if found else 0)
