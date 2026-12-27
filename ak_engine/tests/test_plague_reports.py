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
from ak_engine.models.game_state import ArmyState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.report.turn_report import (
    _record_plague_news,
    compose_letter_report,
    record_plague_spread_world_events,
    record_spell_world_events,
)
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
    assert state.plague_news[(2, None, "P0")] == ["Ironvale was hit by a plague."]


def test_the_casters_own_province_is_not_told_twice():
    state = _state(owner=1)
    _cast(state)
    assert state.plague_news == {}


def test_an_owner_whose_army_died_gets_one_notice_not_two():
    state = _state()
    state.add_army(ArmyState(7, 2, ArmyType.BOWMEN, Quality.AVERAGE, LOCATION))
    result = _cast(state)
    assert [a.army_id for a in result.plague_destroyed] == [7]
    assert len(state.plague_news[(2, None, "P0")]) == 2  # "was hit" once, then the army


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
    state.plague_spread_phases[infected] = "P2"
    record_plague_spread_world_events(state, [entry], random.Random(1))

    notice = " ".join(state.plague_news[(2, None, "P2")])
    assert "Lowmarsh was hit by a plague." in notice and "destroyed them." in notice
    assert state.plague_news[(3, None, "P2")] == ["Lowmarsh was hit by a plague."]
    assert state.world_events[-1].lines == ["In late summer, Lowmarsh was hit by a plague."]


def test_the_report_tells_the_plague_in_the_season_it_struck_and_a_commander_in_his_own_letter():
    """Real reports (SE3__T9.K9): the King's own losses open that season in the ACTION REPORT, a Hero's are in his letter."""

    state = build_state()
    state.add_leader(LeaderState(30, 1, "Captain", LOCATION))
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Ironvale"))
    state.add_army(ArmyState(7, 1, ArmyType.BOWMEN, Quality.AVERAGE, LOCATION))
    state.add_army(ArmyState(8, 1, ArmyType.PHALANX, Quality.AVERAGE, LOCATION, commanded_by=30))
    for army in list(state.armies.values()):
        _record_plague_news(
            state, 1, "P4", "Ironvale was hit by a plague.", "Ironvale", [army], [], random.Random(1)
        )
    report = " ".join(compose_letter_report([], state, 1, random.Random(1), pascal_layout=True))
    report = " ".join(report.split())

    action, letters = report.split("LETTER REPORTS")[:2]
    letters = letters.split("Thy humble servant")[0]
    assert "early winter" in action and "Ironvale was hit by a plague." in action
    assert "7th Bowmen" in action and "8th Phalanx" not in action
    assert action.index("7th Bowmen") < action.index("Thus endeth")
    assert "Captain" in letters and "8th Phalanx in Ironvale" in letters and "7th Bowmen" not in letters


def test_the_plague_is_told_to_who_owned_the_province_then_even_if_it_changes_hands_later():
    state = _state()
    state.plague_spread_owners.clear()
    infected = neighbors(LOCATION, BOUNDS)[0]
    state.add_province(ProvinceState(infected, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, name="Lowmarsh"))
    state.provinces[LOCATION].plague_active = True
    assert infected in resolve_plague_spread(state, ScriptedRandom([0.0] * 40), BOUNDS)
    _cast_result = _cast(_state())  # the cast keeps the owner of the moment too
    assert _cast_result.plague_owner_id == 2

    state.provinces[infected].owner_kingdom_id = 1  # conquered later in the turn
    state.plague_spread_phases[infected] = "P2"
    entry = PhaseDispatchResult(leader_id=0, segment_index=-1, phase_label="plague-spread", action=None, result=infected, error=None)
    record_plague_spread_world_events(state, [entry], random.Random(1))

    assert state.plague_news == {(2, None, "P2"): ["Lowmarsh was hit by a plague."]}


def test_a_plague_cast_in_the_last_phase_spreads_in_the_next_turn_and_the_victim_is_told():
    from test_plague_tornado_conquest import BOARD_WIDTH, HOME, TARGET, _leader, _world
    from test_turn_processor import _cast_phase

    from ak_engine.models.enums import Ability, Spell
    from ak_engine.orchestrator import ABILITY_NAME
    from ak_engine.report.turn_report import compose_letter_report, record_plague_spread_world_events
    from ak_engine.turn.hex_numbering import encode_hex_number
    from ak_engine.turn.turn_processor import run_turn

    for seed in range(1, 600):
        state = _world(Ability.NECROMANCY)
        rng = random.Random(seed)
        cast = _cast_phase("P4", Spell.PLAGUE, encode_hex_number(TARGET, BOARD_WIDTH))
        run_turn([_leader(10, "Mage", "P4", cast)], state, board_width=BOARD_WIDTH, rng=rng)
        if not state.provinces[TARGET].plague_active:
            continue  # the cast failed
        assert not state.plague_spread_phases and not state.provinces[HOME].plague_active  # nothing this turn
        results = run_turn([], state, board_width=BOARD_WIDTH, rng=rng)
        if HOME in state.plague_spread_phases:
            break
    else:
        raise AssertionError("the plague never reached the caster's own province")

    assert state.plague_spread_phases[HOME] == "P0"
    record_plague_spread_world_events(state, results, random.Random(1))
    letter = compose_letter_report(
        results, state, 1, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH, pascal_layout=True
    )
    assert "was hit by a plague" in " ".join(" ".join(letter).split())
