"""The whole Flood Province spell ([4.24.1]): range, eligible terrain, the movement it blocks, Part Sea undoing it, the end
of the turn, and what the report says for each outcome."""

from __future__ import annotations

import random
import re

import pytest
from test_cast_execution import CASTER_ID, LOCATION, _skills_with, _target, build_state
from test_turn_processor import BOARD_WIDTH, _BOUNDS, _cast_phase, _lmove_phase
from _helpers import ScriptedRandom

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import ActionCode, Ability, Spell
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report, record_spell_world_events
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import CastExecutionResult, execute_cast
from ak_engine.turn.combat import Quality
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.movement import NORMAL_MAP_BOUNDS, neighbors
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.turn.turn_processor import TurnLeader, run_turn

HOME = HexCoord(5, 5)
NEIGHBOURS = neighbors(HOME, _BOUNDS)
TARGET = NEIGHBOURS[0]
TWO_AWAY = next(c for c in neighbors(TARGET, _BOUNDS) if c != HOME and c not in NEIGHBOURS)


def _cast_state(terrain: Terrain = Terrain.PLAINS) -> GameState:
    state = build_state()
    state.leaders[CASTER_ID].skills = _skills_with(Ability.ELEMENTAL, 9)
    state.add_province(ProvinceState(LOCATION, terrain, Race.HUMAN))
    return state


# -- range and terrain ----------------------------------------------------------------------------------------------


def test_flood_can_be_cast_on_the_casters_own_province():
    state = _cast_state()
    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.FLOOD, _target(LOCATION)),
        rng=ScriptedRandom([0.01, 0.5, 0.5]),
    )
    assert result.applied is True
    assert state.provinces[LOCATION].effective_terrain() is Terrain.SEA


def test_flood_can_be_cast_on_an_adjacent_province():
    state = _cast_state()
    adjacent = neighbors(LOCATION, MapBounds_for_tests())[0]
    state.add_province(ProvinceState(adjacent, Terrain.FOREST, Race.HUMAN))
    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.FLOOD, _target(adjacent)),
        rng=ScriptedRandom([0.01, 0.5, 0.5]),
    )
    assert result.applied is True
    assert state.provinces[adjacent].effective_terrain() is Terrain.SEA


def test_flood_cannot_reach_a_province_two_steps_away():
    state = _cast_state()
    ring = set(neighbors(LOCATION, MapBounds_for_tests())) | {LOCATION}
    far = next(c for n in neighbors(LOCATION, MapBounds_for_tests()) for c in neighbors(n, MapBounds_for_tests()) if c not in ring)
    state.add_province(ProvinceState(far, Terrain.PLAINS, Race.HUMAN))
    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.FLOOD, _target(far)),
        rng=ScriptedRandom([0.01, 0.5, 0.5]),
    )
    assert result.applied is False
    assert state.provinces[far].effective_terrain() is Terrain.PLAINS


@pytest.mark.parametrize("terrain", [Terrain.PLAINS, Terrain.DESERT, Terrain.JUNGLE, Terrain.FOREST])
def test_flood_works_on_every_non_mountain_land_terrain(terrain):
    state = _cast_state(terrain)
    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.FLOOD, _target(LOCATION)),
        rng=ScriptedRandom([0.01, 0.5, 0.5]),
    )
    assert result.applied is True


def test_flood_refuses_a_mountain():
    state = _cast_state(Terrain.MTNS)
    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.FLOOD, _target(LOCATION)),
        rng=ScriptedRandom([0.01, 0.5, 0.5]),
    )
    assert result.applied is False
    assert state.provinces[LOCATION].terrain_override is None


def MapBounds_for_tests():
    return _BOUNDS


# -- a whole turn ------------------------------------------------------------------------------------------------------


def _world(owner: int | None = None) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Seaworth", Race.HUMAN, Alignment.GOOD, HOME, treasury=100))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=owner, tax=5, name="Ironvale"))
    both = [0] * 30
    both[Ability.ELEMENTAL.value * 2] = 9
    both[Ability.WHITE.value * 2] = 9
    state.add_leader(LeaderState(10, 1, "Mage", HOME, skills=SkillTable(raw_values=both)))
    state.add_leader(LeaderState(11, 1, "Captain", HOME))
    state.add_army(ArmyState(1, 1, ArmyType.LEGION, Quality.AVERAGE, HOME, commanded_by=11, movement_points=3))
    return state


def _leader(leader_id: int, name: str, phases: dict) -> TurnLeader:
    plan = ActionPlan(leader_id=leader_id, segments=[PlanSegment(0, 0, (), phases)])
    return TurnLeader(Leader(leader_id=leader_id, name=name, plan=plan), 1)


def _play(make_state, casts, moves, *, applied_casts: int):
    """First seed where every cast of the mage works (the dice are the engine's own), so the test is deterministic."""

    for seed in range(1, 120):
        state = make_state()
        cast_phases = {label: _cast_phase(label, spell, encode_hex_number(TARGET, BOARD_WIDTH)) for label, spell in casts}
        leaders = [_leader(10, "Mage", cast_phases)]
        for leader_id, label, target in moves:
            leaders.append(_leader(leader_id, "Captain", {label: _lmove_phase(label, target)}))
        results = run_turn(leaders, state, board_width=BOARD_WIDTH, rng=random.Random(seed))
        done = [r for r in results if r.leader_id == 10 and getattr(r.result, "applied", False)]
        if len(done) == applied_casts:
            letter = compose_letter_report(
                results, state, 1, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH,
                pascal_layout=True,
            )
            return state, " ".join(" ".join(letter).split())
    pytest.fail("the casts never all succeeded")


def test_a_flooded_province_stops_the_land_army_walking_in_and_the_report_says_why():
    state, letter = _play(_world, [("P0", Spell.FLOOD)], [(11, "P1", TARGET)], applied_casts=1)

    assert "I cast a Flood spell and Ironvale was magically flooded." in letter
    assert "I tried to move from (5, 5) to Ironvale, but provincial flooding and insufficient transport thwarted the move." in letter
    assert state.armies[1].location == HOME
    assert state.provinces[TARGET].owner_kingdom_id is None  # never taken


def test_land_units_inside_a_flooded_province_are_stuck_but_air_units_still_come_and_go():
    def make() -> GameState:
        state = _world(owner=1)
        state.leaders[11].location = TARGET
        state.armies[1].location = TARGET
        state.add_leader(LeaderState(12, 1, "Flyer", HOME))
        state.add_army(ArmyState(2, 1, ArmyType.DRAGON_WING, Quality.AVERAGE, HOME, commanded_by=12, movement_points=3))
        return state

    for seed in range(1, 120):
        state = make()
        results = run_turn(
            [
                _leader(10, "Mage", {"P0": _cast_phase("P0", Spell.FLOOD, encode_hex_number(TARGET, BOARD_WIDTH))}),
                _leader(11, "Captain", {"P1": _lmove_phase("P1", HOME)}),
                _leader(12, "Flyer", {"P1": _lmove_phase("P1", TARGET)}),
            ],
            state, board_width=BOARD_WIDTH, rng=random.Random(seed),
        )
        if any(r.leader_id == 10 and getattr(r.result, "applied", False) for r in results):
            break
    assert state.armies[1].location == TARGET  # "restano bloccate per il resto del turno"
    assert state.armies[2].location == TARGET  # "i movimenti ... per aria sono indenni"


def test_the_flood_ends_with_the_turn():
    state, _letter = _play(_world, [("P0", Spell.FLOOD)], [], applied_casts=1)

    assert state.provinces[TARGET].terrain_override is None
    assert state.provinces[TARGET].effective_terrain() is Terrain.PLAINS


def test_part_sea_cast_after_a_flood_gives_the_land_back_and_the_army_walks_in():
    state, letter = _play(
        _world, [("P0", Spell.FLOOD), ("P1", Spell.PART_SEA)], [(11, "P2", TARGET)], applied_casts=2
    )

    assert "Ironvale was magically flooded." in letter
    assert "the waters of Ironvale were magically parted" in letter
    assert state.armies[1].location == TARGET  # the Flood no longer stands in the way
    assert state.provinces[TARGET].owner_kingdom_id == 1


def test_a_bungled_or_illegal_flood_is_told_apart_in_the_report():
    # illegal target (a mountain): ILLEG.X2's refusal; the dice failing: SFAIL.X's "bungled" -- two different lines
    def mountain() -> GameState:
        state = _world()
        state.provinces[TARGET].terrain = Terrain.MTNS
        return state

    state, letter = _play(mountain, [("P0", Spell.FLOOD)], [], applied_casts=0)

    assert re.search(
        r"I could not cast Flood on Ironvale because Mountains? terrain is illegal for the Flood spell\.", letter
    ), letter[:3000]
    assert "ineffectual attempt" not in letter
    assert state.provinces[TARGET].terrain_override is None


def test_a_province_spell_cast_from_too_far_or_on_dry_land_is_refused_in_the_originals_own_words():
    # ILLEG.X2 records 34 and 35: "needed to be in or next to the target province", "it is a non-flooded land hex"
    def far_away() -> GameState:
        state = _world()
        far = HexCoord(1, 1)
        state.add_province(ProvinceState(far, Terrain.PLAINS, Race.HUMAN))
        state.leaders[10].location = far
        return state

    _state, too_far = _play(far_away, [("P0", Spell.FLOOD)], [], applied_casts=0)
    assert "I could not cast Flood on Ironvale because I needed to be in or next to the target province." in too_far

    _state, dry_land = _play(_world, [("P0", Spell.PART_SEA)], [], applied_casts=0)
    assert "I could not cast Part Sea on Ironvale because it is a non-flooded land hex." in dry_land
    assert "ineffectual attempt" not in too_far + dry_land


# -- Flood Dams -----------------------------------------------------------------------------------------------------------


def test_flood_dams_slows_the_land_armies_and_each_owner_is_told():
    state = _cast_state()
    state.provinces[LOCATION].owner_kingdom_id = 2
    state.kingdoms[2].discoveries.add(Discovery.FLOOD_DAMS)
    state.add_army(ArmyState(7, 2, ArmyType.LEGION, Quality.AVERAGE, LOCATION, movement_points=3))
    state.add_army(ArmyState(8, 2, ArmyType.BOWMEN, Quality.AVERAGE, LOCATION, movement_points=3))
    request = CastRequest(Spell.FLOOD, _target(LOCATION))
    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=request, rng=ScriptedRandom([0.01, 0.5, 0.5])
    )
    assert [a.army_id for a in result.flood_slowed] == [7, 8]
    assert state.armies[7].movement_points == 2

    results = [
        PhaseDispatchResult(leader_id=CASTER_ID, segment_index=0, phase_label="P0", action=ActionCode.CAST, result=result, error=None)
    ]
    record_spell_world_events(state, results, random.Random(1), board_width=NORMAL_MAP_BOUNDS[0])

    notice = " ".join(state.tornado_victim_notices_by_kingdom[2])
    assert "The Flood slowed 7th Legion and 8th Bowmen in" in notice
    assert "causing them to lose one movement point." in notice
    assert 1 not in state.tornado_victim_notices_by_kingdom
