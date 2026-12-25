"""The Wish a monster grants: the words SA-yed pick the item, and the monster leaves the earth."""

import pytest

from ak_engine.models.feature import Feature, FeatureType, MonsterEngagementState
from ak_engine.models.game_state import GameState, LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.models.monster import Monster
from ak_engine.models.treasure import TREASURE_NAME, Treasure
from ak_engine.turn.encounter import MonsterTalkReply
from ak_engine.turn.search_execution import Maneuver, wished_item
from test_robbed_guardians import _search, _world

MAGIC_ITEMS = [treasure for treasure in Treasure if treasure.value < Treasure.GOLD_HOARD_LARGE.value]


def _every_item_in_the_world():
    state = GameState(board_width=8, board_height=8)
    for number, treasure in enumerate(MAGIC_ITEMS, start=1):
        state.add_feature(Feature(number, HexCoord(1, 1), FeatureType.CRYPT, guardian_monster=Monster.TROLL, treasure=treasure))
    return state, Feature(99, HexCoord(1, 1), FeatureType.DUNGEON, guardian_monster=Monster.SPHINX)


@pytest.mark.parametrize("words", ["{}", "I wish for the {}", "Hail, mighty one. Give me {} please"])
def test_every_item_can_be_wished_for_by_its_name(words):
    state, lair = _every_item_in_the_world()

    for treasure in MAGIC_ITEMS:
        assert wished_item(state, lair, words.format(TREASURE_NAME[treasure]))[0] is treasure


@pytest.mark.parametrize(
    "words, treasure",
    [
        ("a fireball wand", Treasure.WAND_FIREBALL),
        ("I wish for a book of necromancy", Treasure.BOOK_NECROMANCY),
        ("amulet against necromancy", Treasure.AMULET_ANTI_NECROMANCY),
        ("a book of thievery", Treasure.BOOK_THIEF),
        ("phantasmal armies", Treasure.WAND_ILLUS_ARMIES),
        ("earthquake wand", Treasure.WAND_EARTHQUAKE),
        ("the best sword against undead", Treasure.WEAPON_1),
        ("an elf bow", Treasure.LEADERSHIP_ELVEN),
    ],
)
def test_an_item_can_be_wished_for_by_what_it_does(words, treasure):
    state, lair = _every_item_in_the_world()

    assert wished_item(state, lair, words)[0] is treasure


def test_a_sword_wished_for_is_a_sword():
    state, lair = _every_item_in_the_world()

    assert "Sword " in TREASURE_NAME[wished_item(state, lair, "a sword")[0]] + " "


def _wish_world():
    state = _world(treasure=Treasure.WEAPON_2, state_of=MonsterEngagementState.BOLD)
    for number, treasure in ((8, Treasure.BOOK_TACTICAL), (9, Treasure.WAND_FIREBALL)):
        state.add_feature(
            Feature(number, HexCoord(5, 5), FeatureType.CRYPT, guardian_monster=Monster.TROLL, treasure=treasure)
        )
    _search(state, MonsterTalkReply.R_WISH, Maneuver.TALK.value)
    return state


def test_a_greeting_before_the_wish_does_not_take_its_place():
    state = _wish_world()
    greeting = (Maneuver.SAY.value, "Hail, mighty one", Maneuver.SAY.value, "I wish for the Wand of Fire")

    _, text = _search(state, MonsterTalkReply.R_WISH, *greeting, Maneuver.FULFILL.value)

    assert [item.treasure for item in state.items_held_by(1)] == [Treasure.WAND_FIREBALL]
    assert state.features[9].treasure is None and state.features[7].looted
    assert "was gone" in text and "swore off" not in text


@pytest.mark.parametrize("words", ["xyz", "a million gold", "a wand of healing", "Hail, mighty one"])
def test_a_wish_for_what_there_is_not_is_not_granted(words):
    state, lair = _every_item_in_the_world()

    assert wished_item(state, lair, words) is None


def test_any_item_can_be_wished_for_even_if_it_lies_nowhere():
    state = _wish_world()

    _search(state, MonsterTalkReply.R_WISH, Maneuver.SAY.value, "I wish for Excalibur", Maneuver.FULFILL.value)

    assert [item.treasure for item in state.items_held_by(1)] == [Treasure.LEADERSHIP_HUMAN]
    assert state.features[9].treasure is Treasure.WAND_FIREBALL


def test_a_wish_that_names_nothing_can_be_made_again():
    state = _wish_world()

    _, text = _search(state, MonsterTalkReply.R_WISH, Maneuver.SAY.value, "a million gold", Maneuver.FULFILL.value)

    assert "There is no such thing in all the world" in text
    assert state.features[7].pending_deal_leader_id == 1 and not state.features[7].looted
    assert state.items_held_by(1) == []


@pytest.mark.parametrize(
    "reply, told",
    [(MonsterTalkReply.R_WISH, "That wish is not for you"), (MonsterTalkReply.R_PAIN, "That bargain is not for you")],
)
def test_another_hero_of_the_realm_is_told_the_deal_is_not_for_him(reply, told):
    state = _world(treasure=Treasure.WEAPON_2)
    state.add_leader(LeaderState(3, 1, "Cid", HexCoord(5, 5)))
    _search(state, reply, Maneuver.TALK.value)
    state.leaders[1].location = HexCoord(5, 5)
    state.leaders[3].location = HexCoord(1, 1)

    _, text = _search(state, reply, Maneuver.SAY.value, "Excalibur", Maneuver.FULFILL.value, hero=3)

    assert told in text and "another hero of your realm" in text and "Fulfill what" not in text
    assert state.features[7].pending_deal_leader_id == 1
