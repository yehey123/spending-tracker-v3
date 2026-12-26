#!/usr/bin/env python3
"""Reformat a Dependabot pull request so it passes check_pr.py.

Reads PR_NUMBER and GITHUB_REPOSITORY, fetches the live title and body with gh,
and patches only the fields that change. Titles and bodies are never printed.
"""

import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import check_pr  # noqa: E402

MAX_TITLE = 72
ELLIPSIS = "\u2026"
SUFFIX_RE = re.compile(r" in /[^\s]+$")
REPO_RE = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")
VALID_TITLE_FOR_BODY = "chore(deps): update dependency versions"
FALLBACK_WHAT = "Updates dependencies, as listed in the title."
WHY_TEXT = (
    "Dependabot opened this update to keep dependencies current. "
    "Read the release notes and any security advisory before you merge."
)
TESTING_TEXT = (
    "CI runs the backend, frontend and E2E tests on this update. No manual testing was done."
)


def new_title(title):
    """Drop Dependabot's ' in /<dir>' suffix and shorten to 72 characters with an ellipsis."""
    title = SUFFIX_RE.sub("", title or "")
    if len(title) <= MAX_TITLE:
        return title
    limit = MAX_TITLE - len(ELLIPSIS)
    cut = title[:limit]
    if title[limit] != " ":
        space = cut.rfind(" ")
        if space > 0:
            cut = cut[:space]
    return cut.rstrip() + ELLIPSIS


def _first_paragraph(body):
    """The bump sentence: text up to a blank line, a <details> block or a markdown heading."""
    text = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip()
    stop = re.search(r"\n[ \t]*\n|<details|^#{1,6} ", text, flags=re.M)
    return (text[: stop.start()] if stop else text).strip()


def new_body(body):
    """Return the body unchanged if it already passes; otherwise rebuild it without
    release notes."""
    body = body or ""
    if not check_pr.problems(VALID_TITLE_FOR_BODY, body):
        return body
    what = _first_paragraph(body)
    if len(re.sub(r"\s", "", what)) < 20:
        what = FALLBACK_WHAT
    return f"## What\n{what}\n\n## Why\n{WHY_TEXT}\n\n## Testing\n{TESTING_TEXT}\n"


def _fail(message):
    print(f"::error::{message}")
    return 1


def _gh(args, stdin=None):
    return subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, check=False)


def main():
    number = os.environ.get("PR_NUMBER", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if not re.fullmatch(r"[0-9]+", number):
        return _fail("PR_NUMBER must contain digits only.")
    if not REPO_RE.fullmatch(repo):
        return _fail("GITHUB_REPOSITORY must look like owner/repo.")

    path = f"repos/{repo}/pulls/{number}"
    got = _gh(["api", path])
    if got.returncode != 0:
        return _fail("gh api could not read the pull request.")
    try:
        pr = json.loads(got.stdout)
    except ValueError:
        return _fail("gh api returned data that is not JSON.")

    title = pr.get("title") or ""
    body = pr.get("body") or ""
    changes = {}
    if new_title(title) != title:
        changes["title"] = new_title(title)
    if new_body(body) != body:
        changes["body"] = new_body(body)
    if not changes:
        print("No change needed.")
        return 0

    patched = _gh(["api", "-X", "PATCH", path, "--input", "-"], stdin=json.dumps(changes))
    if patched.returncode != 0:
        return _fail("gh api could not update the pull request.")
    print("Updated the pull request fields: " + ", ".join(sorted(changes)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
