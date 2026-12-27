"""Audit of the Illusion Magic personal-combat spells: what sees through Invisibility and the notes of the
Illusionist's talents, in a duel, a Search and a wandering-monster encounter."""

import random
from unittest.mock import patch

import pytest

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import ActionCode, Maneuver, Spell
from ak_engine.models.monster import Monster
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import _to_first_person, describe_illusion_log, describe_random_encounter_combat
from ak_engine.turn import random_encounter_execution as wander
from ak_engine.turn import search_execution
from ak_engine.turn.search_execution import SearchTactic

from test_mute_actions import FLEE, MELEE, _duel, _search
from test_white_magic_audit import _cast, _setup

INVISIBILITY = _cast(Spell.INVISIBILITY)
STEAL = SearchTactic(Maneuver.STEAL)
IMPROVED = "power of Improved Invisibility, "
IMPROVED_ALT = "ability of Improved Invisibility, "


def _illusionist(*abilities):
    state = _setup(ILLUSION=4, MELEE=2, THIEF=2)
    state.leaders[1].advanced_abilities.update(abilities)
    return state


def _noted(text: str) -> bool:
    return IMPROVED in text or IMPROVED_ALT in text


def _first_cast(make_state, tactics, run):
    """The first seed in which the Invisibility comes off: (state, result, text)."""

    for seed in range(1, 80):
        state = make_state()
        result, lines = run(state, list(tactics), seed)
        if any(e.spell is Spell.INVISIBILITY and e.succeeded for e in result.cast_events):
            return state, result, " ".join(lines)
    raise AssertionError("never cast")


def _run_duel(state, tactics, seed):
    return _duel(state, tactics, seed=seed)


def _wandering(monster, tactics, seed, *, enhanced):
    state = _illusionist(*((AdvancedAbility.ENHANCED_INVISIBILITY,) if enhanced else ()))
    state.leaders[1].special_encounter_plan = tuple(tactics)
    plan = ActionPlan(leader_id=1, segments=[PlanSegment(
        plan_start=0, plan_end=0, sp=(), phases={"P0": PlanPhase("P0", ActionCode.LMOVE, 0)}
    )])
    mod = "ak_engine.turn.random_encounter_execution."
    with patch(mod + "random_encounter_gate_open", return_value=True), \
            patch(mod + "is_leader_eligible_for_random_encounter", return_value=True), \
            patch(mod + "terrain_roll", return_value=True), patch(mod + "select_random_monster", return_value=monster), \
            patch(mod + "is_patrol_framing", return_value=False), \
            patch(mod + "roll_monster_encounter_plan", return_value=(MELEE,)):
        result = wander.resolve_random_encounter(
            state, 1, state.leaders[1].location, plan, check_escort=False, rng=random.Random(seed)
        )
    return result, describe_random_encounter_combat(
        result, character_name="Gvidon", opponent_name="the Titan", rng=random.Random(seed)
    )


def test_witchsight_laughs_at_the_invisibility_and_no_one_is_invisible():
    def make():
        state = _illusionist()
        state.leaders[2].advanced_abilities.add(AdvancedAbility.WITCHSIGHT_TALENT)
        return state

    _state, result, text = _first_cast(make, [INVISIBILITY, MELEE], _run_duel)

    assert result.cast_events[0].detail == "witchsight"
    assert "But Borak just laughed at the Invisibility spell, seemingly unaffected by it." in text


def test_the_crystal_of_true_seeing_stops_the_invisibility():
    def make():
        state = _illusionist()
        state.add_item(Treasure.AMULET_ANTI_ILLUSION, owner_leader_id=2)
        return state

    _state, result, text = _first_cast(make, [INVISIBILITY, MELEE], _run_duel)

    assert result.cast_events[0].detail == "warded"
    assert "fading into invisibility" not in text


def test_infrared_goggles_are_told_to_weaken_the_invisibility():
    def make():
        state = _illusionist()
        state.kingdoms[2].discoveries.add(Discovery.INFRARED_GOGGLES)
        return state

    _state, result, text = _first_cast(make, [INVISIBILITY, MELEE], _run_duel)

    assert result.cast_events[0].detail == "reduced_goggles"
    assert (
        "The impact of the Invisibility spell seemed to have been reduced by the Infrared Goggles, "
        "an anti-spell Sage Discovery." in text
    )


@pytest.mark.parametrize("enhanced", [True, False])
@pytest.mark.parametrize("tactic", [FLEE, STEAL])
def test_improved_invisibility_is_told_before_the_flight_and_the_theft_of_a_duel(tactic, enhanced):
    abilities = (AdvancedAbility.ENHANCED_INVISIBILITY,) if enhanced else ()
    for seed in range(1, 60):
        state = _illusionist(*abilities)
        result, lines = _duel(state, [INVISIBILITY, tactic, MELEE], seed=seed)
        if not any(e.spell is Spell.INVISIBILITY and e.succeeded for e in result.cast_events):
            continue
        noted = [line for line in lines if _noted(line)]
        assert bool(noted) is enhanced, lines
        if enhanced:
            # One note in front of the action, never a sentence of its own.
            assert all(not line.rstrip().endswith("Invisibility,") for line in noted), lines
            assert noted[0].startswith(("Using his ", "Taking advantage of his ")), noted[0]
            return
    assert not enhanced


@pytest.mark.parametrize("tactic", [FLEE, STEAL])
def test_improved_invisibility_is_told_in_a_search(monkeypatch, tactic):
    monkeypatch.setattr(search_execution, "roll_monster_encounter_plan", lambda *a, **k: (MELEE,))
    told = 0
    for seed in range(1, 80):
        state = _illusionist(AdvancedAbility.ENHANCED_INVISIBILITY)
        state.features[7].guardian_monster = Monster.TITAN
        result, lines = _search(state, [INVISIBILITY, tactic, MELEE], seed=seed)
        if not any(e.spell is Spell.INVISIBILITY and e.succeeded for e in result.cast_events):
            assert not any(_noted(line) for line in lines), lines
            continue
        noted = [line for line in lines if _noted(line)]
        if noted:
            told += 1
            assert len(noted) == 1 or tactic is STEAL, lines
            assert all(not line.rstrip().endswith("Invisibility,") for line in noted), lines
    assert told


def test_the_detect_illusions_talent_is_told_before_the_disbelief():
    plain = describe_illusion_log([("end", "disbelieved")], "Gvidon", "Borak", random.Random(1))
    talent = describe_illusion_log([("end", "disbelieved", True)], "Gvidon", "Borak", random.Random(1))

    assert "Detect" not in plain[0] and "Talent" not in plain[0]
    assert talent[0].startswith(("Using ", "Calling upon "))
    assert "Illusionist Talent of " in talent[0]
    assert ", Borak disbelieved " in talent[0]


def test_the_duel_log_says_who_disbelieved_with_the_talent():
    def make():
        state = _illusionist()
        state.leaders[2].advanced_abilities.add(AdvancedAbility.DETECT_ILLUSIONS_TALENT)
        return state

    for seed in range(1, 80):
        state = make()
        result, lines = _duel(state, [_cast(Spell.MIRROR_IMAGE), MELEE], seed=seed)
        logs = [e.illusion_log for e in result.cast_events if e.illusion_log]
        if logs and ("end", "disbelieved", True) in logs[0]:
            assert "Illusionist Talent of " in " ".join(lines)
            return
    raise AssertionError("never disbelieved")


def test_the_notes_are_the_writers_own_in_first_person():
    assert _to_first_person(
        "Using his special Illusory power of Improved Invisibility, Gvidon could not get away.", "Gvidon"
    ).startswith("Using my special Illusory power of Improved Invisibility, I ")
    assert _to_first_person(
        "Calling upon her marvelous special Illusionist Talent of detecting illusions, Gvidon disbelieved the image.",
        "Gvidon",
    ).startswith("Calling upon my marvelous special Illusionist Talent of detecting illusions, I disbelieved")
    # Another character's note keeps their own possessive.
    assert "her special Illusory" in _to_first_person(
        "Using her special Illusory power of Improved Invisibility, Borak fled from Gvidon.", "Gvidon"
    )


@pytest.mark.parametrize("enhanced", [True, False])
def test_a_failed_flight_from_a_wandering_monster_is_told(enhanced):
    told = noted = 0
    for seed in range(1, 80):
        result, lines = _wandering(Monster.TITAN, [INVISIBILITY, FLEE, MELEE], seed, enhanced=enhanced)
        kinds = [marker[0] for marker in result.round_markers]
        if "flee_failed" in kinds:
            text = " ".join(lines)
            assert any(word in text for word in ("flee", "fled", "escape", "get away", "retreat", "run")), lines
            told += 1
            noted += any(_noted(line) for line in lines)
    assert told
    assert bool(noted) is enhanced
