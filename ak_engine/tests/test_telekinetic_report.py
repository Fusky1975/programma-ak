"""Telekinetic Storm: the victim's damage, the objects that hit the caster too (_LTsColl) and the underwater monsters."""

from __future__ import annotations

import random
from unittest.mock import patch

from test_challenge_execution import FIELD, _base_state, _leader_combatant, _skills_with

from ak_engine.models.enums import Ability, Maneuver, Spell
from ak_engine.models.game_state import LeaderState
from ak_engine.models.monster import Monster
from ak_engine.report.turn_report import render_combat_spell_cast
from ak_engine.turn.challenge_execution import CombatCastEvent, _resolve_personal_combat_cast
from ak_engine.turn.random_encounter_execution import wandering_monster_leader
from ak_engine.turn.search_decode import SearchTactic


def _cast_at(monster: Monster, spell: Spell = Spell.TELEK_STORM) -> CombatCastEvent:
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="Garin", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 4, 9))
    caster_leader.skills.set_pair_for_ability(Ability.ELEMENTAL, 4, 9)  # a Fireball needs its own talent
    standin = wandering_monster_leader(monster, FIELD)
    state.add_leader(caster_leader)
    caster, target = _leader_combatant(caster_leader, state), _leader_combatant(standin, state)
    target.hit_points = 60
    events: list[CombatCastEvent] = []
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True):
        _resolve_personal_combat_cast(
            caster, caster_leader, target, standin, SearchTactic(Maneuver.CAST, spell.value), state, random.Random(2),
            is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(), cast_successes=[], cast_events=events,
            target_monster=monster,
        )
    (event,) = events
    return event


def test_a_storm_on_a_land_monster_hurts_both_and_has_no_detail():
    event = _cast_at(Monster.TROLL)
    assert event.detail == "" and event.damage_dealt > 0 and event.damage_taken > 0


def test_a_storm_or_a_fireball_on_an_underwater_monster_is_flagged_useless():
    for spell in (Spell.TELEK_STORM, Spell.FIREBALL):
        event = _cast_at(Monster.MERMAID, spell)
        assert event.detail == "submarine" and event.damage_dealt == 0 and event.damage_taken == 0


def test_the_objects_that_hit_the_caster_are_told_after_the_victims_damage():
    line = render_combat_spell_cast("Garin", "the Sphinx", Spell.TELEK_STORM, 15, random.Random(1), damage_taken=2)
    assert "15 damage points" in line or "15 points of damage" in line
    assert line.index("Some ") > line.index("15") and "towards Garin" in line and "2" in line.split("Some ")[1]


def test_nothing_hits_the_caster_when_the_victim_is_dead_or_the_storm_does_nothing():
    dead = render_combat_spell_cast("Garin", "the Medusa", Spell.TELEK_STORM, 10, random.Random(1), damage_taken=2, outcome="won")
    assert "Some " not in dead and "towards" not in dead  # SE3__T7.K8: "scored 10 damage points on the Medusa. The Medusa fell"
    useless = render_combat_spell_cast(
        "Garin", "the Mermaid", Spell.TELEK_STORM, 0, random.Random(1), detail="submarine", place_name="Loch"
    )
    assert useless.endswith(", which proved useless in the underwater environs of the Loch.")
    fireball = render_combat_spell_cast("Garin", "the Mermaid", Spell.FIREBALL, 0, random.Random(1), detail="submarine")
    assert "proved useless in the underwater environs" in fireball
