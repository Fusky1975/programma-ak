"""Plague and Tornado wipe out the defenders of an independent province: it can then be taken without a fight, and the
report says so (CONQ.X: "conquered ... without any major battles") besides the spell's own sentences."""

from __future__ import annotations

import random

import pytest
from test_cast_execution import _skills_with
from test_turn_processor import BOARD_WIDTH, _BOUNDS, _cast_phase, _lmove_phase

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report, record_battle_narratives
from ak_engine.turn.combat import Quality
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.movement import neighbors
from ak_engine.turn.turn_processor import TurnLeader, run_turn

HOME = HexCoord(5, 5)
TARGET = neighbors(HOME, _BOUNDS)[0]


def _world(spell_ability: Ability) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Seaworth", Race.HUMAN, Alignment.GOOD, HOME, treasury=100))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=None, tax=5, name="Ironvale"))
    state.add_leader(LeaderState(10, 1, "Mage", HOME, skills=_skills_with(spell_ability, 10)))
    state.add_leader(LeaderState(11, 1, "Captain", HOME))
    state.add_army(ArmyState(1, 1, ArmyType.LEGION, Quality.AVERAGE, HOME, commanded_by=11, movement_points=3))
    for army_id in (50, 51):
        state.add_army(ArmyState(army_id, None, ArmyType.BOWMEN, Quality.AVERAGE, TARGET, movement_points=3))
    return state


def _leader(leader_id: int, name: str, label: str, phase) -> TurnLeader:
    plan = ActionPlan(leader_id=leader_id, segments=[PlanSegment(0, 0, (), {label: phase})])
    return TurnLeader(Leader(leader_id=leader_id, name=name, plan=plan), 1)


def _play(spell: Spell, ability: Ability):
    # The cast itself can fail ("bungled"): take the first seed where it works, deterministic.
    for seed in range(1, 80):
        state = _world(ability)
        cast = _cast_phase("P0", spell, encode_hex_number(TARGET, BOARD_WIDTH))
        results = run_turn(
            [_leader(10, "Mage", "P0", cast), _leader(11, "Captain", "P1", _lmove_phase("P1", TARGET))],
            state, board_width=BOARD_WIDTH, rng=random.Random(seed),
        )
        fought = any(getattr(r.result, "battle_report", None) is not None for r in results)
        if not fought and not any(a.kingdom_id is None for a in state.armies.values()):
            rng = random.Random(1)
            record_battle_narratives(state, results, rng)
            letter = compose_letter_report(
                results, state, 1, rng, ability_names=ABILITY_NAME, board_width=BOARD_WIDTH, pascal_layout=True
            )
            return state, results, " ".join(" ".join(letter).split())
    pytest.fail("the spell never succeeded in 80 seeds")


@pytest.mark.parametrize(
    "spell, ability, sentence",
    [
        (Spell.TORNADO, Ability.ELEMENTAL, "Tornadoes sucked up the 50th Bowmen in Ironvale and destroyed them."),
        (Spell.PLAGUE, Ability.NECROMANCY, "The plague struck the 50th Bowmen in Ironvale and destroyed them."),
    ],
)
def test_the_province_whose_defenders_a_spell_destroyed_is_taken_without_a_battle(spell, ability, sentence):
    state, results, letter = _play(spell, ability)

    assert state.provinces[TARGET].owner_kingdom_id == 1
    assert not any(getattr(r.result, "battle_report", None) is not None for r in results)
    assert sentence in letter
    assert "Ironvale without any major battles" in letter  # (conquered/took/...: the variant is drawn)
