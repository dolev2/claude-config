"""The pre-merge reviewer's mark on a PR's head (S-1.99, S-2.29).

The reviewer writes one PR review per round for the head it read, and the last line
of its body is the mark of the result (`skills/dev-merge-review/SKILL.md`, step 4).
A review written from a cloud session also ends with that session's footer, which
is read past (cloud_signature.py):

    approved   the PR is right; the reviewer merges it
    repair     a deviation inside the Plan; the issue goes to `status:needs-repair`
    dolev      the PR goes to Dolev, with the reason in the review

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
# A paragraph that opens with "למה ...:" or "הסיבה:" holds the reviewer's explanation.
# A list item does not open that way: it starts with its number or dash.
REASON_LABEL = re.compile(r"(?:למה [^:]*|הסיבה):\s*")
# How the paragraph of the result opens: the words that only repeat where the PR goes.
RESULT_OPENING = re.compile(
    r"(?:התוצאה:\s*)?"
    r"(?:(?:ה-PR )?(?:עובר|הולך) לדולב)?"
    r"(?:,? ו?לא מוזג)?"
    r"[.,]?\s*"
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


def paragraphs_of(body: str) -> list[str]:
    """Each paragraph of a review as one line, without headings, marks and bold."""
    paragraphs, lines = [], []
    for raw in [*unsigned(body).splitlines(), ""]:
        line = raw.strip().removesuffix("\\").replace("**", "").strip()
        is_heading = MARKDOWN_HEADING.match(line) or line == HEADING
        if line and not is_heading and not line.startswith("<!--"):
            lines.append(line)
        elif lines:
            paragraphs.append(" ".join(lines))
            lines = []
    return paragraphs


def reason_of(body: str) -> str:
    """The reviewer's explanation, as one line; "" when the review gives none.

    A labelled paragraph ("למה ...:", "הסיבה:") wins. Without one it is the first
    paragraph, the result, after its opening words, or the next one when nothing
    is left of it.
    """
    paragraphs = paragraphs_of(body)
    for paragraph in paragraphs:
        label = REASON_LABEL.match(paragraph)
        if label and paragraph[label.end() :]:
            return paragraph[label.end() :]
    if not paragraphs:
        return ""
    result = paragraphs[0][RESULT_OPENING.match(paragraphs[0]).end() :]
    return result or next(iter(paragraphs[1:]), "")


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
