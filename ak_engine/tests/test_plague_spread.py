"""Tests for turn/plague_spread.py -- see its module docstring for the
rulebook [4.25.3] spread rule this implements (Phase 233).
"""

from __future__ import annotations

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.models.treasure import ANTI_MAGIC_AMULET_BY_ABILITY
from ak_engine.turn.combat import Quality
from ak_engine.turn.movement import NORMAL_MAP_BOUNDS, MapBounds, neighbors
from ak_engine.turn.plague_spread import resolve_plague_spread

from _helpers import ScriptedRandom

BOUNDS = MapBounds(*NORMAL_MAP_BOUNDS)
HOME = HexCoord(5, 5)
N1 = neighbors(HOME, BOUNDS)[0]
C = next(coord for coord in neighbors(N1, BOUNDS) if coord != HOME)


def make_state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, HOME))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, plague_active=True))
    state.add_province(ProvinceState(N1, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    return state


def test_resolve_plague_spread_infects_an_adjacent_province_on_a_hit():
    state = make_state()
    rng = ScriptedRandom([0.01])  # hits the 15% spread chance; N1 has no armies to expose

    newly_infected = resolve_plague_spread(state, rng, BOUNDS)

    assert newly_infected == [N1]
    assert state.provinces[N1].plague_active is True


def test_resolve_plague_spread_skips_on_a_miss():
    state = make_state()
    rng = ScriptedRandom([0.99])  # misses the 15% spread chance

    newly_infected = resolve_plague_spread(state, rng, BOUNDS)

    assert newly_infected == []
    assert state.provinces[N1].plague_active is False


def test_resolve_plague_spread_does_not_reinfect_an_already_active_province():
    state = make_state()
    state.provinces[N1].plague_active = True
    rng = ScriptedRandom([])  # already-active neighbor is skipped before any roll

    newly_infected = resolve_plague_spread(state, rng, BOUNDS)

    assert newly_infected == []


def test_resolve_plague_spread_does_not_cascade_within_the_same_call():
    state = make_state()
    state.add_province(ProvinceState(C, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    rng = ScriptedRandom([0.01, 0.01])  # HOME->N1 hits; N1's own neighbors (incl. C) would hit too, if visited

    newly_infected = resolve_plague_spread(state, rng, BOUNDS)

    assert newly_infected == [N1]
    assert state.provinces[C].plague_active is False


def test_resolve_plague_spread_applies_exposure_to_newly_infected_armies():
    state = make_state()
    state.add_army(ArmyState(1, 1, ArmyType.LEGION, Quality.AVERAGE, N1))
    rng = ScriptedRandom([0.01, 0.01])  # [0] spread hits, [1] destroy-chance roll (base 10%) hits

    resolve_plague_spread(state, rng, BOUNDS)

    assert 1 not in state.armies


def test_resolve_plague_spread_returns_empty_list_with_no_active_provinces():
    state = make_state()
    state.provinces[HOME].plague_active = False
    rng = ScriptedRandom([])

    newly_infected = resolve_plague_spread(state, rng, BOUNDS)

    assert newly_infected == []


def test_a_spread_hits_with_the_level_of_the_cast_not_the_bare_10_percent():
    # AK.OVR 0xCEB0: the plague keeps its level (Plague_Val) and passes it on. Level 3 -> 10% + 30% = 40%.
    state = make_state()
    state.provinces[HOME].plague_level = 3
    state.add_army(ArmyState(1, 1, ArmyType.LEGION, Quality.AVERAGE, N1))
    rng = ScriptedRandom([0.01, 0.35])  # spread hits; 0.35 is under 40% but over the old flat 10%

    resolve_plague_spread(state, rng, BOUNDS)

    assert 1 not in state.armies
    assert state.provinces[N1].plague_level == 3  # and the new province hands the same level on


def test_a_province_without_a_recorded_level_keeps_the_base_10_percent():
    state = make_state()  # plague_active set by hand: plague_level 0
    state.add_army(ArmyState(1, 1, ArmyType.LEGION, Quality.AVERAGE, N1))
    rng = ScriptedRandom([0.01, 0.35])

    resolve_plague_spread(state, rng, BOUNDS)

    assert 1 in state.armies


def test_a_province_spreads_only_once():
    # Plague_Val 12 ("spent") after its one round of attempts: the next phase it tries nothing more.
    state = make_state()
    first = resolve_plague_spread(state, ScriptedRandom([0.99] * 12), BOUNDS)
    assert first == [] and state.provinces[HOME].plague_spent is True

    second = resolve_plague_spread(state, ScriptedRandom([0.01] * 12), BOUNDS)  # every roll would hit, if any were made

    assert second == []
    assert state.provinces[N1].plague_active is False


def test_the_end_of_the_turn_clears_the_plague_level_and_the_spent_mark():
    from ak_engine.turn.turn_processor import run_turn

    state = make_state()
    state.provinces[HOME].plague_level = 4
    state.provinces[HOME].plague_spent = True

    import random

    run_turn([], state, board_width=NORMAL_MAP_BOUNDS[0], rng=random.Random(1))

    province = state.provinces[HOME]
    assert (province.plague_active, province.plague_level, province.plague_spent) == (False, 0, False)


def test_a_cast_records_the_level_on_the_province():
    from test_cast_execution import CASTER_ID, LOCATION, _skills_with, _target, build_state as build_cast_state
    from ak_engine.models.enums import Ability, Spell
    from ak_engine.turn.cast_decode import CastRequest
    from ak_engine.turn.cast_execution import execute_cast

    state = build_cast_state()
    state.leaders[CASTER_ID].skills = _skills_with(Ability.NECROMANCY, 3)
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN))

    execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.PLAGUE, _target(LOCATION)),
        rng=ScriptedRandom([0.01, 0.99, 0.5, 0.5]),
    )

    assert state.provinces[LOCATION].plague_active is True and state.provinces[LOCATION].plague_level == 3


def test_resolve_plague_spread_rolls_once_for_every_adjacent_province():
    """[4.25.3] and AK.OVR 0xCFE1: the 15% is a roll of its own for each neighbour, not one roll for one direction."""

    state = make_state()
    around = neighbors(HOME, BOUNDS)
    for coord in around[1:]:
        state.add_province(ProvinceState(coord, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))

    newly_infected = resolve_plague_spread(state, ScriptedRandom([0.01] * len(around)), BOUNDS)

    assert sorted(newly_infected, key=lambda c: (c.x, c.y)) == sorted(around, key=lambda c: (c.x, c.y))


def test_the_plague_does_not_spread_into_a_kingdom_with_penicillin():
    state = make_state()
    state.kingdoms[1].discoveries = [Discovery.PENICILLIN]

    assert resolve_plague_spread(state, ScriptedRandom([0.0]), BOUNDS) == []
    assert state.provinces[N1].plague_active is False


@pytest.mark.parametrize(("roll", "spreads"), [(0.10, False), (0.07, True)])
def test_an_anti_necromancy_amulet_halves_the_spread_into_its_owners_provinces(roll, spreads):
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME))
    state.add_item(ANTI_MAGIC_AMULET_BY_ABILITY[Ability.NECROMANCY], 1)

    assert resolve_plague_spread(state, ScriptedRandom([roll]), BOUNDS) == ([N1] if spreads else [])


def test_the_same_plague_never_returns_but_another_one_can():
    state = make_state()
    state.start_plague(state.provinces[HOME])
    state.provinces[N1].plagues_suffered = (state.provinces[HOME].plague_id,)

    assert resolve_plague_spread(state, ScriptedRandom([]), BOUNDS) == []  # not even a roll

    state.start_plague(state.provinces[HOME])
    state.provinces[HOME].plague_spent = False
    assert resolve_plague_spread(state, ScriptedRandom([0.01]), BOUNDS) == [N1]
    assert state.provinces[N1].plagues_suffered == (1, 2)


@pytest.mark.parametrize("sea_at", ["source", "neighbour"])
def test_the_plague_does_not_travel_by_sea(sea_at):
    state = make_state()
    state.provinces[HOME if sea_at == "source" else N1].terrain = Terrain.SEA

    assert resolve_plague_spread(state, ScriptedRandom([]), BOUNDS) == []
    assert state.provinces[HOME].plague_spent is True and state.provinces[N1].plague_active is False


def test_a_flooded_province_stops_the_plague_like_the_sea():
    state = make_state()
    state.provinces[N1].terrain_override = Terrain.SEA

    assert resolve_plague_spread(state, ScriptedRandom([]), BOUNDS) == []


@pytest.mark.parametrize("turns_later, roll, spreads", [(0, 0.12, True), (1, 0.12, False), (1, 0.09, True), (3, 0.12, False)])
def test_after_the_turn_of_the_cast_the_chance_drops_to_10_percent(turns_later, roll, spreads):
    state = make_state()
    state.start_plague(state.provinces[HOME])
    state.turn_number += turns_later

    assert resolve_plague_spread(state, ScriptedRandom([roll]), BOUNDS) == ([N1] if spreads else [])


def test_the_plague_reaching_a_province_in_the_last_phase_goes_on_in_the_next_turn():
    import random

    from ak_engine.turn.turn_processor import run_turn

    class AlwaysSpreads(random.Random):
        def random(self):
            return 0.0

    # A line of provinces longer than one turn (each next to the one before only): the wave moves one step at the start of each phase.
    chain = [HOME]
    while len(chain) < 8:
        chain.append(next(
            c for c in neighbors(chain[-1], BOUNDS)
            if c not in chain and all(c not in neighbors(other, BOUNDS) for other in chain[:-1])
        ))
    state = make_state()
    state.provinces = {c: ProvinceState(c, Terrain.PLAINS, Race.HUMAN) for c in chain}
    state.start_plague(state.provinces[HOME])
    before = state.turn_number

    first = run_turn([], state, board_width=NORMAL_MAP_BOUNDS[0], rng=AlwaysSpreads())

    assert [r.result for r in first if r.phase_label == "plague-spread"] == chain[1:6]
    assert state.turn_number == before + 1
    assert [c for c in chain if state.provinces[c].plague_active] == [chain[5]]  # not spent yet

    second = run_turn([], state, board_width=NORMAL_MAP_BOUNDS[0], rng=AlwaysSpreads())

    assert [r.result for r in second if r.phase_label == "plague-spread"] == chain[6:]
    assert not any(state.provinces[c].plague_active for c in chain)
