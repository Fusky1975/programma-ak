"""The whole Hide Feature spell ([4.23.3]): where it can be cast, how long it lasts (10% a turn), who it hides the place from,
what the Hand-Held Radar does about it, and what the report tells."""

from __future__ import annotations

import random

import pytest
from test_cast_execution import CASTER_ID, LOCATION, _target, build_state
from _helpers import ScriptedRandom

from ak_engine.models.alignment import Alignment
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Maneuver, Spell
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.race import Race
from ak_engine.report.turn_report import describe_hidden_feature_radar_reveals
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.exploration import discover_features, feature_hidden_from
from ak_engine.turn.monster_raids import maybe_dissipate_hidden_feature
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import execute_search


def _cast_state(features: int = 2) -> GameState:
    state = build_state()
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN))
    for feature_id in range(1, features + 1):
        state.add_feature(Feature(feature_id, LOCATION, FeatureType.SACRED_ROCK))
    return state


def _hide(state: GameState, coord: HexCoord = LOCATION):
    return execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.HIDE_FEATURE, _target(coord)),
        rng=ScriptedRandom([0.01, 0.5, 0.5]),
    )


# -- where and how ---------------------------------------------------------------------------------------------------------


def test_only_the_features_of_the_province_where_the_caster_stands_are_hidden():
    state = _cast_state()
    elsewhere = HexCoord(9, 9)
    state.add_province(ProvinceState(elsewhere, Terrain.PLAINS, Race.HUMAN))
    state.add_feature(Feature(3, elsewhere, FeatureType.ALTAR))

    assert _hide(state).applied is True

    assert state.features[1].magically_hidden and state.features[2].magically_hidden
    assert state.features[3].magically_hidden is False


def test_a_province_without_a_feature_cannot_be_hidden_and_says_so():
    state = _cast_state(features=0)
    result = _hide(state)
    assert result.applied is False and result.reason == "no feature to hide"


def test_the_caster_must_stand_in_the_province():
    state = _cast_state()
    state.leaders[CASTER_ID].location = HexCoord(LOCATION.x + 1, LOCATION.y)
    result = _hide(state)
    assert result.applied is False and result.reason == "not co-located with the target province"
    assert not state.features[1].magically_hidden


def test_a_failed_cast_hides_nothing():
    from unittest.mock import patch

    state = _cast_state()
    with patch("ak_engine.turn.cast_execution._roll_cast_success", return_value=(False, "cast failed")):
        result = _hide(state)
    assert result.applied is False
    assert not state.features[1].magically_hidden and not state.features[2].magically_hidden


# -- one turn at a time: 10% to dissolve -----------------------------------------------------------------------------------


@pytest.mark.parametrize("draw, dissolves", [(0.099, True), (0.101, False)])
def test_the_illusion_has_a_ten_percent_chance_a_turn_of_dissolving(draw, dissolves):
    feature = Feature(1, LOCATION, FeatureType.SACRED_ROCK, magically_hidden=True, hidden_by_kingdom_id=1)

    maybe_dissipate_hidden_feature(feature, ScriptedRandom([draw]))

    assert feature.magically_hidden is (not dissolves)
    assert feature.hidden_by_kingdom_id == (None if dissolves else 1)


# -- who it is hidden from --------------------------------------------------------------------------------------------------

PLACE = HexCoord(3, 3)


def _world() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Hidera", Race.HUMAN, Alignment.GOOD, PLACE))
    state.add_kingdom(KingdomState(2, "Seeker", Race.HUMAN, Alignment.EVIL, HexCoord(5, 5)))
    state.add_province(ProvinceState(PLACE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Hollow"))
    state.add_leader(LeaderState(1, 1, "Hider", PLACE, is_king=True))
    state.add_leader(LeaderState(2, 2, "Seeker", PLACE, is_king=True))
    feature = Feature(feature_id=7, coord=PLACE, kind=FeatureType.CASTLE, guardian_monster=Monster.WEREWOLF,
                      guardian_alignment=Alignment.EVIL)
    feature.magically_hidden = True
    feature.hidden_by_kingdom_id = 1
    state.add_feature(feature)
    return state


def test_an_explorer_of_another_kingdom_does_not_find_a_hidden_place_but_the_casters_kingdom_does():
    state = _world()
    assert discover_features(state, PLACE, 2, 100, random.Random(1)) == []
    assert [f.feature_id for f in discover_features(state, PLACE, 1, 100, random.Random(1))] == [7]


def test_a_hand_held_radar_finds_the_place_and_the_report_says_so():
    state = _world()
    state.kingdoms[2].discoveries.add(Discovery.HAND_HELD_RADAR)

    found = discover_features(state, PLACE, 2, 100, random.Random(1))

    assert [f.feature_id for f in found] == [7]
    lines = describe_hidden_feature_radar_reveals(state, 2, random.Random(1))
    assert len(lines) == 1
    assert lines[0].endswith("had been hidden by a Hide Feature spell, but the Hand-Held Radar set revealed its location.")
    assert describe_hidden_feature_radar_reveals(state, 1, random.Random(1)) == []  # nobody else is told


def test_the_casters_own_kingdom_with_a_radar_is_not_told_about_its_own_spell():
    state = _world()
    state.kingdoms[1].discoveries.add(Discovery.HAND_HELD_RADAR)
    state.features[7].discovered_by_kingdom = {}

    discover_features(state, PLACE, 1, 100, random.Random(1))

    assert describe_hidden_feature_radar_reveals(state, 1, random.Random(1)) == []


def test_a_search_by_a_radar_owner_goes_through_and_is_told():
    state = _world()
    state.kingdoms[2].discoveries.add(Discovery.HAND_HELD_RADAR)
    state.features[7].discovered_by_kingdom = {2: 3}

    result = execute_search(
        state, 2, SearchRequest(feature_id=7, unconfirmed_extra0=0, tactics=[SearchTactic(maneuver=Maneuver.MELEE)]),
        random.Random(1),
    )

    assert result.accepted is True
    assert len(describe_hidden_feature_radar_reveals(state, 2, random.Random(1))) == 1


def test_a_visible_place_never_produces_the_radar_message():
    state = _world()
    state.features[7].magically_hidden = False
    state.kingdoms[2].discoveries.add(Discovery.HAND_HELD_RADAR)

    discover_features(state, PLACE, 2, 100, random.Random(1))

    assert state.hidden_feature_radar_reveals == []
    assert feature_hidden_from(state, state.features[7], 2) is False


def test_the_radar_message_reaches_the_letter_of_the_kingdom_that_used_it():
    from ak_engine.orchestrator import ABILITY_NAME
    from ak_engine.report.turn_report import compose_letter_report

    state = _world()
    state.kingdoms[2].discoveries.add(Discovery.HAND_HELD_RADAR)
    discover_features(state, PLACE, 2, 100, random.Random(1))

    def letter(kingdom_id: int) -> str:
        return " ".join(" ".join(compose_letter_report(
            [], state, kingdom_id, random.Random(1), ability_names=ABILITY_NAME, board_width=10, pascal_layout=True
        )).split())

    assert "had been hidden by a Hide Feature spell, but the Hand-Held Radar set revealed its location." in letter(2)
    assert "Hand-Held Radar set revealed" not in letter(1)


# -- an order that names one feature hides that one only (user report 2026-12-21: three features hidden, one chosen) ----------


def test_an_order_naming_one_feature_hides_that_feature_only():
    state = _cast_state(features=3)
    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID,
        request=CastRequest(Spell.HIDE_FEATURE, _target(LOCATION), feature_id=2), rng=ScriptedRandom([0.01, 0.5, 0.5]),
    )
    assert result.applied is True
    assert [f.magically_hidden for f in (state.features[1], state.features[2], state.features[3])] == [False, True, False]


def test_an_order_naming_a_feature_that_is_not_in_the_province_hides_nothing():
    state = _cast_state(features=2)
    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID,
        request=CastRequest(Spell.HIDE_FEATURE, _target(LOCATION), feature_id=99), rng=ScriptedRandom([0.01, 0.5, 0.5]),
    )
    assert result.applied is False and result.reason == "no feature to hide"
    assert not any(f.magically_hidden for f in state.features.values())


def test_the_decoded_order_carries_the_chosen_feature():
    from ak_engine.models.enums import ActionCode
    from ak_engine.models.plan import PlanPhase
    from ak_engine.turn.cast_decode import decode_cast_phase

    assert decode_cast_phase(PlanPhase("P0", ActionCode.CAST, int(Spell.HIDE_FEATURE), [35, 89])).feature_id == 89
    assert decode_cast_phase(PlanPhase("P0", ActionCode.CAST, int(Spell.HIDE_FEATURE), [35])).feature_id is None  # a real order
