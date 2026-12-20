"""Fireball ([4.2.4]: 1-8 damage plus 1 per level, "inefficace contro i mostri sottomarini"): the underwater monsters, told as the real
reports tell it (SPNOTE.X2: ", which proved useless in the underwater environs of the &."), and the Enhanced Elemental Combat that
makes it work there (AK.OVR 0x7B95: _SANote 43 first)."""

from __future__ import annotations

import random
from unittest.mock import patch

from test_search_execution import LEADER_ID, LOCATION, _state_with_leader, _top_talents
from test_telekinetic_report import _cast_at

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.enums import ActionCode, Maneuver, Spell
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.monster import SUBMARINE_MONSTERS, Monster
from ak_engine.report.turn_report import describe_turn_results
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import execute_search


def _search_report(monster: Monster, kind: FeatureType, *, enhanced: bool = False) -> tuple[list, str]:
    state = _state_with_leader()
    _top_talents(state)
    state.leaders[LEADER_ID].name = "Garin"
    if enhanced:
        state.leaders[LEADER_ID].advanced_abilities.add(AdvancedAbility.ENHANCED_COMBAT_EL_SPELLS)
    state.add_feature(Feature(feature_id=1, coord=LOCATION, kind=kind, guardian_monster=monster))
    request = SearchRequest(
        feature_id=1, unconfirmed_extra0=0,
        tactics=[SearchTactic(Maneuver.CAST, Spell.FIREBALL.value), SearchTactic(maneuver=Maneuver.MELEE)],
    )
    with patch("ak_engine.turn.search_execution.roll_monster_encounter_plan", return_value=()), patch(
        "ak_engine.turn.search_execution.resolve_personal_combat_spell_cast", return_value=True
    ):
        result = execute_search(state, LEADER_ID, request, random.Random(3))
    result.request = request
    entry = PhaseDispatchResult(leader_id=LEADER_ID, segment_index=0, phase_label="P0", action=ActionCode.SEARCH, result=result, error=None)
    return result.cast_events, "\n".join(describe_turn_results([entry], state, random.Random(1)))


def test_every_underwater_monster_shrugs_off_a_fireball_in_the_challenge_path_too():
    for monster in SUBMARINE_MONSTERS:
        event = _cast_at(monster, Spell.FIREBALL)
        assert event.detail == "submarine" and event.damage_dealt == 0


def test_a_fireball_in_the_loch_is_told_useless_with_the_place_and_the_guardian_is_unhurt():
    events, text = _search_report(Monster.GI_OCTOPUS, FeatureType.LOCH)

    (event,) = events
    assert event.detail == "submarine" and event.damage_dealt == 0
    assert "cast a Fireball spell, which proved useless in the underwater environs of the Loch." in text
    assert "inflicted" not in text.split("underwater environs")[0]


def test_a_fireball_on_a_land_monster_hurts_it_and_needs_no_note():
    events, text = _search_report(Monster.TROLL, FeatureType.CAVE)

    (event,) = events
    assert event.detail == "" and event.damage_dealt > 0
    assert "underwater" not in text and "Elemental powers" not in text


def test_with_the_enhanced_elemental_combat_the_fireball_works_underwater_and_the_ability_is_credited():
    events, text = _search_report(Monster.GI_OCTOPUS, FeatureType.SUNK_CITY, enhanced=True)

    (event,) = events
    assert event.detail == "submarine_enhanced" and event.damage_dealt > 0
    assert "cast a Fireball spell. By Garin's enhanced Elemental powers, Garin " in text
    assert "proved useless" not in text
