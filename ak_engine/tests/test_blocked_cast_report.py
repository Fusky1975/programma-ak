"""A fighter under Spiritwrack / Hand of Death cannot cast or shoot: the report now tells that he tried (user report, Cork against the
Elemental Sorceror, whose two spells were lost in silence)."""

from __future__ import annotations

import random
from unittest.mock import patch

from test_challenge_execution import FIELD, _base_state, _leader_combatant, _resolve_personal_combat_cast, _skills_with
from test_search_execution import LEADER_ID, LOCATION, _state_with_leader, _top_talents

from ak_engine.models.enums import Ability, Maneuver, Spell
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.game_state import GameState, LeaderState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.monster import Monster
from ak_engine.report.turn_report import describe_random_encounter, render_shot_blocked, render_spell_blocked
from ak_engine.turn.challenge_execution import CombatCastEvent
from ak_engine.turn.encounter import EncounterCombatResult
from ak_engine.turn.random_encounter_execution import RandomEncounterResult
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import execute_search


def test_a_blocked_caster_in_a_challenge_records_that_he_tried():
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Caster", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 3, 9))
    other = LeaderState(2, kingdom_id=2, name="Victim", location=FIELD)
    state.add_leader(leader)
    state.add_leader(other)
    caster, target = _leader_combatant(leader, state), _leader_combatant(other, state)
    caster.blocked_from_cast = True
    events: list[CombatCastEvent] = []

    result = _resolve_personal_combat_cast(
        caster, leader, target, other, SearchTactic(Maneuver.CAST, Spell.FIREBALL.value), state, random.Random(1),
        is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(), cast_events=events,
    )

    assert result is None
    assert [(e.spell, e.succeeded, e.blocked) for e in events] == [(Spell.FIREBALL, False, True)]
    assert target.hit_points == _leader_combatant(other, state).hit_points  # nothing happened


def test_a_guardian_under_spiritwrack_is_told_to_have_tried_to_cast():
    """The Elemental Sorceror of the playtest: Spiritwrack first, then its own Fireball is lost."""

    raw = [0] * 30
    raw[Ability.WHITE.value * 2] = 3
    raw[Ability.WHITE.value * 2 + 1] = 9
    state = _state_with_leader(skills=SkillTable(raw_values=raw))
    _top_talents(state)  # the character's talent is higher, so his Spiritwrack comes first
    state.add_feature(Feature(feature_id=1, coord=LOCATION, kind=FeatureType.DUNGEON, guardian_monster=Monster.ELE_MAGE))
    request = SearchRequest(
        feature_id=1, unconfirmed_extra0=0,
        tactics=[SearchTactic(Maneuver.CAST, Spell.SPIRITWRACK.value), SearchTactic(maneuver=Maneuver.MELEE)],
    )
    monster_plan = (SearchTactic(maneuver=Maneuver.CAST, sub_object=Spell.FIREBALL.value),)

    with patch("ak_engine.turn.search_execution.roll_monster_encounter_plan", return_value=monster_plan), patch(
        "ak_engine.turn.search_execution.resolve_personal_combat_spell_cast", return_value=True
    ), patch("ak_engine.turn.search_execution.resolve_melee_duel") as duel:
        duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        result = execute_search(state, LEADER_ID, request, random.Random(0))

    blocked = [event for event in result.cast_events if event.blocked]
    assert [(e.caster_name, e.spell) for e in blocked] == [("monster", Spell.FIREBALL)]


def test_the_blocked_attempt_is_a_sentence_of_the_report():
    line = render_spell_blocked("The Elemental Sorceror", "Fireball", random.Random(1))
    assert "Elemental Sorceror" in line and "Fireball" in line
    assert "bow" in render_shot_blocked("Cork")


def test_a_random_encounter_tells_the_blocked_spell():
    state = GameState()
    event = CombatCastEvent("Cork", "the Elemental Sorceror", Spell.SPIRITWRACK, True)
    blocked = CombatCastEvent("the Elemental Sorceror", "Cork", Spell.FIREBALL, False, by_target=True, blocked=True)
    result = RandomEncounterResult(
        leader_id=1, coord=FIELD, terrain_roll_succeeded=True, monster=Monster.ELE_MAGE, combat_occurred=True,
        winner="a", cast_events=(event, blocked),
    )

    lines = describe_random_encounter(result, state, "Cork", random.Random(2))

    assert any("Fireball" in line and ("could not" in line or "tried" in line or "began" in line) for line in lines)
