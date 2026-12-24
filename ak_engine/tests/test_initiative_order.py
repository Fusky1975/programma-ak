"""[3] AZIONI E INIZIATIVA: who acts before whom inside one phase of ``run_turn()``."""

from __future__ import annotations

import random
from contextlib import contextmanager
from unittest.mock import patch

from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability, ActionCode, Maneuver
from ak_engine.models.game_state import ArmyState, LeaderState
from ak_engine.models.item import ItemInstance
from ak_engine.models.leader import Leader
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.treasure import Treasure
from ak_engine.turn.combat import Quality
from ak_engine.turn.pursue_execution import PursueExecutionResult
from ak_engine.turn.turn_processor import TurnLeader, run_turn

from test_turn_processor import (
    BOARD_WIDTH,
    ORIGIN,
    ORIGIN2,
    TARGET,
    _base_state,
    _lmove_phase,
    _recruit_phase,
    _skills_with,
    _wait_phase,
)


def _hero(leader_id: int, kingdom_id: int, location, march: int = 0) -> LeaderState:
    skills = _skills_with(Ability.MARCH, march, march) if march else None
    return LeaderState(leader_id, kingdom_id, f"L{leader_id}", location, skills=skills)


def _orders(leader_id: int, kingdom_id: int, *phases: PlanPhase) -> TurnLeader:
    plan = ActionPlan(leader_id, [PlanSegment(0, 0, (), {phase.label: phase for phase in phases})])
    return TurnLeader(Leader(leader_id, f"L{leader_id}", plan), kingdom_id)


def _run(state, *turn_leaders):
    with patch("ak_engine.turn.turn_processor.finalize_ordinary_valhalla_visit", return_value=None):
        return run_turn(list(turn_leaders), state, board_width=BOARD_WIDTH, rng=random.Random(1))


def _position(results, leader_id: int, phase_label: str = "P0") -> int:
    return next(i for i, r in enumerate(results) if r.leader_id == leader_id and r.phase_label == phase_label)


def test_a_combined_attack_does_not_jump_ahead_of_a_faster_character():
    state = _base_state()
    state.add_leader(_hero(10, 1, ORIGIN))
    state.add_leader(_hero(11, 1, ORIGIN))
    state.add_leader(_hero(2, 2, TARGET, march=5))
    for army_id, commander in ((1, 10), (2, 11)):
        state.add_army(
            ArmyState(army_id, 1, ArmyType.AXEMEN, Quality.ELITE, ORIGIN, movement_points=5, commanded_by=commander)
        )

    results = _run(
        state,
        _orders(10, 1, _lmove_phase("P0", TARGET)),
        _orders(11, 1, _lmove_phase("P0", TARGET)),
        _orders(2, 2, _wait_phase("P0")),
    )

    assert _position(results, 2) < _position(results, 10)


def _gift_setup(*extra_tactics: int):
    state = _base_state()
    state.add_leader(_hero(10, 1, ORIGIN, march=5))
    state.add_leader(_hero(11, 1, ORIGIN))
    state.items[5] = ItemInstance(5, Treasure.ABILITY_ARCHERY, 11)
    plan = [0, Maneuver.GIVE.value, 5, *extra_tactics, -1]
    visit = PlanPhase(label="P0", action=ActionCode.CHALLENGE, obj=10, extra=plan)
    return state, _orders(10, 1, _lmove_phase("P0", ORIGIN2)), _orders(11, 1, visit)


def test_a_friendly_encounter_is_played_before_the_one_visited_leaves():
    state, leaving, visitor = _gift_setup()

    results = _run(state, leaving, visitor)

    assert _position(results, 11) < _position(results, 10)
    assert state.items[5].owner_leader_id == 10


def test_nobody_waits_for_an_encounter_that_attacks_him():
    state, leaving, visitor = _gift_setup(Maneuver.MELEE.value, 0)

    results = _run(state, leaving, visitor)

    assert _position(results, 10) < _position(results, 11)


def _still_chasing(*_args, **_kwargs):
    return PursueExecutionResult(caught_up=False, reason="did not catch up this phase")


@contextmanager
def _chase_never_ends():
    with patch("ak_engine.turn.plan_dispatch.execute_pursue", side_effect=_still_chasing):
        with patch("ak_engine.turn.turn_processor.advance_pursuit", side_effect=_still_chasing):
            yield


def _chase_results(chaser_march: int, quarry_march: int):
    state = _base_state()
    state.add_leader(_hero(10, 1, ORIGIN, march=chaser_march))
    state.add_leader(_hero(2, 2, TARGET, march=quarry_march))
    pursue = PlanPhase(label="P0", action=ActionCode.PURSUE, obj=2, extra=[0, -1])
    with _chase_never_ends():
        return _run(state, _orders(10, 1, pursue), _orders(2, 2, _wait_phase("P0"), _wait_phase("P1")))


def test_a_slow_chaser_takes_his_step_after_a_faster_character():
    results = _chase_results(chaser_march=0, quarry_march=5)

    assert _position(results, 2, "P1") < _position(results, 10, "P1")


def test_a_fast_chaser_takes_his_step_before_a_slower_character():
    results = _chase_results(chaser_march=5, quarry_march=0)

    assert _position(results, 10, "P1") < _position(results, 2, "P1")


def test_who_recruits_for_a_chaser_does_it_before_his_step():
    state = _base_state()
    state.add_leader(_hero(10, 1, ORIGIN, march=5))
    state.add_leader(_hero(11, 1, ORIGIN))
    state.add_leader(_hero(2, 2, TARGET))
    pursue = PlanPhase(label="P0", action=ActionCode.PURSUE, obj=2, extra=[0, -1])
    with _chase_never_ends():
        results = _run(state, _orders(10, 1, pursue), _orders(11, 1, _recruit_phase("P1", 10)))

    assert _position(results, 11, "P1") < _position(results, 10, "P1")
