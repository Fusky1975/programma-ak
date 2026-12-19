"""Practising together across Kingdoms: allowed for the same Kingdom, Allies and Neutrals, never for Kings at war
(user ruling 2026-12-19: why would a hero teach a Talent to an enemy hero?)."""

from __future__ import annotations

import random

import pytest
from test_turn_processor import BOARD_WIDTH, ORIGIN, _practice_phase, _skills_with

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import ArmyState, DiplomaticRelation, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.turn.combat import Quality
from ak_engine.turn.diplomacy import set_relation
from ak_engine.turn.turn_processor import TurnLeader, run_turn

ABILITY = Ability.TACTICAL


def _state(*kingdom_ids: int) -> GameState:
    state = GameState()
    state.turn_number = 3
    for kingdom_id in kingdom_ids:
        state.add_kingdom(KingdomState(kingdom_id, f"K{kingdom_id}", Race.HUMAN, Alignment.NEUTRAL, HexCoord(9, 9)))
    state.add_province(ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=kingdom_ids[0]))
    return state


def _add_practicer(state: GameState, leader_id: int, kingdom_id: int | None, skill: int) -> TurnLeader:
    state.add_leader(LeaderState(leader_id, kingdom_id, f"L{leader_id}", ORIGIN, skills=_skills_with(ABILITY, skill, 5)))
    plan = ActionPlan(leader_id, [PlanSegment(0, 0, (), {"P0": _practice_phase("P0", ABILITY)})])
    return TurnLeader(Leader(leader_id, f"L{leader_id}", plan), kingdom_id or 0)


def _run(state: GameState, leaders: list[TurnLeader], seed: int):
    return run_turn(leaders, state, board_width=BOARD_WIDTH, rng=random.Random(seed))


def _pair(relation: DiplomaticRelation | None, same_kingdom: bool = False) -> tuple[GameState, list[TurnLeader]]:
    state = _state(1, 2)
    if relation is not None:
        set_relation(state, 1, 2, relation)
    teacher = _add_practicer(state, 10, 1, 5)
    pupil = _add_practicer(state, 20, 1 if same_kingdom else 2, 1)
    return state, [teacher, pupil]


def _pupil_skill(state: GameState) -> int:
    return state.leaders[20].skills.pair_for_ability(ABILITY)[0]


@pytest.mark.parametrize(
    "relation", [DiplomaticRelation.ALLIED, DiplomaticRelation.NEUTRAL, None], ids=["allied", "neutral", "no-relation"]
)
def test_characters_of_allied_or_neutral_kingdoms_tutor_each_other(relation):
    state, leaders = _pair(relation)

    _run(state, leaders, seed=1)

    assert _pupil_skill(state) == 2  # the weaker one is tutored up one level


def test_characters_of_the_same_kingdom_tutor_each_other():
    state, leaders = _pair(None, same_kingdom=True)

    _run(state, leaders, seed=1)

    assert _pupil_skill(state) == 2


def test_characters_of_kingdoms_at_war_do_not_tutor_each_other():
    state, leaders = _pair(DiplomaticRelation.ENEMY)

    results = _run(state, leaders, seed=1)

    assert _pupil_skill(state) == 1  # no tutor: each practises alone
    assert all(r.result.teacher_id is None for r in results if hasattr(r.result, "teacher_id"))


def _armies_after(relation: DiplomaticRelation, seed: int) -> Quality | None:
    """The quality of King 2's Average Legion after one turn of both Kings practising Tactics beside a Veteran of King 1."""

    state, leaders = _pair(relation)
    for kingdom in state.kingdoms.values():
        kingdom.treasury = 500  # keeps the armies paid, so none is disbanded at the end of the turn
    state.add_army(ArmyState(101, 1, ArmyType.LEGION, Quality.VETERAN, ORIGIN, commanded_by=10))
    state.add_army(ArmyState(201, 2, ArmyType.LEGION, Quality.AVERAGE, ORIGIN, commanded_by=20))
    _run(state, leaders, seed=seed)
    army = state.armies.get(201)
    return army.quality if army is not None else None


def test_armies_of_kingdoms_at_war_are_not_trained_together():
    assert {_armies_after(DiplomaticRelation.ENEMY, seed) for seed in range(30)} == {Quality.AVERAGE}


def test_armies_of_allied_kingdoms_are_trained_together():
    assert any(_armies_after(DiplomaticRelation.ALLIED, seed) == Quality.VETERAN for seed in range(300))


def test_an_enemy_does_not_split_the_friends_who_practise_together():
    """Kings 1 and 2 are Allies, King 3 is at war with both: 1 tutors 2, and 3 practises alone."""

    state = _state(1, 2, 3)
    set_relation(state, 1, 2, DiplomaticRelation.ALLIED)
    set_relation(state, 1, 3, DiplomaticRelation.ENEMY)
    set_relation(state, 2, 3, DiplomaticRelation.ENEMY)
    leaders = [_add_practicer(state, 10, 1, 5), _add_practicer(state, 20, 2, 1), _add_practicer(state, 30, 3, 1)]

    _run(state, leaders, seed=1)

    assert _pupil_skill(state) == 2
    assert state.leaders[30].skills.pair_for_ability(ABILITY)[0] == 1


def test_an_independent_hero_practises_with_anybody():
    state = _state(1)
    leaders = [_add_practicer(state, 10, 1, 5), _add_practicer(state, 20, None, 1)]

    _run(state, leaders, seed=1)

    assert _pupil_skill(state) == 2
