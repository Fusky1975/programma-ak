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
from ak_engine.turn.cast_execution import CastExecutionResult  # noqa: F401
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
        ("hero already in service", "Aldric could not hire Borin because he was already employed by King Aldric."),
        ("not co-located", "Aldric could not hire Borin because he was not in the same province."),
        ("insufficient treasury", "Aldric could not hire Borin because there wasn't enough gold to pay Borin."),
    ):
        result = HireExecutionResult(HireRequest(hero_id=32, gold_offer=2), hired=False, reason=reason)
        assert _lines(state, ActionCode.HIRE, result) == [text], reason


def test_a_refused_hire_of_a_lord_who_rules_a_province_or_was_just_defeated():
    from ak_engine.models.army_type import ArmyType
    from ak_engine.models.game_state import ArmyState
    from ak_engine.turn.combat import Quality

    state = _state()
    result = HireExecutionResult(HireRequest(hero_id=32, gold_offer=2), hired=False, reason="hero rules his own province")
    # still commanding the garrison: he rules his own province
    state.add_army(ArmyState(50, None, ArmyType.GARRISON, Quality.GREEN, HERE, commanded_by=32))
    assert _lines(state, ActionCode.HIRE, result) == ["Aldric could not hire Borin because he rules his own province."]
    # his province fell earlier in the same phase (user ruling 2026-12-18): defeated and hiding
    state.armies.pop(50)
    assert _lines(state, ActionCode.HIRE, result) == [
        "Aldric could not hire Borin because he was defeated this season and is now hiding to recover his strength."
    ]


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
    assert _lines(state, ActionCode.TRAIL, trail) == [
        "Aldric could not Trail Borin because his armies could not follow along on such a mission."
    ]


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
# ``plague_victim_notices_by_kingdom`` is no longer written (the news is in ``plague_news``): it only lets old saves load.
_NOT_FOR_THE_REPORT = {"spy_force_reports", "plague_victim_notices_by_kingdom"}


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


# Fields of the result dataclasses of ``turn/`` that no report code reads. Each was looked at on 2026-12-10: internal figures, GM
# processing-log material, or facts told through another field. A NEW unread field fails the test below: decide whether the report
# must tell it (then read it) or add it here with the reason it need not.
_UNREAD_RESULT_FIELDS_LOOKED_AT = {
    "aspy_execution.SpyReport": {"recruitable_army_types"},  # no recruit line in the real spy reports seen
    "assassin_guild.GrandfatherOfAssassinsAttemptResult": {"titleholder_leader_id", "success_chance"},
    "battle_orchestrator.BattleReport": {"stay_decision_note"},  # GM log
    "battle_orchestrator._DuelOutcome": {"loser_side", "loser_fled", "loser_died", "challenger_side"},
    "battle_resolution.BattleColumnResult": {"attacker_won"},
    "battle_resolution.BattleResult": {"total_bres", "attacker_columns_won", "defender_columns_won"},
    "cast_execution.CastExecutionResult": {"cast_roll", "kill_enemy_victim_killed"},  # roll: GM log; the kill is told by the loot/duel fields
    "challenge_execution.ChallengeCombatOutcome": {"target_fled", "cast_successes"},
    # immediate_coronation: not used by the live path; callers_qualify: told through election_scheduled_next_turn
    "emperor_election.ElectionCallOutcome": {"immediate_coronation_kingdom_id", "callers_qualify"},
    "encounter.EncounterCombatResult": {"rounds", "fled_side", "dry_archers"},  # dry_archers: the "dry" round marker
    "encounter.MeleeRoundOutcome": {"damage_dealt_to_a", "damage_dealt_to_b", "a_attacked", "b_attacked"},
    "experience.ExperienceOutcome": {"new_aptitude", "new_credit"},
    "feature_power_execution.FeaturePowerAttemptResult": {
        "new_skill_level", "new_aptitude_level", "revealed_feature_id", "revealed_province_coords", "oracle_kingdom_id",
    },  # POWMSG.X2 has no text for these successes
    "kingdom_bridge.GWKingdomBridgeReport": {"synced_names", "kingdom_id_set_for_names", "not_found_names"},
    "kingdom_bridge.KingdomBridgeReport": {
        "synced_leader_ids", "skills_attached_to_leader_id", "not_found_leader_ids", "king_not_identified",
        "not_of_kingdom_leader_ids",
    },  # shown by the web page that uploads the files; not_of_kingdom: GM log
    "move_execution.MoveExecutionResult": {
        "movement_points_spent", "reached_target", "stopped_chasing", "blocked_by_neutral_relations",
        "followed_mercenary_army_ids", "straggler_result", "naval_advanced_ability_granted", "march_advanced_ability_granted",
    },  # blocked_by_neutral_relations is told as the alternate Practice ([2.2]); the grants through ``ability_grant_notes``
    "movement.MoveResult": {"new_coord", "battle_expected"},
    "patrol_execution.PatrolExecutionResult": {"intercepted"},  # no intruder: nothing to tell; a met intruder is told by its encounter
    "practice_execution.PracticeExecutionResult": {"new_aptitude"},
    "practice_execution.PracticeOutcome": {"new_aptitude", "new_credit"},
    "pursuit.PursuitOutcome": {"target_destroyed"},  # reaches the report through ``BattleReport.pursuit_outcomes``
    "recruit.RecruitResolution": {"max_units", "gold_per_unit", "ally_fee_per_unit"},
    "recruit_execution.RecruitExecutionResult": {"total_gold_spent"},  # in the finances
    "scientific_treaty.ScientificTreatyResult": {"kingdom_a_id", "kingdom_b_id", "discovery_to_a", "discovery_to_b"},
    "search_execution.SearchExecutionResult": {"steal_notes", "scout_orders_given", "target_newly_registered"},  # steal_notes: GM log
    "turn_processor.MultiAttackerMoveResult": {"movement_points_spent"},
    "use_mi_execution.UseMIExecutionResult": {"marks_aggressive_intent"},
}


def test_every_field_of_a_turn_result_is_read_by_a_report_or_looked_at():
    import dataclasses
    import importlib
    import pkgutil
    import re

    import ak_engine.turn as turn_package

    root = Path(__file__).resolve().parents[1] / "src" / "ak_engine" / "report"
    report_source = "\n".join(path.read_text() for path in root.glob("*.py"))
    unexplained = []
    for module_info in pkgutil.iter_modules(turn_package.__path__):
        module = importlib.import_module(f"ak_engine.turn.{module_info.name}")
        for name, cls in vars(module).items():
            if not (dataclasses.is_dataclass(cls) and cls.__module__ == module.__name__):
                continue
            if not re.search(r"(Result|Report|Outcome|Resolution)$", name):
                continue
            allowed = _UNREAD_RESULT_FIELDS_LOOKED_AT.get(f"{module_info.name}.{name}", set())
            for field in dataclasses.fields(cls):
                if field.name not in allowed and not re.search(rf"\b{re.escape(field.name)}\b", report_source):
                    unexplained.append(f"{module_info.name}.{name}.{field.name}")
    assert unexplained == []


def test_the_chancellors_crystal_ball_tells_the_offices_of_the_kingdom_he_looked_at():
    # "It will also list all offices and titles held by the kingdom of the spied-upon character": the cast result always
    # carried the list, no report read it (found 2026-12-10).
    from ak_engine.models.enums import Spell
    from ak_engine.models.office import Office
    from ak_engine.turn.cast_decode import CastRequest

    state = _state()
    state.add_kingdom(KingdomState(2, "Farland", Race.HUMAN, Alignment.EVIL, HexCoord(3, 2)))
    state.add_leader(LeaderState(20, 2, "Vraxis", HexCoord(3, 2), is_king=True))
    request = CastRequest(spell=Spell.CLAIRVOYANCE, target=20)

    def render(offices):
        result = CastExecutionResult(request, applied=True, clairvoyance_target_offices=offices)
        return _lines(state, ActionCode.CAST, result)

    lines = render([Office.TREASURER, Office.MARSHAL])
    assert any(
        "used the Chancellor's Crystal Ball" in line and "Farland holds the offices and titles of Imperial Treasurer and Imperial Grand Marshal" in line
        for line in lines
    )
    assert any("Farland holds no office or title" in line for line in render([]))
    # an ordinary Clairvoyance (no Crystal Ball) tells only what the spell shows
    assert not any("Crystal Ball" in line for line in render(None))


def test_a_refused_hire_of_a_hero_serving_another_king_names_that_king():
    state = _state()
    state.add_kingdom(KingdomState(2, "Otherland", Race.HUMAN, Alignment.NEUTRAL, HexCoord(5, 5)))
    state.add_leader(LeaderState(2, 2, "Brenna", HexCoord(5, 5), is_king=True))
    state.leaders[32].kingdom_id = 2
    result = HireExecutionResult(HireRequest(hero_id=32, gold_offer=2), hired=False, reason="hero already in service")
    assert _lines(state, ActionCode.HIRE, result) == [
        "Aldric could not hire Borin because he was already employed by King Brenna."
    ]


def test_a_refused_hire_of_an_employed_hero_without_a_known_king_keeps_the_original_words():
    state = _state()
    state.leaders[32].kingdom_id = 9  # a Kingdom with no King on record
    result = HireExecutionResult(HireRequest(hero_id=32, gold_offer=2), hired=False, reason="hero already in service")
    assert _lines(state, ActionCode.HIRE, result) == ["Aldric could not hire Borin because he was already employed by a King."]
