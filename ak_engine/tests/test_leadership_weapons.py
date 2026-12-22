"""Bow of the Elven Kings, Axe of the Dwarven Lords, Scimitar of Orc Mastery: the Bow's points on an arrow and
the weapon sentences."""

from __future__ import annotations

import random

from ak_engine.models.game_state import GameState, LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import render_weapon_wielded
from ak_engine.turn.discovery_effects import equipped_combat_weapon
from ak_engine.turn.encounter import bow_of_elven_kings_archery_hit_bonus, roll_fire_arrow_attack

from _helpers import ScriptedRandom


def test_the_bow_adds_25_points_before_any_protection():
    bonus = bow_of_elven_kings_archery_hit_bonus(True)

    # Archery 0: 30% + 25 = 55%; behind a 50% protection, 27.5%.
    assert roll_fire_arrow_attack(0, ScriptedRandom([0.54, 0.0]), hit_chance_bonus=bonus) > 0
    assert roll_fire_arrow_attack(0, ScriptedRandom([0.56]), hit_chance_bonus=bonus) == 0
    assert roll_fire_arrow_attack(0, ScriptedRandom([0.28]), hit_chance_bonus=bonus, hit_chance_multiplier=0.5) == 0


def test_every_leadership_weapon_is_drawn_and_named():
    for treasure, name in (
        (Treasure.LEADERSHIP_ELVEN, "Bow of the Elven Kings"),
        (Treasure.LEADERSHIP_DWARVEN, "Axe of the Dwarven Lords"),
        (Treasure.LEADERSHIP_ORCISH, "Scimitar of Orc Mastery"),
    ):
        state = GameState()
        state.add_leader(LeaderState(1, 1, "Gvidon", HexCoord(1, 1)))
        state.add_item(treasure, owner_leader_id=1)

        weapon = equipped_combat_weapon(state, 1)

        assert weapon is treasure
        assert name in render_weapon_wielded("Gvidon", weapon, random.Random(1))
