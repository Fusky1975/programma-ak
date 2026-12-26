"""The whole Scar Terrain spell (secret spell of the "Scar Terrain" Advanced Ability, Necromancy): -2 gold of tax base each time,
permanent and cumulative, the province that reaches 0 can no longer support its people (a new race by immigration, or none at all
at sea), and the report tells the caster, the neighbours and the owner."""

from __future__ import annotations

import random
import re

import pytest
from test_cast_execution import CASTER_ID, LOCATION, _target, build_state
from test_illusory_fog_spell import FOGGED, HOME, _world
from test_turn_processor import BOARD_WIDTH, _BOUNDS, _cast_phase
from _helpers import ScriptedRandom

from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report, record_spell_world_events
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.tax_base import province_tax_yield
from ak_engine.turn.turn_processor import TurnLeader, run_turn
from secret_spells import learn_secret_spells


def _scar(state, coord=LOCATION):
    return execute_cast(
        state, 1, CASTER_ID, CastRequest(Spell.SCAR_TERRAIN, _target(coord)), rng=ScriptedRandom([0.01, 0.5] + [0.5] * 12)
    )


def _province(tax: int | None, terrain: Terrain = Terrain.PLAINS) -> "tuple":
    state = build_state()
    state.add_province(ProvinceState(LOCATION, terrain, Race.HUMAN, tax=tax))
    return state, state.provinces[LOCATION]


# -- the tax base --------------------------------------------------------------------------------------------------------------


def test_each_cast_takes_two_gold_off_the_tax_base_for_good():
    state, province = _province(tax=7)
    for expected in (5, 3, 1):
        assert _scar(state).applied is True
        assert province_tax_yield(province) == expected


def test_the_tax_base_never_goes_below_zero():
    state, province = _province(tax=3)
    _scar(state)
    _scar(state)
    _scar(state)
    assert province_tax_yield(province) == 0


def test_a_blessed_scarred_province_pays_sixty_percent_more_of_what_is_left():
    state, province = _province(tax=10)
    _scar(state)  # 8
    province.tax_modifier_percent = 60
    assert province_tax_yield(province) == 12  # 8 + 60%, rounded down


def test_the_spell_reaches_the_casters_province_and_an_adjacent_one_only():
    state, _province_here = _province(tax=7)
    near = HexCoord(LOCATION.x + 1, LOCATION.y)
    state.add_province(ProvinceState(near, Terrain.PLAINS, Race.HUMAN, tax=7))
    far = HexCoord(9, 9)
    state.add_province(ProvinceState(far, Terrain.PLAINS, Race.HUMAN, tax=7))
    assert _scar(state, LOCATION).applied is True
    assert _scar(state, far).applied is False and state.provinces[far].scar_terrain_gold_reduction == 0


# -- when the tax base reaches 0 ----------------------------------------------------------------------------------------------


def test_a_land_province_that_reaches_zero_gets_a_new_race_from_a_neighbouring_one():
    state, province = _province(tax=2)
    for coord in ((LOCATION.x + dx, LOCATION.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0)):
        state.add_province(ProvinceState(HexCoord(*coord), Terrain.PLAINS, Race.ORCISH, tax=3))

    result = _scar(state)

    assert result.scar_terrain_collapsed is True
    assert province.race in {Race.ORCISH, Race.DRAGONS, Race.TROLLISH}


def test_a_sea_province_that_reaches_zero_just_loses_its_race_and_army_types():
    state, province = _province(tax=2, terrain=Terrain.SEA)
    province.race = Race.MERMISH

    assert _scar(state).scar_terrain_collapsed is True
    assert province.race is Race.NO_RACE and province.recruit_type_1 is None and province.recruit_type_2 is None


def test_a_province_whose_tax_base_is_unknown_never_collapses():
    state, province = _province(tax=None)
    assert _scar(state).scar_terrain_collapsed is False
    assert province.race is Race.HUMAN


def test_a_second_cast_on_an_exhausted_province_rolls_the_new_people_again():
    # SCAR.md: there is no "already collapsed" guard; the race is re-rolled each time the base is 0 after the cast.
    state, province = _province(tax=2)
    _scar(state)
    first = (province.race, province.recruit_type_1, province.recruit_type_2)
    province.race = Race.HUMAN  # something settled there in the meantime
    assert _scar(state).scar_terrain_collapsed is True
    assert province.race is not Race.HUMAN


# -- the report --------------------------------------------------------------------------------------------------------------


def _play(owner: int = 2, tax: int = 1):
    for seed in range(1, 100):
        state = _world(owner)
        raw = [0] * 30
        raw[Ability.NECROMANCY.value * 2] = 9
        state.leaders[10].skills = SkillTable(raw_values=raw)
        state.provinces[FOGGED].tax = tax
        phase = _cast_phase("P0", Spell.SCAR_TERRAIN, encode_hex_number(FOGGED, BOARD_WIDTH))
        plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": phase})])
        learn_secret_spells(state)
        results = run_turn(
            [TurnLeader(Leader(leader_id=10, name="Illusionist", plan=plan), 1)], state, board_width=BOARD_WIDTH,
            rng=random.Random(seed),
        )
        if any(getattr(r.result, "applied", False) for r in results):
            record_spell_world_events(state, results, random.Random(1), board_width=BOARD_WIDTH)
            letters = {
                kid: " ".join(" ".join(compose_letter_report(
                    results, state, kid, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH,
                    pascal_layout=True)).split())
                for kid in (1, 2)
            }
            return state, letters
    pytest.fail("the Scar Terrain never succeeded")


def test_the_caster_the_neighbours_and_the_owner_are_all_told():
    _state_after, letters = _play(owner=2)

    assert "I cast a Scar Terrain spell and Ironvale was scarred and mangled." in letters[1]
    assert re.search(r"In spring, Ironvale was scarred (and blighted )?by", letters[1])  # the general intelligence report
    assert "Ironvale was magically changed into a wasteland" in letters[1]
    # the owner, whom the general intelligence report never tells about his own province
    assert "Ironvale was scarred" in letters[2]
    assert "Ironvale was magically changed into a wasteland" in letters[2]
    assert "A wandering tribe of" in letters[2]


def test_a_scar_that_does_not_exhaust_the_province_tells_only_the_scarring():
    _state_after, letters = _play(owner=2, tax=9)
    assert "Ironvale was scarred" in letters[2]
    assert "wasteland" not in letters[2] and "A wandering tribe" not in letters[2]


def test_on_his_own_province_the_caster_is_told_what_the_province_became():
    _state_after, letters = _play(owner=1)
    assert "I cast a Scar Terrain spell and Ironvale was scarred and mangled." in letters[1]
    assert "Ironvale was magically changed into a wasteland" in letters[1]
    assert "A wandering tribe of" in letters[1]
    assert "wasteland" not in letters[2]
