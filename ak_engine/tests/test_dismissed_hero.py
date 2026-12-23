"""A Hero who goes back to being independent loses the orders of the later phases, stays where he was dismissed, and at
the end of the turn may move on like every independent Hero (user ruling 2026-12-23)."""

from __future__ import annotations

import random
from unittest.mock import patch

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import ActionCode
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.leader import Leader
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.turn.turn_processor import TurnLeader, run_turn

from test_turn_processor import BOARD_WIDTH, ORIGIN, _lmove_phase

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


def test_a_march_under_way_stops_where_he_is_dismissed():
    state = _state()

    results = _run(state, _fire("P1"), _lmove_phase("P0", FAR))

    # a march steps before the orders of its phase: the step of the phase in which he is dismissed is already made
    assert [label for label, _action in _carried_out(results, "P0")] == ["P0", "P1"]
    assert state.leaders[32].location == HexCoord(3, 1)


def test_a_patrol_ends_with_the_job():
    state = _state()

    _run(state, _fire("P1"), PlanPhase("P0", ActionCode.PURSUE, 32, [0]))

    assert 32 not in state.active_patrols


def test_at_the_end_of_the_turn_he_may_move_on_like_any_independent_hero():
    state = _state()

    _run(state, _fire("P0"), wander=1.0)

    assert state.leaders[32].location != ORIGIN
