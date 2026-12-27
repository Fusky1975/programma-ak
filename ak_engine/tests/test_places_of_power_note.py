"""The note the report tells when a Place of Power raises the chance of a cast (SANOTE.X2 34/40/46/52/58)."""

import random
import re

import pytest

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.enums import ActionCode, Spell
from ak_engine.models.feature import FeatureType
from ak_engine.models.monster import Monster
from ak_engine.report.turn_report import _to_first_person, describe_turn_results
from ak_engine.turn import search_execution
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.plan_dispatch import PhaseDispatchResult

from secret_spells import learn_secret_spells
from test_mute_actions import MELEE, _duel, _search
from test_white_magic_audit import _cast, _setup

NOTE = re.compile(r"His (powers|magic) (enhanced|magnified) by the (.+?), (an? .+?) Place of Power, \S")

SCHOOLS = [
    ("WHITE", AdvancedAbility.HOLY_PLACES, FeatureType.GREAT_HALL, "Great Hall", "a White Magic", Spell.SPIRITWRACK),
    ("NECROMANCY", AdvancedAbility.DARK_PLACES, FeatureType.CATACOMBS, "Catacombs", "a Necromantic", Spell.HAND_OF_DEATH),
    ("ELEMENTAL", AdvancedAbility.ELEMENTAL_PLACES, FeatureType.SACRED_ROCK, "Sacred Rock", "an Elemental", Spell.FIREBALL),
    ("PSYCHIC", AdvancedAbility.PSYCHIC_PLACES, FeatureType.TOWER, "Tower", "a Psychic", Spell.PSYCHIC_BLAST),
    ("ILLUSION", AdvancedAbility.ILLUSORY_PLACES, FeatureType.MAZE, "Maze", "an Illusory Magic", Spell.MIRROR_IMAGE),
]


def _fight(monkeypatch, school, ability, kind, spell, seed, *, has_ability=True):
    state = _setup(**{school: 3, "MELEE": 3})
    learn_secret_spells(state)
    if has_ability:
        state.leaders[1].advanced_abilities.add(ability)
    state.features[7].kind = kind
    state.features[7].guardian_monster = Monster.GIANT
    monkeypatch.setattr(search_execution, "roll_monster_encounter_plan", lambda *a, **k: (MELEE,))
    return _search(state, [_cast(spell), MELEE], seed=seed)


@pytest.mark.parametrize("school, ability, kind, name, article, spell", SCHOOLS, ids=[s[0] for s in SCHOOLS])
def test_a_search_cast_at_a_place_of_power_is_told_whether_it_succeeds_or_not(
    monkeypatch, school, ability, kind, name, article, spell
):
    outcomes = set()
    for seed in range(1, 60):
        result, lines = _fight(monkeypatch, school, ability, kind, spell, seed)
        rolled = [event for event in result.cast_events if event.place_of_power is not None]
        if not rolled:
            continue
        outcomes.add(rolled[0].succeeded)
        text = " ".join(lines)
        assert text.count("Place of Power") == 1, text
        match = NOTE.search(text)
        assert match and match.group(3) == name and match.group(4) == article, text
        if len(outcomes) == 2:
            break
    assert outcomes == {True, False}


@pytest.mark.parametrize("has_ability, kind", [(False, FeatureType.TOWER), (True, FeatureType.MAZE)])
def test_no_note_without_the_ability_or_at_another_kind_of_place(monkeypatch, has_ability, kind):
    for seed in range(1, 25):
        _, lines = _fight(
            monkeypatch, "PSYCHIC", AdvancedAbility.PSYCHIC_PLACES, kind, Spell.PSYCHIC_BLAST, seed,
            has_ability=has_ability,
        )
        assert "Place of Power" not in " ".join(lines)


def test_a_duel_is_fought_in_no_place_of_power():
    state = _setup(PSYCHIC=3, MELEE=3)
    state.leaders[1].advanced_abilities.add(AdvancedAbility.PSYCHIC_PLACES)

    _, lines = _duel(state, [_cast(Spell.PSYCHIC_BLAST), MELEE])

    assert "Place of Power" not in " ".join(lines)


def test_an_action_cast_at_a_place_of_power_is_told_before_the_cast():
    outcomes = set()
    for seed in range(1, 60):
        state = _setup(PSYCHIC=3, MELEE=3)
        state.leaders[1].advanced_abilities.add(AdvancedAbility.PSYCHIC_PLACES)
        state.features[7].kind = FeatureType.TOWER
        state.features[7].guardian_monster = None
        state.leaders[1].location = state.features[7].coord
        result = execute_cast(state, 1, 1, CastRequest(Spell.CLAIRVOYANCE, 2), rng=random.Random(seed))
        entry = PhaseDispatchResult(1, segment_index=0, phase_label="P0", action=ActionCode.CAST, result=result, error=None)
        lines = describe_turn_results([entry], state, random.Random(seed))
        assert result.place_of_power is not None
        match = NOTE.match(lines[0])
        assert match and match.group(3) == "Tower" and "Clairvoyance" in lines[0], lines
        outcomes.add(result.applied)
        if len(outcomes) == 2:
            break
    assert outcomes == {True, False}


def test_the_note_of_a_hand_of_death_leads_its_story(monkeypatch):
    endings = set()
    for seed in range(1, 80):
        result, lines = _fight(
            monkeypatch, "NECROMANCY", AdvancedAbility.DARK_PLACES, FeatureType.CATACOMBS, Spell.HAND_OF_DEATH, seed
        )
        event = next((event for event in result.cast_events if event.place_of_power is not None), None)
        if event is None or not event.succeeded:
            continue
        (told,) = [line for line in lines if "Place of Power" in line]
        assert NOTE.match(told) and ("hand" in told or "fist" in told), lines
        endings.add(bool(result.hand_of_death_aborts))
        if len(endings) == 2:
            break
    assert endings == {True, False}


def test_in_the_casters_own_letter_the_powers_are_his_own(monkeypatch):
    for seed in range(1, 30):
        result, lines = _fight(
            monkeypatch, "PSYCHIC", AdvancedAbility.PSYCHIC_PLACES, FeatureType.TOWER, Spell.PSYCHIC_BLAST, seed
        )
        for line in lines:
            if "Place of Power" not in line:
                continue
            told = _to_first_person(line, "Gvidon")
            assert told.startswith(("My powers ", "My magic ")) and "Gvidon" not in told, told
            assert not re.search(r"\b[Hh]is\b", told), told
            assert " I " in told or " I, " in told, told
