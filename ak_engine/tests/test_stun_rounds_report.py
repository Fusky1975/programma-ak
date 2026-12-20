"""Psychic Blast: every free round the stunned victim loses is told (STUN.X), "Alain stood stunned" (2026-12-20)."""

from __future__ import annotations

import random
from unittest.mock import patch

from test_challenge_execution import FIELD, _base_state, _cast_request, _skills_with

from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import LeaderState
from ak_engine.models.monster import Monster
from ak_engine.report.turn_report import describe_random_encounter, render_stunned
from ak_engine.turn.encounter import MeleeSwing
from ak_engine.turn.challenge_execution import execute_challenge
from ak_engine.turn.random_encounter_execution import RandomEncounterResult



def test_the_free_rounds_of_a_psychic_blast_are_marked_as_stun_rounds():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.PSYCHIC_BLAST)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_psychic_blast_stun_rounds", return_value=3
    ), patch("ak_engine.turn.challenge_execution.roll_melee_attack", return_value=1):
        result = execute_challenge(state, 1, request, rng=random.Random(3))

    free = [swing for swing in result.melee_swings if swing.unanswered]
    assert len(free) == 3 and all(swing.attacker == "a" for swing in free)
    # the original (AK.OVR 0xAD19): the stunned side loses N rounds, tells "stunned" N-1 times and "recovered" the last
    assert [swing.unanswered for swing in free] == ["stun", "stun", "stun_last"]


def test_each_lost_round_is_told_before_the_free_blow():
    state = _base_state()
    swings = (
        MeleeSwing(attacker="b", hit=True, damage=2, unanswered="stun"),
        MeleeSwing(attacker="b", hit=True, damage=5, unanswered="stun_last"),
        MeleeSwing(attacker="b", hit=True, damage=1),
    )
    result = RandomEncounterResult(
        leader_id=1, coord=FIELD, terrain_roll_succeeded=True, monster=Monster.ILL_MAGE, combat_occurred=True,
        winner="b", melee_swings=swings,
    )

    lines = describe_random_encounter(result, state, "Alain", random.Random(5))

    stun_markers = ("stun", "dazed", "bewilder")
    stunned = [line for line in lines if any(marker in line.lower() for marker in stun_markers) and "Alain" in line]
    assert len(stunned) >= 2
    assert any(word in " ".join(lines) for word in ("recovered", "wore off", "cleared", "prepared"))  # the last lost round
    assert render_stunned("Alain", random.Random(1))
