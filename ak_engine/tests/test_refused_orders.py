"""Orders the engine used to accept wrongly or drop without a word, found by the random play (``random_play.py``):
a Leave to a character elsewhere, a Move that cannot be made, a chase that finds nobody, a target that is gone."""

from __future__ import annotations

import random

import pytest

from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import ActionCode, Maneuver
from ak_engine.models.game_state import ArmyState, DiplomaticRelation, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.models.plan import PlanPhase
from ak_engine.report.turn_report import describe_turn_results
from ak_engine.turn.combat import Quality
from ak_engine.turn.hire_fire_decode import FireRequest, HireRequest
from ak_engine.turn.move_execution import MoveExecutionResult
from ak_engine.turn.plan_dispatch import (
    FireExecutionResult,
    HireExecutionResult,
    PhaseDispatchResult,
    dispatch_phase,
    marching_army_ids,
)
from ak_engine.turn.pursue_execution import PursueExecutionResult
from ak_engine.turn.challenge_pursue_decode import PursueRequest
from ak_engine.turn.trade_decode import TradeRequest
from ak_engine.turn.trade_execution import (
    INDEPENDENT_RECIPIENT_REASON,
    NO_GOLD_REASON,
    NO_MORE_GIFTS_REASON,
    NOT_OWNED_REASON,
    TradeExecutionResult,
)
from ak_engine.turn.trail_decode import TrailRequest
from ak_engine.turn.trail_execution import TrailExecutionResult
from ak_engine.turn.turn_processor import TurnLeader, run_turn

from test_illegal_order_narration import HERE, _lines, _state
from test_turn_processor import (
    BOARD_WIDTH,
    ORIGIN,
    TARGET,
    _base_state,
    _leader_with_phase,
    _lmove_phase,
    _ordering_state,
    _turn_leaders,
)

ELSEWHERE = type(HERE)(3, 2)


def _army(state, army_id, commander, location=HERE):
    state.add_army(ArmyState(army_id, 1, ArmyType.BOWMEN, Quality.AVERAGE, location, movement_points=3, commanded_by=commander))


def test_leave_to_a_character_in_another_province_is_refused_and_told():
    state = _state()
    state.leaders[32].location = ELSEWHERE
    _army(state, 7, commander=1)

    result = dispatch_phase(PlanPhase("P0", ActionCode.LEAVE, 0, [32, 7, -1]), state, 1, 1, rng=random.Random(1))

    assert state.armies[7].commanded_by == 1
    assert _lines(state, ActionCode.LEAVE, result) == [
        "Aldric could not leave army 7 to Borin because Borin was not in Capital."
    ]


def test_a_move_takes_only_the_armies_that_are_with_the_character():
    state = _state()
    _army(state, 7, commander=1)
    _army(state, 8, commander=1, location=ELSEWHERE)  # a game saved before Leave checked the province

    assert marching_army_ids(state, 1) == [7]


def _run_move(state, *movers, target=TARGET):
    return run_turn(
        [TurnLeader(_leader_with_phase(leader_id, name, "P0", _lmove_phase("P0", target)), 1) for leader_id, name in movers],
        state,
        board_width=BOARD_WIDTH,
        rng=random.Random(0),
    )


def test_a_move_to_the_province_one_is_in_says_so_and_practices_instead():
    state = _base_state()
    state.add_leader(LeaderState(10, kingdom_id=1, name="Aldric", location=ORIGIN))

    results = _run_move(state, (10, "Aldric"), target=ORIGIN)
    lines = describe_turn_results(results, state, random.Random(1), board_width=BOARD_WIDTH)

    assert lines[0] == "Aldric attempted an illegal move."
    assert lines[1].startswith("Aldric was already in ")
    assert "could make no sense of the order to move to " in lines[1]
    assert [r.action for r in results if r.action is not None] == [ActionCode.LMOVE, ActionCode.PRACTICE]


def test_a_move_into_a_neutral_kingdoms_province_says_why():
    state = _base_state()
    state.diplomatic_relations[frozenset({1, 2})] = DiplomaticRelation.NEUTRAL
    state.add_leader(LeaderState(10, kingdom_id=1, name="Aldric", location=ORIGIN))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Elara", location=TARGET, is_king=True))
    state.add_army(ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, ORIGIN, movement_points=5, commanded_by=10))

    results = _run_move(state, (10, "Aldric"))
    lines = describe_turn_results(results, state, random.Random(1), board_width=BOARD_WIDTH)

    assert lines[0] == "Aldric attempted an illegal move."
    assert lines[1].startswith("Aldric was ordered to move into ")
    assert lines[1].endswith("but couldn't because it is owned by Elara, a Neutral player-King.")


def test_two_armies_bound_for_one_province_do_not_unite_from_too_far():
    state = _base_state()
    far = type(HERE)(TARGET.x, TARGET.y + 4)
    for x in range(BOARD_WIDTH):
        for y in range(TARGET.y + 1, far.y + 1):
            state.add_province(ProvinceState(type(HERE)(x, y), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    for leader_id, army_id, location in ((10, 101, ORIGIN), (20, 102, far)):
        state.add_leader(LeaderState(leader_id, kingdom_id=1, name=f"L{leader_id}", location=location))
        state.add_army(
            ArmyState(army_id, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, location, movement_points=5, commanded_by=leader_id)
        )

    results = _run_move(state, (10, "L10"), (20, "L20"))

    assert not [r.error for r in results if r.error is not None]
    assert state.leaders[20].location != far  # marched nearer on his own


def test_a_neutral_block_without_a_king_is_still_told():
    state = _state()
    result = MoveExecutionResult(
        moved=False,
        battle_report=None,
        exploration=None,
        movement_points_spent=0,
        new_location=None,
        blocked_by_neutral_relations=True,
        blocked_destination=ELSEWHERE,
        blocked_owner_kingdom_id=9,
    )
    assert _lines(state, ActionCode.LMOVE, result)[1].endswith("owned by another player, a Neutral player-King.")


def test_a_later_phase_of_a_chase_that_finds_nobody_tells_the_search():
    state = _state()
    result = PursueExecutionResult(
        caught_up=False,
        reason="did not catch up this phase",
        request=PursueRequest(32, 0),
        pursuer_location=HERE,
        pursuer_start_location=HERE,
    )
    entry = PhaseDispatchResult(1, -1, "P1", ActionCode.PURSUE, result, None)

    assert describe_turn_results([entry], state, random.Random(1)) in (
        ["Aldric wandered in search of Borin."],
        ["Aldric travelled in search of Borin."],
    )


def test_an_order_naming_a_character_who_is_gone_says_so():
    state = _state()
    gone = 199
    assert _lines(state, ActionCode.FIRE, FireExecutionResult(FireRequest(gone), fired=False, reason="hero not found")) == [
        "Aldric could not fire character #199 because character #199 was no longer there."
    ]
    assert _lines(
        state, ActionCode.HIRE, HireExecutionResult(HireRequest(gone, 2), hired=False, reason="hero not found")
    ) == ["Aldric could not hire character #199 because character #199 was no longer there."]
    give = TradeExecutionResult(applied=False, reason="recipient not found", request=TradeRequest(obj=5, target_leader_id=gone))
    assert _lines(state, ActionCode.TRADE, give) == [
        "Aldric could not give anything to character #199 because character #199 was no longer there."
    ]
    trail = TrailExecutionResult(spied_on=False, reason="trailer or target not found", request=TrailRequest(gone, 0))
    assert _lines(state, ActionCode.TRAIL, trail) == [
        "Aldric could not trail character #199 because character #199 was no longer there."
    ]
    pursue = PursueExecutionResult(caught_up=False, reason="pursuer or target not found", request=PursueRequest(gone, 0))
    assert _lines(state, ActionCode.PURSUE, pursue) == [
        "Aldric could not pursue character #199 because character #199 was no longer there."
    ]
    state.remove_leader(32)
    assert _lines(state, ActionCode.FIRE, FireExecutionResult(FireRequest(32), fired=False, reason="hero not found")) == [
        "Aldric could not fire Borin because Borin was dead."
    ]


def test_nothing_is_told_when_it_is_the_one_giving_the_order_who_is_gone():
    state = _state()
    trail = TrailExecutionResult(spied_on=False, reason="trailer or target not found", request=TrailRequest(32, 0))
    assert _lines(state, ActionCode.TRAIL, trail) == []


def test_a_gold_give_that_is_not_allowed_says_why():
    state = _state()
    for reason, text in (
        (NOT_OWNED_REASON, "Aldric could not give treasure 5 to Borin because Aldric did not own it."),
        (NO_GOLD_REASON, "Aldric could give nothing to Borin because Aldric had no gold in his treasury."),
        (NO_MORE_GIFTS_REASON, "Aldric could give nothing to Borin because his nobles would permit no more gifts to foreign powers."),
        (INDEPENDENT_RECIPIENT_REASON, "Aldric could give no gold to Borin because Borin serves no King."),
        ("gold Give recipient must belong to a different Kingdom", "Aldric could give no gold to Borin because they serve the same Kingdom."),
    ):
        result = TradeExecutionResult(applied=False, reason=reason, request=TradeRequest(obj=5, target_leader_id=32))
        assert _lines(state, ActionCode.TRADE, result) == [text], reason


@pytest.mark.parametrize("action", (ActionCode.CHALLENGE, ActionCode.PURSUE))
def test_two_characters_who_seek_each_other_are_told_of_their_meeting(action):
    state = _base_state()
    state.add_leader(LeaderState(10, kingdom_id=1, name="Aldric", location=ORIGIN, is_king=True))
    state.add_leader(LeaderState(20, kingdom_id=2, name="Elara", location=ORIGIN, is_king=True))
    melee = [0, int(Maneuver.MELEE), -1]
    movers = [
        TurnLeader(_leader_with_phase(10, "Aldric", "P0", PlanPhase("P0", action, 20, melee)), 1),
        TurnLeader(_leader_with_phase(20, "Elara", "P0", PlanPhase("P0", action, 10, melee)), 2),
    ]

    results = run_turn(movers, state, board_width=BOARD_WIDTH, rng=random.Random(3))

    both = describe_turn_results(results, state, random.Random(1), board_width=BOARD_WIDTH)
    assert any("encounter" in line and "Aldric" in line and "Elara" in line for line in both)
    for leader_id in (10, 20):  # each character's own letter tells it too
        own = [r for r in results if r.leader_id == leader_id]
        assert describe_turn_results(own, state, random.Random(1), board_width=BOARD_WIDTH), leader_id


@pytest.mark.parametrize(
    "start, order, accepted",
    (
        (HexCoord(2, 1), _lmove_phase("P0", ORIGIN), True),  # enters from the next province: the Leave waits for him
        (HexCoord(2, 1), _lmove_phase("P0", HexCoord(0, 1)), True),  # his march goes through the province
        (HexCoord(2, 1), PlanPhase("P0", ActionCode.PURSUE, 10, [0]), True),  # he comes after the one who leaves
        (HexCoord(3, 1), _lmove_phase("P0", ORIGIN), False),  # two provinces away: not there this phase
    ),
)
def test_a_leave_waits_for_the_character_who_is_coming_in(start, order, accepted):
    state = _ordering_state({10: 4, 20: 0})  # the one who leaves has the higher Initiative
    for x in range(BOARD_WIDTH):
        state.add_province(ProvinceState(HexCoord(x, 1), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.leaders[20].location = start
    state.add_army(ArmyState(101, 1, ArmyType.BOWMEN, Quality.AVERAGE, ORIGIN, movement_points=3, commanded_by=10))
    orders = _turn_leaders((10, 1, "P0", PlanPhase("P0", ActionCode.LEAVE, 0, [20, 101, -1])), (20, 1, "P0", order))

    results = run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))

    leave = next(r.result for r in results if r.action is ActionCode.LEAVE)
    assert (101 in leave.succeeded) is accepted
