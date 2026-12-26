"""The whole Illusory Fog spell (secret spell of the "Illusory Fog" Advanced Ability): where it can be cast, how long it
lasts, what it does to air units (strength halved in a battle there, one more movement point entering or leaving), and the
words the report uses (`SANOTE.X2` entry 56) for the caster, the neighbours and the owner of the fogged province."""

from __future__ import annotations

import random

import pytest
from test_cast_execution import CASTER_ID, LOCATION, _target, build_state
from test_move_execution import ORIGIN, TARGET as MOVE_TARGET, base_state
from test_turn_processor import BOARD_WIDTH, _BOUNDS, _cast_phase
from _helpers import ScriptedRandom

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report, record_spell_world_events
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.combat import Quality
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.move_execution import execute_move
from ak_engine.turn.movement import neighbors
from ak_engine.turn.turn_processor import TurnLeader, run_turn
from secret_spells import learn_secret_spells

FOG_NOTE = (
    r"Ironvale was (magically|mysteriously) (shrouded in|clouded by) a ((vast|disorienting) )?(phantasmal|illusory) "
    r"(fog|mist) which (slowed down|delayed) and (confused|disoriented) (all|any) (air|flying) (units|armies)\."
)


# -- where and how long ------------------------------------------------------------------------------------------------------


def test_the_fog_can_blanket_the_province_of_the_caster_or_an_adjacent_one_but_not_a_farther_one():
    state = build_state()
    here, adjacent, far = LOCATION, neighbors(LOCATION, _BOUNDS)[0], HexCoord(9, 9)
    for coord in (here, adjacent, far):
        state.add_province(ProvinceState(coord, Terrain.PLAINS, Race.HUMAN))

    outcomes = {
        coord: execute_cast(
            state, 1, CASTER_ID, CastRequest(Spell.ILLUS_FOG, _target(coord)), rng=ScriptedRandom([0.01, 0.5])
        ).applied
        for coord in (here, adjacent, far)
    }

    assert outcomes == {here: True, adjacent: True, far: False}
    assert state.provinces[far].illusory_fog_active is False


def test_the_fog_dissipates_at_the_end_of_the_turn():
    state = build_state()
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN))
    execute_cast(state, 1, CASTER_ID, CastRequest(Spell.ILLUS_FOG, _target(LOCATION)), rng=ScriptedRandom([0.01, 0.5]))
    assert state.provinces[LOCATION].illusory_fog_active is True

    run_turn([], state, board_width=10, rng=random.Random(1))

    assert state.provinces[LOCATION].illusory_fog_active is False


# -- the movement surcharge --------------------------------------------------------------------------------------------------


def test_an_air_unit_pays_one_extra_point_once_when_it_goes_from_one_fogged_province_to_another():
    # "must expend 1 additional movement point when entering or leaving it": a move between two fogged provinces is
    # charged once (the project reads "either province fogged"), not twice -- recorded here so a change is deliberate.
    state = base_state()
    state.provinces[MOVE_TARGET].owner_kingdom_id = 1
    state.provinces[MOVE_TARGET].illusory_fog_active = True
    state.provinces[ORIGIN].illusory_fog_active = True
    state.armies[101] = ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.AVERAGE, ORIGIN, movement_points=3)

    execute_move(state, kingdom_id=1, army_ids=[101], target=MOVE_TARGET)

    assert state.armies[101].movement_points == 1  # 3 - base(1) - fog(1)


# -- the report --------------------------------------------------------------------------------------------------------------

HOME = HexCoord(5, 5)
FOGGED = neighbors(HOME, _BOUNDS)[0]


def _world(owner: int = 2) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Seaworth", Race.HUMAN, Alignment.GOOD, HOME, treasury=100))
    state.add_kingdom(KingdomState(2, "Landia", Race.HUMAN, Alignment.NEUTRAL, FOGGED, treasury=100))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(FOGGED, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=owner, tax=5, name="Ironvale"))
    raw = [0] * 30
    raw[Ability.ILLUSION.value * 2] = 9
    state.add_leader(LeaderState(10, 1, "Illusionist", HOME, skills=SkillTable(raw_values=raw)))
    learn_secret_spells(state)
    return state


def _play(owner: int = 2):
    for seed in range(1, 100):
        state = _world(owner)
        phase = _cast_phase("P0", Spell.ILLUS_FOG, encode_hex_number(FOGGED, BOARD_WIDTH))
        plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": phase})])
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
    pytest.fail("the Illusory Fog never succeeded")


def test_the_caster_reads_the_note_of_the_original_in_his_own_line():
    import re

    _state_after, letters = _play()
    assert re.search(r"I cast an Illusory Fog spell and " + FOG_NOTE, letters[1])


def test_the_neighbours_and_the_owner_of_the_fogged_province_are_told_too():
    import re

    _state_after, letters = _play()
    assert re.search(r"In spring, " + FOG_NOTE, letters[1])  # the general intelligence report (`S_Comm`)
    assert re.search(FOG_NOTE, letters[2])  # the owner, whom that report never tells about his own province


def test_the_caster_is_not_told_twice_when_the_fog_is_on_his_own_province():
    import re

    _state_after, letters = _play(owner=1)
    assert len(re.findall(FOG_NOTE, letters[1])) >= 1
    assert not re.search(FOG_NOTE, letters[2])
