"""The Illusory Terrain spell ([4.23.1]): where it reaches, that it lasts from turn to turn with a 15% chance of melting
each turn, and that the report tells it even when the illusion melted in the very turn it was cast."""

from __future__ import annotations

import random

import pytest
from test_cast_execution import CASTER_ID, LOCATION, _skills_with, _target, build_state
from test_turn_processor import BOARD_WIDTH, _BOUNDS
from _helpers import ScriptedRandom

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import ActionCode, Ability, Spell
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report, record_spell_world_events
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn import cast_execution
from ak_engine.turn.cast_execution import execute_cast, maybe_dissolve_illusory_terrain
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.movement import neighbors
from ak_engine.turn.turn_processor import TurnLeader, run_turn


def _cast(state, coord, terrain=Terrain.FOREST):
    request = CastRequest(Spell.ILLUS_TERRAIN, _target(coord), terrain=terrain)
    return execute_cast(state, kingdom_id=1, leader_id=CASTER_ID, request=request, rng=ScriptedRandom([0.01, 0.5, 0.5]))


def _state():
    state = build_state()
    state.leaders[CASTER_ID].skills = _skills_with(Ability.ILLUSION, 9)
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    return state


def test_it_can_be_cast_on_the_casters_own_province_and_on_an_adjacent_one_only():
    state = _state()
    near = neighbors(LOCATION, _BOUNDS)[0]
    ring = set(neighbors(LOCATION, _BOUNDS)) | {LOCATION}
    far = next(c for n in neighbors(LOCATION, _BOUNDS) for c in neighbors(n, _BOUNDS) if c not in ring)
    for coord in (near, far):
        state.add_province(ProvinceState(coord, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))

    assert _cast(state, LOCATION).applied is True
    assert _cast(state, near).applied is True
    assert _cast(state, far).applied is False
    assert state.provinces[far].illusory_terrain is None


def test_the_caster_chooses_the_terrain_and_must_name_one():
    state = _state()
    _cast(state, LOCATION, Terrain.SEA)
    assert state.provinces[LOCATION].illusory_terrain is Terrain.SEA
    request = CastRequest(Spell.ILLUS_TERRAIN, _target(LOCATION))
    refused = execute_cast(state, kingdom_id=1, leader_id=CASTER_ID, request=request, rng=ScriptedRandom([0.01, 0.5]))
    assert refused.applied is False


def test_the_illusion_has_a_15_percent_chance_per_turn_of_dissolving():
    state = _state()
    _cast(state, LOCATION)
    province = state.provinces[LOCATION]

    maybe_dissolve_illusory_terrain(province, ScriptedRandom([0.15]))  # exactly 15%: still there
    assert province.illusory_terrain is Terrain.FOREST
    maybe_dissolve_illusory_terrain(province, ScriptedRandom([0.149]))
    assert province.illusory_terrain is None


# -- a whole turn ---------------------------------------------------------------------------------------------------------


HOME = HexCoord(5, 5)
TARGET = neighbors(HOME, _BOUNDS)[0]


def _world() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Seaworth", Race.HUMAN, Alignment.GOOD, HOME, treasury=100))
    state.add_kingdom(KingdomState(2, "Landia", Race.HUMAN, Alignment.NEUTRAL, TARGET, treasury=100))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, tax=5, name="Ironvale"))
    raw = [0] * 30
    raw[Ability.ILLUSION.value * 2] = 9
    state.add_leader(LeaderState(10, 1, "Mage", HOME, skills=SkillTable(raw_values=raw)))
    return state


def _play(monkeypatch, *, dissolve: bool):
    monkeypatch.setattr(cast_execution, "ILLUSORY_TERRAIN_DISSOLVE_CHANCE", 1.0 if dissolve else 0.0)
    phase = PlanPhase(
        label="P0", action=ActionCode.CAST, obj=Spell.ILLUS_TERRAIN.value,
        extra=[encode_hex_number(TARGET, BOARD_WIDTH), Terrain.FOREST.value],
    )
    for seed in range(1, 100):
        state = _world()
        plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": phase})])
        results = run_turn(
            [TurnLeader(Leader(leader_id=10, name="Mage", plan=plan), 1)], state, board_width=BOARD_WIDTH,
            rng=random.Random(seed),
        )
        if any(getattr(r.result, "applied", False) for r in results):
            rng = random.Random(1)
            record_spell_world_events(state, results, rng, board_width=BOARD_WIDTH)
            letters = {
                kid: " ".join(" ".join(compose_letter_report(
                    results, state, kid, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH,
                    pascal_layout=True)).split())
                for kid in (1, 2)
            }
            return state, letters
    pytest.fail("the spell never succeeded")


def test_an_illusion_that_survives_the_turn_is_still_there_for_the_next_one(monkeypatch):
    state, letters = _play(monkeypatch, dissolve=False)
    assert state.provinces[TARGET].illusory_terrain is Terrain.FOREST
    assert "I cast a Illusory Terrain spell and the Plain terrain of Ironvale was magically made to appear as Forest." in letters[1]


def test_the_report_tells_the_illusion_even_when_it_melted_in_the_turn_it_was_cast(monkeypatch):
    state, letters = _play(monkeypatch, dissolve=True)

    assert state.provinces[TARGET].illusory_terrain is None  # melted at the end of the turn ...
    # ... but the neighbours' intelligence report and the owner's own report still carry the news
    assert "In spring, the Plain terrain of Ironvale was magically made to appear as Forest." in letters[1]
    assert "In spring, the Plain terrain of Ironvale was magically made to appear as Forest." in letters[2]


# -- what the neighbouring Kingdoms see on their map -----------------------------------------------------------------------


def _map_symbol(state: GameState, province: ProvinceState, kingdom_id: int) -> str:
    from ak_engine.report.ascii_map import render_cell

    return render_cell(state, province, viewing_kingdom_id=kingdom_id)[0][0]  # a cap row is filled with the terrain symbol


def _illusion_world() -> GameState:
    state = _world()
    state.add_kingdom(KingdomState(3, "Watchers", Race.HUMAN, Alignment.NEUTRAL, HexCoord(0, 0), treasury=10))
    state.provinces[TARGET].illusory_terrain = Terrain.FOREST
    state.provinces[TARGET].illusory_terrain_by_kingdom_id = 1
    return state


def test_a_neighbouring_kingdom_sees_the_illusory_terrain_on_its_map():
    state = _illusion_world()
    assert _map_symbol(state, state.provinces[TARGET], 3) == "+"  # Forest, the terrain the caster chose


def test_the_owner_the_caster_and_whoever_stands_inside_see_the_real_terrain():
    state = _illusion_world()
    province = state.provinces[TARGET]
    assert _map_symbol(state, province, 2) == "_"  # the owner
    assert _map_symbol(state, province, 1) == "_"  # the caster's own Kingdom
    state.add_leader(LeaderState(30, 3, "Scout", TARGET))  # a leader of the watchers walks in: "scoprirà l'inganno"
    assert _map_symbol(state, province, 3) == "_"


def test_a_kingdom_that_sees_through_illusions_sees_the_real_terrain():
    from ak_engine.models.discovery import Discovery

    state = _illusion_world()
    state.kingdoms[3].discoveries.add(Discovery.ULTRAVIOLET_LENSES)
    assert _map_symbol(state, state.provinces[TARGET], 3) == "_"


def test_once_the_illusion_has_dissolved_the_map_shows_the_real_terrain_again():
    state = _illusion_world()
    maybe_dissolve_illusory_terrain(state.provinces[TARGET], ScriptedRandom([0.0]))
    assert _map_symbol(state, state.provinces[TARGET], 3) == "_"
    assert state.provinces[TARGET].illusory_terrain_by_kingdom_id is None
