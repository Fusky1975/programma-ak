"""Ice Suspension: the cast and what follows -- immune, flying (crash), slowed, frozen -- and the rounds the victim loses."""

from __future__ import annotations

import random
from unittest.mock import patch

from test_challenge_execution import FIELD, _base_state, _cast_request, _skills_with

from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import LeaderState
from ak_engine.models.monster import ICE_SUSPENSION_FLYING_MONSTERS, Monster
from ak_engine.report.turn_report import render_combat_spell_cast, render_lost_round
from ak_engine.turn.challenge_execution import execute_challenge


def test_the_chimera_and_the_sphinx_crash_like_the_original_says():
    # SE3__T7.K1: "a shell of frigid ice formed around the Chimera. The Chimera dropped, suffering 9 damage points."
    assert {Monster.CHIMERA, Monster.SPHINX} <= ICE_SUSPENSION_FLYING_MONSTERS


def test_the_search_tells_the_crash_the_slowing_and_the_ghost():
    from test_search_execution import LEADER_ID, LOCATION, _state_with_leader, _top_talents
    from unittest.mock import patch as _patch

    from ak_engine.models.feature import Feature, FeatureType
    from ak_engine.models.kingdom import SkillTable
    from ak_engine.turn.encounter import EncounterCombatResult
    from ak_engine.turn.search_decode import SearchRequest, SearchTactic
    from ak_engine.models.enums import Maneuver
    from ak_engine.turn.search_execution import execute_search

    def cast_at(monster: Monster):
        raw = [0] * 30
        raw[Ability.ELEMENTAL.value * 2] = 3
        raw[Ability.ELEMENTAL.value * 2 + 1] = 9
        state = _state_with_leader(skills=SkillTable(raw_values=raw))
        _top_talents(state)
        state.add_feature(Feature(feature_id=1, coord=LOCATION, kind=FeatureType.DUNGEON, guardian_monster=monster))
        request = SearchRequest(
            feature_id=1, unconfirmed_extra0=0,
            tactics=[SearchTactic(Maneuver.CAST, Spell.ICE_SUSPEND.value), SearchTactic(maneuver=Maneuver.MELEE)],
        )
        with _patch("ak_engine.turn.search_execution.roll_monster_encounter_plan", return_value=()), _patch(
            "ak_engine.turn.search_execution.resolve_personal_combat_spell_cast", return_value=True
        ), _patch("ak_engine.turn.search_execution.resolve_melee_duel") as duel:
            duel.return_value = EncounterCombatResult(winner="a", rounds=1)
            result = execute_search(state, LEADER_ID, request, random.Random(0))
        return next(e for e in result.cast_events if e.spell is Spell.ICE_SUSPEND), result

    flying, result = cast_at(Monster.CHIMERA)
    assert flying.detail == "ice_flying" and flying.damage_dealt > 0
    assert [s.unanswered for s in result.melee_swings if s.unanswered][-1] == "stun_last"

    ghost, _ = cast_at(Monster.GHOST)
    assert ghost.detail == "ice_immune"

    slowed, result = cast_at(Monster.TROLL)  # a troll with more hit points than 4 per level
    assert slowed.detail in ("ice_slowed", "ice_frozen")
    if slowed.detail == "ice_slowed":
        kinds = [s.unanswered for s in result.melee_swings if s.unanswered]
        assert kinds and kinds[-1] == "ice_last" and set(kinds[:-1]) <= {"ice"}


def test_the_sentences_of_the_cast():
    rng = random.Random(3)
    flying = render_combat_spell_cast("Garin", "the Gryphon", Spell.ICE_SUSPEND, 5, rng, detail="ice_flying")
    assert ("shell" in flying or "crust" in flying) and "5 damage points" in flying and ("crashed" in flying or "dropped" in flying)
    ghost = render_combat_spell_cast("Garin", "the Ghost", Spell.ICE_SUSPEND, 0, rng, detail="ice_immune")
    assert "translucent form easily glided through the ice" in ghost and "shell" not in ghost
    slowed = render_combat_spell_cast("Garin", "the Troll", Spell.ICE_SUSPEND, 0, rng, detail="ice_slowed")
    assert ("shell" in slowed or "ice" in slowed) and ("break" in slowed or "crack" in slowed)
    frozen = render_combat_spell_cast("Garin", "the Troll", Spell.ICE_SUSPEND, 0, rng, detail="ice_frozen")
    assert "immobilized" in frozen or "locked" in frozen


def test_the_lost_rounds_are_told_by_kind():
    rng = random.Random(1)
    assert "ice" in render_lost_round("ice", "Alain", rng) and "ice" in render_lost_round("ice_last", "Alain", rng)
    assert "break" in render_lost_round("ice", "Alain", rng)
    assert render_lost_round("stun", "Alain", rng) and render_lost_round("stun_last", "Alain", rng)
    assert render_lost_round("", "Alain", rng) == ""


def test_a_wandering_gryphon_in_a_random_encounter_crashes_with_the_same_words():
    from test_challenge_execution import _leader_combatant

    from ak_engine.models.enums import Maneuver
    from ak_engine.turn.challenge_execution import CombatCastEvent, _resolve_personal_combat_cast
    from ak_engine.turn.random_encounter_execution import wandering_monster_leader
    from ak_engine.turn.search_decode import SearchTactic

    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="Garin", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 3, 9))
    standin = wandering_monster_leader(Monster.GRYPHON, FIELD)
    state.add_leader(caster_leader)
    caster, target = _leader_combatant(caster_leader, state), _leader_combatant(standin, state)
    events: list[CombatCastEvent] = []
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True):
        _resolve_personal_combat_cast(
            caster, caster_leader, target, standin, SearchTactic(Maneuver.CAST, Spell.ICE_SUSPEND.value), state,
            random.Random(2), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
            cast_successes=[], cast_events=events, target_monster=Monster.GRYPHON,
        )
    (event,) = events
    assert event.detail == "ice_flying" and event.damage_dealt >= 5
    assert caster.bonus_unanswered_attacks == caster.stun_bonus_rounds and 1 <= caster.stun_bonus_rounds <= 3


def test_a_frozen_guardian_is_told_with_the_seized_item_and_the_wait():
    from ak_engine.models.treasure import Treasure

    line = render_combat_spell_cast(
        "Garin", "the Troll", Spell.ICE_SUSPEND, 0, random.Random(3), detail="ice_frozen", items=(Treasure.WAND_RESURRECTION,)
    )
    assert "treasure" in line and "Resurrection" in line and "waited for the ice to melt" in line
    assert line.index("treasure") < line.index("waited")  # _LShIce, then G_ISpoils, then _LWMelt
    hero = render_combat_spell_cast("Garin", "Alain", Spell.ICE_SUSPEND, 0, random.Random(3), detail="ice_frozen")
    assert "treasure" not in hero and "waited for the ice to melt" in hero


def test_a_frozen_hero_loses_three_rounds_and_nothing_is_seized():
    from test_challenge_execution import _leader_combatant

    from ak_engine.models.enums import Maneuver
    from ak_engine.turn.challenge_execution import CombatCastEvent, _resolve_personal_combat_cast
    from ak_engine.turn.search_decode import SearchTactic

    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="Garin", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 3, 9))
    victim_leader = LeaderState(2, kingdom_id=2, name="Alain", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(victim_leader)
    caster, target = _leader_combatant(caster_leader, state), _leader_combatant(victim_leader, state)
    target.hit_points = 3  # at most 4 per level: frozen
    events: list[CombatCastEvent] = []
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True):
        result = _resolve_personal_combat_cast(
            caster, caster_leader, target, victim_leader, SearchTactic(Maneuver.CAST, Spell.ICE_SUSPEND.value), state,
            random.Random(2), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(), cast_successes=[],
            cast_events=events,
        )
    assert result is None  # no win on the spot
    (event,) = events
    assert event.detail == "ice_frozen" and event.items == ()
    assert caster.bonus_unanswered_attacks == 3 and caster.ice_bonus_rounds == 3
