"""Orders that cannot be carried out are told in the report with ILLEG.X2's own words instead of vanishing."""

from __future__ import annotations

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import ActionCode
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.army_type import ArmyType
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.report.turn_report import describe_turn_results
from ak_engine.turn.cast_execution import CastExecutionResult
from ak_engine.turn.challenge_execution import ChallengeExecutionResult
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest, PursueRequest
from ak_engine.turn.combat import Quality
from ak_engine.turn.hire_fire_decode import FireRequest, HireRequest
from ak_engine.turn.move_execution import MovementExhaustedError
from ak_engine.turn.plan_dispatch import FireExecutionResult, HireExecutionResult, PhaseDispatchResult
from ak_engine.turn.pursue_execution import PursueExecutionResult
from ak_engine.turn.trade_decode import TradeRequest
from ak_engine.turn.trade_execution import TradeExecutionResult
from ak_engine.turn.trail_decode import TrailRequest
from ak_engine.turn.trail_execution import TrailExecutionResult
from ak_engine.turn.use_mi_decode import UseMIRequest
from ak_engine.turn.use_mi_execution import UseMIExecutionResult

HERE = HexCoord(2, 2)


def _state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testland", Race.HUMAN, Alignment.NEUTRAL, HERE))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Capital"))
    state.add_province(ProvinceState(HexCoord(3, 2), Terrain.PLAINS, Race.HUMAN, name="Faraway"))
    state.add_leader(LeaderState(1, 1, "Aldric", HERE, is_king=True))
    state.add_leader(LeaderState(32, 1, "Borin", HERE))
    return state


def _lines(state: GameState, action, result=None, error=None) -> list[str]:
    entry = PhaseDispatchResult(leader_id=1, segment_index=0, phase_label="P0", action=action, result=result, error=error)
    return describe_turn_results([entry], state, random.Random(1))


def test_a_refused_hire_says_why_in_the_original_words():
    state = _state()
    for reason, text in (
        ("hero already in service", "Aldric could not hire Borin because he was already employed by a King."),
        ("not co-located", "Aldric could not hire Borin because he was not in the same province."),
        ("hero rules his own province", "Aldric could not hire Borin because he rules his own province."),
        ("insufficient treasury", "Aldric could not hire Borin because there wasn't enough gold to pay Borin."),
    ):
        result = HireExecutionResult(HireRequest(hero_id=32, gold_offer=2), hired=False, reason=reason)
        assert _lines(state, ActionCode.HIRE, result) == [text], reason


def test_a_refused_fire_says_why():
    state = _state()
    for reason, text in (
        ("not this Kingdom's Hero", "Aldric could not fire Borin. He was not employed by Aldric's kingdom."),
        ("not co-located", "Aldric could not fire Borin because only a King can fire a character in a different province."),
    ):
        result = FireExecutionResult(FireRequest(hero_id=32), fired=False, reason=reason)
        assert _lines(state, ActionCode.FIRE, result) == [text], reason


def test_a_give_to_someone_in_another_province_or_dead_says_so():
    state = _state()
    state.leaders[32].location = HexCoord(3, 2)
    result = TradeExecutionResult(applied=False, reason="not co-located with recipient", request=TradeRequest(obj=5, target_leader_id=32))
    assert _lines(state, ActionCode.TRADE, result) == ["Aldric could not give anything to Borin because they are in different provinces."]
    state.remove_leader(32)
    result = TradeExecutionResult(applied=False, reason="recipient not found", request=TradeRequest(obj=5, target_leader_id=32))
    assert _lines(state, ActionCode.TRADE, result) == ["Aldric could give nothing to Borin because Borin was dead and buried."]


def test_use_mi_of_an_item_not_owned_says_so():
    state = _state()
    result = UseMIExecutionResult(applied=False, reason="leader does not possess this item", request=UseMIRequest(item_instance_id=77, target=0))
    assert _lines(state, ActionCode.USE_MI, result) == ["Aldric could not use magic item 77 to cast a spell because Aldric didn't own it."]


def test_pursue_and_trail_refusals_are_told():
    state = _state()
    state.add_army(ArmyState(5, 1, ArmyType.BOWMEN, Quality.AVERAGE, HERE, commanded_by=32))
    pursue = PursueExecutionResult(caught_up=False, reason="army-leading mismatch, order ignored", request=PursueRequest(32, 0))
    assert _lines(state, ActionCode.PURSUE, pursue) == ["Aldric could not encounter Borin because he led an army and Aldric didn't."]
    trail = TrailExecutionResult(spied_on=False, reason="a character leading an army may not be ordered to Trail", request=TrailRequest(32, 0))
    assert _lines(state, ActionCode.TRAIL, trail) == ["Aldric could not trail Borin because Aldric led an army."]


def test_a_challenge_of_someone_not_in_the_province_says_it_could_not_find_him():
    state = _state()
    state.leaders[32].location = HexCoord(3, 2)
    result = ChallengeExecutionResult(accepted=False, reason="not co-located", request=ChallengeRequest(32, 0))
    text = " ".join(_lines(state, ActionCode.CHALLENGE, result))
    assert "Aldric could not find Borin in Capital, and so could not encounter Borin." in text


def test_a_move_with_no_movement_left_is_told_as_further_than_the_army_could_move():
    state = _state()
    error = MovementExhaustedError(origin_coord=HERE, destination_coord=HexCoord(3, 2))
    text = " ".join(_lines(state, ActionCode.LMOVE, None, error))
    assert "further than" in text and "could move" in text and "Faraway" in text and "Aldric" in text


# -- a guard on real orders: no order of a real turn may stay mute ---------------------------------------------------------


def test_the_cast_of_a_leader_killed_earlier_in_the_turn_is_not_told_as_a_failed_spell():
    from ak_engine.models.enums import Spell
    from ak_engine.turn.cast_decode import CastRequest
    from ak_engine.turn.cast_execution import CastExecutionResult

    state = _state()
    request = CastRequest(spell=Spell.BLESS, target=0)
    dead = CastExecutionResult(request, applied=False, reason="acting leader not found")
    assert [line for line in _lines(state, ActionCode.CAST, dead) if line.strip()] == []
    # an ordinary failed cast of a living caster is still told
    failed = CastExecutionResult(request, applied=False, reason="spell failed")
    assert [line for line in _lines(state, ActionCode.CAST, failed) if line.strip()]

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

from ak_engine.models.enums import ABILITY_NAME  # noqa: E402
from ak_engine.parser.gw_world import parse_gw_armies, parse_gw_leaders, parse_gw_world  # noqa: E402
from ak_engine.parser.gw_world_bridge import bridge_new_game_state  # noqa: E402
from ak_engine.parser.k1_moves import parse_k1_moves_file  # noqa: E402
from ak_engine.turn.kingdom_bridge import sync_leaders_from_kingdom  # noqa: E402
from ak_engine.turn.move_execution import MoveExecutionResult  # noqa: E402
from ak_engine.turn.plan_dispatch import NoOpResult  # noqa: E402
from ak_engine.turn.turn_processor import TurnLeader, run_turn  # noqa: E402

_WORLDS = Path(__file__).parent / "fixtures" / "world" / "G3"
_ORDERS = Path(__file__).resolve().parents[2]  # the repository root holds the real AK3__T*.K1 move files


def _is_told_elsewhere_or_by_design(entry: PhaseDispatchResult) -> bool:
    if entry.action in (None, ActionCode.WAIT, ActionCode.NO_ACTION, ActionCode.MOVE_ABORT):
        return True  # sentinels are told by their own recorders; a Wait or No Action has nothing to tell
    result = entry.result
    if isinstance(result, NoOpResult):
        return True  # the acting leader was already dead
    if isinstance(result, CastExecutionResult) and result.reason == "acting leader not found":
        return True  # the Cast of a leader who died earlier in the turn: nothing to tell
    if entry.error is not None and isinstance(entry.error, KeyError):
        return True  # the order of a leader who died earlier in the turn
    if isinstance(result, MoveExecutionResult) and (result.battle_report is not None or result.stopped_chasing):
        return True  # the battle is told in its block
    return False


@pytest.mark.parametrize("turn", range(1, 11))
def test_no_order_of_a_real_turn_stays_mute(turn):
    world = _WORLDS / f"GW3__T{turn}"
    orders = _ORDERS / f"AK3__T{turn}.K1"
    if not world.exists() or not orders.exists():
        pytest.skip("real world/order files not in this checkout")
    state, _ = bridge_new_game_state(parse_gw_leaders(world), parse_gw_world(world), parse_gw_armies(world), turn_number=turn)
    kingdom = parse_k1_moves_file(orders)
    report = sync_leaders_from_kingdom(kingdom, state)
    turn_leaders = [TurnLeader(leader, kingdom.kingdom_id) for leader in kingdom.leaders if leader.leader_id not in report.not_found_leader_ids]
    rng = random.Random(turn)
    results = run_turn(turn_leaders, state, board_width=state.board_width, rng=rng)
    mute = []
    for entry in results:
        if _is_told_elsewhere_or_by_design(entry):
            continue
        lines = describe_turn_results([entry], state, rng, ability_names=ABILITY_NAME, board_width=state.board_width)
        if not [line for line in lines if line.strip()]:
            mute.append((entry.leader_id, entry.phase_label, entry.action, type(entry.result).__name__))
    assert mute == []


# Notices that the turn writes into the game state for a report to tell: if a new one is added and no report code reads
# it, it would stay mute. ``spy_force_reports`` is internal bookkeeping (who already spied where), not something to tell.
_NOT_FOR_THE_REPORT = {"spy_force_reports"}


def test_every_notice_the_turn_records_is_read_by_some_report():
    import dataclasses

    src = Path(__file__).resolve().parents[1] / "src" / "ak_engine"
    sources = "\n".join(path.read_text() for folder in ("report", "webapp") for path in (src / folder).rglob("*.py"))
    keys = ("notice", "note", "event", "lines", "report", "log", "message", "blocks", "news")
    unread = [
        field.name
        for field in dataclasses.fields(GameState)
        if any(key in field.name for key in keys) and field.name not in _NOT_FOR_THE_REPORT and field.name not in sources
    ]
    assert unread == []
