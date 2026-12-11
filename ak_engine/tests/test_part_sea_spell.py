"""The whole Part Sea spell ([4.21.2]): who may walk in or out of a parted sea, the Whales' zero strength, the way the
sea comes back at the end of the turn, and what the report calls the place while it was land."""

from __future__ import annotations

import random
import re

import pytest
from test_turn_processor import BOARD_WIDTH, _BOUNDS, _cast_phase, _lmove_phase

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report, record_battle_narratives
from ak_engine.turn.combat import Quality
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.move_execution import TransportIllegalMoveError, find_transport_illegality
from ak_engine.turn.movement import neighbors
from ak_engine.turn.turn_processor import TurnLeader, run_turn

HOME = HexCoord(5, 5)
SEA = neighbors(HOME, _BOUNDS)[0]


def _world(sea_race: Race = Race.NO_RACE, extra=None) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Seaworth", Race.HUMAN, Alignment.GOOD, HOME, treasury=100))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(SEA, Terrain.SEA, sea_race, owner_kingdom_id=None, tax=2, name="Mare Nostrum"))
    raw = [0] * 30
    raw[Ability.WHITE.value * 2] = 9
    state.add_leader(LeaderState(10, 1, "Mage", HOME, skills=SkillTable(raw_values=raw)))
    state.add_leader(LeaderState(11, 1, "Captain", HOME))
    state.add_army(ArmyState(1, 1, ArmyType.LEGION, Quality.AVERAGE, HOME, commanded_by=11, movement_points=3))
    if extra:
        extra(state)
    return state


def _leader(leader_id: int, name: str, phases: dict) -> TurnLeader:
    plan = ActionPlan(leader_id=leader_id, segments=[PlanSegment(0, 0, (), phases)])
    return TurnLeader(Leader(leader_id=leader_id, name=name, plan=plan), 1)


def _play(make_state, *, cast: bool = True, moves=()):
    """First seed where the Part Sea works (the dice are the engine's own): deterministic for the test."""

    for seed in range(1, 120):
        state = make_state()
        leaders = []
        if cast:
            leaders.append(_leader(10, "Mage", {"P0": _cast_phase("P0", Spell.PART_SEA, encode_hex_number(SEA, BOARD_WIDTH))}))
        for label, target in moves:
            leaders.append(_leader(11, "Captain", {label: _lmove_phase(label, target)}))
        results = run_turn(leaders, state, board_width=BOARD_WIDTH, rng=random.Random(seed))
        if not cast or any(r.leader_id == 10 and getattr(r.result, "applied", False) for r in results):
            rng = random.Random(1)
            record_battle_narratives(state, results, rng)
            letter = compose_letter_report(
                results, state, 1, rng, ability_names=ABILITY_NAME, board_width=BOARD_WIDTH, pascal_layout=True
            )
            return state, " ".join(" ".join(letter).split())
    pytest.fail("the spell never succeeded")


# -- who can cross ---------------------------------------------------------------------------------------------------------


def _parted() -> ProvinceState:
    return ProvinceState(SEA, Terrain.SEA, Race.NO_RACE, terrain_override=Terrain.PLAINS)


def _land() -> ProvinceState:
    return ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN)


@pytest.mark.parametrize("army_type", [ArmyType.LEGION, ArmyType.HVY_CAVALRY, ArmyType.ENTS, ArmyType.MERMEN])
def test_land_units_ents_and_mermen_can_enter_and_leave_a_parted_sea(army_type):
    army = ArmyState(1, 1, army_type, Quality.AVERAGE, HOME)
    assert find_transport_illegality([army], [1], _land(), _parted()) is None
    assert find_transport_illegality([army], [1], _parted(), _land()) is None


@pytest.mark.parametrize("army_type", [ArmyType.FLEET, ArmyType.WHALES])
def test_fleets_and_whales_can_neither_enter_nor_leave_a_parted_sea(army_type):
    army = ArmyState(1, 1, army_type, Quality.AVERAGE, HOME)
    assert find_transport_illegality([army], [1], _land(), _parted()) == "naval_land_hop"
    assert find_transport_illegality([army], [1], _parted(), _land()) == "naval_land_hop"


def test_a_land_army_may_not_step_from_a_parted_sea_into_the_open_sea():
    legion = ArmyState(1, 1, ArmyType.LEGION, Quality.AVERAGE, HOME)
    open_sea = ProvinceState(HexCoord(4, 4), Terrain.SEA, Race.NO_RACE)
    assert find_transport_illegality([legion], [1], _parted(), open_sea) == "insufficient_water_transport"


# -- a whole turn ------------------------------------------------------------------------------------------------------------


def test_a_land_army_walks_into_the_parted_sea_and_the_report_says_marched_not_sailed():
    state, letter = _play(_world, moves=[("P1", SEA)])

    assert "I cast a Part Sea spell and the waters of Mare Nostrum were magically parted." in letter
    assert "marched on Mare Nostrum" in letter and "sailed" not in letter
    assert state.armies[1].location == SEA
    assert state.provinces[SEA].terrain_override is None  # the waters closed again at the end of the turn
    assert state.provinces[SEA].effective_terrain() is Terrain.SEA


def test_the_whales_of_a_parted_sea_fight_at_zero_strength_and_the_battle_is_told_as_a_land_battle():
    def whales(state: GameState) -> None:
        state.add_army(ArmyState(50, None, ArmyType.WHALES, Quality.AVERAGE, SEA, movement_points=3))

    state, letter = _play(lambda: _world(Race.WHALES, whales), moves=[("P1", SEA)])

    assert state.provinces[SEA].owner_kingdom_id == 1  # taken from the Whales
    assert "Plain province of Mare Nostrum" in letter  # as the land it was, not "the Sea province"
    assert "Sea province" not in letter
    # SAY.PAS `_BAWFlop`, between the commanders and the battle lines as in the real report SE3__T5.K1
    flop = "The defending whales dove through the seawalls of the parted waters and flopped into their lines."
    assert flop in letter
    commanders = re.search(r"The defending forces were (commanded|led) by", letter)
    assert commanders is not None
    assert commanders.start() < letter.index(flop) < letter.index("The armies were drawn up")


def test_whales_defending_in_their_own_open_sea_do_not_flop_into_anything():
    def whales(state: GameState) -> None:
        state.add_army(ArmyState(50, None, ArmyType.WHALES, Quality.AVERAGE, SEA, movement_points=3))
        state.add_army(ArmyState(2, 1, ArmyType.FLEET, Quality.AVERAGE, HOME, commanded_by=11, movement_points=3))

    _state, letter = _play(lambda: _world(Race.WHALES, whales), cast=False, moves=[("P1", SEA)])

    assert "flopped into their lines" not in letter


def test_a_fleet_inside_a_sea_that_is_parted_cannot_leave_it():
    def fleet(state: GameState) -> None:
        state.armies.clear()
        state.add_army(ArmyState(1, 1, ArmyType.FLEET, Quality.AVERAGE, SEA, commanded_by=11, movement_points=3))
        state.leaders[11].location = SEA

    state, letter = _play(lambda: _world(extra=fleet), moves=[("P1", HOME)])

    assert state.armies[1].location == SEA
    assert "it is illegal to move naval forces from one non-sea province to another" in letter


def test_a_land_army_left_in_the_sea_needs_a_new_part_sea_to_walk_out():
    def stranded(state: GameState) -> None:
        state.armies[1].location = SEA
        state.leaders[11].location = SEA

    stuck, letter = _play(lambda: _world(extra=stranded), cast=False, moves=[("P1", HOME)])
    assert stuck.armies[1].location == SEA
    assert "water-borne movement" in letter

    free, _letter = _play(lambda: _world(extra=stranded), moves=[("P1", HOME)])
    assert free.armies[1].location == HOME


def test_part_sea_refuses_a_province_that_is_not_sea():
    from ak_engine.turn.cast_decode import CastRequest
    from ak_engine.turn.cast_execution import execute_cast
    from _helpers import ScriptedRandom
    from test_cast_execution import CASTER_ID, LOCATION, _target, build_state

    state = build_state()
    state.leaders[CASTER_ID].skills = SkillTable(raw_values=[0] * 30)
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN))
    result = execute_cast(
        state, kingdom_id=1, leader_id=CASTER_ID, request=CastRequest(Spell.PART_SEA, _target(LOCATION)),
        rng=ScriptedRandom([0.01, 0.5, 0.5]),
    )
    assert result.applied is False
