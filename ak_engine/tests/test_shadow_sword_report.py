"""The Shadow Sword's sentences: the opponent keeps his pronoun in a duel, the wielder's own letter says
"my hit points", and no drain is told for an unwounded wielder."""

from __future__ import annotations

import random

from ak_engine.models.game_state import GameState, LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.report.turn_report import _SHADTR_TEMPLATES, _to_first_person, describe_challenge, render_shadow_sword_drain
from ak_engine.turn.challenge_execution import ChallengeExecutionResult
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
from ak_engine.turn.encounter import MeleeSwing

from _helpers import ScriptedRandom


def _drain(variant: int, wielder: str, victim: str) -> str:
    from ak_engine.report.turn_report import combat_pronouns

    with combat_pronouns({wielder: "his", victim: "his"}):
        return render_shadow_sword_drain(wielder, victim, 8, ScriptedRandom([0.1] * 10, choice_indices=[variant]))


def test_every_drain_sentence_reads_my_hit_points_in_the_wielders_letter():
    for variant in range(len(_SHADTR_TEMPLATES)):
        line = _to_first_person(_drain(variant, "Gvidon", "Borak"), "Gvidon")

        assert "my hit points" in line, line


def test_no_drain_sentence_turns_the_wielders_hit_points_into_the_victims():
    for variant in range(len(_SHADTR_TEMPLATES)):
        line = _to_first_person(_drain(variant, "Gvidon", "Borak"), "Borak")

        assert "my hit points" not in line, line


def test_the_challenged_opponent_keeps_his_pronoun():
    state = GameState()
    state.add_leader(LeaderState(1, 1, "Gvidon", HexCoord(4, 4)))
    state.add_leader(LeaderState(2, 2, "Borak", HexCoord(4, 4)))
    result = ChallengeExecutionResult(
        accepted=True,
        combat_occurred=True,
        request=ChallengeRequest(2, 0, []),
        melee_swings=(MeleeSwing(attacker="b", hit=True, damage=5, weapon_proc="shadow_sword_drain", weapon_proc_hit_points=8),),
    )

    lines = describe_challenge(
        result, challenger_leader_id=1, challenger_name="Gvidon", target_name="Borak", province_name="Hotspot",
        rng=random.Random(3), state=state,
    )

    assert not any("Borak's strength" in line or "Borak's nemesis" in line for line in lines), lines
    drain = next(line for line in lines if "Shadow Sword" in line)
    assert "hit points" in drain


def test_the_weapons_are_drawn_in_the_kill_enemy_duel_too():
    from ak_engine.models.enums import Spell
    from ak_engine.models.treasure import Treasure
    from ak_engine.report.turn_report import describe_kill_enemy_berserk_retaliation
    from ak_engine.turn.cast_execution import CastExecutionResult, CastRequest

    result = CastExecutionResult(
        CastRequest(spell=Spell.KILL_ENEMY, target=2),
        applied=False,
        kill_enemy_berserk_winner="a",
        melee_swings=(MeleeSwing(attacker="a", hit=True, damage=5),),
        wielded_weapons=(Treasure.WEAPON_2, None),
    )

    text = " ".join(describe_kill_enemy_berserk_retaliation(result, caster_name="Gvidon", target_name="Borak", rng=random.Random(1)))

    assert "Shadow Sword" in text
