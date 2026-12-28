"""Fleets fighting in a land province (user request of 2026-12-28): they are told as "Marines", their passengers do not
sink on dry land, and a beaten attacker's ships go back to the open sea they came from ([7.4])."""

from __future__ import annotations

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.report.turn_report import (
    _narrative_army_name,
    render_battle_line_diagram,
    render_battle_reserve_sentences,
)
from ak_engine.turn.battle_orchestrator import _plan_retreat_destinations, fight_battle
from ak_engine.turn.combat import Quality
from ak_engine.turn.movement import MapBounds, neighbors
from ak_engine.turn.sea_transport import apply_battle_carrier_destruction

FIELD = HexCoord(5, 4)
BOUNDS = MapBounds(30, 15)
SEA = neighbors(FIELD, BOUNDS)[0]


def _state(*, field: Terrain = Terrain.PLAINS, sea_owner: int | None = None) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, HexCoord(0, 0)))
    state.add_kingdom(KingdomState(2, "Defendia", Race.HUMAN, Alignment.NEUTRAL, FIELD))
    state.add_province(ProvinceState(FIELD, field, Race.HUMAN, owner_kingdom_id=2))
    state.add_province(ProvinceState(SEA, Terrain.SEA, Race.HUMAN, owner_kingdom_id=sea_owner))
    return state


def _army(state: GameState, army_id: int, army_type: ArmyType, at: HexCoord, *, kingdom: int | None = 1,
          commander: int | None = None, aboard: int | None = None) -> ArmyState:
    army = ArmyState(army_id, kingdom, army_type, Quality.AVERAGE, at, commanded_by=commander)
    army.transported_by = aboard
    state.add_army(army)
    return army


def _battle(field: Terrain, attackers: int = 1, defenders: ArmyType = ArmyType.GARRISON):
    state = _state(field=field)
    for army_id in range(101, 101 + attackers):
        _army(state, army_id, ArmyType.FLEET, FIELD)
    _army(state, 201, defenders, FIELD, kingdom=2)
    return fight_battle(
        state, attacker_kingdom_id=1, province_coord=FIELD,
        attacker_army_ids=list(range(101, 101 + attackers)), rng=random.Random(1),
    )


def test_a_fleet_attacking_on_land_is_called_marines_but_stays_a_fleet():
    report = _battle(Terrain.PLAINS)
    unit = report.battle_result.columns[0].attacker_units[0]

    assert unit.army_type is ArmyType.FLEET
    assert _narrative_army_name("101st Fleet", unit) == "the 101st Marines"
    diagram = "\n".join(render_battle_line_diagram(report.battle_result, "Coastland", FIELD))
    assert "Marines" in diagram and "Fleet" not in diagram


def test_a_fleet_fighting_at_sea_is_still_a_fleet():
    unit = _battle(Terrain.SEA).battle_result.columns[0].attacker_units[0]

    assert _narrative_army_name("101st Fleet", unit) == "the 101st Fleet"


def test_a_fleet_defending_on_land_is_called_marines_too():
    unit = _battle(Terrain.PLAINS, defenders=ArmyType.FLEET).battle_result.columns[0].defender_units[0]

    assert _narrative_army_name("201st Fleet", unit) == "the 201st Marines"


def test_marines_in_reserve_are_called_marines():
    report = _battle(Terrain.PLAINS, attackers=12)
    sentences = " ".join(render_battle_reserve_sentences(report.battle_result, random.Random(1)))

    assert "Marines in reserve" in sentences and "Fleet" not in sentences


def _attack_plan(state: GameState, *armies: ArmyState) -> dict[int, HexCoord | None]:
    return _plan_retreat_destinations(list(armies), state, BOUNDS, FIELD, attacker_origin=SEA).destinations


def test_beaten_marines_go_back_to_the_open_sea_they_came_from():
    state = _state()
    fleet = _army(state, 1, ArmyType.FLEET, FIELD)

    assert _attack_plan(state, fleet) == {1: SEA}


def test_the_passengers_follow_their_ship_when_the_commander_is_dead():
    state = _state()
    cargo = _army(state, 1, ArmyType.BOWMEN, FIELD, aboard=2)
    fleet = _army(state, 2, ArmyType.FLEET, FIELD)

    assert _attack_plan(state, cargo, fleet) == {1: SEA, 2: SEA}


def test_a_sea_held_by_another_kingdom_is_no_refuge():
    state = _state(sea_owner=2)
    fleet = _army(state, 1, ArmyType.FLEET, FIELD)

    assert _attack_plan(state, fleet) == {1: None}


def test_carried_units_already_ashore_do_not_sink_with_a_fleet_lost_on_land():
    state = _state()
    _army(state, 2, ArmyType.BOWMEN, FIELD, aboard=1)

    assert apply_battle_carrier_destruction(state, destroyed_army_ids=[1], coord=FIELD) == []
    assert state.armies[2].transported_by is None


def test_carried_units_still_sink_with_a_fleet_lost_at_sea():
    state = _state()
    _army(state, 2, ArmyType.BOWMEN, SEA, aboard=1)

    assert apply_battle_carrier_destruction(state, destroyed_army_ids=[1], coord=SEA) == [2]


def test_passengers_already_fled_to_sea_sink_with_their_ship():
    state = _state()
    _army(state, 2, ArmyType.BOWMEN, SEA, aboard=1)

    assert apply_battle_carrier_destruction(state, pursuit_destroyed_army_ids=[1], coord=FIELD) == [2]
