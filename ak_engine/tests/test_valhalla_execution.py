from __future__ import annotations

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.models.sex import Sex
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import Treasure
from ak_engine.models.valhalla import VALHALLA_ROSTER, VALHALLA_VISITOR_LEADER_ID, ValhallaHero
from ak_engine.persistence import load_game_state, save_game_state
from ak_engine.turn.combat import Quality
from ak_engine.turn.valhalla_execution import (
    VALHALLA_VISIT_ANNOUNCEMENT_TEMPLATE,
    VALHALLA_VISITOR_RULES_TEMPLATE,
    VALHALLA_VISITOR_RULES_UNREACHABLE_DEADLINE_LINE,
    _select_visitor_template,
    finalize_gate_angel_visit,
    finalize_ordinary_valhalla_visit,
    process_valhalla_departure,
    select_valhalla_recipient,
    valhalla_cycle_visited,
)

from _helpers import ScriptedRandom

HOME = HexCoord(3, 9)
KING_LOCATION = HexCoord(5, 5)


def _state_with_winner(alignment=Alignment.GOOD, king_location=KING_LOCATION):
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, alignment, HOME))
    state.add_leader(LeaderState(1, 1, "King Foo", king_location, is_king=True))
    state.last_gate_angel_turn = state.turn_number
    state.last_gate_angel_kingdom = 1
    return state


def test_finalize_returns_none_when_no_gate_angel_succeeded_this_turn():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.GOOD, HOME))

    result = finalize_gate_angel_visit(state, ScriptedRandom([]))

    assert result is None
    assert VALHALLA_VISITOR_LEADER_ID not in state.leaders


def test_finalize_returns_none_when_the_win_is_from_a_previous_turn():
    state = _state_with_winner()
    state.turn_number = 5
    state.last_gate_angel_turn = 4  # stale -- not this turn's winner

    result = finalize_gate_angel_visit(state, ScriptedRandom([]))

    assert result is None


def test_finalize_spawns_a_leader_with_the_fixed_visitor_id():
    # GameState.turn_number defaults to 1 -- Phase 386: turns 1-5 always
    # pick the early hero (Arthur for GOOD), no rng consumed.
    state = _state_with_winner()
    rng = ScriptedRandom([])

    visitor = finalize_gate_angel_visit(state, rng)

    assert visitor is not None
    assert visitor.leader_id == VALHALLA_VISITOR_LEADER_ID
    assert state.leaders[VALHALLA_VISITOR_LEADER_ID] is visitor
    assert visitor.kingdom_id == 1
    assert visitor.name == "Arthur"


def test_a_visitor_of_high_skills_holds_the_advanced_abilities_of_the_levels_he_reached(monkeypatch):
    # user report 2026-12-08: Dietrich (Tactical 6, March 9) had no Special Abilities listed in CHARACTERS
    from ak_engine.models.enums import Ability
    from ak_engine.turn.valhalla_execution import EARLY_VISITOR_BY_ALIGNMENT

    monkeypatch.setitem(EARLY_VISITOR_BY_ALIGNMENT, Alignment.EVIL, "Dietrich")  # no longer the early visitor

    state = _state_with_winner(alignment=Alignment.EVIL)
    state.turn_number = 1

    visitor = finalize_gate_angel_visit(state, ScriptedRandom([]))

    assert visitor is not None and visitor.skills is not None
    levels = {ability: visitor.skills.pair_for_ability(ability)[0] for ability in Ability}
    reached = [ability for ability, level in levels.items() if level >= 5]
    assert visitor.name == "Dietrich" and reached  # a high-skilled hero
    assert len(visitor.advanced_abilities) > 0


def test_finalize_spawns_the_visitor_beside_the_king():
    state = _state_with_winner(king_location=KING_LOCATION)
    rng = ScriptedRandom([], choice_indices=[0])

    visitor = finalize_gate_angel_visit(state, rng)

    assert visitor.location == KING_LOCATION


def test_finalize_falls_back_to_home_province_when_no_king_is_on_record():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.GOOD, HOME))
    state.last_gate_angel_turn = state.turn_number
    state.last_gate_angel_kingdom = 1
    rng = ScriptedRandom([], choice_indices=[0])

    visitor = finalize_gate_angel_visit(state, rng)

    assert visitor.location == HOME


def test_finalize_grants_the_visitors_fixed_item():
    state = _state_with_winner()
    rng = ScriptedRandom([])  # turn 1: deterministic final-roster-record pick

    visitor = finalize_gate_angel_visit(state, rng)

    items = state.items_held_by(visitor.leader_id)
    assert len(items) == 1
    assert items[0].treasure == VALHALLA_ROSTER[Alignment.GOOD][-1].fixed_item


def test_finalize_grants_no_item_when_the_heros_own_item_is_unresolved(monkeypatch):
    # Phase 198 closed the last real gap in VALHALLA_ROSTER (Hannibal's
    # Grimoire -> BOOK_TACTICAL), so no real hero exercises the
    # fixed_item=None branch anymore -- this uses a fabricated hero to
    # keep that branch of finalize_gate_angel_visit under test.
    synthetic_hero = ValhallaHero(
        name="Nobody",
        true_alignment=Alignment.PAGAN,
        temper=Temper.CAUTIOUS,
        race=Race.HUMAN,
        skills=SkillTable(raw_values=[0] * 30),
        fixed_item=None,
        fixed_item_name="Unresolved Trinket",
    )
    monkeypatch.setattr(
        "ak_engine.turn.valhalla_execution.VALHALLA_ROSTER",
        {Alignment.PAGAN: (synthetic_hero,)},
    )
    state = _state_with_winner(alignment=Alignment.PAGAN)
    rng = ScriptedRandom([], choice_indices=[0])

    visitor = finalize_gate_angel_visit(state, rng)

    assert state.items_held_by(visitor.leader_id) == []


# -- Phase 546: visitor lifecycle -- spawn-time field population --


def test_finalize_sets_the_active_turn_to_the_turn_after_this_one():
    # finalize_gate_angel_visit() runs in run_turn()'s own end-of-turn
    # tail, after this turn's own phase-dispatch loop already ran -- the
    # visitor genuinely can't act until turn_number + 1.
    state = _state_with_winner()
    state.turn_number = 7
    state.last_gate_angel_turn = 7
    rng = random.Random(0)  # turn > 5 -- real visitor_selection consumes rng

    visitor = finalize_gate_angel_visit(state, rng)

    assert visitor.valhalla_active_turn == 8


def test_finalize_sets_the_allowed_phase_count_from_the_active_turn():
    # Active turn 8 falls in the "turni 7-8" band -- 4 phases allowed.
    state = _state_with_winner()
    state.turn_number = 7
    state.last_gate_angel_turn = 7
    rng = random.Random(0)  # turn > 5 -- real visitor_selection consumes rng

    visitor = finalize_gate_angel_visit(state, rng)

    assert visitor.valhalla_allowed_phase_count == 4


def test_finalize_tracks_the_fixed_items_own_item_id():
    state = _state_with_winner()
    rng = ScriptedRandom([])

    visitor = finalize_gate_angel_visit(state, rng)

    items = state.items_held_by(visitor.leader_id)
    assert len(items) == 1
    assert visitor.valhalla_fixed_item_id == items[0].item_id


def test_finalize_leaves_the_fixed_item_id_unset_when_the_heros_item_is_unresolved(monkeypatch):
    synthetic_hero = ValhallaHero(
        name="Nobody",
        true_alignment=Alignment.PAGAN,
        temper=Temper.CAUTIOUS,
        race=Race.HUMAN,
        skills=SkillTable(raw_values=[0] * 30),
        fixed_item=None,
        fixed_item_name="Unresolved Trinket",
    )
    monkeypatch.setattr(
        "ak_engine.turn.valhalla_execution.VALHALLA_ROSTER",
        {Alignment.PAGAN: (synthetic_hero,)},
    )
    state = _state_with_winner(alignment=Alignment.PAGAN)
    rng = ScriptedRandom([], choice_indices=[0])

    visitor = finalize_gate_angel_visit(state, rng)

    assert visitor.valhalla_fixed_item_id is None


def test_finalize_copies_the_heros_skills_temper_alignment_and_race():
    state = _state_with_winner()
    rng = ScriptedRandom([])
    template = next(hero for hero in VALHALLA_ROSTER[Alignment.GOOD] if hero.name == "Arthur")

    visitor = finalize_gate_angel_visit(state, rng)

    assert visitor.skills is template.skills
    assert visitor.temper is template.temper
    assert visitor.alignment is template.true_alignment
    assert visitor.race is template.race


# -- Phase 386: real visitor_selection (turns 1-5 deterministic, post-turn-5
# coprime-stride full permutation) --

_SMALL_ROSTER = tuple(
    ValhallaHero(
        name=name,
        true_alignment=Alignment.GOOD,
        temper=Temper.CAUTIOUS,
        race=Race.HUMAN,
        skills=SkillTable(raw_values=[0] * 30),
        fixed_item=None,
        fixed_item_name="x",
    )
    for name in ("A", "B", "C")
)


def test_select_visitor_template_uses_the_final_roster_record_for_turns_1_and_2():
    state = GameState()
    for turn in (1, 2):
        state.turn_number = turn
        for alignment in (Alignment.DRUID, Alignment.NEUTRAL, Alignment.PAGAN, Alignment.EVIL):
            template = _select_visitor_template(state, alignment, VALHALLA_ROSTER[alignment], ScriptedRandom([]))
            assert template is VALHALLA_ROSTER[alignment][-1]


def test_the_good_visitor_of_turns_1_and_2_is_arthur():
    """User choice 2026-12-19: Arthur (Leadership Human) instead of Quintilian."""

    state = GameState()
    for turn in (1, 2):
        state.turn_number = turn
        template = _select_visitor_template(state, Alignment.GOOD, VALHALLA_ROSTER[Alignment.GOOD], ScriptedRandom([]))
        assert template.name == "Arthur"


def test_select_visitor_template_draws_from_turn_3_on():
    """User ruling 2026-12-19: the same Kitralus came to two Kings at turns 1 and 3; the draw now starts at turn 3."""

    roster = VALHALLA_ROSTER[Alignment.NEUTRAL]
    names = set()
    for seed in range(30):
        state = GameState()
        state.turn_number = 3
        names.add(_select_visitor_template(state, Alignment.NEUTRAL, roster, random.Random(seed)).name)
    assert len(names) > 5  # not always the final record

    state = GameState()
    state.turn_number = 3
    rng = random.Random(7)
    picks = {_select_visitor_template(state, Alignment.NEUTRAL, roster, rng).name for _ in range(len(roster))}
    state.turn_number = 5
    assert len(picks) > 1  # successive visits are not the same hero


def test_select_visitor_template_cycles_through_the_full_roster_before_repeating():
    state = GameState()
    state.turn_number = 6
    rng = random.Random(42)

    picks = [_select_visitor_template(state, Alignment.GOOD, _SMALL_ROSTER, rng).name for _ in range(9)]

    assert set(picks[:3]) == {"A", "B", "C"}  # a full permutation before any repeat
    assert picks[3:6] == picks[0:3]  # the same coprime stride repeats the cycle identically
    assert picks[6:9] == picks[0:3]


def test_select_visitor_template_single_hero_roster_always_returns_it():
    state = GameState()
    state.turn_number = 6
    rng = random.Random(1)
    only = _SMALL_ROSTER[:1]

    for _ in range(5):
        assert _select_visitor_template(state, Alignment.GOOD, only, rng) is only[0]


def test_select_visitor_template_persists_its_sequence_state_on_gamestate():
    state = GameState()
    state.turn_number = 6
    rng = random.Random(7)

    _select_visitor_template(state, Alignment.GOOD, _SMALL_ROSTER, rng)

    assert Alignment.GOOD in state.valhalla_visitor_sequence


# -- Phase 548: visitor departure --


def test_process_valhalla_departure_hands_off_armies_to_the_king_who_is_in_the_same_province():
    state = GameState()
    state.add_leader(LeaderState(1, 1, "King Foo", HOME, is_king=True))
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1))
    state.add_army(ArmyState(9, 1, ArmyType.BOWMEN, Quality.AVERAGE, HOME, commanded_by=VALHALLA_VISITOR_LEADER_ID))

    process_valhalla_departure(state)

    assert state.armies[9].commanded_by == 1
    assert VALHALLA_VISITOR_LEADER_ID not in state.leaders


def test_process_valhalla_departure_leaves_the_armies_leaderless_in_a_province_the_kingdom_owns():
    """Playtest 0__ T3: the visitor's armies went to the King although he was in another province."""

    other = HexCoord(4, 9)
    state = GameState()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(other, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_leader(LeaderState(1, 1, "King Foo", other, is_king=True))
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1))
    state.add_army(ArmyState(9, 1, ArmyType.BOWMEN, Quality.AVERAGE, HOME, commanded_by=VALHALLA_VISITOR_LEADER_ID))

    process_valhalla_departure(state)

    assert state.armies[9].commanded_by is None
    assert state.armies[9].location == HOME
    assert state.armies[9].kingdom_id == 1


def test_process_valhalla_departure_never_hands_the_armies_to_a_king_in_another_province():
    other = HexCoord(8, 2)
    state = GameState()
    state.add_leader(LeaderState(1, 1, "King Foo", other, is_king=True))
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1))
    state.add_army(ArmyState(9, 1, ArmyType.BOWMEN, Quality.AVERAGE, HOME, commanded_by=VALHALLA_VISITOR_LEADER_ID))

    process_valhalla_departure(state)

    assert state.armies[9].commanded_by != 1


def test_process_valhalla_departure_hands_off_to_lowest_id_colocated_leader_without_a_king():
    state = GameState()
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1))
    state.add_leader(LeaderState(7, 1, "Later Hero", HOME))
    state.add_leader(LeaderState(4, 1, "Earlier Hero", HOME))
    state.add_army(ArmyState(9, 1, ArmyType.BOWMEN, Quality.AVERAGE, HOME, commanded_by=VALHALLA_VISITOR_LEADER_ID))

    process_valhalla_departure(state)

    assert state.armies[9].commanded_by == 4


def test_process_valhalla_departure_never_hands_off_to_a_co_located_foreign_leader():
    # "the lowest-numbered leader of that Kingdom who is present": a leader of ANOTHER Kingdom in the same province never
    # inherits command; with nobody of the Kingdom present the armies stay in the province under its garrison commander.
    state = GameState()
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1))
    state.add_leader(LeaderState(2, 2, "Enemy Hero", HOME))
    state.add_army(ArmyState(9, 1, ArmyType.BOWMEN, Quality.AVERAGE, HOME, commanded_by=VALHALLA_VISITOR_LEADER_ID))

    process_valhalla_departure(state)

    assert state.armies[9].commanded_by is None
    assert state.armies[9].kingdom_id == 1
    assert state.armies[9].location == HOME


def test_process_valhalla_departure_prefers_a_same_kingdom_leader_over_a_lower_id_foreign_one():
    state = GameState()
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1))
    state.add_leader(LeaderState(2, 2, "Enemy Hero", HOME))  # lower id, foreign Kingdom
    state.add_leader(LeaderState(7, 1, "Own Hero", HOME))  # higher id, same Kingdom as the visitor
    state.add_army(ArmyState(9, 1, ArmyType.BOWMEN, Quality.AVERAGE, HOME, commanded_by=VALHALLA_VISITOR_LEADER_ID))

    process_valhalla_departure(state)

    assert state.armies[9].commanded_by == 7


def test_process_valhalla_departure_never_moves_the_armies_to_a_neighbouring_province():
    adjacent = HexCoord(4, 9)
    state = GameState()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=None))
    state.add_province(ProvinceState(adjacent, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1))
    state.add_leader(LeaderState(5, 1, "Neighbor", adjacent))
    state.add_army(ArmyState(9, 1, ArmyType.BOWMEN, Quality.AVERAGE, HOME, commanded_by=VALHALLA_VISITOR_LEADER_ID))

    process_valhalla_departure(state)

    # user ruling 2026-12-19: nobody of the Kingdom present -> the armies stay where they are, under the garrison commander
    assert state.armies[9].location == HOME
    assert state.armies[9].commanded_by is None
    assert state.armies[9].kingdom_id == 1


def test_process_valhalla_departure_keeps_the_army_when_nobody_is_available():
    state = GameState()
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1))
    state.add_army(ArmyState(9, 1, ArmyType.BOWMEN, Quality.AVERAGE, HOME, commanded_by=VALHALLA_VISITOR_LEADER_ID))

    process_valhalla_departure(state)

    assert state.armies[9].commanded_by is None
    assert state.armies[9].kingdom_id == 1


def test_process_valhalla_departure_transfers_held_items_to_the_king():
    state = GameState()
    state.add_leader(LeaderState(1, 1, "King Foo", HOME, is_king=True))
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1))
    fixed = state.add_item(Treasure.LEADERSHIP_HUMAN, VALHALLA_VISITOR_LEADER_ID)
    state.leaders[VALHALLA_VISITOR_LEADER_ID].valhalla_fixed_item_id = fixed.item_id
    looted = state.add_item(Treasure.WAND_FIREBALL, VALHALLA_VISITOR_LEADER_ID)

    process_valhalla_departure(state)

    assert state.items[looted.item_id].owner_leader_id == 1  # what he captured goes to the King
    assert fixed.item_id not in state.items  # the item he came with leaves with him (SE0__T2.K5: Holy Sword stayed)
    assert VALHALLA_VISITOR_LEADER_ID not in state.leaders


def test_the_visitors_own_item_leaves_even_when_somebody_else_holds_it_by_then():
    state = GameState()
    state.add_leader(LeaderState(1, 1, "King Foo", HOME, is_king=True))
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1))
    fixed = state.add_item(Treasure.LEADERSHIP_HUMAN, 1)  # stolen from him / handed over and now in the King's hands
    state.leaders[VALHALLA_VISITOR_LEADER_ID].valhalla_fixed_item_id = fixed.item_id

    process_valhalla_departure(state)

    assert fixed.item_id not in state.items


def test_process_valhalla_departure_drops_the_fixed_item_on_death():
    state = GameState()
    state.add_leader(
        LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=1, valhalla_fixed_item_id=None)
    )
    fixed = state.add_item(Treasure.LEADERSHIP_HUMAN, VALHALLA_VISITOR_LEADER_ID)
    state.leaders[VALHALLA_VISITOR_LEADER_ID].valhalla_fixed_item_id = fixed.item_id
    state.remove_leader(VALHALLA_VISITOR_LEADER_ID)  # "killed" -- archived into dead_leaders

    process_valhalla_departure(state)

    assert fixed.item_id not in state.items


def test_process_valhalla_departure_is_a_noop_outside_the_active_turn():
    state = GameState()
    state.turn_number = 5
    state.add_leader(LeaderState(1, 1, "King Foo", HOME, is_king=True))
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=6))
    item = state.add_item(Treasure.LEADERSHIP_HUMAN, VALHALLA_VISITOR_LEADER_ID)

    process_valhalla_departure(state)

    assert VALHALLA_VISITOR_LEADER_ID in state.leaders
    assert state.items[item.item_id].owner_leader_id == VALHALLA_VISITOR_LEADER_ID


def test_finalize_processes_a_stale_occupants_departure_before_overwriting():
    # Phase 548 bug fix: a second successful Gate Angel cast, while a
    # prior visitor is still present and exactly at their own scheduled
    # active turn, must not silently clobber leader 199.
    state = _state_with_winner()
    state.add_leader(LeaderState(1, 1, "King Foo", KING_LOCATION, is_king=True))
    state.add_leader(
        LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Stale Visitor", KING_LOCATION, valhalla_active_turn=state.turn_number)
    )
    stale_item = state.add_item(Treasure.WAND_FIREBALL, VALHALLA_VISITOR_LEADER_ID)
    rng = ScriptedRandom([])

    new_visitor = finalize_gate_angel_visit(state, rng)

    assert new_visitor is not None
    assert new_visitor.name != "Stale Visitor"
    assert state.items[stale_item.item_id].owner_leader_id == 1  # handed off to the King, not lost


# -- Phase 585: VALHALLA_VISIT_ANNOUNCEMENT_TEMPLATE --


def test_valhalla_visit_announcement_template_has_the_real_markers():
    assert "<" in VALHALLA_VISIT_ANNOUNCEMENT_TEMPLATE
    assert "=" in VALHALLA_VISIT_ANNOUNCEMENT_TEMPLATE
    assert "#" in VALHALLA_VISIT_ANNOUNCEMENT_TEMPLATE


def test_valhalla_visit_announcement_template_verbatim():
    assert VALHALLA_VISIT_ANNOUNCEMENT_TEMPLATE == (
        '< was visited by a hero from Valhalla, named =!The characteristics '
        'for this great King from Game # are given in your "CHARACTERS" report.'
    )


def test_valhalla_visit_announcement_template_carries_no_real_historical_names():
    # Deliberately redacted -- see module docstring's own Phase 585
    # addendum. Real names ("Santa", "SWK", "Balin") and game numbers
    # never appear here, only the reusable marker skeleton.
    assert "Game #" in VALHALLA_VISIT_ANNOUNCEMENT_TEMPLATE
    assert not any(char.isdigit() for char in VALHALLA_VISIT_ANNOUNCEMENT_TEMPLATE)


# -- Phase 606: VALHALLA_VISITOR_RULES_TEMPLATE --


def test_valhalla_visitor_rules_template_has_nine_real_reachable_lines():
    # VALINT.X2's own header declares "1 9" -- the file's real 10th line
    # is a confirmed, never-printed anomaly, kept separately below.
    assert len(VALHALLA_VISITOR_RULES_TEMPLATE) == 9


def test_valhalla_visitor_rules_template_first_and_last_lines_verbatim():
    assert VALHALLA_VISITOR_RULES_TEMPLATE[0] == (
        "If [1 searches a feature, any monetary treasure [1 captures will be given to you."
    )
    assert VALHALLA_VISITOR_RULES_TEMPLATE[-1] == "If no leader is available, the armies will be disbanded."


def test_valhalla_visitor_rules_unreachable_deadline_line_is_kept_but_separate():
    # Real content, but the original engine's own 9-line header limit
    # means it was never actually printed -- see this module's own
    # pre-existing "Turn-deadline voiding stays confirmed out of scope"
    # note for the independent confirmation.
    assert VALHALLA_VISITOR_RULES_UNREACHABLE_DEADLINE_LINE == (
        "If you miss the turn deadline, [1 will disappear and your orders for [ will be voided."
    )
    assert VALHALLA_VISITOR_RULES_UNREACHABLE_DEADLINE_LINE not in VALHALLA_VISITOR_RULES_TEMPLATE


# -- Phase 756: the ordinary, per-turn automatic Valhalla visit --------------


def test_valhalla_visit_count_and_last_visited_kingdom_default_correctly():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.GOOD, HOME))
    assert state.kingdoms[1].valhalla_visit_count == 0
    assert state.last_valhalla_visited_kingdom_id is None


def _kingdom_only_state(*kingdoms):
    state = GameState()
    for kingdom_id, alignment in kingdoms:
        state.add_kingdom(KingdomState(kingdom_id, f"K{kingdom_id}", Race.HUMAN, alignment, HexCoord(kingdom_id, kingdom_id)))
    return state


def test_finalize_gate_angel_visit_also_records_last_visited_and_visit_count():
    state = _state_with_winner()
    rng = ScriptedRandom([])

    visitor = finalize_gate_angel_visit(state, rng)

    assert visitor is not None
    assert state.last_valhalla_visited_kingdom_id == 1
    assert state.kingdoms[1].valhalla_visit_count == 1


def _playtest_like_state():
    # Two Divine Kings (never visited), one Good, one Evil, two Neutral: the playtest of the user.
    state = _kingdom_only_state(
        (1, Alignment.DIVINE), (2, Alignment.DIVINE), (3, Alignment.GOOD), (4, Alignment.EVIL), (5, Alignment.NEUTRAL),
        (6, Alignment.NEUTRAL),
    )
    for kingdom_id in range(1, 7):
        state.add_leader(LeaderState(kingdom_id, kingdom_id, f"King{kingdom_id}", HexCoord(kingdom_id, kingdom_id), is_king=True))
    return state


def test_each_eligible_king_is_visited_once_in_every_round_and_never_twice_in_a_row():
    state = _playtest_like_state()
    rng = random.Random(7)

    winners = []
    for turn in range(1, 41):
        state.turn_number = turn
        winners.append(finalize_ordinary_valhalla_visit(state, rng).kingdom_id)

    rounds = [winners[n:n + 4] for n in range(0, 40, 4)]
    assert all(sorted(members) == [3, 4, 5, 6] for members in rounds)
    assert all(first != second for first, second in zip(winners, winners[1:]))
    assert len({tuple(members) for members in rounds}) > 1  # drawn, not a fixed order


def test_the_draw_of_a_round_is_among_the_kings_still_waiting():
    state = _playtest_like_state()
    state.valhalla_cycle_visited = {3, 6}

    assert select_valhalla_recipient(state, ScriptedRandom([0.0])) == 4
    assert select_valhalla_recipient(state, ScriptedRandom([0.99])) == 5


def test_a_new_round_leaves_out_the_king_visited_last():
    state = _playtest_like_state()
    state.valhalla_cycle_visited = {3, 4, 5, 6}
    state.last_valhalla_visited_kingdom_id = 3

    assert select_valhalla_recipient(state, ScriptedRandom([0.0])) == 4
    assert state.valhalla_cycle_visited == set()


def test_an_older_game_reads_the_round_from_the_visit_counts():
    # Playtest after turn 7: King 3 had three visits (turns 2, 6 and 7), King 6 two, Kings 4 and 5 one: it is their turn.
    state = _playtest_like_state()
    for kingdom_id, visits in ((3, 3), (4, 1), (5, 1), (6, 2)):
        state.kingdoms[kingdom_id].valhalla_visit_count = visits
    state.last_valhalla_visited_kingdom_id = 3
    assert state.valhalla_cycle_visited is None

    assert valhalla_cycle_visited(state) == {3, 6}
    assert select_valhalla_recipient(state, ScriptedRandom([0.0])) == 4
    assert select_valhalla_recipient(state, ScriptedRandom([0.99])) == 5


def test_a_gate_angel_visit_counts_in_the_round():
    state = _state_with_winner()

    finalize_gate_angel_visit(state, ScriptedRandom([]))

    assert state.valhalla_cycle_visited == {1}


def test_the_only_eligible_king_is_visited_every_turn():
    state = _kingdom_only_state((1, Alignment.NEUTRAL), (2, Alignment.DIVINE))
    state.last_valhalla_visited_kingdom_id = 1

    assert select_valhalla_recipient(state, ScriptedRandom([0.0])) == 1


def test_no_visit_for_divine_undead_or_kingdoms_out_of_the_game():
    state = _kingdom_only_state((1, Alignment.DIVINE), (2, Alignment.UNDEAD), (3, Alignment.EVIL))
    state.kingdoms[3].out_of_game = True

    assert select_valhalla_recipient(state, ScriptedRandom([])) is None


def test_finalize_ordinary_valhalla_visit_returns_none_when_gate_angel_already_visited():
    state = _state_with_winner()

    result = finalize_ordinary_valhalla_visit(state, ScriptedRandom([]))

    assert result is None


def test_finalize_ordinary_valhalla_visit_spawns_a_real_visitor_with_no_gate_angel_cast():
    state = _kingdom_only_state((1, Alignment.GOOD))
    state.add_leader(LeaderState(1, 1, "King Foo", KING_LOCATION, is_king=True))
    # [0.0] draws the King; turn 1 (the GameState default) takes the fixed visitor of the early turns, with no further draw.
    rng = ScriptedRandom([0.0])

    visitor = finalize_ordinary_valhalla_visit(state, rng)

    assert visitor is not None
    assert visitor.kingdom_id == 1
    assert state.leaders[VALHALLA_VISITOR_LEADER_ID] is visitor
    assert state.last_valhalla_visited_kingdom_id == 1
    assert state.kingdoms[1].valhalla_visit_count == 1
    assert state.gate_angel_cycle_visited == {Alignment.GOOD}  # Gate Angel now refuses the Good alignment


def test_the_visited_alignments_are_forgotten_at_the_end_of_every_fifth_turn():
    state = _kingdom_only_state((1, Alignment.GOOD), (2, Alignment.EVIL))
    state.gate_angel_cycle_visited = {Alignment.NEUTRAL}
    state.turn_number = 4

    finalize_ordinary_valhalla_visit(state, random.Random(1))

    assert state.gate_angel_cycle_visited == set()


def test_the_visitor_has_the_sex_of_the_roster_hero_also_in_an_older_save(tmp_path):
    state = _state_with_winner()
    visitor = finalize_gate_angel_visit(state, ScriptedRandom([]))
    assert visitor.sex is Sex.MALE  # Arthur

    nouvelle = next(hero for hero in VALHALLA_ROSTER[Alignment.GOOD] if hero.name == "Nouvelle")
    visitor.name, visitor.sex = nouvelle.name, None
    save_game_state(state, tmp_path / "game.pickle")

    assert load_game_state(tmp_path / "game.pickle").leaders[VALHALLA_VISITOR_LEADER_ID].sex is Sex.FEMALE
