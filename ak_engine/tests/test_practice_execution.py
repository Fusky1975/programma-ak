from __future__ import annotations

import random

import pytest

from ak_engine.models.advanced_ability import AdvancedAbilities, AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.office import Office
from ak_engine.models.race import Race
from ak_engine.turn.cast_execution import is_unfinalized_royal_heir
from ak_engine.turn.combat import Quality
from ak_engine.turn.practice_execution import (
    APT_RISE_CHANCE,
    MAX_SKILL_LEVEL,
    PRACTICE_CREDIT_RISE_THRESHOLD,
    PRACTICE_CREDIT_SOLO_GAIN,
    PRACTICE_CREDIT_TEACHER_GAIN,
    PRACTICE_CREDIT_TIED_GAIN,
    SAGE_DEVICE_DISCOVERY_CHANCE_PER_LEVEL,
    SUPER_SAGE_ABILITIES,
    SUPER_SAGE_UNIVERSITY_BONUS,
    TACTICAL_TRAINING_CHANCE,
    TACTICAL_WARGAMES_MASTERY_MULTIPLIER,
    PracticeExecutionResult,
    _improved_training_multiplier,
    _maybe_grant_advanced_ability,
    _maybe_make_gems,
    _maybe_raid_as_bandit,
    _maybe_receive_society_maps,
    _roll_sage_device_discovery,
    _select_discovery_to_grant,
    _teacher_aptitude_bonus,
    _wargames_mastery_multiplier,
    commit_pending_skill_advancements,
    execute_practice,
    execute_practice_group,
    execute_practice_tactical,
    execute_practice_tactical_group,
    resolve_practice_group,
    resolve_practice_pair,
    resolve_practice_solo,
    roll_practice_aptitude_gate,
)
from ak_engine.worldgen.archery_ability_level_schedule import build_archery_ability_level_schedule
from ak_engine.worldgen.druid_ability_level_schedule import build_druid_ability_level_schedule
from ak_engine.worldgen.explorer_ability_level_schedule import build_explorer_ability_level_schedule
from ak_engine.worldgen.melee_ability_level_schedule import build_melee_ability_level_schedule
from ak_engine.worldgen.sage_ability_level_schedule import build_sage_ability_level_schedule
from ak_engine.worldgen.special_ability_level_schedule import build_magic_ability_level_schedule
from ak_engine.worldgen.spy_ability_level_schedule import build_spy_ability_level_schedule
from ak_engine.worldgen.tactical_ability_level_schedule import build_tactical_ability_level_schedule
from ak_engine.worldgen.thief_ability_level_schedule import build_thief_ability_level_schedule

from _helpers import ScriptedRandom

LOCATION = HexCoord(3, 9)


def test_apt_rise_chance_matches_ctme_pas_table_exactly():
    # CTME.PAS: apt_rise: array[0..10] OF byte = (0,10,25,50,100,80,60,40,20,0,0);
    assert APT_RISE_CHANCE == (0.0, 0.10, 0.25, 0.50, 1.0, 0.80, 0.60, 0.40, 0.20, 0.0, 0.0)


def test_practice_credit_constants_match_the_real_formula():
    # AKGEN_reverse_engineering_report (2).md SS2/SS6 (Phase 449).
    assert PRACTICE_CREDIT_SOLO_GAIN == 5
    assert PRACTICE_CREDIT_TIED_GAIN == 10
    assert PRACTICE_CREDIT_TEACHER_GAIN == 5  # user ruling 2026-12-15: half the original 10
    assert PRACTICE_CREDIT_RISE_THRESHOLD == 100


def test_roll_practice_aptitude_gate_matches_rulebooks_own_worked_example():
    # "aptitude of 1: no trouble attaining level 1 (100%), 50% for level
    # 2, 25% for level 3, 12.5% for level 4."
    assert roll_practice_aptitude_gate(current_skill=0, aptitude=1, rng=ScriptedRandom([0.999])) is True
    assert roll_practice_aptitude_gate(current_skill=1, aptitude=1, rng=ScriptedRandom([0.49])) is True
    assert roll_practice_aptitude_gate(current_skill=1, aptitude=1, rng=ScriptedRandom([0.51])) is False
    assert roll_practice_aptitude_gate(current_skill=2, aptitude=1, rng=ScriptedRandom([0.24])) is True
    assert roll_practice_aptitude_gate(current_skill=2, aptitude=1, rng=ScriptedRandom([0.26])) is False
    assert roll_practice_aptitude_gate(current_skill=3, aptitude=1, rng=ScriptedRandom([0.124])) is True
    assert roll_practice_aptitude_gate(current_skill=3, aptitude=1, rng=ScriptedRandom([0.126])) is False


def test_roll_practice_aptitude_gate_always_succeeds_once_aptitude_covers_the_target():
    # deficit == 0 -> P == 1.0 -- rng.random() always returns < 1.0, so
    # the gate can never fail once aptitude already covers target_skill.
    assert roll_practice_aptitude_gate(current_skill=4, aptitude=9, rng=ScriptedRandom([0.999999])) is True


def test_roll_practice_aptitude_gate_aptitude_bonus_shrinks_the_effective_deficit():
    # Phase 473: current_skill=1, aptitude=1 -> deficit=1, P=0.5 unboosted
    # (0.6 fails); aptitude_bonus=1 -> deficit=0, P=1.0 (0.6 succeeds).
    assert roll_practice_aptitude_gate(current_skill=1, aptitude=1, rng=ScriptedRandom([0.6])) is False
    assert (
        roll_practice_aptitude_gate(current_skill=1, aptitude=1, rng=ScriptedRandom([0.6]), aptitude_bonus=1) is True
    )


def test_maybe_raise_aptitude_guard_consumes_no_rng_when_aptitude_already_at_cap():
    # Defensive guard: _maybe_raise_aptitude itself never rolls once
    # aptitude is already at MAX_SKILL_LEVEL -- in practice unreachable
    # via the real resolvers (aptitude=9 always makes levels_beyond_
    # aptitude 0 there, short-circuiting before this is even called), so
    # tested directly against the empty-list ScriptedRandom guard instead.
    from ak_engine.turn.practice_execution import _maybe_raise_aptitude

    assert _maybe_raise_aptitude(current_skill=4, aptitude=9, rng=ScriptedRandom([])) is False


# -- resolve_practice_solo (Phase 449: gate + persistent credit) -----------


def test_resolve_practice_solo_gate_success_earns_credit_not_an_immediate_rise():
    rng = ScriptedRandom([0.01])  # unconstrained (aptitude 9 >= target 1) -- gate always succeeds
    outcome = resolve_practice_solo(current_skill=0, aptitude=9, credit=0, rng=rng)

    assert outcome.skill_rose is False
    assert outcome.new_skill == 0
    assert outcome.new_credit == PRACTICE_CREDIT_SOLO_GAIN


def test_resolve_practice_solo_credit_crossing_the_threshold_rises_the_skill():
    rng = ScriptedRandom([0.01])
    outcome = resolve_practice_solo(current_skill=3, aptitude=9, credit=96, rng=rng)

    assert outcome.skill_rose is True
    assert outcome.new_skill == 4
    assert outcome.new_aptitude == 9
    assert outcome.new_credit == 1  # 96 + 5 - 100


def test_resolve_practice_solo_gate_failure_within_aptitude_never_rolls_for_aptitude():
    # aptitude(5) >= target level (3) -> deficit == 0 -> gate can never
    # fail (see test_roll_practice_aptitude_gate_always_succeeds...), so
    # this exercises the credit path instead -- only 1 rng call total; a
    # 2nd .random() call would raise IndexError.
    rng = ScriptedRandom([0.99])
    outcome = resolve_practice_solo(current_skill=2, aptitude=5, credit=0, rng=rng)

    assert outcome.skill_rose is False
    assert outcome.new_skill == 2
    assert outcome.new_credit == PRACTICE_CREDIT_SOLO_GAIN
    # A gate with zero levels-beyond-aptitude always succeeds regardless of
    # the drawn value, so the asserts above would hold even if the gate roll
    # were silently skipped -- this confirms it wasn't.
    assert rng._randoms == []


def test_resolve_practice_solo_gate_failure_beyond_aptitude_rolls_for_aptitude_increase():
    # current_skill=2, aptitude=1 -> target 3, deficit 2, gate P=0.25.
    # First roll (0.99) fails the gate; deficit>0 triggers the aptitude-
    # rise roll (APT_RISE_CHANCE[2]==0.25); 0.99 also fails that.
    rng = ScriptedRandom([0.99, 0.99])
    outcome = resolve_practice_solo(current_skill=2, aptitude=1, credit=0, rng=rng)

    assert outcome.skill_rose is False
    assert outcome.aptitude_rose is False
    assert outcome.new_skill == 2
    assert outcome.new_aptitude == 1
    assert outcome.new_credit is None  # gate failed -- credit path never reached


def test_resolve_practice_solo_aptitude_increase_succeeds():
    # current_skill=4, aptitude=0 -> target 5, deficit 5, gate P=2^-5.
    # APT_RISE_CHANCE[4] == 1.0 (guaranteed) once the gate fails.
    rng = ScriptedRandom([0.99, 0.01])
    outcome = resolve_practice_solo(current_skill=4, aptitude=0, credit=0, rng=rng)

    assert outcome.skill_rose is False
    assert outcome.aptitude_rose is True
    assert outcome.new_skill == 4
    assert outcome.new_aptitude == 1
    assert outcome.new_credit is None


def test_resolve_practice_solo_at_cap_gate_failure_is_a_full_noop():
    # SkillTable's documented 0-9 range -- the gate still rolls (Phase
    # 1189: an already-maxed ability must not be excluded from the
    # shared credit pool), but on gate *failure* nothing happens: no
    # credit touched (the credit path only runs on gate success), and
    # the gate-failure aptitude-rise attempt is still skipped at max
    # skill (that part of the original guard was never the bug).
    rng = ScriptedRandom([0.99])
    outcome = resolve_practice_solo(current_skill=MAX_SKILL_LEVEL, aptitude=9, credit=50, rng=rng)

    assert outcome.skill_rose is False
    assert outcome.aptitude_rose is False
    assert outcome.new_skill == MAX_SKILL_LEVEL
    assert outcome.new_aptitude == 9
    assert outcome.new_credit is None


def test_resolve_practice_solo_at_cap_gate_success_still_earns_credit_no_rise():
    # Phase 1189 bug fix: a maxed ability's own successful gate still
    # deposits into the shared experience_credit pool -- that credit can
    # go on to raise a completely different, non-maxed ability later the
    # same phase ("occult rule," module docstring) -- it just can't raise
    # *this* ability's own skill past MAX_SKILL_LEVEL.
    rng = ScriptedRandom([0.01])
    outcome = resolve_practice_solo(current_skill=MAX_SKILL_LEVEL, aptitude=9, credit=50, rng=rng)

    assert outcome.skill_rose is False
    assert outcome.new_skill == MAX_SKILL_LEVEL
    assert outcome.new_credit == 50 + PRACTICE_CREDIT_SOLO_GAIN


def test_resolve_practice_solo_at_cap_threshold_crossing_consumes_credit_without_rising():
    # Credit crossing the threshold at max skill still subtracts the full
    # threshold (matching turn/experience.py add_experience()'s own
    # analogous "consumed but wasted" treatment of the identical cap) --
    # the skill itself stays capped.
    rng = ScriptedRandom([0.01])
    outcome = resolve_practice_solo(current_skill=MAX_SKILL_LEVEL, aptitude=9, credit=96, rng=rng)

    assert outcome.skill_rose is False
    assert outcome.new_skill == MAX_SKILL_LEVEL
    assert outcome.new_credit == 96 + PRACTICE_CREDIT_SOLO_GAIN - PRACTICE_CREDIT_RISE_THRESHOLD


# -- resolve_practice_pair --------------------------------------------------


def test_resolve_practice_pair_immediate_rise_for_the_lower_skill_partner():
    # skill_a(1) < skill_b(3) -> a rises immediately (subject to
    # aptitude), no credit involved; b gets nothing this action -- 0 rng
    # calls for b confirmed via the single-value scripted queue
    # underflowing if b were rolled too.
    rng = ScriptedRandom([0.01] * 6)
    outcome_a, outcome_b = resolve_practice_pair(
        skill_a=1, aptitude_a=9, credit_a=0, skill_b=3, aptitude_b=9, credit_b=0, rng=rng
    )

    assert outcome_a.skill_rose is True
    assert outcome_a.new_skill == 2
    assert outcome_a.new_credit is None  # immediate rise, not credit
    assert outcome_b.skill_rose is False
    assert outcome_b.new_skill == 3


def test_resolve_practice_pair_reverse_order_still_favors_the_lower_skill_partner():
    rng = ScriptedRandom([0.01] * 6)
    outcome_a, outcome_b = resolve_practice_pair(
        skill_a=5, aptitude_a=9, credit_a=0, skill_b=2, aptitude_b=9, credit_b=0, rng=rng
    )

    assert outcome_a.skill_rose is False
    assert outcome_b.skill_rose is True
    assert outcome_b.new_skill == 3


def test_resolve_practice_pair_tied_skill_earns_credit_independently():
    rng = ScriptedRandom([0.01, 0.01])
    outcome_a, outcome_b = resolve_practice_pair(
        skill_a=2, aptitude_a=9, credit_a=0, skill_b=2, aptitude_b=9, credit_b=95, rng=rng
    )

    assert outcome_a.skill_rose is False
    assert outcome_a.new_credit == PRACTICE_CREDIT_TIED_GAIN
    assert outcome_b.skill_rose is True  # 95 + 10 crosses the threshold
    assert outcome_b.new_skill == 3
    assert outcome_b.new_credit == 5


# -- resolve_practice_group --------------------------------------------------


def test_resolve_practice_group_requires_at_least_two_practicers():
    with pytest.raises(ValueError):
        resolve_practice_group([(0, 9, 0)], rng=random.Random(0))


def test_resolve_practice_group_all_equal_earns_tied_credit_for_everyone():
    rng = ScriptedRandom([0.01, 0.01, 0.01])
    outcomes = resolve_practice_group([(2, 9, 0), (2, 9, 90), (2, 9, 0)], rng=rng)

    assert outcomes[0].skill_rose is False
    assert outcomes[0].new_credit == PRACTICE_CREDIT_TIED_GAIN
    assert outcomes[1].skill_rose is True  # 90 + 10 crosses the threshold
    assert outcomes[1].new_skill == 3
    assert outcomes[1].new_credit == 0
    assert outcomes[2].new_credit == PRACTICE_CREDIT_TIED_GAIN


def test_resolve_practice_group_only_the_minimum_skill_members_roll():
    # Two tied at the group minimum (1), one strictly higher (4) -- only
    # the two at the minimum get an immediate-rise (aptitude-permitting)
    # attempt; the higher-skill member gets nothing, no rng consumed.
    rng = ScriptedRandom([0.01] * 6)
    outcomes = resolve_practice_group([(1, 9, 0), (4, 9, 0), (1, 9, 0)], rng=rng)

    assert outcomes[0].skill_rose is True
    assert outcomes[1].skill_rose is False
    assert outcomes[1].new_skill == 4
    assert outcomes[2].skill_rose is True


def test_resolve_practice_group_rejects_a_mismatched_aptitude_bonuses_length():
    with pytest.raises(ValueError):
        resolve_practice_group([(1, 1, 0), (4, 9, 0)], rng=random.Random(0), aptitude_bonuses=[1])


def test_resolve_practice_group_aptitude_bonuses_thread_into_the_gate_roll():
    # Phase 473: same 0.6 gate roll as the direct roll_practice_aptitude_
    # gate test above -- unboosted (bonus 0) it fails the minimum-skill
    # member's own gate; boosted (bonus 1) it succeeds.
    rng = ScriptedRandom([0.6, 0.99, 0.01])  # 2nd: the failing member's aptitude-rise fallback; 3rd: the teacher's own gate
    outcomes = resolve_practice_group([(1, 1, 0), (4, 9, 0)], rng=rng, aptitude_bonuses=[0, 0])
    assert outcomes[0].skill_rose is False

    outcomes = resolve_practice_group([(1, 1, 0), (4, 9, 0)], rng=ScriptedRandom([0.6, 0.01]), aptitude_bonuses=[1, 0])
    assert outcomes[0].skill_rose is True


def _state_with_leader(skills: SkillTable | None) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    state.add_leader(LeaderState(1, kingdom_id=1, name="Practicer", location=LOCATION, skills=skills))
    return state


def test_execute_practice_attaches_a_fresh_skill_table_when_none_recorded():
    state = _state_with_leader(skills=None)

    # skill=0, aptitude=0 -> target 1, deficit 1, gate P=0.5; 0.01
    # succeeds, earning solo credit (not an immediate rise). Second value
    # pads Sage's own device-discovery roll (Phase 171) -- moot here
    # since current_skill=0 (pre-attempt) gives it a 0% chance.
    result = execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.01, 0.9]))

    assert isinstance(result, PracticeExecutionResult)
    assert result.skill_rose is False
    assert result.new_skill == 0
    assert result.new_aptitude == 0
    assert state.leaders[1].skills is not None
    assert state.leaders[1].skills.pair_for_ability(Ability.SAGE) == (0, 0)
    assert state.leaders[1].experience_credit == PRACTICE_CREDIT_SOLO_GAIN
    # Phase 853: a solo Practice has no co-practicer to ever credit as a
    # teacher -- teacher_leader_id stays at its own default, unlike the
    # group path, which sets it for a real skill rise.
    assert result.teacher_leader_id is None


def test_execute_practice_reuses_and_only_touches_the_practiced_abilitys_pair():
    raw = [0] * 30
    raw[Ability.NECROMANCY.value * 2] = 3
    raw[Ability.NECROMANCY.value * 2 + 1] = 5
    state = _state_with_leader(skills=SkillTable(raw))

    execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.01, 0.9]))

    # Sage earned credit off the fresh-zero baseline, into the leader's
    # own single shared counter (Phase 456: not a per-ability dict)...
    assert state.leaders[1].skills.pair_for_ability(Ability.SAGE) == (0, 0)
    assert state.leaders[1].experience_credit == PRACTICE_CREDIT_SOLO_GAIN
    # ...and Necromancy's own skill/aptitude pair (untouched by this call) is unaffected.
    assert state.leaders[1].skills.pair_for_ability(Ability.NECROMANCY) == (3, 5)


def test_execute_practice_credit_carries_over_and_raises_a_different_ability():
    # Phase 456's own real "occult rule" (AKGEN_reverse_engineering_
    # report (2).md SS3.3): the shared credit counter doesn't belong to
    # any one ability -- whichever ability's own attempt happens to push
    # it past 100 is the one that rises, even if most of that credit was
    # earned practicing something else entirely.
    state = _state_with_leader(skills=SkillTable([0] * 30))

    # Earns +5 solo credit on Sage (skill=0, aptitude=0 -> deficit=1,
    # gate P=0.5; second scripted value pads Sage's own moot device-
    # discovery roll, skill 0 gives it 0% chance regardless).
    execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.01, 0.9]))
    assert state.leaders[1].experience_credit == PRACTICE_CREDIT_SOLO_GAIN
    assert state.leaders[1].skills.pair_for_ability(Ability.SAGE) == (0, 0)

    # Fast-forward the shared counter to just below threshold, then
    # practice a *different* ability (Necromancy, skill=2/aptitude=9 so
    # the gate is guaranteed) -- its own +5 solo gain is what crosses
    # 100, so Necromancy rises, not Sage.
    state.leaders[1].experience_credit = 96
    raw = [0] * 30
    raw[Ability.NECROMANCY.value * 2] = 2
    raw[Ability.NECROMANCY.value * 2 + 1] = 9
    state.leaders[1].skills = SkillTable(raw)

    result = execute_practice(state, leader_id=1, ability=Ability.NECROMANCY, rng=ScriptedRandom([0.01]))

    assert result.skill_rose is True
    assert result.new_skill == 3
    # [3.13] "effetto fin dalla fase successiva" -- not yet written into
    # the real skill table until commit_pending_skill_advancements() runs.
    assert state.leaders[1].pending_skill_advancement == {Ability.NECROMANCY: (3, 9)}
    assert state.leaders[1].skills.pair_for_ability(Ability.NECROMANCY) == (2, 9)
    assert state.leaders[1].skills.pair_for_ability(Ability.SAGE) == (0, 0)  # never touched by the credit it earned
    assert state.leaders[1].experience_credit == 1  # 96 + 5 - 100

    commit_pending_skill_advancements(state)
    assert state.leaders[1].skills.pair_for_ability(Ability.NECROMANCY) == (3, 9)
    assert state.leaders[1].pending_skill_advancement == {}


def test_execute_practice_blocked_while_comatose():
    # Phase 310: Kill_Enemy's own coma variant ([4.25.2]) -- "non potrà
    # aumentare i talenti con l'esperienza."
    raw = [0] * 30
    raw[Ability.SAGE.value * 2] = 3
    state = _state_with_leader(skills=SkillTable(raw))
    state.leaders[1].is_comatose = True

    result = execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([]))

    assert result.skill_rose is False
    assert result.aptitude_rose is False
    # The real stored pair (and shared experience credit) are untouched.
    assert state.leaders[1].skills.pair_for_ability(Ability.SAGE) == (3, 0)
    assert state.leaders[1].experience_credit == 0


def test_execute_practice_tactical_still_works_while_comatose():
    # Training the leader's own *armies* doesn't depend on the leader's
    # own ability -- only raising the leader's own Talents is blocked.
    state = _state_with_leader(skills=None)
    state.leaders[1].is_comatose = True
    state.add_army(ArmyState(101, 1, ArmyType.LEGION, Quality.GREEN, LOCATION, commanded_by=1))
    state.add_army(ArmyState(102, 1, ArmyType.LEGION, Quality.CRACK, LOCATION, commanded_by=1))

    result = execute_practice(state, leader_id=1, ability=Ability.TACTICAL, rng=ScriptedRandom([0.01]))

    assert result.trained_army_ids == (101,)


def test_execute_practice_tactical_also_attempts_personal_skill_advancement():
    # 2026-11-21, user-confirmed (superseding [6.1]-only Phase 167/644): like
    # every other Talent, Practicing Tactical is also a [3.13] skill attempt
    # -- on top of training the leader's armies.
    state = _state_with_leader(skills=None)

    result = execute_practice(state, leader_id=1, ability=Ability.TACTICAL, rng=random.Random(0))

    assert result.not_implemented_for_ability is False
    assert result.trained_army_ids == ()
    assert result.new_skill is not None  # a real skill attempt was resolved
    assert state.leaders[1].skills is not None


def test_execute_practice_tactical_with_a_more_skilled_partner_raises_the_lower_leaders_skill():
    # The reported case: a King at Tactics 0 practicing with Gladstone (2).
    state = _state_with_leaders(1, 2)
    state.leaders[1].skills = SkillTable([0] * 30)
    state.leaders[2].skills = SkillTable([0] * 30)
    state.leaders[1].skills.set_pair_for_ability(Ability.TACTICAL, 0, 2)
    state.leaders[2].skills.set_pair_for_ability(Ability.TACTICAL, 2, 5)

    execute_practice_group(state, [1, 2], Ability.TACTICAL, rng=random.Random(0))

    # [3.13]: effective from the next phase, via the pending-advancement queue.
    assert state.leaders[1].pending_skill_advancement[Ability.TACTICAL][0] == 1


# -- Phase 822: a leader who already died earlier this same turn can't
# still execute a Practice order queued for a later phase --


def test_execute_practice_by_a_dead_leader_is_a_clean_no_op():
    state = _state_with_leader(skills=SkillTable([0] * 30))
    del state.leaders[1]  # died in an earlier phase this same turn

    result = execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([]))

    assert result.skill_rose is False
    assert result.aptitude_rose is False
    assert result.new_skill is None
    assert result.new_aptitude is None


def test_execute_practice_tactical_by_a_dead_leader_does_not_train_armies():
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.GREEN))
    state.add_army(_army(2, Quality.VETERAN))
    del state.leaders[1]  # died in an earlier phase this same turn

    result = execute_practice(state, leader_id=1, ability=Ability.TACTICAL, rng=ScriptedRandom([0.01]))

    assert result.trained_army_ids == ()
    assert state.armies[1].quality == Quality.GREEN  # untouched, not trained from beyond the grave


# -- Phase 167: Ability.TACTICAL's own army-training mechanic ([6.1]) -------
# Unaffected by Phase 449 -- Tactical never routes through the skill-rise
# mechanic at all, see module docstring.


def _army(army_id: int, quality: Quality, *, commanded_by: int | None = 1) -> ArmyState:
    return ArmyState(army_id, 1, ArmyType.BOWMEN, quality, LOCATION, commanded_by=commanded_by)


def test_execute_practice_tactical_trains_a_green_army_when_a_higher_tier_army_is_present():
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.GREEN))
    state.add_army(_army(2, Quality.VETERAN))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.0]))

    assert trained == (1,)
    assert state.armies[1].quality is Quality.AVERAGE
    assert state.armies[2].quality is Quality.VETERAN  # untouched, not itself trainable


def test_execute_practice_tactical_trains_a_crack_army_at_its_own_sourced_chance():
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.CRACK))
    state.add_army(_army(2, Quality.ELITE))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.001]))

    assert trained == (1,)
    assert state.armies[1].quality is Quality.ELITE


def test_execute_practice_tactical_requires_a_higher_quality_army_present():
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.GREEN))
    state.add_army(_army(2, Quality.GREEN))  # same tier, doesn't count as "higher"

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.0]))

    assert trained == ()
    assert state.armies[1].quality is Quality.GREEN


def test_execute_practice_tactical_leaves_elite_alone():
    # Elite has no next tier to rise to -- the one quality genuinely
    # absent from TACTICAL_TRAINING_CHANCE (see module docstring).
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.ELITE))
    state.add_army(_army(2, Quality.ELITE))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.0]))

    assert trained == ()
    assert state.armies[1].quality is Quality.ELITE


def test_execute_practice_tactical_trains_a_depleted_army_at_full_source_from_rules_ak():
    # Phase 263: RULES.AK [6.1]'s own complete table -- "Depleted =>
    # Green: 100%", still gated on an inspiring higher-quality army.
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.DEPLETED))
    state.add_army(_army(2, Quality.GREEN))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.0]))

    assert trained == (1,)
    assert state.armies[1].quality is Quality.GREEN


def test_execute_practice_tactical_trains_an_average_army_at_its_sourced_chance():
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.AVERAGE))
    state.add_army(_army(2, Quality.VETERAN))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.049]))

    assert trained == (1,)
    assert state.armies[1].quality is Quality.VETERAN


def test_execute_practice_tactical_trains_a_veteran_army_at_its_sourced_chance():
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.VETERAN))
    state.add_army(_army(2, Quality.CRACK))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.009]))

    assert trained == (1,)
    assert state.armies[1].quality is Quality.CRACK


def test_execute_practice_tactical_depleted_still_needs_an_inspiring_army():
    # Even the "100%" tier is gated on the same "train and inspire"
    # precondition -- no army present above Depleted means no roll.
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.DEPLETED))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.0]))

    assert trained == ()
    assert state.armies[1].quality is Quality.DEPLETED


def test_execute_practice_tactical_ignores_armies_commanded_by_someone_else():
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.GREEN, commanded_by=2))
    state.add_army(_army(2, Quality.VETERAN, commanded_by=2))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.0]))

    assert trained == ()


def test_execute_practice_tactical_fails_the_roll():
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.GREEN))
    state.add_army(_army(2, Quality.VETERAN))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.99]))

    assert trained == ()


# -- Phase 641: Improved Training (AIR_FORCE/PRAETOR/FLAGSHIP) --------------


def _titled_army(army_id: int, army_type, *, commanded_by: int | None = None) -> ArmyState:
    # ELITE clears every real army-office's own quality/strength minimum
    # (mirrors tests/test_office_holder.py's own AIR_FORCE/PRAETOR/
    # FLAGSHIP fixtures exactly). commanded_by defaults to None -- a
    # Dragon/Eagle Wing is a monstrous type (turn/battle_orchestrator.py
    # MONSTROUS_ARMY_RACE); commanding it with an ordinary Human, no-
    # Druidic-skill leader would trigger a real [4.32] Druidic-shortfall
    # quality penalty and defeat these fixtures' own point (the same
    # class of test contamination Phase 633 already hit and fixed) --
    # left uncommanded here since office *eligibility* itself never
    # requires a commander (test_office_holder.py's own fixtures don't
    # set one either).
    return ArmyState(army_id, 1, army_type, Quality.ELITE, LOCATION, commanded_by=commanded_by)


def _state_with_air_force_title() -> GameState:
    state = _state_with_leader(skills=None)
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_army(_titled_army(900, ArmyType.DRAGON_WING))
    return state


def _max_druid_skills() -> SkillTable:
    # Clears any real [4.32] Druidic-shortfall requirement outright, so
    # the end-to-end tests below can safely have their own practicing
    # leader directly command a monstrous Dragon/Eagle Wing army without
    # that unrelated mechanic interfering with the Improved Training
    # roll being tested.
    raw = [0] * 31
    raw[Ability.DRUID.value * 2] = 9
    raw[Ability.DRUID.value * 2 + 1] = 9
    return SkillTable(raw_values=raw)


def test_improved_training_multiplier_no_title_held():
    state = _state_with_leader(skills=None)
    army = _army(1, Quality.GREEN)
    state.add_army(army)

    assert _improved_training_multiplier(state, army, [army]) == 1.0


def test_improved_training_multiplier_matching_type_doubles():
    state = _state_with_air_force_title()
    army = ArmyState(1, 1, ArmyType.EAGLE_WING, Quality.GREEN, LOCATION)
    holder = state.armies[900]

    assert _improved_training_multiplier(state, army, [army, holder]) == 2.0


def test_improved_training_multiplier_non_matching_type_gets_one_and_a_half():
    state = _state_with_air_force_title()
    army = _army(1, Quality.GREEN)  # BOWMEN -- land, not flying
    holder = state.armies[900]

    assert _improved_training_multiplier(state, army, [army, holder]) == 1.5


def test_improved_training_multiplier_the_title_holder_does_not_boost_itself():
    state = _state_with_air_force_title()
    holder = state.armies[900]

    assert _improved_training_multiplier(state, holder, [holder]) == 1.0


def test_improved_training_multiplier_holder_outside_the_pool_grants_nothing():
    state = _state_with_air_force_title()
    army = ArmyState(1, 1, ArmyType.EAGLE_WING, Quality.GREEN, LOCATION)

    assert _improved_training_multiplier(state, army, [army]) == 1.0  # holder never passed in `pool`


def test_improved_training_multiplier_takes_the_best_of_multiple_titles():
    state = _state_with_leader(skills=None)
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    air_force = _titled_army(900, ArmyType.DRAGON_WING)  # non-matching for a land army
    praetor = _titled_army(901, ArmyType.LEGION)  # matching for a land army
    state.add_army(air_force)
    state.add_army(praetor)
    army = _army(1, Quality.GREEN)  # BOWMEN -- land, matches PRAETOR not AIR_FORCE

    assert _improved_training_multiplier(state, army, [army, air_force, praetor]) == 2.0


def test_execute_practice_tactical_the_improved_training_boost_reaches_the_real_roll():
    # GREEN's own base chance is 0.25 -- 0.3 fails it, but succeeds the
    # AIR_FORCE-doubled 0.5. Proves the multiplier actually reaches
    # rng.random(), not just computed and discarded.
    state = _state_with_leader(skills=_max_druid_skills())
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    holder = ArmyState(900, 1, ArmyType.DRAGON_WING, Quality.ELITE, LOCATION, commanded_by=1)
    trainee = ArmyState(1, 1, ArmyType.EAGLE_WING, Quality.GREEN, LOCATION, commanded_by=1)
    state.add_army(holder)  # the ELITE title-holder itself is the "inspiring" higher-tier army
    state.add_army(trainee)

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.3]))

    assert trained == (1,)
    assert state.armies[1].quality is Quality.AVERAGE


def test_execute_practice_tactical_the_title_holder_gets_no_self_boost():
    # Both the holder and the sibling are CRACK (rolling for Elite, base
    # chance 0.002, AIR_FORCE-doubled 0.004); 0.003 sits strictly
    # between the two. A third, ELITE land army supplies the "inspiring
    # higher-tier army" both CRACK armies need to be roll-eligible at
    # all ([6.1]: "need not be of the same type") without itself
    # contesting the AIR_FORCE title (ineligible type). The title-
    # holder's own roll must use the UNBOOSTED chance (fail at 0.003),
    # while the sibling flying army's own roll gets the doubled chance
    # (succeed at the same 0.003) -- same rng value, opposite outcomes,
    # isolating the self-exclusion rule from everything else.
    state = _state_with_leader(skills=_max_druid_skills())
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    holder = ArmyState(900, 1, ArmyType.DRAGON_WING, Quality.CRACK, LOCATION, commanded_by=1)
    sibling = ArmyState(1, 1, ArmyType.EAGLE_WING, Quality.CRACK, LOCATION, commanded_by=1)
    inspiration = ArmyState(2, 1, ArmyType.BOWMEN, Quality.ELITE, LOCATION, commanded_by=1)
    state.add_army(holder)
    state.add_army(sibling)
    state.add_army(inspiration)

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.003, 0.003]))

    assert trained == (1,)  # only the sibling trained up
    assert state.armies[900].quality is Quality.CRACK  # the title-holder itself, unboosted, stayed put
    assert state.armies[1].quality is Quality.ELITE


def test_execute_practice_tactical_group_pools_armies_across_co_practicing_leaders():
    # Phase 304: RULES.AK [6.1] -- "If two leaders Practice Tactics
    # together, their armies are pooled into the same training
    # maneuvers." Leader 1's own Green army has no higher-tier army of
    # its OWN command to inspire it, but leader 2 (co-practicing)
    # commands a Veteran army -- pooled, that's enough to train it,
    # which the single-leader execute_practice_tactical() alone could
    # never do for leader 1's own command.
    state = _state_with_leaders(1, 2)
    state.add_army(_army(1, Quality.GREEN, commanded_by=1))
    state.add_army(_army(2, Quality.VETERAN, commanded_by=2))

    trained_by_leader = execute_practice_tactical_group(state, [1, 2], rng=ScriptedRandom([0.0]))

    assert trained_by_leader == {1: (1,), 2: ()}
    assert state.armies[1].quality is Quality.AVERAGE
    assert state.armies[2].quality is Quality.VETERAN  # untouched, not itself trainable


def test_execute_practice_tactical_group_without_pooling_would_never_have_trained():
    # Same setup as above, but proves the *solo* mechanic genuinely
    # can't do this -- leader 1's own command alone has no inspiring
    # army, so execute_practice_tactical() finds nothing to train.
    state = _state_with_leaders(1, 2)
    state.add_army(_army(1, Quality.GREEN, commanded_by=1))
    state.add_army(_army(2, Quality.VETERAN, commanded_by=2))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([]))

    assert trained == ()
    assert state.armies[1].quality is Quality.GREEN


def test_execute_practice_tactical_group_reports_each_leaders_own_armies_only():
    state = _state_with_leaders(1, 2)
    state.add_army(_army(10, Quality.GREEN, commanded_by=1))
    state.add_army(_army(20, Quality.GREEN, commanded_by=2))
    state.add_army(_army(30, Quality.VETERAN, commanded_by=2))  # inspires both Green armies

    trained_by_leader = execute_practice_tactical_group(state, [1, 2], rng=ScriptedRandom([0.0, 0.0]))

    assert trained_by_leader[1] == (10,)  # leader 1's own result never lists leader 2's army id 20
    assert trained_by_leader[2] == (20,)
    assert state.armies[10].quality is Quality.AVERAGE
    assert state.armies[20].quality is Quality.AVERAGE
    assert state.armies[30].quality is Quality.VETERAN


def test_execute_practice_tactical_group_requires_at_least_two_leaders_via_execute_practice_group():
    state = _state_with_leaders(1)

    with pytest.raises(ValueError):
        execute_practice_group(state, [1], Ability.TACTICAL, rng=ScriptedRandom([]))


# -- Phase 770: AdvancedAbility.TACTICAL_WARGAMES_MASTERY, corrected from
# turn/aftermath.py's own post-battle mechanic to this one -- see this
# module's own Phase 770 addendum for the numeric proof. -----------------


def test_wargames_mastery_multiplier_no_ability_held():
    state = _state_with_leader(skills=None)
    assert _wargames_mastery_multiplier(state, leader_id=1) == 1.0


def test_wargames_mastery_multiplier_ability_held():
    state = _state_with_leader(skills=None)
    state.leaders[1].advanced_abilities.add(AdvancedAbility.TACTICAL_WARGAMES_MASTERY)
    assert _wargames_mastery_multiplier(state, leader_id=1) == TACTICAL_WARGAMES_MASTERY_MULTIPLIER


def test_wargames_mastery_multiplier_unknown_leader_id():
    state = _state_with_leader(skills=None)
    assert _wargames_mastery_multiplier(state, leader_id=999) == 1.0


def _away_army(army_id: int, quality: Quality, *, commanded_by: int | None = 1) -> ArmyState:
    # Deliberately NOT at LOCATION (the fixture Kingdom's own home
    # province) -- turn/army_quality.py compute_army_modified_quality()
    # gives a real "at home" quality bonus that can push a VETERAN army
    # up to CRACK, accidentally making it a real PRAETOR office
    # candidate and contaminating _improved_training_multiplier() with
    # an unintended 2.0 in these Wargames-Mastery-only isolation tests
    # -- the same class of test contamination Phase 633 already
    # documented for an unrelated mechanic. HexCoord(9, 9) mirrors this
    # same file's own existing "away from home" convention (line ~1337).
    return ArmyState(army_id, 1, ArmyType.BOWMEN, quality, HexCoord(9, 9), commanded_by=commanded_by)


def test_execute_practice_tactical_wargames_mastery_doubles_the_sourced_chance():
    # The ability's own worked example, exactly: "an Average unit now
    # has a 10% chance to improve" -- 0.05 doubled. 0.06 fails the base
    # chance but succeeds the doubled one, proving the multiplier
    # actually reaches rng.random(), not just computed and discarded.
    state = _state_with_leader(skills=None)
    state.leaders[1].advanced_abilities.add(AdvancedAbility.TACTICAL_WARGAMES_MASTERY)
    state.add_army(_away_army(1, Quality.AVERAGE))
    state.add_army(_away_army(2, Quality.VETERAN))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.06]))

    assert trained == (1,)
    assert state.armies[1].quality is Quality.VETERAN


def test_execute_practice_tactical_without_wargames_mastery_stays_at_the_base_chance():
    state = _state_with_leader(skills=None)
    state.add_army(_away_army(1, Quality.AVERAGE))
    state.add_army(_away_army(2, Quality.VETERAN))

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.06]))

    assert trained == ()
    assert state.armies[1].quality is Quality.AVERAGE


def test_execute_practice_tactical_group_wargames_mastery_is_resolved_per_practicing_leader():
    # Leader 1 holds the ability, leader 2 doesn't -- only leader 1's own
    # Average army gets the doubled chance; leader 2's identical army,
    # pooled alongside it, stays at the base (unmastered) chance. A
    # shared Veteran army (leader 1's own) inspires both Average armies
    # without itself being eligible to roll (no army above Veteran in
    # the pool), so it never consumes a scripted value.
    state = _state_with_leaders(1, 2)
    state.leaders[1].advanced_abilities.add(AdvancedAbility.TACTICAL_WARGAMES_MASTERY)
    state.add_army(_away_army(10, Quality.AVERAGE, commanded_by=1))
    state.add_army(_away_army(11, Quality.VETERAN, commanded_by=1))
    state.add_army(_away_army(20, Quality.AVERAGE, commanded_by=2))

    trained_by_leader = execute_practice_tactical_group(state, [1, 2], rng=ScriptedRandom([0.06, 0.06]))

    assert trained_by_leader[1] == (10,)  # 0.06 < 0.10 (doubled) -- trained
    assert trained_by_leader[2] == ()  # 0.06 >= 0.05 (base) -- not trained
    assert state.armies[10].quality is Quality.VETERAN
    assert state.armies[11].quality is Quality.VETERAN  # never rolled, no inspiring army above it
    assert state.armies[20].quality is Quality.AVERAGE


def test_execute_practice_tactical_wargames_mastery_composes_with_improved_training():
    # Both multipliers on the same army: GREEN's own base chance (0.25)
    # * Improved Training's AIR_FORCE-matching bonus (2.0) * Wargames
    # Mastery (2.0) = 1.0 exactly -- a real, single combined cap, not
    # two independent min(1.0, ...) calls that could each stay below 1.
    # A roll of 0.999 would fail either bonus alone but succeeds once
    # both are genuinely multiplied together.
    state = _state_with_leader(skills=_max_druid_skills())
    state.leaders[1].advanced_abilities.add(AdvancedAbility.TACTICAL_WARGAMES_MASTERY)
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    holder = ArmyState(900, 1, ArmyType.DRAGON_WING, Quality.ELITE, LOCATION, commanded_by=1)
    trainee = ArmyState(1, 1, ArmyType.EAGLE_WING, Quality.GREEN, LOCATION, commanded_by=1)
    state.add_army(holder)
    state.add_army(trainee)

    trained = execute_practice_tactical(state, leader_id=1, rng=ScriptedRandom([0.999]))

    assert trained == (1,)
    assert state.armies[1].quality is Quality.AVERAGE


# -- Phase 644: Practice Naval reaches the identical [6.1] mechanic --


def test_execute_practice_dispatches_naval_to_army_training():
    # Mirrors test_execute_practice_tactical_trains_a_green_army_when_a_
    # higher_tier_army_is_present, but through the real execute_practice()
    # dispatch with Ability.NAVAL -- proves the *dispatch* routes Naval
    # correctly, not just that the Tactical-named function still works.
    state = _state_with_leader(skills=None)
    state.add_army(_army(1, Quality.GREEN))
    state.add_army(_army(2, Quality.VETERAN))

    result = execute_practice(state, leader_id=1, ability=Ability.NAVAL, rng=ScriptedRandom([0.0] + [0.99] * 20))

    assert result.trained_army_ids == (1,)
    assert state.armies[1].quality is Quality.AVERAGE


def test_execute_practice_naval_also_attempts_personal_skill_advancement():
    # 2026-11-21, user-confirmed: supersedes Phase 644's "never raises the
    # personal skill" -- Naval, like Tactical, is also a [3.13] skill attempt.
    state = _state_with_leader(skills=None)

    result = execute_practice(state, leader_id=1, ability=Ability.NAVAL, rng=random.Random(0))

    assert result.trained_army_ids == ()
    assert result.new_skill is not None
    assert state.leaders[1].skills is not None


def test_execute_practice_group_dispatches_naval_to_army_training_pooling():
    # Mirrors test_execute_practice_tactical_group_pools_armies_across_
    # co_practicing_leaders, through execute_practice_group() with
    # Ability.NAVAL this time.
    state = _state_with_leaders(1, 2)
    state.add_army(_army(1, Quality.GREEN, commanded_by=1))
    state.add_army(_army(2, Quality.VETERAN, commanded_by=2))

    results = execute_practice_group(state, [1, 2], Ability.NAVAL, rng=ScriptedRandom([0.0] + [0.99] * 40))

    assert results[0].trained_army_ids == (1,)
    assert results[1].trained_army_ids == ()
    assert state.armies[1].quality is Quality.AVERAGE
    assert state.armies[2].quality is Quality.VETERAN  # untouched, not itself trainable


def test_tactical_training_chance_covers_all_five_transitions_per_rules_ak_6_1():
    # Phase 263: the complete RULES.AK [6.1] training-maneuvers table --
    # Elite has no next tier, so it's the only Quality absent here.
    assert set(TACTICAL_TRAINING_CHANCE) == {
        Quality.DEPLETED, Quality.GREEN, Quality.AVERAGE, Quality.VETERAN, Quality.CRACK,
    }
    assert TACTICAL_TRAINING_CHANCE[Quality.DEPLETED] == 1.0
    assert TACTICAL_TRAINING_CHANCE[Quality.GREEN] == 0.25
    assert TACTICAL_TRAINING_CHANCE[Quality.AVERAGE] == 0.05
    assert TACTICAL_TRAINING_CHANCE[Quality.VETERAN] == 0.01
    assert TACTICAL_TRAINING_CHANCE[Quality.CRACK] == 0.002


def test_execute_practice_raw_out_of_range_ability_is_not_implemented():
    state = _state_with_leader(skills=None)

    result = execute_practice(state, leader_id=1, ability=99, rng=ScriptedRandom([]))

    assert result.not_implemented_for_ability is True
    assert result.ability == 99
    assert state.leaders[1].skills is None


def test_execute_practice_sages_own_credit_still_accrues_normally():
    # Sage's own ordinary [3.13] skill-credit accrual runs like any
    # other ability, independent of its own extra device-discovery roll
    # (Phase 171).
    state = _state_with_leader(skills=None)

    result = execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.01, 0.9]))

    assert result.not_implemented_for_ability is False
    assert result.skill_rose is False
    assert state.leaders[1].experience_credit == PRACTICE_CREDIT_SOLO_GAIN


# --- execute_practice_group (Phase 46) ------------------------------------


def _state_with_leaders(*leader_ids: int, skills_by_id: dict[int, SkillTable | None] | None = None) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    skills_by_id = skills_by_id or {}
    for leader_id in leader_ids:
        state.add_leader(
            LeaderState(leader_id, kingdom_id=1, name=f"L{leader_id}", location=LOCATION, skills=skills_by_id.get(leader_id))
        )
    return state


def _skills_with(ability: Ability, skill: int, aptitude: int) -> SkillTable:
    raw = [0] * 30
    raw[ability.value * 2] = skill
    raw[ability.value * 2 + 1] = aptitude
    return SkillTable(raw)


def test_execute_practice_group_lower_skill_member_gets_deferred_rise():
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=9),
            2: _skills_with(Ability.NECROMANCY, skill=3, aptitude=9),
        },
    )

    results = execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.01] * 6))

    assert len(results) == 2
    assert results[0].skill_rose is True
    assert results[0].new_skill == 2
    assert results[1].skill_rose is False
    assert results[1].new_skill == 3
    # [3.13] "effetto fin dalla fase successiva" -- deferred, not immediate.
    assert state.leaders[1].pending_skill_advancement == {Ability.NECROMANCY: (2, 9)}
    assert state.leaders[1].skills.pair_for_ability(Ability.NECROMANCY) == (1, 9)
    assert state.leaders[2].pending_skill_advancement == {}
    assert state.leaders[2].skills.pair_for_ability(Ability.NECROMANCY) == (3, 9)
    assert state.leaders[1].experience_credit == 0  # immediate rise, no credit

    commit_pending_skill_advancements(state)
    assert state.leaders[1].skills.pair_for_ability(Ability.NECROMANCY) == (2, 9)


def test_execute_practice_group_tied_skill_earns_credit_independently_for_each():
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=2, aptitude=9),
            2: _skills_with(Ability.NECROMANCY, skill=2, aptitude=9),
        },
    )

    results = execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.01, 0.01]))

    assert results[0].skill_rose is False
    assert results[1].skill_rose is False
    assert state.leaders[1].experience_credit == PRACTICE_CREDIT_TIED_GAIN
    assert state.leaders[2].experience_credit == PRACTICE_CREDIT_TIED_GAIN


def test_execute_practice_group_tied_skill_credit_threshold_crossing_still_gives_no_teacher():
    # No co-practicer has strictly higher skill when tied, so no
    # candidate ever qualifies -- matches the source's "no teacher when
    # tied" rule, even when the credit accumulator itself does cross the
    # threshold and genuinely raises a skill level this call.
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=2, aptitude=9),
            2: _skills_with(Ability.NECROMANCY, skill=2, aptitude=9),
        },
    )
    state.leaders[1].experience_credit = 95

    results = execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.01, 0.01]))

    assert results[0].skill_rose is True  # 95 + 10 crosses the threshold
    assert results[0].new_skill == 3
    assert state.leaders[1].merit_tally.teaching_interactions == 0
    assert state.leaders[2].merit_tally.teaching_interactions == 0
    # Phase 853: no teacher_leader_id either, for the identical reason --
    # a real skill rise with nobody to credit as the tutor.
    assert results[0].teacher_leader_id is None


def test_execute_practice_group_three_leaders_only_minimum_skill_ones_roll():
    state = _state_with_leaders(
        1,
        2,
        3,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=9),
            2: _skills_with(Ability.NECROMANCY, skill=4, aptitude=9),
            3: _skills_with(Ability.NECROMANCY, skill=1, aptitude=9),
        },
    )

    results = execute_practice_group(state, [1, 2, 3], Ability.NECROMANCY, rng=ScriptedRandom([0.01] * 6))

    assert results[0].skill_rose is True
    assert results[1].skill_rose is False
    assert results[1].new_skill == 4
    assert results[2].skill_rose is True


def test_execute_practice_group_comatose_co_practicer_credit_stays_untouched():
    # Direct proof of the Phase 449/456 comatose/credit interaction: a
    # tied scenario would normally earn +10 credit for both co-
    # practicers, but a comatose participant's own experience_credit
    # must stay completely untouched, exactly like their skill/aptitude.
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=2, aptitude=9),
            2: _skills_with(Ability.NECROMANCY, skill=2, aptitude=9),
        },
    )
    state.leaders[1].is_comatose = True

    execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.01, 0.01]))

    assert state.leaders[1].experience_credit == 0
    assert state.leaders[2].experience_credit == PRACTICE_CREDIT_TIED_GAIN


# -- Phase 446: Teacher merit (Office.TEACHER) -----------------------------


def test_execute_practice_group_credits_teacher_merit_when_the_student_actually_levels_up():
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=9),
            2: _skills_with(Ability.NECROMANCY, skill=3, aptitude=9),
        },
    )

    results = execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.01] * 6))

    assert state.leaders[2].merit_tally.teaching_interactions == 1
    assert state.leaders[1].merit_tally.teaching_interactions == 0
    # Phase 853: the exact same selected teacher is also carried onto the
    # rising student's own result, for report/turn_report.py's own
    # render_practice_tutored() narration -- a second consumer of this
    # one already-computed fact, not a separate selection.
    assert results[0].teacher_leader_id == 2
    assert results[1].teacher_leader_id is None  # leader 2 never rose


def test_execute_practice_group_credits_only_the_current_officeholder_among_qualified_candidates():
    state = _state_with_leaders(
        1,
        2,
        3,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=9),
            2: _skills_with(Ability.NECROMANCY, skill=5, aptitude=9),
            3: _skills_with(Ability.NECROMANCY, skill=3, aptitude=9),
        },
    )
    # Leader 3 already qualifies as the current Teacher officeholder
    # (Office.TEACHER minpts=5) despite having lower skill than leader 2.
    state.leaders[3].merit_tally.teaching_interactions = 10

    execute_practice_group(state, [1, 2, 3], Ability.NECROMANCY, rng=ScriptedRandom([0.01] * 6))

    # Leader 1 learns from the officeholder (3); leader 3 -- also a student now, below leader 2 -- learns from 2.
    assert state.leaders[3].merit_tally.teaching_interactions == 11
    assert state.leaders[2].merit_tally.teaching_interactions == 1


def test_execute_practice_group_falls_back_to_the_highest_skill_candidate_without_an_officeholder():
    state = _state_with_leaders(
        1,
        2,
        3,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=9),
            2: _skills_with(Ability.NECROMANCY, skill=5, aptitude=9),
            3: _skills_with(Ability.NECROMANCY, skill=3, aptitude=9),
        },
    )

    execute_practice_group(state, [1, 2, 3], Ability.NECROMANCY, rng=ScriptedRandom([0.01] * 6))

    # Both students (1 and 3) rise, each taught by the highest-skill leader, 2.
    assert state.leaders[2].merit_tally.teaching_interactions == 2
    assert state.leaders[3].merit_tally.teaching_interactions == 0


def test_execute_practice_group_credits_no_teacher_for_an_aptitude_only_rise():
    # Aptitude rise != skill rise -- Teacher merit only ever credits a
    # real natural skill level actually gained.
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=0),
            2: _skills_with(Ability.NECROMANCY, skill=3, aptitude=9),
        },
    )

    results = execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.99, 0.01, 0.01]))

    assert results[0].skill_rose is False
    assert results[0].aptitude_rose is True
    assert state.leaders[2].merit_tally.teaching_interactions == 0
    # Phase 853: same "only a real skill rise gets a teacher" rule.
    assert results[0].teacher_leader_id is None


# -- Phase 473: Professor Whizdumb's own aptitude-gate bonus (SS2.5) -------


def test_teacher_aptitude_bonus_grants_one_to_a_strictly_lower_skilled_co_practicer():
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=1),
            2: _skills_with(Ability.NECROMANCY, skill=5, aptitude=9),
        },
    )
    state.leaders[2].merit_tally.teaching_interactions = 10  # qualifies as Office.TEACHER holder

    assert _teacher_aptitude_bonus(state, [1, 2], [(1, 1), (5, 9)]) == [1, 0]


def test_teacher_aptitude_bonus_is_zero_without_an_officeholder():
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=1),
            2: _skills_with(Ability.NECROMANCY, skill=5, aptitude=9),
        },
    )

    assert _teacher_aptitude_bonus(state, [1, 2], [(1, 1), (5, 9)]) == [0, 0]


def test_teacher_aptitude_bonus_is_zero_when_officeholder_is_tied_not_strictly_higher():
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=3, aptitude=1),
            2: _skills_with(Ability.NECROMANCY, skill=3, aptitude=9),
        },
    )
    state.leaders[2].merit_tally.teaching_interactions = 10

    assert _teacher_aptitude_bonus(state, [1, 2], [(3, 1), (3, 9)]) == [0, 0]


def test_teacher_aptitude_bonus_is_zero_when_officeholder_is_not_in_this_group():
    state = _state_with_leaders(
        1,
        2,
        3,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=1),
            2: _skills_with(Ability.NECROMANCY, skill=5, aptitude=9),
            3: _skills_with(Ability.NECROMANCY, skill=9, aptitude=9),
        },
    )
    state.leaders[3].merit_tally.teaching_interactions = 10  # officeholder, but absent from this group

    assert _teacher_aptitude_bonus(state, [1, 2], [(1, 1), (5, 9)]) == [0, 0]


def test_execute_practice_group_whizdumb_bonus_turns_a_failing_gate_into_a_success():
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=1),
            2: _skills_with(Ability.NECROMANCY, skill=5, aptitude=9),
        },
    )
    state.leaders[2].merit_tally.teaching_interactions = 10  # Office.TEACHER holder

    # Leader 1's own gate: target=2, aptitude=1, deficit=1, P=0.5 unboosted;
    # with the Whizdumb +1, deficit=0, P=1.0 -- 0.6 fails unboosted, succeeds boosted.
    results = execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.6, 0.01]))

    assert results[0].skill_rose is True
    assert results[0].new_skill == 2


def test_execute_practice_group_no_whizdumb_bonus_without_an_officeholder():
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=1),
            2: _skills_with(Ability.NECROMANCY, skill=5, aptitude=9),
        },
    )

    # Same 0.6 gate roll as the boosted test above, but no officeholder --
    # unboosted P=0.5 fails, falling through to the APT_RISE_CHANCE[1]=0.10
    # aptitude-rise roll, which also fails at 0.99.
    results = execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.6, 0.99, 0.01]))

    assert results[0].skill_rose is False


def test_execute_practice_group_no_whizdumb_bonus_when_titleholder_tied_with_student():
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=1),
            2: _skills_with(Ability.NECROMANCY, skill=1, aptitude=1),
        },
    )
    state.leaders[2].merit_tally.teaching_interactions = 10  # Office.TEACHER holder, but tied skill

    # Tied branch: both roll independently, neither boosted (holder isn't
    # strictly higher-skilled than the other). Each gate (0.6) fails at
    # unboosted P=0.5, then each aptitude-rise roll (0.99) fails too.
    results = execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.6, 0.99, 0.6, 0.99]))

    assert results[0].skill_rose is False
    assert results[1].skill_rose is False


def test_execute_practice_group_attaches_fresh_skill_tables_when_none_recorded():
    state = _state_with_leaders(1, 2)  # neither has skills recorded

    results = execute_practice_group(state, [1, 2], Ability.SAGE, rng=random.Random(0))

    assert state.leaders[1].skills is not None
    assert state.leaders[2].skills is not None
    assert len(results) == 2


def test_execute_practice_group_tactical_pools_armies_and_also_attempts_skill_advancement():
    # Phase 304: TACTICAL resolves army pooling through
    # execute_practice_tactical_group(); 2026-11-21 (user-confirmed) it then
    # also runs the ordinary [3.13] skill attempt for every co-practicer.
    state = _state_with_leaders(1, 2)

    results = execute_practice_group(state, [1, 2], Ability.TACTICAL, rng=random.Random(0))

    assert all(not r.not_implemented_for_ability for r in results)
    assert all(r.trained_army_ids == () for r in results)  # no armies commanded -- nothing to pool or train
    assert state.leaders[1].skills is not None
    assert state.leaders[2].skills is not None


def test_execute_practice_group_raw_out_of_range_ability_is_not_implemented():
    state = _state_with_leaders(1, 2)

    results = execute_practice_group(state, [1, 2], 99, rng=ScriptedRandom([]))

    assert all(r.not_implemented_for_ability for r in results)
    assert all(r.ability == 99 for r in results)


def test_execute_practice_group_requires_at_least_two_leaders():
    state = _state_with_leaders(1)

    with pytest.raises(ValueError):
        execute_practice_group(state, [1], Ability.SAGE, rng=random.Random(0))


# -- Phase 171: Sage's own device-discovery roll ([4.3.1]) --


def test_sage_device_discovery_chance_per_level_is_5_percent():
    assert SAGE_DEVICE_DISCOVERY_CHANCE_PER_LEVEL == 0.05


def test_execute_practice_sage_device_discovery_succeeds():
    # Skill 4, aptitude 9 (unconstrained) -- the rulebook's own worked
    # example ("a level-4 character... will average one discovery per
    # turn"). Chance = 4 * 5% = 20%. First roll (0.99) is the aptitude
    # gate, which always succeeds when unconstrained (Phase 449 -- earns
    # solo credit, not an immediate rise); second roll (0.15) succeeds
    # the independent device-discovery roll. A successful roll now also
    # grants a real Discovery (Phase 266) -- choice_indices=[0] picks the
    # first eligible not-yet-owned Discovery deterministically. Phase 795:
    # a third scripted roll (0.99) fails the new Analytical-Psychology
    # forced-first-proposal check (ldiscp=0 on a fresh leader). Phase 448:
    # a fresh state's ``discoveries_first_found_by`` is empty, so the
    # picked candidate isn't yet owned by any Kingdom in the world -- a
    # fourth scripted roll (0.01) is needed for the 5% world-diffusion
    # keep check.
    state = _state_with_leader(skills=_skills_with(Ability.SAGE, skill=4, aptitude=9))

    result = execute_practice(
        state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.99, 0.15, 0.99, 0.01], choice_indices=[0])
    )

    assert result.skill_rose is False
    assert state.leaders[1].experience_credit == PRACTICE_CREDIT_SOLO_GAIN
    assert result.device_discovered is True
    assert result.discovery_granted is not None
    assert result.discovery_granted in state.kingdoms[1].discoveries


def test_execute_practice_sage_device_discovery_fails_above_chance():
    # Same 20% chance as above; 0.25 >= 0.20 fails.
    state = _state_with_leader(skills=_skills_with(Ability.SAGE, skill=4, aptitude=9))

    result = execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.99, 0.25]))

    assert result.device_discovered is False


def test_execute_practice_sage_device_discovery_is_zero_chance_at_skill_zero():
    # A fresh (skill=0, aptitude=0) Sageness practicer has a 0 * 5% = 0%
    # discovery chance -- even an almost-zero roll must still fail. Three
    # values: the aptitude gate (fails, deficit=1 -> P=0.5), the
    # aptitude-rise roll it also triggers (APT_RISE_CHANCE[0]==0.0, so
    # any roll fails), then the device-discovery roll itself.
    state = _state_with_leader(skills=None)

    result = execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.99, 0.99, 0.001]))

    assert result.device_discovered is False


def test_execute_practice_sage_device_discovery_uses_pre_attempt_skill():
    # Skill 1, aptitude 9 (unconstrained), with credit already at 96 so
    # this call's own +5 gate success crosses the PRACTICE_CREDIT_RISE_
    # THRESHOLD and genuinely rises the skill this same call (1 -> 2).
    # The discovery roll must still use the *pre*-rise skill (1 * 5% =
    # 5%), not the post-rise one (2 * 5% = 10%) -- 0.07 is above the
    # correct 5% (fails) but below the wrong 10% (would incorrectly
    # succeed).
    state = _state_with_leader(skills=_skills_with(Ability.SAGE, skill=1, aptitude=9))
    state.leaders[1].experience_credit = 96

    result = execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.01, 0.07]))

    assert result.skill_rose is True
    assert result.new_skill == 2
    assert result.device_discovered is False


def test_execute_practice_non_sage_ability_never_sets_device_discovered():
    # Only one scripted value is supplied -- proves no extra roll is
    # consumed for a non-Sage ability (an IndexError would surface
    # otherwise, same as Sage's own extra-roll tests above).
    state = _state_with_leader(skills=None)

    result = execute_practice(state, leader_id=1, ability=Ability.MELEE, rng=ScriptedRandom([0.01]))

    assert result.device_discovered is False


# -- Phase 699: AdvancedAbility.SUPER_SAGE_I-V's own University bonus ----


def test_super_sage_university_bonus_is_5_percent():
    assert SUPER_SAGE_UNIVERSITY_BONUS == 0.05


def _leader_at_university(*, holds_ability: bool = True, at_home: bool = True, birth_recorded: bool = True) -> LeaderState:
    # kingdom_id=None throughout: these tests are only about the boolean
    # discovery-roll outcome, not the separate real-Discovery-granting
    # side effect (which needs its own scripted rng.choice()/diffusion
    # roll -- already covered by the pre-existing Phase 171/266 tests).
    leader = LeaderState(
        1,
        kingdom_id=None,
        name="Sage",
        location=LOCATION if at_home else HexCoord(9, 9),
        skills=_skills_with(Ability.SAGE, skill=0, aptitude=9),
    )
    if birth_recorded:
        leader.birth_x, leader.birth_y = LOCATION.x, LOCATION.y
    if holds_ability:
        leader.advanced_abilities.add(AdvancedAbility.SUPER_SAGE_I)
    return leader


def test_roll_sage_device_discovery_grants_the_flat_bonus_at_the_university():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = _leader_at_university()
    state.add_leader(leader)

    # skill=0 -> base chance 0%; the flat +5% bonus is the only thing
    # that can make 0.04 succeed.
    discovered, _ = _roll_sage_device_discovery(state, leader, current_skill=0, rng=ScriptedRandom([0.04]))

    assert discovered is True


def test_super_sage_bonus_adds_up_for_every_slot_held():
    # Per occurrence: two Super Sage slots are +10%, so 0.09 succeeds where one slot (+5%) would not.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = _leader_at_university()
    leader.advanced_abilities = AdvancedAbilities()
    leader.advanced_abilities.grant(AdvancedAbility.SUPER_SAGE_I, Ability.SAGE, 5)
    leader.advanced_abilities.grant(AdvancedAbility.SUPER_SAGE_II, Ability.SAGE, 6)
    state.add_leader(leader)

    discovered, _ = _roll_sage_device_discovery(state, leader, current_skill=0, rng=ScriptedRandom([0.09]))

    assert discovered is True


def test_roll_sage_device_discovery_no_bonus_without_the_advanced_ability():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = _leader_at_university(holds_ability=False)
    state.add_leader(leader)

    discovered, _ = _roll_sage_device_discovery(state, leader, current_skill=0, rng=ScriptedRandom([0.04]))

    assert discovered is False


def test_roll_sage_device_discovery_no_bonus_away_from_the_university():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = _leader_at_university(at_home=False)
    state.add_leader(leader)

    discovered, _ = _roll_sage_device_discovery(state, leader, current_skill=0, rng=ScriptedRandom([0.04]))

    assert discovered is False


def test_roll_sage_device_discovery_no_bonus_when_birth_province_unrecorded():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = _leader_at_university(birth_recorded=False)
    state.add_leader(leader)

    discovered, _ = _roll_sage_device_discovery(state, leader, current_skill=0, rng=ScriptedRandom([0.04]))

    assert discovered is False


def test_roll_sage_device_discovery_bonus_stacks_with_the_per_level_chance():
    # skill=4 -> base 20%; +5% bonus -> 25% total. 0.24 succeeds only
    # with the bonus (would fail against the bare 20% base).
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = _leader_at_university()
    leader.skills = _skills_with(Ability.SAGE, skill=4, aptitude=9)
    state.add_leader(leader)

    discovered, _ = _roll_sage_device_discovery(state, leader, current_skill=4, rng=ScriptedRandom([0.24]))

    assert discovered is True


def test_execute_practice_super_sage_bonus_reaches_end_to_end():
    # A kingdomless leader (no Discovery to grant to) keeps this an
    # isolated test of the bonus reaching device_discovered, without
    # needing to also script _select_discovery_to_grant()'s own rolls.
    state = GameState()
    leader = LeaderState(
        1, kingdom_id=None, name="Sage", location=LOCATION, skills=_skills_with(Ability.SAGE, skill=0, aptitude=9)
    )
    leader.birth_x, leader.birth_y = LOCATION.x, LOCATION.y
    leader.advanced_abilities.add(AdvancedAbility.SUPER_SAGE_III)
    state.add_leader(leader)

    # First roll (0.99) is the aptitude gate (always succeeds
    # unconstrained); second (0.04) is the device-discovery roll,
    # succeeding only via the +5% University bonus at skill 0.
    result = execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.99, 0.04]))

    assert result.device_discovered is True
    assert result.discovery_granted is None  # no kingdom to grant to


# -- Phase 266: Sage device-discovery acquisition (granting a real Discovery) --


def _sage_leader(*, kingdom_id: int = 1) -> LeaderState:
    return LeaderState(1, kingdom_id=kingdom_id, name="Sage", location=LOCATION)


def test_select_discovery_to_grant_excludes_already_owned():
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)
    kingdom.discoveries = {Discovery.LAND_SHIP, Discovery.SCYTHED_CHARIOTS}
    state.discoveries_first_found_by[Discovery.PONY_EXPRESS] = 1  # keep deterministic: no diffusion roll needed

    # 0.99 fails the new Analytical-Psychology forced-first-proposal check
    # (ldiscp=0 on a fresh leader); choice_indices=[0] then picks the first
    # entry of the *filtered* list -- confirms the two already-owned
    # discoveries were excluded from it (PONY_EXPRESS, ordinal 2, is the
    # first eligible one left).
    granted = _select_discovery_to_grant(state, kingdom, _sage_leader(), ScriptedRandom([0.99], choice_indices=[0]))

    assert granted is Discovery.PONY_EXPRESS


def test_select_discovery_to_grant_returns_none_when_kingdom_owns_everything():
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)
    kingdom.discoveries = set(Discovery)

    # Analytical Psychology is already owned too, so the forced-check
    # itself is never reached -- zero .random() values needed.
    granted = _select_discovery_to_grant(state, kingdom, _sage_leader(), ScriptedRandom([], choice_indices=[]))

    assert granted is None


def test_select_discovery_to_grant_permanently_excludes_hieroglyphic_and_scientific_method():
    # AKGEN_reverse_engineering_report (2).md SS4.2.1: these two ordinals
    # are never selected by ordinary research, even when they're the only
    # discoveries the kingdom doesn't already own.
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)
    kingdom.discoveries = set(Discovery) - {
        Discovery.LAND_SHIP,
        Discovery.HIEROGLYPHIC_TRANSLATION,
        Discovery.SCIENTIFIC_METHOD,
    }
    state.discoveries_first_found_by[Discovery.LAND_SHIP] = 1  # skip the diffusion roll

    # Analytical Psychology is already owned (kingdom owns everything
    # except LAND_SHIP/HIEROGLYPHIC/SCIENTIFIC_METHOD), so the forced-check
    # is skipped -- zero .random() values needed.
    granted = _select_discovery_to_grant(state, kingdom, _sage_leader(), ScriptedRandom([], choice_indices=[0]))

    assert granted is Discovery.LAND_SHIP


def test_select_discovery_to_grant_returns_none_when_only_excluded_ordinals_remain():
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)
    kingdom.discoveries = set(Discovery) - {Discovery.HIEROGLYPHIC_TRANSLATION, Discovery.SCIENTIFIC_METHOD}

    granted = _select_discovery_to_grant(state, kingdom, _sage_leader(), ScriptedRandom([], choice_indices=[]))

    assert granted is None


def test_select_discovery_to_grant_always_keeps_a_candidate_the_world_already_owns():
    # One scripted value for the new Analytical-Psychology forced-first-
    # proposal check (0.99 fails it, ldiscp=0). Zero further values would
    # surface an IndexError if the diffusion-bias roll for LAND_SHIP were
    # still consumed, proving it's skipped entirely whenever some Kingdom
    # in the world already has it.
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)
    state.discoveries_first_found_by[Discovery.LAND_SHIP] = 7

    granted = _select_discovery_to_grant(state, kingdom, _sage_leader(), ScriptedRandom([0.99], choice_indices=[0]))

    assert granted is Discovery.LAND_SHIP


def test_select_discovery_to_grant_rerolls_95_percent_of_the_time_when_world_lacks_it():
    # 0.99 fails the forced-check first. Neither candidate is in
    # discoveries_first_found_by. The first pick (LAND_SHIP, index 0)
    # rolls 0.5 -- above the 5% keep chance, so it's rerolled; the second
    # pick (SCYTHED_CHARIOTS, index 1) rolls 0.01 -- below 5%, so it's kept.
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)

    granted = _select_discovery_to_grant(
        state, kingdom, _sage_leader(), ScriptedRandom([0.99, 0.5, 0.01], choice_indices=[0, 1])
    )

    assert granted is Discovery.SCYTHED_CHARIOTS


# -- Phase 795: Analytical Psychology's own forced first proposal --
# Desktop/DISCVAL.md sections 4.2/15.2-15.3 --


def test_select_discovery_to_grant_forces_analytical_psychology_below_the_threshold():
    # ldiscp=0 on a fresh leader -> forced only if int(r*4)==0, i.e. r<0.25.
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)
    state.discoveries_first_found_by[Discovery.ANALYTICAL_PSYCHOLOGY] = 1  # known elsewhere -- no keep-chance roll

    granted = _select_discovery_to_grant(state, kingdom, _sage_leader(), ScriptedRandom([0.1], choice_indices=[]))

    assert granted is Discovery.ANALYTICAL_PSYCHOLOGY


def test_select_discovery_to_grant_does_not_force_analytical_psychology_above_the_threshold():
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)
    state.discoveries_first_found_by[Discovery.LAND_SHIP] = 1  # the ordinary fallback candidate

    granted = _select_discovery_to_grant(state, kingdom, _sage_leader(), ScriptedRandom([0.9], choice_indices=[0]))

    assert granted is Discovery.LAND_SHIP


def test_select_discovery_to_grant_forces_analytical_psychology_unconditionally_at_ldiscp_3():
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)
    leader = _sage_leader()
    leader.merit_tally.discoveries_found_first = 2  # ldiscp = 2*2 + 0 = 4 (>= 3)
    state.discoveries_first_found_by[Discovery.ANALYTICAL_PSYCHOLOGY] = 1

    # int(r*4) maxes out at 3 for any r < 1.0 -- ldiscp=4 forces regardless.
    granted = _select_discovery_to_grant(state, kingdom, leader, ScriptedRandom([0.999], choice_indices=[]))

    assert granted is Discovery.ANALYTICAL_PSYCHOLOGY


def test_select_discovery_to_grant_skips_the_forced_check_when_the_kingdom_already_owns_it():
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)
    kingdom.discoveries = {Discovery.ANALYTICAL_PSYCHOLOGY}
    state.discoveries_first_found_by[Discovery.LAND_SHIP] = 1

    # No .random() values scripted at all -- an IndexError would surface if
    # the forced-check roll were consumed despite the Kingdom already
    # owning Analytical Psychology.
    granted = _select_discovery_to_grant(state, kingdom, _sage_leader(), ScriptedRandom([], choice_indices=[0]))

    assert granted is Discovery.LAND_SHIP


def test_select_discovery_to_grant_forced_candidate_still_passes_through_the_ordinary_filters():
    # Forced to Analytical Psychology (ldiscp=4, unconditional), but it's
    # unknown to the whole world and fails its own 5% keep-chance roll --
    # forcing the proposal must not bypass that filter (DISCVAL section
    # 4.2): the loop falls through to an ordinary rng.choice() draw next.
    state = GameState()
    kingdom = KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION)
    leader = _sage_leader()
    leader.merit_tally.discoveries_found_first = 2  # ldiscp = 4
    state.discoveries_first_found_by[Discovery.LAND_SHIP] = 1

    granted = _select_discovery_to_grant(
        state, kingdom, leader, ScriptedRandom([0.999, 0.5], choice_indices=[0])
    )

    assert granted is Discovery.LAND_SHIP


def test_execute_practice_sage_discovery_grants_a_real_discovery_to_the_kingdom():
    state = _state_with_leader(skills=_skills_with(Ability.SAGE, skill=4, aptitude=9))

    # Third scripted roll (0.99) fails the Analytical-Psychology forced-
    # first-proposal check (ldiscp=0); fourth (0.01) is the world-diffusion
    # keep check.
    result = execute_practice(
        state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.99, 0.15, 0.99, 0.01], choice_indices=[0])
    )

    assert result.device_discovered is True
    assert result.discovery_granted is not None
    assert state.kingdoms[1].discoveries == {result.discovery_granted}


def test_execute_practice_sage_discovery_grants_nothing_for_a_kingdomless_hero():
    state = GameState()
    state.add_leader(LeaderState(1, kingdom_id=None, name="Wanderer", location=LOCATION,
                                  skills=_skills_with(Ability.SAGE, skill=4, aptitude=9)))

    result = execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.99, 0.15]))

    assert result.device_discovered is True
    assert result.discovery_granted is None


def test_execute_practice_sage_discovery_grants_nothing_when_kingdom_already_complete():
    state = _state_with_leader(skills=_skills_with(Ability.SAGE, skill=4, aptitude=9))
    state.kingdoms[1].discoveries = set(Discovery)

    result = execute_practice(state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.99, 0.15]))

    assert result.device_discovered is True
    assert result.discovery_granted is None
    assert state.kingdoms[1].discoveries == set(Discovery)


# -- Phase 271: Chancellor Merit Points -- world-first vs. not-first --


def test_execute_practice_sage_discovery_credits_the_worlds_first_discoverer():
    state = _state_with_leader(skills=_skills_with(Ability.SAGE, skill=4, aptitude=9))

    result = execute_practice(
        state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.99, 0.15, 0.99, 0.01], choice_indices=[0])
    )

    assert result.discovery_granted is Discovery.LAND_SHIP
    leader = state.leaders[1]
    assert leader.merit_tally.discoveries_found_first == 1
    assert leader.merit_tally.discoveries_found_not_first == 0
    assert state.discoveries_first_found_by[Discovery.LAND_SHIP] == 1


def test_execute_practice_sage_discovery_credits_a_later_independent_discoverer():
    # Another Kingdom (2) already discovered LAND_SHIP first; Kingdom 1's
    # own leader now discovers it independently via Practice.
    state = _state_with_leader(skills=_skills_with(Ability.SAGE, skill=4, aptitude=9))
    state.add_kingdom(KingdomState(2, "Rivalia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    state.discoveries_first_found_by[Discovery.LAND_SHIP] = 2

    result = execute_practice(
        state, leader_id=1, ability=Ability.SAGE, rng=ScriptedRandom([0.99, 0.15, 0.99], choice_indices=[0])
    )

    assert result.discovery_granted is Discovery.LAND_SHIP
    leader = state.leaders[1]
    assert leader.merit_tally.discoveries_found_first == 0
    assert leader.merit_tally.discoveries_found_not_first == 1
    assert state.discoveries_first_found_by[Discovery.LAND_SHIP] == 2  # unchanged -- kingdom 2 stays first


# -- Phase 259/553: Royal Heir resurrection eligibility --
#
# Phase 553 correction: execute_practice()/execute_practice_group() no
# longer clear is_royal_heir on a skill/aptitude rise -- the real engine
# (AKGEN_reverse_engineering_report (5).md SS6.2/SS11.1) gates
# eligibility on a numeric Total_USkill(leader) < 7 threshold instead,
# checked dynamically via turn/cast_execution.py
# is_unfinalized_royal_heir(), not by mutating this flag here.


def test_execute_practice_does_not_clear_is_royal_heir_when_skill_rises():
    state = _state_with_leader(skills=SkillTable(raw_values=[0] * 31))
    state.leaders[1].experience_credit = 96  # +5 this call crosses the threshold
    state.leaders[1].is_royal_heir = True

    result = execute_practice(state, leader_id=1, ability=Ability.MELEE, rng=ScriptedRandom([0.01]))

    assert result.skill_rose is True
    assert state.leaders[1].is_royal_heir is True  # Phase 553: no longer cleared here


def test_execute_practice_leaves_is_royal_heir_when_nothing_rises():
    state = _state_with_leader(skills=SkillTable(raw_values=[0] * 31))
    state.leaders[1].is_royal_heir = True

    # skill=0, aptitude=0 -- both the aptitude gate and the aptitude-rise
    # roll it triggers fail (APT_RISE_CHANCE[0] == 0.0 too).
    result = execute_practice(state, leader_id=1, ability=Ability.MELEE, rng=ScriptedRandom([0.99, 0.99]))

    assert result.skill_rose is False
    assert result.aptitude_rose is False
    assert state.leaders[1].is_royal_heir is True  # untouched -- nothing actually improved


def test_execute_practice_non_heir_is_royal_heir_stays_false():
    state = _state_with_leader(skills=SkillTable(raw_values=[0] * 31))
    state.leaders[1].experience_credit = 96

    result = execute_practice(state, leader_id=1, ability=Ability.MELEE, rng=ScriptedRandom([0.01]))

    assert result.skill_rose is True
    assert state.leaders[1].is_royal_heir is False  # was already False -- stays False


def test_execute_practice_group_does_not_clear_is_royal_heir_for_either_leader():
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=9),
            2: _skills_with(Ability.NECROMANCY, skill=3, aptitude=9),
        },
    )
    state.leaders[1].is_royal_heir = True
    state.leaders[2].is_royal_heir = True

    results = execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.01] * 6))

    assert results[0].skill_rose is True
    assert results[1].skill_rose is False
    assert state.leaders[1].is_royal_heir is True  # Phase 553: no longer cleared here
    assert state.leaders[2].is_royal_heir is True  # didn't rise -- untouched anyway


def test_execute_practice_one_skill_rise_below_threshold_stays_resurrection_eligible():
    # Phase 553: the real gate is numeric (Total_USkill < 7), not
    # edge-triggered on any Practice rise -- a Heir with a low starting
    # total who trains one ability stays eligible.
    state = _state_with_leader(skills=SkillTable(raw_values=[0] * 31))
    state.leaders[1].skills.set_pair_for_ability(Ability.MELEE, skill=1, aptitude=3)
    state.leaders[1].experience_credit = 96
    state.leaders[1].is_royal_heir = True

    result = execute_practice(state, leader_id=1, ability=Ability.ARCHERY, rng=ScriptedRandom([0.01]))

    assert result.skill_rose is True
    assert is_unfinalized_royal_heir(state.leaders[1]) is True


def test_execute_practice_skill_rise_crossing_threshold_ends_resurrection_eligibility():
    # Total_USkill reaches 7 with this rise -- the numeric check alone
    # (not a flag mutation) now correctly reports ineligible. [3.13]'s
    # own "effetto fin dalla fase successiva" means the rise -- and so
    # the new Total_USkill reading -- isn't live until the next phase's
    # commit_pending_skill_advancements() call, same as the real skill
    # table itself.
    state = _state_with_leader(skills=SkillTable(raw_values=[0] * 31))
    state.leaders[1].skills.set_pair_for_ability(Ability.MELEE, skill=6, aptitude=9)
    state.leaders[1].experience_credit = 96
    state.leaders[1].is_royal_heir = True

    result = execute_practice(state, leader_id=1, ability=Ability.MELEE, rng=ScriptedRandom([0.01]))

    assert result.skill_rose is True
    assert state.leaders[1].is_royal_heir is True  # flag itself untouched
    assert is_unfinalized_royal_heir(state.leaders[1]) is True  # rise not yet committed

    commit_pending_skill_advancements(state)
    assert is_unfinalized_royal_heir(state.leaders[1]) is False  # now no longer eligible


# -- Phase 396: Sage's device-discovery roll extended to group practice ---


def test_execute_practice_group_sage_rolls_device_discovery_independently_per_leader():
    # Skill 2 (leader 1, the group's minimum -- immediate-rise roll,
    # always succeeds regardless of the scripted value since deficit is
    # 0 at aptitude 9) and skill 5 (leader 2, the teacher: his own gate roll, +10 credit). Device
    # chances are pre-attempt-skill-based: leader 1 = 2*5% = 10%, leader
    # 2 = 5*5% = 25%. 0.05 < 10% succeeds for leader 1; 0.30 >= 25% fails
    # for leader 2 -- proving each co-practicer's own roll is genuinely
    # independent, not shared or skipped. The third scripted roll (0.99)
    # fails leader 1's own Analytical-Psychology forced-first-proposal
    # check (Phase 795, ldiscp=0); the fourth (0.01) is leader 1's own
    # world-diffusion keep check (Phase 448) -- a fresh state's
    # discoveries_first_found_by is empty.
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.SAGE, skill=2, aptitude=9),
            2: _skills_with(Ability.SAGE, skill=5, aptitude=9),
        },
    )

    results = execute_practice_group(
        state, [1, 2], Ability.SAGE, rng=ScriptedRandom([0.5, 0.5, 0.05, 0.99, 0.01, 0.30], choice_indices=[0])  # both gates first, then the device rolls
    )

    assert results[0].skill_rose is True  # the immediate-rise (lower-skill) roll
    assert results[0].device_discovered is True
    assert results[0].discovery_granted is not None
    assert results[0].discovery_granted in state.kingdoms[1].discoveries

    assert results[1].skill_rose is False  # the teacher: no immediate rise (he earns credit)
    assert results[1].device_discovered is False
    assert results[1].discovery_granted is None


def test_execute_practice_group_sage_uses_each_leaders_own_pre_attempt_skill():
    # Tied skill (3 each), both already at credit 95 so this call's own
    # +10 tied gain crosses the threshold for both -- a real skill rise
    # (3 -> 4) via the credit accumulator, not an immediate rise. The
    # device roll must still use the *pre*-rise skill (3*5% = 15%), not
    # the post-rise one (4*5% = 20%): 0.17 is above the correct 15%
    # (fails) but below the wrong 20% (would incorrectly succeed).
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.SAGE, skill=3, aptitude=9),
            2: _skills_with(Ability.SAGE, skill=3, aptitude=9),
        },
    )
    state.leaders[1].experience_credit = 95
    state.leaders[2].experience_credit = 95

    results = execute_practice_group(state, [1, 2], Ability.SAGE, rng=ScriptedRandom([0.01, 0.01, 0.17, 0.17]))

    assert results[0].skill_rose is True
    assert results[0].new_skill == 4
    assert results[0].device_discovered is False
    assert results[1].skill_rose is True
    assert results[1].new_skill == 4
    assert results[1].device_discovered is False


def test_execute_practice_group_sage_comatose_co_practicer_gets_no_device_roll():
    # Leader 1 (skill 2, the group's minimum) is comatose -- Phase 310's
    # own gate applies before ever reaching the device roll (matching
    # execute_practice()'s own comatose short-circuit), so only leader
    # 2's own draw is on the scripted list; a stray draw for leader 1
    # would surface as an IndexError.
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.SAGE, skill=2, aptitude=9),
            2: _skills_with(Ability.SAGE, skill=5, aptitude=9),
        },
    )
    state.leaders[1].is_comatose = True

    results = execute_practice_group(state, [1, 2], Ability.SAGE, rng=ScriptedRandom([0.5, 0.5, 0.30]))  # two gates, then leader 2's device roll

    assert results[0].skill_rose is False
    assert results[0].device_discovered is False
    assert state.leaders[1].skills.pair_for_ability(Ability.SAGE) == (2, 9)  # untouched
    assert results[1].device_discovered is False  # 0.30 >= 25%


def test_execute_practice_group_non_sage_ability_never_rolls_device_discovery():
    # Only one scripted value, for the group's own immediate-rise roll --
    # proves no extra draw is consumed for a non-Sage ability (an
    # IndexError would surface otherwise, same proof shape as the solo
    # case's own equivalent test).
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.MELEE, skill=2, aptitude=9),
            2: _skills_with(Ability.MELEE, skill=5, aptitude=9),
        },
    )

    results = execute_practice_group(state, [1, 2], Ability.MELEE, rng=ScriptedRandom([0.5, 0.5]))

    assert all(not r.device_discovered for r in results)


# -- Phase 493/899: Advanced Ability grant (5 magic colleges + Explorer, --
# -- then Tactical/Archery/Melee/Druid/Thief/Spy/Sage) --------------------


def test_maybe_grant_advanced_ability_returns_none_without_a_skill_rise():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = LeaderState(1, kingdom_id=1, name="L1", location=LOCATION)
    state.add_leader(leader)

    granted = _maybe_grant_advanced_ability(state, leader, Ability.WHITE, skill_rose=False, new_skill=5)

    assert granted is None
    assert leader.advanced_abilities == set()


def test_maybe_grant_advanced_ability_returns_none_for_an_unscheduled_ability():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = LeaderState(1, kingdom_id=1, name="L1", location=LOCATION)
    state.add_leader(leader)

    # MARCH is the one category confirmed to have no real content to grant
    # at all (zero-cost, no IRand consumed) -- NAVAL is scheduled too
    # (Phase 787) but granted from a different real trigger entirely
    # (turn/move_execution.py), not through this function.
    granted = _maybe_grant_advanced_ability(state, leader, Ability.MARCH, skill_rose=True, new_skill=5)

    assert granted is None
    assert leader.advanced_abilities == set()


def test_maybe_grant_advanced_ability_returns_none_when_new_skill_is_none():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = LeaderState(1, kingdom_id=1, name="L1", location=LOCATION)
    state.add_leader(leader)

    granted = _maybe_grant_advanced_ability(state, leader, Ability.WHITE, skill_rose=True, new_skill=None)

    assert granted is None


def test_maybe_grant_advanced_ability_grants_the_real_scheduled_ability():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = LeaderState(1, kingdom_id=1, name="L1", location=LOCATION)
    state.add_leader(leader)

    expected = build_magic_ability_level_schedule(state.game_number)[Ability.WHITE].get(5)

    granted = _maybe_grant_advanced_ability(state, leader, Ability.WHITE, skill_rose=True, new_skill=5)

    assert granted is expected
    if expected is not None:
        assert expected in leader.advanced_abilities


def test_maybe_grant_advanced_ability_grants_the_real_scheduled_explorer_ability():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = LeaderState(1, kingdom_id=1, name="L1", location=LOCATION)
    state.add_leader(leader)

    expected = build_explorer_ability_level_schedule(state.game_number).get(5)

    granted = _maybe_grant_advanced_ability(state, leader, Ability.EXPLORER, skill_rose=True, new_skill=5)

    assert granted is expected
    assert expected is not None
    assert expected in leader.advanced_abilities


def test_maybe_grant_advanced_ability_returns_none_for_naval_granted_elsewhere():
    # Scheduled since Phase 787, but granted from turn/move_execution.py's
    # own real trigger, not from an ordinary Practice skill rise.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = LeaderState(1, kingdom_id=1, name="L1", location=LOCATION)
    state.add_leader(leader)

    granted = _maybe_grant_advanced_ability(state, leader, Ability.NAVAL, skill_rose=True, new_skill=5)

    assert granted is None
    assert leader.advanced_abilities == set()


@pytest.mark.parametrize(
    ("ability", "builder"),
    [
        (Ability.TACTICAL, build_tactical_ability_level_schedule),
        (Ability.ARCHERY, build_archery_ability_level_schedule),
        (Ability.MELEE, build_melee_ability_level_schedule),
        (Ability.DRUID, build_druid_ability_level_schedule),
        (Ability.THIEF, build_thief_ability_level_schedule),
        (Ability.SPY, build_spy_ability_level_schedule),
        (Ability.SAGE, build_sage_ability_level_schedule),
    ],
)
def test_maybe_grant_advanced_ability_grants_the_real_phase_899_scheduled_ability(ability, builder):
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = LeaderState(1, kingdom_id=1, name="L1", location=LOCATION)
    state.add_leader(leader)

    expected = builder(state.game_number).get(5)

    granted = _maybe_grant_advanced_ability(state, leader, ability, skill_rose=True, new_skill=5)

    assert granted is expected
    assert expected is not None
    assert expected in leader.advanced_abilities


# -- Phase 510: Society Maps ------------------------------------------


def _state_with_leader_and_provinces(*, has_society_maps: bool, kingdom_id: int | None = 1) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader = LeaderState(1, kingdom_id=kingdom_id, name="L1", location=LOCATION)
    if has_society_maps:
        leader.advanced_abilities.add(AdvancedAbility.EXPLORERS_SOCIETY_MAPS)
    state.add_leader(leader)
    for i in range(5):
        state.add_province(ProvinceState(HexCoord(i, 0), Terrain.PLAINS, Race.HUMAN))
    return state


def test_maybe_receive_society_maps_returns_nothing_for_a_non_explorer_ability():
    state = _state_with_leader_and_provinces(has_society_maps=True)
    revealed = _maybe_receive_society_maps(state, state.leaders[1], Ability.WHITE, random.Random(0))
    assert revealed == ()


def test_maybe_receive_society_maps_returns_nothing_without_the_advanced_ability():
    state = _state_with_leader_and_provinces(has_society_maps=False)
    revealed = _maybe_receive_society_maps(state, state.leaders[1], Ability.EXPLORER, random.Random(0))
    assert revealed == ()


def test_maybe_receive_society_maps_returns_nothing_for_a_kingdom_less_hero():
    state = _state_with_leader_and_provinces(has_society_maps=True, kingdom_id=None)
    revealed = _maybe_receive_society_maps(state, state.leaders[1], Ability.EXPLORER, random.Random(0))
    assert revealed == ()


def test_maybe_receive_society_maps_reveals_one_to_three_provinces():
    state = _state_with_leader_and_provinces(has_society_maps=True)
    revealed = _maybe_receive_society_maps(state, state.leaders[1], Ability.EXPLORER, random.Random(0))
    assert 1 <= len(revealed) <= 3
    for coord in revealed:
        assert state.provinces[coord].explored_percent_by_kingdom[1] > 0


def test_execute_practice_reveals_society_maps_provinces_when_the_skill_rises():
    # skill=4, aptitude=9 -> deficit 0, gate guaranteed; credit=95 means
    # the +5 solo gain crosses the 100 threshold, an immediate rise --
    # same guaranteed-rise setup test_execute_practice_grants_advanced_
    # ability_on_a_magic_college_skill_rise uses. Real (unscripted)
    # seeded RNG since _maybe_receive_society_maps's own shuffle()/
    # randint() draws extra randomness beyond the gate roll itself.
    state = _state_with_leader_and_provinces(has_society_maps=True)
    state.leaders[1].skills = _skills_with(Ability.EXPLORER, skill=4, aptitude=9)
    state.leaders[1].experience_credit = 95

    result = execute_practice(state, leader_id=1, ability=Ability.EXPLORER, rng=random.Random(0))

    assert result.skill_rose is True
    assert 1 <= len(result.society_maps_revealed) <= 3


def test_execute_practice_reveals_society_maps_provinces_when_the_skill_does_not_rise():
    # skill=0, aptitude=0, credit=0 -> even a successful gate roll only
    # earns +5 solo credit, nowhere near the 100 threshold -- skill_rose
    # is deterministically False in a single call from a fresh baseline,
    # regardless of the gate roll's own outcome. Society Maps still
    # fires, proving it's independent of skill_rose either way.
    state = _state_with_leader_and_provinces(has_society_maps=True)
    state.leaders[1].skills = None

    result = execute_practice(state, leader_id=1, ability=Ability.EXPLORER, rng=random.Random(0))

    assert result.skill_rose is False
    assert 1 <= len(result.society_maps_revealed) <= 3


def test_execute_practice_group_reveals_society_maps_for_each_qualifying_participant():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    leader1 = LeaderState(1, kingdom_id=1, name="L1", location=LOCATION)
    leader1.advanced_abilities.add(AdvancedAbility.EXPLORERS_SOCIETY_MAPS)
    leader2 = LeaderState(2, kingdom_id=1, name="L2", location=LOCATION)
    state.add_leader(leader1)
    state.add_leader(leader2)
    for i in range(6):
        state.add_province(ProvinceState(HexCoord(i, 0), Terrain.PLAINS, Race.HUMAN))

    results = execute_practice_group(state, [1, 2], Ability.EXPLORER, rng=random.Random(0))

    assert 1 <= len(results[0].society_maps_revealed) <= 3
    assert results[1].society_maps_revealed == ()


# -- Phase 690: Make Gems Talent ---------------------------------------


def _state_with_leader_and_kingdom(*, has_make_gems: bool, kingdom_id: int | None = 1) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION, treasury=100))
    leader = LeaderState(1, kingdom_id=kingdom_id, name="L1", location=LOCATION)
    if has_make_gems:
        leader.advanced_abilities.add(AdvancedAbility.MAKE_GEMS_TALENT)
    state.add_leader(leader)
    return state


def test_maybe_make_gems_returns_nothing_for_a_non_elemental_ability():
    state = _state_with_leader_and_kingdom(has_make_gems=True)
    amount = _maybe_make_gems(state, state.leaders[1], Ability.WHITE, random.Random(0))
    assert amount == 0
    assert state.kingdoms[1].treasury == 100


def test_maybe_make_gems_returns_nothing_without_the_advanced_ability():
    state = _state_with_leader_and_kingdom(has_make_gems=False)
    amount = _maybe_make_gems(state, state.leaders[1], Ability.ELEMENTAL, random.Random(0))
    assert amount == 0
    assert state.kingdoms[1].treasury == 100


def test_maybe_make_gems_returns_nothing_for_a_kingdom_less_hero():
    state = _state_with_leader_and_kingdom(has_make_gems=True, kingdom_id=None)
    amount = _maybe_make_gems(state, state.leaders[1], Ability.ELEMENTAL, random.Random(0))
    assert amount == 0


def test_maybe_make_gems_grants_one_to_three_gold_and_credits_the_treasury():
    state = _state_with_leader_and_kingdom(has_make_gems=True)
    amount = _maybe_make_gems(state, state.leaders[1], Ability.ELEMENTAL, random.Random(0))
    assert 1 <= amount <= 3
    assert state.kingdoms[1].treasury == 100 + amount


def test_execute_practice_gains_gems_when_the_skill_rises():
    # skill=4, aptitude=9 -> deficit 0, gate guaranteed; credit=95 means
    # the +5 solo gain crosses the 100 threshold, an immediate rise.
    state = _state_with_leader_and_kingdom(has_make_gems=True)
    state.leaders[1].skills = _skills_with(Ability.ELEMENTAL, skill=4, aptitude=9)
    state.leaders[1].experience_credit = 95

    result = execute_practice(state, leader_id=1, ability=Ability.ELEMENTAL, rng=random.Random(0))

    assert result.skill_rose is True
    assert 1 <= result.gems_gold_gained <= 3


def test_execute_practice_gains_gems_when_the_skill_does_not_rise():
    # skill=0, aptitude=0, credit=0 -> nowhere near the rise threshold in
    # a single call -- gems still fire, proving independence from
    # skill_rose either way.
    state = _state_with_leader_and_kingdom(has_make_gems=True)
    state.leaders[1].skills = None

    result = execute_practice(state, leader_id=1, ability=Ability.ELEMENTAL, rng=random.Random(0))

    assert result.skill_rose is False
    assert 1 <= result.gems_gold_gained <= 3


def test_execute_practice_group_gains_gems_for_each_qualifying_participant():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION, treasury=100))
    leader1 = LeaderState(1, kingdom_id=1, name="L1", location=LOCATION)
    leader1.advanced_abilities.add(AdvancedAbility.MAKE_GEMS_TALENT)
    leader2 = LeaderState(2, kingdom_id=1, name="L2", location=LOCATION)
    state.add_leader(leader1)
    state.add_leader(leader2)

    results = execute_practice_group(state, [1, 2], Ability.ELEMENTAL, rng=random.Random(0))

    assert 1 <= results[0].gems_gold_gained <= 3
    assert results[1].gems_gold_gained == 0


def test_execute_practice_grants_advanced_ability_on_a_magic_college_skill_rise():
    # skill=4, aptitude=9 -> target 5, deficit 0, gate guaranteed. credit
    # starts at 95 so the +5 solo gain crosses the 100 threshold and
    # rises White Magic straight from 4 to 5 this same call.
    state = _state_with_leader(skills=_skills_with(Ability.WHITE, skill=4, aptitude=9))
    state.leaders[1].experience_credit = 95

    expected = build_magic_ability_level_schedule(state.game_number)[Ability.WHITE].get(5)

    result = execute_practice(state, leader_id=1, ability=Ability.WHITE, rng=ScriptedRandom([0.01]))

    assert result.skill_rose is True
    assert result.new_skill == 5
    assert result.advanced_ability_granted is expected
    if expected is not None:
        assert expected in state.leaders[1].advanced_abilities


def test_execute_practice_grants_nothing_for_a_non_magic_college_skill_rise():
    # Same guaranteed-rise shape as the test above, but Ability.MARCH is
    # confirmed to have no real content to grant at all (zero-cost, no
    # IRand consumed) -- see _maybe_grant_advanced_ability()'s own
    # docstring for why this and Ability.NAVAL are the only two
    # categories that never grant anything through this path.
    state = _state_with_leader(skills=_skills_with(Ability.MARCH, skill=4, aptitude=9))
    state.leaders[1].experience_credit = 95

    result = execute_practice(state, leader_id=1, ability=Ability.MARCH, rng=ScriptedRandom([0.01]))

    assert result.skill_rose is True
    assert result.new_skill == 5
    assert result.advanced_ability_granted is None
    assert state.leaders[1].advanced_abilities == set()


def test_execute_practice_grants_nothing_for_an_aptitude_only_rise():
    # current_skill=5 (already a valid schedule level, proving the guard
    # is skill_rose itself, not "new_skill isn't a valid level"), aptitude
    # =0 -> deficit 6, gate fails (0.99); APT_RISE_CHANCE[5]==0.80 succeeds
    # (0.5). new_skill stays 5 -- an aptitude-only rise never touches spabord.
    state = _state_with_leader(skills=_skills_with(Ability.WHITE, skill=5, aptitude=0))

    result = execute_practice(state, leader_id=1, ability=Ability.WHITE, rng=ScriptedRandom([0.99, 0.5]))

    assert result.skill_rose is False
    assert result.aptitude_rose is True
    assert result.new_skill == 5
    assert result.advanced_ability_granted is None
    assert state.leaders[1].advanced_abilities == set()


def test_execute_practice_group_grants_advanced_ability_on_an_immediate_rise():
    # Leader 1 (skill 4, the group's minimum, tied-loser role) gets an
    # immediate rise to 5 because leader 2 has strictly higher skill --
    # the immediate-rise branch also has to reach the new grant helper,
    # not just the credit-accumulation branch covered by the solo test above.
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.WHITE, skill=4, aptitude=9),
            2: _skills_with(Ability.WHITE, skill=6, aptitude=9),
        },
    )

    expected = build_magic_ability_level_schedule(state.game_number)[Ability.WHITE].get(5)

    results = execute_practice_group(state, [1, 2], Ability.WHITE, rng=ScriptedRandom([0.01] * 6))

    assert results[0].skill_rose is True
    assert results[0].new_skill == 5
    assert results[0].advanced_ability_granted is expected
    if expected is not None:
        assert expected in state.leaders[1].advanced_abilities
    assert results[1].skill_rose is False
    assert results[1].advanced_ability_granted is None


def test_execute_practice_group_comatose_leader_never_reaches_the_grant_helper():
    # Leader 1 is both the group's minimum skill (so resolve_practice_
    # group() still computes -- and consumes one gate roll for -- its own
    # would-be immediate rise) and comatose: execute_practice_group()'s
    # own Phase 310 short-circuit discards that computed outcome before
    # ever writing it back or reaching _maybe_grant_advanced_ability, so
    # leader 1 ends up with no Advanced Ability despite the group-level
    # computation having produced a skill-rise outcome for it.
    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.WHITE, skill=4, aptitude=9),
            2: _skills_with(Ability.WHITE, skill=6, aptitude=9),
        },
    )
    state.leaders[1].is_comatose = True

    results = execute_practice_group(state, [1, 2], Ability.WHITE, rng=ScriptedRandom([0.01] * 6))

    assert results[0].advanced_ability_granted is None
    assert state.leaders[1].advanced_abilities == set()


# -- Phase 692: Thief Banditry/Piracy -----------------------------------

BANDITRY_LOCATION = HexCoord(4, 4)


def _state_for_banditry(
    *,
    abilities: set[AdvancedAbility] = frozenset(),
    terrain: Terrain = Terrain.PLAINS,
    owner_kingdom_id: int | None = 2,
    tax: int | None = 100,
    victim_treasury: int = 100,
    thief_kingdom_id: int | None = 1,
) -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Thiefia", Race.HUMAN, Alignment.NEUTRAL, HexCoord(0, 0), treasury=0))
    state.add_kingdom(KingdomState(2, "Victimia", Race.HUMAN, Alignment.NEUTRAL, HexCoord(1, 1), treasury=victim_treasury))
    state.add_province(ProvinceState(BANDITRY_LOCATION, terrain, Race.HUMAN, owner_kingdom_id=owner_kingdom_id, tax=tax))
    leader = LeaderState(1, kingdom_id=thief_kingdom_id, name="Thief", location=BANDITRY_LOCATION)
    leader.advanced_abilities |= set(abilities)
    state.add_leader(leader)
    return state


def test_maybe_raid_as_bandit_returns_nothing_for_a_non_thief_ability():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_BANDITRY})
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.MELEE, random.Random(0))
    assert amount == 0


def test_maybe_raid_as_bandit_returns_nothing_without_either_advanced_ability():
    state = _state_for_banditry(abilities=set())
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))
    assert amount == 0
    assert state.kingdoms[2].treasury == 100


def test_maybe_raid_as_bandit_returns_nothing_in_the_thiefs_own_kingdoms_province():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_BANDITRY}, owner_kingdom_id=1)
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))
    assert amount == 0


def test_maybe_raid_as_bandit_returns_nothing_in_a_neutral_unowned_province():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_BANDITRY}, owner_kingdom_id=None)
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))
    assert amount == 0


def test_maybe_raid_as_bandit_loots_fifteen_percent_of_tax_base_on_land():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_BANDITRY}, terrain=Terrain.PLAINS, tax=100)
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))
    assert amount == 15
    # The share comes out of the province's tax income, not the owner's treasury.
    assert state.kingdoms[2].treasury == 100
    assert state.provinces[BANDITRY_LOCATION].tax_raided_this_turn == 15
    assert state.kingdoms[1].treasury == 15


def test_maybe_raid_as_piracy_loots_fifty_percent_of_tax_value_at_sea():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_PIRACY}, terrain=Terrain.SEA, tax=100)
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))
    assert amount == 50
    assert state.kingdoms[2].treasury == 100
    assert state.provinces[BANDITRY_LOCATION].tax_raided_this_turn == 50


def test_banditry_only_leader_loots_nothing_at_sea():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_BANDITRY}, terrain=Terrain.SEA, tax=100)
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))
    assert amount == 0


def test_piracy_only_leader_loots_nothing_on_land():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_PIRACY}, terrain=Terrain.PLAINS, tax=100)
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))
    assert amount == 0


def test_piracy_loots_the_one_gold_floor_in_a_zero_tax_sea_province():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_PIRACY}, terrain=Terrain.SEA, tax=0)
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))
    assert amount == 1


def test_banditry_loots_nothing_in_a_zero_tax_land_province():
    # No floor for Banditry -- only Piracy's own text mentions one.
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_BANDITRY}, terrain=Terrain.PLAINS, tax=0)
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))
    assert amount == 0


def test_the_loot_does_not_depend_on_what_the_owners_treasury_holds():
    # [Banditry]: "the Thief will rake in about 15% of the province's tax base" -- an empty treasury
    # does not make him rake in nothing (the owner's taxation is what suffers).
    state = _state_for_banditry(
        abilities={AdvancedAbility.THIEF_BANDITRY}, terrain=Terrain.PLAINS, tax=100, victim_treasury=0
    )
    amount = _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))
    assert amount == 15
    assert state.kingdoms[2].treasury == 0


def test_over_the_turns_phases_a_pirate_never_snares_more_than_the_province_yields():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_PIRACY}, terrain=Terrain.SEA, tax=100)

    gains = [_maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0)) for _ in range(5)]

    assert gains == [50, 50, 0, 0, 0]  # 50% per phase, but only the province's 100 gold exist
    assert state.provinces[BANDITRY_LOCATION].tax_raided_this_turn == 100
    assert state.kingdoms[1].treasury == 100


def test_what_a_pirate_raided_is_no_longer_collected_by_the_provinces_owner():
    from ak_engine.turn.tax_base import province_tax_yield

    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_PIRACY}, terrain=Terrain.SEA, tax=100)
    province = state.provinces[BANDITRY_LOCATION]
    assert province_tax_yield(province) == 100

    _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, random.Random(0))

    assert province_tax_yield(province) == 50  # the owner's taxation is reduced accordingly
    assert province_tax_yield(province, include_raids=False) == 100


def test_maybe_raid_as_bandit_leaves_the_spy_experience_to_the_spy_report():
    # The raid only moves the gold; the Spy experience comes with the Spy report the dispatcher gives the thief
    # ("counts as a normal Spy action in all respects").
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_BANDITRY}, terrain=Terrain.PLAINS, tax=100)
    _maybe_raid_as_bandit(state, state.leaders[1], Ability.THIEF, ScriptedRandom([0.5, 0.5]))
    assert state.leaders[1].experience_credit == 0


def test_execute_practice_marks_a_raid_even_when_nothing_is_looted():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_BANDITRY}, terrain=Terrain.PLAINS, tax=0)

    result = execute_practice(state, leader_id=1, ability=Ability.THIEF, rng=random.Random(0))

    assert result.gold_looted_as_bandit == 0
    assert result.acted_as_bandit is True


def test_execute_practice_is_no_raid_without_the_advanced_ability():
    state = _state_for_banditry(abilities=set(), terrain=Terrain.PLAINS, tax=100)

    result = execute_practice(state, leader_id=1, ability=Ability.THIEF, rng=random.Random(0))

    assert result.acted_as_bandit is False


def test_execute_practice_threads_gold_looted_as_bandit_through_the_result():
    state = _state_for_banditry(abilities={AdvancedAbility.THIEF_BANDITRY}, terrain=Terrain.PLAINS, tax=100)

    result = execute_practice(state, leader_id=1, ability=Ability.THIEF, rng=random.Random(0))

    assert result.gold_looted_as_bandit == 15
    assert state.kingdoms[1].treasury == 15
    assert state.kingdoms[2].treasury == 100  # the owner loses taxes at the turn's end, not treasury


def test_execute_practice_group_never_raids_as_bandit():
    # "no other character is practicing with him" -- the group path is
    # exactly the case where another character IS practicing with him,
    # so the solo-only gate must never fire there.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Thiefia", Race.HUMAN, Alignment.NEUTRAL, HexCoord(0, 0), treasury=0))
    state.add_kingdom(KingdomState(2, "Victimia", Race.HUMAN, Alignment.NEUTRAL, HexCoord(1, 1), treasury=100))
    state.add_province(ProvinceState(BANDITRY_LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, tax=100))
    leader1 = LeaderState(1, kingdom_id=1, name="Thief1", location=BANDITRY_LOCATION)
    leader1.advanced_abilities.add(AdvancedAbility.THIEF_BANDITRY)
    leader2 = LeaderState(2, kingdom_id=1, name="Thief2", location=BANDITRY_LOCATION)
    state.add_leader(leader1)
    state.add_leader(leader2)

    results = execute_practice_group(state, [1, 2], Ability.THIEF, rng=random.Random(0))

    assert results[0].gold_looted_as_bandit == 0
    assert results[1].gold_looted_as_bandit == 0
    assert state.kingdoms[2].treasury == 100


# -- The Sage Discoveries and a held Sage item add a level to the 5%-per-level roll --


def _discovering_rng(first_roll: float) -> ScriptedRandom:
    # The device roll, then the discovery pick (forced-first check, diffusion keep).
    return ScriptedRandom([first_roll, 0.99, 0.01], choice_indices=[0])


def _sage_in_kingdom(skill: int, *, discoveries=()) -> tuple[GameState, LeaderState]:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, LOCATION))
    state.kingdoms[1].discoveries.update(discoveries)
    leader = LeaderState(1, 1, "Sage", LOCATION, skills=_skills_with(Ability.SAGE, skill=skill, aptitude=9))
    state.add_leader(leader)
    return state, leader


def test_a_sage_discovery_adds_a_level_to_the_device_discovery_chance():
    # Skill 1 alone is 5%; with Scientific Method it is 2 levels, 10%.
    plain_state, plain = _sage_in_kingdom(1)
    boosted_state, boosted = _sage_in_kingdom(1, discoveries=[Discovery.SCIENTIFIC_METHOD])

    assert _roll_sage_device_discovery(plain_state, plain, 1, ScriptedRandom([0.07]))[0] is False
    assert _roll_sage_device_discovery(boosted_state, boosted, 1, _discovering_rng(0.07))[0] is True


def test_both_sage_discoveries_add_two_levels():
    state, leader = _sage_in_kingdom(
        1, discoveries=[Discovery.SCIENTIFIC_METHOD, Discovery.HIEROGLYPHIC_TRANSLATION]
    )

    assert _roll_sage_device_discovery(state, leader, 1, _discovering_rng(0.14))[0] is True
    assert _roll_sage_device_discovery(state, leader, 1, ScriptedRandom([0.16]))[0] is False


def test_a_discovery_for_another_ability_does_not_change_the_sage_chance():
    state, leader = _sage_in_kingdom(1, discoveries=[Discovery.COMPASS])

    assert _roll_sage_device_discovery(state, leader, 1, ScriptedRandom([0.07]))[0] is False


# -- the teacher earns experience too (compiled original, AKGEN report 2 section 2.2/6) -------------------------------


def test_resolve_practice_group_teacher_at_the_top_earns_credit_and_every_lower_student_rises():
    rng = ScriptedRandom([0.01] * 3)
    outcomes = resolve_practice_group([(1, 9, 0), (3, 9, 0), (5, 9, 40)], rng=rng)

    assert outcomes[0].skill_rose and outcomes[0].new_credit is None  # taught at once
    assert outcomes[1].skill_rose and outcomes[1].new_credit is None  # a middle student rises too, not only the lowest
    assert outcomes[2].skill_rose is False and outcomes[2].new_credit == 45  # the teacher: +5 credit (user ruling), not the original 10


def test_resolve_practice_pair_the_higher_skill_partner_earns_credit_after_passing_his_own_gate():
    first, second = resolve_practice_pair(
        skill_a=5, aptitude_a=9, credit_a=95, skill_b=2, aptitude_b=9, credit_b=0, rng=ScriptedRandom([0.01, 0.01])
    )

    assert first.skill_rose is True and first.new_skill == 6 and first.new_credit == 0  # 95 + 5 reaches 100
    assert second.skill_rose is True and second.new_credit is None


def test_the_teachers_own_gate_can_fail_and_then_he_earns_nothing():
    first, _second = resolve_practice_pair(
        skill_a=5, aptitude_a=1, credit_a=0, skill_b=2, aptitude_b=9, credit_b=0, rng=ScriptedRandom([0.99, 0.99, 0.01])
    )

    assert first.skill_rose is False and first.new_credit is None


def test_execute_practice_group_writes_the_teachers_credit_and_the_ledger_tells_it():
    from ak_engine.turn.experience_ledger import XP_LEDGER, XP_PHASE

    state = _state_with_leaders(
        1,
        2,
        skills_by_id={
            1: _skills_with(Ability.NECROMANCY, skill=1, aptitude=9),
            2: _skills_with(Ability.NECROMANCY, skill=3, aptitude=9),
        },
    )
    ledger: list = []
    token, phase_token = XP_LEDGER.set(ledger), XP_PHASE.set("P2")
    try:
        execute_practice_group(state, [1, 2], Ability.NECROMANCY, rng=ScriptedRandom([0.01] * 6))
    finally:
        XP_LEDGER.reset(token)
        XP_PHASE.reset(phase_token)

    assert state.leaders[2].experience_credit == PRACTICE_CREDIT_TEACHER_GAIN and state.leaders[1].experience_credit == 0
    by_leader = {event[0]: event for event in ledger}
    assert by_leader[1][1] == "P2" and "skill rose to 2 (taught)" in by_leader[1][6]
    assert by_leader[2][4] == PRACTICE_CREDIT_TEACHER_GAIN and by_leader[2][5] == PRACTICE_CREDIT_TEACHER_GAIN


def test_a_teacher_earns_the_reduced_credit_but_equal_skill_peers_keep_the_full_one():
    # User ruling: the top practicer with a student below him earns 5; with nobody below (all equal) everybody earns 10.
    teacher, student = resolve_practice_group([(4, 9, 0), (1, 9, 0)], rng=ScriptedRandom([0.01] * 2))
    assert teacher.new_credit == PRACTICE_CREDIT_TEACHER_GAIN and student.new_credit is None

    first, second = resolve_practice_group([(3, 9, 0), (3, 9, 0)], rng=ScriptedRandom([0.01] * 2))
    assert first.new_credit == PRACTICE_CREDIT_TIED_GAIN and second.new_credit == PRACTICE_CREDIT_TIED_GAIN


def test_two_equal_top_practicers_with_a_student_below_both_earn_the_teacher_credit():
    top_a, top_b, student = resolve_practice_group([(4, 9, 0), (4, 9, 0), (1, 9, 0)], rng=ScriptedRandom([0.01] * 3))
    assert top_a.new_credit == top_b.new_credit == PRACTICE_CREDIT_TEACHER_GAIN
    assert student.skill_rose


@pytest.mark.parametrize("own,boosted,expected", [(Quality.CRACK, Quality.ELITE, Quality.ELITE), (Quality.GREEN, Quality.AVERAGE, Quality.AVERAGE)])
def test_practice_trains_the_units_own_rank_not_the_one_oratory_lends(own, boosted, expected):
    # A unit under Oratory rolls with the chance of its own rank and keeps the rank it earns when Oratory ends.
    from ak_engine.turn.turn_processor import _revert_oratory_boosts

    state = GameState()
    state.add_kingdom(KingdomState(1, "Humania", Race.HUMAN, Alignment.NEUTRAL, home_province=HexCoord(9, 9)))
    state.add_leader(LeaderState(1, kingdom_id=1, name="Captain", location=HexCoord(1, 1)))
    army = ArmyState(101, 1, ArmyType.LEGION, boosted, location=HexCoord(1, 1), commanded_by=1)
    army.oratory_boost_levels = 1
    state.add_army(army)
    state.add_army(ArmyState(102, 1, ArmyType.LEGION, Quality.ELITE, location=HexCoord(1, 1), commanded_by=1))
    roll = TACTICAL_TRAINING_CHANCE[own] * 0.99  # succeeds with the unit's own chance only

    trained = execute_practice_tactical(state, 1, rng=ScriptedRandom([roll]))
    _revert_oratory_boosts(state)

    assert 101 in trained
    assert army.quality is (Quality.ELITE if own is Quality.CRACK else expected)
