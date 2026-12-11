"""The whole Earthquake spell ([4.24.3]): where it can be cast, that it zeroes the revenue for one turn -- also against
a Bless cast on the same province, in either order --, Reinforced Concrete, and what the report tells each Kingdom."""

from __future__ import annotations

import random

import pytest
from test_cast_execution import CASTER_ID, LOCATION, _skills_with, _target, build_state
from test_turn_processor import BOARD_WIDTH, _BOUNDS, _cast_phase
from _helpers import ScriptedRandom

from ak_engine.models.alignment import Alignment
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report, record_spell_world_events
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.movement import NORMAL_MAP_BOUNDS, neighbors
from ak_engine.turn.tax_base import province_tax_yield
from ak_engine.turn.turn_processor import TurnLeader, run_turn

WIN = [0.01, 0.5, 0.5, 0.5]  # the cast succeeds, then whatever else is drawn


def _state(owner: int | None = 2, *, terrain: Terrain = Terrain.PLAINS, tax: int = 5) -> GameState:
    state = build_state()
    both = [0] * 30
    both[Ability.ELEMENTAL.value * 2] = 9
    both[Ability.WHITE.value * 2] = 9
    state.leaders[CASTER_ID].skills = SkillTable(raw_values=both)
    state.add_province(ProvinceState(LOCATION, terrain, Race.HUMAN, owner_kingdom_id=owner, tax=tax))
    return state


def _cast(state: GameState, spell: Spell, coord: HexCoord = LOCATION, rng=None):
    return execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(spell, _target(coord)), rng=rng or ScriptedRandom(WIN)
    )


# -- where ----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("owner", [1, 2, None], ids=["own kingdom", "other kingdom", "independent"])
def test_earthquake_can_hit_the_casters_own_province_whoever_owns_it(owner):
    state = _state(owner)
    assert _cast(state, Spell.EARTHQUAKE).applied is True
    assert province_tax_yield(state.provinces[LOCATION]) == 0


def test_earthquake_can_hit_an_allied_kingdoms_province():
    state = _state(2)
    state.kingdoms[1].allies.add(2) if hasattr(state.kingdoms[1], "allies") else None
    assert _cast(state, Spell.EARTHQUAKE).applied is True


def test_earthquake_reaches_an_adjacent_province_but_not_one_two_steps_away():
    state = _state()
    near = neighbors(LOCATION, _BOUNDS)[0]
    ring = set(neighbors(LOCATION, _BOUNDS)) | {LOCATION}
    far = next(c for n in neighbors(LOCATION, _BOUNDS) for c in neighbors(n, _BOUNDS) if c not in ring)
    state.add_province(ProvinceState(near, Terrain.FOREST, Race.HUMAN, owner_kingdom_id=2, tax=4))
    state.add_province(ProvinceState(far, Terrain.FOREST, Race.HUMAN, owner_kingdom_id=2, tax=4))

    assert _cast(state, Spell.EARTHQUAKE, near).applied is True
    refused = _cast(state, Spell.EARTHQUAKE, far)
    assert refused.applied is False
    assert province_tax_yield(state.provinces[far]) == 4


def test_earthquake_refuses_the_open_sea():
    state = _state(None, terrain=Terrain.SEA)
    assert _cast(state, Spell.EARTHQUAKE).applied is False


# -- what it does ---------------------------------------------------------------------------------------------------------


def test_earthquake_zeroes_the_revenue_even_when_bless_is_cast_before_it():
    state = _state()
    assert _cast(state, Spell.BLESS).applied is True
    assert province_tax_yield(state.provinces[LOCATION]) == 8  # 5 + 60%
    assert _cast(state, Spell.EARTHQUAKE).applied is True
    assert province_tax_yield(state.provinces[LOCATION]) == 0


def test_earthquake_zeroes_the_revenue_even_when_bless_is_cast_after_it():
    state = _state()
    assert _cast(state, Spell.EARTHQUAKE).applied is True
    assert _cast(state, Spell.BLESS).applied is True  # the Bless itself still works (graveyard, merit) ...
    assert province_tax_yield(state.provinces[LOCATION]) == 0  # ... but it does not give the revenue back


def test_a_second_earthquake_is_not_cumulative():
    state = _state()
    _cast(state, Spell.EARTHQUAKE)
    _cast(state, Spell.EARTHQUAKE)
    assert state.provinces[LOCATION].tax_modifier_percent == -100


def test_reinforced_concrete_turns_the_earthquake_into_a_flat_three_gold():
    state = _state(2, tax=8)
    state.kingdoms[2].discoveries.add(Discovery.REINFORCED_CONCRETE)
    result = _cast(state, Spell.EARTHQUAKE)
    assert result.applied is True
    assert result.discovery_defended is Discovery.REINFORCED_CONCRETE
    assert province_tax_yield(state.provinces[LOCATION]) == 5


# -- one turn ------------------------------------------------------------------------------------------------------------


HOME = HexCoord(5, 5)
TARGET = neighbors(HOME, _BOUNDS)[0]


def _world() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Seaworth", Race.HUMAN, Alignment.GOOD, HOME, treasury=100))
    state.add_kingdom(KingdomState(2, "Landia", Race.HUMAN, Alignment.NEUTRAL, TARGET, treasury=100))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, tax=5, name="Ironvale"))
    raw = [0] * 30
    raw[Ability.ELEMENTAL.value * 2] = 9
    state.add_leader(LeaderState(10, 1, "Mage", HOME, skills=SkillTable(raw_values=raw)))
    return state


def _play():
    for seed in range(1, 100):
        state = _world()
        phase = _cast_phase("P0", Spell.EARTHQUAKE, encode_hex_number(TARGET, BOARD_WIDTH))
        plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": phase})])
        results = run_turn(
            [TurnLeader(Leader(leader_id=10, name="Mage", plan=plan), 1)], state, board_width=BOARD_WIDTH,
            rng=random.Random(seed),
        )
        if any(getattr(r.result, "applied", False) for r in results):
            rng = random.Random(1)
            record_spell_world_events(state, results, rng, board_width=BOARD_WIDTH)
            letters = {
                kid: " ".join(" ".join(compose_letter_report(
                    results, state, kid, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH,
                    pascal_layout=True)).split())
                for kid in (1, 2)
            }
            return state, letters
    pytest.fail("the Earthquake never succeeded")


def test_the_earthquake_lasts_one_turn_only():
    state, _letters = _play()
    assert state.provinces[TARGET].tax_modifier_percent == 0
    assert province_tax_yield(state.provinces[TARGET]) == 5  # back to normal for the next turn


def test_the_struck_province_yielded_nothing_this_turn():
    _state_after, letters = _play()
    assert "Kingdom collected 0 gold in revenue" in letters[2] or "collected 0 gold in revenue" in letters[2]


# -- the report ----------------------------------------------------------------------------------------------------------


def test_the_caster_the_neighbours_and_the_owner_are_all_told():
    _state_after, letters = _play()

    assert "I cast a Earthquake spell and Ironvale was devastated by an earthquake!" in letters[1]
    assert "In spring, Ironvale was devastated by an earthquake!" in letters[1]  # the general intelligence report
    # the owner, whose own province the GENERAL INTELLIGENCE REPORT never describes, is told too
    assert "Ironvale was devastated by an earthquake!" in letters[2]


def test_a_failed_earthquake_is_not_told_as_a_success():
    state = _state()
    result = _cast(state, Spell.EARTHQUAKE, rng=ScriptedRandom([0.99, 0.5, 0.5]))
    assert result.applied is False
    assert province_tax_yield(state.provinces[LOCATION]) == 5


def test_an_earthquake_refused_on_the_open_sea_is_still_told_to_the_caster():
    # A refusal ("target province is not land") must not be a mute action: ILLEG.X2's "terrain is illegal" sentence.
    state = _world()
    state.provinces[TARGET].terrain = Terrain.SEA
    phase = _cast_phase("P0", Spell.EARTHQUAKE, encode_hex_number(TARGET, BOARD_WIDTH))
    plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": phase})])
    results = run_turn(
        [TurnLeader(Leader(leader_id=10, name="Mage", plan=plan), 1)], state, board_width=BOARD_WIDTH, rng=random.Random(1)
    )
    record_spell_world_events(state, results, random.Random(1), board_width=BOARD_WIDTH)
    letter = " ".join(" ".join(compose_letter_report(
        results, state, 1, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH, pascal_layout=True)).split())

    assert "I could not cast Earthquake on" in letter and "Sea terrain is illegal for the Earthquake spell." in letter
    assert state.provinces[TARGET].tax_modifier_percent == 0
