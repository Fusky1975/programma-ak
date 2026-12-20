"""Discovery Analytical Psychology (DESCDISC.X2, DD2.X2): a Charm on a protected character works but wears off at the end of the turn,
the charmed character never Searches (or risks combat), and "any armies traveling with the character will go with him when he returns
to his master"."""

from __future__ import annotations

from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import ActionCode, Maneuver
from ak_engine.models.game_state import ArmyState, GameState, LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.turn.combat import Quality
from ak_engine.report.turn_report import _illegal_order_lines
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import SearchExecutionResult
from ak_engine.turn.turn_processor import _revert_analytical_psychology_charms

LOCATION = HexCoord(3, 9)


def test_the_armies_led_by_a_charmed_hero_go_home_with_him():
    state = GameState()
    state.add_leader(LeaderState(34, 1, "Rolf", LOCATION))  # charmed into Kingdom 1
    state.leaders[34].analytical_psychology_revert_kingdom_id = 2
    state.add_army(ArmyState(1, 1, ArmyType.PHALANX, Quality.AVERAGE, LOCATION, commanded_by=34))
    state.add_army(ArmyState(2, 1, ArmyType.AXEMEN, Quality.AVERAGE, LOCATION))  # a garrison of the charmer stays

    _revert_analytical_psychology_charms(state)

    assert state.leaders[34].kingdom_id == 2
    assert state.armies[1].kingdom_id == 2 and state.armies[1].commanded_by == 34
    assert state.armies[2].kingdom_id == 1


def test_a_refused_search_of_a_charmed_hero_is_told():
    state = GameState()
    state.add_leader(LeaderState(34, 1, "Rolf", LOCATION))
    request = SearchRequest(feature_id=7, unconfirmed_extra0=0, tactics=[SearchTactic(maneuver=Maneuver.MELEE)])
    result = SearchExecutionResult(accepted=False, reason="protected by Analytical Psychology -- a charmed character never Searches")
    result.request = request
    entry = PhaseDispatchResult(34, 0, "P0", ActionCode.SEARCH, result, None)

    [line] = _illegal_order_lines(entry, state, "Rolf")

    assert line.startswith("Rolf could not search ") and "risk combat" in line
