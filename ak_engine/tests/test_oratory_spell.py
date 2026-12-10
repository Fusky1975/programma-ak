"""The whole Oratory spell ([4.22.2]): every army the target leads rises one rank for the rest of the turn (not cumulative), the
Propaganda Megaphones of an enemy jam it (33% per army) and the battle tells so, and the ranks come back at the turn's end."""

from __future__ import annotations

import random

import pytest
from test_cast_execution import CASTER_ID, LOCATION, build_state
from test_turn_report import _battle_with, _narrate
from _helpers import ScriptedRandom

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Spell
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.turn.battle_line import BattleUnit
from ak_engine.turn.battle_orchestrator import _build_battle_units
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.combat import Quality
from ak_engine.turn.strength import compute_effective_strength
from ak_engine.turn.turn_processor import _revert_oratory_boosts, run_turn


def _oratory(state: GameState, target_id: int, rng=None):
    return execute_cast(
        state, 1, CASTER_ID, CastRequest(Spell.ORATORY, target_id), rng=rng or ScriptedRandom([0.01, 0.5, 0.5])
    )


def _state() -> GameState:
    state = build_state()
    state.add_leader(LeaderState(78, 1, "General", LOCATION))
    state.add_army(ArmyState(1, 1, ArmyType.LEGION, Quality.GREEN, LOCATION, commanded_by=78))
    state.add_army(ArmyState(2, 1, ArmyType.BOWMEN, Quality.VETERAN, LOCATION, commanded_by=78))
    state.add_army(ArmyState(3, 1, ArmyType.LEGION, Quality.GREEN, LOCATION, commanded_by=CASTER_ID))  # the caster's own
    return state


def test_only_the_armies_of_the_target_rise_a_rank_not_those_of_the_caster():
    state = _state()
    assert _oratory(state, 78).applied is True
    assert state.armies[1].quality is Quality.AVERAGE and state.armies[2].quality is Quality.CRACK  # Veteran -> Crack
    assert state.armies[3].quality is Quality.GREEN


def test_the_caster_can_hearten_his_own_armies():
    state = _state()
    _oratory(state, CASTER_ID)
    assert state.armies[3].quality is Quality.AVERAGE and state.armies[1].quality is Quality.GREEN


def test_the_target_must_be_in_the_same_province():
    state = _state()
    state.leaders[78].location = HexCoord(9, 9)
    result = _oratory(state, 78)
    assert result.applied is False and result.reason == "not co-located"
    assert state.armies[1].quality is Quality.GREEN


def test_the_ranks_come_back_at_the_end_of_the_turn():
    state = _state()
    _oratory(state, 78)
    assert state.armies[1].quality is Quality.AVERAGE

    _revert_oratory_boosts(state)  # run_turn() calls it just before the end-of-turn pay/upgrade step

    assert state.armies[1].quality is Quality.GREEN and state.armies[2].quality is Quality.VETERAN
    assert state.armies[1].oratory_boost_levels == 0


def test_a_heartened_army_fights_with_the_strength_of_the_higher_rank():
    state = _state()
    _oratory(state, 78)
    units = _build_battle_units(
        [state.armies[1]], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=LOCATION,
        rng=random.Random(0),
    )
    average = compute_effective_strength(
        ArmyType.LEGION, Race.HUMAN, Quality.AVERAGE, Terrain.PLAINS, is_home_province=True
    )  # the test Kingdom's home is where the army stands
    green = compute_effective_strength(
        ArmyType.LEGION, Race.HUMAN, Quality.GREEN, Terrain.PLAINS, is_home_province=True
    )
    assert units[0].effective_strength == pytest.approx(average) and average > green
    assert units[0].oratory_boosted is True


# -- Propaganda Megaphones ------------------------------------------------------------------------------------------------


def _jammed_state() -> GameState:
    state = _state()
    state.kingdoms[2].discoveries.add(Discovery.PROPAGANDA_MEGAPHONES)
    state.add_army(ArmyState(99, 2, ArmyType.LEGION, Quality.AVERAGE, LOCATION))
    return state


def test_the_jammed_armies_are_flagged_for_the_battle_whether_or_not_the_33_percent_roll_hit():
    for draw in (0.01, 0.99):
        state = _jammed_state()
        _oratory(state, 78, rng=ScriptedRandom([draw, draw]))  # no cast roll (no skills recorded): one draw per army
        assert state.armies[1].oratory_jammed is True
        assert state.armies[3].oratory_jammed is False  # not led by the target


def test_no_megaphones_means_no_jam_flag():
    state = _state()
    _oratory(state, 78)
    assert not state.armies[1].oratory_jammed


def test_the_jam_flag_ends_with_the_turn():
    state = _jammed_state()
    _oratory(state, 78, rng=ScriptedRandom([0.99, 0.99]))
    run_turn([], state, board_width=10, rng=random.Random(1))
    assert not state.armies[1].oratory_jammed


def test_the_battle_flags_a_jammed_army_for_the_report():
    state = _jammed_state()
    _oratory(state, 78, rng=ScriptedRandom([0.99, 0.99]))
    unit = _build_battle_units(
        [state.armies[1]], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=LOCATION,
        rng=random.Random(0),
    )[0]
    assert unit.oratory_jammed is True and unit.oratory_boosted is False  # the roll missed: no boost, but jammed


# -- the report ------------------------------------------------------------------------------------------------------------


def _told(attacker_unit: BattleUnit) -> str:
    state, report = _battle_with([attacker_unit], [BattleUnit(ArmyType.LEGION, 10.0, source_id=20)])
    return " ".join(_narrate(state, report))


def test_a_battle_tells_the_speech_of_the_commander():
    text = _told(BattleUnit(ArmyType.GARRISON, 10.0, source_id=10, oratory_boosted=True, commander_leader_id=11))
    assert "Oratory" in text


def test_a_battle_tells_that_the_megaphones_jammed_the_oratory():
    text = _told(BattleUnit(ArmyType.GARRISON, 10.0, source_id=10, oratory_jammed=True))
    assert "were affected by any Oratory spell because of their enemy's Propaganda Megaphones." in text
    assert "Only 33% of the armies fighting for" in text


def test_an_ordinary_battle_does_not_mention_the_megaphones():
    text = _told(BattleUnit(ArmyType.GARRISON, 10.0, source_id=10, oratory_boosted=True))
    assert "Megaphones" not in text


# -- armies that come under the commander's orders after his speech (user ruling 2026-12-10) -------------------------------


def _pick_up(state: GameState, leader_id: int, army_id: int, rng=None):
    from ak_engine.models.enums import ActionCode
    from ak_engine.turn.plan_dispatch import PlanPhase, dispatch_phase

    phase = PlanPhase(label="P2", action=ActionCode.PICK_UP, obj=0, extra=[255, army_id, -1])
    return dispatch_phase(phase, state, kingdom_id=1, leader_id=leader_id, board_width=10, rng=rng)


def _leave_to(state: GameState, from_leader: int, to_leader: int, army_id: int, rng=None):
    from ak_engine.models.enums import ActionCode
    from ak_engine.turn.plan_dispatch import PlanPhase, dispatch_phase

    phase = PlanPhase(label="P2", action=ActionCode.LEAVE, obj=0, extra=[to_leader, army_id, -1])
    return dispatch_phase(phase, state, kingdom_id=1, leader_id=from_leader, board_width=10, rng=rng)


def test_an_army_picked_up_after_the_speech_is_heartened_too():
    state = _state()
    state.add_army(ArmyState(5, 1, ArmyType.LEGION, Quality.GREEN, LOCATION))  # in the garrison
    _oratory(state, 78)

    result = _pick_up(state, 78, 5)

    assert result.succeeded == [5]
    assert state.armies[5].quality is Quality.AVERAGE and state.armies[5].oratory_boost_levels == 1


def test_an_army_left_to_the_commander_after_the_speech_is_heartened_too():
    state = _state()
    _oratory(state, 78)

    _leave_to(state, CASTER_ID, 78, 3)  # the caster's own army goes to the commander who spoke

    assert state.armies[3].commanded_by == 78 and state.armies[3].quality is Quality.AVERAGE


def test_a_commander_who_did_not_speak_heartens_nobody():
    state = _state()
    state.add_army(ArmyState(5, 1, ArmyType.LEGION, Quality.GREEN, LOCATION))

    _pick_up(state, 78, 5)

    assert state.armies[5].quality is Quality.GREEN


def test_picking_up_an_army_does_not_hearten_it_twice():
    state = _state()
    state.add_army(ArmyState(5, 1, ArmyType.LEGION, Quality.GREEN, LOCATION))
    _oratory(state, 78)
    _pick_up(state, 78, 5)
    _leave_to(state, 78, CASTER_ID, 5)
    state.leaders[CASTER_ID].oratory_boosted_this_turn = True
    _pick_up(state, CASTER_ID, 5)

    assert state.armies[5].quality is Quality.AVERAGE  # one rank in all, not two


def test_the_late_army_is_given_back_its_rank_at_the_end_of_the_turn():
    state = _state()
    state.add_army(ArmyState(5, 1, ArmyType.LEGION, Quality.GREEN, LOCATION))
    _oratory(state, 78)
    _pick_up(state, 78, 5)

    _revert_oratory_boosts(state)

    assert state.armies[5].quality is Quality.GREEN


def test_the_megaphones_jam_the_late_army_as_well():
    state = _jammed_state()
    state.add_army(ArmyState(5, 1, ArmyType.LEGION, Quality.GREEN, LOCATION))
    _oratory(state, 78, rng=ScriptedRandom([0.99, 0.99]))  # the two armies he leads now: both jammed, both missed

    _pick_up(state, 78, 5, rng=ScriptedRandom([0.99]))  # the late one: jammed, missed

    assert state.armies[5].oratory_jammed is True and state.armies[5].quality is Quality.GREEN
