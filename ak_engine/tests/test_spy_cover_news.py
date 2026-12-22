"""Spy/Thief cover in the others' GENERAL INTELLIGENCE REPORT (``SAY.PAS``: ``undercov := Random >
ISpy_Cover(_attl)``): a covered character's journeys without armies, explorations, encounters and Trail
catch-ups are not told; armies on the march still are."""

from __future__ import annotations

import random
from types import SimpleNamespace

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability, ActionCode
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.report.turn_report import (
    describe_general_intelligence_report,
    record_exploration_world_events,
    record_ordinary_move_world_events,
)
from ak_engine.turn.combat import Quality
from ak_engine.turn.exploration import ExploreResult
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.turn.spy_cover import acted_unnoticed

HERE = HexCoord(4, 4)
SPY_ID, WATCHER_KINGDOM, SPY_KINGDOM = 70, 1, 7


def _state(spy_skill: int) -> GameState:
    state = GameState()
    state.turn_number = 3  # the owner's draw for HERE is 0: it hears news down to S_PCom, S_Adv included
    for kingdom_id, home in ((WATCHER_KINGDOM, HERE), (SPY_KINGDOM, HexCoord(9, 9))):
        state.add_kingdom(KingdomState(kingdom_id, f"K{kingdom_id}", Race.HUMAN, Alignment.GOOD, home))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=WATCHER_KINGDOM))
    values = [0] * 31
    values[Ability.SPY.value * 2] = spy_skill
    spy = LeaderState(SPY_ID, SPY_KINGDOM, "Mata", HERE, skills=SkillTable(raw_values=values))
    spy.cover_ability = Ability.SPY
    state.add_leader(spy)
    return state


def _move_results(label: str) -> list[PhaseDispatchResult]:
    move = SimpleNamespace(moved=True, new_location=HERE, moved_without_armies=True, conquered=False)
    return [PhaseDispatchResult(SPY_ID, 0, label, ActionCode.LMOVE, move, None)]


def _covered_phase(state: GameState) -> str:
    return next(f"P{n}" for n in range(5) if acted_unnoticed(state, SPY_ID, f"P{n}"))


def _news(state: GameState) -> list[str]:
    return describe_general_intelligence_report(state, WATCHER_KINGDOM)[1:]


def test_without_spy_skill_nothing_is_hidden():
    state = _state(0)

    assert not any(acted_unnoticed(state, SPY_ID, f"P{n}") for n in range(5))


def test_the_chance_of_slipping_by_grows_with_the_skill():
    for level, expected in ((1, 0.50), (2, 0.75), (4, 0.95)):
        state = _state(level)
        hidden = sum(acted_unnoticed(state, SPY_ID, f"T{n}") for n in range(4000)) / 4000

        assert abs(hidden - expected) < 0.03


def test_a_covered_journey_is_not_told_even_to_the_owner_of_the_province():
    state = _state(4)

    record_ordinary_move_world_events(state, _move_results(_covered_phase(state)), random.Random(1))

    assert state.world_events[0].under_cover
    assert _news(state) == ["None at present"]


def test_the_same_journey_without_cover_is_told():
    state = _state(4)
    state.leaders[SPY_ID].cover_ability = None

    record_ordinary_move_world_events(state, _move_results("P2"), random.Random(1))

    assert any("Mata (#70)" in line for line in _news(state))


def test_armies_on_the_march_are_seen_whatever_the_cover():
    state = _state(4)
    state.add_army(ArmyState(1, SPY_KINGDOM, ArmyType.LEGION, Quality.AVERAGE, HERE, commanded_by=SPY_ID))

    record_ordinary_move_world_events(state, _move_results(_covered_phase(state)), random.Random(1))

    assert not state.world_events[0].under_cover
    assert any("Mata (#70)" in line for line in _news(state))


def test_a_covered_exploration_is_not_told_and_the_next_news_still_carries_the_id():
    state = _state(4)
    covered = _covered_phase(state)
    result = ExploreResult(new_percent=40, delta_applied=10, fully_explored=False, discovered_features=[])
    record_exploration_world_events(
        state, [PhaseDispatchResult(SPY_ID, 0, covered, ActionCode.EXPLORE, result, None)], random.Random(1)
    )
    assert _news(state) == ["None at present"]

    state.leaders[SPY_ID].cover_ability = None
    record_ordinary_move_world_events(state, _move_results("P4"), random.Random(1), set())

    assert any("Mata (#70)" in line for line in _news(state))


def test_a_clairvoyance_on_the_spy_still_hears_it():
    state = _state(4)
    state.add_leader(LeaderState(2, WATCHER_KINGDOM, "Seer", HexCoord(1, 1), clairvoyance_cast_target=SPY_ID))
    state.leaders[SPY_ID].clairvoyance_watchers.add(WATCHER_KINGDOM)

    record_ordinary_move_world_events(state, _move_results(_covered_phase(state)), random.Random(1))

    assert any("Mata (#70)" in line for line in _news(state))
