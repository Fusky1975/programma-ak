"""A Hero who goes back to being independent loses the orders of the later phases, stays where he was dismissed, and at
the end of the turn may move on like every independent Hero (user ruling 2026-12-23)."""

from __future__ import annotations

import random
from unittest.mock import patch

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, ActionCode
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.leader import Leader
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.turn.turn_processor import TurnLeader, run_turn

from test_turn_processor import BOARD_WIDTH, ORIGIN, _lmove_phase, _skills_with

FAR = HexCoord(5, 1)


def _state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, ORIGIN, treasury=100))
    for x in range(BOARD_WIDTH):
        for y in range(3):
            state.add_province(ProvinceState(HexCoord(x, y), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_leader(LeaderState(1, 1, "Aldric", ORIGIN, is_king=True))
    state.add_leader(LeaderState(32, 1, "Borin", ORIGIN, race=Race.HUMAN))
    return state


def _turn_leader(leader_id: int, name: str, *phases: PlanPhase) -> TurnLeader:
    plan = ActionPlan(leader_id, [PlanSegment(0, 1, (), {phase.label: phase for phase in phases})])
    return TurnLeader(Leader(leader_id, name, plan), 1)


def _fire(label: str) -> PlanPhase:
    return PlanPhase(label, ActionCode.FIRE, 32, [0])


def _run(state, king_phase, *hero_phases, wander=0.0):
    orders = [_turn_leader(1, "Aldric", king_phase), _turn_leader(32, "Borin", *hero_phases)]
    with patch("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", wander):
        return run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))


def _carried_out(results, label_from: str):
    return [(r.phase_label, r.action) for r in results if r.leader_id == 32 and r.phase_label >= label_from]


def test_the_orders_of_the_later_phases_are_cancelled_and_he_stays_where_he_is():
    state = _state()

    results = _run(state, _fire("P0"), _lmove_phase("P1", HexCoord(2, 1)), PlanPhase("P2", ActionCode.EXPLORE, 0, [0]))

    assert state.leaders[32].kingdom_id is None
    assert _carried_out(results, "P1") == []
    assert state.leaders[32].location == ORIGIN


def test_a_patrol_ends_with_the_job():
    state = _state()

    _run(state, _fire("P1"), PlanPhase("P0", ActionCode.PURSUE, 32, [0]))

    assert 32 not in state.active_patrols


def test_at_the_end_of_the_turn_he_may_move_on_like_any_independent_hero():
    state = _state()

    _run(state, _fire("P0"), wander=1.0)

    assert state.leaders[32].location != ORIGIN


def _ranked(state: GameState, leader_id: int, march: int) -> None:
    state.leaders[leader_id].skills = _skills_with(Ability.MARCH, march, march)  # Initiative 3 * March


@pytest.mark.parametrize("king, hero, carried_out", ((4, 1, False), (1, 4, True)))
def test_dismissed_by_the_king_he_loses_the_order_of_the_phase_only_if_the_king_acts_first(king, hero, carried_out):
    state = _state()
    _ranked(state, 1, king)
    _ranked(state, 32, hero)

    _run(state, _fire("P3"), _lmove_phase("P3", HexCoord(2, 1)))

    assert state.leaders[32].kingdom_id is None
    assert state.leaders[32].location == (HexCoord(2, 1) if carried_out else ORIGIN)


@pytest.mark.parametrize("king, hero, steps", ((4, 1, 1), (1, 4, 2)))
def test_the_step_of_a_march_is_an_order_of_the_phase_too(king, hero, steps):
    state = _state()
    _ranked(state, 1, king)
    _ranked(state, 32, hero)

    _run(state, _fire("P1"), _lmove_phase("P0", FAR))

    assert state.leaders[32].location == HexCoord(ORIGIN.x + steps, ORIGIN.y)


def test_a_hero_who_dismisses_himself_loses_only_the_later_orders():
    state = _state()
    orders = [
        _turn_leader(32, "Borin", _fire("P1"), _lmove_phase("P0", HexCoord(2, 1)), _lmove_phase("P2", HexCoord(3, 1)))
    ]

    with patch("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", 0.0):
        results = run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))

    assert _carried_out(results, "P0") == [("P0", ActionCode.LMOVE), ("P1", ActionCode.FIRE)]
    assert state.leaders[32].location == HexCoord(2, 1)


@pytest.mark.parametrize(
    "order",
    (PlanPhase("P1", ActionCode.PURSUE, 32, [0]), PlanPhase("P1", ActionCode.DEFEND, 12, [0])),
    ids=("patrol", "defend"),
)
def test_a_patrol_or_a_defend_of_that_phase_is_not_set_up_when_the_king_acts_first(order):
    state = _state()
    _ranked(state, 1, 4)

    results = _run(state, _fire("P1"), order)

    assert _carried_out(results, "P0") == []
    assert 32 not in state.active_patrols


def test_his_companion_of_a_joint_practice_practices_alone():
    state = _state()
    _ranked(state, 1, 4)
    state.add_leader(LeaderState(40, 1, "Cedric", ORIGIN))
    practice = PlanPhase("P1", ActionCode.PRACTICE, Ability.TACTICAL.value, [0])
    orders = [_turn_leader(1, "Aldric", _fire("P1")), _turn_leader(32, "Borin", practice), _turn_leader(40, "Cedric", practice)]

    results = run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))

    assert [r.leader_id for r in results if r.action is ActionCode.PRACTICE] == [40]
