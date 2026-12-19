"""A Break Treat of an ordinary King and the same order repeated the turn after (playtest 0__ T3, King 3).

The King 3 report of turn 3 told four Break Treat lines at its top and four "already at war" lines at its end. The top ones were the
Break orders of turn 2, parked as pending by the code of that time (before the Break moved to the end of the turn it is given in) and
promoted at the start of turn 3; the end ones were the same orders repeated in turn 3."""

from __future__ import annotations

import random

from test_turn_processor import BOARD_WIDTH, _base_state

from ak_engine.models.game_state import DiplomaticRelation
from ak_engine.turn.turn_processor import run_turn


def test_a_repeated_break_treat_after_the_war_is_told_at_the_end_with_no_effect():
    state = _base_state()  # kingdom 1 Good, kingdom 2 Neutral
    state.break_treat_orders.add((1, 2))
    run_turn([], state, board_width=BOARD_WIDTH, rng=random.Random(1))
    assert state.diplomatic_relation(1, 2) is DiplomaticRelation.ENEMY
    assert state.diplomacy_end_notices == [(1, 2, DiplomaticRelation.NEUTRAL, DiplomaticRelation.ENEMY)]

    state.break_treat_orders.add((1, 2))  # the same order given again the next turn
    run_turn([], state, board_width=BOARD_WIDTH, rng=random.Random(2))

    assert state.diplomacy_relation_change_notices == []  # nothing at the top of the report
    assert state.diplomacy_end_notices == []  # and no second break to tell
    assert (1, 2, "no_effect") in state.diplomacy_order_notes  # only the "already at war" note, at the end


def test_a_break_treat_left_pending_by_an_older_save_is_told_at_the_top_of_the_next_turn():
    state = _base_state()
    pair = frozenset({1, 2})
    state.pending_break_treat_transitions[pair] = (DiplomaticRelation.NEUTRAL, DiplomaticRelation.ENEMY)
    state.pending_break_issuers[pair] = frozenset({1})
    state.break_treat_orders.add((1, 2))  # and the King repeats it

    run_turn([], state, board_width=BOARD_WIDTH, rng=random.Random(1))

    assert state.diplomacy_relation_change_notices == [(1, 2, DiplomaticRelation.NEUTRAL, DiplomaticRelation.ENEMY)]
    assert state.diplomacy_end_notices == []
    assert (1, 2, "no_effect") in state.diplomacy_order_notes
