"""dependency_order.py: blockers first, then by number, and the cycles (S-2.27)."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from dependency_order import dependency_order  # noqa: E402

# The proposals of the MVP sprint in ChargingManagement (#683): #184 waits on #182,
# #185 on #184, and the field check #171 on all the others.
MVP = [112, 171, 182, 184, 185, 186]
MVP_LINKS = {184: [182], 185: [184], 171: [112, 182, 184, 185, 186]}


def links(table):
    return lambda n: table.get(n, [])


def test_the_mvp_sprint_in_dependency_order():
    order, found = dependency_order(MVP, links(MVP_LINKS))
    assert order.index(182) < order.index(184) < order.index(185)
    assert order[-1] == 171
    assert order == [112, 182, 184, 185, 186, 171]
    assert found == []


def test_without_links_by_number():
    order, found = dependency_order(reversed(MVP), links({}))
    assert order == MVP
    assert found == []


def test_a_cycle_comes_out_by_number_and_is_named():
    order, found = dependency_order([30, 20, 10], links({20: [30], 30: [20]}))
    assert order == [10, 20, 30]
    assert found == [[20, 30]]


def test_what_waits_on_a_cycle_comes_after_it():
    order, found = dependency_order([1, 2, 3], links({1: [3], 2: [3], 3: [2]}))
    assert order == [2, 3, 1]
    assert found == [[2, 3]]


def test_a_blocker_outside_the_list_changes_nothing():
    order, _ = dependency_order([5, 7], links({5: [99], 7: [1]}))
    assert order == [5, 7]


def test_an_empty_list():
    assert dependency_order([], links({})) == ([], [])


def test_an_issue_that_blocks_itself_is_no_cycle():
    order, found = dependency_order([4, 3], links({4: [4]}))
    assert order == [3, 4]
    assert found == []
