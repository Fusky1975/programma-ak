"""Hide Feature: a hidden place does not exist for the other Kingdoms while the spell lasts (user ruling 2026-12-08)."""

from __future__ import annotations

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Maneuver
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.race import Race
from ak_engine.report.turn_report import describe_adventure_report, describe_search
from ak_engine.turn.exploration import feature_hidden_from
from ak_engine.turn.monster_raids import maybe_dissipate_hidden_feature
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import execute_search

PLACE = HexCoord(3, 3)


def _state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Hidera", Race.HUMAN, Alignment.GOOD, PLACE))
    state.add_kingdom(KingdomState(2, "Seeker", Race.HUMAN, Alignment.EVIL, HexCoord(5, 5)))
    state.add_province(ProvinceState(PLACE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Hollow"))
    state.add_leader(LeaderState(1, 1, "Hider", PLACE, is_king=True))
    state.add_leader(LeaderState(2, 2, "Seeker", PLACE, is_king=True))
    feature = Feature(
        feature_id=7, coord=PLACE, kind=FeatureType.CASTLE, guardian_monster=Monster.WEREWOLF,
        guardian_alignment=Alignment.EVIL,
    )
    feature.discovered_by_kingdom = {1: 3, 2: 3}
    feature.magically_hidden = True
    feature.hidden_by_kingdom_id = 1
    state.add_feature(feature)
    return state


def _search(feature_id: int = 7) -> SearchRequest:
    return SearchRequest(feature_id=feature_id, unconfirmed_extra0=0, tactics=[SearchTactic(maneuver=Maneuver.MELEE)])


def test_a_hero_of_another_kingdom_cannot_search_a_hidden_place_and_gets_the_answer_of_a_missing_one():
    state = _state()
    hidden = execute_search(state, 2, _search(), random.Random(1))
    missing = execute_search(state, 2, _search(99), random.Random(1))
    assert not hidden.accepted and hidden.reason == missing.reason == "feature not found"


def test_the_message_is_the_same_for_a_hidden_and_for_a_missing_place():
    state = _state()
    texts = []
    for feature_id in (7, 99):
        result = execute_search(state, 2, _search(feature_id), random.Random(1))
        texts.append(
            describe_search(
                result, state=state, character_name="Seeker", feature_name="", rng=random.Random(1), leader_id=2
            )
        )
    assert texts[0] == texts[1] == ["Seeker could not search the feature because it is unknown to Seeker's kingdom."]


def test_a_hero_of_the_kingdom_that_cast_the_spell_still_enters_the_place():
    state = _state()
    assert execute_search(state, 1, _search(), random.Random(1)).reason != "feature not found"


def test_hand_held_radar_and_a_dissolved_spell_let_the_other_kingdom_see_it_again():
    state = _state()
    feature = state.features[7]
    assert feature_hidden_from(state, feature, 2)
    state.kingdoms[2].discoveries.add(Discovery.HAND_HELD_RADAR)
    assert not feature_hidden_from(state, feature, 2)
    state.kingdoms[2].discoveries.discard(Discovery.HAND_HELD_RADAR)

    class _Always:
        def random(self) -> float:
            return 0.0

    maybe_dissipate_hidden_feature(feature, _Always())
    assert not feature.magically_hidden and feature.hidden_by_kingdom_id is None
    assert not feature_hidden_from(state, feature, 2)


def test_the_hidden_place_leaves_the_adventure_report_of_other_kingdoms_only():
    state = _state()
    others = describe_adventure_report(state, 2, random.Random(1))
    owner = describe_adventure_report(state, 1, random.Random(1))
    assert any("Castle" in line for line in owner)
    assert not any("Castle" in line for line in others)
    state.features[7].magically_hidden = False
    assert any("Castle" in line for line in describe_adventure_report(state, 2, random.Random(1)))


def test_a_place_under_hide_feature_is_marked_h_in_the_adventure_report_of_those_who_still_see_it():
    # User request 2026-12-20: "Blue Springs ... Elemental Sorcer (H)" -- a sign that the spell is on the place.
    state = _state()
    state.features[7].guardian_monster = Monster.ILL_MAGE
    owner = describe_adventure_report(state, 1, random.Random(1))
    row = next(line for line in owner if "Castle" in line)
    assert row.endswith(" (H)") and "Castle" in row

    # the Kingdom that holds a Hand-Held Radar sees the place through the spell, and the spell on it
    state.kingdoms[2].discoveries.add(Discovery.HAND_HELD_RADAR)
    radar = describe_adventure_report(state, 2, random.Random(1))
    assert next(line for line in radar if "Castle" in line).endswith(" (H)")

    state.features[7].magically_hidden = False
    plain = describe_adventure_report(state, 1, random.Random(1))
    assert not any("(H)" in line for line in plain)


def test_the_h_mark_follows_the_monster_column_and_the_unconfirmed_riches_question_mark():
    state = _state()
    state.features[7].guardian_monster = Monster.ILL_MAGE
    state.features[7].discovered_by_kingdom = {1: 1}  # only the place is known: the riches are unconfirmed ("?")
    row = next(line for line in describe_adventure_report(state, 1, random.Random(1)) if "Castle" in line)
    assert row.endswith("    ? (H)")
