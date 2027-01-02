from __future__ import annotations

import random
from unittest.mock import ANY, patch

import pytest

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import ABILITY_NAME, Ability, ActionCode, Maneuver, Spell
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.game_type import GameType
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import describe_turn_results
from ak_engine.turn.challenge_execution import ChallengeCombatOutcome
from ak_engine.turn.challenge_pursue_decode import PursueRequest
from ak_engine.turn.combat import Quality
from ak_engine.turn.encounter import (
    FireArrowShot,
    CHARACTER_HIT_POINTS,
    EncounterCombatResult,
    MeleeRoundOutcome,
    MeleeSwing,
    ReactiveMeleeSwingResult,
)
from ak_engine.turn.movement import NORMAL_MAP_BOUNDS, MapBounds, hex_distance
from ak_engine.turn.pursue_execution import (
    PursueExecutionResult,
    _leader_combatant,
    advance_pursuit,
    execute_pursue,
    step_toward_target,
)
from ak_engine.turn.search_decode import SearchTactic
from ak_engine.turn.turn_processor import PhaseDispatchResult

from _helpers import ScriptedRandom

FIELD = HexCoord(1, 1)
DEFENDER_HOME = HexCoord(2, 1)  # a neighbor of FIELD on the odd-r grid
FAR_AWAY = HexCoord(20, 10)
WIDTH = NORMAL_MAP_BOUNDS[0]  # the world wraps east-west: the short way to FAR_AWAY crosses the seam


def _skills_with(ability: Ability, skill: int, aptitude: int) -> SkillTable:
    raw = [0] * 30
    raw[ability.value * 2] = skill
    raw[ability.value * 2 + 1] = aptitude
    return SkillTable(raw)


def _peaceful_request(target_id: int) -> PursueRequest:
    return PursueRequest(target_character_id=target_id, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.TALK)])


def _melee_request(target_id: int) -> PursueRequest:
    return PursueRequest(target_character_id=target_id, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.MELEE)])


def _one_level_of_archery() -> SkillTable:
    """A character with no skill in Archery cannot carry out a Fire Arrow order at all."""

    raw = [0] * 30
    raw[Ability.ARCHERY.value * 2] = 1
    return SkillTable(raw)


def _base_state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Chasia", Race.HUMAN, Alignment.GOOD, FIELD))
    state.add_kingdom(KingdomState(2, "Fleeland", Race.HUMAN, Alignment.GOOD, FIELD))
    return state


def test_leader_combatant_reads_real_temper():
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD, temper=Temper.COWARDLY)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.temper is Temper.COWARDLY


def test_leader_combatant_gives_the_imperial_defender_a_damage_reduction_of_one():
    # Phase 489: CARICHE E ABLITA.txt's own Office.DEFENDER perk ("reduce
    # any strike against you in personal combat ... by one damage point").
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD)
    leader.merit_tally.monster_hp_defeated = 1  # meets OFFICE_MIN_POINTS[Office.DEFENDER]
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.damage_reduction == 1


def test_leader_combatant_reads_the_melee_hit_points_advanced_ability():
    # Phase 516: AdvancedAbility.MELEE_HIT_POINTS.
    state = _base_state()
    leader = LeaderState(
        1, kingdom_id=1, name="Chaser", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_HIT_POINTS}
    )
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.has_melee_hit_points_ability is True


def test_leader_combatant_reads_melee_mastery():
    # Phase 517: AdvancedAbility.MELEE_MASTERY/MELEE_TRUE_MASTERY.
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_MASTERY})
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.offensive_hit_multiplier == pytest.approx(1.10)
    assert combatant.melee_damage_dealt_bonus == 1


def test_leader_combatant_reads_melee_true_mastery():
    state = _base_state()
    leader = LeaderState(
        1, kingdom_id=1, name="Chaser", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_TRUE_MASTERY}
    )
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.offensive_hit_multiplier == 1.0
    assert combatant.melee_damage_dealt_bonus == 2


def test_leader_combatant_reads_duellists_medal_and_kingdom_race_humanoid():
    # Phase 518: AdvancedAbility.MELEE_DUELLISTS_MEDAL + is_humanoid.
    state = _base_state()
    leader = LeaderState(
        1, kingdom_id=1, name="Chaser", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_DUELLISTS_MEDAL}
    )
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.has_duellists_medal_ability is True
    assert combatant.is_humanoid is True


def test_leader_combatant_reads_control_temper_ability():
    # Phase 519: AdvancedAbility.MELEE_CONTROL_TEMPER.
    state = _base_state()
    leader = LeaderState(
        1, kingdom_id=1, name="Chaser", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_CONTROL_TEMPER}
    )
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.has_control_temper_ability is True


def test_leader_combatant_reads_archery_free_attack_bonus():
    # Phase 520: AdvancedAbility.ARCHERY_FREE_ATTACK/_MASTERY/_TRUE_MASTERY.
    state = _base_state()
    leader = LeaderState(
        1, kingdom_id=1, name="Chaser", location=FIELD, advanced_abilities={AdvancedAbility.ARCHERY_FREE_ATTACK}
    )
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.archery_free_attack_bonus == 1


def test_leader_combatant_reads_equipped_weapon_hit_and_damage_bonus():
    # Phase 684: this project's own Phase 535 weapon-bonus wiring never
    # reached this builder until now.
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.WEAPON_3, owner_leader_id=1)  # Flaming Scimitar: +20%/+3

    combatant = _leader_combatant(leader, state)

    assert combatant.offensive_hit_multiplier == pytest.approx(1.20)
    assert combatant.melee_damage_dealt_bonus == 3
    assert combatant.equipped_weapon is Treasure.WEAPON_3


def test_leader_combatant_composes_weapon_bonus_with_melee_mastery():
    state = _base_state()
    leader = LeaderState(
        1, kingdom_id=1, name="Chaser", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_MASTERY}
    )
    state.add_leader(leader)
    state.add_item(Treasure.WEAPON_3, owner_leader_id=1)

    combatant = _leader_combatant(leader, state)

    assert combatant.offensive_hit_multiplier == pytest.approx(1.10 + 0.20)
    assert combatant.melee_damage_dealt_bonus == 1 + 3


def test_leader_combatant_reads_bow_of_the_elven_kings_archery_bonus():
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.LEADERSHIP_ELVEN, owner_leader_id=1)

    combatant = _leader_combatant(leader, state)

    assert combatant.archery_hit_bonus == pytest.approx(0.25)
    assert combatant.missile_damage_dealt_bonus == 2


def test_leader_combatant_reads_holy_sword_auto_protection():
    # Phase 536: AKGEN_reverse_engineering_report (4).md SS7.3.
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.WEAPON_1, owner_leader_id=1)

    combatant = _leader_combatant(leader, state)

    assert combatant.defensive_hit_multiplier == pytest.approx(0.6)
    assert combatant.is_invisible is False
    assert combatant.equipped_weapon is Treasure.WEAPON_1


def test_leader_combatant_reads_invisible_sword_auto_invisibility():
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.WEAPON_5, owner_leader_id=1)

    combatant = _leader_combatant(leader, state)

    assert combatant.is_invisible is True
    assert combatant.defensive_hit_multiplier == pytest.approx(0.5)


def test_leader_combatant_equipped_weapon_field_is_none_with_no_weapon():
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.equipped_weapon is None
    assert combatant.offensive_hit_multiplier == 1.0
    assert combatant.melee_damage_dealt_bonus == 0


def test_leader_combatant_reads_undead_alignment_as_undead_or_anti_holy():
    # Phase 682/684: SS7.1's Holy Sword vs-Undead bonus needs the
    # combatant's own nature, set independently of any weapon.
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD, alignment=Alignment.UNDEAD)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.is_undead_or_anti_holy is True


def test_leader_combatant_reads_non_undead_alignment_as_not_undead_or_anti_holy():
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD, alignment=Alignment.GOOD)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.is_undead_or_anti_holy is False


def test_leader_combatant_reads_arcane_valor_scepter_hit_points_bonus():
    # Regression: Phase 538's Arcane's Valor hit-points bonus (+5 for
    # personally holding the Scepter of Life, GameType.ARCANES only) was
    # never wired here, unlike challenge_execution.py's own identical
    # _leader_combatant().
    state = _base_state()
    state.game_type = GameType.ARCANES
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)

    combatant = _leader_combatant(leader, state)

    assert combatant.hit_points == CHARACTER_HIT_POINTS + 5


def test_leader_combatant_arcane_valor_bonus_is_zero_outside_arcanes():
    state = _base_state()
    leader = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)

    combatant = _leader_combatant(leader, state)

    assert combatant.hit_points == CHARACTER_HIT_POINTS


# -- not found / army-leading mismatch -----------------------------------


def test_execute_pursue_reports_not_found_when_pursuer_missing():
    state = _base_state()
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))

    result = execute_pursue(state, 1, _peaceful_request(2))

    assert result.caught_up is False
    assert result.reason == "pursuer or target not found"


def test_execute_pursue_reports_not_found_when_target_missing():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))

    result = execute_pursue(state, 1, _peaceful_request(2))

    assert result.caught_up is False
    assert result.reason == "pursuer or target not found"


def test_execute_pursue_ignored_when_only_pursuer_leads_an_army():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))
    state.add_army(ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=1))

    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([]))

    assert result.caught_up is False
    assert result.reason == "army-leading mismatch, order ignored"


def test_execute_pursue_ignored_when_only_the_pursuer_leads_an_army():
    # [3.16]: "Se l'inseguitore è al comando di un'unità militare e l'inseguito invece no, l'ordine Pursue viene ignorato."
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))
    state.add_army(ArmyState(201, 1, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=1))

    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([]))

    assert result.caught_up is False
    assert result.reason == "army-leading mismatch, order ignored"


def _army_leader_target_state():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=2))
    return state


def test_execute_pursue_without_an_army_meets_an_army_leader_with_a_peaceful_plan():
    # The pursuer's own Encounter Plan applies and the [3.12] limits do not, for a plan without an attack (user ruling
    # 2026-12-21): the old "order ignored" is gone for this direction.
    state = _army_leader_target_state()

    result = execute_pursue(state, 1, _peaceful_request(2), rng=random.Random(5))

    assert result.reason != "army-leading mismatch, order ignored"


def test_execute_pursue_without_an_army_is_refused_by_an_army_leader_when_the_plan_attacks():
    state = _army_leader_target_state()

    for seed in range(1, 40):
        result = execute_pursue(_army_leader_target_state(), 1, _melee_request(2), rng=random.Random(seed))
        assert result.reason != "army-leading mismatch, order ignored"
        if result.caught_up and result.reason == "encounter refused":
            return
    raise AssertionError("an army leader never refused an aggressive plan")


# -- catch-up roll ---------------------------------------------------------


def test_execute_pursue_same_kingdom_target_is_guaranteed_to_catch_up():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=1, name="Target", location=FAR_AWAY))

    # Same-Kingdom gives a 100% chance, but the catch-up roll is still made
    # (any value < 1.0 succeeds against it) -- [0] catch-up roll, [1:] the
    # peaceful request bypasses acceptance/combat entirely, so the only
    # further draws are Add_Experience's own gain rolls.
    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([0.99, 0.5, 0.5]))

    assert result.caught_up is True


def test_execute_pursue_fails_to_catch_up_when_roll_is_too_high():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FAR_AWAY))  # distant, different Kingdom

    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([0.99]))

    assert result.caught_up is False
    assert result.reason == "did not catch up this phase"


def test_execute_pursue_catches_up_when_roll_is_low_enough():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))  # distance 0 -> chance 1.0

    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.caught_up is True


def test_execute_pursue_uses_pursuers_real_spy_skill():
    state = _base_state()
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD, skills=_skills_with(Ability.SPY, 4, 9))
    )
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=HexCoord(3, 1)))  # distance 2

    # Level-4 Spy skill gives a 250% base chance; /2 distance = 125% -> capped at
    # 100%, so even a near-1.0 roll still catches up.
    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([0.99, 0.5, 0.5]))

    assert result.caught_up is True


# -- armyless combat resolution (caught up + combat intent) ---------------


def test_execute_pursue_armyless_catch_up_relocates_the_pursuer_to_the_targets_province():
    # Phase 856 bug fix: the armyless case never relocated the pursuer at
    # all, contradicting this module's own docstring ("the same
    # abstraction level already used for the armyless case's encounter")
    # and silently showing the pursuer's own stale, pre-catch-up location
    # in report/turn_report.py describe_pursue()'s "caught up ... in @"
    # sentence -- see that composer's own real-data reproduction in the
    # commit for this phase.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=1, name="Target", location=FAR_AWAY))

    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([0.99, 0.5, 0.5]))

    assert result.caught_up is True
    assert state.leaders[1].location == FAR_AWAY
    # The target itself never moves -- only the pursuer converges.
    assert state.leaders[2].location == FAR_AWAY


def test_execute_pursue_peaceful_plan_bypasses_acceptance_and_combat():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD, is_king=True))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD, is_king=True))

    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert (result.caught_up, result.combat_occurred, result.talked) == (True, False, True)
    assert 1 in state.leaders and 2 in state.leaders


def _give_request(target_id: int, item_id: int) -> PursueRequest:
    return PursueRequest(target_character_id=target_id, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.GIVE, item_id)])


def test_execute_pursue_give_only_plan_hands_over_the_item_without_a_fight():
    # 2026-11-01: a Give-only plan used to bypass resolve_challenge_
    # combat() entirely via this module's own has_combat_intent gate --
    # the same pre-existing gap Steal had too here, found and fixed
    # alongside Give's own new dispatch. Confirmed by the item actually
    # moving from the pursuer to the (armyless, caught-up) target.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))
    item = state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=1)

    with patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        result = execute_pursue(state, 1, _give_request(2, item.item_id), rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.caught_up is True
    assert result.combat_occurred is False  # a visit with gifts: no melee follows (2026-12-23)
    assert state.items[item.item_id].owner_leader_id == 2


def test_execute_pursue_king_target_refused_when_not_mutual():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD, is_king=True))

    # catch-up roll (0.0, guaranteed at distance 0) then is_encounter_accepted's
    # King-target branch, which reads mutual_encounter directly with no roll.
    result = execute_pursue(state, 1, _melee_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.caught_up is True
    assert result.reason == "encounter refused"
    assert 1 in state.leaders and 2 in state.leaders


def test_execute_pursue_combat_removes_the_decisive_loser():
    state = _base_state()
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.MELEE, 3, 9))
    )
    state.add_leader(
        LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 0, 9))
    )
    # catch-up roll, then A always acts first (higher melee skill) and always
    # hits while B always misses.
    rng = ScriptedRandom([0.0, 0.5, 0.5] + [0.1, 0.5, 0.9] * 15)

    result = execute_pursue(state, 1, _melee_request(2), rng=rng)

    assert result.caught_up is True
    assert result.combat_occurred is True
    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2
    assert result.loser_killed is True
    assert 2 not in state.leaders
    assert 1 in state.leaders


def test_execute_pursue_combat_loots_the_decisive_losers_items():
    # Phase 313, rulebook [5.9] -- same setup as the removal test above.
    state = _base_state()
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.MELEE, 3, 9))
    )
    state.add_leader(
        LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 0, 9))
    )
    item = state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=2)
    rng = ScriptedRandom([0.0, 0.5, 0.5] + [0.1, 0.5, 0.9] * 15)

    result = execute_pursue(state, 1, _melee_request(2), rng=rng)

    assert result.loser_killed is True
    assert result.looted_item_ids == [item.item_id]
    assert state.items[item.item_id].owner_leader_id == 1


# -- Fire Arrow (Phase 273): SHOOT now actually resolves via Fire Arrow --


def test_execute_pursue_shoot_tactic_resolves_via_fire_arrow_before_melee():
    state = _base_state()
    # Same reasoning as challenge_execution.py's own Phase 273 test: A's 10
    # guaranteed Archery hits (minimum 1 damage each) always total at least
    # 10, guaranteeing B's death via Fire Arrow alone -- if this still fell
    # straight to Melee (the pre-Phase-273 bug), B's own higher Melee skill
    # would act first instead.
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ARCHERY, 10, 9))
    )
    state.add_leader(
        LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 9, 9))
    )
    rng = ScriptedRandom([0.0] + [0.01] * 25)  # catch-up roll, then A's guaranteed archery hits
    shoot_request = PursueRequest(target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.SHOOT)])

    result = execute_pursue(state, 1, shoot_request, rng=rng)

    assert result.caught_up is True
    assert result.combat_occurred is True
    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2
    assert result.loser_killed is True


def test_execute_pursue_mutual_king_encounter_can_result_in_combat():
    state = _base_state()
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="A", location=FIELD, is_king=True, skills=_skills_with(Ability.MELEE, 3, 9))
    )
    state.add_leader(
        LeaderState(2, kingdom_id=2, name="B", location=FIELD, is_king=True, skills=_skills_with(Ability.MELEE, 0, 9))
    )
    rng = ScriptedRandom([0.0, 0.5, 0.5] + [0.1, 0.5, 0.9] * 15)

    result = execute_pursue(state, 1, _melee_request(2), rng=rng, mutual_encounter=True)

    assert result.caught_up is True
    assert result.winner_leader_id == 1
    # Phase 259: a King's death owes a Royal Heir under the same
    # leader_id rather than leaving the Kingdom leaderless -- not
    # installed until install_pending_royal_heirs() runs though
    # (2026-11-18 bug fix, user-confirmed).
    assert 2 in state.dead_leaders
    assert 2 not in state.leaders
    state.install_pending_royal_heirs()
    assert state.leaders[2].is_royal_heir is True


# -- army-vs-army pursuit: caught up but not fought here -------------------


@patch("ak_engine.turn.battle_orchestrator._resolve_duel_death", new=lambda *args, **kwargs: None)  # incidental duel: keep the commander alive
def test_execute_pursue_army_vs_army_catch_up_fights_a_real_battle():
    state = _base_state()
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(DEFENDER_HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD, skills=_skills_with(Ability.SPY, 4, 9))
    )
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=DEFENDER_HOME))
    state.add_army(ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=1))
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, DEFENDER_HOME, commanded_by=2))

    # Spy 4 (250%) x2 (target leads an army) / distance 1 = 500%, clamped to
    # 100% -- catch-up always succeeds regardless of the rng's actual
    # values (random() is always < 1.0), so a real, unseeded rng is fine
    # here; only the battle's occurrence and the relocation are asserted,
    # not its win/loss outcome.
    result = execute_pursue(state, 1, _melee_request(2), rng=random.Random(1234))

    assert result.caught_up is True
    assert result.combat_occurred is True
    assert result.battle_report is not None
    assert state.leaders[1].location == DEFENDER_HOME
    assert state.armies[101].location == DEFENDER_HOME


def test_execute_pursue_wires_battle_carrier_destruction():
    # Phase 716: same real-battle fixture as the test above, proving
    # the wiring reaches through (Phase 686's own "mock the shared
    # function, assert the call" convention).
    state = _base_state()
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_province(ProvinceState(DEFENDER_HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD, skills=_skills_with(Ability.SPY, 4, 9))
    )
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=DEFENDER_HOME))
    state.add_army(ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=1))
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, DEFENDER_HOME, commanded_by=2))

    with patch("ak_engine.turn.pursue_execution.apply_battle_carrier_destruction") as mock_cascade:
        result = execute_pursue(state, 1, _melee_request(2), rng=random.Random(1234))

    assert result.battle_report is not None
    mock_cascade.assert_called_once()
    call_args, call_kwargs = mock_cascade.call_args
    assert call_args == (
        state,
        result.battle_report.destroyed_army_ids,
        result.battle_report.disbanded_army_ids,
        result.battle_report.pursuit_destroyed_army_ids,
    )
    assert call_kwargs["coord"] == DEFENDER_HOME
    assert 101 in call_kwargs["army_types_before_battle"]


def test_execute_pursue_army_vs_army_catch_up_with_no_province_data_is_not_fought():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))
    state.add_army(ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=1))
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=2))
    # No ProvinceState registered at FIELD.

    result = execute_pursue(state, 1, _melee_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.caught_up is True
    assert result.combat_occurred is False
    assert result.reason == "no province data recorded at the target's location"
    assert 1 in state.leaders and 2 in state.leaders


def test_execute_pursue_army_vs_army_catch_up_with_no_pursuer_kingdom_is_not_fought():
    state = _base_state()
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_leader(LeaderState(1, kingdom_id=None, name="Independent Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))
    state.add_army(ArmyState(101, None, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=1))
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=2))

    result = execute_pursue(state, 1, _melee_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.caught_up is True
    assert result.combat_occurred is False
    assert result.reason == "pursuer has no Kingdom to fight the battle under"


# -- step_toward_target / advance_pursuit (Phase 66) -----------------------


_BOUNDS = MapBounds(*NORMAL_MAP_BOUNDS)


def test_step_toward_target_reduces_distance_by_exactly_one():
    before = hex_distance(FIELD, FAR_AWAY, WIDTH)
    stepped = step_toward_target(FIELD, FAR_AWAY, _BOUNDS)

    assert hex_distance(stepped, FAR_AWAY, WIDTH) == before - 1


def test_step_toward_target_is_a_no_op_when_already_there():
    assert step_toward_target(FIELD, FIELD, _BOUNDS) == FIELD


def test_advance_pursuit_moves_the_pursuer_and_commanded_armies_one_step():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FAR_AWAY))  # different Kingdom
    state.add_army(ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=1))
    state.add_army(ArmyState(102, 2, ArmyType.AXEMEN, Quality.ELITE, FAR_AWAY, commanded_by=2))  # or he would call it off

    # Rigged to fail the catch-up roll at the new (still nonzero) distance --
    # proves execute_pursue ran on the *post-step* location without erroring.
    result = advance_pursuit(state, 1, _melee_request(2), rng=ScriptedRandom([1.0]))

    assert result.caught_up is False
    assert state.leaders[1].location != FIELD
    assert hex_distance(state.leaders[1].location, FAR_AWAY, WIDTH) == hex_distance(FIELD, FAR_AWAY, WIDTH) - 1
    assert state.armies[101].location == state.leaders[1].location


def test_a_later_phase_of_a_chase_names_the_province_the_pursuer_travels_to():
    """User-requested audit, 2027-01-02: the letter said "Lakes travelled in search of Elmer" and not where to."""

    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Lakes", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Elmer", location=FAR_AWAY))
    reached = step_toward_target(FIELD, FAR_AWAY, _BOUNDS)
    state.add_province(ProvinceState(reached, Terrain.PLAINS, Race.HUMAN, name="Stopover"))
    request = _peaceful_request(2)

    result = advance_pursuit(state, 1, request, rng=ScriptedRandom([1.0]))
    result.request = request
    entry = PhaseDispatchResult(1, -1, "P1", ActionCode.PURSUE, result, None)
    told = describe_turn_results([entry], state, random.Random(1), ability_names=ABILITY_NAME, board_width=WIDTH)

    assert (result.pursuer_start_location, result.pursuer_location) == (FIELD, reached)
    assert any("Stopover" in line for line in told), told


@pytest.mark.parametrize("why", ["the quarry leads no army", "analytical psychology"])
def test_a_chase_that_is_called_off_moves_nobody(why):
    """User ruling 2027-01-02: "I decided not to pursue Korchnoi" and yet he went one province closer."""

    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FAR_AWAY))
    state.add_army(ArmyState(101, 1, ArmyType.HVY_CAVALRY, Quality.ELITE, FIELD, commanded_by=1))
    if why == "analytical psychology":
        state.add_army(ArmyState(102, 2, ArmyType.AXEMEN, Quality.ELITE, FAR_AWAY, commanded_by=2))
        state.leaders[1].analytical_psychology_revert_kingdom_id = 2

    result = advance_pursuit(state, 1, _melee_request(2), rng=ScriptedRandom([1.0]))

    assert result.reason != "did not catch up this phase"
    assert state.leaders[1].location == state.armies[101].location == result.pursuer_location == FIELD


def test_advance_pursuit_reports_not_found_when_pursuer_or_target_missing():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))

    result = advance_pursuit(state, 1, _melee_request(2))

    assert result.caught_up is False
    assert result.reason == "pursuer or target not found"


# -- Add_Experience wiring (Phase 461) ----------------------------------------


def test_execute_pursue_catch_up_awards_real_add_experience_credit():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))  # distance 0 -> chance 1.0

    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.caught_up is True
    # round(10*(1+0.5-0.5)) for the Spy catch-up, plus the Druidism experience of the opening Talk (peaceful plan = TA)
    assert state.leaders[1].experience_credit >= 10


def test_execute_pursue_failed_catch_up_awards_no_add_experience_credit():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FAR_AWAY))  # distant, different Kingdom

    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([0.99]))

    assert result.caught_up is False
    assert state.leaders[1].experience_credit == 0


# -- Phase 290: armyless case reuses challenge_execution's Personal-Combat wiring --


def test_execute_pursue_cast_charm_success_makes_the_pursuer_flee():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = PursueRequest(
        target_character_id=2,
        unconfirmed_extra0=0,
        tactics=[SearchTactic(Maneuver.CAST, Spell.CHARM.value), SearchTactic(Maneuver.MELEE)],
    )
    # catch-up roll, Add_Experience's own gain draws, then the cast's own success roll.
    rng = ScriptedRandom([0.0, 0.5, 0.5, 0.1, 0.5, 0.5])  # ... and the cast's own school experience

    result = execute_pursue(state, 1, request, rng=rng)

    assert result.caught_up is True
    assert result.combat_occurred is True
    assert result.fled is True
    assert result.winner_leader_id is None
    assert 1 in state.leaders and 2 in state.leaders
    # The Charm that came off earned Psychic experience (round(10 * (1 + 0.5 - 0.5)) = 10), on top of the Spy
    # experience of catching up.
    assert state.leaders[1].experience_credit == 20


# -- Phase 295: round-per-round engine + Temper-setup fix reachable via execute_pursue --


def test_execute_pursue_non_last_melee_tactic_steps_one_round_via_the_shared_engine():
    # Proves the armyless case's delegation to resolve_challenge_combat()
    # really does reach the Phase 292 round-stepping branch through
    # execute_pursue's own public API (not just in theory, from reading
    # the source) -- a MELEE tactic followed by more tactics fights only
    # one round via resolve_one_melee_round(), not the atomic duel.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = PursueRequest(
        target_character_id=2,
        unconfirmed_extra0=0,
        tactics=[SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.TALK)],
    )

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        result = execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert mock_round.called
    assert mock_duel.called  # the exhausted-list fallback still ran afterward
    assert result.caught_up is True


def test_execute_pursue_non_last_melee_applies_temper_setup_exactly_once():
    # Same inheritance proof as above, for the Phase 294 fix: Berserk's
    # Temper setup must fire exactly once before round-stepping starts,
    # reached here through execute_pursue -- not just resolve_challenge_
    # combat() called directly, as the Phase 294 tests already cover.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, temper=Temper.BERSERK))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = PursueRequest(
        target_character_id=2,
        unconfirmed_extra0=0,
        tactics=[SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.TALK)],
    )

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.apply_temper_melee_setup"
    ) as mock_setup, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert mock_setup.call_count == 1


# -- Phase 674: the armyless case threads the target's own real Special
# Encounter Plan into resolve_challenge_combat()'s target_tactics --


def test_execute_pursue_threads_an_armyless_targets_special_encounter_plan():
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    target.special_encounter_plan = (SearchTactic(Maneuver.CAST, Spell.FIREBALL.value),)
    state.add_leader(pursuer)
    state.add_leader(target)
    request = _melee_request(2)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner="a")
        execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert mock_resolve.called
    assert mock_resolve.call_args.kwargs["target_tactics"] == list(target.special_encounter_plan)


# -- Phase 686: Melee/Archery combat-experience wiring --


def test_execute_pursue_landed_melee_hit_credits_the_pursuer():
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(pursuer)
    state.add_leader(target)
    request = _melee_request(2)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve, patch(
        "ak_engine.turn.pursue_execution.add_experience"
    ) as mock_add_experience:
        mock_resolve.return_value = ChallengeCombatOutcome(
            winner="a", melee_swings=(MeleeSwing(attacker="a", hit=True, damage=3),)
        )
        execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    mock_add_experience.assert_any_call(pursuer, Ability.MELEE, 10, ANY)


def test_execute_pursue_landed_melee_hit_credits_the_target_independently():
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(pursuer)
    state.add_leader(target)
    request = _melee_request(2)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve, patch(
        "ak_engine.turn.pursue_execution.add_experience"
    ) as mock_add_experience:
        mock_resolve.return_value = ChallengeCombatOutcome(
            winner="b", melee_swings=(MeleeSwing(attacker="b", hit=True, damage=3),)
        )
        execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    mock_add_experience.assert_any_call(target, Ability.MELEE, 10, ANY)
    # Phase 461's own SPY credit (unconditional, unrelated to combat) still
    # fires for `pursuer` here -- only Melee/Archery credit is under test.
    combat_ability_calls = [c for c in mock_add_experience.call_args_list if c.args[1] in (Ability.MELEE, Ability.ARCHERY)]
    assert all(call.args[0] is not pursuer for call in combat_ability_calls)


def test_execute_pursue_fire_arrow_shot_credits_both_sides_archery_independently():
    # Archery: an attempted shot counts, a miss too (rulebook [3.13], user decision 2026-11-23).
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(pursuer)
    state.add_leader(target)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve, patch(
        "ak_engine.turn.pursue_execution.add_experience"
    ) as mock_add_experience:
        mock_resolve.return_value = ChallengeCombatOutcome(
            winner="a",
            fire_arrow_shots=(FireArrowShot(shooter="a", hit=False, damage=0), FireArrowShot(shooter="b", hit=True, damage=2)),
        )
        execute_pursue(state, 1, _melee_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]))

    mock_add_experience.assert_any_call(pursuer, Ability.ARCHERY, 10, ANY)
    mock_add_experience.assert_any_call(target, Ability.ARCHERY, 10, ANY)


def test_execute_pursue_all_miss_credits_nothing():
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(pursuer)
    state.add_leader(target)
    request = _melee_request(2)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve, patch(
        "ak_engine.turn.pursue_execution.add_experience"
    ) as mock_add_experience:
        mock_resolve.return_value = ChallengeCombatOutcome(winner=None)
        execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    # Phase 461's own SPY credit (unconditional, unrelated to combat) may
    # still fire here -- only Melee/Archery credit is under test.
    combat_ability_calls = [c for c in mock_add_experience.call_args_list if c.args[1] in (Ability.MELEE, Ability.ARCHERY)]
    assert combat_ability_calls == []


def test_execute_pursue_never_threads_an_army_commanding_targets_plan():
    # execute_pursue()'s armyless-case call site is only ever reached
    # after the "pursuer_leads_army != target_leads_army" mismatch
    # check already returned early -- so both sides need to command an
    # army here for the walk to even reach that far, which routes to
    # the real army-battle branch (_fight_army_pursuit_battle) instead,
    # never to resolve_challenge_combat() at all -- confirming the
    # armyless-only scoping is real, not just asserted, is exactly
    # what this test is for.
    state = _base_state()
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, name="Field"))
    pursuer = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    target.special_encounter_plan = (SearchTactic(Maneuver.CAST, Spell.FIREBALL.value),)
    state.add_leader(pursuer)
    state.add_leader(target)
    state.add_army(ArmyState(101, 1, ArmyType.AXEMEN, Quality.AVERAGE, FIELD, commanded_by=1))
    state.add_army(ArmyState(201, 2, ArmyType.AXEMEN, Quality.AVERAGE, FIELD, commanded_by=2))
    request = _melee_request(2)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve, patch(
        "ak_engine.turn.pursue_execution.fight_battle"
    ) as mock_fight_battle:
        mock_fight_battle.return_value = None
        result = execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert not mock_resolve.called
    assert result.caught_up is True
    assert result.combat_occurred is True


def test_execute_pursue_threads_apply_fanaticism_true_into_the_real_battle():
    # Phase 744: execute_pursue()'s own army-vs-army battle call now opts
    # real production battles into Fanaticism -- mirrors the "mock the
    # shared function, assert the call kwarg" convention already used by
    # test_execute_pursue_never_threads_an_army_commanding_targets_plan
    # right above.
    state = _base_state()
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, name="Field"))
    pursuer = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(pursuer)
    state.add_leader(target)
    state.add_army(ArmyState(101, 1, ArmyType.AXEMEN, Quality.AVERAGE, FIELD, commanded_by=1))
    state.add_army(ArmyState(201, 2, ArmyType.AXEMEN, Quality.AVERAGE, FIELD, commanded_by=2))
    request = _melee_request(2)

    with patch("ak_engine.turn.pursue_execution.fight_battle") as mock_fight_battle:
        mock_fight_battle.return_value = None
        execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert mock_fight_battle.call_args.kwargs["apply_fanaticism"] is True
    # Phase 930: the same real-battle call now also opts into real duel
    # combat (rulebook [5.10], user-confirmed: a Supreme Commander duel
    # is ordinary personal combat run against each side's own Special
    # Encounter Plan, the same engine Search/Challenge/Pursue already
    # use -- not a separate, unrecoverable formula).
    assert mock_fight_battle.call_args.kwargs["use_real_duel_combat"] is True


# -- Phase 695: AdvancedAbility.SPY_SUPER_SLEUTH --------------------------


def test_execute_pursue_spy_super_sleuth_bypasses_the_catch_up_roll():
    # Same setup as test_execute_pursue_fails_to_catch_up_when_roll_is_
    # too_high (distant, different Kingdom -- a near-certain-fail roll)
    # -- succeeds anyway with the ability, since the roll is never made.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FAR_AWAY))

    result = execute_pursue(
        state,
        1,
        _peaceful_request(2),
        rng=ScriptedRandom([0.5, 0.5], choice_indices=[1]),  # (-1,0,1)[1] == 0 offset
        has_spy_super_sleuth=True,
    )

    assert result.caught_up is True
    assert result.guessed_distance == hex_distance(FIELD, FAR_AWAY, WIDTH)


def test_execute_pursue_spy_super_sleuth_guessed_distance_can_be_off_by_one():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=HexCoord(3, 1)))  # distance 2

    result = execute_pursue(
        state,
        1,
        _peaceful_request(2),
        rng=ScriptedRandom([0.5, 0.5], choice_indices=[2]),  # (-1,0,1)[2] == +1 offset
        has_spy_super_sleuth=True,
    )

    assert result.guessed_distance == 3


def test_execute_pursue_spy_super_sleuth_guessed_distance_floored_at_zero():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))  # distance 0

    result = execute_pursue(
        state,
        1,
        _peaceful_request(2),
        rng=ScriptedRandom([0.5, 0.5], choice_indices=[0]),  # (-1,0,1)[0] == -1 offset
        has_spy_super_sleuth=True,
    )

    assert result.guessed_distance == 0


def test_execute_pursue_guessed_distance_is_none_without_the_ability():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))

    result = execute_pursue(state, 1, _peaceful_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.caught_up is True
    assert result.guessed_distance is None


def test_advance_pursuit_forwards_has_spy_super_sleuth():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FAR_AWAY))

    result = advance_pursuit(
        state,
        1,
        _peaceful_request(2),
        rng=ScriptedRandom([0.5, 0.5], choice_indices=[1]),
        has_spy_super_sleuth=True,
    )

    assert result.caught_up is True
    assert result.guessed_distance is not None


# -- Phase 698: AdvancedAbility.SPY_ASSASSINATE --------------------------


def test_execute_pursue_spy_assassinate_accepts_a_king_target():
    # A King target would normally require mutual_encounter=True here --
    # the ability bypasses that unconditionally.
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="Spy", location=FIELD, advanced_abilities={AdvancedAbility.SPY_ASSASSINATE})
    target = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True)
    state.add_leader(pursuer)
    state.add_leader(target)
    request = _melee_request(2)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner=None)
        result = execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.caught_up is True
    assert result.combat_occurred is True


# -- Phase 1041: [5.6]'s own Temper "Refusal to Meet" gate ------------------


def test_execute_pursue_cowardly_target_refuses_an_armyless_encounter():
    # Phase 1041 bug fix -- [5.6]'s own Temper-based "Refusal to Meet"
    # gate (challenge_execution.py execute_challenge()'s own Phase 898
    # addendum) was never inherited here, despite this module's own
    # docstring claiming full Encounter-rule parity with Challenge
    # ([3.16]: "All rules listed under the Encounter action apply to
    # Pursuit encounters"). A Cowardly/Cautious non-King target used to
    # have zero chance of refusing a Pursue, unlike an otherwise-
    # identical Challenge against the same target (see test_challenge_
    # execution.py's own test_execute_challenge_cowardly_target_refuses_
    # a_strong_challenger).
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD, temper=Temper.COWARDLY)
    state.add_leader(pursuer)
    state.add_leader(target)
    request = _melee_request(2)

    # [0] catch-up roll (co-located, guaranteed); [1:2] add_experience's
    # own trailing pair; is_encounter_accepted() itself needs no roll
    # for an armyless non-King target (its own unconditional-accept
    # fallback) -- [3] is the Temper-refusal draw: a Cowardly character
    # refuses when it is above his estimate of winning (AK.OVR's rule),
    # which 0.99 is.
    result = execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5, 0.99]))

    assert result.caught_up is True
    assert result.reason == "encounter refused"
    assert result.refused_by_temper is not None


def test_execute_pursue_spy_assassinate_skips_the_temper_refusal_gate():
    # Mirrors challenge_execution.py's own Phase 898 scoping: a refusal
    # gate never applies once an unconditional-accept ability already
    # fired -- same pattern test_execute_pursue_spy_assassinate_accepts_
    # a_king_target above already covers for is_encounter_accepted()
    # itself, now also for this newer gate layered on top of it.
    state = _base_state()
    pursuer = LeaderState(
        1, kingdom_id=1, name="Spy", location=FIELD, advanced_abilities={AdvancedAbility.SPY_ASSASSINATE}
    )
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD, temper=Temper.COWARDLY)
    state.add_leader(pursuer)
    state.add_leader(target)
    request = _melee_request(2)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner=None)
        # No trailing roll needed -- has_spy_assassinate short-circuits
        # both is_encounter_accepted() and the Temper-refusal gate.
        result = execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.caught_up is True
    assert result.combat_occurred is True


# -- Phase 706: AdvancedAbility.SENSE_DANGER_TALENT (via the shared function) --


def test_execute_pursue_sense_danger_talent_can_refuse_the_encounter():
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD)
    target = LeaderState(
        2,
        kingdom_id=2,
        name="Target",
        location=FIELD,
        advanced_abilities={AdvancedAbility.SENSE_DANGER_TALENT},
        special_encounter_plan=(SearchTactic(Maneuver.FLEE),),
    )
    state.add_leader(pursuer)
    state.add_leader(target)
    request = _melee_request(2)

    # [0] catch-up roll (co-located, guaranteed); [1:2] add_experience's
    # own trailing pair; [3] is_encounter_accepted()'s own 50% roll.
    result = execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5, 0.7]))

    assert result.caught_up is True
    assert result.reason == "encounter refused"


def test_execute_pursue_sense_danger_talent_does_not_apply_to_allied_pursuers():
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD)
    target = LeaderState(
        2,
        kingdom_id=1,  # same kingdom -- allied, so the Talent never applies
        name="Target",
        location=FIELD,
        advanced_abilities={AdvancedAbility.SENSE_DANGER_TALENT},
        special_encounter_plan=(SearchTactic(Maneuver.FLEE),),
    )
    state.add_leader(pursuer)
    state.add_leader(target)
    request = _melee_request(2)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner=None)
        result = execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.caught_up is True
    assert result.combat_occurred is True


# -- Phase 700: AdvancedAbility.LONG_RANGE_ARCHERY (via the shared function) --


def test_execute_pursue_long_range_archery_reaches_through_the_shared_function():
    # Proves execute_pursue()'s armyless case reuses turn/challenge_
    # execution.py resolve_challenge_combat() unchanged -- the new
    # Phase 700 branch reaches through with zero pursue-side wiring.
    state = _base_state()
    pursuer = LeaderState(
        1, kingdom_id=1, name="Archer", location=FIELD, skills=_one_level_of_archery(), advanced_abilities={AdvancedAbility.LONG_RANGE_ARCHERY}
    )
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(pursuer)
    state.add_leader(target)
    request = PursueRequest(target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.SHOOT)])

    with patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        mock_resolve.return_value = EncounterCombatResult(winner=None, rounds=1)
        execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    mock_resolve.assert_called_once_with(ANY, ANY, ANY, shooters="a", long_range_archer="a")


# -- Phase 701: AdvancedAbility.SHORT_RANGE_ARCHERY (via the shared function) --


def test_execute_pursue_short_range_archery_reaches_through_the_shared_function():
    # Proves execute_pursue()'s armyless case reuses turn/challenge_
    # execution.py resolve_challenge_combat() unchanged -- the new
    # Phase 701 branch reaches through with zero pursue-side wiring.
    state = _base_state()
    pursuer = LeaderState(
        1, kingdom_id=1, name="Archer", location=FIELD, skills=_one_level_of_archery(), advanced_abilities={AdvancedAbility.SHORT_RANGE_ARCHERY}
    )
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(pursuer)
    state.add_leader(target)
    request = PursueRequest(
        target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.SHOOT)]
    )

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=False, damage=0),
    ), patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_resolve.return_value = EncounterCombatResult(winner=None, rounds=1)
        execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    mock_resolve.assert_called_once_with(ANY, ANY, ANY, shooters="a", short_range_archer="a")


# -- Phase 743: Maneuver.FLEE (via the shared function) -----------------------


def test_execute_pursue_flee_tactic_reaches_through_the_shared_function():
    # Proves execute_pursue()'s armyless case reuses turn/challenge_
    # execution.py resolve_challenge_combat() unchanged -- the new
    # Phase 743 Flee branch reaches through with zero pursue-side wiring.
    # A trailing MELEE tactic gives the plan real combat intent (so
    # has_combat_intent() lets it reach resolve_challenge_combat() at
    # all) but is never dispatched -- the Flee roll ends the encounter
    # first.
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(pursuer)
    state.add_leader(target)
    request = PursueRequest(
        target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.FLEE), SearchTactic(Maneuver.MELEE)]
    )

    # Padding: the Spy Table catch-up roll (0.0, guaranteed success) then
    # add_experience()'s own triangular-distribution draw (Spy XP for the
    # qualifying event, 2 values) both run before combat begins.
    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        result = execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5, 0.1]))

    assert result.combat_occurred is True
    assert result.fled is True
    assert not mock_duel.called


# -- Phase 702: AdvancedAbility.THIEF_TREASURY_RAIDS (via the shared function) --


def test_execute_pursue_treasury_raid_gold_reaches_through_the_shared_function():
    # Proves execute_pursue()'s armyless case reuses turn/challenge_
    # execution.py resolve_challenge_combat()'s new gold_raided field
    # unchanged -- Pursue's own separate co-location/acceptance logic
    # is deliberately out of scope for Phase 702 (the ability's own
    # text names "Encounter," rulebook [3.12], not Pursue), so this
    # uses mutual_encounter=True to get past the ordinary King-refusal
    # gate, the same way the real game would for a mutual pair.
    state = _base_state()
    pursuer = LeaderState(
        1, kingdom_id=1, name="Thief", location=FIELD, advanced_abilities={AdvancedAbility.THIEF_TREASURY_RAIDS}
    )
    target = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True)
    state.add_leader(pursuer)
    state.add_leader(target)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner=None, gold_raided=250)
        result = execute_pursue(state, 1, _melee_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]), mutual_encounter=True)

    assert result.gold_raided == 250


# -- Phase 777: stolen_item_ids (via the shared function) --------------------


def test_execute_pursue_stolen_item_ids_reaches_through_the_shared_function():
    # Mirrors test_execute_pursue_treasury_raid_gold_reaches_through_the_
    # shared_function() above exactly, proving turn/challenge_execution.py
    # resolve_challenge_combat()'s new stolen_item_ids field (backlog #19)
    # reaches PursueExecutionResult unchanged through the armyless case's
    # shared combat core.
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Victim", location=FIELD)
    state.add_leader(pursuer)
    state.add_leader(target)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner=None, stolen_item_ids=[42])
        result = execute_pursue(state, 1, _melee_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]), mutual_encounter=True)

    assert result.stolen_item_ids == [42]


def test_execute_pursue_fizzled_spells_reaches_through_the_shared_function():
    # Phase 858: same shape as the two tests above -- proves turn/
    # challenge_execution.py resolve_challenge_combat()'s new fizzled_
    # spells field reaches PursueExecutionResult unchanged through the
    # armyless case's shared combat core.
    state = _base_state()
    pursuer = LeaderState(1, kingdom_id=1, name="Chaser", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Prey", location=FIELD)
    state.add_leader(pursuer)
    state.add_leader(target)

    with patch("ak_engine.turn.pursue_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner=None, fizzled_spells=(("Chaser", Spell.CHARM),))
        result = execute_pursue(state, 1, _melee_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]), mutual_encounter=True)

    assert result.fizzled_spells == (("Chaser", Spell.CHARM),)


def test_execute_pursue_opening_talk_never_fights_and_still_plays_the_gifts():
    # Aligned with Encounter (user ruling 2026-12-12): after an opening TA no combat; the GIVE after the Talk is handed over.
    from ak_engine.models.treasure import Treasure
    from ak_engine.turn.search_decode import SearchTactic

    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Pursuer", location=FIELD))
    state.add_leader(
        LeaderState(2, kingdom_id=None, name="Wanderer", location=FIELD, alignment=Alignment.EVIL, temper=Temper.BERSERK)
    )
    item = state.add_item(Treasure.ABILITY_TACTICAL, owner_leader_id=1)
    request = PursueRequest(
        target_character_id=2,
        unconfirmed_extra0=0,
        tactics=[SearchTactic(Maneuver.TALK), SearchTactic(Maneuver.GIVE, item.item_id), SearchTactic(Maneuver.MELEE)],
    )

    result = execute_pursue(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5, 0.9, 0.9]))

    assert result.caught_up is True and result.combat_occurred is False and result.talked is True
    assert (result.talk_revealed_alignment, result.talk_revealed_temper) == (Alignment.PAGAN, Temper.BERSERK)
    assert state.items[item.item_id].owner_leader_id == 2


def test_the_province_the_pursuer_enters_is_explored_before_the_battle_as_for_a_move():
    # User ruling 2026-12-26: the arrival counts in the battle that follows ("1 + 0.0025 x percent explored").
    state = _base_state()
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, name="Field"))
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=DEFENDER_HOME))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    state.add_army(ArmyState(101, 1, ArmyType.AXEMEN, Quality.AVERAGE, DEFENDER_HOME, commanded_by=1))
    state.add_army(ArmyState(201, 2, ArmyType.AXEMEN, Quality.AVERAGE, FIELD, commanded_by=2))
    known_at_battle_time: list[int] = []

    def fight(*args, **kwargs):
        known_at_battle_time.append(state.provinces[FIELD].explored_percent_by_kingdom.get(1, 0))

    with patch("ak_engine.turn.pursue_execution.fight_battle", side_effect=fight):
        result = execute_pursue(state, 1, _melee_request(2), rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.combat_occurred is True
    assert known_at_battle_time == [state.provinces[FIELD].explored_percent_by_kingdom[1]]
    assert known_at_battle_time[0] > 0
    assert result.passing is not None and result.passing.new_location == FIELD  # explored once, and told
