"""Who hears of a Plague: the owner of the province hit, the owners of the armies it killed or weakened (also when it only
spread there from a neighbouring province) -- SAY.PAS `_SPlague` (S_Comm), `_APDestr`/`_APSick` (S_AA)."""

from __future__ import annotations

import random

from test_cast_execution import CASTER_ID, LOCATION, _skills_with, _target, build_state
from test_turn_processor import _BOUNDS
from _helpers import ScriptedRandom

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import ActionCode, Ability, Spell
from ak_engine.models.game_state import ArmyState, KingdomState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.report.turn_report import record_plague_spread_world_events, record_spell_world_events
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.combat import Quality
from ak_engine.turn.movement import NORMAL_MAP_BOUNDS, neighbors
from ak_engine.turn.plague_spread import resolve_plague_spread
from ak_engine.turn.plan_dispatch import PhaseDispatchResult

BOUNDS = _BOUNDS


def _state(owner: int | None = 2):
    state = build_state()
    state.leaders[CASTER_ID].skills = _skills_with(Ability.NECROMANCY, 3)
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=owner, name="Ironvale"))
    return state


def _cast(state):
    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.PLAGUE, _target(LOCATION)),
        rng=ScriptedRandom([0.01, 0.0, 0.5, 0.5]),
    )
    entry = PhaseDispatchResult(leader_id=CASTER_ID, segment_index=0, phase_label="P0", action=ActionCode.CAST, result=result, error=None)
    record_spell_world_events(state, [entry], random.Random(1), board_width=NORMAL_MAP_BOUNDS[0])
    return result


def test_the_owner_of_a_plagued_province_without_armies_is_told():
    state = _state()
    _cast(state)
    assert any("Ironvale was hit by a plague." in line for line in state.own_province_spell_notices_by_kingdom.get(2, []))


def test_the_casters_own_province_is_not_told_twice():
    state = _state(owner=1)
    _cast(state)
    assert 1 not in state.own_province_spell_notices_by_kingdom


def test_an_owner_whose_army_died_gets_one_notice_not_two():
    state = _state()
    state.add_army(ArmyState(7, 2, ArmyType.BOWMEN, Quality.AVERAGE, LOCATION))
    result = _cast(state)
    assert [a.army_id for a in result.plague_destroyed] == [7]
    assert 2 not in state.own_province_spell_notices_by_kingdom
    assert len(state.plague_victim_notices_by_kingdom.get(2, [])) == 1


def test_a_plague_that_spreads_kills_armies_and_their_owners_are_told():
    state = _state()
    infected = neighbors(LOCATION, BOUNDS)[0]
    state.add_kingdom(KingdomState(3, "Marshland", Race.HUMAN, Alignment.NEUTRAL, infected, treasury=10))
    state.add_province(ProvinceState(infected, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=3, name="Lowmarsh"))
    state.provinces[LOCATION].plague_active = True
    state.add_army(ArmyState(9, 2, ArmyType.BOWMEN, Quality.AVERAGE, infected))
    # every roll hits: the spread (0.0 < 15%) and the 10% destroy chance
    newly = resolve_plague_spread(state, ScriptedRandom([0.0] * 40), BOUNDS)
    assert infected in newly
    destroyed, _downgraded = state.plague_spread_effects[infected]
    assert [a.army_id for a in destroyed] == [9]

    entry = PhaseDispatchResult(leader_id=0, segment_index=-1, phase_label="plague-spread", action=None, result=infected, error=None)
    record_plague_spread_world_events(state, [entry], random.Random(1))

    notice = " ".join(state.plague_victim_notices_by_kingdom[2])
    assert "Lowmarsh was hit by a plague." in notice and "destroyed them." in notice
    assert any("Lowmarsh was hit by a plague." in line for line in state.own_province_spell_notices_by_kingdom.get(3, []))
