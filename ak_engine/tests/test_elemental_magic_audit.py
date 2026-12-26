"""Elemental Magic audit: Lava Pool against immune and wandering monsters, Fireball against a Troll's regeneration."""

import random
from unittest.mock import patch

import pytest

from ak_engine.models.enums import ActionCode, Spell
from ak_engine.models.map import Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.report.turn_report import describe_random_encounter_combat
from ak_engine.turn import encounter, search_execution
from ak_engine.turn.encounter import Combatant, _apply_end_of_round_regeneration
from ak_engine.turn.random_encounter_execution import resolve_random_encounter

from secret_spells import learn_secret_spells
from test_mute_actions import MELEE, _search
from test_white_magic_audit import _cast, _setup

_WANDERING = "ak_engine.turn.random_encounter_execution."
_REGENERATING = "Horror! The Troll is regenerating its wounds."


def _hero_state():
    state = _setup(ELEMENTAL=4, MELEE=3)
    learn_secret_spells(state)
    return state


def _guardian(monkeypatch, monster, tactics, seed):
    state = _hero_state()
    state.features[7].guardian_monster = monster
    monkeypatch.setattr(search_execution, "roll_monster_encounter_plan", lambda *a, **k: (MELEE,))
    return _search(state, tactics, seed=seed)


def _wandering(monster, tactics, seed):
    state = _hero_state()
    hero = state.leaders[1]
    hero.special_encounter_plan = tuple(tactics)
    phases = {"P0": PlanPhase("P0", ActionCode.LMOVE, 0)}
    plan = ActionPlan(leader_id=1, segments=[PlanSegment(plan_start=0, plan_end=0, sp=(), phases=phases)])
    with (
        patch(_WANDERING + "random_encounter_gate_open", return_value=True),
        patch(_WANDERING + "is_leader_eligible_for_random_encounter", return_value=True),
        patch(_WANDERING + "terrain_roll", return_value=True),
        patch(_WANDERING + "select_random_monster", return_value=monster),
        patch(_WANDERING + "is_patrol_framing", return_value=False),
        patch(_WANDERING + "roll_monster_encounter_plan", return_value=(MELEE,)),
    ):
        result = resolve_random_encounter(state, 1, hero.location, plan, check_escort=False, rng=random.Random(seed))
    lines = describe_random_encounter_combat(
        result, character_name="Gvidon", opponent_name=f"the {monster.name}", rng=random.Random(seed)
    )
    return result, lines


def _cast_succeeded(result, spell):
    return any(event.spell is spell and event.succeeded for event in result.cast_events)


@pytest.mark.parametrize("monster", [Monster.R_DRAGON, Monster.SPECTRE, Monster.GI_OCTOPUS])
@pytest.mark.parametrize("place", ["guardian", "wandering"])
def test_lava_pool_is_ineffective_against_an_immune_monster_and_the_report_says_so(monkeypatch, monster, place):
    casts = 0
    for seed in range(1, 40):
        tactics = [_cast(Spell.LAVA_POOL), MELEE]
        result, lines = (
            _guardian(monkeypatch, monster, tactics, seed) if place == "guardian" else _wandering(monster, tactics, seed)
        )
        if not _cast_succeeded(result, Spell.LAVA_POOL):
            continue
        casts += 1
        told = "\n".join(lines)
        assert "the spell seemed ineffective against" in told
        assert "evade it" not in told and "molten lava" not in told
    assert casts


def test_lava_pool_on_a_slow_wandering_monster_uses_the_monsters_own_speed(monkeypatch):
    monkeypatch.setattr("ak_engine.turn.challenge_execution.resolve_lava_pool_escape", lambda speed, rng: speeds.append(speed))
    speeds = []
    for seed in range(1, 10):
        _wandering(Monster.GI_AMOEBA, [_cast(Spell.LAVA_POOL), MELEE], seed)
    assert speeds and set(speeds) == {search_execution.MONSTER_COMBAT_STATS[Monster.GI_AMOEBA].speed}


@pytest.mark.parametrize("place", ["guardian", "wandering"])
def test_a_wounded_troll_is_told_to_regenerate_once_unless_a_fireball_burnt_it(monkeypatch, place):
    def play(tactics, seed):
        if place == "guardian":
            return _guardian(monkeypatch, Monster.TROLL, tactics, seed)
        return _wandering(Monster.TROLL, tactics, seed)

    told, burnt = 0, 0
    for seed in range(1, 60):
        _, lines = play([MELEE], seed)
        assert lines.count(_REGENERATING) <= 1
        told += lines.count(_REGENERATING)
        result, lines = play([_cast(Spell.FIREBALL), MELEE], seed)
        if _cast_succeeded(result, Spell.FIREBALL):
            burnt += 1
            assert _REGENERATING not in lines
    assert told and burnt


def test_a_troll_never_regenerates_above_the_hit_points_it_started_with():
    troll = Combatant(name="Troll", hit_points=20, regenerates_hp=1, regeneration_ceiling=20)
    hero = Combatant(name="Gvidon", hit_points=10, regenerates_hp=1, regenerates_hp_interval=2)  # Necro Mage
    _apply_end_of_round_regeneration(troll, hero, 2)
    assert troll.hit_points == 20  # unwounded: nothing to heal
    assert hero.hit_points == 10  # the Necro Mage's familiar stops at the starting Hit Points too
    troll.hit_points, hero.hit_points = 18, 7
    for round_number in range(3, 12):
        _apply_end_of_round_regeneration(troll, hero, round_number)
    assert (troll.hit_points, hero.hit_points) == (20, 10)


@pytest.mark.parametrize("place", ["guardian", "wandering"])
def test_a_troll_in_an_encounter_is_given_its_starting_hit_points_as_ceiling(monkeypatch, place):
    seen = []
    original = encounter._apply_end_of_round_regeneration

    def watch(a, b, round_number):
        original(a, b, round_number)
        seen.extend((c.hit_points, c.regeneration_ceiling) for c in (a, b) if c.name == "Troll")

    monkeypatch.setattr(encounter, "_apply_end_of_round_regeneration", watch)
    for seed in range(1, 30):
        if place == "guardian":
            _guardian(monkeypatch, Monster.TROLL, [MELEE], seed)
        else:
            _wandering(Monster.TROLL, [MELEE], seed)
    assert seen and not [pair for pair in seen if not 0 < pair[1] >= pair[0]]


def test_the_points_a_melee_begins_with_raise_the_ceiling_of_the_necro_mage_too():
    hero = Combatant(
        name="Gvidon", hit_points=10, regenerates_hp=1, regenerates_hp_interval=2, has_melee_hit_points_ability=True
    )
    foe = Combatant(name="Borak", hit_points=10)
    encounter.apply_temper_melee_setup(hero, foe, random.Random(1))
    assert hero.hit_points > 10 and hero.regeneration_ceiling == hero.hit_points
    assert foe.regeneration_ceiling == 0


def test_a_regenerating_necro_mage_is_never_told_to_be_a_troll():
    hero = Combatant(name="Gvidon", hit_points=10, regenerates_hp=1, regenerates_hp_interval=2)
    foe = Combatant(name="Borak", hit_points=10)
    hero.hit_points = 5
    assert encounter.take_regeneration_notes(hero, foe) == []
