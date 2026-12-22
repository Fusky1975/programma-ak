"""Whole turns played with random orders (``random_play.py``): no order may crash, leave no line, print an unrendered
template mark or break the bookkeeping -- apart from the faults already found and not yet corrected, listed below. Take
a line out of the list when its fault is corrected."""

from __future__ import annotations

import re
from collections import Counter

import pytest

from random_play import play

# Found by the first runs (2026-12-22) and still open.
KNOWN_FAULTS = (
    # Leave hands armies to a character in another province; the two then can't move together.
    r"army \d+ is not where its commander #\d+ is",
    r"LMOVE: ValueError: all armies must move together",
    # A Move refused without its sentence.
    r"LMOVE: NonAdjacentMoveError",
    r"LMOVE left no line \(MoveExecutionResult, None, blocked by neutral\)",
    # A phase of a chase in which the pursuer neither finds anyone nor moves.
    r"PURSUE left no line \(PursueExecutionResult, None, did not catch up this phase\)",
    # The target (or the recipient) is gone, or the order is not allowed: nothing is told.
    r"PURSUE left no line \(PursueExecutionResult, None, pursuer or target not found\)",
    r"TRAIL left no line \(TrailExecutionResult, None, trailer or target not found\)",
    r"(FIRE|HIRE) left no line \(\w+, None, hero not found\)",
    r"TRADE left no line \(TradeExecutionResult, False, "
    r"(recipient not found|only a King may Give Gold|gold Give recipient must belong to a different Kingdom)\)",
)


@pytest.mark.parametrize("seed", (1, 9))
def test_a_game_of_random_orders(tmp_path, seed):
    orders: Counter = Counter()
    problems = play(tmp_path, seed, 2, actions=orders)

    new = [text for text in problems if not any(re.search(fault, text) for fault in KNOWN_FAULTS)]
    assert new == []
    assert sum(orders.values()) > 60  # the random forms are still being accepted, not all refused


def test_the_same_seed_plays_the_same_game(tmp_path):
    first_orders: Counter = Counter()
    second_orders: Counter = Counter()
    first = play(tmp_path / "a", 9, 1, actions=first_orders)
    assert (play(tmp_path / "b", 9, 1, actions=second_orders), second_orders) == (first, first_orders)
