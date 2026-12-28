"""The pre-merge reviewer's mark on a PR's head (S-1.99, S-2.29).

The reviewer writes one PR review per round for the head it read, and the last line
of its body is the mark of the result (`skills/dev-merge-review/SKILL.md`, step 4):

    approved   the PR is right; the reviewer merges it
    repair     a deviation inside the Plan; the issue goes to `status:needs-repair`
    dolev      the PR goes to Dolev, with the reason in the review

A review written from a cloud session also ends with that session's footer, which
is read past (cloud_signature.py).

sprint_state.py reads the newest review of the current head, so a check with no
memory knows whether the reviewer has finished. A scripts file cannot import from
`hooks/`, so the marks live here, and test_review_marks.py compares them with
`APPROVAL_MARK` of `hooks/reviewer_session.py` and the text of the skill.
"""

import re

from cloud_signature import unsigned
from gh_rest import api_list

APPROVED = "approved"
REPAIR = "repair"
DOLEV = "dolev"
MARKS = {
    APPROVED: "<!-- pre-merge-review: approved -->",
    REPAIR: "<!-- pre-merge-review: repair -->",
    DOLEV: "<!-- pre-merge-review: dolev -->",
}
HEADING = "סוקר לפני מיזוג"
MARKDOWN_HEADING = re.compile(r"#{1,6}\s")
LIST_ITEM = re.compile(r"(?:\d+\.|[-*])\s")
# A paragraph that opens with "למה ...:" or "הסיבה ...:" holds the explanation.
REASON_LABEL = re.compile(r"(?:למה|הסיבה)[^:.]{0,40}:(?=\s|$)\s*")
# How the result opens: the words that only repeat where the PR goes.
RESULT_OPENING = re.compile(
    r"(?:ה?תוצאה:\s*)?"
    r"(?:(?:ה-PR )?(?:עובר|הולך) לדולב)?"
    r"(?:,? ו?לא מוזג)?"
    r"(?:[.,:]\s*(?:ו(?=ה))?)?\s*"
)


def mark_of(body: str) -> str | None:
    """The result a review body ends with, or None.

    Only the last non-empty line before the cloud footer counts: a mark quoted
    anywhere else is text.
    """
    lines = [line.strip() for line in unsigned(body).splitlines() if line.strip()]
    if not lines:
        return None
    return next((name for name, text in MARKS.items() if lines[-1] == text), None)


def paragraphs_of(body: str) -> list[str | None]:
    """A review as paragraphs of one line each, without marks, bold and footer.

    A list item starts a paragraph of its own, and a heading other than the
    reviewer's title is None.
    """
    paragraphs, lines = [], []
    for raw in [*unsigned(body).splitlines(), ""]:
        line = raw.strip().removesuffix("\\").replace("**", "").strip()
        is_heading = bool(MARKDOWN_HEADING.match(line)) or line == HEADING
        is_text = bool(line) and not is_heading and not line.startswith("<!--")
        if lines and (not is_text or LIST_ITEM.match(line)):
            paragraphs.append(" ".join(lines))
            lines = []
        if is_text:
            lines.append(line)
        elif is_heading and line.lstrip("#").strip() != HEADING:
            paragraphs.append(None)
    return paragraphs


def reason_of(body: str) -> str:
    """The reviewer's explanation, as one line; "" when the review gives none.

    A labelled paragraph ("למה ...:", "הסיבה ...:") wins. Without one it is the
    opening of the review, after the words that repeat the result: the paragraphs
    before the first heading, list or title of a section.
    """
    paragraphs = paragraphs_of(body)
    for paragraph in filter(None, paragraphs):
        label = REASON_LABEL.match(paragraph)
        if label and paragraph[label.end() :]:
            return paragraph[label.end() :]
    opening = []
    for paragraph in paragraphs:
        if not paragraph or LIST_ITEM.match(paragraph) or paragraph.endswith(":"):
            break
        opening.append(paragraph)
    if opening:
        opening[0] = opening[0][RESULT_OPENING.match(opening[0]).end() :]
    return " ".join(filter(None, opening))


def review_on_head(reviews: list[dict], head_sha: str) -> dict | None:
    """{mark, url, reason} of the newest marked review written for `head_sha`.

    A review of an older head never counts (a repair round brings a new head and a
    new reviewer); the newest one wins, by order in the list GitHub returns.
    A short sha in `commit_id` is not expected: GitHub writes the full one.
    """
    found = None
    for review in reviews:
        if review.get("commit_id") != head_sha:
            continue
        mark = mark_of(review.get("body") or "")
        if mark is None:
            continue
        found = {
            "mark": mark,
            "url": review.get("html_url"),
            "reason": reason_of(review.get("body") or "") if mark == DOLEV else "",
        }
    return found


def reviews_of(repo: str, pr: int) -> list[dict]:
    """The PR's reviews, oldest first."""
    return api_list(f"repos/{repo}/pulls/{pr}/reviews")
