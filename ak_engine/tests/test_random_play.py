"""Whole turns played with random orders (``random_play.py``): no order may crash, leave no line, print an unrendered
template mark or break the bookkeeping."""

from __future__ import annotations

from collections import Counter

import pytest

from random_play import play


@pytest.mark.parametrize("seed", (1, 9))
def test_a_game_of_random_orders(tmp_path, seed):
    orders: Counter = Counter()

    assert play(tmp_path, seed, 2, actions=orders) == []
    assert sum(orders.values()) > 60  # the random forms are still being accepted, not all refused


def test_the_same_seed_plays_the_same_game(tmp_path):
    first_orders: Counter = Counter()
    second_orders: Counter = Counter()
    first = play(tmp_path / "a", 9, 1, actions=first_orders)
    assert (play(tmp_path / "b", 9, 1, actions=second_orders), second_orders) == (first, first_orders)
