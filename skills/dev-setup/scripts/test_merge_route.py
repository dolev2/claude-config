import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import merge_route  # noqa: E402
from follow_ups import task_key  # noqa: E402
from watch_children import MARKER  # noqa: E402

REPO = "https://api.github.com/repos/acme/widgets/issues"
PRODUCT = "**מוצר:** המסך של הלקוחות בלי עיצוב."
PROCESS = "**תהליך:** מה קרה: ... הכלל המוצע: ... הריפו: dolev2/claude-config."
NONE = "סקירת קוד: אין ממצאים.\n\n#### משימות המשך\nאין משימות המשך\n"


def issue(labels=()):
    return {"number": 1, "labels": [{"name": name} for name in labels]}


def comment(body):
    return {"issue_url": f"{REPO}/1", "body": body}


def hand_off(*tasks):
    listed = "\n".join(f"{i}. {task}" for i, task in enumerate(tasks, 1))
    return f"סקירת קוד: 1 ממצא.\n\n#### משימות המשך\n{listed}\n\nהשלב הבא: מיזוג."


def decided(*tasks, orchestrator=False):
    lines = "\n".join(f"<!-- follow-up: {task_key(t)} -->" for t in tasks)
    return (MARKER + "\n" if orchestrator else "") + lines + "\nמוצר: לבקלוג."


def codes(result):
    return [reason["code"] for reason in result["reasons"]]


def test_no_follow_ups_goes_to_the_reviewer():
    result = merge_route.route(issue(), [comment(NONE)])
    assert result["route"] == "reviewer" and result["reasons"] == []
    assert result["line"] == merge_route.GOES_TO_REVIEWER


def test_costs_money_goes_to_dolev():
    result = merge_route.route(issue(["costs-money"]), [comment(NONE)])
    assert result["route"] == "dolev" and codes(result) == ["costs-money"]


def test_a_follow_up_with_no_decision_goes_to_dolev_with_its_key():
    result = merge_route.route(issue(), [comment(hand_off(PRODUCT))])
    assert codes(result) == ["follow-up-undecided"]
    assert result["reasons"][0]["key"] == task_key(PRODUCT)
    assert result["reasons"][0]["text"].startswith("**מוצר:**")


@pytest.mark.parametrize("orchestrator", [True, False])
def test_a_decision_line_after_the_hand_off_decides_it(orchestrator):
    comments = [
        comment(hand_off(PRODUCT)),
        comment(decided(PRODUCT, orchestrator=orchestrator)),
    ]
    assert merge_route.route(issue(), comments)["route"] == "reviewer"


def test_a_decision_line_inside_a_hand_off_does_not_count():
    body = hand_off(PRODUCT) + "\n" + decided(PRODUCT)
    assert codes(merge_route.route(issue(), [comment(body)])) == ["follow-up-undecided"]


def test_no_hand_off_goes_to_dolev():
    result = merge_route.route(issue(), [comment("שאלה על התוכנית.")])
    assert codes(result) == ["no-hand-off"]


def test_a_task_a_repair_round_repeats_is_one_reason():
    comments = [comment(hand_off(PRODUCT)), comment(hand_off(PRODUCT))]
    assert codes(merge_route.route(issue(), comments)) == ["follow-up-undecided"]


def test_two_reasons_together_and_only_the_undecided_task():
    comments = [comment(hand_off(PRODUCT, PROCESS)), comment(decided(PRODUCT))]
    result = merge_route.route(issue(["costs-money"]), comments)
    assert codes(result) == ["costs-money", "follow-up-undecided"]
    assert result["reasons"][1]["key"] == task_key(PROCESS)


def test_main_prints_the_route(monkeypatch, capsys):
    monkeypatch.setattr(merge_route, "api", lambda path: issue(["costs-money"]))
    monkeypatch.setattr(merge_route, "api_list", lambda path: [comment(NONE)])
    merge_route.main(["1", "--repo", "acme/widgets"])
    result = json.loads(capsys.readouterr().out)
    assert result["route"] == "dolev" and codes(result) == ["costs-money"]


def test_a_number_that_is_not_one_exits_2():
    with pytest.raises(SystemExit) as stop:
        merge_route.main(["twelve", "--repo", "acme/widgets"])
    assert stop.value.code == 2


def test_a_heading_with_no_task_is_a_gap_for_dolev():
    body = "#### משימות המשך\n\nהשלב הבא: מיזוג."
    assert codes(merge_route.route(issue(), [comment(body)])) == ["hand-off-gap"]


def test_a_task_with_no_kind_is_a_gap_not_an_undecided_task():
    result = merge_route.route(issue(), [comment(hand_off("המסך בלי עיצוב."))])
    assert codes(result) == ["hand-off-gap"]


def test_a_spec_issue_reads_only_costs_money():
    assert merge_route.route(issue(), [], spec=True)["route"] == "reviewer"
    result = merge_route.route(issue(["costs-money"]), [], spec=True)
    assert codes(result) == ["costs-money"]


def test_the_line_joins_the_reasons():
    result = merge_route.route(issue(["costs-money"]), [comment(hand_off(PRODUCT))])
    assert (
        result["line"].startswith("המשימה עולה כסף") and "**מוצר:**" in result["line"]
    )
