"""The Valhalla visitor's allowance of actions holds in ``run_turn()`` too (playtest 0__ T3: Quintilian, who had two actions,
fought a battle in his fifth phase)."""

from __future__ import annotations

import random

from test_turn_processor import BOARD_WIDTH, ORIGIN, TARGET, _lmove_phase

from ak_engine.models.enums import Ability, ActionCode
from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ARMY_TYPE_BY_ORDINAL, ArmyType
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.leader import Leader
from ak_engine.models.map import Terrain
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.models.valhalla import VALHALLA_VISITOR_LEADER_ID as V
from ak_engine.turn import turn_processor
from ak_engine.turn.combat import Quality
from ak_engine.turn.turn_processor import TurnLeader, run_turn


def _turn(allowed: int, labels: tuple[str, ...]):
    state = GameState()
    state.turn_number = 3
    state.add_kingdom(KingdomState(3, "Calabria", Race.HUMAN, Alignment.GOOD, ORIGIN, treasury=50))
    state.add_province(ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3))
    state.add_leader(LeaderState(3, 3, "King", ORIGIN, is_king=True))
    state.add_leader(LeaderState(V, 3, "Guest", ORIGIN, valhalla_active_turn=3, valhalla_allowed_phase_count=allowed))
    state.add_army(ArmyState(102, 3, ArmyType.LT_CAVALRY, Quality.VETERAN, ORIGIN, commanded_by=V, movement_points=20))
    # he walks back and forth between the two provinces, one Move in each phase listed
    phases = {label: _lmove_phase(label, TARGET if n % 2 == 0 else ORIGIN) for n, label in enumerate(labels)}
    plan = ActionPlan(V, [PlanSegment(0, 0, (), phases)])
    results = run_turn([TurnLeader(Leader(V, "Guest", plan), 3)], state, board_width=BOARD_WIDTH, rng=random.Random(2))
    return [(r.phase_label, type(r.result).__name__) for r in results if r.leader_id == V and r.phase_label.startswith("P")]


def test_a_visitor_with_two_actions_carries_out_only_two_in_run_turn():
    ran = _turn(2, ("P0", "P1", "P2", "P4"))

    assert ran == [
        ("P0", "MoveExecutionResult"),
        ("P1", "MoveExecutionResult"),
    ]  # he leaves as soon as he has made his last action: his later phases are not carried out


def test_a_visitor_with_more_actions_than_orders_is_not_limited():
    assert [kind for _label, kind in _turn(5, ("P0", "P2", "P4"))] == ["MoveExecutionResult"] * 3


def test_a_forced_rebattle_is_told_after_the_phase_that_precedes_it():
    """A contested province is fought again at the start of the next phase; the King's report told it at the very end."""

    from ak_engine.report.turn_report import record_battle_narratives
    from ak_engine.turn.battle_orchestrator import BattleReport

    state = GameState()
    state.turn_number = 3
    state.add_kingdom(KingdomState(3, "Calabria", Race.HUMAN, Alignment.GOOD, ORIGIN, treasury=50))
    state.add_province(ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=None))
    state.add_leader(LeaderState(3, 3, "King", ORIGIN, is_king=True))
    state.add_army(ArmyState(102, 3, ArmyType.LEGION, Quality.VETERAN, TARGET, commanded_by=3, movement_points=6))
    state.add_army(ArmyState(201, None, ArmyType.GARRISON, Quality.GREEN, TARGET))
    state.provinces[TARGET].contested_by_kingdom_id = 3
    plan = ActionPlan(3, [PlanSegment(0, 0, (), {})])
    results = run_turn([TurnLeader(Leader(3, "King", plan), 3)], state, board_width=BOARD_WIDTH, rng=random.Random(2))
    rebattles = [r for r in results if r.phase_label == "forced-rebattle"]
    assert rebattles, "the scenario has to produce a forced rebattle"
    assert isinstance(rebattles[0].result, BattleReport) and rebattles[0].result.rebattle_after_phase == 0

    record_battle_narratives(state, results, random.Random(5))

    assert [block.phase_label for block in state.battle_blocks] == ["P0"]


def test_the_visitor_leaves_right_after_his_last_action_and_the_king_inherits_his_armies():
    """Playtest 0__ T3 (user ruling 2026-12-19): the visitor leaves as soon as he has acted and hands his armies to the lowest-numbered
    leader of his Kingdom who is with him, so the King can move them in a later phase of the same turn."""

    state = GameState()
    state.turn_number = 3
    state.add_kingdom(KingdomState(3, "Calabria", Race.HUMAN, Alignment.GOOD, ORIGIN, treasury=50))
    state.add_province(ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3))
    state.add_leader(LeaderState(3, 3, "King", ORIGIN, is_king=True))
    state.add_leader(LeaderState(V, 3, "Guest", ORIGIN, valhalla_active_turn=3, valhalla_allowed_phase_count=1))
    state.add_army(ArmyState(102, 3, ArmyType.LT_CAVALRY, Quality.VETERAN, ORIGIN, commanded_by=V, movement_points=20))
    visitor_plan = ActionPlan(V, [PlanSegment(0, 0, (), {"P0": PlanPhase("P0", ActionCode.PRACTICE, Ability.TACTICAL.value, [0])})])
    king_plan = ActionPlan(3, [PlanSegment(0, 0, (), {"P1": _lmove_phase("P1", TARGET)})])

    results = run_turn(
        [TurnLeader(Leader(V, "Guest", visitor_plan), 3), TurnLeader(Leader(3, "King", king_plan), 3)],
        state,
        board_width=BOARD_WIDTH,
        rng=random.Random(2),
    )

    assert state.valhalla_departed is not None and state.valhalla_departed.name == "Guest"
    assert state.armies[102].commanded_by == 3
    assert state.armies[102].location == TARGET, "the King moved the armies the visitor had left him"
    assert [r.valhalla_kingdom_id for r in results if r.leader_id == V and r.segment_index != -1] == [3]


def test_a_visitor_with_only_waits_leaves_at_the_end_of_his_last_phase_with_an_order():
    """User ruling 2026-12-19: with no counted action he leaves at the end of his last phase (the last one with an order)."""

    state = GameState()
    state.turn_number = 3
    state.add_kingdom(KingdomState(3, "Calabria", Race.HUMAN, Alignment.GOOD, ORIGIN, treasury=50))
    state.add_province(ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3))
    state.add_leader(LeaderState(3, 3, "King", ORIGIN, is_king=True))
    state.add_leader(LeaderState(V, 3, "Guest", ORIGIN, valhalla_active_turn=3, valhalla_allowed_phase_count=1))
    state.add_army(ArmyState(102, 3, ArmyType.LT_CAVALRY, Quality.VETERAN, ORIGIN, commanded_by=V, movement_points=20))
    visitor_plan = ActionPlan(V, [PlanSegment(0, 0, (), {"P0": PlanPhase("P0", ActionCode.WAIT, None, [])})])
    king_plan = ActionPlan(3, [PlanSegment(0, 0, (), {"P1": _lmove_phase("P1", TARGET)})])

    run_turn(
        [TurnLeader(Leader(V, "Guest", visitor_plan), 3), TurnLeader(Leader(3, "King", king_plan), 3)],
        state,
        board_width=BOARD_WIDTH,
        rng=random.Random(2),
    )

    assert state.valhalla_departed is not None and state.valhalla_departed.name == "Guest"
    assert state.armies[102].commanded_by == 3 and state.armies[102].location == TARGET


def test_the_visitors_recruited_armies_move_with_the_king_in_the_same_phase(monkeypatch):
    """Visitor (initiative 32) and King (8) start together in turn 4 (2 actions): Practice in phase 1; in phase 2 the visitor recruits
    two Legions for himself and leaves, so the King, who acts after him, moves them to the next province."""

    monkeypatch.setattr(turn_processor, "character_initiative", lambda _state, leader: {6: 8, V: 32}.get(leader.leader_id, 0))
    state = GameState()
    state.turn_number = 4
    state.add_kingdom(KingdomState(6, "Sesto", Race.HUMAN, Alignment.GOOD, ORIGIN, treasury=200))
    home = ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=6)
    home.recruit_type_1 = ArmyType.LEGION
    home.recruit_type_2 = ArmyType.BOWMEN
    state.add_province(home)
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=6))
    state.add_leader(LeaderState(6, 6, "King", ORIGIN, is_king=True))
    state.add_leader(LeaderState(V, 6, "Guest", ORIGIN, valhalla_active_turn=4, valhalla_allowed_phase_count=2))
    practice = lambda label: PlanPhase(label, ActionCode.PRACTICE, Ability.DRUID.value, [0])
    legion = next(ordinal for ordinal, kind in ARMY_TYPE_BY_ORDINAL.items() if kind is ArmyType.LEGION)
    king_plan = ActionPlan(6, [PlanSegment(0, 0, (), {"P0": practice("P0"), "P1": _lmove_phase("P1", TARGET)})])
    visitor_plan = ActionPlan(
        V, [PlanSegment(0, 0, (), {"P0": practice("P0"), "P1": PlanPhase("P1", ActionCode.RECRUIT, V, [0, legion, legion, -1])})]
    )

    results = run_turn(
        [TurnLeader(Leader(6, "King", king_plan), 6), TurnLeader(Leader(V, "Guest", visitor_plan), 6)],
        state,
        board_width=BOARD_WIDTH,
        rng=random.Random(2),
    )

    order = [(r.leader_id, r.phase_label) for r in results if r.phase_label in ("P0", "P1")]
    assert order == [(V, "P0"), (6, "P0"), (V, "P1"), (6, "P1")]
    legions = [army for army in state.armies.values() if army.army_type is ArmyType.LEGION]
    assert len(legions) == 2
    assert all(army.commanded_by == 6 and army.location == TARGET for army in legions)
    assert state.leaders[6].location == TARGET
    assert state.valhalla_departed is not None and state.valhalla_departed.name == "Guest"
