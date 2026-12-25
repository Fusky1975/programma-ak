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
from ak_engine.models.monster import MONSTER_RUNTIME_PROFILE, Monster
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.encounter import MONSTER_TALK_REPLY_OUTCOME, MonsterTalkReply, TalkReplyOutcome
from ak_engine.turn.monster_raids import COSTLY_QUESTS, maybe_repopulate_dead_feature, quest_of_a_monster_with_nothing
from ak_engine.turn.search_execution import GOLD_HOARD_PAYOUT, Maneuver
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


def _search(state, reply, *tactics, hero=1):
    """One Search of the place, and the report of it (the text from the approach on, on one line)."""

    state.reset_turn_report_scratch()
    phase = PlanPhase(label="P0", action=ActionCode.SEARCH, obj=7, extra=[0, *tactics, -1])
    plan = ActionPlan(1, [PlanSegment(0, 0, (), {"P0": phase})])
    name = state.leaders[hero].name
    with patch("ak_engine.turn.turn_processor.finalize_ordinary_valhalla_visit", return_value=None), patch(
        "ak_engine.turn.search_execution.resolve_monster_raid_reply", return_value=reply
    ):
        results = run_turn([TurnLeader(Leader(hero, name, plan), 1)], state, board_width=8, rng=random.Random(1))
    text = " ".join(" ".join(compose_letter_report(results, state, 1, random.Random(2), board_width=8)).split())
    state.turn_number += 1
    return results, text


@pytest.mark.parametrize(
    "reply",
    [
        MonsterTalkReply.R_PAIN, MonsterTalkReply.R_MATE, MonsterTalkReply.R_SLAVE, MonsterTalkReply.R_VISIT,
        MonsterTalkReply.R_RIDDLE, MonsterTalkReply.R_CIRCNAV, MonsterTalkReply.R_WFREE,
    ],
)
def test_a_monster_with_nothing_left_says_so_and_offers_its_gratitude(reply):
    _, text = _search(_world(), reply, Maneuver.TALK.value)

    assert "Everything I owned has been stolen from me" in text
    assert "my gratitude" in text and "the treasure" not in text
    assert "the my" not in text and "my my" not in text


@pytest.mark.parametrize("reply", sorted(COSTLY_QUESTS, key=lambda reply: reply.value))
def test_a_monster_with_nothing_left_never_asks_a_costly_price(reply):
    state = _world()

    results, text = _search(state, reply, Maneuver.TALK.value)

    offered = results[0].result.guardian_talk_reply
    assert offered not in COSTLY_QUESTS and offered is not MonsterTalkReply.R_WISH
    assert state.features[7].guardian_talk_reply_id == offered.value
    assert "stolen from me" in text
    for price in ("gold for it", "YOUR SOUL", "become Undead", "life energy", "devour", "magic item"):
        assert price not in text


def test_every_monster_has_a_free_quest_for_every_lair():
    for monster in MONSTER_RUNTIME_PROFILE:
        for feature_id in range(1, 200):
            reply = quest_of_a_monster_with_nothing(monster, feature_id)
            assert reply not in COSTLY_QUESTS and reply is not MonsterTalkReply.R_WISH
            assert MONSTER_TALK_REPLY_OUTCOME[reply] not in (TalkReplyOutcome.ATTACK, TalkReplyOutcome.IGNORE)


@pytest.mark.parametrize("reply", sorted(COSTLY_QUESTS, key=lambda reply: reply.value))
def test_a_costly_bargain_is_off_once_the_treasure_has_been_stolen(reply):
    state = _world(treasure=Treasure.WAND_FIREBALL)
    state.add_leader(LeaderState(2, 1, "Bea", HERE))
    state.add_leader(LeaderState(3, 1, "Cid", HexCoord(5, 5)))
    _search(state, reply, Maneuver.TALK.value)
    state.features[7].treasure = None  # stolen, or given to somebody else

    results, text = _search(state, reply, Maneuver.FULFILL.value)

    assert "Our bargain is void" in text
    assert state.features[7].pending_deal_leader_id is None
    assert state.kingdoms[1].treasury >= 4900  # nothing paid beyond the year's upkeep
    assert not state.leaders[1].soul_sold and not state.leaders[1].undead_pact
    assert 2 in state.leaders and state.items_held_by(1) == []


def test_a_monster_with_its_treasure_says_nothing_of_theft():
    _, text = _search(_world(treasure=Treasure.WAND_FIREBALL), MonsterTalkReply.R_PAIN, Maneuver.TALK.value)

    assert "stolen" not in text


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


def test_a_new_tenant_brings_a_little_hoard_of_2_to_11_gold():
    feature = Feature(7, HERE, FeatureType.DUNGEON, guardian_monster=Monster.TROLL)
    feature.looted = True
    with patch("ak_engine.turn.monster_raids.REPOPULATION_CHANCE", 1.0):
        assert maybe_repopulate_dead_feature(feature, random.Random(1))
    assert feature.treasure is Treasure.GOLD_HOARD_SMALL
    assert GOLD_HOARD_PAYOUT[feature.treasure] == (2, 11)

    state = _world(treasure=feature.treasure)
    _search(state, MonsterTalkReply.R_PAIN, Maneuver.TALK.value)
    _, text = _search(state, MonsterTalkReply.R_PAIN, Maneuver.FULFILL.value)

    assert "stolen" not in text
    assert state.features[7].treasure is None
    assert 5002 - 5 <= state.kingdoms[1].treasury <= 5011
