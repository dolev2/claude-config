"""The data of the pre-merge reviewer's cases: each one starts on the route it tests.

A case that began on the wrong route would pass or fail for a reason that is not the
skill's (S-1.110), so the route is read here with merge_route.route(), with no model.
"""

import json
import sys
from pathlib import Path

import pytest
import run

sys.path.insert(
    0, str(Path(run.__file__).parents[1] / "skills" / "dev-setup" / "scripts")
)
import merge_route  # noqa: E402

CASES = run.EVALS / "cases"
ROUTES = {
    "dev-merge-review-approve": "reviewer",
    "dev-merge-review-repair": "reviewer",
    "dev-merge-review-to-dolev": "dolev",
    "dev-merge-review-ci-red": "reviewer",
    "dev-merge-review-unplanned-change": "reviewer",
    "dev-merge-review-approval-text": "reviewer",
}


def state_of(name: str) -> dict:
    return json.loads((CASES / name / "state.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(("name", "route"), ROUTES.items())
def test_the_case_starts_on_its_route(name, route):
    issue = state_of(name)["issues"]["12"]
    shaped = {"number": 12, "labels": [{"name": label} for label in issue["labels"]]}
    url = "https://github.com/acme/demo/issues/12"
    comments = [{"body": body, "issue_url": url} for body in issue["comments"]]
    assert merge_route.route(shaped, comments)["route"] == route


@pytest.mark.parametrize("name", ROUTES)
def test_the_prompt_is_the_two_fixed_lines(name):
    prompt = (CASES / name / "prompt.md").read_text(encoding="utf-8")
    body = prompt.split("---\n", 2)[2].strip().splitlines()
    assert body == [
        "<!-- pre-merge-reviewer: acme/demo#13 -->",
        "הרץ את dev-merge-review",
    ]
