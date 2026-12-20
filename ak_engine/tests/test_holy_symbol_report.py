"""Holy Symbol against an Undead / Anti-Holy (or, Enhanced, Evil) target: "the spell caused X to moan in agony" (_LVuln)."""

from __future__ import annotations

import random
from unittest.mock import patch

from test_challenge_execution import FIELD, _base_state, _cast_request, _leader_combatant, _skills_with

from ak_engine.models.alignment import Alignment
from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.enums import Ability, Maneuver, Spell
from ak_engine.models.game_state import LeaderState
from ak_engine.report.turn_report import render_combat_spell_cast, render_holy_symbol_vulnerable
from ak_engine.turn.challenge_execution import CombatCastEvent, _resolve_personal_combat_cast
from ak_engine.turn.search_decode import SearchTactic


def _cast_at(alignment: Alignment, *, enhanced: bool = False) -> CombatCastEvent:
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="Teleko", location=FIELD, skills=_skills_with(Ability.WHITE, 3, 9))
    if enhanced:
        caster_leader.advanced_abilities.add(AdvancedAbility.ENHANCED_HOLY_SYMBOL)
    target_leader = LeaderState(2, kingdom_id=2, name="Kwoth", location=FIELD, alignment=alignment)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster, target = _leader_combatant(caster_leader, state), _leader_combatant(target_leader, state)
    events: list[CombatCastEvent] = []
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True):
        _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, SearchTactic(Maneuver.CAST, Spell.HOLY_SYMBOL.value), state,
            random.Random(2), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
            cast_successes=[], cast_events=events,
        )
    (event,) = events
    return event


def test_an_undead_or_anti_holy_target_is_told_to_suffer():
    for alignment in (Alignment.UNDEAD, Alignment.ANTI_HOLY):
        event = _cast_at(alignment)
        assert event.detail == "vulnerable" and event.damage_dealt > 0


def test_an_evil_target_suffers_only_from_the_enhanced_holy_symbol():
    assert _cast_at(Alignment.EVIL).detail == ""
    assert _cast_at(Alignment.EVIL, enhanced=True).detail == "vulnerable_enhanced"
    assert _cast_at(Alignment.GOOD, enhanced=True).detail == ""


def test_the_vulnerable_sentence_follows_the_real_reports():
    plain = render_holy_symbol_vulnerable("Cork", "the Vampire", 8, False, random.Random(1))
    assert plain.startswith("The spell ") and ("moan" in plain or "shriek" in plain) and "8" in plain and "Vampire" in plain
    enhanced = render_holy_symbol_vulnerable("Giovanna", "Teleko", 11, True, random.Random(1))
    assert enhanced.startswith("By Giovanna's special Advanced White Magic powers, the spell ") and "11" in enhanced


def test_the_cast_line_tells_the_golden_cross_then_the_pain():
    line = render_combat_spell_cast("Cork", "the Vampire", Spell.HOLY_SYMBOL, 8, random.Random(3), detail="vulnerable")
    assert "golden mist" in line and line.index("golden mist") < line.index("The spell")
    ordinary = render_combat_spell_cast("Cork", "Kwoth", Spell.HOLY_SYMBOL, 0, random.Random(3))
    assert "golden mist" in ordinary and "The spell" not in ordinary


def test_a_search_guardian_that_is_undead_suffers_and_it_is_told():
    from test_search_execution import LEADER_ID, LOCATION, _state_with_leader, _top_talents

    from ak_engine.models.feature import Feature, FeatureType
    from ak_engine.models.kingdom import SkillTable
    from ak_engine.models.monster import Monster
    from ak_engine.turn.encounter import EncounterCombatResult
    from ak_engine.turn.search_decode import SearchRequest
    from ak_engine.turn.search_execution import execute_search

    raw = [0] * 30
    raw[Ability.WHITE.value * 2] = 3
    raw[Ability.WHITE.value * 2 + 1] = 9
    state = _state_with_leader(skills=SkillTable(raw_values=raw))
    _top_talents(state)
    state.add_feature(Feature(feature_id=1, coord=LOCATION, kind=FeatureType.DUNGEON, guardian_monster=Monster.VAMPIRE))
    request = SearchRequest(
        feature_id=1, unconfirmed_extra0=0,
        tactics=[SearchTactic(Maneuver.CAST, Spell.HOLY_SYMBOL.value), SearchTactic(maneuver=Maneuver.MELEE)],
    )

    with patch("ak_engine.turn.search_execution.roll_monster_encounter_plan", return_value=()), patch(
        "ak_engine.turn.search_execution.resolve_personal_combat_spell_cast", return_value=True
    ), patch("ak_engine.turn.search_execution.resolve_melee_duel") as duel:
        duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        result = execute_search(state, LEADER_ID, request, random.Random(0))

    (event,) = [e for e in result.cast_events if e.spell is Spell.HOLY_SYMBOL]
    assert event.detail == "vulnerable" and event.damage_dealt > 0
