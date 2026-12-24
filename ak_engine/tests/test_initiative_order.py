"""[3] AZIONI E INIZIATIVA: who acts before whom inside one phase of ``run_turn()``."""

from __future__ import annotations

import random
from contextlib import contextmanager
from unittest.mock import patch

import pytest

from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability, ActionCode, Maneuver, Spell
from ak_engine.models.game_state import ArmyState, LeaderState, ProvinceState
from ak_engine.models.item import ItemInstance
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.turn.combat import Quality
from ak_engine.turn.pursue_execution import PursueExecutionResult
from ak_engine.turn.recruit_decode import ARMY_TYPE_BY_ORDINAL
from ak_engine.turn.turn_processor import TurnLeader, run_turn

from test_turn_processor import (
    BOARD_WIDTH,
    ORIGIN,
    ORIGIN2,
    TARGET,
    _base_state,
    _lmove_phase,
    _recruit_phase,
    _skills_with,
    _wait_phase,
)


def _hero(leader_id: int, kingdom_id: int, location, march: int = 0) -> LeaderState:
    skills = _skills_with(Ability.MARCH, march, march) if march else None
    return LeaderState(leader_id, kingdom_id, f"L{leader_id}", location, skills=skills)


def _orders(leader_id: int, kingdom_id: int, *phases: PlanPhase) -> TurnLeader:
    plan = ActionPlan(leader_id, [PlanSegment(0, 0, (), {phase.label: phase for phase in phases})])
    return TurnLeader(Leader(leader_id, f"L{leader_id}", plan), kingdom_id)


def _run(state, *turn_leaders):
    with patch("ak_engine.turn.turn_processor.finalize_ordinary_valhalla_visit", return_value=None):
        return run_turn(list(turn_leaders), state, board_width=BOARD_WIDTH, rng=random.Random(1))


def _position(results, leader_id: int, phase_label: str = "P0") -> int:
    return next(i for i, r in enumerate(results) if r.leader_id == leader_id and r.phase_label == phase_label)


def test_a_combined_attack_does_not_jump_ahead_of_a_faster_character():
    state = _base_state()
    state.add_leader(_hero(10, 1, ORIGIN))
    state.add_leader(_hero(11, 1, ORIGIN))
    state.add_leader(_hero(2, 2, TARGET, march=5))
    for army_id, commander in ((1, 10), (2, 11)):
        state.add_army(
            ArmyState(army_id, 1, ArmyType.AXEMEN, Quality.ELITE, ORIGIN, movement_points=5, commanded_by=commander)
        )

    results = _run(
        state,
        _orders(10, 1, _lmove_phase("P0", TARGET)),
        _orders(11, 1, _lmove_phase("P0", TARGET)),
        _orders(2, 2, _wait_phase("P0")),
    )

    assert _position(results, 2) < _position(results, 10)


def _gift_setup(*extra_tactics: int):
    state = _base_state()
    state.add_leader(_hero(10, 1, ORIGIN, march=5))
    state.add_leader(_hero(11, 1, ORIGIN))
    state.items[5] = ItemInstance(5, Treasure.ABILITY_ARCHERY, 11)
    plan = [0, Maneuver.GIVE.value, 5, *extra_tactics, -1]
    visit = PlanPhase(label="P0", action=ActionCode.CHALLENGE, obj=10, extra=plan)
    return state, _orders(10, 1, _lmove_phase("P0", ORIGIN2)), _orders(11, 1, visit)


def test_a_friendly_encounter_is_played_before_the_one_visited_leaves():
    state, leaving, visitor = _gift_setup()

    results = _run(state, leaving, visitor)

    assert _position(results, 11) < _position(results, 10)
    assert state.items[5].owner_leader_id == 10


def test_nobody_waits_for_an_encounter_that_attacks_him():
    state, leaving, visitor = _gift_setup(Maneuver.MELEE.value, 0)

    results = _run(state, leaving, visitor)

    assert _position(results, 10) < _position(results, 11)


def _still_chasing(*_args, **_kwargs):
    return PursueExecutionResult(caught_up=False, reason="did not catch up this phase")


@contextmanager
def _chase_never_ends():
    with patch("ak_engine.turn.plan_dispatch.execute_pursue", side_effect=_still_chasing):
        with patch("ak_engine.turn.turn_processor.advance_pursuit", side_effect=_still_chasing):
            yield


def _chase_results(chaser_march: int, quarry_march: int):
    state = _base_state()
    state.add_leader(_hero(10, 1, ORIGIN, march=chaser_march))
    state.add_leader(_hero(2, 2, TARGET, march=quarry_march))
    pursue = PlanPhase(label="P0", action=ActionCode.PURSUE, obj=2, extra=[0, -1])
    with _chase_never_ends():
        return _run(state, _orders(10, 1, pursue), _orders(2, 2, _wait_phase("P0"), _wait_phase("P1")))


def test_a_slow_chaser_takes_his_step_after_a_faster_character():
    results = _chase_results(chaser_march=0, quarry_march=5)

    assert _position(results, 2, "P1") < _position(results, 10, "P1")


def test_a_fast_chaser_takes_his_step_before_a_slower_character():
    results = _chase_results(chaser_march=5, quarry_march=0)

    assert _position(results, 10, "P1") < _position(results, 2, "P1")


def test_who_recruits_for_a_chaser_does_it_before_his_step():
    state = _base_state()
    state.add_leader(_hero(10, 1, ORIGIN, march=5))
    state.add_leader(_hero(11, 1, ORIGIN))
    state.add_leader(_hero(2, 2, TARGET))
    pursue = PlanPhase(label="P0", action=ActionCode.PURSUE, obj=2, extra=[0, -1])
    with _chase_never_ends():
        results = _run(state, _orders(10, 1, pursue), _orders(11, 1, _recruit_phase("P1", 10)))

    assert _position(results, 11, "P1") < _position(results, 10, "P1")


# -- [7]: who stands in an invaded province and recruits, picks up, leaves, casts or gives, does it before the invasion


def _invasion_state():
    """Hero 10 (fast, with an army) in ORIGIN, Heroes 20 and 21 (slow) in TARGET, which their Kingdom holds."""

    state = _base_state()
    state.add_leader(_hero(10, 1, ORIGIN, march=5))
    state.add_leader(_hero(20, 2, TARGET))
    state.add_leader(_hero(21, 2, TARGET))
    state.add_army(ArmyState(1, 1, ArmyType.AXEMEN, Quality.ELITE, ORIGIN, movement_points=5, commanded_by=10))
    state.add_army(ArmyState(2, 2, ArmyType.GARRISON, Quality.GREEN, TARGET, commanded_by=21))
    return state


_DEFENDER_ORDERS = {
    "recruit": PlanPhase(label="P0", action=ActionCode.RECRUIT, obj=20, extra=[0, -1]),
    "pick up": PlanPhase(label="P0", action=ActionCode.PICK_UP, obj=0, extra=[20, -1]),
    "leave": PlanPhase(label="P0", action=ActionCode.LEAVE, obj=0, extra=[21, -1]),
    "cast": PlanPhase(label="P0", action=ActionCode.CAST, obj=Spell.BLESS.value, extra=[0]),
    "give": PlanPhase(label="P0", action=ActionCode.TRADE, obj=1, extra=[0, 21]),
}


@pytest.mark.parametrize("command", sorted(_DEFENDER_ORDERS))
def test_a_slower_defender_acts_before_the_invasion_arrives(command):
    results = _run(
        _invasion_state(),
        _orders(10, 1, _lmove_phase("P0", TARGET)),
        _orders(20, 2, _DEFENDER_ORDERS[command]),
    )

    assert _position(results, 20) < _position(results, 10)


@pytest.mark.parametrize(
    "spell",
    [Spell.KILL_ENEMY, Spell.CHARM, Spell.TORNADO, Spell.PLAGUE, Spell.FLOOD, Spell.PART_SEA, Spell.ILLUS_FOG],
)
def test_a_spell_against_the_invaders_keeps_its_initiative_turn(spell):
    cast = PlanPhase(label="P0", action=ActionCode.CAST, obj=spell.value, extra=[10])

    results = _run(_invasion_state(), _orders(10, 1, _lmove_phase("P0", TARGET)), _orders(20, 2, cast))

    assert _position(results, 10) < _position(results, 20)


def test_a_slower_defender_with_any_other_order_keeps_his_place():
    results = _run(_invasion_state(), _orders(10, 1, _lmove_phase("P0", TARGET)), _orders(20, 2, _wait_phase("P0")))

    assert _position(results, 10) < _position(results, 20)


def test_only_the_defender_order_is_brought_forward():
    # A third character between the two keeps his place: after the invader, whom he is slower than.
    state = _invasion_state()
    state.add_leader(_hero(11, 1, ORIGIN, march=2))

    results = _run(
        state,
        _orders(10, 1, _lmove_phase("P0", TARGET)),
        _orders(11, 1, _wait_phase("P0")),
        _orders(20, 2, _DEFENDER_ORDERS["recruit"]),
    )

    assert _position(results, 20) < _position(results, 10) < _position(results, 11)


def test_the_new_units_are_in_the_province_when_the_invasion_arrives():
    state = _invasion_state()
    state.kingdoms[2].treasury = 200
    garrison = next(k for k, v in ARMY_TYPE_BY_ORDINAL.items() if v is ArmyType.GARRISON)
    recruit = PlanPhase(label="P0", action=ActionCode.RECRUIT, obj=20, extra=[0, garrison, -1])

    results = _run(state, _orders(10, 1, _lmove_phase("P0", TARGET)), _orders(20, 2, recruit))

    assert results[_position(results, 20)].result.recruited
    assert _position(results, 20) < _position(results, 10)


def test_a_hero_walking_in_with_no_army_invades_nothing():
    state = _invasion_state()
    state.armies.pop(1)

    results = _run(
        state, _orders(10, 1, _lmove_phase("P0", TARGET)), _orders(20, 2, _DEFENDER_ORDERS["recruit"])
    )

    assert _position(results, 10) < _position(results, 20)


def test_a_march_already_under_way_counts_as_an_invasion():
    # ORIGIN -> past TARGET takes two steps; the second one is an invasion when the province reached is another's.
    state = _invasion_state()
    far = HexCoord(TARGET.x + 1, TARGET.y)
    state.provinces[TARGET] = ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1)
    state.add_province(ProvinceState(far, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.armies.pop(2)
    state.leaders[20].location = far
    state.leaders[21].location = far

    results = _run(
        state,
        _orders(10, 1, _lmove_phase("P0", far)),
        _orders(20, 2, _wait_phase("P0"), PlanPhase(label="P1", action=ActionCode.RECRUIT, obj=20, extra=[0, -1])),
    )

    assert _position(results, 20, "P1") < _position(results, 10, "P1")
