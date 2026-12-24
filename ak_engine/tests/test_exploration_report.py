"""What an Explore, and the partial exploration of a Move, Pursue or Trail, tells in the report (audit of 2026-12-24)."""

import random
from unittest.mock import patch

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import ActionCode
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.report.turn_report import (
    describe_feature_discovery,
    describe_turn_results,
    record_exploration_world_events,
)
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.turn_processor import TurnLeader, run_turn

WIDTH = 10
HERE = HexCoord(3, 3)
THERE = HexCoord(4, 3)


def _state() -> GameState:
    state = GameState()
    state.board_width = WIDTH
    state.board_height = 10
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, HexCoord(0, 0)))
    for x in range(8):
        for y in range(8):
            state.add_province(ProvinceState(HexCoord(x, y), Terrain.PLAINS, Race.HUMAN, name=f"P{x}{y}"))
    return state


def _hero(state: GameState, leader_id: int, name: str, location: HexCoord, abilities=()) -> None:
    state.add_leader(LeaderState(leader_id, kingdom_id=1, name=name, location=location))
    state.leaders[leader_id].advanced_abilities = set(abilities)


def _play(state: GameState, *orders: tuple[ActionCode, int]) -> list[str]:
    """Leader 10's orders, one per phase, and the lines of the report."""

    phases = {
        f"P{i}": PlanPhase(label=f"P{i}", action=action, obj=obj, extra=[0]) for i, (action, obj) in enumerate(orders)
    }
    plan = ActionPlan(10, [PlanSegment(0, len(phases) - 1, (), phases)])
    leaders = [TurnLeader(Leader(10, "Ann", plan), 1)]
    with patch("ak_engine.turn.turn_processor.finalize_ordinary_valhalla_visit", return_value=None):
        results = run_turn(leaders, state, board_width=WIDTH, rng=random.Random(1))
    return describe_turn_results(results, state, rng=random.Random(2), board_width=WIDTH)


def _mentioning(lines: list[str], text: str) -> list[str]:
    return [line for line in lines if text in line]


def test_explore_tells_the_surrounding_provinces_it_reveals():
    state = _state()
    _hero(state, 10, "Ann", HERE)

    lines = _play(state, (ActionCode.EXPLORE, 0))

    assert _mentioning(lines, "explored P33 and now 50% of it")
    assert len(_mentioning(lines, "P32")) == 1
    assert len(_mentioning(lines, "P43")) == 1


def test_explore_names_the_province_explored_not_where_the_explorer_ends_the_turn():
    state = _state()
    _hero(state, 10, "Ann", HERE)

    lines = _play(state, (ActionCode.EXPLORE, 0), (ActionCode.LMOVE, encode_hex_number(THERE, WIDTH)))

    assert _mentioning(lines, "explored P33 and now 50% of it")
    assert not _mentioning(lines, "explored P43")


def test_moving_into_a_fully_explored_province_explores_nothing():
    state = _state()
    _hero(state, 10, "Ann", HERE)
    state.provinces[THERE].explored_percent_by_kingdom[1] = 100

    lines = _play(state, (ActionCode.LMOVE, encode_hex_number(THERE, WIDTH)))

    assert not _mentioning(lines, "100%")


def test_pursue_and_trail_explore_the_province_entered_like_a_move():
    for action in (ActionCode.PURSUE, ActionCode.TRAIL):
        state = _state()
        _hero(state, 10, "Ann", HERE)
        _hero(state, 11, "Bob", THERE)
        state.provinces[THERE].explored_percent_by_kingdom[1] = 99

        lines = _play(state, (action, 11))

        assert state.provinces[THERE].explored_percent_by_kingdom[1] == 100, action
        assert _mentioning(lines, "100% of P43"), action
        assert state.provinces[HexCoord(5, 3)].known_to_kingdom(1), action


def test_explore_of_an_already_explored_province_says_so():
    state = _state()
    _hero(state, 10, "Ann", HERE)
    state.provinces[HERE].explored_percent_by_kingdom[1] = 100

    lines = _play(state, (ActionCode.EXPLORE, 0))

    assert _mentioning(lines, "already been completely explored")


def test_explore_tells_the_mine_found_and_the_military_maps():
    state = _state()
    _hero(
        state, 10, "Ann", HERE,
        (AdvancedAbility.EXPLORER_FIND_MINES, AdvancedAbility.EXPLORER_MILITARY_MAPS),
    )
    state.provinces[HERE].explored_percent_by_kingdom[1] = 99

    with patch("ak_engine.turn.move_execution.resolve_find_mines", return_value=2):
        lines = _play(state, (ActionCode.EXPLORE, 0))

    assert _mentioning(lines, "drawing Military Maps, Ann explored P33")
    assert _mentioning(lines, "by 2 gold per")


def test_explore_tells_the_maps_from_the_explorers_society():
    state = _state()
    _hero(state, 10, "Ann", HERE, (AdvancedAbility.EXPLORERS_SOCIETY_MAPS,))

    with patch("ak_engine.turn.plan_dispatch.SOCIETY_MAPS_EXPLORE_COUNT_RANGE", (2, 2)):
        lines = _play(state, (ActionCode.EXPLORE, 0))

    assert _mentioning(lines, "from the Explorer's Society")


def test_a_looted_special_place_is_told_with_its_guardian_already_dead():
    feature = Feature(
        feature_id=1, kind=FeatureType.CAVERN, coord=HERE, guardian_monster=Monster.B_DRAGON, looted=True
    )

    lines = describe_feature_discovery(feature, "Ann", "P33", random.Random(1))

    assert lines[1] == "The Black Dragon has already been killed; the Cavern, sacked and looted."


def test_pursue_tells_the_special_place_found_in_the_report_and_in_the_news():
    state = _state()
    _hero(state, 10, "Ann", HERE)
    _hero(state, 11, "Bob", THERE)
    state.provinces[THERE].explored_percent_by_kingdom[1] = 99
    state.add_feature(Feature(feature_id=1, kind=FeatureType.CAVERN, coord=THERE, guardian_monster=Monster.B_DRAGON))

    phase = PlanPhase(label="P0", action=ActionCode.PURSUE, obj=11, extra=[0])
    plan = ActionPlan(10, [PlanSegment(0, 0, (), {"P0": phase})])
    with patch("ak_engine.turn.turn_processor.finalize_ordinary_valhalla_visit", return_value=None), patch(
        "ak_engine.turn.exploration.random.Random.random", return_value=0.0
    ):
        results = run_turn([TurnLeader(Leader(10, "Ann", plan), 1)], state, board_width=WIDTH, rng=random.Random(1))

    record_exploration_world_events(state, results, random.Random(3), set())

    assert _mentioning(describe_turn_results(results, state, rng=random.Random(2), board_width=WIDTH), "Cavern")
    assert len([event for event in state.world_events if "Cavern" in " ".join(event.lines)]) == 1
