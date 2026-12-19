"""Small report fixes from the King 1 report of turn 3 of playtest 0__ (SE0__T3.K1)."""

from __future__ import annotations

import random
import re

from ak_engine.models.monster import Monster
from ak_engine.models.treasure import Treasure
from ak_engine.models.map import HexCoord
from ak_engine.report.turn_report import (
    _rumor_quest_phrase,
    describe_random_encounter,
    render_explore_continued,
)
from ak_engine.turn.random_encounter_execution import RandomEncounterResult
from ak_engine.models.game_state import GameState


def test_the_genie_description_has_no_typo():
    from ak_engine.models.monster import MONSTER_DESCRIPTION

    assert "amd" not in MONSTER_DESCRIPTION[Monster.GENIE]
    assert "five magical abilities and they may sometimes" in MONSTER_DESCRIPTION[Monster.GENIE]


def test_exploration_gained_while_marching_has_a_space_after_the_full_stop():
    texts = {render_explore_continued("Jamielle", "Ahdogast", 100, random.Random(seed)) for seed in range(60)}
    assert all(". " in text or "." not in text.rstrip(".") for text in texts)
    assert not any(re.search(r"[.!?][A-Z0-9]", text) for text in texts)


def test_a_hero_who_fled_a_wandering_monster_is_told_to_have_got_away():
    """User report SE0__T3.K1: 'a Giant Wasp suddenly came at Presto like a bolt from the blue', and nothing else."""

    state = GameState()
    coord = HexCoord(3, 3)
    result = RandomEncounterResult(
        leader_id=1, coord=coord, terrain_roll_succeeded=True, monster=Monster.GI_WASP,
        combat_occurred=True, hero_fled=True,
    )
    lines = describe_random_encounter(result, state, "Presto", random.Random(1))

    assert len(lines) >= 2
    assert "Presto" in lines[-1] and ("fled" in lines[-1] or "flee" in lines[-1].lower() or "discretion" in lines[-1])


def test_a_quest_in_a_rumor_is_explained():
    phrase = _rumor_quest_phrase(Treasure.QUEST_GODS_FULFILL)
    assert phrase == "a quest, the Gods Quest: a hero must investigate the strange Gods"
    assert _rumor_quest_phrase(Treasure.WAND_FIREBALL) is None




def test_a_rumor_about_a_quest_item_explains_the_quest_and_has_no_double_article():
    from test_turn_report import ScriptedRandom, _rumor_state_with_feature

    from ak_engine.models.enums import ActionCode
    from ak_engine.report.turn_report import describe_rumor
    from ak_engine.turn.rumor import Rumor, RumorContent

    coord = HexCoord(9, 9)
    state, feature = _rumor_state_with_feature(coord, treasure=Treasure.QUEST_GODS_FULFILL)
    rumor = Rumor(
        rumor_id=1, kingdom_id=1, leader_id=1, source_action=ActionCode.EXPLORE, content=RumorContent.ITEM,
        feature_id=feature.feature_id, is_true=True, described_coord=coord, described_treasure=Treasure.QUEST_GODS_FULFILL,
    )

    line = describe_rumor(rumor, state, "Aldric", board_width=10, rng=ScriptedRandom([0.1] * 10, choice_indices=[0]))

    assert "the The" not in line and "the a quest" not in line
    assert "a quest, the Gods Quest: a hero must investigate the strange Gods" in line
