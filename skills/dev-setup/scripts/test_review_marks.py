"""Tests for review_marks.py: the reviewer's mark on the head of a PR (S-2.29)."""

import re
import sys
from pathlib import Path

import pytest
import review_marks

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "hooks"))
import reviewer_session  # noqa: E402

HEAD, OLD = "a" * 40, "b" * 40


def review(body: str, sha: str = HEAD, url: str = "https://x/r") -> dict:
    return {"body": body, "commit_id": sha, "html_url": url}


@pytest.mark.parametrize("name", ["approved", "repair", "dolev"])
def test_each_mark_on_the_head(name):
    body = f"## סוקר לפני מיזוג\nתוצאה\n{review_marks.MARKS[name]}\n"
    found = review_marks.review_on_head([review(body)], HEAD)
    assert found["mark"] == name
    assert found["url"] == "https://x/r"


def test_mark_of_an_old_head_does_not_count():
    body = review_marks.MARKS["approved"]
    assert review_marks.review_on_head([review(body, OLD)], HEAD) is None


def test_newest_review_wins():
    reviews = [
        review(review_marks.MARKS["repair"]),
        review(review_marks.MARKS["approved"]),
    ]
    assert review_marks.review_on_head(reviews, HEAD)["mark"] == "approved"


def test_mark_not_on_last_line_is_text():
    body = f"{review_marks.MARKS['approved']}\nואז עוד שורה"
    assert review_marks.review_on_head([review(body)], HEAD) is None


def test_no_reviews_is_none():
    assert review_marks.review_on_head([], HEAD) is None
    assert review_marks.review_on_head([review("")], HEAD) is None


def test_dolev_carries_the_reason():
    body = f"## סוקר לפני מיזוג\nהתוכנית משתנה\nפרטים\n{review_marks.MARKS['dolev']}"
    found = review_marks.review_on_head([review(body)], HEAD)
    assert found["reason"] == "התוכנית משתנה"


def test_marks_match_the_hook_and_the_skill():
    assert review_marks.MARKS["approved"] == reviewer_session.APPROVAL_MARK
    skill = (ROOT / "skills/dev-merge-review/SKILL.md").read_text(encoding="utf-8")
    written = set(re.findall(r"<!-- pre-merge-review: \w+ -->", skill))
    assert written == set(review_marks.MARKS.values())
