"""A monster whose Charm comes off is the one that gets away: the report must not say the character fled."""

import random
from unittest.mock import patch

from ak_engine.models.enums import ActionCode, Spell
from ak_engine.models.monster import Monster
from ak_engine.models.plan import PlanPhase
from ak_engine.report.turn_report import describe_random_encounter
from ak_engine.turn.random_encounter_execution import resolve_random_encounter
from ak_engine.turn.search_decode import SearchTactic
from ak_engine.turn.search_execution import Maneuver
from test_random_encounter_execution import HOME, _base_state, _hero, _plan
from test_robbed_guardians import _search, _world

CHARM_PLAN = (SearchTactic(maneuver=Maneuver.CAST, sub_object=int(Spell.CHARM)), SearchTactic(maneuver=Maneuver.MELEE))


def _always_casts(module):
    return patch(f"ak_engine.turn.{module}.resolve_personal_combat_spell_cast", return_value=True)


def test_a_guardian_that_charms_the_character_is_the_one_that_gets_away():
    with patch("ak_engine.turn.search_execution.roll_monster_encounter_plan", return_value=CHARM_PLAN), _always_casts(
        "search_execution"
    ):
        _, text = _search(_world(monster=Monster.DRYAD), None, Maneuver.MELEE.value)

    assert "to get away" in text
    assert "fled" not in text


def test_a_wandering_monster_that_charms_the_character_is_the_one_that_gets_away():
    state = _base_state()
    hero = _hero()
    hero.name = "Ann"
    state.add_leader(hero)
    with patch("ak_engine.turn.random_encounter_execution.terrain_roll", return_value=True), patch(
        "ak_engine.turn.random_encounter_execution.select_random_monster", return_value=Monster.DRYAD
    ), patch("ak_engine.turn.random_encounter_execution.is_patrol_framing", return_value=False), patch(
        "ak_engine.turn.random_encounter_execution.roll_monster_encounter_plan", return_value=CHARM_PLAN
    ), patch("ak_engine.turn.random_encounter_execution.WANDERING_MAGIC_PLAN_CHANCE", 1.0), _always_casts(
        "challenge_execution"
    ):
        result = resolve_random_encounter(
            state, 1, HOME, _plan(PlanPhase("P0", ActionCode.LMOVE, 0)), check_escort=True, rng=random.Random(1)
        )

    text = " ".join(describe_random_encounter(result, state, "Ann", random.Random(1)))
    assert "to get away" in text
    assert "fled" not in text
