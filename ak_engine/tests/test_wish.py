"""The Wish a Genie grants: the words SA-yed pick the item, the Genie stays and grants no other."""

import random
from unittest.mock import patch

import pytest

from ak_engine.models.feature import Feature, FeatureType, MonsterEngagementState
from ak_engine.models.game_state import GameState, LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.models.monster import MONSTER_RUNTIME_PROFILE, Monster
from ak_engine.models.treasure import TREASURE_NAME, Treasure
from ak_engine.orchestrator import process_turn
from ak_engine.turn.encounter import MonsterTalkReply, monster_talk_reply_eligible
from ak_engine.turn.monster_raids import ensure_wish_genie, maybe_repopulate_dead_feature, resolve_monster_raid_reply
from ak_engine.turn.search_execution import Maneuver, wished_item
from ak_engine.worldgen.generate_new_game import generate_new_game
from ak_engine.worldgen.pascal_random import PascalRandom
from test_generate_new_game import _setup
from test_robbed_guardians import _search, _world

MAGIC_ITEMS = [treasure for treasure in Treasure if treasure.value < Treasure.GOLD_HOARD_LARGE.value]


def _every_item_in_the_world():
    state = GameState(board_width=8, board_height=8)
    for number, treasure in enumerate(MAGIC_ITEMS, start=1):
        state.add_feature(Feature(number, HexCoord(1, 1), FeatureType.CRYPT, guardian_monster=Monster.TROLL, treasure=treasure))
    return state


@pytest.mark.parametrize("words", ["{}", "I wish for the {}", "Hail, mighty one. Give me {} please"])
def test_every_item_can_be_wished_for_by_its_name(words):
    state = _every_item_in_the_world()

    for treasure in MAGIC_ITEMS:
        assert wished_item(state, words.format(TREASURE_NAME[treasure])) is treasure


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
    state = _every_item_in_the_world()

    assert wished_item(state, words) is treasure


def test_a_sword_wished_for_is_a_sword():
    state = _every_item_in_the_world()

    assert "Sword " in TREASURE_NAME[wished_item(state, "a sword")] + " "


def _wish_world():
    state = _world(monster=Monster.GENIE, treasure=Treasure.WEAPON_2, state_of=MonsterEngagementState.BOLD)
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
    assert state.features[9].treasure is Treasure.WAND_FIREBALL  # the one in its place stays there
    assert "the Wand of Fire appeared" in text and "was gone" not in text


@pytest.mark.parametrize("words", ["xyz", "a million gold", "a wand of healing", "Hail, mighty one"])
def test_a_wish_for_what_there_is_not_is_not_granted(words):
    state = _every_item_in_the_world()

    assert wished_item(state, words) is None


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


def _wish(state, item, **kwargs):
    return _search(state, MonsterTalkReply.R_WISH, Maneuver.SAY.value, item, Maneuver.FULFILL.value, **kwargs)


def test_the_genie_stays_keeps_its_treasure_and_grants_no_other_wish():
    state = _wish_world()
    _wish(state, "Wand of Fire")
    genie = state.features[7]
    assert not genie.looted and genie.treasure is Treasure.WEAPON_2 and genie.wish_granted

    for tactics in ((Maneuver.TALK.value,), (Maneuver.SAY.value, "Excalibur", Maneuver.FULFILL.value)):
        _, text = _search(state, MonsterTalkReply.R_WISH, *tactics)

        assert "I have already granted a wish" in text and "one wish. You may have" not in text
    assert genie.pending_deal_leader_id is None
    assert [item.treasure for item in state.items_held_by(1)] == [Treasure.WAND_FIREBALL]


def test_a_wished_item_takes_the_highest_number_yet():
    state = _wish_world()  # places up to #9

    _wish(state, "Excalibur")

    assert [item.item_id for item in state.items_held_by(1)] == [10]


def test_an_item_in_another_characters_hands_is_the_only_one_there_are_two_of():
    state = _wish_world()
    state.add_leader(LeaderState(3, 1, "Cid", HexCoord(5, 5)))
    held = state.add_item(Treasure.LEADERSHIP_HUMAN, 3)

    _wish(state, "Excalibur")

    assert held.owner_leader_id == 3
    assert [item.treasure for item in state.items_held_by(1)] == [Treasure.LEADERSHIP_HUMAN]


def test_no_monster_draws_a_wish():
    for monster in MONSTER_RUNTIME_PROFILE:
        if monster.value == 0:
            continue
        drawn = {resolve_monster_raid_reply(monster, feature_id, None) for feature_id in range(1, 231)}

        assert MonsterTalkReply.R_WISH not in drawn, monster
        assert monster_talk_reply_eligible(MonsterTalkReply.R_WISH, monster) == (monster is Monster.GENIE), monster


def _lairs(*monsters, kind=FeatureType.TOWER):
    state = GameState(board_width=8, board_height=8)
    for number, monster in enumerate(monsters, start=1):
        state.add_feature(Feature(number, HexCoord(1, 1), kind, guardian_monster=monster))
    return state


def _wish_lairs(state):
    return [f.feature_id for f in state.features.values() if f.guardian_talk_reply_id == MonsterTalkReply.R_WISH.value]


@pytest.mark.parametrize("seed", range(5))
def test_every_new_world_has_one_wish_genie(seed):
    state, kings = _setup()

    generate_new_game(PascalRandom(seed), state, kings)

    (number,) = _wish_lairs(state)
    assert number == state.wish_genie_feature_id and state.features[number].guardian_monster is Monster.GENIE


def test_among_several_genies_only_one_grants_the_wish():
    state = _lairs(Monster.GENIE, Monster.GENIE, Monster.GENIE, Monster.TROLL)

    ensure_wish_genie(state, random.Random(1))
    ensure_wish_genie(state, random.Random(2))

    assert _wish_lairs(state) == [state.wish_genie_feature_id] and state.wish_genie_feature_id in (1, 2, 3)


def test_with_no_genie_one_moves_into_a_lair_no_king_knows():
    state = _lairs(Monster.TROLL, Monster.TROLL)
    state.features[1].discovered_by_kingdom[1] = 1

    ensure_wish_genie(state, random.Random(1))

    assert state.wish_genie_feature_id == 2 and state.features[2].guardian_monster is Monster.GENIE
    assert state.features[1].guardian_monster is Monster.TROLL


def test_a_slain_wish_genie_takes_the_wish_with_it():
    state = _lairs(Monster.GENIE, Monster.GENIE)
    ensure_wish_genie(state, random.Random(1))
    slain = state.features[state.wish_genie_feature_id]
    slain.looted, slain.guardian_talk_reply_id = True, None

    ensure_wish_genie(state, random.Random(1))

    assert _wish_lairs(state) == []


def test_processing_a_turn_gives_an_older_game_its_wish_genie():
    state = _world(treasure=Treasure.WEAPON_2, monster=Monster.GENIE)

    process_turn(state, [], board_width=8, rng=random.Random(1))

    assert state.wish_genie_feature_id == 7 and _wish_lairs(state) == [7]


def test_a_wish_once_drawn_by_another_monster_is_drawn_again():
    state = _world(treasure=Treasure.WEAPON_2)
    state.features[7].guardian_talk_reply_id = MonsterTalkReply.R_WISH.value

    _search(state, MonsterTalkReply.R_PAIN, Maneuver.TALK.value)

    assert state.features[7].guardian_talk_reply_id == MonsterTalkReply.R_PAIN.value


def test_a_new_tenant_has_its_wish_to_give():
    state = _wish_world()
    genie = state.features[7]
    genie.looted, genie.wish_granted = True, True

    with patch("ak_engine.turn.monster_raids.REPOPULATION_CHANCE", 1.0):
        assert maybe_repopulate_dead_feature(genie, random.Random(1))

    assert genie.wish_granted is False
