"""The unit types the rulebook's table does not list (Vampires, Marauders, ...) still fight and move: the original's
own strength and speed (CTBOTH.PAS ``atstren``/``atspeed``)."""

import random

import pytest

from ak_engine.models.army_type import ARMY_TABLE, ArmyType, army_speed
from ak_engine.turn.battle_orchestrator import fight_battle
from ak_engine.turn.turn_processor import _replenish_turn_scoped_state
from test_battle_orchestrator import FIELD, build_state

EXTRA_TYPES = {
    ArmyType.VAMPIRES: 4,
    ArmyType.MARAUDERS: 3,
    ArmyType.SHAMANS: 3,
    ArmyType.CROSSBOW: 3,
    ArmyType.JAVELINS: 3,
    ArmyType.ARTILLERY: 3,
    ArmyType.SPIDERS: 3,
    ArmyType.D_TURTLE: 3,
}


@pytest.mark.parametrize("army_type", list(ArmyType))
def test_every_army_type_can_fight_a_battle(army_type):
    state = build_state()
    state.armies[101].army_type = army_type

    report = fight_battle(state, attacker_kingdom_id=1, province_coord=FIELD, attacker_army_ids=[101], rng=random.Random(1))

    assert report.province_coord == FIELD


@pytest.mark.parametrize("army_type, speed", EXTRA_TYPES.items())
def test_an_unlisted_army_type_gets_its_movement_back_each_turn(army_type, speed):
    assert army_type not in ARMY_TABLE  # still not recruitable
    state = build_state()
    state.armies[101].army_type = army_type
    state.armies[101].movement_points = 0

    _replenish_turn_scoped_state(state)

    assert army_speed(army_type) == speed
    assert state.armies[101].movement_points == speed
