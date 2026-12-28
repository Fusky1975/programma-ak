"""Begging for mercy between characters (AK.OVR 0xE2A1 / 0xCD54), user ruling 2026-12-24."""

import random
from unittest.mock import patch

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Maneuver
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.models.race import Race
from ak_engine.models.temper import Temper
from ak_engine.report.turn_report import describe_challenge, render_begging
from ak_engine.turn.battle_orchestrator import BattleUnit, Commander, _maybe_fight_duel
from ak_engine.turn.challenge_execution import ChallengeCombatOutcome, execute_challenge
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
from ak_engine.turn.combat import Quality
from ak_engine.turn.encounter import (
    Combatant,
    MeleeSwing,
    _character_flees_before_swinging,
    apply_temper_melee_setup,
    resolve_melee_duel,
    take_temper_switches,
)
from ak_engine.turn.search_decode import SearchTactic

FIELD = HexCoord(1, 1)


def _hurt(**kwargs) -> Combatant:
    runner = Combatant(name="Aldric", plea_chance=1.0, **kwargs)
    runner.last_checked_hit_points = 10
    runner.hit_points = 1
    return runner


def test_a_hurt_coward_begs_one_time_in_two_and_only_once():
    outcomes = []
    for seed in range(400):
        runner = _hurt(temper=Temper.COWARDLY)
        outcomes.append(_character_flees_before_swinging(runner, Combatant(name="Borin"), random.Random(seed), may_plead=True))
    assert set(outcomes) == {"", "mercy"}
    assert 0.4 < outcomes.count("mercy") / 400 < 0.6
    runner = _hurt(temper=Temper.COWARDLY, pleaded=True)
    assert _character_flees_before_swinging(runner, Combatant(name="Borin"), random.Random(1), may_plead=True) == ""


def test_nobody_else_begs_by_himself():
    for temper in (Temper.CAUTIOUS, Temper.BRAVE, Temper.BERSERK):
        for seed in range(50):
            runner = _hurt(temper=temper)
            assert _character_flees_before_swinging(runner, Combatant(name="Borin"), random.Random(seed), may_plead=True) == ""


def test_a_control_temper_holder_turns_cowardly_and_begs_after_a_failed_flight():
    for seed in range(200):
        runner = _hurt(temper=Temper.BRAVE, has_control_temper_ability=True, flees_like_a_character=True, flight_attempted=True)
        other = Combatant(name="Titan", melee_damage_range=(8, 12))
        apply_temper_melee_setup(runner, other, random.Random(seed))
        take_temper_switches(runner, other)
        runner.last_checked_hit_points, runner.hit_points = 10, 2
        if _character_flees_before_swinging(runner, other, random.Random(seed), may_plead=True) == "mercy":
            assert runner.temper is Temper.COWARDLY
            assert [e.temper_switch for e in take_temper_switches(runner, other)] == [Temper.COWARDLY]
            return
    raise AssertionError("never begged")


def test_mercy_ends_the_duel_with_both_alive():
    for seed in range(100):
        coward = Combatant(name="Aldric", temper=Temper.COWARDLY, plea_chance=1.0)
        other = Combatant(name="Borin", temper=Temper.BRAVE, plea_chance=0.0)
        result = resolve_melee_duel(coward, other, random.Random(seed), may_plead=True)
        if any(swing.plea == "mercy" for swing in result.melee_swings):
            assert result.winner is None and result.fled_side == "a"
            assert coward.hit_points > 0 and other.hit_points > 0
            return
    raise AssertionError("never spared")


def test_without_may_plead_nobody_begs():
    for seed in range(100):
        coward = Combatant(name="Aldric", temper=Temper.COWARDLY, plea_chance=1.0)
        result = resolve_melee_duel(coward, Combatant(name="Borin"), random.Random(seed))
        assert all(swing.plea is None for swing in result.melee_swings)


def test_a_challenge_ends_in_mercy_with_both_alive_and_the_report_says_so():
    spared_challenger = spared_target = 0
    for seed in range(120):
        state = GameState()
        state.add_kingdom(KingdomState(1, "A", Race.HUMAN, Alignment.GOOD, FIELD))
        state.add_kingdom(KingdomState(2, "B", Race.HUMAN, Alignment.GOOD, FIELD))
        challenger_temper, target_temper = (Temper.BRAVE, Temper.COWARDLY) if seed % 2 else (Temper.COWARDLY, Temper.BRAVE)
        state.add_leader(LeaderState(501, 1, "Aldric", FIELD, temper=challenger_temper, alignment=Alignment.GOOD))
        state.add_leader(LeaderState(601, 2, "Borin", FIELD, temper=target_temper, alignment=Alignment.GOOD))
        request = ChallengeRequest(target_character_id=601, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.MELEE)])
        rng = random.Random(seed)
        result = execute_challenge(state, 501, request, rng)
        mercy = [swing for swing in result.melee_swings if swing.plea == "mercy"]
        if not mercy:
            continue
        assert result.fled and not result.loser_killed and {501, 601} <= set(state.leaders)
        report = "\n".join(describe_challenge(
            result, challenger_leader_id=501, challenger_name="Aldric", target_name="Borin",
            province_name="Peachwood", rng=rng, state=state,
        ))
        assert "relented and let him go free" in report and "fled" not in report
        spared_challenger += mercy[0].attacker == "a"
        spared_target += mercy[0].attacker == "b"
    assert spared_challenger and spared_target


def test_a_refusal_spits_in_the_face_of_the_one_who_begged():
    line = " ".join(render_begging("Aldric", "Borin", False, random.Random(2)))
    assert "Borin just" in line and "Borin's face" not in line


def test_a_commander_let_go_after_begging_demoralizes_his_troops_like_one_who_fled():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, FIELD))
    state.add_kingdom(KingdomState(2, "Defendia", Race.HUMAN, Alignment.GOOD, FIELD))
    state.add_leader(LeaderState(501, 1, "Aldric", FIELD, special_encounter_plan=(SearchTactic(Maneuver.MELEE),)))
    state.add_leader(LeaderState(502, 2, "Borin", FIELD))
    attacker_armies = [ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=501)]
    defender_armies = [ArmyState(201, 2, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=502)]
    attacker_units = [BattleUnit(ArmyType.HVY_CAVALRY, 100.0, source_id=101)]
    defender_units = [BattleUnit(ArmyType.HVY_CAVALRY, 100.0, source_id=201)]
    fought = ChallengeCombatOutcome(
        winner=None, fled=True, melee_swings=(MeleeSwing(attacker="b", hit=False, damage=0, plea="mercy"),)
    )

    with patch("ak_engine.turn.battle_orchestrator.resolve_challenge_combat", return_value=fought):
        outcome = _maybe_fight_duel(
            Commander(leader_id=501, contingent_size=1, tactical_ability=0),
            Commander(leader_id=502, contingent_size=1, tactical_ability=0),
            attacker_armies, defender_armies, attacker_units, defender_units, random.Random(1),
            state=state, use_real_duel_combat=True,
        )

    assert (outcome.loser_side, outcome.loser_fled, outcome.loser_died, outcome.combat) == ("defender", True, False, fought)
    assert defender_units[0].effective_strength == 75.0 and attacker_units[0].effective_strength == 100.0


def test_a_defending_commander_who_flees_from_his_plan_demoralizes_his_troops():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, FIELD))
    state.add_kingdom(KingdomState(2, "Defendia", Race.HUMAN, Alignment.GOOD, FIELD))
    state.add_leader(LeaderState(501, 1, "Aldric", FIELD, special_encounter_plan=(SearchTactic(Maneuver.MELEE),)))
    state.add_leader(LeaderState(502, 2, "Borin", FIELD))
    attacker_armies = [ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=501)]
    defender_armies = [ArmyState(201, 2, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=502)]
    attacker_units = [BattleUnit(ArmyType.HVY_CAVALRY, 100.0, source_id=101)]
    defender_units = [BattleUnit(ArmyType.HVY_CAVALRY, 100.0, source_id=201)]
    fought = ChallengeCombatOutcome(winner=None, fled=True, round_markers=(("fled", "b", None, 0, 0, 0, 0),))

    with patch("ak_engine.turn.battle_orchestrator.resolve_challenge_combat", return_value=fought) as fight:
        outcome = _maybe_fight_duel(
            Commander(leader_id=501, contingent_size=1, tactical_ability=0),
            Commander(leader_id=502, contingent_size=1, tactical_ability=0),
            attacker_armies, defender_armies, attacker_units, defender_units, random.Random(1),
            state=state, use_real_duel_combat=True,
        )

    assert fight.call_args.kwargs["flight_always"] is True
    assert (outcome.loser_side, outcome.loser_fled, outcome.loser_died) == ("defender", True, False)
    assert defender_units[0].effective_strength == 75.0 and attacker_units[0].effective_strength == 100.0
