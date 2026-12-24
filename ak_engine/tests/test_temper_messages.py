"""Sentences around temperament and alignment that the reports were missing (2026-12-24)."""

from __future__ import annotations

import random

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, ActionCode, Maneuver, Spell
from ak_engine.models.sex import Sex
from ak_engine.models.temper import Temper
from ak_engine.report.turn_report import (
    describe_cast,
    describe_encounter_talk,
    describe_know_alignment_meeting,
    record_kill_enemy_victim_notices,
)
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import CastExecutionResult
from ak_engine.turn.challenge_execution import execute_challenge
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
from ak_engine.turn.experience import add_experience
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.turn.search_decode import SearchTactic

from test_initiative_order import ORIGIN, _base_state, _hero


def _cast(**kwargs) -> CastExecutionResult:
    return CastExecutionResult(CastRequest(spell=Spell.KILL_ENEMY, target=20), applied=True, **kwargs)


def test_a_coma_is_not_told_as_a_death():
    line = describe_cast(_cast(kill_enemy_coma=True), caster_name="Aldric", rng=random.Random(1), target_name="Borin")

    assert line.startswith("Aldric cast a Kill Enemy spell.")
    assert "Borin fell into a deathly coma, and only the prayers of his troops kept him alive." in line
    assert "cowardly, imbecilic, unteachable shadow of his former self" in line
    assert "magically killed" not in line


def test_a_kill_enemy_death_ends_with_its_closing_words():
    result = _cast(kill_enemy_victim_killed=True, kill_enemy_victim_sex=Sex.FEMALE)

    line = describe_cast(result, caster_name="Aldric", rng=random.Random(1), target_name="Brunilde")

    assert "Brunilde was magically killed by a dark Necromantic spell!" in line
    assert " met her " in line or " die," in line


def _two_kingdoms():
    state = _base_state()
    state.add_leader(_hero(1, 1, ORIGIN))
    state.add_leader(_hero(20, 2, ORIGIN))
    return state


def _results(result):
    return [PhaseDispatchResult(1, 0, "P0", ActionCode.CAST, result, None)]


def test_the_victims_kingdom_reads_of_the_coma_and_of_the_death():
    for flags, words in ((dict(kill_enemy_coma=True), "deathly coma"), (dict(kill_enemy_victim_killed=True), "magically killed")):
        state = _two_kingdoms()

        record_kill_enemy_victim_notices(state, _results(_cast(**flags)), random.Random(1))

        assert words in state.spell_victim_notices_by_kingdom[2][0]
        assert 1 not in state.spell_victim_notices_by_kingdom


def test_nobody_learns_anything_in_a_coma():
    hero = _hero(20, 2, ORIGIN)
    hero.is_comatose = True
    credit = hero.experience_credit

    for _ in range(20):
        outcome = add_experience(hero, Ability.MELEE, 100, random.Random(1))

    assert not outcome.skill_rose and hero.experience_credit == credit
    assert hero.skills is None or hero.skills.pair_for_ability(Ability.MELEE)[0] == 0


def test_know_alignment_tells_the_nature_of_whoever_is_met():
    state = _two_kingdoms()
    state.leaders[20].alignment, state.leaders[20].temper = Alignment.EVIL, Temper.BERSERK
    assert describe_know_alignment_meeting(state, 1, "Aldric", 20, random.Random(1)) == []

    state.leaders[1].advanced_abilities.add(AdvancedAbility.KNOW_ALIGNMENT_TALENT)
    (line,) = describe_know_alignment_meeting(state, 1, "Aldric", 20, random.Random(1))

    assert "alignment-detection talent" in line or "Know_Alignment" in line or "Know Alignment talent" in line
    assert "Aldric judged L20 " in line and "an Evil, " in line


def test_brainwash_is_told_when_the_talk_moves_the_alignment():
    state = _two_kingdoms()
    state.leaders[1].alignment, state.leaders[20].alignment = Alignment.GOOD, Alignment.EVIL
    state.leaders[1].advanced_abilities.add(AdvancedAbility.SPY_BRAINWASH)
    talk = ChallengeRequest(20, 0, [SearchTactic(maneuver=Maneuver.TALK, sub_object=None)])

    result = execute_challenge(state, 1, talk, random.Random(1))
    lines = describe_encounter_talk(result, challenger_name="Aldric", target_name="Borin", rng=random.Random(1))

    assert result.brainwashed
    assert any('"Brainwash"' in line and "closer" in line or '"Brainwash"' in line and "nearer" in line for line in lines)
