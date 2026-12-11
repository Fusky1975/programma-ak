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
