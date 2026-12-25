"""A monster's Charm: kept for when it is dying, and the report says that it is the monster that got away."""

import random
from unittest.mock import patch

import pytest

from ak_engine.models.enums import ActionCode, Spell
from ak_engine.models.monster import MONSTER_MAGIC_ABILITIES, Monster
from ak_engine.models.monster_encounter_plan import hold_charm_in_reserve, roll_monster_encounter_plan
from ak_engine.models.plan import PlanPhase
from ak_engine.report.turn_report import describe_random_encounter
from ak_engine.turn.encounter import Combatant, monster_is_dying
from ak_engine.turn.random_encounter_execution import resolve_random_encounter
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import Maneuver, execute_search
from test_random_encounter_execution import HOME, _base_state, _hero, _plan
from test_robbed_guardians import _search, _world

def _dying(module, dying=True):
    return patch(f"ak_engine.turn.{module}.monster_is_dying", return_value=dying)


CHARM_PLAN = (SearchTactic(maneuver=Maneuver.CAST, sub_object=int(Spell.CHARM)), SearchTactic(maneuver=Maneuver.MELEE))


def _always_casts(module):
    return patch(f"ak_engine.turn.{module}.resolve_personal_combat_spell_cast", return_value=True)


def test_a_guardian_that_charms_the_character_is_the_one_that_gets_away():
    with patch("ak_engine.turn.search_execution.roll_monster_encounter_plan", return_value=CHARM_PLAN), _always_casts(
        "search_execution"
    ), _dying("search_execution"):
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
    ), _dying("challenge_execution"):
        result = resolve_random_encounter(
            state, 1, HOME, _plan(PlanPhase("P0", ActionCode.LMOVE, 0)), check_escort=True, rng=random.Random(1)
        )

    text = " ".join(describe_random_encounter(result, state, "Ann", random.Random(1)))
    assert "to get away" in text
    assert "fled" not in text


def _wandering(seed=1):
    state = _base_state()
    hero = _hero()
    hero.name = "Ann"
    state.add_leader(hero)
    with patch("ak_engine.turn.random_encounter_execution.terrain_roll", return_value=True), patch(
        "ak_engine.turn.random_encounter_execution.select_random_monster", return_value=Monster.DRYAD
    ), patch("ak_engine.turn.random_encounter_execution.is_patrol_framing", return_value=False), patch(
        "ak_engine.turn.random_encounter_execution.roll_monster_encounter_plan", return_value=CHARM_PLAN
    ), patch("ak_engine.turn.random_encounter_execution.WANDERING_MAGIC_PLAN_CHANCE", 1.0):
        return resolve_random_encounter(
            state, 1, HOME, _plan(PlanPhase("P0", ActionCode.LMOVE, 0)), check_escort=True, rng=random.Random(seed)
        )


def test_a_monster_that_is_not_dying_does_not_charm():
    with patch("ak_engine.turn.search_execution.roll_monster_encounter_plan", return_value=CHARM_PLAN), _dying(
        "search_execution", False
    ):
        results, _ = _search(_world(monster=Monster.DRYAD), None, Maneuver.MELEE.value)
    with _dying("challenge_execution", False):
        wandering = _wandering()

    for events in (results[0].result.cast_events, wandering.cast_events):
        assert not any(event.spell is Spell.CHARM for event in events)


def test_a_monster_charms_as_soon_as_it_is_dying():
    """In real fights: the Charm comes only when one average blow of the hero would kill the monster."""

    seen = []

    def spy(own, opponent):
        dying = monster_is_dying(own, opponent)
        seen.append((own.hit_points, dying))
        return dying

    charms = 0
    request = SearchRequest(feature_id=7, unconfirmed_extra0=0, tactics=[SearchTactic(maneuver=Maneuver.MELEE)])
    for seed in range(300):
        with patch("ak_engine.turn.search_execution.roll_monster_encounter_plan", return_value=CHARM_PLAN), patch(
            "ak_engine.turn.search_execution.monster_is_dying", side_effect=spy
        ):
            result = execute_search(_world(monster=Monster.DRYAD), 1, request, rng=random.Random(seed))
        charms += any(event.spell is Spell.CHARM for event in result.cast_events)

    assert charms > 0
    assert all(hit_points <= 3 for hit_points, dying in seen if dying)  # a plain blow is 1-6: 3.5 on average


def test_one_average_blow_would_kill_a_dying_monster():
    hero = Combatant(name="h", hit_points=10, melee_skill=0, melee_damage_range=(1, 6))

    assert monster_is_dying(Combatant(name="m", hit_points=3, melee_skill=0, melee_damage_range=(1, 6)), hero)
    assert not monster_is_dying(Combatant(name="m", hit_points=4, melee_skill=0, melee_damage_range=(1, 6)), hero)


def test_the_charm_leaves_its_place_in_the_plan():
    plan, reserve = hold_charm_in_reserve(CHARM_PLAN)

    assert [t.maneuver for t in plan] == [Maneuver.MELEE, Maneuver.MELEE] and reserve == CHARM_PLAN[0]
    assert hold_charm_in_reserve((CHARM_PLAN[1],)) == ((CHARM_PLAN[1],), None)


@pytest.mark.parametrize("monster", sorted(MONSTER_MAGIC_ABILITIES, key=lambda m: m.value))
def test_against_an_undead_hero_no_monster_casts_what_cannot_touch_him(monster):
    for seed in range(200):
        plan = roll_monster_encounter_plan(
            monster, random.Random(seed), attacker_is_undead=True, variety_rng=random.Random(f"v{seed}")
        )

        spells = {Spell(t.sub_object) for t in plan if t.maneuver is Maneuver.CAST}
        assert not spells & {Spell.HAND_OF_DEATH, Spell.SPIRITWRACK}


def test_against_a_living_hero_the_necromancy_stays():
    plan = roll_monster_encounter_plan(Monster.LICH, random.Random(1))

    assert any(t.maneuver is Maneuver.CAST and t.sub_object == int(Spell.HAND_OF_DEATH) for t in plan)
