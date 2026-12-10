"""The whole Bless spell ([4.21.3] + the later addendum): +60% revenue for one turn on any province, not cumulative, and the
chance (10% + 10% per level of White Magic of the caster) to destroy the dead armies of that province's graveyard, with
what the report tells."""

from __future__ import annotations

import random

import pytest
from test_cast_execution import CASTER_ID, LOCATION, _target, build_state
from test_turn_processor import BOARD_WIDTH, _BOUNDS, _cast_phase
from _helpers import ScriptedRandom

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import GameState, GraveyardEntry, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report, record_spell_world_events, render_bless_graveyard_outcome
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.combat import Quality
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.movement import neighbors
from ak_engine.turn.tax_base import province_tax_yield
from ak_engine.turn.turn_processor import TurnLeader, run_turn


def _state(white_level: int, *, owner: int | None = 2, tax: int = 5) -> GameState:
    state = build_state()
    raw = [0] * 30
    raw[Ability.WHITE.value * 2] = white_level
    state.leaders[CASTER_ID].skills = SkillTable(raw_values=raw)
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=owner, tax=tax))
    state.battle_graveyard[LOCATION] = [
        GraveyardEntry(ArmyType.LEGION, Quality.AVERAGE, kingdom_id=2, army_id=48),
        GraveyardEntry(ArmyType.BOWMEN, Quality.VETERAN, kingdom_id=1, army_id=216),
    ]
    return state


def _bless(state: GameState, cleanup_draw: float):
    # the first draw is the cast's own success roll (0.01 always passes), the second the graveyard roll
    return execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.BLESS, _target(LOCATION)),
        rng=ScriptedRandom([0.01, cleanup_draw, 0.5, 0.5]),
    )


# -- the 10% + 10% per level of White Magic -------------------------------------------------------------------------------


@pytest.mark.parametrize("level", [1, 2, 3, 4])
def test_the_graveyard_chance_is_ten_percent_plus_ten_per_level_of_white_magic(level):
    chance = 0.10 + 0.10 * level

    just_inside = _state(level)
    assert _bless(just_inside, chance - 0.001).bless_graveyard_cleared == [ArmyType.LEGION, ArmyType.BOWMEN]
    assert LOCATION not in just_inside.battle_graveyard

    just_outside = _state(level)
    assert _bless(just_outside, chance + 0.001).bless_graveyard_cleared == []
    assert len(just_outside.battle_graveyard[LOCATION]) == 2


def test_the_graveyard_roll_is_independent_of_the_revenue_bonus():
    state = _state(1)
    result = _bless(state, 0.99)  # the graveyard roll misses ...

    assert result.applied is True
    assert state.provinces[LOCATION].tax_modifier_percent == 60  # ... the revenue bonus is there all the same
    assert province_tax_yield(state.provinces[LOCATION]) == 8


def test_bless_destroys_every_dead_army_of_the_province_even_those_fallen_this_very_turn():
    state = _state(1)
    state.turn_number = 7
    state.battle_graveyard[LOCATION].append(
        GraveyardEntry(ArmyType.CHARIOTS, Quality.AVERAGE, kingdom_id=2, death_turn=7, army_id=227)
    )

    result = _bless(state, 0.05)

    assert result.bless_graveyard_cleared_ids == [48, 216, 227]


def test_a_wand_of_bless_uses_the_wands_level_for_the_graveyard_chance():
    state = _state(0)  # the caster has no White Magic himself: only a wand can cast it
    request = CastRequest(Spell.BLESS, _target(LOCATION))

    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=request, rng=ScriptedRandom([0.25]), wand_skill_level=2
    )

    assert result.applied is True and len(result.bless_graveyard_cleared) == 2  # 25% < 10% + 2 x 10%


def test_bless_only_touches_the_graveyard_of_the_blessed_province():
    state = _state(1)
    other = HexCoord(9, 9)
    state.battle_graveyard[other] = [GraveyardEntry(ArmyType.LEGION, Quality.AVERAGE, kingdom_id=2)]

    _bless(state, 0.05)

    assert len(state.battle_graveyard[other]) == 1


def test_a_second_bless_is_not_cumulative():
    state = _state(1)
    _bless(state, 0.99)
    _bless(state, 0.99)
    assert state.provinces[LOCATION].tax_modifier_percent == 60


# -- the report -----------------------------------------------------------------------------------------------------------


def test_the_destroyed_dead_armies_are_named_by_their_order_numbers_like_the_real_reports():
    text = render_bless_graveyard_outcome(
        "Ngara", [ArmyType.CHARIOTS, ArmyType.AXEMEN, ArmyType.LT_CAVALRY], ScriptedRandom([]), army_ids=[48, 216, 227]
    )
    assert text == (
        "The skeletal remains of the 48th Chariots, the 216th Axemen and the 227th Light Cavalry "
        "were Blessed and permanently destroyed."
    )


HOME = HexCoord(5, 5)
TARGET = neighbors(HOME, _BOUNDS)[0]


def _world(owner: int | None = 2) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Seaworth", Race.HUMAN, Alignment.GOOD, HOME, treasury=100))
    state.add_kingdom(KingdomState(2, "Landia", Race.HUMAN, Alignment.NEUTRAL, TARGET, treasury=100))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=owner, tax=5, name="Ironvale"))
    raw = [0] * 30
    raw[Ability.WHITE.value * 2] = 9
    state.add_leader(LeaderState(10, 1, "Priest", HOME, skills=SkillTable(raw_values=raw)))
    state.battle_graveyard[TARGET] = [GraveyardEntry(ArmyType.LEGION, Quality.AVERAGE, kingdom_id=2, death_turn=1, army_id=48)]
    state.turn_number = 5
    return state


def _play(owner: int | None = 2):
    for seed in range(1, 100):
        state = _world(owner)
        phase = _cast_phase("P0", Spell.BLESS, encode_hex_number(TARGET, BOARD_WIDTH))
        plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": phase})])
        results = run_turn(
            [TurnLeader(Leader(leader_id=10, name="Priest", plan=plan), 1)], state, board_width=BOARD_WIDTH,
            rng=random.Random(seed),
        )
        if any(getattr(r.result, "applied", False) for r in results):
            record_spell_world_events(state, results, random.Random(1), board_width=BOARD_WIDTH)
            kingdoms = (1, 2)
            letters = {
                kid: " ".join(" ".join(compose_letter_report(
                    results, state, kid, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH,
                    pascal_layout=True)).split())
                for kid in kingdoms
            }
            return state, letters
    pytest.fail("the Bless never succeeded")


def test_the_bless_lasts_one_turn_only():
    state, _letters = _play()
    assert state.provinces[TARGET].tax_modifier_percent == 0


def test_the_caster_is_told_what_the_bless_did_to_the_graveyard():
    state, letters = _play()
    assert "Ironvale was magically blessed and prospered." in letters[1]
    told_destroyed = "The skeletal remains of the 48th Legion were Blessed and permanently destroyed." in letters[1]
    told_no_armies = "The Bless affected no armies in Ironvale." in letters[1]
    assert told_destroyed != told_no_armies  # exactly one of the two, whichever way the roll went
    assert (TARGET in state.battle_graveyard) is told_no_armies


def test_the_owner_of_a_blessed_province_is_told_too():
    _state_after, letters = _play(owner=2)
    assert "Ironvale was magically blessed and prospered." in letters[2]


def test_a_bless_on_the_casters_own_province_is_not_told_twice():
    _state_after, letters = _play(owner=1)
    assert letters[1].count("Ironvale was magically blessed and prospered.") == 1


def test_a_bless_that_fails_is_told_as_a_failure_and_changes_nothing():
    for seed in range(1, 200):
        state = _world()
        phase = _cast_phase("P0", Spell.BLESS, encode_hex_number(TARGET, BOARD_WIDTH))
        plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": phase})])
        results = run_turn(
            [TurnLeader(Leader(leader_id=10, name="Priest", plan=plan), 1)], state, board_width=BOARD_WIDTH,
            rng=random.Random(seed),
        )
        if not any(getattr(r.result, "applied", True) for r in results if hasattr(r.result, "request")):
            record_spell_world_events(state, results, random.Random(1), board_width=BOARD_WIDTH)
            owner_letter = " ".join(" ".join(compose_letter_report(
                results, state, 2, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH,
                pascal_layout=True)).split())
            caster_letter = " ".join(" ".join(compose_letter_report(
                results, state, 1, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH,
                pascal_layout=True)).split())
            assert "Bless" in caster_letter and "blessed and prospered" not in caster_letter
            assert "blessed and prospered" not in owner_letter
            assert len(state.battle_graveyard[TARGET]) == 1
            return
    pytest.fail("the Bless never failed")


@pytest.mark.parametrize(
    "spell, sentence",
    [
        (Spell.BLESS, "Ironvale was magically blessed and prospered."),
        (Spell.EARTHQUAKE, "Ironvale was devastated by an earthquake!"),
        (Spell.FLOOD, "Ironvale was magically flooded."),
    ],
)
def test_a_province_spell_cast_with_a_wand_is_told_to_the_owner_and_the_neighbours_like_a_direct_cast(spell, sentence):
    from ak_engine.models.enums import ActionCode
    from ak_engine.turn.cast_execution import CastExecutionResult
    from ak_engine.turn.plan_dispatch import PhaseDispatchResult
    from ak_engine.turn.use_mi_execution import UseMIExecutionResult

    state = _world(owner=2)
    cast = CastExecutionResult(CastRequest(spell, encode_hex_number(TARGET, BOARD_WIDTH)), applied=True)
    entry = PhaseDispatchResult(10, 0, "P0", ActionCode.USE_MI, UseMIExecutionResult(applied=True, cast_result=cast), None)

    record_spell_world_events(state, [entry], random.Random(1), board_width=BOARD_WIDTH)

    assert any(sentence in line for line in state.own_province_spell_notices_by_kingdom.get(2, []))
    told_to_all = [line for event in state.world_events for line in event.lines if sentence in line]
    assert bool(told_to_all) is (spell is not Spell.BLESS)  # Bless is not commonly known (`S_Admin`): no general news
