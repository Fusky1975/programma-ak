"""[3.18]/[5.7] Give, end to end: what the giver and the receiver read (audit of 2026-12-23)."""

from __future__ import annotations

import random

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import ActionCode, Maneuver
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.item import ItemInstance
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.models.treasure import TREASURE_NAME, Treasure
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.turn_processor import TurnLeader, run_turn

HERE = HexCoord(1, 1)
FAR = HexCoord(4, 4)
ITEM = TREASURE_NAME[Treasure.ABILITY_TACTICAL]


def _state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Aldria", Race.HUMAN, Alignment.NEUTRAL, HERE, treasury=200))
    state.add_kingdom(KingdomState(2, "Giovannia", Race.HUMAN, Alignment.NEUTRAL, HERE, treasury=50))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Alder"))
    state.add_province(ProvinceState(FAR, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, name="Birch"))
    state.add_leader(LeaderState(1, 1, "Aldric", HERE, is_king=True))
    state.add_leader(LeaderState(2, 2, "Giovanna", HERE, is_king=True))
    state.add_leader(LeaderState(30, 1, "Drake", HERE))
    state.items[3] = ItemInstance(3, Treasure.ABILITY_TACTICAL, 30)
    return state


def _play(state: GameState, leader_id: int, phase: PlanPhase) -> dict[int, str]:
    """One order, and each Kingdom's report as one line of text."""

    plan = ActionPlan(leader_id, [PlanSegment(0, 0, (), {phase.label: phase})])
    leader = state.leaders[leader_id]
    results = run_turn(
        [TurnLeader(Leader(leader_id, leader.name, plan), leader.kingdom_id)], state, board_width=10,
        rng=random.Random(1),
    )
    return {
        kingdom: " ".join(
            " ".join(compose_letter_report(results, state, kingdom, random.Random(1), board_width=10, pascal_layout=True))
            .split()
        )
        for kingdom in (1, 2)
    }


def _give(obj: int, target: int) -> PlanPhase:
    return PlanPhase(label="P0", action=ActionCode.TRADE, obj=obj, extra=[0, target])


def test_the_receiver_of_an_item_is_told():
    reports = _play(_state(), 30, _give(3, 2))

    assert f"I gave the {ITEM} to Giovanna." in reports[1]
    assert f"Drake gave the {ITEM} to Giovanna." in reports[2]


def test_the_receiver_of_gold_is_told_and_the_gold_comes_from_his_treasury():
    reports = _play(_state(), 1, _give(8, 2))

    for report in (reports[1], reports[2]):
        assert any(
            sentence in report
            for sentence in ("Aldric gave to Giovanna 8 gold from his", "Aldric donated to Giovanna 8 gold from his")
        )


def test_a_gift_of_more_gold_than_allowed_is_made_in_part_and_told_to_both():
    """User ruling 2026-12-23: with 200 gold the turn's allowance is 20."""

    state = _state()

    reports = _play(state, 1, _give(100, 2))

    for report in (reports[1], reports[2]):
        assert "Aldric didn't have on hand the full 100 gold requested, so Aldric " in report
        assert " to Giovanna 20 gold from his " in report


def test_with_nothing_to_give_both_read_why():
    state = _state()
    state.kingdoms[1].treasury = 0

    reports = _play(state, 1, _give(100, 2))

    sentence = "Aldric could give nothing to Giovanna because Aldric had no gold in his treasury."
    assert sentence in reports[1] and sentence in reports[2]


def test_a_hero_giving_what_he_does_not_have():
    """The real report: "Drake could not give treasure 23 to Giovanna because Drake did not own it"."""

    reports = _play(_state(), 30, _give(23, 2))

    assert "I could not give treasure 23 to Giovanna because I did not own it." in reports[1]
    assert "treasure 23" not in reports[2]  # nothing reached her


@pytest.mark.parametrize("action", (ActionCode.CHALLENGE, ActionCode.PURSUE))
def test_a_plan_of_gifts_is_a_visit_not_a_fight(action):
    state = _state()
    give = int(Maneuver.GIVE)
    phase = PlanPhase(label="P0", action=action, obj=2, extra=[0, give, 3, give, 23, -1])

    reports = _play(state, 30, phase)

    assert state.items[3].owner_leader_id == 2
    assert {1, 2, 30} <= set(state.leaders)  # nobody fought
    assert f"I gave the {ITEM} to Giovanna." in reports[1]
    assert "I could not give treasure 23 to Giovanna because I did not own it." in reports[1]
    assert f"Drake gave the {ITEM} to Giovanna." in reports[2]
    assert "treasure 23" not in reports[2]
    # Only the letter itself: what follows "END MOVES REPORT" is the King's level-five notice, which a Valhalla
    # visitor raises too (Hercules and his Bracelets of Swordsmanship: "level 5 in Meleeing").
    assert "melee" not in "".join(reports[king].split("END MOVES REPORT")[0] for king in (1, 2))
