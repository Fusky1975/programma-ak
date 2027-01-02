"""[7]: "Le battaglie si svolgono alla fine della fase, dopo che tutti i personaggi hanno effettuato le proprie azioni"."""

from __future__ import annotations

import random
from unittest.mock import patch

import pytest

from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import ActionCode
from ak_engine.models.game_state import ArmyState, LeaderState, ProvinceState
from ak_engine.models.map import Terrain
from ak_engine.models.plan import PlanPhase
from ak_engine.models.race import Race
from ak_engine.report.turn_report import _battle_retreat_sentences
from ak_engine.turn.combat import Quality
from ak_engine.turn.movement import MapBounds, neighbors
from ak_engine.turn.turn_processor import run_turn

from test_initiative_order import _hero, _orders, _position
from test_turn_processor import BOARD_WIDTH, ORIGIN, ORIGIN2, TARGET, _base_state, _lmove_phase, _wait_phase


def _run(state, *turn_leaders, seed: int = 1):
    with (
        patch("ak_engine.turn.turn_processor.finalize_ordinary_valhalla_visit", return_value=None),
        patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *args, **kwargs: None),
        patch("ak_engine.turn.turn_processor._replenish_turn_scoped_state"),
    ):
        return run_turn(list(turn_leaders), state, board_width=BOARD_WIDTH, rng=random.Random(seed))


def _battles(results):
    """Every battle fought, once each: ``(phase, report)``."""

    found = {}
    for entry in results:
        report = entry.result if hasattr(entry.result, "attacker_kingdom_id") else getattr(entry.result, "battle_report", None)
        if report is None:
            report = getattr(getattr(entry.result, "battle", None), "report", None)
        if report is not None and report.attacker_kingdom_id is not None:
            found.setdefault(id(report), (entry.phase_label, report))
    return list(found.values())


def _friendly_neighbor(state, kingdom_id: int = 2):
    """A province of ``kingdom_id`` next to TARGET."""

    bounds = MapBounds(state.board_width, state.board_height)
    coord = next(c for c in neighbors(TARGET, bounds) if c not in (ORIGIN, ORIGIN2))
    state.add_province(ProvinceState(coord, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=kingdom_id))
    return coord


def _army(army_id, kingdom_id, location, commander=None, quality=Quality.ELITE, army_type=ArmyType.AXEMEN, movement=5):
    return ArmyState(army_id, kingdom_id, army_type, quality, location, movement_points=movement, commanded_by=commander)


def _attack_state():
    """Hero 10 of Kingdom 1 (fast, one army) in ORIGIN; TARGET, of Kingdom 2, with its garrison (army 201)."""

    state = _base_state()
    state.add_leader(_hero(10, 1, ORIGIN, march=5))
    state.add_army(_army(1, 1, ORIGIN, 10))
    return state


def test_reinforcements_that_arrive_after_the_attacker_defend_in_the_same_battle():
    state = _attack_state()
    home = _friendly_neighbor(state)
    state.add_leader(_hero(20, 2, home))
    state.add_army(_army(2, 2, home, 20))

    results = _run(state, _orders(10, 1, _lmove_phase("P0", TARGET)), _orders(20, 2, _lmove_phase("P0", TARGET)))

    assert _position(results, 10) < _position(results, 20)
    ((phase, report),) = [b for b in _battles(results) if b[0] == "P0"]
    assert report.attacker_kingdom_id == 1 and report.defender_commanding_leader_ids == [20]


def test_a_defender_who_leaves_before_the_invader_arrives_is_not_in_the_battle():
    state = _attack_state()
    home = _friendly_neighbor(state)
    state.add_leader(_hero(20, 2, TARGET, march=5))
    state.leaders[10] = _hero(10, 1, ORIGIN)
    state.armies.pop(201)
    state.add_army(_army(2, 2, TARGET, 20))

    results = _run(state, _orders(10, 1, _lmove_phase("P0", TARGET)), _orders(20, 2, _lmove_phase("P0", home)))

    assert _position(results, 20) < _position(results, 10)
    assert state.armies[2].location == home and state.provinces[TARGET].owner_kingdom_id == 1
    assert not _battles(results)


def test_a_defender_cannot_leave_once_the_invader_is_in():
    state = _attack_state()
    home = _friendly_neighbor(state)
    state.add_leader(_hero(20, 2, TARGET))
    state.add_army(_army(2, 2, TARGET, 20))

    results = _run(state, _orders(10, 1, _lmove_phase("P0", TARGET)), _orders(20, 2, _lmove_phase("P0", home)))

    assert results[_position(results, 20)].error is not None
    assert _battles(results)[0][1].defender_commanding_leader_ids == [20]


def test_an_empty_province_is_fought_for_when_its_owner_arrives_in_the_same_phase():
    state = _attack_state()
    home = _friendly_neighbor(state)
    state.armies.pop(201)
    state.add_leader(_hero(20, 2, home))
    state.add_army(_army(2, 2, home, 20))

    results = _run(state, _orders(10, 1, _lmove_phase("P0", TARGET)), _orders(20, 2, _lmove_phase("P0", TARGET)))

    ((_phase, report),) = [b for b in _battles(results) if b[0] == "P0"]
    assert report.defender_commanding_leader_ids == [20]


def _contested_state():
    state = _attack_state()
    state.add_leader(_hero(11, 1, TARGET))
    state.add_army(_army(3, 1, TARGET, 11, quality=Quality.GREEN))
    state.provinces[TARGET].contested_by_kingdom_id = 1
    state.provinces[TARGET].contested_from_coord = ORIGIN
    return state


def test_a_province_contested_when_the_phase_begins_is_fought_for_at_its_end():
    state = _contested_state()
    state.add_leader(_hero(20, 2, TARGET))

    results = _run(state, _orders(20, 2, _wait_phase("P0")))

    phase, report = _battles(results)[0]
    assert phase == "forced-rebattle" and report.rebattle_after_phase == 0


def test_a_new_invader_and_one_already_contesting_the_province_fight_one_battle():
    state = _contested_state()

    with patch("ak_engine.turn.multiple_contingents.roll_unite_for_battle", lambda *args, **kwargs: True):
        results = _run(state, _orders(10, 1, _lmove_phase("P0", TARGET)))

    first = [b for b in _battles(results) if b[0] == "P0" or (b[0] == "forced-rebattle" and b[1].rebattle_after_phase == 0)]
    assert len(first) == 1
    assert sorted(first[0][1].attacker_commanding_leader_ids) == [10, 11]


def test_an_army_that_retreated_does_not_defend_another_province_in_the_same_phase():
    checked = 0
    for seed in range(20):
        state = _attack_state()
        refuge = _friendly_neighbor(state)
        for army_id in (4, 5, 6):
            state.add_army(_army(army_id, 1, ORIGIN, 10))
        state.armies.pop(201)
        state.add_army(_army(2, 2, TARGET, quality=Quality.VETERAN))
        state.add_leader(_hero(12, 1, ORIGIN))  # slower: his attack on the refuge is resolved after the other
        state.add_army(_army(7, 1, ORIGIN, 12))
        bounds = MapBounds(state.board_width, state.board_height)
        if refuge not in neighbors(ORIGIN, bounds):
            state.leaders[12].location = state.armies[7].location = next(
                c for c in neighbors(refuge, bounds) if c != TARGET
            )
            state.add_province(ProvinceState(state.leaders[12].location, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))

        results = _run(
            state, _orders(10, 1, _lmove_phase("P0", TARGET)), _orders(12, 1, _lmove_phase("P0", refuge)), seed=seed
        )

        retreated = state.armies.get(2)
        if retreated is None or retreated.location != refuge:
            continue
        checked += 1
        assert [report.attacker_commanding_leader_ids for phase, report in _battles(results) if phase == "P0"] == [[10]]
        assert state.provinces[refuge].owner_kingdom_id == 1
    assert checked


def test_a_pursuit_that_catches_the_army_is_fought_at_the_end_of_the_phase():
    pursue = PlanPhase(label="P0", action=ActionCode.PURSUE, obj=20, extra=[0, -1])
    for seed in range(20):
        state = _attack_state()
        state.add_leader(_hero(20, 2, TARGET))
        state.add_army(_army(2, 2, TARGET, 20))
        results = _run(state, _orders(10, 1, pursue), _orders(20, 2, _wait_phase("P0")), seed=seed)
        if _battles(results):  # the catch-up is a Spy roll
            break

    phase, report = _battles(results)[0]
    assert phase == "P0" and report.attacker_commanding_leader_ids == [10]
    assert results[_position(results, 10)].result.combat_occurred


@pytest.mark.parametrize("attackers", [(10,), (10, 11)])  # a lone invader, and two who arrive together
def test_a_beaten_invader_with_no_armies_left_is_told_where_he_went(attackers):
    """User report, 2027-01-02: "the defenders ... drove them out of X" and nothing about where the Hero ended up."""

    state = _base_state()
    for number, (leader_id, origin) in enumerate(zip(attackers, (ORIGIN, ORIGIN2)), start=1):
        state.add_leader(_hero(leader_id, 1, origin, march=5))
        state.add_army(_army(number, 1, origin, leader_id, quality=Quality.GREEN))
    for army_id in range(30, 36):  # a garrison nobody can beat
        state.add_army(_army(army_id, 2, TARGET, quality=Quality.ELITE))

    results = _run(state, *(_orders(leader_id, 1, _lmove_phase("P0", TARGET)) for leader_id in attackers))

    ((_, report),) = _battles(results)
    assert not any(army.kingdom_id == 1 for army in state.armies.values())  # wiped out
    for leader_id, origin in zip(attackers, (ORIGIN, ORIGIN2)):
        assert state.leaders[leader_id].location == origin
        assert report.leader_retreat_destination_coord[leader_id] == origin
    assert sorted(report.leaders_retreated_alone) == list(attackers)
    told = _battle_retreat_sentences(state, report, {}, 1, random.Random(1), is_sea=False)
    assert len(told) == len(attackers)
    assert all("alone to" in sentence for sentence in told)
