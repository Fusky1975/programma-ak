"""The Tidal Wave ([ENHANCED_EARTHQUAKE]: an Earthquake cast on a Sea province): how far it goes, whom it destroys, and
that the report finally tells it (SAY.PAS _SWave, _AEDestr, _NoEDest, _TWPass)."""

from __future__ import annotations

import random
import re

import pytest
from test_cast_execution import CASTER_ID, LOCATION, _skills_with, _target, build_state
from test_turn_processor import _BOUNDS
from _helpers import ScriptedRandom

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import ActionCode, Ability, Spell
from ak_engine.models.game_state import ArmyState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.report.turn_report import describe_tidal_wave, record_spell_world_events
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.combat import Quality
from ak_engine.turn.movement import NORMAL_MAP_BOUNDS, direction_between, neighbor_in_direction, neighbors
from ak_engine.turn.plan_dispatch import PhaseDispatchResult

DIRECTION = None


def _chain(land_at_end: bool = True):
    """LOCATION -> three seas in a straight line away from the caster -> a land province."""

    sea1 = neighbors(LOCATION, _BOUNDS)[0]
    direction = direction_between(LOCATION, sea1)
    sea2 = neighbor_in_direction(sea1, direction, _BOUNDS)
    sea3 = neighbor_in_direction(sea2, direction, _BOUNDS)
    land = neighbor_in_direction(sea3, direction, _BOUNDS)
    return sea1, sea2, sea3, land


def _state(*, ability: bool = True, land: bool = True):
    state = build_state()
    state.leaders[CASTER_ID].skills = _skills_with(Ability.ELEMENTAL, 9)  # 45% at the first province
    if ability:
        state.leaders[CASTER_ID].advanced_abilities.add(AdvancedAbility.ENHANCED_EARTHQUAKE)
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    sea1, sea2, sea3, beach = _chain()
    for coord, name in ((sea1, "Mare Primo"), (sea2, "Mare Secondo"), (sea3, "Mare Terzo")):
        state.add_province(ProvinceState(coord, Terrain.SEA, Race.NO_RACE, name=name))
    if land:
        state.add_province(ProvinceState(beach, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, name="Beachhead"))
    return state, (sea1, sea2, sea3, beach)


def _cast(state, target, dice):
    return execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.EARTHQUAKE, _target(target)),
        rng=ScriptedRandom(dice),
    )


def test_the_wave_runs_through_the_seas_and_ends_on_the_first_land_province():
    state, (sea1, sea2, sea3, beach) = _state()
    for army_id, coord, kind in (
        (10, sea1, ArmyType.FLEET), (11, sea2, ArmyType.FLEET), (12, sea3, ArmyType.FLEET), (13, beach, ArmyType.FLEET),
        (14, beach, ArmyType.BOWMEN),
    ):
        state.add_army(ArmyState(army_id, 2, kind, Quality.AVERAGE, coord))
    result = _cast(state, sea1, [0.01, 0.0, 0.0, 0.0, 0.0, 0.5, 0.5])

    assert result.applied is True and result.tidal_wave_cast is True
    assert [step.coord for step in result.tidal_wave_steps] == [sea1, sea2, sea3, beach]
    assert [step.land for step in result.tidal_wave_steps] == [False, False, False, True]
    assert sorted(a.army_id for a in state.armies.values()) == [14]  # every fleet destroyed, the bowmen on the beach spared
    assert result.tidal_wave_left_the_map is False


def test_whales_and_sea_folk_dive_under_the_wave_but_are_washed_ashore_on_the_beach():
    state, (sea1, _sea2, _sea3, beach) = _state()
    state.add_army(ArmyState(10, 2, ArmyType.WHALES, Quality.AVERAGE, sea1))
    state.add_army(ArmyState(11, 2, ArmyType.MERMEN, Quality.AVERAGE, sea1))
    state.add_army(ArmyState(12, 2, ArmyType.WHALES, Quality.AVERAGE, beach))
    _cast(state, sea1, [0.01, 0.0, 0.0, 0.0, 0.0, 0.0])

    assert 10 in state.armies and 11 in state.armies  # at sea they just dive
    assert 12 not in state.armies  # on the beach the wave is effective against them


def test_the_chance_is_five_percent_per_level_and_weakens_in_every_new_province():
    state, (sea1, sea2, _sea3, _beach) = _state(land=False)
    state.add_army(ArmyState(10, 2, ArmyType.FLEET, Quality.AVERAGE, sea1))
    state.add_army(ArmyState(11, 2, ArmyType.FLEET, Quality.AVERAGE, sea2))
    # 45% in the first province (0.44 hits), 40% in the second (0.41 misses)
    _cast(state, sea1, [0.01, 0.44, 0.41, 0.5, 0.5, 0.5])
    assert 10 not in state.armies
    assert 11 in state.armies


def test_a_fleet_sunk_by_the_wave_takes_its_cargo_down_with_it():
    state, (sea1, *_rest) = _state(land=False)
    state.add_army(ArmyState(10, 2, ArmyType.FLEET, Quality.AVERAGE, sea1))
    state.add_army(ArmyState(11, 2, ArmyType.PHALANX, Quality.AVERAGE, sea1, transported_by=10))
    _cast(state, sea1, [0.01, 0.0, 0.99, 0.5, 0.5, 0.5])
    assert 10 not in state.armies and 11 not in state.armies


def test_without_the_advanced_ability_an_earthquake_on_the_sea_is_refused():
    state, (sea1, *_rest) = _state(ability=False)
    state.add_army(ArmyState(10, 2, ArmyType.FLEET, Quality.AVERAGE, sea1))
    result = _cast(state, sea1, [0.01, 0.0])
    assert result.applied is False and 10 in state.armies


# -- the report -----------------------------------------------------------------------------------------------------------


def _told(state, result, target):
    import random as _r

    text = describe_tidal_wave(result, state, caster_name="Mage", target_name="Mare Primo", rng=_r.Random(1))
    return " ".join(text.split())


def test_the_caster_is_told_the_deluge_and_every_army_the_wave_destroyed():
    state, (sea1, sea2, _sea3, _beach) = _state(land=False)
    state.add_army(ArmyState(10, 2, ArmyType.FLEET, Quality.AVERAGE, sea1))
    state.add_army(ArmyState(11, 2, ArmyType.FLEET, Quality.AVERAGE, sea2))
    result = _cast(state, sea1, [0.01, 0.0, 0.0, 0.5, 0.5, 0.5])

    text = _told(state, result, sea1)

    assert text.startswith("Mage cast a Earthquake spell.")
    assert re.search(r"By Mage's (advanced|enhanced) Elemental powers, Mare Primo was (hit by|deluged with) a (humongous|crushing) Tidal Wave\.", text)
    assert "The Tidal Wave struck 10th Fleet in Mare Primo and destroyed them." in text
    assert "The Tidal Wave struck 11th Fleet in Mare Secondo and destroyed them." in text


def test_a_wave_that_destroyed_nothing_says_so():
    state, (sea1, *_rest) = _state(land=False)
    state.add_army(ArmyState(10, 2, ArmyType.FLEET, Quality.AVERAGE, sea1))
    result = _cast(state, sea1, [0.01, 0.99, 0.5, 0.5])
    assert "The Tidal Wave affected no armies in Mare Primo." in _told(state, result, sea1)


def test_each_owner_of_a_destroyed_army_and_the_neighbours_hear_of_it():
    state, (sea1, *_rest) = _state(land=False)
    state.add_army(ArmyState(10, 2, ArmyType.FLEET, Quality.AVERAGE, sea1))
    result = _cast(state, sea1, [0.01, 0.0, 0.5, 0.5])
    results = [
        PhaseDispatchResult(leader_id=CASTER_ID, segment_index=0, phase_label="P0", action=ActionCode.CAST, result=result, error=None)
    ]

    record_spell_world_events(state, results, random.Random(1), board_width=NORMAL_MAP_BOUNDS[0])

    assert state.tornado_victim_notices_by_kingdom[2] == ["In spring, the Tidal Wave struck 10th Fleet in Mare Primo and destroyed them."]
    assert 1 not in state.tornado_victim_notices_by_kingdom  # the caster's own account already says it
    assert any(
        re.search(r"^In spring, by \S+'s (advanced|enhanced) Elemental powers, Mare Primo was (hit by|deluged with) a ", line)
        for event in state.world_events
        for line in event.lines
    )


def test_in_the_letters_the_caster_the_neighbours_and_the_victim_read_the_wave_with_its_opening():
    from test_earthquake_spell import HOME
    from test_turn_processor import BOARD_WIDTH, _cast_phase
    from ak_engine.models.alignment import Alignment
    from ak_engine.models.game_state import GameState, KingdomState, LeaderState
    from ak_engine.models.kingdom import SkillTable
    from ak_engine.models.leader import Leader
    from ak_engine.models.plan import ActionPlan, PlanSegment
    from ak_engine.orchestrator import ABILITY_NAME
    from ak_engine.report.turn_report import compose_letter_report
    from ak_engine.turn.hex_numbering import encode_hex_number
    from ak_engine.turn.turn_processor import TurnLeader, run_turn

    sea = neighbors(HOME, _BOUNDS)[0]
    for seed in range(1, 100):
        state = GameState()
        state.add_kingdom(KingdomState(1, "Seaworth", Race.HUMAN, Alignment.GOOD, HOME, treasury=100))
        state.add_kingdom(KingdomState(2, "Landia", Race.HUMAN, Alignment.NEUTRAL, HexCoord(2, 2), treasury=100))
        state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
        state.add_province(ProvinceState(HexCoord(2, 2), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
        state.add_province(ProvinceState(sea, Terrain.SEA, Race.NO_RACE, name="Mare Primo"))
        state.add_army(ArmyState(10, 2, ArmyType.FLEET, Quality.AVERAGE, sea))
        raw = [0] * 30
        raw[Ability.ELEMENTAL.value * 2] = 9
        mage = LeaderState(10, 1, "Mage", HOME, skills=SkillTable(raw_values=raw))
        mage.advanced_abilities.add(AdvancedAbility.ENHANCED_EARTHQUAKE)
        state.add_leader(mage)
        state.add_leader(LeaderState(20, 2, "Admiral", HexCoord(2, 2)))
        phase = _cast_phase("P0", Spell.EARTHQUAKE, encode_hex_number(sea, BOARD_WIDTH))
        plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": phase})])
        results = run_turn(
            [
                TurnLeader(Leader(leader_id=10, name="Mage", plan=plan), 1),
                TurnLeader(Leader(leader_id=20, name="Admiral", plan=ActionPlan(leader_id=20, segments=[])), 2),
            ],
            state, board_width=BOARD_WIDTH, rng=random.Random(seed),
        )
        if not any(getattr(r.result, "tidal_wave_cast", False) for r in results) or 10 in state.armies:
            continue
        record_spell_world_events(state, results, random.Random(1), board_width=BOARD_WIDTH)
        letters = {
            kid: " ".join(" ".join(compose_letter_report(
                results, state, kid, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH,
                pascal_layout=True)).split())
            for kid in (1, 2)
        }
        assert re.search(r"By my (advanced|enhanced) Elemental powers, Mare Primo was (hit by|deluged with) a ", letters[1])
        assert any("Tidal Wave struck 10th Fleet in Mare Primo" in n for n in state.tornado_victim_notices_by_kingdom[2])
        return
    pytest.fail("the Tidal Wave never succeeded")
