"""Search with a stealth plan (Invisibility, Steal, Flee): the guardian reacts only after a failed theft."""

from __future__ import annotations

import random
from unittest.mock import patch

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, Maneuver, Spell
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.game_state import GameState, KingdomState, LeaderState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord
from ak_engine.models.monster import Monster
from ak_engine.models.race import Race
from ak_engine.models.temper import Temper
from ak_engine.report.turn_report import describe_search
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import execute_search
from ak_engine.webapp.turn_processing import _order_outcome_note

PLACE = HexCoord(8, 5)


def _state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "K", Race.HUMAN, Alignment.EVIL, PLACE))
    raw = [0] * 31
    for ability, level in ((Ability.THIEF, 2), (Ability.ILLUSION, 2), (Ability.MELEE, 1)):
        raw[ability.value * 2] = level
        raw[ability.value * 2 + 1] = level
    state.add_leader(
        LeaderState(
            1, 1, "Prova", PLACE, skills=SkillTable(raw_values=raw), alignment=Alignment.EVIL,
            temper=Temper.BERSERK, is_king=True,
        )
    )
    state.add_feature(
        Feature(
            feature_id=5, coord=PLACE, kind=FeatureType.CASTLE, guardian_monster=Monster.WEREWOLF,
            guardian_alignment=Alignment.EVIL,
        )
    )
    return state


def _stealth_request() -> SearchRequest:
    return SearchRequest(
        feature_id=5,
        unconfirmed_extra0=0,
        tactics=[
            SearchTactic(maneuver=Maneuver.CAST, sub_object=Spell.INVISIBILITY.value),
            SearchTactic(maneuver=Maneuver.STEAL),
            SearchTactic(maneuver=Maneuver.FLEE),
        ],
    )


def _run(*, theft: bool, evaded: bool = False, seed: int = 3):
    state = _state()
    with patch("ak_engine.turn.search_execution.resolve_steal_attempt", return_value=theft), patch(
        "ak_engine.turn.search_execution.resolve_steal_evasion", return_value=evaded
    ):
        result = execute_search(state, 1, _stealth_request(), random.Random(seed))
    text = "\n".join(
        describe_search(
            result, state=state, character_name="Prova", feature_name="the Chandrapur",
            rng=random.Random(seed), leader_id=1,
        )
    )
    return result, text


def test_successful_theft_keeps_the_guardian_unaware_and_the_flight_is_automatic():
    result, text = _run(theft=True)
    assert result.theft_succeeded
    assert "closed to" not in text
    assert "magically blocked" not in text
    assert "perceived" not in text


def test_failed_theft_unnoticed_also_ends_with_an_automatic_flight():
    result, text = _run(theft=False, evaded=True)
    assert not result.theft_succeeded
    assert "closed to" not in text
    assert "perceived" not in text


def test_caught_thief_is_reported_with_the_starting_range():
    result, text = _run(theft=False, evaded=False)
    assert not result.theft_succeeded
    assert "perceived by the Werewolf" in text
    assert any("caught: the fight starts at" in note for note in result.steal_notes)


def test_steal_notes_record_the_chance_and_the_rolls():
    result, _ = _run(theft=False, evaded=False)
    joined = " ".join(result.steal_notes)
    assert "chance" in joined and "Thief level" in joined


def test_order_outcome_note_for_search_prints_the_steal_notes():
    result, _ = _run(theft=False, evaded=False)
    note = _order_outcome_note(result)
    assert note is not None and "Steal" in note
