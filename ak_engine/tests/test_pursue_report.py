"""PURSUE, end to end: the order, the journey, the catch-up, the meeting and what the report tells of each (never mute)."""

from __future__ import annotations

import random
import re

import pytest

from ak_engine.models.enums import ActionCode, Maneuver
from ak_engine.models.map import HexCoord
from ak_engine.turn.pursue_execution import execute_pursue
from ak_engine.turn.turn_processor import TurnLeader, run_turn

from test_steal_hero_report import _action_report, _letter, _scenario
from test_turn_processor import BOARD_WIDTH, ORIGIN, TARGET, _leader_with_phase
from ak_engine.models.army_type import ArmyType
from ak_engine.models.game_state import ArmyState
from ak_engine.models.plan import PlanPhase
from ak_engine.turn.combat import Quality

FAR = HexCoord(8, 6)


def _run(seed, *, plan=(Maneuver.TALK.value,), where=ORIGIN, pursuer_army=False, target_army=False, king_target=False):
    state, _ = _scenario(ActionCode.PURSUE, victim_is_king=king_target)
    state.leaders[20].location = where
    if pursuer_army:
        state.add_army(ArmyState(301, 1, ArmyType.GARRISON, Quality.GREEN, ORIGIN, commanded_by=10))
    if target_army:
        state.add_army(ArmyState(302, 2, ArmyType.GARRISON, Quality.GREEN, where, commanded_by=20))
    phase = PlanPhase(label="P0", action=ActionCode.PURSUE, obj=20, extra=[0, *plan, -1])
    leader = _leader_with_phase(10, "Thorin", "P0", phase)
    result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
    return state, result


def _text(state, result, kingdom_id=1, king=False):
    return _action_report(result, state, kingdom_id) if king else _letter(result, state, kingdom_id)


def test_a_caught_target_is_told_as_the_real_reports_tell_it() -> None:
    """"I travelled in search of Kahn. I journeyed to Quantara Roo. I caught up with Kahn in Quantara Roo. I scouted for Kahn in
    the province of Quantara Roo. I encountered Kahn. I talked to Kahn."""

    found = 0
    for seed in range(1, 30):
        state, result = _run(seed, where=TARGET)
        text = _text(state, result)
        if "caught up with Mirela" not in text:
            continue
        found += 1
        order = [
            re.search(r"(travelled|journeyed|wandered) in search of Mirela", text),
            re.search(r"caught up with Mirela in", text),
            re.search(r"(scouted|looked|searched)[^.]* (for|throughout)[^.]*Mirela|Mirela[^.]*\.", text[text.find("caught up"):]),
            re.search(r"I encountered Mirela\.", text),
        ]
        assert all(order), text
        assert order[0].start() < order[1].start() < order[3].start()
    assert found


def test_the_target_reads_that_he_was_encountered() -> None:
    for seed in range(1, 20):
        state, result = _run(seed, where=TARGET)
        if "caught up with Mirela" in _text(state, result):
            assert "Thorin encountered me." in _text(state, result, 2)
            return
    raise AssertionError("never caught up")


def test_a_chase_that_does_not_catch_up_is_never_mute() -> None:
    """The pursuer still moves toward the target each phase, and each step is told ("wandered in search of X. travelled to Y")."""

    wandered = 0
    for seed in range(1, 25):
        state, result = _run(seed, where=FAR)
        text = _text(state, result)
        assert "in search of Mirela" in text, (seed, text)
        assert re.search(r"(travelled to|journeyed to|moved into|rode into|sailed into|cruised over to) ", text), text
        wandered += "wandered in search of Mirela" in text or "travelled in search of Mirela" in text
    assert wandered


def test_the_chase_steps_one_province_when_the_first_phase_does_not_catch_up() -> None:
    state, _ = _scenario(ActionCode.PURSUE)
    state.leaders[20].location = FAR
    from ak_engine.turn.challenge_pursue_decode import PursueRequest
    from ak_engine.turn.search_decode import SearchTactic

    request = PursueRequest(target_character_id=20, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.TALK)])
    for seed in range(1, 40):
        state, _ = _scenario(ActionCode.PURSUE)
        state.leaders[20].location = FAR
        result = execute_pursue(state, 10, request, random.Random(seed))
        if not result.caught_up:
            assert state.leaders[10].location != ORIGIN
            assert result.pursuer_location == state.leaders[10].location
            assert result.pursuer_start_location == ORIGIN
            return
    raise AssertionError("always caught up")


def test_a_pursuer_with_an_army_after_an_armyless_target_decides_not_to_pursue() -> None:
    state, result = _run(1, pursuer_army=True)
    assert "I decided not to pursue Mirela after learning that he led no armies." in _text(state, result)


def test_an_army_leader_target_refuses_an_attacking_plan_with_the_original_sentence() -> None:
    state, result = _run(1, plan=(Maneuver.MELEE.value,), target_army=True)
    text = _text(state, result)
    assert "caught up with Mirela" in text
    assert "I could not encounter Mirela because Mirela led an army and I didn't." in text
    assert "I encountered Mirela" not in text


def test_a_peaceful_plan_meets_an_army_leader_and_a_king() -> None:
    state, result = _run(1, target_army=True)
    assert "I encountered Mirela." in _text(state, result)
    state, result = _run(1, king_target=True)
    assert "I encountered Mirela." in _text(state, result)


def test_the_victim_never_reads_the_search_nor_the_journey_of_the_pursuer() -> None:
    state, result = _run(2, where=TARGET)
    text = _text(state, result, 2)
    assert "in search of Thorin" not in text and "in search of Mirela" not in text and "caught up" not in text
