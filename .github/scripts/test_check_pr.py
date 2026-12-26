#!/usr/bin/env python3
"""Tests for check_pr.py. Run with: python3 .github/scripts/test_check_pr.py"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from check_pr import problems  # noqa: E402

CHECK = os.path.join(HERE, "check_pr.py")
TEMPLATE = os.path.join(HERE, "..", "pull_request_template.md")

VALID_TITLE = "fix(db): handle expired tokens on refresh"
VALID_BODY = """## What
Adds a format check that runs on every pull request.

## Why
Reviewers need a clear title and description before they review.

## Testing
Ran the checker unit tests locally with python3.
"""


def run_main(env):
    result = subprocess.run(
        [sys.executable, CHECK],
        env={"PATH": os.environ.get("PATH", "")} | env,
        capture_output=True,
        text=True,
    )
    return result.returncode, result.stdout, result.stderr


# Title and body pass together.
assert problems(VALID_TITLE, VALID_BODY) == [], "valid title and body must pass"

# Title forms.
assert problems("fix(db): handle expired tokens on refresh", VALID_BODY) == []
assert problems("feat!: drop legacy export endpoint", VALID_BODY) == []
assert problems("feat(api)!: drop legacy export endpoint", VALID_BODY) == []
assert problems("add login lock after repeated failures", VALID_BODY), "missing type must fail"
assert problems("feature(api): add login lock after failures", VALID_BODY), "unknown type must fail"
assert problems("Feat(api): add login lock after failures", VALID_BODY), "uppercase type must fail"
assert problems("fix(DB): handle expired tokens on refresh", VALID_BODY), (
    "uppercase scope must fail"
)
assert problems("fix: lock login", VALID_BODY), "2-word description must fail"
assert problems("fix: handle expired tokens on refresh.", VALID_BODY), "trailing period must fail"

# Length limit: exactly 72 passes, 73 fails.
title72 = "fix: " + "abcdefghij " * 6 + "a"
title73 = title72 + "b"
assert len(title72) == 72 and len(title73) == 73
assert problems(title72, VALID_BODY) == [], "72-character title must pass"
assert problems(title73, VALID_BODY), "73-character title must fail"

# Body rules.
assert problems(VALID_TITLE, ""), "empty body must fail"
assert problems(VALID_TITLE, None), "None body must fail"
no_why = (
    VALID_BODY.split("## Why")[0] + "## Testing\nRan the checker unit tests locally with python3.\n"
)
assert problems(VALID_TITLE, no_why), "missing Why must fail"
comment_only = (
    "## What\nAdds a format check that runs on every pull request.\n\n"
    "## Why\nReviewers need a clear title and description.\n\n"
    "## Testing\n<!-- describe how you tested -->\n"
)
assert problems(VALID_TITLE, comment_only), "Testing holding only an HTML comment must fail"
assert problems(VALID_TITLE, VALID_BODY.replace("\n", "\r\n")) == [], "CRLF body must pass"

# The unmodified PR template must fail.
with open(TEMPLATE, encoding="utf-8") as fh:
    template = fh.read()
template_problems = problems(VALID_TITLE, template)
assert template_problems, "unmodified PR template must fail"
assert len(template_problems) == 3, "template should fail all three sections"

# main(): environment handling and no raw echo of untrusted text.
code, out, err = run_main({"PR_TITLE": VALID_TITLE, "PR_BODY": VALID_BODY})
assert code == 0 and out.strip() == "OK", (code, out, err)

code, out, err = run_main({"PR_TITLE": VALID_TITLE, "PR_BODY": ""})
assert code == 1 and "::error::" in out, (code, out, err)

code, out, err = run_main({"PR_TITLE": VALID_TITLE})
assert code == 1 and "::error::" in out and "Traceback" not in err, (code, out, err)

code, out, err = run_main(
    {"PR_TITLE": "bad MARKERXYZ title that is long enough", "PR_BODY": VALID_BODY}
)
assert code == 1 and "::error::" in out and "MARKERXYZ" not in out, (code, out, err)

print("OK")
