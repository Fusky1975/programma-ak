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


def _charmed_state():
    state = GameState()
    state.add_leader(LeaderState(34, 1, "Rolf", LOCATION))
    state.leaders[34].analytical_psychology_revert_kingdom_id = 2
    state.add_leader(LeaderState(35, 2, "Dara", LOCATION))
    return state


def test_a_charmed_hero_starts_no_challenge_pursue_or_patrol():
    import random

    from ak_engine.models.game_state import ANALYTICAL_PSYCHOLOGY_REFUSAL
    from ak_engine.turn.challenge_execution import ChallengeRequest, execute_challenge
    from ak_engine.turn.patrol_execution import execute_patrol
    from ak_engine.turn.pursue_execution import PursueRequest, execute_pursue

    state = _charmed_state()
    tactics = [SearchTactic(maneuver=Maneuver.MELEE)]
    challenge = execute_challenge(state, 34, ChallengeRequest(35, tactics), random.Random(1))
    assert challenge.accepted is False and challenge.reason == ANALYTICAL_PSYCHOLOGY_REFUSAL
    pursue = execute_pursue(state, 34, PursueRequest(35, tactics), random.Random(1))
    assert pursue.caught_up is False and pursue.reason == ANALYTICAL_PSYCHOLOGY_REFUSAL and not pursue.combat_occurred
    patrol = execute_patrol(state, 34, PursueRequest(35, tactics), random.Random(1), board_width=10, board_height=10)
    assert patrol.intercepted is False and patrol.target_leader_id is None


def test_an_encounter_another_hero_starts_against_the_charmed_hero_is_not_stopped():
    import random

    from ak_engine.turn.challenge_execution import ChallengeRequest, execute_challenge

    state = _charmed_state()
    result = execute_challenge(state, 35, ChallengeRequest(34, [SearchTactic(maneuver=Maneuver.MELEE)]), random.Random(1))
    assert result.reason != "protected by Analytical Psychology -- a charmed character never risks combat"
    assert result.accepted


def test_the_refused_challenge_and_pursue_are_told():
    import random

    from ak_engine.turn.challenge_execution import ChallengeRequest, execute_challenge
    from ak_engine.turn.pursue_execution import PursueRequest, execute_pursue

    state = _charmed_state()
    tactics = [SearchTactic(maneuver=Maneuver.MELEE)]
    challenge = execute_challenge(state, 34, ChallengeRequest(35, tactics), random.Random(1))
    challenge.request = ChallengeRequest(35, tactics)
    pursue = execute_pursue(state, 34, PursueRequest(35, tactics), random.Random(1))
    pursue.request = PursueRequest(35, tactics)
    for action, result, verb in ((ActionCode.CHALLENGE, challenge, "challenge"), (ActionCode.PURSUE, pursue, "pursue")):
        [line] = _illegal_order_lines(PhaseDispatchResult(34, 0, "P0", action, result, None), state, "Rolf")
        assert line == f"Rolf could not {verb} Dara because the Charm spell had left Rolf unwilling to risk combat."
