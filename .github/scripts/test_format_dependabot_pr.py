#!/usr/bin/env python3
"""Tests for format_dependabot_pr.py.

Run with: python3 .github/scripts/test_format_dependabot_pr.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import check_pr  # noqa: E402
from format_dependabot_pr import new_body, new_title  # noqa: E402

VALID_TITLE = "fix(db): handle expired tokens on refresh"
VALID_BODY = """## What
Adds a format check that runs on every pull request.

## Why
Reviewers need a clear title and description before they review.

## Testing
Ran the checker unit tests locally with python3.
"""


def dependabot_body(package, old, new, notes):
    return (
        f"Bumps [{package}](https://github.com/example/{package}) from {old} to {new}.\n"
        "<details>\n<summary>Release notes</summary>\n\n"
        f"## {new}\n\n* Fixes a parsing edge case.\n* Improves performance.\n\n"
        f"## {old}\n\n{notes}\n\n</details>\n"
    )


REAL_CASES = [
    (
        "chore(deps-dev): bump postcss-selector-parser from 6.1.4 to 6.1.6 in /frontend",
        dependabot_body("postcss-selector-parser", "6.1.4", "6.1.6", "* Older note."),
    ),
    (
        "chore(deps): bump glob, @capacitor/cli and eslint-config-next in /frontend",
        "Bumps [glob](https://github.com/isaacs/node-glob), "
        "[@capacitor/cli](https://github.com/ionic-team/capacitor) "
        "and [eslint-config-next](https://github.com/vercel/next.js) with 3 updates.\n\n"
        "<details>\n<summary>Release notes</summary>\n\n## 11.0.0\n\n"
        "* Drops Node 14.\n\n</details>\n",
    ),
    (
        "chore(deps): bump next from 14.2.35 to 16.5.3 in /frontend",
        dependabot_body("next", "14.2.35", "16.5.3", "* Previous release notes."),
    ),
]

LONG_TITLE = (
    "chore(deps): bump some-very-long-package-name-for-testing and another-long-package-name "
    "from 1.0.0 to 2.0.0 in /frontend"
)
assert len(LONG_TITLE) > 72 and len(LONG_TITLE.rsplit(" in /", 1)[0]) > 72

# Real Dependabot titles become valid after the suffix is removed, and their bodies validate.
for title, body in REAL_CASES:
    fixed_title = new_title(title)
    fixed_body = new_body(body)
    assert " in /" not in fixed_title, fixed_title
    assert check_pr.problems(fixed_title, fixed_body) == [], (
        fixed_title,
        check_pr.problems(fixed_title, fixed_body),
    )
    assert "## 6.1.6" not in fixed_body and "Older note" not in fixed_body
    assert "## 16.5.3" not in fixed_body and "Previous release notes" not in fixed_body
    assert "## 11.0.0" not in fixed_body and "Drops Node 14" not in fixed_body

# Over-long title: shortened at a word boundary, ends with an ellipsis, still valid.
long_fixed = new_title(LONG_TITLE)
assert len(long_fixed) <= 72, len(long_fixed)
assert long_fixed.endswith("\u2026") and not long_fixed.endswith("..."), long_fixed
assert " in /" not in long_fixed
long_body = new_body(
    dependabot_body("some-very-long-package-name-for-testing", "1.0.0", "2.0.0", "* Note.")
)
assert check_pr.problems(long_fixed, long_body) == [], check_pr.problems(long_fixed, long_body)

# Running twice gives the same result.
for title, body in REAL_CASES + [(LONG_TITLE, "")]:
    once_t = new_title(title)
    once_b = new_body(body)
    assert new_title(once_t) == once_t
    assert new_body(once_b) == once_b

# Empty body gets the full set of sections and passes.
empty_fixed = new_body("")
assert check_pr.problems(VALID_TITLE, empty_fixed) == [], check_pr.problems(
    VALID_TITLE, empty_fixed
)
assert "Updates dependencies, as listed in the title." in empty_fixed

# CRLF body passes and loses its carriage returns.
crlf_body = dependabot_body("next", "14.2.35", "16.5.3", "* Note.").replace("\n", "\r\n")
crlf_fixed = new_body(crlf_body)
assert "\r" not in crlf_fixed
assert "## 16.5.3" not in crlf_fixed
assert check_pr.problems(VALID_TITLE, crlf_fixed) == []

# Release notes never reach the result, even when the bump paragraph is valid.
notes_body = dependabot_body("glob", "10.0.0", "10.4.5", "SECRET-RELEASE-NOTE-TEXT")
assert "SECRET-RELEASE-NOTE-TEXT" not in new_body(notes_body)

# A valid human title and body stay unchanged.
assert new_title(VALID_TITLE) == VALID_TITLE
assert new_body(VALID_BODY) == VALID_BODY

print("OK")
