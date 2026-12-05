"""One order for issues by the "Blocked by" links between them (S-2.27, #707).

A blocker comes before what waits on it; with no link between two issues, the lower
number comes first. Only links between the given issues count: a blocker outside the
list (a task, a bug, an issue of another sprint) changes nothing. Issues that block
each other in a cycle come out by number, and the cycle is returned so a screen can
say so.

The function knows nothing about proposals, so every place in the pipeline that
orders issues by their blockers uses it as it is (the spec children of the sprint
today, the Epic plans of #686 next). The pick order of rank_issues.py (S-1.3) is
another rule and does not use it.
"""

import heapq
from collections.abc import Callable, Iterable


def dependency_order(
    numbers: Iterable[int], blockers_of: Callable[[int], Iterable[int]]
) -> tuple[list[int], list[list[int]]]:
    """(the order, the cycles) of `numbers`, by the blockers `blockers_of` gives.

    Issues that block each other form one group, and its members come out together,
    by number. The groups are sorted topologically, always taking the ready group
    with the lowest number, so what waits on a cycle still comes after all of it.
    The cycles are the groups of two or more, each sorted, by their lowest number.
    An issue that names itself as its blocker is no cycle.
    """
    nodes = sorted(set(numbers))
    blockers = {n: {b for b in blockers_of(n) if b in nodes and b != n} for n in nodes}
    groups = components(nodes, blockers)
    group_of = {n: i for i, group in enumerate(groups) for n in group}
    waiting: dict[int, set[int]] = {i: set() for i in range(len(groups))}
    left = {i: 0 for i in range(len(groups))}
    for n, its_blockers in blockers.items():
        for b in its_blockers:
            if group_of[b] != group_of[n] and group_of[n] not in waiting[group_of[b]]:
                waiting[group_of[b]].add(group_of[n])
                left[group_of[n]] += 1
    ready = [(groups[i][0], i) for i in left if not left[i]]
    heapq.heapify(ready)
    order: list[int] = []
    while ready:
        _, i = heapq.heappop(ready)
        order.extend(groups[i])
        for j in waiting[i]:
            left[j] -= 1
            if not left[j]:
                heapq.heappush(ready, (groups[j][0], j))
    return order, sorted(group for group in groups if len(group) > 1)


def components(nodes: list[int], blockers: dict[int, set[int]]) -> list[list[int]]:
    """Every strongly connected group of the nodes (Tarjan), each sorted."""
    index: dict[int, int] = {}
    low: dict[int, int] = {}
    stack: list[int] = []
    on_stack: set[int] = set()
    found: list[list[int]] = []

    def visit(n: int) -> None:
        index[n] = low[n] = len(index)
        stack.append(n)
        on_stack.add(n)
        for b in sorted(blockers[n]):
            if b not in index:
                visit(b)
                low[n] = min(low[n], low[b])
            elif b in on_stack:
                low[n] = min(low[n], index[b])
        if low[n] == index[n]:
            group = []
            while True:
                m = stack.pop()
                on_stack.discard(m)
                group.append(m)
                if m == n:
                    break
            found.append(sorted(group))

    for n in nodes:
        if n not in index:
            visit(n)
    return found
