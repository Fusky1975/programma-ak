"""Tests for turn/office_holder.py -- see its module docstring for the
full derivation (Emperor's special-cased resolution vs. the other 9
offices' genuine Merit Point Rank contest).
"""

from __future__ import annotations

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState, RaceTitleTally
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.office import Office
from ak_engine.models.race import Race
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import Treasure
from ak_engine.models.valhalla import VALHALLA_VISITOR_LEADER_ID
from ak_engine.turn.combat import Quality
from ak_engine.turn.office_holder import (
    ALL_OFFICES,
    ARMY_RANKED_OFFICES,
    RANKED_OFFICES,
    apply_battle_fool_aptitude_escalation,
    apply_cravenest_temperament_escalation,
    army_office_rank,
    army_office_rival_best_points,
    cached_office_holder_leader_id,
    commit_army_office_holders,
    commit_office_holders,
    kingdom_best_army_candidate,
    kingdom_best_candidate,
    kingdom_runner_up,
    kingdom_runner_up_army,
    leader_office_rank,
    office_rival_best_points,
    resolve_all_army_office_holders,
    resolve_all_office_holders,
    resolve_army_office_holder,
    resolve_office_holder,
)

HOME = HexCoord(0, 0)


def make_state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, HOME, treasury=10))
    state.add_kingdom(KingdomState(2, "Defendia", Race.HUMAN, Alignment.NEUTRAL, HexCoord(1, 1), treasury=5))
    return state


def test_resolve_office_holder_emperor_reads_the_real_election_result():
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    state.emperor_kingdom_id = 1
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, tax=8))

    holder = resolve_office_holder(state, Office.EMPEROR)

    assert holder is not None
    assert holder.leader_id == 1
    assert holder.merit_points == 8  # emperor_merit_points == Tax_Base


def test_resolve_office_holder_emperor_none_before_any_election():
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))

    assert resolve_office_holder(state, Office.EMPEROR) is None


def test_resolve_office_holder_treasurer_picks_the_wealthier_king():
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    state.add_leader(LeaderState(2, 2, "Borin", HexCoord(1, 1), is_king=True))

    holder = resolve_office_holder(state, Office.TREASURER)

    assert holder is not None
    assert holder.leader_id == 1  # Attackia's own treasury (10) beats Defendia's (5)
    assert holder.merit_points == 10


def test_resolve_office_holder_treasurer_ineligible_for_independent_hero():
    state = make_state()
    state.add_leader(LeaderState(9, None, "Wanderer", HOME))  # no kingdom, no treasury

    assert resolve_office_holder(state, Office.TREASURER) is None


def test_resolve_office_holder_hero_can_win_an_office():
    # Rulebook [10.1]: "Anche un Eroe può aggiudicarsi una carica."
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    hero = LeaderState(50, 1, "Wandering Sage", HOME)
    hero.merit_tally.resurrection_bless_casts = 5
    state.add_leader(hero)

    holder = resolve_office_holder(state, Office.PRIEST)

    assert holder is not None
    assert holder.leader_id == 50
    assert holder.merit_points == 5


def test_an_independent_hero_never_holds_an_office_whatever_his_points():
    # User ruling 2026-11-28: the points of an Imperial Office do not count for a Hero in no Kingdom's service (a free
    # Kitralus with 18 Arch-Mage points used to take the title away from every player).
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    free = LeaderState(50, None, "Free Sage", HOME)
    free.merit_tally.resurrection_bless_casts = 9
    state.add_leader(free)

    assert resolve_office_holder(state, Office.PRIEST) is None


def test_a_title_the_gm_left_out_of_the_game_has_no_holder():
    # "Fool of Battles" was shown (and its perk applied) in a game created with that title switched off.
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    state.leaders[1].merit_tally.land_battles_lost_points = 5
    assert resolve_office_holder(state, Office.BATTLE_FOOL) is not None

    state.enabled_optional_offices = {Office.CURATOR}

    assert resolve_office_holder(state, Office.BATTLE_FOOL) is None


def test_resolve_office_holder_none_when_nobody_meets_the_minimum():
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))  # 0 Merit Points everywhere

    assert resolve_office_holder(state, Office.MARSHAL) is None


# -- Phase 550: the Valhalla visitor is never a genuine office candidate --


def test_resolve_office_holder_excludes_the_valhalla_visitor_even_with_the_highest_score():
    # AKGEN_reverse_engineering_report.md line 1440's own real save-file
    # example: "Two-Headed Eagle" has 127 Marshal points but is
    # explicitly excluded, so the correct titleholder is the King with
    # only 72.
    state = make_state()
    king = LeaderState(1, 1, "Giovanna", HOME, is_king=True)
    king.merit_tally.land_battles_won_points = 72
    state.add_leader(king)
    visitor = LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Two-Headed Eagle", HOME, valhalla_active_turn=state.turn_number)
    visitor.merit_tally.land_battles_won_points = 127
    state.add_leader(visitor)

    holder = resolve_office_holder(state, Office.MARSHAL)

    assert holder is not None
    assert holder.leader_id == 1
    assert holder.merit_points == 72


def test_resolve_office_holder_none_when_only_the_valhalla_visitor_qualifies():
    state = make_state()
    visitor = LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Visitor", HOME, valhalla_active_turn=state.turn_number)
    visitor.merit_tally.land_battles_won_points = 127
    state.add_leader(visitor)

    assert resolve_office_holder(state, Office.MARSHAL) is None


def test_resolve_office_holder_tiebreak_uses_treasury_then_tax_base():
    state = make_state()
    a = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    a.merit_tally.monster_hp_defeated = 10
    b = LeaderState(2, 2, "Borin", HexCoord(1, 1), is_king=True)
    b.merit_tally.monster_hp_defeated = 10
    state.add_leader(a)
    state.add_leader(b)

    holder = resolve_office_holder(state, Office.DEFENDER)

    # Tied at 10 points each -- kingdom 1's own treasury (10) beats kingdom 2's (5).
    assert holder is not None
    assert holder.leader_id == 1


def test_resolve_office_holder_tiebreak_falls_through_to_lower_leader_id():
    # Phase 377: a real third tie-break tier past treasury and tax base
    # -- both Kings share the same Kingdom (so treasury and tax base are
    # necessarily identical too), so only leader_id can break this tie.
    state = make_state()
    higher_id = LeaderState(7, 1, "Later Claimant", HOME, is_king=True)
    higher_id.merit_tally.monster_hp_defeated = 10
    lower_id = LeaderState(3, 1, "Earlier Claimant", HOME, is_king=True)
    lower_id.merit_tally.monster_hp_defeated = 10
    state.add_leader(higher_id)
    state.add_leader(lower_id)

    holder = resolve_office_holder(state, Office.DEFENDER)

    assert holder is not None
    assert holder.leader_id == 3


def test_cached_office_holder_leader_id_matches_the_uncached_result():
    # Phase 1193 efficiency: the cache is an optional, purely additive
    # memoization (several files' own duplicate _leader_combatant()-
    # style Combatant builders share one across 2 sibling Combatants
    # built in the same call) -- passing it must never change the
    # result, only how many times resolve_office_holder() actually runs.
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    leader.merit_tally.monster_hp_defeated = 10
    state.add_leader(leader)
    cache: dict = {}

    first = cached_office_holder_leader_id(state, Office.DEFENDER, cache)
    second = cached_office_holder_leader_id(state, Office.DEFENDER, cache)

    assert first == second == 1
    assert cache == {Office.DEFENDER: 1}


def test_cached_office_holder_leader_id_caches_a_none_result_too():
    state = make_state()
    cache: dict = {}

    assert cached_office_holder_leader_id(state, Office.DEFENDER, cache) is None
    assert Office.DEFENDER in cache
    assert cache[Office.DEFENDER] is None


def test_resolve_office_holder_previous_holder_wins_a_tie_over_more_treasury(monkeypatch):
    # Phase 475: SS14.4 tier 1, ahead of treasury/tax base/leader_id -- but only for the advanced titles (REPORTS.PAS Rank():
    # ``ofc >= Humanking``). Kingdom 2 has less treasury than kingdom 1 (see make_state()), but leader 2 is recorded as the
    # previous CHIEF_OF_STAFF titleholder.
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    state.add_leader(LeaderState(2, 2, "Borin", HexCoord(1, 1), is_king=True))
    state.office_holders[Office.CHIEF_OF_STAFF] = 2
    monkeypatch.setattr("ak_engine.turn.office_holder._leader_merit_points", lambda *args, **kwargs: 10)

    holder = resolve_office_holder(state, Office.CHIEF_OF_STAFF)

    assert holder is not None
    assert holder.leader_id == 2


def test_the_great_offices_are_not_kept_by_the_sitting_holder_on_a_tie():
    # User report (2026-12-09, a real game): two Kings tied for Grand Marshal and the one with the smaller treasury kept the
    # title. In the original ``Rank()`` the sitting holder keeps a tie only for the advanced titles; Marshal (like Chancellor,
    # Treasurer, Admiral, Defender, Priest, Mage) goes to the larger treasury, then tax base, then the lower character number.
    state = make_state()
    a = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    a.merit_tally.monster_hp_defeated = 10
    b = LeaderState(2, 2, "Borin", HexCoord(1, 1), is_king=True)
    b.merit_tally.monster_hp_defeated = 10
    state.add_leader(a)
    state.add_leader(b)
    state.office_holders[Office.DEFENDER] = 2  # Borin sat on it, with the smaller treasury

    holder = resolve_office_holder(state, Office.DEFENDER)

    assert holder is not None
    assert holder.leader_id == 1


def test_resolve_office_holder_stickiness_never_beats_a_genuinely_higher_score():
    state = make_state()
    previous_holder = LeaderState(2, 2, "Borin", HexCoord(1, 1), is_king=True)
    previous_holder.merit_tally.monster_hp_defeated = 5
    challenger = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    challenger.merit_tally.monster_hp_defeated = 10
    state.add_leader(previous_holder)
    state.add_leader(challenger)
    state.office_holders[Office.DEFENDER] = 2

    holder = resolve_office_holder(state, Office.DEFENDER)

    assert holder is not None
    assert holder.leader_id == 1  # strictly more Merit Points wins outright


def test_resolve_office_holder_no_stickiness_effect_without_a_recorded_previous_holder():
    state = make_state()
    a = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    a.merit_tally.monster_hp_defeated = 10
    b = LeaderState(2, 2, "Borin", HexCoord(1, 1), is_king=True)
    b.merit_tally.monster_hp_defeated = 10
    state.add_leader(a)
    state.add_leader(b)

    holder = resolve_office_holder(state, Office.DEFENDER)

    # state.office_holders is empty -- falls through to the pre-existing
    # treasury tier exactly as before Phase 475.
    assert holder is not None
    assert holder.leader_id == 1


def test_commit_office_holders_persists_the_winner_for_the_next_resolution():
    state = make_state()
    a = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    a.merit_tally.monster_hp_defeated = 10
    state.add_leader(a)

    commit_office_holders(state)

    assert state.office_holders[Office.DEFENDER] == 1


def test_commit_office_holders_leaves_a_now_vacant_office_untouched():
    state = make_state()
    a = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    a.merit_tally.monster_hp_defeated = 10
    state.add_leader(a)
    commit_office_holders(state)
    assert state.office_holders[Office.DEFENDER] == 1

    a.merit_tally.monster_hp_defeated = 0  # no longer meets OFFICE_MIN_POINTS
    commit_office_holders(state)

    assert state.office_holders[Office.DEFENDER] == 1  # sticky, not cleared to None


def test_commit_office_holders_never_writes_emperor():
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    state.emperor_kingdom_id = 1
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, tax=8))

    results = commit_office_holders(state)

    assert results[Office.EMPEROR] is not None
    assert Office.EMPEROR not in state.office_holders


# 2026-11-20 bug fix, user-confirmed via a live playtest: becoming an
# office's #1 holder used to never record the real `titchar[ofc] <>
# prevchar[ofc]` title-change event (SS93.1) anywhere, so the real
# `_ODesc` acquisition narrative never had anything to fire on.


def test_commit_office_holders_records_a_title_change_the_first_time_an_office_is_won():
    state = make_state()
    a = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    a.merit_tally.monster_hp_defeated = 10
    state.add_leader(a)

    commit_office_holders(state)

    assert state.office_title_change_notices[Office.DEFENDER] == 1


def test_commit_office_holders_records_no_title_change_for_an_unchanged_holder():
    state = make_state()
    a = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    a.merit_tally.monster_hp_defeated = 10
    state.add_leader(a)
    commit_office_holders(state)
    assert state.office_title_change_notices[Office.DEFENDER] == 1

    commit_office_holders(state)  # same holder again, second turn

    assert Office.DEFENDER not in state.office_title_change_notices


def test_commit_office_holders_records_a_title_change_when_the_holder_flips():
    state = make_state()
    a = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    a.merit_tally.monster_hp_defeated = 10
    state.add_leader(a)
    commit_office_holders(state)
    assert state.office_holders[Office.DEFENDER] == 1

    b = LeaderState(2, 2, "Borin", HexCoord(1, 1), is_king=True)
    b.merit_tally.monster_hp_defeated = 20  # beats Aldric's own 10
    state.add_leader(b)
    commit_office_holders(state)

    assert state.office_holders[Office.DEFENDER] == 2
    assert state.office_title_change_notices[Office.DEFENDER] == 2


def test_commit_office_holders_only_reports_offices_that_actually_changed():
    # A dict, not a growing log -- an office resolving to the same
    # holder every call never lingers in it just because *some other*
    # office changed hands this same call.
    state = make_state()
    a = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    a.merit_tally.monster_hp_defeated = 10
    state.add_leader(a)
    commit_office_holders(state)
    assert state.office_title_change_notices[Office.DEFENDER] == 1

    commit_office_holders(state)  # nothing changed this second call

    assert Office.DEFENDER not in state.office_title_change_notices
    assert Office.TREASURER not in state.office_title_change_notices  # Aldric already held it too


def test_resolve_office_holder_raises_for_a_non_office():
    state = make_state()
    import pytest

    with pytest.raises(ValueError):
        resolve_office_holder(state, "not-an-office")  # type: ignore[arg-type]


def test_resolve_all_office_holders_covers_every_real_office():
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))

    holders = resolve_all_office_holders(state)

    assert set(holders.keys()) == set(ALL_OFFICES)
    assert len(ALL_OFFICES) == 47
    assert len(RANKED_OFFICES) == 46


def test_resolve_office_holder_evilking_none_for_good_kingdom():
    # Attackia is Alignment.GOOD (see make_state()) -- King of Pain
    # requires an Evil-aligned Kingdom, so its own King never qualifies.
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))

    assert resolve_office_holder(state, Office.EVIL_KING) is None


def test_resolve_office_holder_evilking_resolves_for_an_evil_king():
    # Phase 369: King of Pain's real formula is plain Tax_Base(King).
    state = GameState()
    state.add_kingdom(KingdomState(1, "Mordoth", Race.HUMAN, Alignment.EVIL, HOME, treasury=10))
    king = LeaderState(1, 1, "Vaelgor", HOME, is_king=True)
    state.add_leader(king)
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, tax=30))

    holder = resolve_office_holder(state, Office.EVIL_KING)

    assert holder is not None
    assert holder.leader_id == 1


def test_resolve_office_holder_thiefprince_open_to_a_hero():
    # No King-only gate, unlike King of Pain -- a Hero can win it too.
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    hero = LeaderState(50, 1, "Sneak", HOME)
    hero.merit_tally.successful_thefts = 20
    state.add_leader(hero)

    holder = resolve_office_holder(state, Office.THIEF_PRINCE)

    assert holder is not None
    assert holder.leader_id == 50


def test_resolve_office_holder_race_title_blocked_before_the_turn_gate():
    # Human's own title (Office.HUMAN_KING) doesn't award a winner
    # before turn 4, even with points that clear OFFICE_MIN_POINTS.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Humania", Race.HUMAN, Alignment.NEUTRAL, HOME, treasury=10))
    king = LeaderState(1, 1, "Aldric", HOME, is_king=True, race=Race.HUMAN)
    state.add_leader(king)
    king.race_title_tally[Race.HUMAN] = RaceTitleTally(front_line_battles_won_points=50)
    state.turn_number = 1

    assert resolve_office_holder(state, Office.HUMAN_KING) is None

    state.turn_number = 4
    holder = resolve_office_holder(state, Office.HUMAN_KING)
    assert holder is not None
    assert holder.leader_id == 1


def test_resolve_office_holder_race_title_special_race_needs_an_owned_province():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Wyrmreach", Race.HUMAN, Alignment.NEUTRAL, HOME, treasury=10))
    king = LeaderState(1, 1, "Aldric", HOME, is_king=True, race=Race.HUMAN)
    state.add_leader(king)
    king.race_title_tally[Race.DRAGONS] = RaceTitleTally(front_line_battles_won_points=50)
    state.turn_number = 10  # past Dragon Lord's own turn-6 gate

    assert resolve_office_holder(state, Office.DRAGON_LORD) is None

    state.add_province(ProvinceState(HexCoord(3, 3), Terrain.MTNS, Race.DRAGONS, owner_kingdom_id=1))
    holder = resolve_office_holder(state, Office.DRAGON_LORD)
    assert holder is not None
    assert holder.leader_id == 1


# -- Phase 379: 18 more leader-scoped royal titles ---------------------------


def test_resolve_office_holder_ele_mage_reads_the_tally():
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    leader.merit_tally.elemental_spell_casts = 25
    state.add_leader(leader)

    holder = resolve_office_holder(state, Office.ELE_MAGE)

    assert holder is not None
    assert holder.leader_id == 1
    assert holder.merit_points == 25


def test_resolve_office_holder_plains_king_open_to_a_hero():
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    hero = LeaderState(50, 1, "Ranger", HOME)
    hero.merit_tally.plains_explorations = 10
    state.add_leader(hero)

    holder = resolve_office_holder(state, Office.PLAINS_KING)

    assert holder is not None
    assert holder.leader_id == 50


def test_resolve_office_holder_battle_fool_ranks_the_worst_combined_record():
    state = make_state()
    fool = LeaderState(1, 1, "Bumbler", HOME, is_king=True)
    fool.merit_tally.land_battles_won_points = 0
    fool.merit_tally.land_battles_lost_points = 5  # -5 combined
    hero = LeaderState(2, 2, "Champion", HexCoord(1, 1), is_king=True)
    hero.merit_tally.land_battles_won_points = 0
    hero.merit_tally.land_battles_lost_points = 2  # -2 combined
    state.add_leader(fool)
    state.add_leader(hero)

    holder = resolve_office_holder(state, Office.BATTLE_FOOL)

    assert holder is not None
    assert holder.leader_id == 1  # -(-5) = 5 beats -(-2) = 2
    assert holder.merit_points == 5


def test_resolve_office_holder_curator_counts_held_items():
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    state.add_leader(leader)
    state.add_item(Treasure.WAND_FIREBALL, owner_leader_id=1)
    state.add_item(Treasure.WAND_CHARM, owner_leader_id=1)
    state.add_item(Treasure.WAND_BLESS, owner_leader_id=1)

    holder = resolve_office_holder(state, Office.CURATOR)

    assert holder is not None
    assert holder.leader_id == 1
    assert holder.merit_points == 3


def test_resolve_office_holder_bravest_none_below_the_minimum():
    # Office.BRAVEST has OFFICE_MIN_POINTS == 15 (models/office.py).
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    leader.merit_tally.bravery_merit = 14
    state.add_leader(leader)

    assert resolve_office_holder(state, Office.BRAVEST) is None

    leader.merit_tally.bravery_merit = 15
    holder = resolve_office_holder(state, Office.BRAVEST)
    assert holder is not None
    assert holder.leader_id == 1


def test_resolve_office_holder_air_force_praetor_flagship_are_not_leader_scoped():
    # Army-scoped (Phase 394: resolve_army_office_holder()), not
    # leader-scoped -- they don't fit RANKED_OFFICES/OfficeHolder's
    # leader_id-only shape, so they stay out of it permanently, not just
    # until some future phase (see turn/office_holder.py's own Phase 394
    # addendum).
    assert Office.AIR_FORCE not in RANKED_OFFICES
    assert Office.PRAETOR not in RANKED_OFFICES
    assert Office.FLAGSHIP not in RANKED_OFFICES


# -- Army-scoped Royal Titles: Airforce/Praetor/Flagship (Phase 394) ------


def test_resolve_army_office_holder_airforce_picks_the_stronger_flying_army():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(HexCoord(1, 1), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, HOME))
    state.add_army(ArmyState(201, 2, ArmyType.EAGLE_WING, Quality.CRACK, HexCoord(1, 1)))

    holder = resolve_army_office_holder(state, Office.AIR_FORCE)

    assert holder is not None
    assert holder.army_id == 101  # Elite Dragon Wing beats Crack Eagle Wing


def test_resolve_army_office_holder_airforce_excludes_non_flying_types():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, HOME))

    assert resolve_army_office_holder(state, Office.AIR_FORCE) is None


def test_resolve_army_office_holder_requires_crack_or_elite_quality():
    # AVERAGE, not VETERAN: HOME is kingdom 1's own home province too, so
    # the peacetime home-province +1 bonus (turn/army_quality.py) would
    # otherwise lift VETERAN straight to CRACK and defeat the point of
    # this test.
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.AVERAGE, HOME))

    assert resolve_army_office_holder(state, Office.AIR_FORCE) is None


def test_resolve_army_office_holder_requires_a_valid_player_owner():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, None, ArmyType.DRAGON_WING, Quality.ELITE, HOME))  # mercenary

    assert resolve_army_office_holder(state, Office.AIR_FORCE) is None


def test_resolve_army_office_holder_praetor_excludes_flying_types():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, HOME))

    assert resolve_army_office_holder(state, Office.PRAETOR) is None


def test_resolve_army_office_holder_praetor_excludes_naval_types():
    # Praetor's own real text (models/office.py) restricts the title to
    # "the military land unit" -- a Fleet/Mermen/Whales army is neither
    # flying nor land, and must not qualify just because it isn't flying.
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.SEA, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, 1, ArmyType.FLEET, Quality.ELITE, HOME))

    assert resolve_army_office_holder(state, Office.PRAETOR) is None


def test_resolve_army_office_holder_praetor_picks_the_stronger_non_flying_army():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(HexCoord(1, 1), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_army(ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, HOME))
    state.add_army(ArmyState(201, 2, ArmyType.LEGION, Quality.CRACK, HexCoord(1, 1)))

    holder = resolve_army_office_holder(state, Office.PRAETOR)

    assert holder is not None
    assert holder.army_id == 101


def test_resolve_army_office_holder_excludes_an_army_type_with_no_known_base_strength():
    # Bug fix (crash): Elephants/Dinosaurs have variable strength that's
    # only ever rolled during a real battle -- army_peacetime_strength()
    # never has a roll to pass as an override, so it always raised a
    # ValueError here. 8 further real ArmyType ordinals (Vampires,
    # Marauders, Shamans, Crossbow, Javelins, Artillery, Spiders,
    # D_Turtle) have no rulebook-sourced stats at all and raised a bare
    # KeyError instead. Either way, this crashed resolve_army_office_
    # holder() -- and therefore commit_army_office_holders(), called
    # unconditionally every turn with no caller anywhere up to the Flask
    # route catching it -- the instant such an army reached Quality
    # Crack/Elite, an entirely ordinary outcome of normal play for
    # Elephants. Now excluded from candidacy instead of crashing.
    for army_type in (ArmyType.ELEPHANTS, ArmyType.DINOSAURS, ArmyType.VAMPIRES, ArmyType.CROSSBOW):
        state = make_state()
        state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
        state.add_army(ArmyState(101, 1, army_type, Quality.ELITE, HOME))

        assert resolve_army_office_holder(state, Office.PRAETOR) is None
        commit_army_office_holders(state)  # must not raise


def test_resolve_army_office_holder_flagship_requires_a_naval_army_type():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.SEA, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, 1, ArmyType.LEGION, Quality.ELITE, HOME))  # land, not naval

    assert resolve_army_office_holder(state, Office.FLAGSHIP) is None


def test_resolve_army_office_holder_flagship_picks_among_mermen_whale_fleet():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.SEA, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(HexCoord(1, 1), Terrain.SEA, Race.HUMAN, owner_kingdom_id=2))
    state.add_army(ArmyState(101, 1, ArmyType.WHALES, Quality.ELITE, HOME))
    state.add_army(ArmyState(201, 2, ArmyType.FLEET, Quality.CRACK, HexCoord(1, 1)))

    holder = resolve_army_office_holder(state, Office.FLAGSHIP)

    assert holder is not None
    assert holder.army_id == 101


def test_resolve_all_army_office_holders_covers_all_three_titles():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, HOME))

    holders = resolve_all_army_office_holders(state)

    assert set(holders) == set(ARMY_RANKED_OFFICES)
    assert holders[Office.AIR_FORCE] is not None
    assert holders[Office.PRAETOR] is None
    assert holders[Office.FLAGSHIP] is None


def test_resolve_army_office_holder_previous_holder_wins_a_tie():
    # Phase 633: the same Phase 475 tier-1 stickiness, for the 3 army-
    # scoped titles. Both armies are Elite Dragon Wings on Plains with
    # no commander -- a genuine score tie (Dragon Wing is monstrous, so
    # kingdom race never enters the formula either) -- so only
    # stickiness can decide it. Army 201 belongs to kingdom 2, which has
    # *less* treasury than kingdom 1 (see make_state()), so it would
    # lose the ordinary treasury tie-break tier outright if stickiness
    # didn't come first.
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(HexCoord(1, 1), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, HOME))
    state.add_army(ArmyState(201, 2, ArmyType.DRAGON_WING, Quality.ELITE, HexCoord(1, 1)))
    state.army_office_holders[Office.AIR_FORCE] = 201

    holder = resolve_army_office_holder(state, Office.AIR_FORCE)

    assert holder is not None
    assert holder.army_id == 201


def test_resolve_army_office_holder_no_stickiness_effect_without_a_recorded_previous_holder():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(HexCoord(1, 1), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, HOME))
    state.add_army(ArmyState(201, 2, ArmyType.DRAGON_WING, Quality.ELITE, HexCoord(1, 1)))

    holder = resolve_army_office_holder(state, Office.AIR_FORCE)

    # state.army_office_holders is empty -- falls through to the
    # pre-existing treasury tier: kingdom 1 (army 101) has more.
    assert holder is not None
    assert holder.army_id == 101


def test_commit_army_office_holders_persists_the_winner_for_the_next_resolution():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, HOME))

    commit_army_office_holders(state)

    assert state.army_office_holders[Office.AIR_FORCE] == 101


def test_commit_army_office_holders_leaves_a_now_vacant_office_untouched():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    army = ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, HOME)
    state.add_army(army)
    commit_army_office_holders(state)
    assert state.army_office_holders[Office.AIR_FORCE] == 101

    army.quality = Quality.AVERAGE  # no longer Crack/Elite -- no longer eligible
    commit_army_office_holders(state)

    assert state.army_office_holders[Office.AIR_FORCE] == 101  # sticky, not cleared


def test_commit_army_office_holders_records_a_title_change_the_first_time_a_title_is_won():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, HOME))

    commit_army_office_holders(state)

    assert state.army_office_title_change_notices == {Office.AIR_FORCE: 101}


def test_commit_army_office_holders_records_no_title_change_for_an_unchanged_holder():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, HOME))
    commit_army_office_holders(state)
    assert state.army_office_title_change_notices == {Office.AIR_FORCE: 101}

    commit_army_office_holders(state)  # same holder again, second turn

    assert state.army_office_title_change_notices == {}


# -- Phase 668: army-office ranking primitives (Rank/ftoppts/Best Hope/runner-up) --


def _army_ranking_state() -> GameState:
    # Kingdom 1 (Attackia): army 101 (Elite) is the strongest real
    # candidate, army 102 (Crack) its own weaker runner-up. Kingdom 2
    # (Defendia): army 201 (Crack), its own sole candidate. All three
    # sit away from either Kingdom's own home province -- being at
    # home bumps quality up a tier (turn/army_quality.py), which would
    # otherwise erase the Elite/Crack distinction this fixture needs.
    away1 = HexCoord(5, 5)
    away2 = HexCoord(6, 6)
    state = make_state()
    state.add_province(ProvinceState(away1, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(away2, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, away1))
    state.add_army(ArmyState(102, 1, ArmyType.DRAGON_WING, Quality.CRACK, away1))
    state.add_army(ArmyState(201, 2, ArmyType.DRAGON_WING, Quality.CRACK, away2))
    return state


def test_army_office_rank_counts_stronger_real_candidates():
    state = _army_ranking_state()

    assert army_office_rank(state, Office.AIR_FORCE, 101) == 1  # Elite beats both Crack armies
    assert army_office_rank(state, Office.AIR_FORCE, 102) == 2  # only 101 outscores it
    assert army_office_rank(state, Office.AIR_FORCE, 201) == 2  # same real standing as 102


def test_army_office_rival_best_points_excludes_same_kingdom():
    state = _army_ranking_state()
    kingdom2_best = kingdom_best_army_candidate(state, Office.AIR_FORCE, 2)

    rival_points = army_office_rival_best_points(state, Office.AIR_FORCE, 1)

    assert kingdom2_best is not None
    assert rival_points == kingdom2_best.merit_points  # kingdom 1's only real rival is army 201


def test_army_office_rival_best_points_zero_when_nobody_else_is_a_candidate():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(ArmyState(101, 1, ArmyType.DRAGON_WING, Quality.ELITE, HOME))

    assert army_office_rival_best_points(state, Office.AIR_FORCE, 1) == 0


def test_kingdom_best_army_candidate_picks_this_kingdoms_own_top_scorer():
    state = _army_ranking_state()

    best = kingdom_best_army_candidate(state, Office.AIR_FORCE, 1)

    assert best is not None
    assert best.army_id == 101


def test_kingdom_runner_up_army_picks_the_second_best_excluding_the_top():
    state = _army_ranking_state()

    runner_up = kingdom_runner_up_army(state, Office.AIR_FORCE, 1, exclude_army_id=101)

    assert runner_up is not None
    assert runner_up.army_id == 102


def test_kingdom_runner_up_army_none_with_only_one_real_candidate():
    state = _army_ranking_state()

    runner_up = kingdom_runner_up_army(state, Office.AIR_FORCE, 2, exclude_army_id=201)

    assert runner_up is None


# -- Phase 438: office ranking primitives (Rank/ftoppts/per-Kingdom Best Hope/runner-up) --


def _ranking_state() -> GameState:
    # Aldric and Cedric (both Attackia, kingdom 1) tie at 10 Defender
    # points; Borin (Defendia, kingdom 2) trails at 5.
    state = make_state()
    aldric = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    aldric.merit_tally.monster_hp_defeated = 10
    cedric = LeaderState(3, 1, "Cedric", HOME)
    cedric.merit_tally.monster_hp_defeated = 10
    borin = LeaderState(2, 2, "Borin", HexCoord(1, 1), is_king=True)
    borin.merit_tally.monster_hp_defeated = 5
    state.add_leader(aldric)
    state.add_leader(cedric)
    state.add_leader(borin)
    return state


def test_leader_office_rank_a_tie_for_the_lead_leaves_the_loser_second():
    state = _ranking_state()

    assert leader_office_rank(state, Office.DEFENDER, 1) == 1  # Aldric: nobody strictly beats 10, and he wins the tie
    # Cedric: tied with Aldric on points (same Riv%), but ``Rank()`` puts the loser of the tie second
    # (``IF bestofficer <> ldran THEN IF betters = 0 THEN betters:= 1``)
    assert leader_office_rank(state, Office.DEFENDER, 3) == 2
    assert leader_office_rank(state, Office.DEFENDER, 2) == 3  # Borin: beaten by both Aldric and Cedric


def test_treasurer_only_kings_score_so_heroes_are_never_ranked():
    # REPORTS.PAS Ofc_Pts: ``Treasurer: IF ldran < nkings THEN pts:= lgold[ldran]`` -- a hero of a rich Kingdom must not
    # inherit its treasury (user report SE0__T2.K6: Fusky ranked 15th with only 6 Kings, hero Samantha as Second Hope).
    state = make_state()
    state.kingdoms[1].treasury = 100
    state.kingdoms[2].treasury = 500
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    state.add_leader(LeaderState(2, 2, "Borin", HOME, is_king=True))
    for hero_id in range(10, 20):
        state.add_leader(LeaderState(hero_id, 2, f"Hero{hero_id}", HOME))  # ten heroes of the rich Kingdom

    assert leader_office_rank(state, Office.TREASURER, 2) == 1
    assert leader_office_rank(state, Office.TREASURER, 1) == 2  # not 12th: the heroes score nothing
    runner_up = kingdom_runner_up(state, Office.TREASURER, 2, exclude_leader_id=2)
    assert runner_up is None or runner_up.merit_points == 0
    assert resolve_office_holder(state, Office.TREASURER).leader_id == 2


def test_office_rival_best_points_excludes_the_querying_kingdom():
    state = _ranking_state()

    assert office_rival_best_points(state, Office.DEFENDER, 1) == 5  # Attackia's own rival is Borin (5)
    assert office_rival_best_points(state, Office.DEFENDER, 2) == 10  # Defendia's own rival is Aldric/Cedric (10)


def test_office_rival_best_points_zero_when_nobody_else_is_a_candidate():
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))

    assert office_rival_best_points(state, Office.DEFENDER, 1) == 0


def test_kingdom_best_candidate_picks_the_kingdoms_own_top_scorer():
    state = _ranking_state()

    best = kingdom_best_candidate(state, Office.DEFENDER, 1)

    assert best is not None
    assert best.leader_id == 1  # Aldric, tied with Cedric but encountered first
    assert best.merit_points == 10


def test_kingdom_best_candidate_ignores_the_minimum_points_gate():
    # Unlike resolve_office_holder(), the real pre-election "Best Hope"
    # scan never gates on OFFICE_MIN_POINTS -- a 0-point candidate is
    # still this kingdom's own best (and only) candidate.
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))  # 0 Merit Points

    assert resolve_office_holder(state, Office.MARSHAL) is None
    best = kingdom_best_candidate(state, Office.MARSHAL, 1)
    assert best is not None
    assert best.leader_id == 1
    assert best.merit_points == 0


def test_kingdom_runner_up_is_the_kingdoms_own_second_best_excluding_the_top():
    state = _ranking_state()

    runner_up = kingdom_runner_up(state, Office.DEFENDER, 1, exclude_leader_id=1)

    assert runner_up is not None
    assert runner_up.leader_id == 3  # Cedric, Attackia's own remaining candidate
    assert runner_up.merit_points == 10


def test_kingdom_runner_up_none_when_the_kingdom_has_only_one_candidate():
    state = _ranking_state()

    assert kingdom_runner_up(state, Office.DEFENDER, 2, exclude_leader_id=2) is None


def test_leader_office_rank_and_kingdom_best_candidate_handle_emperor():
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    state.add_leader(LeaderState(2, 2, "Borin", HexCoord(1, 1), is_king=True))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, tax=8))
    state.add_province(ProvinceState(HexCoord(1, 1), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, tax=3))

    assert leader_office_rank(state, Office.EMPEROR, 1) == 1  # Aldric's Tax_Base (8) beats Borin's (3)
    assert leader_office_rank(state, Office.EMPEROR, 2) == 2

    best = kingdom_best_candidate(state, Office.EMPEROR, 2)
    assert best is not None
    assert best.leader_id == 2
    assert best.merit_points == 3


# -- Phase 468: apply_cravenest_temperament_escalation() ------------------


def test_apply_cravenest_temperament_escalation_raises_a_valid_titleholders_temper():
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True, temper=Temper.COWARDLY)
    # King of Cowards is confirmed structurally unreachable via the real
    # merit-accrual path (courage_encounter_merit can only ever be <= 0)
    # -- inflated directly here, matching the report's own counterfactual
    # framing ("se fosse presente un titolare valido"), to prove the
    # *effect* itself works once a holder somehow exists.
    leader.merit_tally.courage_encounter_merit = 10
    state.add_leader(leader)

    apply_cravenest_temperament_escalation(state)

    assert state.leaders[1].temper == Temper.CAUTIOUS


def test_apply_cravenest_temperament_escalation_caps_at_berserk():
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True, temper=Temper.BERSERK)
    leader.merit_tally.courage_encounter_merit = 10
    state.add_leader(leader)

    apply_cravenest_temperament_escalation(state)

    assert state.leaders[1].temper == Temper.BERSERK


def test_apply_cravenest_temperament_escalation_is_a_noop_under_real_generated_data():
    # No leader's own courage_encounter_merit was artificially inflated
    # here -- resolve_office_holder(state, Office.CRAVENEST) finds nobody
    # meeting OFFICE_MIN_POINTS, exactly as the confirmed compiled bug
    # predicts, so the escalation has nothing to apply to.
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True, temper=Temper.COWARDLY)
    state.add_leader(leader)

    apply_cravenest_temperament_escalation(state)

    assert state.leaders[1].temper == Temper.COWARDLY


def test_apply_cravenest_temperament_escalation_skips_a_titleholder_with_no_recorded_temper():
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True, temper=None)
    leader.merit_tally.courage_encounter_merit = 10
    state.add_leader(leader)

    apply_cravenest_temperament_escalation(state)  # must not raise

    assert state.leaders[1].temper is None


# -- Phase 660: apply_battle_fool_aptitude_escalation() --------------------


def test_apply_battle_fool_aptitude_escalation_raises_a_valid_titleholders_tactics_aptitude():
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    leader.merit_tally.land_battles_lost_points = 2  # -(land+naval) == 2 == OFFICE_MIN_POINTS[BATTLE_FOOL]
    leader.skills = SkillTable(raw_values=[3, 2] + [0] * 28)  # Tactics (skill=3, aptitude=2)
    state.add_leader(leader)

    apply_battle_fool_aptitude_escalation(state)

    assert state.leaders[1].skills.pair_for_ability(Ability.TACTICAL) == (3, 3)


def test_apply_battle_fool_aptitude_escalation_caps_at_5():
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    leader.merit_tally.land_battles_lost_points = 2
    leader.skills = SkillTable(raw_values=[3, 5] + [0] * 28)
    state.add_leader(leader)

    apply_battle_fool_aptitude_escalation(state)

    assert state.leaders[1].skills.pair_for_ability(Ability.TACTICAL) == (3, 5)


def test_apply_battle_fool_aptitude_escalation_is_a_noop_with_no_holder():
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    leader.skills = SkillTable(raw_values=[3, 2] + [0] * 28)
    state.add_leader(leader)  # no merit_tally inflation -- below OFFICE_MIN_POINTS

    apply_battle_fool_aptitude_escalation(state)

    assert state.leaders[1].skills.pair_for_ability(Ability.TACTICAL) == (3, 2)


def test_apply_battle_fool_aptitude_escalation_skips_a_titleholder_with_no_recorded_skills():
    state = make_state()
    leader = LeaderState(1, 1, "Aldric", HOME, is_king=True)
    leader.merit_tally.land_battles_lost_points = 2
    state.add_leader(leader)  # skills stays None

    apply_battle_fool_aptitude_escalation(state)  # must not raise

    assert state.leaders[1].skills is None


# ---- The World Emperor "best hope" (Emerald Crown, "Know Tax Bases") -----------------------------------------------


def _two_kings_with_tax(first_tax: int, second_tax: int) -> GameState:
    state = make_state()
    state.add_leader(LeaderState(1, 1, "Aldric", HOME, is_king=True))
    state.add_leader(LeaderState(2, 2, "Borin", HexCoord(1, 1), is_king=True))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, tax=first_tax))
    state.add_province(ProvinceState(HexCoord(1, 1), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, tax=second_tax))
    return state


def test_the_emperor_best_hope_is_the_king_with_the_largest_tax_base_before_any_election():
    from ak_engine.turn.office_holder import emperor_best_hope

    best = emperor_best_hope(_two_kings_with_tax(9, 4))

    assert best is not None and best.leader_id == 1


def test_a_tie_for_the_lead_or_no_tax_at_all_leaves_the_emperor_best_hope_with_nobody():
    from ak_engine.turn.office_holder import emperor_best_hope

    assert emperor_best_hope(_two_kings_with_tax(5, 5)) is None
    assert emperor_best_hope(_two_kings_with_tax(0, 0)) is None


def test_the_elected_emperor_is_the_emperor_best_hope():
    from ak_engine.turn.office_holder import emperor_best_hope

    state = _two_kings_with_tax(1, 8)
    state.emperor_kingdom_id = 1

    assert emperor_best_hope(state).leader_id == 1


def test_becoming_the_emperor_best_hope_is_a_title_change_once_and_only_once():
    state = _two_kings_with_tax(9, 4)

    commit_office_holders(state)
    assert state.office_title_change_notices[Office.EMPEROR] == 1
    assert Office.EMPEROR not in state.office_holders

    commit_office_holders(state)
    assert Office.EMPEROR not in state.office_title_change_notices  # nothing changed the second time


def test_the_emperor_best_hope_lists_know_tax_bases_among_his_special_abilities():
    from ak_engine.report.turn_report import _offices_by_leader, _special_abilities_lines

    state = _two_kings_with_tax(9, 4)

    offices = _offices_by_leader(state)[1]
    lines = _special_abilities_lines(state.leaders[1], offices)

    assert Office.EMPEROR in offices
    assert any("WORLD EMPEROR: Know Tax Bases" in line for line in lines)


def test_ranking_ignores_a_free_hero_like_the_holder_resolution():
    from ak_engine.turn.office_holder import leader_office_rank

    state = GameState()
    state.add_kingdom(KingdomState(1, "Testland", Race.HUMAN, Alignment.NEUTRAL, HexCoord(0, 0)))
    state.add_leader(LeaderState(1, 1, "Fusky", HexCoord(0, 0), is_king=True))
    free = LeaderState(2, None, "Wanderer", HexCoord(1, 0))
    state.add_leader(free)

    assert leader_office_rank(state, Office.PRIEST, 1) == 1


def _state_with_a_mage():
    state = make_state()
    raw = [0] * 30
    raw[Ability.PSYCHIC.value * 2] = raw[Ability.PSYCHIC.value * 2 + 1] = 3
    state.add_leader(LeaderState(1, 1, "Vitello", HOME, is_king=True, skills=SkillTable(raw)))
    return state


def test_while_a_turn_is_carried_out_a_title_won_in_it_is_not_yet_in_force():
    # The Arch-Mage's Platinum Wand is announced in the report of the turn he first leads, but works from the next one.
    state = _state_with_a_mage()
    assert resolve_office_holder(state, Office.MAGE).leader_id == 1  # the live standing (what the report announces)

    state.office_titles_frozen = True
    assert resolve_office_holder(state, Office.MAGE) is None  # nobody held it as the last turn ended

    state.office_titles_frozen = False
    commit_office_holders(state)
    state.office_titles_frozen = True
    assert resolve_office_holder(state, Office.MAGE).leader_id == 1  # now it is in force for the next turn


def test_a_title_lost_during_the_turn_keeps_working_until_the_turn_ends():
    state = _state_with_a_mage()
    commit_office_holders(state)
    state.leaders[1].skills = SkillTable([0] * 30)  # drops below the threshold during the turn
    state.office_titles_frozen = True

    assert resolve_office_holder(state, Office.MAGE).leader_id == 1
    state.office_titles_frozen = False
    assert resolve_office_holder(state, Office.MAGE) is None


def test_run_turn_freezes_the_titles_and_thaws_them_after():
    from ak_engine.turn.turn_processor import run_turn

    state = _state_with_a_mage()
    seen = []
    import ak_engine.turn.turn_processor as turn_processor

    original = turn_processor._run_turn_inner
    turn_processor._run_turn_inner = lambda *a, **k: seen.append(state.office_titles_frozen) or []
    try:
        run_turn([], state)
    finally:
        turn_processor._run_turn_inner = original

    assert seen == [True]
    assert state.office_titles_frozen is False


def test_a_tie_for_grand_marshal_goes_to_the_larger_treasury_and_the_other_king_is_second():
    # The real game of 2026-12-09: Andrea (#3, treasury 4) and Fusky (#1, treasury 2) tied on Marshal points, both printed
    # "Rank 1, Riv% 100", and the one with less gold had the title. Now the larger treasury wins and the other King reads
    # "Rank 2, Riv% 100" (the original ``Rank()``: the loser of a tie for the lead is second).
    from ak_engine.turn.office_holder import office_rival_best_points

    state = make_state()
    fusky = LeaderState(1, 1, "Fusky", HOME, is_king=True)
    fusky.merit_tally.land_battles_won_points = 20
    andrea = LeaderState(3, 2, "Andrea", HexCoord(1, 1), is_king=True)
    andrea.merit_tally.land_battles_won_points = 20
    state.add_leader(fusky)
    state.add_leader(andrea)
    state.kingdoms[1].treasury = 2
    state.kingdoms[2].treasury = 4
    state.office_holders[Office.MARSHAL] = 1  # Fusky sat on it (e.g. from the first turn's tie)

    holder = resolve_office_holder(state, Office.MARSHAL)

    assert holder is not None and holder.leader_id == 3
    assert leader_office_rank(state, Office.MARSHAL, 3) == 1
    assert leader_office_rank(state, Office.MARSHAL, 1) == 2
    # the percentage of the best foreign rival is still 100 for both
    assert office_rival_best_points(state, Office.MARSHAL, 1) == office_rival_best_points(state, Office.MARSHAL, 2)
