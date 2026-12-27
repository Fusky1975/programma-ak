"""GENERAL INTELLIGENCE REPORT: own heroes are not news, other heroes' fights are only told as actions (2026-12-20), Searches not at all (2026-12-27)."""

from __future__ import annotations

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType  # noqa: F401
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.race import Race
from ak_engine.report.layout import flow_prose_in_lines, looks_like_prose
from ak_engine.report.turn_report import (
    describe_general_intelligence_report,
    describe_random_encounter,
    record_encounter_world_events,
)
from ak_engine.turn.challenge_execution import CombatCastEvent
from ak_engine.models.enums import ActionCode, Spell
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.turn.turn_processor import PhaseDispatchResult
from ak_engine.turn.random_encounter_execution import RandomEncounterResult
from ak_engine.turn.search_decode import SearchRequest
from ak_engine.turn.search_execution import SearchExecutionResult

MINE = HexCoord(5, 4)
THEIRS = HexCoord(6, 4)


def _state() -> GameState:
    state = GameState()
    state.board_width = 30
    state.board_height = 15
    state.add_kingdom(KingdomState(4, "Mazinga", Race.HUMAN, Alignment.GOOD, MINE))
    state.add_kingdom(KingdomState(6, "Fusky", Race.HUMAN, Alignment.EVIL, THEIRS))
    state.add_province(ProvinceState(MINE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=4, name="Home"))
    state.add_province(ProvinceState(THEIRS, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=6, name="Huascaran"))
    state.add_leader(LeaderState(34, 4, "Dreux", THEIRS))
    state.add_leader(LeaderState(77, 6, "Foreigner", THEIRS))
    return state


def test_a_hero_of_the_reader_working_in_a_foreign_province_is_not_news_to_him():
    state = _state()
    state.record_world_event(THEIRS, ["In early summer, Dreux (#34) wandered freely in Huascaran."], phase="P0", leader_id=34)
    state.record_world_event(THEIRS, ["In early summer, Foreigner (#77) wandered freely in Huascaran."], phase="P0", leader_id=77)

    text = "\n".join(describe_general_intelligence_report(state, 4))

    assert "Dreux" not in text
    assert "Foreigner" in text


def test_another_kingdoms_search_of_a_special_place_is_not_news():
    state = _state()
    state.add_feature(Feature(feature_id=1, kind=FeatureType.MAZE, coord=THEIRS, guardian_monster=Monster.ELE_MAGE))
    result = SearchExecutionResult(
        accepted=True, guardian_monster=Monster.ELE_MAGE, winner="a", gold_found=15,
        request=SearchRequest(feature_id=1, unconfirmed_extra0=0),
    )
    entry = PhaseDispatchResult(77, 0, "P0", ActionCode.SEARCH, result, None)

    record_encounter_world_events(state, [entry], random.Random(3))

    assert state.world_events == []


def test_the_random_encounter_is_told_only_as_the_meeting_and_a_missing_monster_not_at_all():
    state = _state()
    meeting = RandomEncounterResult(
        leader_id=77, coord=THEIRS, terrain_roll_succeeded=True, monster=Monster.ELE_MAGE, combat_occurred=True,
        winner="a", cast_events=(CombatCastEvent("Cork", "the Elemental Sorceror", Spell.SPIRITWRACK, True),),
    )
    lines = describe_random_encounter(meeting, state, "Foreigner", random.Random(2), summary_only=True)
    assert len(lines) == 1 and "Elemental Sorceror" in lines[0]

    nothing = RandomEncounterResult(leader_id=77, coord=THEIRS, terrain_roll_succeeded=False)
    assert describe_random_encounter(nothing, state, "Foreigner", random.Random(2), summary_only=True) == []
    assert describe_random_encounter(nothing, state, "Foreigner", random.Random(2))


def test_a_from_line_is_flowed_with_two_spaces_after_the_spy_name():
    text = (
        "From Dracona:  In spring, Fusky (#6) ordered an invasion force into the adjacent Mountain province of "
        "Huascaran, owned by the provincial garrison commander.  Fusky (#6) was in command of the invading armies."
    )
    assert looks_like_prose(text)
    flowed = flow_prose_in_lines([text])
    assert len(flowed) > 1
    assert flowed[0].startswith("  From Dracona:  In spring")
