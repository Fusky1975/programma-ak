"""Quest speeches and fulfilments as the report tells them (checked quest by quest)."""

import random
from unittest.mock import patch

import pytest

from ak_engine.models.enums import ActionCode
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.alignment import Alignment
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import (
    _space_after_stops,
    render_guardian_quest_fulfilled,
    render_guardian_talk_offer,
)
from ak_engine.turn.encounter import MonsterTalkReply
from ak_engine.turn.turn_processor import TurnLeader, run_turn


@pytest.mark.parametrize(
    "raw,spaced",
    [
        ('"I will check."Take it.', '"I will check." Take it.'),
        ('He grinned."I assure you', 'He grinned. "I assure you'),
        ("'What am I?'If you know", "'What am I?' If you know"),
        ('e.g., "SA Tell me"', 'e.g., "SA Tell me"'),
        ("threw... a 7.Invisible hands", "threw... a 7. Invisible hands"),
        ("(Cautious, etc.)A Coward", "(Cautious, etc.) A Coward"),
        ('help".immediately, Ann', 'help". Immediately, Ann'),
        ('"What?" said the Lich.', '"What?" said the Lich.'),
    ],
)
def test_sentences_run_together_in_the_prose_files_are_spaced(raw, spaced):
    assert _space_after_stops(raw) == spaced


def test_the_explore_all_quest_names_the_province_it_frees():
    lines = render_guardian_quest_fulfilled(
        "Ann", "Black Dragon", MonsterTalkReply.R_EXPALL, treasure_name="Wand of Fire", feature_name="Dungeon",
        king_name="Ann", possessive="her", rng=random.Random(1), province_name="Cardolan",
    )

    text = " ".join(lines)
    assert "@" not in text and "Cardolan" in text


@pytest.mark.parametrize("truce", [True, False])
def test_a_raiding_monster_offers_to_stop_before_the_gods_note(truce):
    lines = render_guardian_talk_offer(
        "Ann", "Black Dragon", MonsterTalkReply.R_PAIN, province_name="Cardolan", treasure_name="Wand of Fire",
        feature_name="Dungeon", rng=random.Random(1), truce=truce,
    )

    text = " ".join(lines)
    assert ("also offered to stop" in text) is truce
    if truce and "(The Gods" in text:
        assert text.index("also offered to stop") < text.index("(The Gods")


def test_a_journey_noticed_only_at_the_end_of_the_turn_is_told_with_the_heros_last_phase():
    state = GameState(board_width=8, board_height=8)
    state.turn_number = 3
    here = HexCoord(1, 1)
    state.add_kingdom(KingdomState(1, "Cardolan", Race.HUMAN, Alignment.GOOD, here))
    state.add_province(ProvinceState(here, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_leader(LeaderState(1, 1, "Ann", here, is_king=True))
    plan = ActionPlan(1, [PlanSegment(0, 0, (), {"P0": PlanPhase(label="P0", action=ActionCode.PRACTICE, obj=0, extra=[])})])
    seen = []

    def note(state, leader_id=None, phase_label=""):
        if leader_id is None:  # only the end-of-turn sweep finds the hero there
            state.quest_visits.append((1, Treasure.QUEST_RA_COFFIN, here, phase_label))
        else:
            seen.append(leader_id)

    with patch("ak_engine.turn.plan_dispatch.note_quest_visits", note), patch(
        "ak_engine.turn.turn_processor.note_quest_visits", note
    ):
        run_turn([TurnLeader(Leader(1, "Ann", plan), 1)], state, board_width=8, rng=random.Random(1))

    assert [label for *_rest, label in state.quest_visits] == ["P0"]
