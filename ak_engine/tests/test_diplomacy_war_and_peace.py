"""Neutral, war and alliance across turns, through real ``run_turn()`` calls (user request, 2026-12-17): every pair of
Kings starts Neutral and Neutral blocks a march into the other's land; an ordinary King's Break Treat only bites from the
next turn, an Evil/Undead King's at once; a war lasts turn after turn until a mutual Treat brings the two back to
Neutral; an alliance lasts until one of the two gives a Break Treat."""

from __future__ import annotations

import random

from test_turn_processor import BOARD_WIDTH, ORIGIN, TARGET, _lmove_phase

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.leader import Leader
from ak_engine.models.map import Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.parser.gw_world import DiplomaticRelation as R
from ak_engine.turn.combat import Quality
from ak_engine.turn.diplomacy import ensure_neutral_relations
from ak_engine.turn.turn_processor import TurnLeader, run_turn


def _world(attacker_alignment: Alignment = Alignment.GOOD) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, attacker_alignment, ORIGIN))
    state.add_kingdom(KingdomState(2, "Defendia", Race.HUMAN, Alignment.GOOD, TARGET))
    state.kingdoms[1].treasury = 1000  # the army is paid: an unpaid one may desert at random
    state.add_province(ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_leader(LeaderState(10, kingdom_id=1, name="General", location=ORIGIN))
    state.add_army(ArmyState(101, 1, ArmyType.LEGION, Quality.VETERAN, ORIGIN, commanded_by=10, movement_points=3))
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, TARGET))
    return state


def _march(state: GameState):
    """One whole turn in which the General of Attackia marches on Defendia (P0). Returns the P0 result."""

    plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": _lmove_phase("P0", TARGET)})])
    results = run_turn(
        [TurnLeader(Leader(leader_id=10, name="General", plan=plan), 1)],
        state,
        board_width=BOARD_WIDTH,
        rng=random.Random(4),
    )
    return next(r.result for r in results if r.phase_label == "P0" and r.leader_id == 10)


def _quiet_turn(state: GameState) -> None:
    run_turn([], state, board_width=BOARD_WIDTH, rng=random.Random(9))


def test_every_pair_without_a_relation_becomes_explicitly_neutral_and_the_others_are_left_alone():
    state = GameState()
    for kingdom_id in (1, 2, 3, 4):
        state.add_kingdom(KingdomState(kingdom_id, f"K{kingdom_id}", Race.HUMAN, Alignment.GOOD, ORIGIN))
    state.diplomatic_relations[frozenset({1, 2})] = R.ENEMY
    state.allied_kingdoms.add(frozenset({3, 4}))

    ensure_neutral_relations(state)

    assert state.diplomatic_relations[frozenset({1, 2})] is R.ENEMY
    assert frozenset({3, 4}) not in state.diplomatic_relations  # the Allies stay Allied (``allied_kingdoms``)
    assert state.diplomatic_relation(3, 4) is R.ALLIED
    for pair in ({1, 3}, {1, 4}, {2, 3}, {2, 4}):
        assert state.diplomatic_relations[frozenset(pair)] is R.NEUTRAL


def test_neutral_kings_do_not_fight_the_march_stays_put():
    state = _world()
    ensure_neutral_relations(state)

    result = _march(state)

    assert result.blocked_by_neutral_relations is True
    assert state.armies[101].location == ORIGIN
    assert state.provinces[TARGET].owner_kingdom_id == 2


def test_an_ordinary_kings_break_treat_does_not_let_him_invade_in_the_same_turn_but_the_war_starts_next_turn():
    state = _world()
    ensure_neutral_relations(state)
    state.break_treat_orders.add((1, 2))

    first = _march(state)

    assert first.blocked_by_neutral_relations is True  # this turn's combat still sees Neutral
    assert state.diplomatic_relation(1, 2) is R.ENEMY  # the war is declared at the end of the turn
    assert state.armies[101].location == ORIGIN

    state.armies[101].movement_points = 3
    second = _march(state)  # next turn the same march is an invasion

    assert second.blocked_by_neutral_relations is False
    assert second.battle_report is not None or state.armies[101].location == TARGET


def test_an_evil_kings_break_treat_lets_him_invade_in_the_very_same_turn():
    for alignment in (Alignment.EVIL, Alignment.UNDEAD):
        state = _world(alignment)
        ensure_neutral_relations(state)
        state.break_treat_orders.add((1, 2))

        result = _march(state)

        assert state.diplomatic_relation(1, 2) is R.ENEMY
        assert result.blocked_by_neutral_relations is False, alignment
        assert result.battle_report is not None or state.armies[101].location == TARGET, alignment


def test_a_war_lasts_turn_after_turn_until_a_mutual_treat_brings_the_two_back_to_neutral():
    state = _world()
    ensure_neutral_relations(state)
    state.break_treat_orders.add((1, 2))
    _quiet_turn(state)
    assert state.diplomatic_relation(1, 2) is R.ENEMY

    for _ in range(6):  # no orders at all: the war goes on
        _quiet_turn(state)
        assert state.diplomatic_relation(1, 2) is R.ENEMY
        assert not state.is_allied(1, 2)

    state.treat_permissions.add((1, 2))  # a lone Treat does not end a war
    _quiet_turn(state)
    assert state.diplomatic_relation(1, 2) is R.ENEMY

    state.treat_permissions.update({(1, 2), (2, 1)})  # the mutual one does: back to Neutral, not to Allied
    _quiet_turn(state)
    assert state.diplomatic_relation(1, 2) is R.NEUTRAL

    for _ in range(3):
        _quiet_turn(state)
        assert state.diplomatic_relation(1, 2) is R.NEUTRAL


def test_an_alliance_lasts_turn_after_turn_until_one_of_the_two_gives_a_break_treat():
    state = _world()
    ensure_neutral_relations(state)
    state.treat_permissions.update({(1, 2), (2, 1)})
    _quiet_turn(state)
    assert state.diplomatic_relation(1, 2) is R.ALLIED

    for _ in range(6):
        _quiet_turn(state)
        assert state.diplomatic_relation(1, 2) is R.ALLIED
        assert state.is_allied(1, 2)

    state.break_treat_orders.add((2, 1))  # the OTHER King may be the one who breaks it
    _quiet_turn(state)
    assert state.diplomatic_relation(1, 2) is R.NEUTRAL
    assert not state.is_allied(1, 2)

    for _ in range(3):
        _quiet_turn(state)
        assert state.diplomatic_relation(1, 2) is R.NEUTRAL
