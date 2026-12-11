"""The whole Phantasmal ("Illusory") Armies spell ([4.23.2]): +15% strength per level for the armies the target leads, for the
rest of the turn, not cumulative -- and what the enemy's Discoveries/Talents do to it, with the report's words for each."""

from __future__ import annotations

import random

import pytest
from test_cast_execution import CASTER_ID, LOCATION, build_state
from test_turn_report import _battle_with, _narrate
from _helpers import ScriptedRandom

from ak_engine.models.alignment import Alignment
from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.army_type import ArmyType
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.turn.battle_line import BattleUnit
from ak_engine.turn.battle_orchestrator import _build_battle_units
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.combat import Quality
from ak_engine.turn.turn_processor import run_turn

FIELD = HexCoord(1, 1)


def _cast(state: GameState, target_id: int, *, level: int | None = None, caster_id: int = CASTER_ID):
    if level is not None:
        raw = [0] * 30
        raw[Ability.ILLUSION.value * 2] = level
        state.leaders[caster_id].skills = SkillTable(raw_values=raw)
    return execute_cast(
        state, 1, caster_id, CastRequest(Spell.ILLUS_ARMIES, target_id), rng=ScriptedRandom([0.01, 0.5, 0.5])
    )


def _two_leaders() -> GameState:
    state = build_state()
    state.add_leader(LeaderState(20, 1, "General", LOCATION))
    return state


# -- the spell itself ------------------------------------------------------------------------------------------------------


def test_the_level_of_the_caster_goes_to_the_leader_who_commands_the_armies():
    state = _two_leaders()
    assert _cast(state, 20, level=3).applied is True
    assert state.leaders[20].phantasmal_armies_level == 3
    assert state.leaders[CASTER_ID].phantasmal_armies_level == 0  # not the caster's own, the target's


def test_the_caster_can_cast_it_on_himself():
    state = _two_leaders()
    assert _cast(state, CASTER_ID, level=2).applied is True
    assert state.leaders[CASTER_ID].phantasmal_armies_level == 2


def test_the_target_must_be_in_the_same_province():
    state = _two_leaders()
    state.leaders[20].location = HexCoord(9, 9)
    result = _cast(state, 20, level=2)
    assert result.applied is False and result.reason == "not co-located"


def test_repeated_casts_are_not_cumulative_and_a_weaker_one_does_not_undo_a_stronger_one():
    state = _two_leaders()
    _cast(state, 20, level=2)
    _cast(state, 20, level=2)
    assert state.leaders[20].phantasmal_armies_level == 2
    _cast(state, 20, level=4)
    assert state.leaders[20].phantasmal_armies_level == 4
    _cast(state, 20, level=1)
    assert state.leaders[20].phantasmal_armies_level == 4
    _cast(state, 20, level=7)  # SAL.X2: the effect of Phantasmal Armies stops at level 4
    assert state.leaders[20].phantasmal_armies_level == 4


def test_the_phantoms_last_for_the_rest_of_the_turn_only():
    state = _two_leaders()
    _cast(state, 20, level=2)
    assert state.leaders[20].phantasmal_armies_level == 2

    run_turn([], state, board_width=10, rng=random.Random(1))

    assert state.leaders[20].phantasmal_armies_level == 0


# -- what the enemy's Discoveries do ---------------------------------------------------------------------------------------


def _battle_units(*, balloons=False, crystal=False, detect=False, osteopathic=False, skeletal=False):
    state = GameState()
    state.add_kingdom(KingdomState(1, "Illusia", Race.HUMAN, Alignment.NEUTRAL, HexCoord(9, 9)))
    state.add_kingdom(KingdomState(2, "Seersland", Race.HUMAN, Alignment.NEUTRAL, HexCoord(8, 8)))
    if balloons:
        state.kingdoms[2].discoveries.add(Discovery.OBSERVATION_BALLOONS)
    if osteopathic:
        state.kingdoms[2].discoveries.add(Discovery.OSTEOPATHIC_GERM_WARFARE)
    state.add_leader(LeaderState(1, 1, "Illusionist", FIELD, phantasmal_armies_level=2))
    seer = LeaderState(2, 2, "Seer", FIELD)
    if detect:
        seer.advanced_abilities.add(AdvancedAbility.DETECT_ILLUSIONS_TALENT)
    state.add_leader(seer)
    if crystal:
        state.add_item(Treasure.AMULET_ANTI_ILLUSION, owner_leader_id=2)
    army = ArmyState(101, 1, ArmyType.LEGION, Quality.VETERAN, location=FIELD, commanded_by=1, is_skeletal=skeletal)
    state.add_army(army)
    return _build_battle_units(
        [army], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=FIELD, rng=random.Random(0),
        opponent_kingdom_ids=frozenset({2}),
    )[0]


def test_an_ordinary_enemy_takes_nothing_away_from_the_phantoms():
    unit = _battle_units()
    assert (unit.phantasmal_armies, unit.phantasmal_balloons_detected, unit.phantasmal_halvings) == (True, False, 0)


def test_observation_balloons_are_flagged():
    assert _battle_units(balloons=True).phantasmal_balloons_detected is True


@pytest.mark.parametrize(
    "crystal, detect, halvings", [(True, False, 1), (False, True, 1), (True, True, 2)],
    ids=["crystal", "detect illusions", "both"],
)
def test_the_crystal_and_the_detect_illusions_talent_each_halve_the_phantoms(crystal, detect, halvings):
    assert _battle_units(crystal=crystal, detect=detect).phantasmal_halvings == halvings


def test_osteopathic_germ_warfare_is_flagged_only_for_a_skeletal_army_it_really_lowered():
    assert _battle_units(osteopathic=True, skeletal=True).osteopathic_reduced is True
    assert _battle_units(osteopathic=True, skeletal=False).osteopathic_reduced is False


# -- the report ------------------------------------------------------------------------------------------------------------


def _told(attacker_unit: BattleUnit) -> str:
    state, report = _battle_with([attacker_unit], [BattleUnit(ArmyType.LEGION, 10.0, source_id=20)])
    return " ".join(_narrate(state, report))


def test_the_report_tells_the_phantoms_and_how_the_balloons_reduced_them():
    text = _told(BattleUnit(ArmyType.GARRISON, 10.0, source_id=10, phantasmal_armies=True, phantasmal_balloons_detected=True))
    assert "Magical phantasmal armies fought with" in text
    assert (
        "had only 33% of their normal effect because they were detected by their enemy's Observation Balloons." in text
    )


def test_the_report_tells_each_halving_by_magical_detection():
    text = _told(BattleUnit(ArmyType.GARRISON, 10.0, source_id=10, phantasmal_armies=True, phantasmal_halvings=2))
    assert text.count("were reduced by 50% because of their enemy's magical power to detect illusions.") == 2


def test_the_report_tells_the_skeletons_lowered_by_the_osteopathic_germ_warfare():
    text = _told(BattleUnit(ArmyType.GARRISON, 10.0, source_id=10, is_skeletal=True, osteopathic_reduced=True))
    assert "were reduced in quality one level because of their enemy's Osteopathic Germ Warfare." in text


def test_an_untouched_battle_has_none_of_these_sentences():
    text = _told(BattleUnit(ArmyType.GARRISON, 10.0, source_id=10, phantasmal_armies=True))
    assert "33%" not in text and "detect illusions" not in text and "Osteopathic" not in text
