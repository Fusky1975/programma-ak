"""Armies of the same Kingdom, or of allied Kingdoms, attacking one province in the same phase ([7.8], [8.1])."""

from __future__ import annotations

import random
from unittest.mock import patch

import pytest

from ak_engine.models.enums import Ability
from ak_engine.models.game_state import DiplomaticRelation
from ak_engine.report.turn_report import compose_letter_report, record_battle_narratives, record_battle_world_events
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.turn.turn_processor import MultiAttackerMoveResult, TurnLeader, run_turn

from test_turn_processor import (
    BOARD_WIDTH, ORIGIN, ORIGIN2, TARGET, Alignment, ArmyState, ArmyType, HexCoord, KingdomState, LeaderState, Quality,
    Race, _base_state, _leader_with_phase, _lmove_phase,
)


def _state(relation: DiplomaticRelation):
    state = _base_state()
    state.add_kingdom(KingdomState(3, "Borland", Race.HUMAN, Alignment.GOOD, HexCoord(9, 0)))
    state.diplomatic_relations[frozenset({1, 3})] = relation
    if relation is DiplomaticRelation.ALLIED:
        state.allied_kingdoms.add(frozenset({1, 3}))
    for leader_id, kingdom_id, name, origin in ((5, 1, "Borin", ORIGIN), (10, 1, "Aldric", ORIGIN), (20, 3, "Borka", ORIGIN2)):
        state.add_leader(LeaderState(leader_id, kingdom_id, name, origin, is_king=leader_id != 5))
    for army_id, kingdom_id, leader_id, origin in ((101, 1, 5, ORIGIN), (102, 1, 10, ORIGIN), (103, 1, 10, ORIGIN), (104, 3, 20, ORIGIN2)):
        state.add_army(ArmyState(army_id, kingdom_id, ArmyType.HVY_CAVALRY, Quality.ELITE, origin, movement_points=5, commanded_by=leader_id))
    return state


def _run(state, *, unite: bool):
    orders = [
        TurnLeader(_leader_with_phase(leader_id, state.leaders[leader_id].name, "P0", _lmove_phase("P0", TARGET)), state.leaders[leader_id].kingdom_id)
        for leader_id in (5, 10, 20)
    ]
    with (
        patch("ak_engine.turn.multiple_contingents.roll_unite_for_battle", lambda *args, **kwargs: unite),
        patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *args, **kwargs: None),
        patch("ak_engine.turn.turn_processor._replenish_turn_scoped_state"),
    ):
        return run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))


def _action_report(state, results, kingdom_id):
    lines = compose_letter_report(
        results, state, kingdom_id, random.Random(3), board_width=BOARD_WIDTH, pascal_layout=True,
        ability_names={a: a.name.title() for a in Ability},
    )
    return " ".join(" ".join(lines).split()).split("LETTER REPORTS")[0]


def test_every_kingdom_that_attacked_is_told_the_battle():
    state = _state(DiplomaticRelation.ALLIED)
    results = _run(state, unite=True)
    record_battle_world_events(state, results, random.Random(2))
    record_battle_narratives(state, results, random.Random(2))

    for kingdom_id in (1, 3):
        report = _action_report(state, results, kingdom_id)
        assert report.count("ATTACKING ARMY") == 1, kingdom_id
    # the King's report has it even if a Hero of his was the first of the movers
    assert [(b.attacker_kingdom_id, b.leader_id) for b in state.battle_blocks] == [(1, 10), (3, 20)]
    # as part of the battle the ally reads it of the enemy, not the news a stranger gets
    paragraph = next(e for e in state.world_events if e.involved_view == "hide")
    assert 3 in paragraph.involved_kingdom_ids


def test_a_friendly_group_that_did_not_unite_walks_into_the_province_the_first_one_took():
    state = _state(DiplomaticRelation.ALLIED)
    results = _run(state, unite=False)

    assert state.provinces[TARGET].owner_kingdom_id == 1
    assert {army.location for army in state.armies.values() if army.kingdom_id != 2} == {TARGET}
    assert {state.leaders[i].location for i in (5, 10, 20)} == {TARGET}
    fighter, *later = [r.result for r in results if isinstance(r.result, MultiAttackerMoveResult)]
    assert fighter.battle.fought and fighter.movement_points_spent == 2
    assert [(r.moved, r.movement_points_spent) for r in later] == [(True, 1), (True, 1)]  # no battle, no extra point


@pytest.mark.parametrize("unite", [False, True])
def test_a_neutral_group_does_not_fight_the_one_that_got_there_first(unite):
    state = _state(DiplomaticRelation.NEUTRAL)
    results = _run(state, unite=unite)

    assert state.provinces[TARGET].owner_kingdom_id == 1
    assert state.armies[104].location == ORIGIN2 and state.armies[104].movement_points == 5
    (borka,) = [r.result for r in results if r.leader_id == 20 and isinstance(r, PhaseDispatchResult)]
    assert borka.blocked_by_neutral_relations and not isinstance(borka, MultiAttackerMoveResult)


def test_an_ally_fighting_among_the_defenders_is_told_the_battle_too():
    state = _state(DiplomaticRelation.ENEMY)
    state.diplomatic_relations[frozenset({2, 3})] = DiplomaticRelation.ALLIED
    state.allied_kingdoms.add(frozenset({2, 3}))
    state.armies[104].location = state.leaders[20].location = TARGET
    orders = [TurnLeader(_leader_with_phase(10, "Aldric", "P0", _lmove_phase("P0", TARGET)), 1)]
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *args, **kwargs: None):
        results = run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))
    record_battle_world_events(state, results, random.Random(2))
    record_battle_narratives(state, results, random.Random(2))

    assert "DEFENDING ARMY" in _action_report(state, results, 3)
