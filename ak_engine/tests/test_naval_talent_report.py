"""The Naval talent end to end (user request, 2026-12-17): a fleet's sea move gives the commander the sea movement bonus
and Naval experience; reaching Naval level 5 grants the Advanced Ability and the report tells it with the original's
words ("Congratulations!  Your kingdom has reached level 5 in Navigation. ..." and the NAVAL LONG DEFEND text)."""

from __future__ import annotations

import random

from test_turn_processor import BOARD_WIDTH, _lmove_phase

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.combat import Quality
from ak_engine.turn.turn_processor import TurnLeader, run_turn

HOME = HexCoord(1, 1)
SEA_A = HexCoord(2, 1)
SEA_B = HexCoord(3, 1)
SEA_C = HexCoord(4, 1)


def _skills(naval_level: int) -> SkillTable:
    raw = [0] * 30
    raw[Ability.NAVAL.value * 2] = naval_level
    raw[Ability.NAVAL.value * 2 + 1] = 9
    return SkillTable(raw_values=raw)


def _world(naval_level: int) -> GameState:
    state = GameState()
    state.board_width = BOARD_WIDTH
    state.board_height = 10
    state.add_kingdom(KingdomState(1, "Seaborn", Race.HUMAN, Alignment.GOOD, HOME))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    for coord in (SEA_A, SEA_B, SEA_C):
        state.add_province(ProvinceState(coord, Terrain.SEA, Race.HUMAN))
    state.add_leader(LeaderState(10, 1, "Admiral", SEA_A, skills=_skills(naval_level)))
    state.add_army(ArmyState(101, 1, ArmyType.FLEET, Quality.AVERAGE, SEA_A, commanded_by=10, movement_points=3))
    return state


def _sail(state: GameState, seed: int, target: HexCoord = SEA_C):
    plan = ActionPlan(leader_id=10, segments=[PlanSegment(0, 0, (), {"P0": _lmove_phase("P0", target)})])
    results = run_turn(
        [TurnLeader(Leader(leader_id=10, name="Admiral", plan=plan), 1)],
        state,
        board_width=BOARD_WIDTH,
        rng=random.Random(seed),
    )
    return results


def test_the_sea_move_bonus_is_one_province_per_naval_level():
    """A Fleet of speed 1 sails 1 province with Naval 0, 2 with Naval 1, 3 with Naval 2 ([4.1.3]: "la velocità del movimento
    per mare di 1 provincia per livello")."""

    reached = {}
    for level in (0, 1, 2):
        state = _world(level)
        for x in range(5, 7):
            state.add_province(ProvinceState(HexCoord(x, 1), Terrain.SEA, Race.HUMAN))
        state.armies[101].movement_points = 1
        _sail(state, 1, target=HexCoord(6, 1))
        reached[level] = state.armies[101].location.x - SEA_A.x
    assert reached == {0: 1, 1: 2, 2: 3}


def test_naval_level_five_grants_the_ability_and_the_report_says_it_in_the_originals_words():
    told = ""
    for seed in range(1, 200):
        state = _world(4)
        state.leaders[10].experience_credit = 99  # about to rise
        results = _sail(state, seed)
        if state.leaders[10].skills.pair_for_ability(Ability.NAVAL)[0] >= 5:
            told = " ".join(
                " ".join(
                    compose_letter_report(
                        results, state, 1, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH,
                        pascal_layout=True,
                    )
                ).split()
            )
            break
    assert told, "the Naval level never rose"
    assert "Congratulations! Your kingdom has reached level 5 in Navigation." in told or "You have reached level 5 in Navigation" in told
    assert "you keep the plus 1 Naval move per level" in told
    assert "NAVAL LONG DEFEND" in told
    assert "Fleet, Mermen or Whale unit" in told
    assert "Sea Folk" not in told
