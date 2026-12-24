"""The challenged character's own Flee in his Special Encounter Plan (user ruling 2026-12-24)."""

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Maneuver
from ak_engine.models.game_state import GameState, KingdomState, LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.models.race import Race
from ak_engine.models.sex import Sex
from ak_engine.models.temper import Temper
from ak_engine.report.turn_report import describe_challenge
from ak_engine.turn.challenge_execution import _leader_combatant, execute_challenge, resolve_challenge_combat
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
from ak_engine.turn.search_decode import SearchTactic

FIELD = HexCoord(1, 1)


def _state(target_plan):
    state = GameState()
    state.add_kingdom(KingdomState(1, "A", Race.HUMAN, Alignment.GOOD, FIELD))
    state.add_kingdom(KingdomState(2, "B", Race.HUMAN, Alignment.EVIL, FIELD))
    state.add_leader(LeaderState(501, 1, "Aldric", FIELD, temper=Temper.BRAVE, sex=Sex.MALE))
    state.add_leader(
        LeaderState(
            601, 2, "Giovanna", FIELD, temper=Temper.BRAVE, sex=Sex.FEMALE,
            special_encounter_plan=[SearchTactic(m) for m in target_plan],
        )
    )
    return state


def _fight(seed, target_plan, caster_plan=(Maneuver.MELEE,), **kwargs):
    state = _state(target_plan)
    caster, target = state.leaders[501], state.leaders[601]
    return resolve_challenge_combat(
        [SearchTactic(m) for m in caster_plan], caster, _leader_combatant(caster, state), target,
        _leader_combatant(target, state), state, random.Random(seed),
        target_tactics=list(target.special_encounter_plan), **kwargs,
    )


def _markers(outcome, side):
    return [marker[0] for marker in outcome.round_markers if marker[0] in ("fled", "flee_failed") and marker[1] == side]


def test_a_flee_at_the_head_of_the_plan_is_tried_first_with_the_usual_chance():
    got_away = 0
    for seed in range(400):
        outcome = _fight(seed, [Maneuver.FLEE])
        first = _markers(outcome, "b")[0]
        if first == "fled":
            got_away += 1
            assert outcome.fled and outcome.winner is None
            assert not any(swing.is_blow for swing in outcome.melee_swings)
        else:  # the failed attempt is her round: his blow goes unanswered
            assert outcome.melee_swings[0].attacker == "a"
    assert 0.75 < got_away / 400 < 0.85  # the same 80% as the challenger against a character


def test_a_failed_flight_is_not_tried_again_and_the_fight_goes_on():
    for seed in range(100):
        outcome = _fight(seed, [Maneuver.FLEE])
        if _markers(outcome, "b") == ["flee_failed"]:
            assert outcome.winner in ("a", "b") or outcome.fled
            return
    raise AssertionError("every flight worked")


def test_a_flee_after_a_blow_is_tried_in_the_second_round():
    for seed in range(100):
        outcome = _fight(seed, [Maneuver.MELEE, Maneuver.FLEE])
        if _markers(outcome, "b") == ["fled"]:
            assert any(swing.is_blow for swing in outcome.melee_swings)  # the first round was fought
            return
    raise AssertionError("never fled in round two")


def test_flight_always_works_in_a_commanders_duel():
    for seed in range(40):
        outcome = _fight(seed, [Maneuver.MELEE, Maneuver.FLEE], flight_always=True)
        assert outcome.fled or outcome.winner is not None
        assert "flee_failed" not in _markers(outcome, "b")


def test_the_challenge_report_tells_her_flight_with_both_alive():
    for seed in range(100):
        state = _state([Maneuver.FLEE])
        request = ChallengeRequest(target_character_id=601, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.MELEE)])
        rng = random.Random(seed)
        result = execute_challenge(state, 501, request, rng)
        result.request = request
        if not (result.fled and ("fled", "b") in [marker[:2] for marker in result.round_markers]):
            continue
        report = "\n".join(describe_challenge(
            result, challenger_leader_id=501, challenger_name="Aldric", target_name="Giovanna",
            province_name="Peachwood", rng=rng, state=state,
        ))
        assert not result.loser_killed and {501, 601} <= set(state.leaders)
        assert "Giovanna" in report.splitlines()[-1] and "Aldric fled" not in report
        return
    raise AssertionError("never fled")
