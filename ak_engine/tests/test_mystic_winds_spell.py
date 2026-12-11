"""The whole Mystic Winds spell (secret spell of the "Mystic Winds" Advanced Ability): every unit the affected leader leads has
its movement set at 5 and moves as an air unit, the spell ends just before a battle between armies or with the turn, and the
report tells it in the words of `SANOTE.X2`."""

from __future__ import annotations

import random

import pytest
from test_cast_execution import CASTER_ID, ELSEWHERE, LOCATION, build_state
from _helpers import ScriptedRandom

from ak_engine.models.army_type import ARMY_TABLE, ArmyType
from ak_engine.models.enums import ActionCode, Spell
from ak_engine.models.game_state import ArmyState, GameState, LeaderState
from ak_engine.report.turn_report import record_spell_world_events, render_secret_spell_cast
from ak_engine.turn.battle_orchestrator import _clear_mystic_winds_before_battle
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import MYSTIC_WINDS_MOVEMENT_POINTS, end_mystic_winds_movement, execute_cast
from ak_engine.turn.combat import Quality
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.turn.turn_processor import run_turn


def _state() -> GameState:
    state = build_state()
    state.add_leader(LeaderState(78, 1, "General", LOCATION))
    state.add_army(ArmyState(1, 1, ArmyType.LEGION, Quality.AVERAGE, LOCATION, commanded_by=78, movement_points=3))
    state.add_army(ArmyState(2, 1, ArmyType.BOWMEN, Quality.AVERAGE, LOCATION, commanded_by=78, movement_points=2))
    state.add_army(ArmyState(3, 1, ArmyType.LEGION, Quality.AVERAGE, LOCATION, commanded_by=CASTER_ID, movement_points=3))
    return state


def _cast(state: GameState, target_id: int):
    return execute_cast(state, 1, CASTER_ID, CastRequest(Spell.MYSTIC_WINDS, target_id), rng=ScriptedRandom([0.01, 0.5]))


# -- the spell ---------------------------------------------------------------------------------------------------------------


def test_every_army_the_affected_leader_leads_has_its_movement_set_at_five():
    state = _state()
    assert _cast(state, 78).applied is True
    assert state.leaders[78].mystic_winds_active is True
    assert state.armies[1].movement_points == state.armies[2].movement_points == MYSTIC_WINDS_MOVEMENT_POINTS == 5
    assert state.armies[3].movement_points == 3 and not state.leaders[CASTER_ID].mystic_winds_active  # not the caster's


def test_the_target_must_be_in_the_same_province():
    state = _state()
    state.leaders[78].location = ELSEWHERE
    result = _cast(state, 78)
    assert result.applied is False and result.reason == "not co-located"
    assert state.armies[1].movement_points == 3


def test_a_second_cast_does_not_hand_back_the_movement_already_spent():
    state = _state()
    _cast(state, 78)
    state.armies[1].movement_points -= 2  # spent 2 of the 5
    _cast(state, 78)
    assert state.armies[1].movement_points == 3


def test_the_caster_can_carry_himself_and_his_own_armies():
    state = _state()
    _cast(state, CASTER_ID)
    assert state.leaders[CASTER_ID].mystic_winds_active is True and state.armies[3].movement_points == 5


# -- the spell ends ----------------------------------------------------------------------------------------------------------


def test_when_the_spell_ends_each_army_gets_back_the_movement_it_would_have_had_less_what_it_spent():
    state = _state()
    _cast(state, 78)
    state.armies[1].movement_points -= 2  # spent 2 under the spell

    end_mystic_winds_movement(state.armies_commanded_by(78))

    assert state.armies[1].movement_points == 3 - 2
    assert state.armies[2].movement_points == 2  # spent nothing


def test_the_spell_ends_just_before_the_leader_gets_into_a_battle_between_armies():
    state = _state()
    _cast(state, 78)

    _clear_mystic_winds_before_battle(state.armies_commanded_by(78), state)

    assert state.leaders[78].mystic_winds_active is False
    assert state.armies[1].movement_points == 3 and state.armies[1].mystic_winds_prior_movement is None


def test_the_spell_ends_with_the_turn():
    state = _state()
    _cast(state, 78)

    run_turn([], state, board_width=10, rng=random.Random(1))

    assert state.leaders[78].mystic_winds_active is False
    assert state.armies[1].movement_points == ARMY_TABLE[ArmyType.LEGION].speed  # the ordinary allowance again


# -- armies that come under the commander's orders after the cast (user ruling 2026-12-11, as for Oratory) ----------------------


def _pick_up(state: GameState, leader_id: int, army_id: int):
    from ak_engine.turn.plan_dispatch import PlanPhase, dispatch_phase

    phase = PlanPhase(label="P2", action=ActionCode.PICK_UP, obj=0, extra=[255, army_id, -1])
    return dispatch_phase(phase, state, kingdom_id=1, leader_id=leader_id, board_width=10, rng=random.Random(1))


def test_an_army_picked_up_after_the_cast_is_carried_too():
    state = _state()
    state.add_army(ArmyState(5, 1, ArmyType.LEGION, Quality.AVERAGE, LOCATION, movement_points=3))
    _cast(state, 78)

    _pick_up(state, 78, 5)

    assert state.armies[5].commanded_by == 78 and state.armies[5].movement_points == 5
    end_mystic_winds_movement(state.armies_commanded_by(78))
    assert state.armies[5].movement_points == 3


def test_a_commander_not_under_the_spell_leaves_a_picked_up_army_alone():
    state = _state()
    state.add_army(ArmyState(5, 1, ArmyType.LEGION, Quality.AVERAGE, LOCATION, movement_points=3))

    _pick_up(state, 78, 5)

    assert state.armies[5].movement_points == 3


# -- the report --------------------------------------------------------------------------------------------------------------


def _note(**kwargs) -> str:
    return render_secret_spell_cast(Spell.MYSTIC_WINDS, "Aldric", rng=random.Random(2), **kwargs)


def test_the_note_takes_the_leader_and_his_armies_into_the_skies():
    note = _note(target_name="Bran", target_possessive="his", leads_armies=True)
    assert note.startswith("Aldric called upon magical Mystic Winds to transport Bran")
    assert note.endswith(("into the skies.", "into the wild blue yonder."))
    assert "and his armies" in note or "armies" not in note  # the original makes "and his armies" optional


def test_the_note_never_mentions_armies_the_leader_does_not_lead():
    for seed in range(20):
        note = render_secret_spell_cast(
            Spell.MYSTIC_WINDS, "Aldric", target_name="Bran", target_possessive="his", leads_armies=False,
            rng=random.Random(seed),
        )
        assert "armies" not in note


def test_a_caster_who_carries_himself_is_told_so():
    note = _note(target_name="Aldric", target_possessive="her", leads_armies=False)
    assert "to transport herself" in note


def test_the_kingdom_of_a_carried_leader_of_another_kingdom_is_told_and_nobody_else():
    state = _state()
    state.add_leader(LeaderState(90, 2, "Ally Hero", LOCATION))
    cast = CastExecutionResult_for(90)
    entry = PhaseDispatchResult(CASTER_ID, 0, "P1", ActionCode.CAST, cast, None)

    record_spell_world_events(state, [entry], random.Random(1), board_width=10)

    told = state.own_province_spell_notices_by_kingdom.get(2, [])
    assert len(told) == 1 and told[0].startswith("In ") and "called upon magical Mystic Winds to transport Ally Hero" in told[0]
    assert 1 not in state.own_province_spell_notices_by_kingdom  # the caster has his own line
    assert state.world_events == []  # `S_Admin`: no general-intelligence news


def test_a_leader_of_the_casters_own_kingdom_is_not_told_twice():
    state = _state()
    entry = PhaseDispatchResult(CASTER_ID, 0, "P1", ActionCode.CAST, CastExecutionResult_for(78), None)

    record_spell_world_events(state, [entry], random.Random(1), board_width=10)

    assert state.own_province_spell_notices_by_kingdom == {}


def CastExecutionResult_for(target_id: int):
    from ak_engine.turn.cast_execution import CastExecutionResult

    return CastExecutionResult(CastRequest(Spell.MYSTIC_WINDS, target_id), applied=True)
