"""Leader id 199 is shared by every Valhalla visitor.  The one who served a turn has left when its news is written, and the id
belongs to the next one -- but the news must name the one who acted (playtest 0__ T3: "Kitralus (#199) was in command of the
invading armies" in the report of the Kingdom Quintilian served)."""

from __future__ import annotations

import random

from test_turn_processor import BOARD_WIDTH, ORIGIN, TARGET, _lmove_phase

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.leader import Leader
from ak_engine.models.map import Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.models.valhalla import VALHALLA_VISITOR_LEADER_ID as V
from ak_engine.orchestrator import ABILITY_NAME, _serving_visitor_in_place
from ak_engine.report.turn_report import compose_letter_report, record_battle_narratives
from ak_engine.turn.combat import Quality
from ak_engine.turn.turn_processor import TurnLeader, run_turn


def _played_turn():
    state = GameState()
    state.turn_number = 3
    state.add_kingdom(KingdomState(3, "Calabria", Race.HUMAN, Alignment.GOOD, ORIGIN, treasury=50))
    state.add_kingdom(KingdomState(4, "Mazingia", Race.HUMAN, Alignment.EVIL, ORIGIN, treasury=50))
    state.add_province(ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3, name="Goldleaf"))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, name="Atacama"))
    state.add_leader(LeaderState(3, 3, "Calabrimbor", ORIGIN, is_king=True))
    state.add_leader(LeaderState(V, 3, "OldGuest", ORIGIN, valhalla_active_turn=3, valhalla_allowed_phase_count=2))
    state.add_army(ArmyState(102, 3, ArmyType.LT_CAVALRY, Quality.VETERAN, ORIGIN, commanded_by=V, movement_points=3))
    state.add_army(ArmyState(201, None, ArmyType.GARRISON, Quality.GREEN, TARGET))
    plan = ActionPlan(V, [PlanSegment(0, 0, (), {"P4": _lmove_phase("P4", TARGET)})])
    results = run_turn([TurnLeader(Leader(V, "OldGuest", plan), 3)], state, board_width=BOARD_WIDTH, rng=random.Random(2))
    return state, results


def _letter(state, results) -> str:
    return "\n".join(compose_letter_report(results, state, 3, random.Random(3), board_width=BOARD_WIDTH, ability_names=ABILITY_NAME, pascal_layout=True))


def test_the_news_names_the_visitor_who_served_not_the_next_one():
    state, results = _played_turn()
    # at the end of the turn the id belongs to the next visitor, who serves another Kingdom
    state.leaders[V] = LeaderState(V, 4, "NextGuest", ORIGIN, valhalla_active_turn=4)
    assert state.valhalla_departed is not None and state.valhalla_departed.name == "OldGuest"

    with _serving_visitor_in_place(state):
        record_battle_narratives(state, results, random.Random(5))

    assert state.leaders[V].name == "NextGuest"  # put back afterwards
    letter = _letter(state, results)
    assert "OldGuest" in letter and "NextGuest" not in letter, letter[:2500]


def test_a_leave_to_the_visitor_is_told_with_the_place_and_the_commander_of_the_moment():
    """Playtest 0__ T3: "In spring, Isis left the ... with Calabrimbor in Darkwood" -- the armies she left with the visitor, in
    the province she was in then; the report named the King (who got them when the visitor left) and the province she ended in."""

    from ak_engine.models.enums import ActionCode
    from ak_engine.models.plan import PlanPhase

    state = GameState()
    state.turn_number = 3
    state.add_kingdom(KingdomState(3, "Calabria", Race.HUMAN, Alignment.GOOD, ORIGIN, treasury=50))
    state.add_province(ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3, name="Goldleaf"))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3, name="Atacama"))
    state.add_leader(LeaderState(3, 3, "Calabrimbor", ORIGIN, is_king=True))
    state.add_leader(LeaderState(89, 3, "Isis", TARGET))
    state.add_leader(LeaderState(V, 3, "OldGuest", TARGET, valhalla_active_turn=3, valhalla_allowed_phase_count=2))
    state.add_army(ArmyState(102, 3, ArmyType.LT_CAVALRY, Quality.VETERAN, TARGET, commanded_by=89, movement_points=3))
    isis_plan = ActionPlan(
        89,
        [
            PlanSegment(
                0,
                0,
                (),
                {"P0": PlanPhase("P0", ActionCode.LEAVE, 0, [V, 255]), "P1": _lmove_phase("P1", ORIGIN)},
            )
        ],
    )
    results = run_turn([TurnLeader(Leader(89, "Isis", isis_plan), 3)], state, board_width=BOARD_WIDTH, rng=random.Random(2))
    assert state.leaders[89].location == ORIGIN  # she has moved on by the end of the turn
    state.leaders[V] = LeaderState(V, 4, "NextGuest", ORIGIN, valhalla_active_turn=4)  # the id belongs to the next visitor now

    letter = _letter(state, results)

    flat = " ".join(letter.split())
    assert "dropped off the 102nd Light Cavalry in Atacama for OldGuest" in flat, flat[:3000]
    assert "NextGuest" not in flat
