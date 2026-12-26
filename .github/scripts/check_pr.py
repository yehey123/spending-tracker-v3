#!/usr/bin/env python3
"""Fail fast when a pull request title or body does not follow the convention.

Only fixed messages are ever printed. The title and body are untrusted text and
are never echoed back, so they cannot inject annotation lines.
"""

import os
import re
import sys

TYPES = ("feat", "fix", "docs", "test", "refactor", "perf", "build", "ci", "chore", "revert")
TITLE_RE = re.compile(
    r"(feat|fix|docs|test|refactor|perf|build|ci|chore|revert)(\([a-z0-9-]+\))?!?: (\S.*)"
)
EXAMPLE_TITLE = "fix(db): handle expired tokens on refresh"
REQUIRED_SECTIONS = (("what", "What"), ("why", "Why"), ("testing", "Testing"))


def _title_problems(title):
    problems = []
    if len(title) > 72:
        problems.append(
            f"Title is {len(title)} characters; the limit is 72. Fix: shorten the description."
        )
    if TITLE_RE.fullmatch(title) is None:
        if ": " not in title:
            problems.append(
                "Title has no 'type: description' prefix. "
                "Fix: start with a type, then a colon and one space."
            )
        else:
            head = title.split(": ", 1)[0]
            type_part = re.split(r"[(!]", head, maxsplit=1)[0]
            found_specific = False
            if type_part not in TYPES:
                found_specific = True
                problems.append(
                    "Title type is not allowed. Fix: use one of these, in lowercase: "
                    + ", ".join(TYPES)
                    + "."
                )
            scope = re.search(r"\((.*?)\)", head)
            if scope and not re.fullmatch(r"[a-z0-9-]+", scope.group(1)):
                found_specific = True
                problems.append(
                    "Title scope must use only lowercase letters, digits and hyphens. "
                    "Fix: write e.g. fix(db), not fix(DB)."
                )
            if not found_specific:
                problems.append(
                    "Title must look like 'type(scope)!: description' "
                    "with one space after the colon. Fix: copy the example format."
                )
    if ": " in title:
        desc = title.split(": ", 1)[1]
        if len(desc.split()) < 3 or len(desc) < 10:
            problems.append(
                "Title description needs at least 3 words and 10 characters. "
                "Fix: say what changed, e.g. 'handle expired tokens on refresh'."
            )
        if desc.endswith("."):
            problems.append("Title must not end with a period. Fix: remove the final period.")
    return problems


def _body_problems(body):
    text = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    headings = list(re.finditer(r"^## (.*?)[ \t]*$", text, flags=re.M))
    sections = {}
    for i, match in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        sections.setdefault(match.group(1).strip().lower(), text[match.end() : end])
    problems = []
    for key, label in REQUIRED_SECTIONS:
        if key not in sections:
            problems.append(
                f"PR body has no '## {label}' section. "
                f"Fix: add the heading '## {label}' and explain it under it."
            )
        elif len(re.sub(r"\s", "", sections[key])) < 20:
            problems.append(
                f"The '## {label}' section needs at least 20 non-whitespace characters "
                "(HTML comments do not count). "
                "Fix: write a sentence or two under it."
            )
    return problems


def problems(title, body):
    """Return a list of fixed, plain-text problem messages; empty means the PR passes."""
    return _title_problems(title or "") + _body_problems(body or "")


def main():
    title = os.environ.get("PR_TITLE", "")
    body = os.environ.get("PR_BODY", "")
    found = problems(title, body)
    if not found:
        print("OK")
        return 0
    for problem in found:
        print(f"::error::{problem}")
    print(f"Example of a valid title: {EXAMPLE_TITLE}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
