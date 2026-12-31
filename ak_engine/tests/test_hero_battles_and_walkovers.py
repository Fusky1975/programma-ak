"""A Hero's battle is told in his own letter, not in the King's report; a province lost without a battle is told in the
report of the King who held it (user, 2026-12-31)."""

from __future__ import annotations

import random
from unittest.mock import patch

from ak_engine.models.enums import Ability
from ak_engine.report.turn_report import compose_letter_report, record_battle_narratives, record_battle_world_events
from ak_engine.turn.turn_processor import TurnLeader, run_turn

from test_turn_processor import (
    BOARD_WIDTH, ORIGIN, ORIGIN2, TARGET, ArmyState, ArmyType, LeaderState, Quality, _base_state, _leader_with_phase,
    _lmove_phase,
)


def _state(*, defender_is_king: bool | None):
    """Kingdom 1's King marches on TARGET, held by Kingdom 2 and defended by its King, a Hero, or (``None``) nobody."""

    state = _base_state()
    del state.armies[201]  # the Garrison of the common setup
    state.add_leader(LeaderState(10, 1, "Aldric", ORIGIN, is_king=True))
    state.add_army(ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, ORIGIN, movement_points=5, commanded_by=10))
    state.add_army(ArmyState(102, 1, ArmyType.LEGION, Quality.ELITE, ORIGIN, movement_points=5, commanded_by=10))
    state.add_leader(LeaderState(30, 2, "Dain", TARGET if defender_is_king is False else ORIGIN2, is_king=False))
    state.add_leader(LeaderState(31, 2, "Thora", TARGET if defender_is_king else ORIGIN2, is_king=True))
    if defender_is_king is not None:
        commander = 31 if defender_is_king else 30
        state.add_army(ArmyState(201, 2, ArmyType.BOWMEN, Quality.AVERAGE, TARGET, movement_points=5, commanded_by=commander))
    return state


def _report_of_kingdom_2(state) -> tuple[str, str]:
    """(ACTION REPORT, LETTER REPORTS) as Kingdom 2 reads them after Kingdom 1's Move."""

    orders = [TurnLeader(_leader_with_phase(10, "Aldric", "P0", _lmove_phase("P0", TARGET)), 1)]
    with (
        patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *args, **kwargs: None),
        patch("ak_engine.turn.turn_processor._replenish_turn_scoped_state"),
    ):
        results = run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))
    record_battle_world_events(state, results, random.Random(2))
    record_battle_narratives(state, results, random.Random(2))
    lines = compose_letter_report(
        results, state, 2, random.Random(3), board_width=BOARD_WIDTH, pascal_layout=True,
        ability_names={a: a.name.title() for a in Ability},
    )
    text = " ".join(" ".join(lines).split())
    action, _, letters = text.partition("LETTER REPORTS")
    return action, letters


def test_the_battle_a_hero_commanded_is_told_in_his_letter_only():
    action, letters = _report_of_kingdom_2(_state(defender_is_king=False))

    assert "DEFENDING ARMY" not in action
    assert "From: " in letters and "Dain" in letters
    assert "DEFENDING ARMY" in letters and "by me." in letters


def test_the_battle_the_king_commanded_stays_in_his_report():
    action, letters = _report_of_kingdom_2(_state(defender_is_king=True))

    assert "DEFENDING ARMY" in action
    assert "DEFENDING ARMY" not in letters


def test_a_province_taken_without_a_battle_is_in_the_report_of_the_king_who_lost_it():
    action, _letters = _report_of_kingdom_2(_state(defender_is_king=None))

    assert "leads approximately 1 Heavy Cavalry and 1 Legion." in action
    assert "our rule" not in action and "our reign" not in action
