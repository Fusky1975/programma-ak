"""Resurrection ([4.21.1]): what the report says when the spell is not allowed -- ILLEG.X2's own sentences, read off the compiled
routine (`AK.EXE` 0xF3xx): the target was in another province, was still alive, a Royal Heir already trained, a King."""

from __future__ import annotations

import random
import re

import pytest
from test_cast_execution import CASTER_ID, LOCATION, _skills_with, build_state
from test_turn_processor import BOARD_WIDTH, _cast_phase

from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import LeaderState
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report, _illegal_character_cast_line
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import CastExecutionResult
from ak_engine.turn.turn_processor import TurnLeader, run_turn


def _letter(state, spell: Spell, target: int) -> str:
    phase = _cast_phase("P0", spell, target)
    plan = ActionPlan(leader_id=CASTER_ID, segments=[PlanSegment(0, 0, (), {"P0": phase})])
    results = run_turn(
        [TurnLeader(Leader(leader_id=CASTER_ID, name="Priest", plan=plan), 1)], state, board_width=BOARD_WIDTH,
        rng=random.Random(1),
    )
    letter = compose_letter_report(
        results, state, 1, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH, pascal_layout=True
    )
    return " ".join(" ".join(letter).split())


def _state():
    state = build_state()
    state.leaders[CASTER_ID].skills = _skills_with(Ability.WHITE, 9)
    return state


def test_resurrecting_someone_still_alive_says_so():
    state = _state()
    state.add_leader(LeaderState(30, 1, "Gregor", LOCATION))
    assert "Caster could not cast Resurrection on Gregor because he was still alive." in _letter(state, Spell.RESURRECTION, 30)


def test_resurrecting_someone_who_died_in_another_province_says_so():
    state = _state()
    state.dead_leaders[31] = LeaderState(31, 2, "Morwen", HexCoord(9, 9))
    letter = _letter(state, Spell.RESURRECTION, 31)
    assert re.search(r"Caster could not cast Resurrection on Morwen because (he|she|they) was in another province\.", letter)


@pytest.mark.parametrize(
    "spell, reason, expected",
    [
        (Spell.RESURRECTION, "Royal Heir has trained past the Resurrection threshold",
         "I could not resurrect Gregor's predecessor because he had already advanced in skill."),
        (Spell.KILL_ENEMY, "target is a King, immune to Kill Enemy", "Kings are invulnerable to Kill Enemy."),
        (Spell.CHARM, "a King cannot be acquired by Action Charm", "Kings are invulnerable to Charm."),
        (Spell.CHARM, "target commands military units", "he commanded armies."),
    ],
)
def test_the_other_refusals_use_the_originals_words(spell, reason, expected):
    state = _state()
    state.add_leader(LeaderState(30, 1, "Gregor", LOCATION))
    result = CastExecutionResult(CastRequest(spell, 30), applied=False, reason=reason)
    line = _illegal_character_cast_line(result, state, "I")
    assert line is not None and expected in line


# -- alignments (AK.EXE 0xF5D6-0xF72x): Divine King -> Good; Enhanced -> the caster's King; still Undead -> the caster himself --


def _alignment_after(caster_alignment, dead_alignment, *, kingdom_alignment=None, enhanced=False):
    from ak_engine.models.advanced_ability import AdvancedAbility
    from ak_engine.models.alignment import Alignment  # noqa: F401
    from ak_engine.turn.cast_execution import execute_cast

    state = build_state()  # kingdom 1 Good, kingdom 2 Evil
    if kingdom_alignment is not None:
        state.kingdoms[1].alignment = kingdom_alignment
    state.leaders[CASTER_ID].alignment = caster_alignment
    if enhanced:
        state.leaders[CASTER_ID].advanced_abilities.add(AdvancedAbility.ENHANCED_RESURRECTION)
    state.dead_leaders[78] = LeaderState(78, 2, "Fallen", LOCATION, alignment=dead_alignment)
    result = execute_cast(state, 1, CASTER_ID, CastRequest(Spell.RESURRECTION, 78))
    assert result.applied is True
    return state.leaders[78].alignment


def test_an_undead_hero_takes_the_alignment_of_the_caster_himself_not_of_his_kingdom():
    from ak_engine.models.alignment import Alignment

    # an Evil hero in a Good Kingdom: the Undead hero he raises becomes Evil, not Good
    assert _alignment_after(Alignment.EVIL, Alignment.UNDEAD) is Alignment.EVIL


def test_an_undead_hero_raised_by_an_undead_caster_stays_undead():
    from ak_engine.models.alignment import Alignment

    assert _alignment_after(Alignment.UNDEAD, Alignment.UNDEAD) is Alignment.UNDEAD


def test_a_living_type_hero_keeps_his_alignment_without_the_enhanced_ability_or_a_divine_king():
    from ak_engine.models.alignment import Alignment

    assert _alignment_after(Alignment.EVIL, Alignment.NEUTRAL) is Alignment.NEUTRAL


def test_enhanced_resurrection_gives_the_kings_alignment_and_that_wins_over_the_casters_own_for_an_undead_hero():
    from ak_engine.models.alignment import Alignment

    # the King is Good, the caster Evil: Enhanced makes the hero Good first, so he is no longer Undead for the last rule
    assert _alignment_after(Alignment.EVIL, Alignment.UNDEAD, enhanced=True) is Alignment.GOOD


def test_charm_and_kill_enemy_on_a_dead_or_undead_target_say_he_was_dead():
    # AK.EXE 0x110BB (Charm) / 0xFEBE (Kill Enemy): ILLEG "could not see [ because [1 was dead."
    from ak_engine.models.alignment import Alignment

    state = _state()
    state.dead_leaders[32] = LeaderState(32, 2, "Corvin", LOCATION)
    state.add_leader(LeaderState(33, 2, "Vlad", LOCATION, alignment=Alignment.UNDEAD))
    for spell, target_id, name in ((Spell.CHARM, 32, "Corvin"), (Spell.KILL_ENEMY, 33, "Vlad")):
        reason = "target character not found" if target_id == 32 else "target is Undead, immune to Kill Enemy"
        result = CastExecutionResult(CastRequest(spell, target_id), applied=False, reason=reason)
        line = _illegal_character_cast_line(result, state, "I")
        assert line is not None and f"could not see {name} because" in line and line.endswith("dead.")


def test_a_protected_charm_that_wears_off_is_told_to_both_kingdoms():
    # _LPsych (S_Adv): "< loyally returned to [, the Charm spell having worn off."
    from ak_engine.models.discovery import Discovery
    from ak_engine.report.turn_report import describe_charm_wear_off

    state = _state()
    state.kingdoms[2].discoveries.add(Discovery.ANALYTICAL_PSYCHOLOGY)
    state.add_leader(LeaderState(34, 2, "Rolf", LOCATION))
    phase = _cast_phase("P0", Spell.CHARM, 34)
    plan = ActionPlan(leader_id=CASTER_ID, segments=[PlanSegment(0, 0, (), {"P0": phase})])
    for seed in range(1, 60):
        state_try = _state()
        state_try.kingdoms[2].discoveries.add(Discovery.ANALYTICAL_PSYCHOLOGY)
        state_try.leaders[CASTER_ID].skills = _skills_with(Ability.PSYCHIC, 9)
        state_try.add_leader(LeaderState(34, 2, "Rolf", LOCATION))
        run_turn([TurnLeader(Leader(leader_id=CASTER_ID, name="Priest", plan=plan), 1)], state_try, board_width=BOARD_WIDTH, rng=random.Random(seed))
        if state_try.charm_wear_off_events:
            assert state_try.charm_wear_off_events == [(34, 1, 2)]
            assert state_try.leaders[34].kingdom_id == 2
            for kingdom_id in (1, 2):
                [line] = describe_charm_wear_off(state_try, kingdom_id)
                assert line.startswith("Rolf loyally returned to ") and line.endswith(", the Charm spell having worn off.")
            return
    pytest.fail("the Charm never worked")


def test_a_character_who_tries_to_charm_himself_is_told_he_cannot():
    # User ruling 2026-12-11: "mi spiace ma non posso incantare me stesso"
    state = _state()
    state.leaders[CASTER_ID].skills = _skills_with(Ability.PSYCHIC, 9)
    letter = _letter(state, Spell.CHARM, CASTER_ID)
    assert re.search(r"Caster could not cast Charm because (he|she|they) cannot charm (himself|herself|themselves)\.", letter)
    result = CastExecutionResult(CastRequest(Spell.CHARM, CASTER_ID), applied=False, reason="a character cannot charm himself")
    assert _illegal_character_cast_line(result, state, "I") == "I could not cast Charm: sorry, but I cannot charm myself."


def test_a_kill_enemy_on_oneself_is_refused_with_the_originals_words():
    # AK.EXE 0xFE75: ILLEG "could not summon the courage to carry out his instructions."
    from ak_engine.turn.cast_execution import execute_cast

    state = _state()
    state.leaders[CASTER_ID].skills = _skills_with(Ability.NECROMANCY, 9)
    result = execute_cast(state, 1, CASTER_ID, CastRequest(Spell.KILL_ENEMY, CASTER_ID))
    assert result.applied is False and result.reason == "a character cannot kill himself"
    assert CASTER_ID in state.leaders  # nothing happened to him
    line = _illegal_character_cast_line(result, state, "I")
    assert line == "I could not summon the courage to carry out my instructions."
    assert "could not summon the courage to carry out" in (_letter(_state_with_necro(), Spell.KILL_ENEMY, CASTER_ID))


def _state_with_necro():
    state = _state()
    state.leaders[CASTER_ID].skills = _skills_with(Ability.NECROMANCY, 9)
    return state


# -- a dead King raised through his Royal Heir, or in the very turn he died ([4.21.1]) --


def _dead_king_state(*, heir_installed: bool, caster_kingdom: int):
    state = _state()
    state.add_leader(LeaderState(78, 2, "Old King", LOCATION, is_king=True))
    state.remove_leader(78)
    if heir_installed:
        state.install_pending_royal_heirs()
    state.leaders[CASTER_ID].kingdom_id = caster_kingdom
    return state


@pytest.mark.parametrize("caster_kingdom", [1, 2])
def test_a_king_raised_through_his_heir_resumes_his_own_throne_whoever_casts(caster_kingdom):
    from ak_engine.turn.cast_execution import execute_cast

    state = _dead_king_state(heir_installed=True, caster_kingdom=caster_kingdom)
    result = execute_cast(state, caster_kingdom, CASTER_ID, CastRequest(Spell.RESURRECTION, 78), random.Random(1))

    assert result.applied is True
    king = state.leaders[78]
    assert king.is_king and not king.is_royal_heir and king.kingdom_id == 2 and king.name == "Old King"
    assert 78 not in state.dead_leaders


@pytest.mark.parametrize("caster_kingdom", [1, 2])
def test_a_king_raised_in_the_turn_he_died_gets_no_heir_and_stays_in_his_kingdom(caster_kingdom):
    # He died earlier this same turn: his Heir only appears at the end of it. The raising used to hand him to the caster's Kingdom
    # and the end of the turn then looked for a dead King who was no longer there (KeyError).
    from ak_engine.turn.cast_execution import execute_cast

    state = _dead_king_state(heir_installed=False, caster_kingdom=caster_kingdom)
    result = execute_cast(state, caster_kingdom, CASTER_ID, CastRequest(Spell.RESURRECTION, 78), random.Random(1))

    assert result.applied is True
    assert state.leaders[78].kingdom_id == 2 and state.leaders[78].is_king
    assert 78 not in state.pending_king_successions

    state.install_pending_royal_heirs()  # the end of the turn

    assert state.leaders[78].is_royal_heir is False and state.leaders[78].kingdom_id == 2


def test_the_letter_of_a_priest_who_raised_a_king_through_his_heir_tells_it():
    state = _dead_king_state(heir_installed=True, caster_kingdom=1)
    letter = _letter(state, Spell.RESURRECTION, 78)
    assert "Old King was resurrected by the spell cast by Caster." in letter
    assert state.leaders[78].kingdom_id == 2 and state.leaders[78].is_king


def test_a_king_raised_by_another_kingdom_is_told_who_did_it():
    # User ruling 2026-12-20: "King X was resurrected by Y of the realm of Z." -- to the King's own Kingdom only.
    from ak_engine.report.turn_report import describe_king_raised_by_stranger
    from ak_engine.turn.cast_execution import execute_cast

    state = _dead_king_state(heir_installed=True, caster_kingdom=1)
    assert execute_cast(state, 1, CASTER_ID, CastRequest(Spell.RESURRECTION, 78), random.Random(1)).applied

    [line] = describe_king_raised_by_stranger(state, 2)
    assert line.startswith("King Old King was resurrected by Caster of the realm of ") and line.endswith(".")
    assert describe_king_raised_by_stranger(state, 1) == []


def test_a_king_raised_by_his_own_kingdom_needs_no_such_sentence():
    from ak_engine.report.turn_report import describe_king_raised_by_stranger
    from ak_engine.turn.cast_execution import execute_cast

    state = _dead_king_state(heir_installed=True, caster_kingdom=2)
    assert execute_cast(state, 2, CASTER_ID, CastRequest(Spell.RESURRECTION, 78), random.Random(1)).applied
    assert describe_king_raised_by_stranger(state, 2) == []
