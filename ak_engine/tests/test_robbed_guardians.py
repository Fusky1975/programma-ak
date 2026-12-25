"""A guardian with no treasure left offers its quest for its gratitude; a place with no monster answers it is empty."""

import random
from unittest.mock import patch

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import ActionCode
from ak_engine.models.feature import Feature, FeatureType, MonsterEngagementState
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.encounter import MonsterTalkReply
from ak_engine.turn.search_execution import Maneuver
from ak_engine.turn.turn_processor import TurnLeader, run_turn

HERE = HexCoord(1, 1)


def _world(*, monster=Monster.B_DRAGON, treasure=None, state_of=MonsterEngagementState.MERCENARY):
    state = GameState(board_width=8, board_height=8)
    state.turn_number = 3
    state.add_kingdom(KingdomState(1, "Cardolan", Race.HUMAN, Alignment.GOOD, HERE, treasury=5000))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(HexCoord(5, 5), Terrain.PLAINS, Race.HUMAN))  # somewhere to journey to
    state.add_leader(LeaderState(1, 1, "Ann", HERE, is_king=True))
    feature = Feature(7, HERE, FeatureType.DUNGEON, guardian_monster=monster, treasure=treasure)
    feature.guardian_state = state_of
    state.add_feature(feature)
    return state


def _search(state, reply, *tactics):
    """One Search of the place, and the report of it (the text from the approach on, on one line)."""

    state.reset_turn_report_scratch()
    phase = PlanPhase(label="P0", action=ActionCode.SEARCH, obj=7, extra=[0, *tactics, -1])
    plan = ActionPlan(1, [PlanSegment(0, 0, (), {"P0": phase})])
    with patch("ak_engine.turn.turn_processor.finalize_ordinary_valhalla_visit", return_value=None), patch(
        "ak_engine.turn.search_execution.resolve_monster_raid_reply", return_value=reply
    ):
        results = run_turn([TurnLeader(Leader(1, "Ann", plan), 1)], state, board_width=8, rng=random.Random(1))
    text = " ".join(" ".join(compose_letter_report(results, state, 1, random.Random(2), board_width=8)).split())
    state.turn_number += 1
    return results, text


@pytest.mark.parametrize(
    "reply",
    [
        MonsterTalkReply.R_PAIN, MonsterTalkReply.R_SELL, MonsterTalkReply.R_SOUL, MonsterTalkReply.R_SACH,
        MonsterTalkReply.R_MATE, MonsterTalkReply.R_SLAVE, MonsterTalkReply.R_VISIT, MonsterTalkReply.R_RIDDLE,
        MonsterTalkReply.R_JUNDEAD, MonsterTalkReply.R_CIRCNAV,
    ],
)
def test_a_monster_with_nothing_left_says_so_and_offers_its_gratitude(reply):
    _, text = _search(_world(), reply, Maneuver.TALK.value)

    assert "Everything I owned has been stolen from me" in text
    assert "my gratitude" in text and "the treasure" not in text
    assert "the my" not in text and "my my" not in text


def test_a_monster_with_its_treasure_says_nothing_of_theft():
    _, text = _search(_world(treasure=Treasure.WAND_FIREBALL), MonsterTalkReply.R_PAIN, Maneuver.TALK.value)

    assert "stolen" not in text


def test_a_robbed_monster_asks_for_an_item_without_trading_one():
    state = _world()
    state.add_feature(
        Feature(9, HexCoord(3, 3), FeatureType.CRYPT, guardian_monster=Monster.TROLL, treasure=Treasure.BOOK_TACTICAL)
    )

    _, text = _search(state, MonsterTalkReply.R_TRADE, Maneuver.TALK.value)

    assert "If you bring me the" in text and "trade my" not in text


def test_the_wish_is_granted_from_the_world_so_nothing_is_said_of_theft():
    _, text = _search(_world(), MonsterTalkReply.R_WISH, Maneuver.TALK.value)

    assert "stolen" not in text


def test_the_quest_done_for_a_robbed_monster_earns_its_thanks_and_no_treasure():
    state = _world()
    _search(state, MonsterTalkReply.R_PAIN, Maneuver.TALK.value)

    _, text = _search(state, MonsterTalkReply.R_PAIN, Maneuver.FULFILL.value)

    assert "A thorn" in text
    assert '"You have kept your word," said the Black Dragon.' in text
    assert "my undying gratitude" in text and "the treasure" not in text
    assert state.features[7].pending_deal_leader_id is None
    assert state.items_held_by(1) == []


def test_a_monster_that_has_given_its_treasure_can_be_dealt_with_again():
    state = _world(treasure=Treasure.WAND_FIREBALL)
    _search(state, MonsterTalkReply.R_VISIT, Maneuver.TALK.value)
    state.leaders[1].location = state.features[7].quest_visit_coord
    _search(state, MonsterTalkReply.R_VISIT)
    state.leaders[1].location = HERE
    _search(state, MonsterTalkReply.R_VISIT, Maneuver.FULFILL.value)
    assert state.features[7].treasure is None

    _, text = _search(state, MonsterTalkReply.R_VISIT, Maneuver.TALK.value)

    assert "stolen from me" in text
    assert state.features[7].quest_visit_done is False  # the journey has to be made again


@pytest.mark.parametrize("reply", [MonsterTalkReply.R_RIDDLE, MonsterTalkReply.R_VISIT])
def test_a_raiding_monster_offers_to_stop_with_a_riddle_or_a_journey_too(reply):
    state = _world(treasure=Treasure.WAND_FIREBALL, state_of=MonsterEngagementState.BOLD)

    _, text = _search(state, reply, Maneuver.TALK.value)

    assert "also offered to stop" in text


@pytest.mark.parametrize("tactics", [(), (Maneuver.TALK.value,), (Maneuver.MELEE.value,)])
def test_a_place_with_no_monster_is_told_as_empty(tactics):
    results, text = _search(_world(monster=None), MonsterTalkReply.R_PAIN, *tactics)

    assert results[0].result.accepted and results[0].result.feature_empty
    assert "there was no one there." in text
    assert "guardian" not in text
