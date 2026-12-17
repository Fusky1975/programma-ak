"""The March talent end to end (user request, 2026-12-17): the MARCH TABLE's extra moves by level and base speed ([4.12]),
Eagles and Dragons unaffected, experience for a land move, and the level-5 announcement in the report."""

from __future__ import annotations

import random

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ARMY_TABLE, ArmyType
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.models.plan import PlanPhase
from ak_engine.models.enums import ActionCode
from ak_engine.turn.combat import Quality
from ak_engine.turn.move_execution import execute_move
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.turn_processor import TurnLeader, run_turn

WIDTH = 24  # wide enough that the shortest way to the far end is east, never round the sphere
ROW = [HexCoord(x, 1) for x in range(0, 9)]


def _skills(march_level: int) -> SkillTable:
    raw = [0] * 30
    raw[Ability.MARCH.value * 2] = march_level
    raw[Ability.MARCH.value * 2 + 1] = 9
    return SkillTable(raw_values=raw)


def _world(march_level: int, army_type: ArmyType) -> GameState:
    state = GameState()
    state.board_width = WIDTH
    state.board_height = 10
    state.add_kingdom(KingdomState(1, "Marchia", Race.HUMAN, Alignment.GOOD, ROW[0]))
    for coord in ROW:
        state.add_province(ProvinceState(coord, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_leader(LeaderState(10, 1, "General", ROW[0], skills=_skills(march_level)))
    speed = ARMY_TABLE[army_type].speed
    state.add_army(ArmyState(101, 1, army_type, Quality.AVERAGE, ROW[0], commanded_by=10, movement_points=speed))
    return state


def _march(state: GameState, seed: int = 3):
    plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": PlanPhase(label="P0", action=ActionCode.LMOVE, obj=encode_hex_number(ROW[-1], WIDTH), extra=[0])})])
    return run_turn(
        [TurnLeader(Leader(leader_id=10, name="General", plan=plan), 1)],
        state,
        board_width=WIDTH,
        rng=random.Random(seed),
    )


def _movement_pool(level: int, army_type: ArmyType) -> int:
    """The movement points the army has for the turn once its commander's March has been counted: one hop of a Move spends
    one, and what is left is still there (a Move goes on hop by hop through the turn's five phases)."""

    state = _world(level, army_type)
    result = execute_move(
        state, 1, [101], ROW[-1], leader_id=10, march_skill_level=level, auto_board=True, enforce_transport_legality=True
    )
    return result.movement_points_spent + state.armies[101].movement_points


# [4.12] MARCH TABLE: extra moves for speed 1-2 / speed 3+, by ability level 0-4 (level 5 uses the level-4 row).
SLOW_EXTRA = (0, 0, 1, 1, 2, 2)
FAST_EXTRA = (0, 1, 1, 2, 2, 2)


@pytest.mark.parametrize("level", range(6))
def test_slow_infantry_gets_the_slow_column_of_the_march_table(level):
    speed = ARMY_TABLE[ArmyType.BOWMEN].speed
    assert speed <= 2
    assert _movement_pool(level, ArmyType.BOWMEN) == speed + SLOW_EXTRA[level]


@pytest.mark.parametrize("level", range(6))
def test_fast_cavalry_gets_the_fast_column_of_the_march_table(level):
    speed = ARMY_TABLE[ArmyType.LT_CAVALRY].speed
    assert speed >= 3
    assert _movement_pool(level, ArmyType.LT_CAVALRY) == speed + FAST_EXTRA[level]


def test_eagles_and_dragons_are_not_helped_by_the_march_talent():
    for army_type in (ArmyType.DRAGON_WING, ArmyType.EAGLE_WING):
        assert _movement_pool(0, army_type) == _movement_pool(4, army_type), army_type


def test_march_level_five_is_told_with_the_originals_words_and_grants_march_through_floods():
    """A land move earns March experience; reaching level 5 announces it ("Congratulations! ... level 5 in Marches"), the
    SAL.X2 note (the March Table's level-4 row from then on) and the first Advanced Ability (MARCH THROUGH FLOODS)."""

    told = ""
    for seed in range(1, 300):
        state = _world(4, ArmyType.BOWMEN)
        state.leaders[10].experience_credit = 99  # about to rise
        results = _march(state, seed)
        if state.leaders[10].skills.pair_for_ability(Ability.MARCH)[0] >= 5:
            told = " ".join(
                " ".join(
                    compose_letter_report(
                        results, state, 1, random.Random(1), ability_names=ABILITY_NAME, board_width=WIDTH, pascal_layout=True
                    )
                ).split()
            )
            break
    assert told, "the March level never rose"
    assert "level 5 in Marches" in told
    assert 'the "Ability Level 4" on the March Table is used' in told
    assert "MARCH THROUGH FLOODS" in told


def test_an_army_that_passes_to_a_general_with_a_higher_march_gets_the_higher_ability():
    """[4.1.2]: "Se un'unità comincia il suo movimento agli ordini di un generale e poi passa sotto il comando di un altro con
    abilità di Marcia maggiore, l'unità gode della maggiore abilità di quest'ultimo": only the difference is added."""

    state = _world(1, ArmyType.LT_CAVALRY)
    state.add_leader(LeaderState(11, 1, "Better General", ROW[1], skills=_skills(3)))
    speed = ARMY_TABLE[ArmyType.LT_CAVALRY].speed
    first = execute_move(state, 1, [101], ROW[-1], leader_id=10, march_skill_level=1, auto_board=True)
    army = state.armies[101]
    assert first.movement_points_spent + army.movement_points == speed + 1  # level 1, fast column: +1

    army.commanded_by = 11
    pool_before = army.movement_points
    execute_move(state, 1, [101], ROW[-1], leader_id=11, march_skill_level=3, auto_board=True)

    # level 3, fast column: +2 in all, so one more than the level-1 general gave (one point is spent by the hop itself)
    assert army.movement_points == pool_before + 1 - 1
