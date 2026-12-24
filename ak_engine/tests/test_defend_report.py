"""DEFEND, end to end ([3.15]): which provinces an order covers, what the general decides, and what the report tells of it."""

from __future__ import annotations

import random
import re
from unittest.mock import patch

import pytest

import test_turn_processor as tp
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import ActionCode
from ak_engine.models.game_state import ArmyState, LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.models.plan import PlanPhase
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.combat import Quality
from ak_engine.turn.defend_execution import defend_coverage_area, defend_exact_coverage_area
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.movement import MapBounds, hex_distance, neighbors
from ak_engine.turn.turn_processor import TurnLeader, run_turn

BOUNDS = tp._BOUNDS
HOME = tp.DEFEND_HOME


def _text(results, state, kingdom_id: int) -> str:
    lines = compose_letter_report(
        results, state, kingdom_id, random.Random(1), ability_names=ABILITY_NAME, board_width=tp.BOARD_WIDTH, pascal_layout=True
    )
    text = "\n".join(lines)
    return " ".join(text[text.find("LETTER REPORTS"):text.find("STATE OF THE NATION")].split())


def _defend_to(label: str, named: HexCoord) -> PlanPhase:
    return PlanPhase(label=label, action=ActionCode.DEFEND, obj=encode_hex_number(named, tp.BOARD_WIDTH), extra=[0])


# -- the area an order covers ------------------------------------------------------------------------------------------------


def test_naming_the_generals_own_province_covers_all_its_neighbours() -> None:
    assert defend_exact_coverage_area(HOME, HOME, BOUNDS) == defend_coverage_area(HOME, BOUNDS)


def test_naming_a_province_two_away_covers_only_what_touches_both() -> None:
    named = next(h for h in _two_away(HOME))
    area = defend_exact_coverage_area(HOME, named, BOUNDS)
    assert area, "the provinces between the two"
    for hex_ in area:
        assert hex_distance(hex_, HOME, None) == 1 and hex_distance(hex_, named, None) == 1
    assert area < defend_coverage_area(HOME, BOUNDS)  # strictly narrower than all the neighbours


def test_naming_an_adjacent_province_keeps_itself_and_the_common_neighbours() -> None:
    named = neighbors(HOME, BOUNDS)[0]
    area = defend_exact_coverage_area(HOME, named, BOUNDS)
    assert named in area  # he reacts to an invasion of the named province, which is next to him
    assert HOME not in area
    assert all(hex_distance(h, named, None) <= 1 and hex_distance(h, HOME, None) <= 1 for h in area)


def test_a_named_province_too_far_away_covers_nothing() -> None:
    far = HexCoord(HOME.x + 5, HOME.y)
    assert defend_exact_coverage_area(HOME, far, BOUNDS) == set()


def _two_away(center: HexCoord):
    first = set(neighbors(center, BOUNDS))
    for n in first:
        for m in neighbors(n, BOUNDS):
            if m != center and m not in first:
                yield m


# -- the reaction follows the named province ----------------------------------------------------------------------------------


def _scenario(named: HexCoord, invaded: HexCoord, *, seed: int = 7):
    state = tp._defend_state()
    if named not in state.provinces:
        state.add_province(tp.ProvinceState(named, tp.Terrain.PLAINS, tp.Race.HUMAN, owner_kingdom_id=2))
    state.add_province(tp.ProvinceState(invaded, tp.Terrain.PLAINS, tp.Race.HUMAN, owner_kingdom_id=2)) if invaded not in state.provinces else None
    origin = next(n for n in neighbors(invaded, BOUNDS) if n != HOME and n in state.provinces and state.provinces[n].owner_kingdom_id == 1) if any(
        n != HOME and n in state.provinces and state.provinces[n].owner_kingdom_id == 1 for n in neighbors(invaded, BOUNDS)
    ) else None
    if origin is None:
        origin = next(n for n in neighbors(invaded, BOUNDS) if n != HOME)
        state.add_province(tp.ProvinceState(origin, tp.Terrain.PLAINS, tp.Race.HUMAN, owner_kingdom_id=1))
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=origin))
    state.add_army(ArmyState(902, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, origin, commanded_by=200, movement_points=3))
    defender = tp._leader_with_phase(100, "Defender", "P0", _defend_to("P0", named))
    attacker = tp._attacker(200, 902, origin, invaded, "P1")
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):
        results = run_turn([TurnLeader(defender, 2), TurnLeader(attacker, 1)], state, board_width=tp.BOARD_WIDTH, rng=random.Random(seed))
    return state, results


def test_the_general_reacts_to_an_invasion_between_him_and_the_named_province() -> None:
    named = next(h for h in _two_away(HOME))
    between = next(iter(defend_exact_coverage_area(HOME, named, BOUNDS)))
    state, results = _scenario(named, between)
    assert state.leaders[100].location == between


def test_the_general_ignores_an_invasion_next_to_him_but_not_next_to_the_named_province() -> None:
    named = next(h for h in _two_away(HOME))
    area = defend_exact_coverage_area(HOME, named, BOUNDS)
    outside = next(n for n in neighbors(HOME, BOUNDS) if n not in area)
    state, results = _scenario(named, outside)
    assert state.leaders[100].location == HOME  # not covered: he stays


# -- the report ----------------------------------------------------------------------------------------------------------------


def test_the_order_is_told_for_the_province_where_he_was_when_he_gave_it() -> None:
    state, results = _scenario(HOME, tp.COVERED)
    text = _text(results, state, 2)
    # he marched to COVERED after the order: the sentence names the province of the order, not where he ends the turn
    assert state.leaders[100].location == tp.COVERED
    assert re.search(r"I prepared my armies to defend \(%d, %d\) and the surrounding provinces" % (HOME.x, HOME.y), text), text


def test_the_reaction_is_told_in_the_first_person_of_the_real_reports() -> None:
    state, results = _scenario(HOME, tp.COVERED)
    text = _text(results, state, 2)
    assert re.search(r"\bI, responsible for the defense of \(%d, %d\), (learned|got wind) of an enemy (attack|move) on" % (HOME.x, HOME.y), text), text
    assert "Me, responsible" not in text
    assert "to defend" in text and "would-be conquerors" in text


def test_a_flying_reaction_is_told_with_the_flight_sentence() -> None:
    state = tp._defend_state()
    state.armies[901].army_type = ArmyType.DRAGON_WING
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    state.add_army(ArmyState(902, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    defender = tp._leader_with_phase(100, "Defender", "P0", tp._defend_phase("P0"))
    attacker = tp._attacker(200, 902, tp.ATTACKER_ORIGIN, tp.COVERED, "P1")
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):
        results = run_turn([TurnLeader(defender, 2), TurnLeader(attacker, 1)], state, board_width=tp.BOARD_WIDTH, rng=random.Random(7))
    text = _text(results, state, 2)
    assert re.search(r"(flew|rode my flying armies) (into|over to) ", text), text
    assert "would-be conquerors" not in text


def _split_run(invader_type: ArmyType, invader_count: int):
    state = tp._defend_split_state()
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    for i in range(invader_count):
        state.add_army(ArmyState(920 + i, 1, invader_type, Quality.ELITE if invader_type is ArmyType.DRAGON_WING else Quality.AVERAGE, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    state.add_leader(LeaderState(400, kingdom_id=1, name="HomeAttacker", location=tp.HOME_ATTACKER_ORIGIN))
    state.add_army(ArmyState(904, 1, ArmyType.BOWMEN, Quality.AVERAGE, tp.HOME_ATTACKER_ORIGIN, commanded_by=400, movement_points=3))
    defender = tp._leader_with_phase(100, "Defender", "P0", tp._defend_phase("P0"))
    attacker = tp._attacker(200, 920, tp.ATTACKER_ORIGIN, tp.COVERED, "P1")
    home_attacker = tp._attacker(400, 904, tp.HOME_ATTACKER_ORIGIN, tp.DEFEND_HOME, "P1")
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):
        results = run_turn(
            [TurnLeader(defender, 2), TurnLeader(attacker, 1), TurnLeader(home_attacker, 1)],
            state, board_width=tp.BOARD_WIDTH, rng=random.Random(7),
        )
    return state, results


def test_a_general_who_stays_home_because_his_forces_are_too_small_says_so() -> None:
    state, results = _split_run(ArmyType.DRAGON_WING, 5)
    text = _text(results, state, 2)
    assert "decided to defend only" in text and "as my forces were too small to also defend" in text, text
    assert "would-be conquerors" not in text


def test_a_general_who_splits_his_forces_tells_the_split_and_what_he_left_behind() -> None:
    state, results = _split_run(ArmyType.BOWMEN, 1)
    text = _text(results, state, 2)
    assert "decided to split my forces to attempt to defend both" in text, text
    assert re.search(r"I left .+ behind to defend", text), text


def test_a_defend_order_given_to_a_character_without_an_army_says_so() -> None:
    state = tp._defend_state()
    state.add_leader(LeaderState(300, kingdom_id=2, name="Lone", location=HOME))
    lone = tp._leader_with_phase(300, "Lone", "P0", tp._defend_phase("P0"))
    results = run_turn([TurnLeader(lone, 2)], state, board_width=tp.BOARD_WIDTH, rng=random.Random(1))
    text = _text(results, state, 2)
    assert "could not defend" in text and "led no armies" in text, text
    assert "prepared my armies" not in text
    assert state.leaders[300].location == HOME  # and nobody went anywhere


def test_a_move_order_cancels_the_defend_order_and_the_defender_does_not_react() -> None:
    state = tp._defend_state()
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    state.add_army(ArmyState(902, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    defender = tp._leader_with_phase(100, "Defender", "P0", tp._defend_phase("P0"))
    # the same general's later Move order cancels the Defend one
    from ak_engine.models.leader import Leader
    from ak_engine.models.plan import ActionPlan, PlanSegment

    move = tp._lmove_phase("P1", HOME)
    defender = Leader(100, "Defender", ActionPlan(100, [PlanSegment(0, 1, (), {"P0": tp._defend_phase("P0"), "P1": move})]))
    attacker = tp._attacker(200, 902, tp.ATTACKER_ORIGIN, tp.COVERED, "P2")
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):
        results = run_turn(
            [TurnLeader(defender, 2), TurnLeader(attacker, 1)], state, board_width=tp.BOARD_WIDTH, rng=random.Random(7)
        )
    assert "responsible for the defense" not in _text(results, state, 2)


# -- several generals of one Realm over the same province: the intelligent Defend --------------------------------------------


def _two_defenders_state(invader_type: ArmyType, invader_count: int):
    state = tp._defend_state()
    state.armies[901].army_type = ArmyType.HVY_CAVALRY
    state.armies[901].quality = Quality.CRACK
    second_home = next(n for n in neighbors(tp.COVERED, BOUNDS) if n not in (tp.DEFEND_HOME, tp.ATTACKER_ORIGIN) and n not in state.provinces)
    state.add_province(tp.ProvinceState(second_home, tp.Terrain.PLAINS, tp.Race.HUMAN, owner_kingdom_id=2))
    state.add_leader(LeaderState(101, kingdom_id=2, name="Second", location=second_home))
    state.add_army(ArmyState(903, 2, ArmyType.HVY_CAVALRY, Quality.ELITE, second_home, commanded_by=101, movement_points=2))
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    for i in range(invader_count):
        state.add_army(ArmyState(920 + i, 1, invader_type, Quality.AVERAGE, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    d1 = tp._leader_with_phase(100, "Defender", "P0", tp._defend_phase("P0"))
    d2 = tp._leader_with_phase(101, "Second", "P0", tp._defend_phase("P0"))
    attacker = tp._attacker(200, 920, tp.ATTACKER_ORIGIN, tp.COVERED, "P1")
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):
        results = run_turn(
            [TurnLeader(d1, 2), TurnLeader(d2, 2), TurnLeader(attacker, 1)],
            state, board_width=tp.BOARD_WIDTH, rng=random.Random(7),
        )
    return state, results, second_home


def _reacted(results) -> set[int]:
    from ak_engine.turn.defend_execution import DefendReinforcement

    return {r.leader_id for r in results if isinstance(r.result, DefendReinforcement) and r.result.decision != "stayed"}


def test_against_a_weak_invader_only_one_of_two_defending_generals_reacts() -> None:
    state, results, second_home = _two_defenders_state(ArmyType.BOWMEN, 1)
    assert len(_reacted(results)) == 1, "exactly one of the two went to the invaded province"


def test_the_general_kept_in_reserve_is_the_strongest_one() -> None:
    state, results, second_home = _two_defenders_state(ArmyType.BOWMEN, 1)
    # 901 is a Heavy Cavalry (Green), 903 an Elite one: the weaker one that is enough goes, the stronger waits.
    assert _reacted(results) == {100}


def test_against_an_overwhelming_invader_both_defending_generals_react() -> None:
    state, results, second_home = _two_defenders_state(ArmyType.DRAGON_WING, 5)
    assert _reacted(results) == {100, 101}


def test_the_reserve_general_still_reacts_to_a_later_invasion_elsewhere() -> None:
    state = tp._defend_state()
    state.armies[901].army_type = ArmyType.HVY_CAVALRY
    state.armies[901].quality = Quality.CRACK
    # a second general in the same province, with a stronger army
    state.add_leader(LeaderState(101, kingdom_id=2, name="Second", location=tp.DEFEND_HOME))
    state.add_army(ArmyState(903, 2, ArmyType.HVY_CAVALRY, Quality.ELITE, tp.DEFEND_HOME, commanded_by=101, movement_points=2))
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    state.add_army(ArmyState(920, 1, ArmyType.BOWMEN, Quality.AVERAGE, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    state.add_leader(LeaderState(300, kingdom_id=1, name="Raider", location=tp.SECOND_ATTACKER_ORIGIN))
    state.add_army(ArmyState(930, 1, ArmyType.BOWMEN, Quality.AVERAGE, tp.SECOND_ATTACKER_ORIGIN, commanded_by=300, movement_points=3))
    d1 = tp._leader_with_phase(100, "Defender", "P0", tp._defend_phase("P0"))
    d2 = tp._leader_with_phase(101, "Second", "P0", tp._defend_phase("P0"))
    first = tp._attacker(200, 920, tp.ATTACKER_ORIGIN, tp.COVERED, "P1")
    later = tp._attacker(300, 930, tp.SECOND_ATTACKER_ORIGIN, tp.ANOTHER_COVERED, "P2")
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):
        results = run_turn(
            [TurnLeader(d1, 2), TurnLeader(d2, 2), TurnLeader(first, 1), TurnLeader(later, 1)],
            state, board_width=tp.BOARD_WIDTH, rng=random.Random(7),
        )
    from ak_engine.turn.defend_execution import DefendReinforcement

    reactions = [(r.leader_id, r.result.target) for r in results if isinstance(r.result, DefendReinforcement) and r.result.decision != "stayed"]
    # the first invasion called only the weaker of the two; the stronger one, still ready, went to the second invasion
    assert reactions == [(100, tp.COVERED), (101, tp.ANOTHER_COVERED)], reactions


# -- two provinces invaded at once: the richer one is defended; the way back --------------------------------------------------


def _simultaneous_invasions(coverd_tax: int, another_tax: int, covered_invaders: int, another_invaders: int):
    state = tp._defend_state()
    state.provinces[tp.COVERED].tax = coverd_tax
    state.provinces[tp.ANOTHER_COVERED].tax = another_tax
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    for i in range(covered_invaders):
        state.add_army(ArmyState(920 + i, 1, ArmyType.BOWMEN, Quality.AVERAGE, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    state.add_leader(LeaderState(300, kingdom_id=1, name="Raider", location=tp.SECOND_ATTACKER_ORIGIN))
    for i in range(another_invaders):
        state.add_army(ArmyState(930 + i, 1, ArmyType.BOWMEN, Quality.AVERAGE, tp.SECOND_ATTACKER_ORIGIN, commanded_by=300, movement_points=3))
    defender = tp._leader_with_phase(100, "Defender", "P0", tp._defend_phase("P0"))
    first = tp._attacker(200, 920, tp.ATTACKER_ORIGIN, tp.COVERED, "P1")
    second = tp._attacker(300, 930, tp.SECOND_ATTACKER_ORIGIN, tp.ANOTHER_COVERED, "P1")
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):
        results = run_turn(
            [TurnLeader(defender, 2), TurnLeader(first, 1), TurnLeader(second, 1)],
            state, board_width=tp.BOARD_WIDTH, rng=random.Random(7),
        )
    return state, results


def _target_of_reaction(results):
    from ak_engine.turn.defend_execution import DefendReinforcement

    targets = [r.result.target for r in results if isinstance(r.result, DefendReinforcement) and r.result.decision != "stayed"]
    assert len(targets) == 1, targets
    return targets[0]


def test_with_two_provinces_invaded_at_once_the_general_defends_the_richer_one() -> None:
    # the poorer province is attacked by far the stronger force: wealth, not danger, decides
    _state, results = _simultaneous_invasions(coverd_tax=10, another_tax=3, covered_invaders=1, another_invaders=3)
    assert _target_of_reaction(results) == tp.COVERED
    _state, results = _simultaneous_invasions(coverd_tax=3, another_tax=10, covered_invaders=3, another_invaders=1)
    assert _target_of_reaction(results) == tp.ANOTHER_COVERED


def test_equally_rich_provinces_are_decided_by_the_stronger_invader() -> None:
    _state, results = _simultaneous_invasions(coverd_tax=5, another_tax=5, covered_invaders=1, another_invaders=3)
    assert _target_of_reaction(results) == tp.ANOTHER_COVERED


def _reaction_state(*, movement_points: int, invader: ArmyType = ArmyType.BOWMEN):
    state = tp._defend_state()
    state.armies[901].army_type = ArmyType.HVY_CAVALRY
    state.armies[901].quality = Quality.ELITE
    state.armies[901].movement_points = movement_points
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    state.add_army(ArmyState(920, 1, invader, Quality.GREEN, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    defender = tp._leader_with_phase(100, "Defender", "P0", tp._defend_phase("P0"))
    attacker = tp._attacker(200, 920, tp.ATTACKER_ORIGIN, tp.COVERED, "P1")
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):
        results = run_turn(
            [TurnLeader(defender, 2), TurnLeader(attacker, 1)], state, board_width=tp.BOARD_WIDTH, rng=random.Random(7)
        )
    return state, results


def _find_return(results):
    from ak_engine.turn.defend_execution import DefendReturn

    return [r for r in results if isinstance(r.result, DefendReturn)]


def test_the_reaction_costs_one_point_and_the_battle_none() -> None:
    # "Ogni movimento di provincia costa un punto, ma ogni battaglia difensiva non costa punti": two points, there and back.
    state, results = _reaction_state(movement_points=2)
    state, results = _reaction_state(movement_points=1)
    assert _target_of_reaction(results) == tp.COVERED  # one point is enough to go


def test_a_general_who_won_and_has_nobody_to_chase_goes_back_home_with_his_army() -> None:
    state, results = _reaction_state(movement_points=2)
    returns = _find_return(results)
    assert len(returns) == 1, "the victorious general came back"
    assert state.leaders[100].location == tp.DEFEND_HOME
    assert state.armies[901].location == tp.DEFEND_HOME


def test_without_the_point_for_the_way_back_the_general_stays_where_he_fought() -> None:
    state, results = _reaction_state(movement_points=1)
    assert not _find_return(results)
    assert state.leaders[100].location == tp.COVERED


def test_the_way_back_is_told_after_the_battle() -> None:
    state, results = _reaction_state(movement_points=2)
    text = _text(results, state, 2)
    home = f"({tp.DEFEND_HOME.x}, {tp.DEFEND_HOME.y})"
    # first he marches over to defend, then (the battle fought) he is told marching back into his own province
    # (MARCH.X has several variants: "marched on", "marched ... forces into", "moved into")
    assert re.search(r"would-be conquerors\..*\b(marched|moved)\b[^.]*" + re.escape(home) + r" \(#", text), text


def _two_waves(movement_points: int = 4):
    state = tp._defend_state()
    state.armies[901].army_type = ArmyType.HVY_CAVALRY
    state.armies[901].quality = Quality.ELITE
    state.armies[901].movement_points = movement_points
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    state.add_army(ArmyState(920, 1, ArmyType.BOWMEN, Quality.GREEN, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    state.add_leader(LeaderState(300, kingdom_id=1, name="Raider", location=tp.SECOND_ATTACKER_ORIGIN))
    state.add_army(ArmyState(930, 1, ArmyType.BOWMEN, Quality.GREEN, tp.SECOND_ATTACKER_ORIGIN, commanded_by=300, movement_points=3))
    defender = tp._leader_with_phase(100, "Defender", "P0", tp._defend_phase("P0"))
    first = tp._attacker(200, 920, tp.ATTACKER_ORIGIN, tp.COVERED, "P1")
    later = tp._attacker(300, 930, tp.SECOND_ATTACKER_ORIGIN, tp.ANOTHER_COVERED, "P2")
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):
        results = run_turn(
            [TurnLeader(defender, 2), TurnLeader(first, 1), TurnLeader(later, 1)],
            state, board_width=tp.BOARD_WIDTH, rng=random.Random(7),
        )
    return state, results


def test_a_general_still_out_goes_on_to_another_covered_province_instead_of_coming_home() -> None:
    from ak_engine.turn.defend_execution import DefendReinforcement

    state, results = _two_waves()
    reactions = [(r.result.origin, r.result.target) for r in results if isinstance(r.result, DefendReinforcement) and r.result.decision != "stayed"]
    # he fought in COVERED, was not sent home in between, and went from there to the second province
    assert reactions == [(tp.DEFEND_HOME, tp.COVERED), (tp.COVERED, tp.ANOTHER_COVERED)], reactions
    returns = _find_return(results)
    assert len(returns) == 1, "only one way back, after the second battle"
    assert returns[0].result.from_province == tp.ANOTHER_COVERED
    assert state.leaders[100].location == tp.DEFEND_HOME


def test_the_way_back_happens_in_the_phase_after_the_battle() -> None:
    from ak_engine.turn.defend_execution import DefendReinforcement

    state, results = _reaction_state(movement_points=2)
    labels = [(type(r.result).__name__, r.phase_label) for r in results if type(r.result).__name__ == "DefendReturn"]
    assert labels == [("DefendReturn", "P2")]  # the battle was in P1
    # told after the battle that drew him out, never before it
    kinds = [type(r.result).__name__ for r in results]
    assert kinds.index("DefendReturn") > kinds.index("DefendReinforcement")


def test_a_battle_in_the_last_phase_leaves_the_general_where_he_fought() -> None:
    # no phase after it to step back in: the army does not vanish from there and show up at home
    state = tp._defend_state()
    state.armies[901].army_type = ArmyType.HVY_CAVALRY
    state.armies[901].quality = Quality.ELITE
    state.armies[901].movement_points = 4
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    state.add_army(ArmyState(920, 1, ArmyType.BOWMEN, Quality.GREEN, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    defender = tp._leader_with_phase(100, "Defender", "P0", tp._defend_phase("P0"))
    from ak_engine.turn.turn_processor import PHASE_LABELS

    attacker = tp._attacker(200, 920, tp.ATTACKER_ORIGIN, tp.COVERED, PHASE_LABELS[-1])
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):
        results = run_turn([TurnLeader(defender, 2), TurnLeader(attacker, 1)], state, board_width=tp.BOARD_WIDTH, rng=random.Random(7))
    assert not _find_return(results)
    assert state.leaders[100].location == tp.COVERED
    assert state.armies[901].location == tp.COVERED


def test_the_way_back_is_one_province_per_phase() -> None:
    from ak_engine.turn.defend_execution import DefendCoverage, DefendReinforcement
    from ak_engine.turn.turn_processor import _perform_defend_returns

    state = tp._defend_state()
    two_away = next(_two_away(HOME))
    between = next(n for n in neighbors(HOME, BOUNDS) if hex_distance(n, two_away, None) == 1)
    for coord in (two_away, between):
        if coord not in state.provinces:
            state.add_province(tp.ProvinceState(coord, tp.Terrain.PLAINS, tp.Race.HUMAN, owner_kingdom_id=2))
    state.leaders[100].location = two_away
    army = state.armies[901]
    army.location = two_away
    army.movement_points = 3
    coverage = DefendCoverage(origin=HOME, area=set())
    reinforcement = DefendReinforcement(origin=HOME, target=two_away, sent=((901, army.army_type, False),), coverage=coverage)
    active_defends = {100: coverage}
    pending = {100: reinforcement}
    first = _perform_defend_returns(state, BOUNDS, active_defends, {}, set(), pending)
    assert len(first) == 1 and state.leaders[100].location == between and army.location == between
    assert 100 in pending and not reinforcement.returned, "still on the way: due again next phase"
    second = _perform_defend_returns(state, BOUNDS, active_defends, {}, set(), pending)
    assert len(second) == 1 and state.leaders[100].location == HOME and army.location == HOME
    assert reinforcement.returned and 100 not in pending
    assert army.movement_points == 1  # one point per province crossed


def test_without_a_point_for_the_step_the_general_stays_put() -> None:
    from ak_engine.turn.defend_execution import DefendCoverage, DefendReinforcement
    from ak_engine.turn.turn_processor import _perform_defend_returns

    state = tp._defend_state()
    state.leaders[100].location = tp.COVERED
    army = state.armies[901]
    army.location = tp.COVERED
    army.movement_points = 0
    coverage = DefendCoverage(origin=HOME, area=set())
    pending = {100: DefendReinforcement(origin=HOME, target=tp.COVERED, sent=((901, army.army_type, False),), coverage=coverage)}
    assert _perform_defend_returns(state, BOUNDS, {100: coverage}, {}, set(), pending) == []
    assert state.leaders[100].location == tp.COVERED


# -- the phase in which the general moves is his action of that phase ------------------------------------------------------------


def _defend_then_practices():
    from ak_engine.models.enums import Ability

    def practice(label, ability):
        return PlanPhase(label=label, action=ActionCode.PRACTICE, obj=ability.value, extra=[0])

    state = tp._defend_state()
    state.armies[901].army_type = ArmyType.HVY_CAVALRY
    state.armies[901].quality = Quality.CRACK
    state.armies[901].movement_points = 4
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    state.add_army(ArmyState(920, 1, ArmyType.BOWMEN, Quality.GREEN, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    phases = [_defend_to("P0", HOME), practice("P1", Ability.MARCH), practice("P2", Ability.MELEE), practice("P3", Ability.TACTICAL)]
    defender = tp.Leader(
        leader_id=100, name="Defender",
        plan=tp.ActionPlan(leader_id=100, segments=[tp.PlanSegment(0, 0, (), {p.label: p for p in phases})]),
    )
    attacker = tp._attacker(200, 920, tp.ATTACKER_ORIGIN, tp.COVERED, "P2")
    results = run_turn([TurnLeader(defender, 2), TurnLeader(attacker, 1)], state, board_width=tp.BOARD_WIDTH, rng=random.Random(11))
    return state, results


def test_the_practice_of_the_phase_in_which_the_general_moves_is_skipped() -> None:
    from ak_engine.turn.practice_execution import PracticeExecutionResult

    _state, results = _defend_then_practices()
    practiced = [r.phase_label for r in results if r.leader_id == 100 and isinstance(r.result, PracticeExecutionResult)]
    # P2: he marches to the invaded province; P3: he steps back home -- both are his action of that phase
    assert practiced == ["P1"], practiced


def test_the_reaction_and_the_way_back_are_told_in_the_season_they_happened() -> None:
    state, results = _defend_then_practices()
    text = _text(results, state, 2)
    late_summer = text.index("In late summer")
    fall = text.index("fall")
    assert re.search(r"(got wind|learned) of an enemy (move|attack) on", text[late_summer:fall]), text
    assert "marched" in text[fall:] and "(#0505)" in text[fall:], text


# -- the order is in force from the phase in which it is given ----------------------------------------------------------------


def test_a_defend_answers_an_invasion_of_the_same_phase_and_is_told_after_the_order() -> None:
    from ak_engine.turn.aspy_defend_decode import DefendRequest
    from ak_engine.turn.defend_execution import DefendReinforcement

    state = tp._defend_state()
    state.armies[901].army_type = ArmyType.HVY_CAVALRY
    state.armies[901].quality = Quality.CRACK
    state.armies[901].movement_points = 4
    state.add_leader(LeaderState(200, kingdom_id=1, name="Attacker", location=tp.ATTACKER_ORIGIN))
    state.add_army(ArmyState(920, 1, ArmyType.BOWMEN, Quality.GREEN, tp.ATTACKER_ORIGIN, commanded_by=200, movement_points=3))
    defender = tp._leader_with_phase(100, "Defender", "P0", _defend_to("P0", HOME))
    attacker = tp._attacker(200, 920, tp.ATTACKER_ORIGIN, tp.COVERED, "P0")  # the very phase of the order
    results = run_turn([TurnLeader(defender, 2), TurnLeader(attacker, 1)], state, board_width=tp.BOARD_WIDTH, rng=random.Random(11))
    kinds = [type(r.result) for r in results if r.leader_id == 100]
    assert DefendReinforcement in kinds, "he answered the invasion of the phase in which he gave the order"
    assert kinds.index(DefendRequest) < kinds.index(DefendReinforcement), "told after the order itself"
    text = _text(results, state, 2)
    assert text.index("prepared my armies to defend") < text.index("would-be conquerors"), text


def test_which_actions_of_a_defending_general_are_lost_when_he_reacts_and_steps_back() -> None:
    from ak_engine.models.enums import Ability
    from ak_engine.turn.practice_execution import PracticeExecutionResult

    def practice(label, ability):
        return PlanPhase(label=label, action=ActionCode.PRACTICE, obj=ability.value, extra=[0])

    state = tp._defend_state()
    state.armies[901].army_type = ArmyType.HVY_CAVALRY
    state.armies[901].quality = Quality.CRACK
    state.armies[901].movement_points = 4
    for lid, origin, army_id, target_phase, target in ((200, tp.ATTACKER_ORIGIN, 920, "P0", tp.COVERED), (300, tp.SECOND_ATTACKER_ORIGIN, 930, "P3", tp.ANOTHER_COVERED)):
        state.add_leader(LeaderState(lid, kingdom_id=1, name=f"Attacker{lid}", location=origin))
        state.add_army(ArmyState(army_id, 1, ArmyType.BOWMEN, Quality.GREEN, origin, commanded_by=lid, movement_points=3))
    phases = [
        _defend_to("P0", HOME), practice("P1", Ability.MARCH), practice("P2", Ability.MELEE),
        practice("P3", Ability.TACTICAL), practice("P4", Ability.ARCHERY),
    ]
    defender = tp.Leader(
        leader_id=100, name="Defender",
        plan=tp.ActionPlan(leader_id=100, segments=[tp.PlanSegment(0, 0, (), {p.label: p for p in phases})]),
    )
    first = tp._attacker(200, 920, tp.ATTACKER_ORIGIN, tp.COVERED, "P0")
    second = tp._attacker(300, 930, tp.SECOND_ATTACKER_ORIGIN, tp.ANOTHER_COVERED, "P3")
    with patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *a, **k: None):  # keep the commanders alive
        results = run_turn(
            [TurnLeader(defender, 2), TurnLeader(first, 1), TurnLeader(second, 1)], state, board_width=tp.BOARD_WIDTH, rng=random.Random(11)
        )
    practiced = [r.phase_label for r in results if r.leader_id == 100 and isinstance(r.result, PracticeExecutionResult)]
    # P0: reacts (the order and the invasion are of the same phase); P1: steps back; P2: free; P3: reacts again; P4: steps back
    assert practiced == ["P2"], practiced
    assert state.leaders[100].location == HOME
