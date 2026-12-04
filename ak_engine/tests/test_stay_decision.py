"""Stay-or-retreat decision of a battle's loser ([7.4]/[7.5]/[7.6]) -- the rule read from ``AK.OVR`` 0x6DD4-0x7189."""

from __future__ import annotations

import random
from unittest.mock import patch

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.turn.battle_orchestrator import fight_battle
from ak_engine.turn.combat import Quality
from ak_engine.turn.stay_decision import StayInputs, loser_stays, stay_threshold

from _helpers import ScriptedRandom


def _inputs(**overrides) -> StayInputs:
    base = dict(
        loser_is_attacker=False,
        winner_strength=10.0,
        loser_remaining_strength=10.0,
        tax=0,
        loser_is_kingdom=True,
        loser_at_home=False,
        loser_has_retreat_path=True,
        attacker_one_point_left=False,
        attacker_has_leader=True,
    )
    base.update(overrides)
    return StayInputs(**base)


def test_a_losing_attacker_with_movement_left_stays_only_when_the_forces_are_nearly_even():
    # U = 1.15 + 0.03 * tax: tax 10 -> 1.45
    near = _inputs(loser_is_attacker=True, tax=10, winner_strength=14.0, loser_remaining_strength=10.0)
    far = _inputs(loser_is_attacker=True, tax=10, winner_strength=15.0, loser_remaining_strength=10.0)

    assert loser_stays(near, random.Random(1))
    assert not loser_stays(far, random.Random(1))


def test_a_losing_attacker_that_cannot_force_another_battle_always_retreats():
    # d51: U = -1 whatever the odds
    inputs = _inputs(loser_is_attacker=True, attacker_one_point_left=True, winner_strength=1.0, loser_remaining_strength=100.0)

    assert stay_threshold(inputs, random.Random(1)) == -1.0
    assert not loser_stays(inputs, random.Random(1))


def test_a_losing_attacker_without_a_leader_never_stays():
    assert not loser_stays(
        _inputs(loser_is_attacker=True, attacker_has_leader=False, winner_strength=1.0, loser_remaining_strength=100.0),
        random.Random(1),
    )


def test_a_loser_with_nothing_left_never_stays():
    assert not loser_stays(_inputs(loser_remaining_strength=0.0), random.Random(1))


def test_a_defending_kingdom_with_a_way_out_uses_the_wealth_of_the_province():
    # U = 1.15 + 0.03 tax; at home +1
    poor = _inputs(tax=0)
    rich = _inputs(tax=10)
    home = _inputs(tax=10, loser_at_home=True)

    assert stay_threshold(poor, random.Random(1)) == pytest.approx(1.15)
    assert stay_threshold(rich, random.Random(1)) == pytest.approx(1.45)
    assert stay_threshold(home, random.Random(1)) == pytest.approx(2.45)


def test_a_defending_kingdom_whose_attacker_has_no_movement_left_stays_much_more_readily():
    # U = 1.15 + 0.08 tax, and 4 more at home -- capped by d51 + 2 + R/2 + capital + 1
    inputs = _inputs(tax=10, attacker_one_point_left=True)
    capital = _inputs(tax=10, attacker_one_point_left=True, loser_at_home=True)

    assert stay_threshold(inputs, ScriptedRandom([0.0, 0.0])) == pytest.approx(1.95)
    assert stay_threshold(capital, ScriptedRandom([0.0, 0.0])) == pytest.approx(min(5.95, 1 + 2 + 0 + 2))


def test_an_independent_defender_or_a_kingdom_with_no_way_out_stays_below_two_plus_a_random_half():
    # U = K + d51 + 2 + R/2 : independent Hero 2..2.5, 3..3.5 when the attacker is spent
    hero = _inputs(loser_is_kingdom=False)
    trapped_kingdom = _inputs(loser_has_retreat_path=False)
    spent = _inputs(loser_is_kingdom=False, attacker_one_point_left=True)

    assert stay_threshold(hero, ScriptedRandom([0.0, 0.0])) == pytest.approx(2.0)
    assert stay_threshold(hero, ScriptedRandom([0.9, 0.99])) == pytest.approx(2.45)
    assert stay_threshold(trapped_kingdom, ScriptedRandom([0.0, 0.0])) == pytest.approx(3.0)
    assert stay_threshold(spent, ScriptedRandom([0.0, 0.0])) == pytest.approx(3.0)


def test_an_independent_hero_holds_on_against_a_winner_who_is_not_twice_as_strong():
    with_odds = lambda winner: _inputs(loser_is_kingdom=False, winner_strength=winner, loser_remaining_strength=10.0)

    assert loser_stays(with_odds(19.0), random.Random(3))
    assert not loser_stays(with_odds(25.0), random.Random(3))


# --- the wiring in fight_battle ------------------------------------------------------------------------------

FIELD = HexCoord(1, 1)
ORIGIN = HexCoord(0, 1)
HOME = HexCoord(2, 1)


def _state(*, defender_home: HexCoord = HOME, tax: int | None = 6, attacker_mp: int = 3) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, ORIGIN))
    state.add_kingdom(KingdomState(2, "Defendia", Race.HUMAN, Alignment.NEUTRAL, defender_home))
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_province(ProvinceState(ORIGIN, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.provinces[FIELD].tax = tax
    state.add_army(ArmyState(101, 1, ArmyType.LEGION, Quality.ELITE, FIELD, movement_points=attacker_mp))
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD))
    state.add_leader(LeaderState(10, kingdom_id=1, name="Invader", location=FIELD))
    state.armies[101].commanded_by = 10
    return state


def _march_skills(level: int) -> SkillTable:
    raw = [0] * 30
    raw[Ability.MARCH.value * 2] = level
    raw[Ability.MARCH.value * 2 + 1] = level
    return SkillTable(raw)


def _fight_capturing_inputs(state: GameState, *, stays: bool, seed: int = 4):
    captured: list[StayInputs] = []

    def spy(inputs, rng):
        captured.append(inputs)
        return stays

    with patch("ak_engine.turn.battle_orchestrator.loser_stays", side_effect=spy):
        report = fight_battle(state, 1, FIELD, [101], attacker_origin=ORIGIN, rng=random.Random(seed))
    return report, captured


def test_fight_battle_hands_the_decision_the_province_the_sides_and_the_movement_of_the_attacker():
    state = _state(tax=6, attacker_mp=3)

    report, captured = _fight_capturing_inputs(state, stays=False)

    assert report.battle_result.winner == "attacker"
    (inputs,) = captured
    assert not inputs.loser_is_attacker
    assert inputs.tax == 6
    assert inputs.loser_is_kingdom and not inputs.loser_at_home
    assert not inputs.attacker_one_point_left
    # the lone Garrison was caught by the pursuit, so nothing is left of the loser's strength
    assert inputs.winner_strength > 0 and inputs.loser_remaining_strength == 0


def test_d51_is_raised_when_an_invading_army_has_exactly_one_point_left_after_the_step():
    # the step into the province costs 1 and the battle's own point is not paid yet (AK.OVR 0x3441-0x35A9: ax == 1)
    for mp, one_left in ((1, False), (2, True), (3, False), (4, False)):
        _report, captured = _fight_capturing_inputs(_state(attacker_mp=mp), stays=False)

        assert captured[0].attacker_one_point_left is one_left, mp


def test_d51_counts_the_commanders_march_bonus():
    # Kahn, turn 8 of the real game: speed 2 and an effective March of 2 (+1) leave 2 after the step, so D51 stays off
    # and the loser attacker may stay; with no bonus the same army would be down to 1
    for march, one_left in ((0, True), (2, False)):
        state = _state(attacker_mp=2)
        state.leaders[10].skills = _march_skills(march)
        _report, captured = _fight_capturing_inputs(state, stays=False)

        assert captured[0].attacker_one_point_left is one_left, march


def test_d51_is_never_raised_for_the_invaders_of_a_contested_province():
    # the armies that stayed carry the -50 marker (AK.OVR 0x726C) and fall in another class
    state = _state(attacker_mp=2)
    state.provinces[FIELD].contested_by_kingdom_id = 1

    _report, captured = _fight_capturing_inputs(state, stays=False)

    assert not captured[0].attacker_one_point_left


def test_the_province_of_the_defending_kingdom_that_is_its_home_counts_as_its_capital():
    _report, captured = _fight_capturing_inputs(_state(defender_home=FIELD), stays=False)

    assert captured[0].loser_at_home


def test_a_defender_who_leaves_loses_the_province_and_nothing_is_contested():
    state = _state()

    report, _captured = _fight_capturing_inputs(state, stays=False)

    assert report.stayed_side is None
    assert report.conquered
    assert state.provinces[FIELD].owner_kingdom_id == 1
    assert state.provinces[FIELD].contested_by_kingdom_id is None


def test_a_defender_who_stays_keeps_the_province_which_becomes_contested_and_keeps_its_army():
    state = _state()

    report, _captured = _fight_capturing_inputs(state, stays=True)

    assert report.stayed_side == "defender"
    assert not report.conquered
    assert state.provinces[FIELD].owner_kingdom_id == 2
    assert state.provinces[FIELD].contested_by_kingdom_id == 1
    assert state.provinces[FIELD].contested_from_coord == ORIGIN
    assert report.retreated_army_ids == [] and report.disbanded_army_ids == [] and report.mercenary_army_ids == []


def _with_a_second_leader(state: GameState) -> GameState:
    # another leader of the attackers' side stands in the province, so that a commander killed in the duel is replaced
    # (otherwise the attackers are left leaderless -- see the tests at the bottom)
    state.add_leader(LeaderState(11, kingdom_id=1, name="Second", location=FIELD))
    return state


def test_an_attacker_who_stays_after_losing_leaves_the_province_with_its_owner_contested():
    state = _with_a_second_leader(_state())
    state.armies[101].quality = Quality.GREEN
    state.armies[201].quality = Quality.ELITE
    state.armies[201].army_type = ArmyType.LEGION

    report, captured = _fight_capturing_inputs(state, stays=True, seed=9)

    assert report.battle_result.winner == "defender"
    assert captured[0].loser_is_attacker and captured[0].attacker_has_leader
    assert report.stayed_side == "attacker"
    assert state.provinces[FIELD].owner_kingdom_id == 2
    assert state.provinces[FIELD].contested_by_kingdom_id == 1
    assert not set(report.retreated_army_ids + report.disbanded_army_ids + report.mercenary_army_ids) & {101}


def test_the_decision_does_not_touch_the_dice_of_the_battle():
    # the same battle with the loser forced to leave and forced to stay draws the same numbers up to the aftermath,
    # so the columns, the luck and the pursuit are identical either way.
    a, _ = _fight_capturing_inputs(_state(), stays=False, seed=21)
    b, _ = _fight_capturing_inputs(_state(), stays=True, seed=21)

    assert a.battle_result.columns == b.battle_result.columns
    assert a.battle_result.winner == b.battle_result.winner
    assert a.pursuit_outcomes == b.pursuit_outcomes


def test_an_invader_who_neither_conquered_nor_left_stays_in_the_contested_province_for_the_next_phase():
    # [7.6]: the invader of a contested province executes his orders from it, and the forced battle of the next phase
    # (_dispatch_contested_rebattles) looks for his armies *there* -- they must not be left in the province they came from.
    from ak_engine.turn.move_execution import execute_move

    for seed in (5, 6, 7, 8):
        state = _with_a_second_leader(_state())
        state.armies[101].location = ORIGIN
        state.leaders[10].location = ORIGIN
        with patch("ak_engine.turn.battle_orchestrator.loser_stays", return_value=True):
            result = execute_move(state, 1, [101], FIELD, leader_id=10, rng=random.Random(seed))

        assert state.provinces[FIELD].contested_by_kingdom_id == 1
        assert result.moved
        if 101 in state.armies:
            assert state.armies[101].location == FIELD
        if 10 in state.leaders:
            assert state.leaders[10].location == FIELD


def test_an_invader_who_lost_and_left_goes_back_and_the_province_is_not_contested():
    from ak_engine.turn.move_execution import execute_move

    state = _state()
    state.armies[101].location = ORIGIN
    state.leaders[10].location = ORIGIN
    state.armies[101].quality = Quality.GREEN
    state.armies[201].quality = Quality.ELITE
    state.armies[201].army_type = ArmyType.LEGION
    with patch("ak_engine.turn.battle_orchestrator.loser_stays", return_value=False):
        result = execute_move(state, 1, [101], FIELD, leader_id=10, rng=random.Random(9))

    assert not result.moved
    assert state.provinces[FIELD].contested_by_kingdom_id is None
    assert state.provinces[FIELD].owner_kingdom_id == 2
    assert 101 not in state.armies or state.armies[101].location != FIELD


def test_the_armies_a_lost_column_destroys_are_not_counted_in_what_the_loser_has_left():
    def remaining(destroyed: set[int]) -> float:
        state = _state()
        state.add_army(ArmyState(202, 2, ArmyType.GARRISON, Quality.GREEN, FIELD))
        captured: list[StayInputs] = []

        def spy(inputs, rng):
            captured.append(inputs)
            return False

        with patch("ak_engine.turn.battle_orchestrator.loser_stays", side_effect=spy), patch(
            "ak_engine.turn.battle_orchestrator._destroy_armies_of_lost_columns", return_value=destroyed
        ), patch("ak_engine.turn.battle_orchestrator._apply_pursuit", return_value=set()):
            fight_battle(state, 1, FIELD, [101], attacker_origin=ORIGIN, rng=random.Random(4))
        return captured[0].loser_remaining_strength

    both = remaining(set())
    one_destroyed = remaining({201})

    assert both > 0
    assert one_destroyed == pytest.approx(both / 2)


def test_a_loser_that_leaves_loses_the_armies_its_lost_columns_destroy_outright():
    state = _state()
    with patch("ak_engine.turn.battle_orchestrator.loser_stays", return_value=False), patch(
        "ak_engine.turn.battle_orchestrator.direct_destruction_probability", return_value=1.0
    ):
        report = fight_battle(state, 1, FIELD, [101], attacker_origin=ORIGIN, rng=random.Random(4))

    assert 201 in report.destroyed_army_ids
    assert 201 not in state.armies
    assert state.battle_graveyard[FIELD]


def test_a_loser_whose_every_army_is_dead_cannot_stay_and_the_province_falls():
    state = _state()
    with patch("ak_engine.turn.battle_orchestrator.direct_destruction_probability", return_value=1.0):
        report = fight_battle(state, 1, FIELD, [101], attacker_origin=ORIGIN, rng=random.Random(4))

    assert report.stayed_side is None
    assert report.conquered
    assert state.provinces[FIELD].owner_kingdom_id == 1


def test_d51_takes_the_march_bonus_of_the_leader_the_army_belongs_to():
    # the original passes each army's own leader to the movement-bonus function, not the commander of the battle
    from ak_engine.turn.battle_orchestrator import _attacker_has_one_point_left

    state = _state(attacker_mp=2)
    state.leaders[10].skills = _march_skills(2)  # the army's own leader: +1
    state.add_leader(LeaderState(11, kingdom_id=1, name="Prince", location=FIELD, skills=_march_skills(0)))
    province = state.provinces[FIELD]
    armies = [state.armies[101]]

    assert not _attacker_has_one_point_left(state, province, 1, armies, commander_leader_id=11)
    state.leaders[10].skills = _march_skills(0)
    assert _attacker_has_one_point_left(state, province, 1, armies, commander_leader_id=11)


# --- leaderless attackers (AK.OVR 0x7338, SAY.PAS _LNLRet) ----------------------------------------------------

def _leaderless_victory(seed_range=range(1, 40)):
    for seed in seed_range:
        state = _state(attacker_mp=3)
        state.remove_leader(10)
        state.armies[101].commanded_by = None
        with patch("ak_engine.turn.battle_orchestrator.loser_stays", return_value=True):
            report = fight_battle(state, 1, FIELD, [101], attacker_origin=ORIGIN, rng=random.Random(seed))
        if report.battle_result.winner == "attacker":
            return state, report
    raise AssertionError("no victory found")


def test_victorious_attackers_with_no_leader_turn_back_when_the_defenders_would_stay():
    state, report = _leaderless_victory()

    assert report.leaderless_attackers_turned_back
    assert report.stayed_side is None and not report.conquered
    province = state.provinces[FIELD]
    assert province.owner_kingdom_id == 2 and province.contested_by_kingdom_id is None  # the defenders keep it, nothing contested
    assert state.armies[101].location == ORIGIN  # the attackers went back


def test_victorious_leaderless_attackers_with_nowhere_to_turn_back_to_take_the_province():
    # User ruling 2026-12-04: no friendly province to go back to -> they do not linger beside the defenders, they conquer
    # (the defenders leave) and are left to the Garrison Commander, since no Hero of their Kingdom is there.
    for seed in range(1, 40):
        state = _state(attacker_mp=3)
        state.provinces[ORIGIN].owner_kingdom_id = None  # Kingdom 1 owns nothing: no friendly province at all
        state.remove_leader(10)
        state.armies[101].commanded_by = None
        with patch("ak_engine.turn.battle_orchestrator.loser_stays", return_value=True):
            report = fight_battle(state, 1, FIELD, [101], attacker_origin=ORIGIN, rng=random.Random(seed))
        if report.battle_result.winner != "attacker":
            continue
        assert not report.leaderless_attackers_turned_back
        assert report.conquered
        assert state.provinces[FIELD].owner_kingdom_id == 1
        assert state.provinces[FIELD].contested_by_kingdom_id is None
        assert state.armies[101].commanded_by is None
        assert not [a for a in state.armies_at(FIELD) if a.kingdom_id == 2]  # the defenders are gone from the province
        return
    raise AssertionError("no victory found")


def test_leaderless_conquerors_are_left_to_a_hero_of_their_kingdom_standing_in_the_province():
    from ak_engine.turn.battle_orchestrator import _leave_leaderless_conquerors_to_a_hero

    state = _state()
    state.remove_leader(10)
    state.armies[101].commanded_by = 10  # dead commander
    state.add_leader(LeaderState(12, kingdom_id=1, name="Hero", location=FIELD))
    state.add_leader(LeaderState(11, kingdom_id=1, name="King", location=FIELD, is_king=True))
    state.add_leader(LeaderState(13, kingdom_id=2, name="Foreign", location=FIELD))

    _leave_leaderless_conquerors_to_a_hero(state, [state.armies[101]], FIELD)

    assert state.armies[101].commanded_by == 11  # the King first
    state.armies[101].commanded_by = None
    state.leaders[11].location = ORIGIN
    _leave_leaderless_conquerors_to_a_hero(state, [state.armies[101]], FIELD)
    assert state.armies[101].commanded_by == 12


def test_attackers_with_a_leader_do_not_turn_back():
    state = _state(attacker_mp=3)
    with patch("ak_engine.turn.battle_orchestrator.loser_stays", return_value=True):
        report = fight_battle(state, 1, FIELD, [101], attacker_origin=ORIGIN, rng=random.Random(4))

    assert not report.leaderless_attackers_turned_back


def test_a_commander_killed_in_the_duel_with_nobody_to_take_over_leaves_the_attackers_leaderless():
    from ak_engine.turn.battle_orchestrator import _attackers_have_a_leader

    state = _state()
    armies = [state.armies[101]]
    assert _attackers_have_a_leader(state, armies, 10, FIELD)
    state.remove_leader(10)  # killed in the duel
    assert not _attackers_have_a_leader(state, armies, 10, FIELD)
    state.add_leader(LeaderState(11, kingdom_id=1, name="Successor", location=FIELD))
    state.armies[101].commanded_by = 11  # another leader of his side took the armies over
    assert _attackers_have_a_leader(state, armies, 10, FIELD)


def test_the_turn_back_is_told_in_the_battle_and_in_the_third_party_paragraph():
    from ak_engine.report.turn_report import describe_battle, describe_invasion_paragraph

    state, report = _leaderless_victory()

    lines = describe_battle(
        report, attacker_name="Attackia (#1)", defender_name="Defendia (#2)", province_name="Border Fort", state=state,
        destination_names={}, rng=random.Random(1), viewer_side="attacker", viewer_kingdom_id=1,
    )
    text = " ".join(lines)
    assert "The leaderless attacking armies turned back." in text
    assert "regrouped" not in text and "rallied" not in text
    paragraph = describe_invasion_paragraph(state, report, random.Random(2))
    assert paragraph.endswith("The leaderless attacking armies turned back.")


def test_a_general_who_leaves_the_contested_province_with_all_his_armies_gives_the_contest_up():
    # [7.6]: moving from a contested province to an allied, an own or a nobody's province is allowed -- and once none of his
    # armies is left there the province is no longer contested by him
    from ak_engine.turn.move_execution import execute_move

    for owner in (1, None):
        state = _state()
        state.provinces[HOME].owner_kingdom_id = owner
        state.provinces[FIELD].contested_by_kingdom_id = 1
        state.provinces[FIELD].contested_from_coord = ORIGIN
        state.armies[101].location = FIELD
        state.leaders[10].location = FIELD

        result = execute_move(state, 1, [101], HOME, leader_id=10, rng=random.Random(1))

        assert result.moved and state.armies[101].location == HOME and state.leaders[10].location == HOME
        assert state.provinces[FIELD].contested_by_kingdom_id is None
        assert state.provinces[FIELD].contested_from_coord is None
