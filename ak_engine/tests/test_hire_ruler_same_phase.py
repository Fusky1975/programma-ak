"""[3.5] "You can't Hire a Hero who rules his own province" -- also when a battle earlier in the SAME phase has already
taken his province (this engine fights a Move's battle at once; the rulebook fights it at the end of the phase)."""

from __future__ import annotations

import random

from test_turn_processor import BOARD_WIDTH, ORIGIN, TARGET, _lmove_phase

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import ActionCode
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.leader import Leader
from ak_engine.models.map import Terrain
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.turn.combat import Quality
from ak_engine.turn.turn_processor import TurnLeader, run_turn


def _world() -> GameState:
    s = GameState()
    s.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, ORIGIN, treasury=50))
    s.add_kingdom(KingdomState(2, "Hirelandia", Race.HUMAN, Alignment.GOOD, ORIGIN, treasury=50))
    s.add_province(ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    s.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN))
    s.add_leader(LeaderState(10, 1, "General", ORIGIN))
    s.add_army(ArmyState(101, 1, ArmyType.LEGION, Quality.VETERAN, ORIGIN, commanded_by=10, movement_points=3))
    s.add_leader(LeaderState(20, 2, "Hirer", TARGET))
    s.add_leader(LeaderState(30, None, "Lord", TARGET))
    s.add_army(ArmyState(201, None, ArmyType.GARRISON, Quality.GREEN, TARGET, commanded_by=30))
    return s


def test_lord_whose_province_falls_in_the_same_phase_cannot_be_hired_that_phase():
    for seed in range(1, 25):
        s = _world()
        move = Leader(10, "General", ActionPlan(10, [PlanSegment(0, 0, (), {"P0": _lmove_phase("P0", TARGET)})]))
        hire = Leader(20, "Hirer", ActionPlan(20, [PlanSegment(0, 0, (), {"P0": PlanPhase("P0", ActionCode.HIRE, 30, [2])})]))
        results = run_turn([TurnLeader(move, 1), TurnLeader(hire, 2)], s, board_width=BOARD_WIDTH, rng=random.Random(seed))
        hires = [r.result for r in results if r.leader_id == 20 and r.action == ActionCode.HIRE]
        assert all(not getattr(h, "hired", False) for h in hires), seed
        if 30 in s.leaders:
            assert s.leaders[30].kingdom_id is None, seed


def test_lord_who_lost_his_province_in_an_earlier_phase_can_be_hired_later():
    s = _world()
    s.armies.pop(201)  # conquered before the turn: a free Hero
    hire = Leader(20, "Hirer", ActionPlan(20, [PlanSegment(0, 0, (), {"P0": PlanPhase("P0", ActionCode.HIRE, 30, [2])})]))
    run_turn([TurnLeader(hire, 2)], s, board_width=BOARD_WIDTH, rng=random.Random(1))
    assert s.leaders[30].kingdom_id == 2


def _hire_in(phase: str) -> Leader:
    return Leader(20, "Hirer", ActionPlan(20, [PlanSegment(0, 0, (), {phase: PlanPhase(phase, ActionCode.HIRE, 30, [2])})]))


def test_lord_whose_garrison_is_destroyed_without_a_conquest_still_cannot_be_hired():
    # user ruling 2026-12-22: a Plague or a Tornado takes the garrison, not the province
    s = _world()
    run_turn([TurnLeader(_hire_in("P0"), 2)], s, board_width=BOARD_WIDTH, rng=random.Random(1))
    s.armies.pop(201)
    results = run_turn([TurnLeader(_hire_in("P0"), 2)], s, board_width=BOARD_WIDTH, rng=random.Random(1))
    hire = next(r.result for r in results if r.action == ActionCode.HIRE)
    assert hire.hired is False and hire.reason == "hero rules his own province"
    assert s.leaders[30].kingdom_id is None


def test_lord_whose_province_is_conquered_stops_governing_it():
    s = _world()
    run_turn([TurnLeader(_hire_in("P0"), 2)], s, board_width=BOARD_WIDTH, rng=random.Random(1))
    s.armies.pop(201)
    s.provinces[TARGET].owner_kingdom_id = 1  # conquered
    run_turn([TurnLeader(_hire_in("P0"), 2)], s, board_width=BOARD_WIDTH, rng=random.Random(1))
    assert s.leaders[30].kingdom_id == 2 and s.leaders[30].governed_province is None
