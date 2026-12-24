from __future__ import annotations

import dataclasses

import random
from unittest.mock import ANY, patch

import pytest

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Ability, Maneuver, Spell
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.game_type import GameType
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster, MonsterSpeed
from ak_engine.models.race import Race
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import Treasure
from ak_engine.models.valhalla import VALHALLA_VISITOR_LEADER_ID
from ak_engine.turn.challenge_execution import (
    FLEE_CHANCE,
    INVISIBILITY_FLEE_CHANCE_BONUS,
    MELEE_EVASION_FLEE_CHANCE_BONUS,
    ALLIED_FLEE_CHANCE_PENALTY,
    CHASER_MELEE_EVASION_FLEE_CHANCE_PENALTY,
    WEAK_TEMPER_FLEE_CHANCE_BONUS,
    ChallengeCombatOutcome,
    ChallengeExecutionResult,
    _apply_bravest_talk_inspiration,
    _apply_duel_encounter_merit,
    _apply_spy_brainwash_alignment_shift,
    _apply_successful_theft,
    _apply_treasury_raid,
    _close_to,
    _leader_combatant,
    _chaser_has_melee_evasion,
    _flee_base_chance,
    _leaders_are_allied,
    personal_combat_pagan_bonus_applies,
    _resolve_cast_disruption,
    _resolve_personal_combat_cast,
    _augur_estimate_for_cast,
    _resolve_steal_tactic,
    augur_profile_for_leader,
    augur_profile_for_monster_side,
    effective_flee_chance,
    execute_challenge,
    has_combat_intent,
    is_encounter_accepted,
    king_challenge_evasion_applies,
    resolve_challenge_combat,
    target_evades_via_sense_danger,
)
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
from ak_engine.turn.combat import Quality
from ak_engine.turn.encounter import (
    CHARACTER_HIT_POINTS,
    Combatant,
    CombatRange,
    EncounterCombatResult,
    FireArrowShot,
    MeleeRoundOutcome,
    MeleeSwing,
    ReactiveMeleeSwingResult,
)
from ak_engine.turn.search_decode import SearchTactic

from _helpers import ScriptedRandom

FIELD = HexCoord(1, 1)
ELSEWHERE = HexCoord(9, 9)


def _skills_with(ability: Ability, skill: int, aptitude: int) -> SkillTable:
    raw = [0] * 30
    raw[ability.value * 2] = skill
    raw[ability.value * 2 + 1] = aptitude
    return SkillTable(raw)


def _peaceful_request(target_id: int) -> ChallengeRequest:
    return ChallengeRequest(target_character_id=target_id, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.TALK)])


def _melee_request(target_id: int) -> ChallengeRequest:
    return ChallengeRequest(target_character_id=target_id, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.MELEE)])


def _steal_request(target_id: int) -> ChallengeRequest:
    return ChallengeRequest(target_character_id=target_id, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.STEAL)])


def _cast_request(target_id: int, spell: Spell, *following: Maneuver) -> ChallengeRequest:
    tactics = [SearchTactic(Maneuver.CAST, spell.value)]
    tactics += [SearchTactic(m) for m in following]
    return ChallengeRequest(target_character_id=target_id, unconfirmed_extra0=0, tactics=tactics)


# -- has_combat_intent --------------------------------------------------


def test_has_combat_intent_true_for_melee():
    request = ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.MELEE)])
    assert has_combat_intent(request) is True


def test_has_combat_intent_true_for_fire_arrow():
    request = ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.SHOOT)])
    assert has_combat_intent(request) is True


def test_has_combat_intent_false_for_peaceful_tactics():
    request = ChallengeRequest(
        target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.TALK), SearchTactic(Maneuver.STEAL)]
    )
    assert has_combat_intent(request) is False


def test_has_combat_intent_false_for_no_tactics_at_all():
    request = ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=[])
    assert has_combat_intent(request) is False


def test_has_combat_intent_true_for_a_decodable_cast_tactic():
    # Phase 290: [3.12]'s own text names "personal combat spells
    # (including Charm)" alongside combat tactics -- a CAST entry is
    # combat intent too, not just Melee/Fire Arrow.
    request = ChallengeRequest(
        target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.CAST, Spell.CHARM.value)]
    )
    assert has_combat_intent(request) is True


def test_has_combat_intent_false_for_cast_with_an_undecodable_spell_id():
    request = ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.CAST, 9999)])
    assert has_combat_intent(request) is False


# -- is_encounter_accepted: rulebook [3.12]'s King/Hero decision tree ---


def test_king_target_accepts_only_when_mutual():
    accepted = is_encounter_accepted(
        target_is_king=True, target_leads_army=False, challenger_is_king=False, mutual_encounter=True, rng=ScriptedRandom([])
    )
    assert accepted is True


def test_king_target_refuses_when_not_mutual():
    accepted = is_encounter_accepted(
        target_is_king=True, target_leads_army=False, challenger_is_king=False, mutual_encounter=False, rng=ScriptedRandom([])
    )
    assert accepted is False


def test_hero_leading_an_army_always_refuses():
    accepted = is_encounter_accepted(
        target_is_king=False, target_leads_army=True, challenger_is_king=True, mutual_encounter=True, rng=ScriptedRandom([])
    )
    assert accepted is False


def test_armyless_hero_vs_king_challenger_is_a_50_50_roll():
    accepted_low = is_encounter_accepted(
        target_is_king=False, target_leads_army=False, challenger_is_king=True, mutual_encounter=False,
        rng=ScriptedRandom([0.49]),
    )
    accepted_high = is_encounter_accepted(
        target_is_king=False, target_leads_army=False, challenger_is_king=True, mutual_encounter=False,
        rng=ScriptedRandom([0.5]),
    )
    assert accepted_low is True
    assert accepted_high is False


def test_armyless_hero_vs_hero_challenger_always_accepts_without_consuming_rng():
    accepted = is_encounter_accepted(
        target_is_king=False, target_leads_army=False, challenger_is_king=False, mutual_encounter=False,
        rng=ScriptedRandom([]),  # any .random() call here would raise IndexError
    )
    assert accepted is True


# -- Phase 793: king_evasion_applies overrides the plain 50% roll -------


def test_king_evasion_applies_true_refuses_without_consuming_rng():
    accepted = is_encounter_accepted(
        target_is_king=False, target_leads_army=False, challenger_is_king=True, mutual_encounter=False,
        rng=ScriptedRandom([]), king_evasion_applies=True,  # any .random() call here would raise IndexError
    )
    assert accepted is False


def test_king_evasion_applies_false_accepts_without_consuming_rng():
    accepted = is_encounter_accepted(
        target_is_king=False, target_leads_army=False, challenger_is_king=True, mutual_encounter=False,
        rng=ScriptedRandom([]), king_evasion_applies=False,  # any .random() call here would raise IndexError
    )
    assert accepted is True


# -- Phase 793: king_challenge_evasion_applies() -- Desktop/LCHALL.md ---


def _evasion_leaders(target_id: int) -> tuple[GameState, LeaderState, LeaderState]:
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD, is_king=True)
    target = LeaderState(target_id, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)
    return state, challenger, target


def test_king_challenge_evasion_applies_false_without_an_explicit_melee_tactic():
    # turn_number(1) + target(3) + challenger(1) + 1 = 6, even -- parity
    # alone would favor evasion, but no Melee tactic is present at all.
    state, challenger, target = _evasion_leaders(3)

    assert king_challenge_evasion_applies(state, challenger, target, _peaceful_request(3)) is False


def test_king_challenge_evasion_applies_false_when_plan_intent_is_not_melee():
    # An explicit Melee tactic is present, but Plan_Intent() stops at the
    # earlier, decisive Talk tactic -- the classified intent isn't Melee.
    state, challenger, target = _evasion_leaders(3)
    request = ChallengeRequest(
        target_character_id=3, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.TALK), SearchTactic(Maneuver.MELEE)]
    )

    assert king_challenge_evasion_applies(state, challenger, target, request) is False


def test_king_challenge_evasion_applies_true_when_parity_favors_evasion():
    # turn_number(1) + target(3) + challenger(1) + 1 = 6, even.
    state, challenger, target = _evasion_leaders(3)

    assert king_challenge_evasion_applies(state, challenger, target, _melee_request(3)) is True


def test_king_challenge_evasion_applies_false_when_parity_does_not_favor_evasion():
    # turn_number(1) + target(2) + challenger(1) + 1 = 5, odd.
    state, challenger, target = _evasion_leaders(2)

    assert king_challenge_evasion_applies(state, challenger, target, _melee_request(2)) is False


# -- Phase 698: AdvancedAbility.SPY_ASSASSINATE's own unconditional bypass --


def test_spy_assassinate_accepts_a_king_target_even_when_not_mutual():
    accepted = is_encounter_accepted(
        target_is_king=True, target_leads_army=False, challenger_is_king=False, mutual_encounter=False,
        rng=ScriptedRandom([]), has_spy_assassinate=True,
    )
    assert accepted is True


def test_spy_assassinate_accepts_an_army_leading_target():
    accepted = is_encounter_accepted(
        target_is_king=False, target_leads_army=True, challenger_is_king=False, mutual_encounter=False,
        rng=ScriptedRandom([]), has_spy_assassinate=True,
    )
    assert accepted is True


def test_spy_assassinate_king_challenger_is_never_evaded_and_consumes_no_rng():
    accepted = is_encounter_accepted(
        target_is_king=False, target_leads_army=False, challenger_is_king=True, mutual_encounter=False,
        rng=ScriptedRandom([]), has_spy_assassinate=True,  # any .random() call here would raise IndexError
    )
    assert accepted is True


def test_leader_combatant_reads_real_temper():
    # Phase 284: the Temper Table's own melee mechanics need each
    # combatant's real Temper threaded through.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD, temper=Temper.CAUTIOUS)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.temper is Temper.CAUTIOUS


def test_leader_combatant_gives_the_imperial_defender_a_damage_reduction_of_one():
    # Phase 489: CARICHE E ABLITA.txt's own Office.DEFENDER perk ("reduce
    # any strike against you in personal combat ... by one damage point").
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    leader.merit_tally.monster_hp_defeated = 1  # meets OFFICE_MIN_POINTS[Office.DEFENDER]
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.damage_reduction == 1


def test_leader_combatant_gives_no_damage_reduction_without_the_office():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.damage_reduction == 0


def test_leader_combatant_reads_the_illus_mage_titles_always_acts_first():
    # Phase 665: Office.ILLUS_MAGE's own Chameleon Familiar perk ("always
    # make the first move in combat, even if opponent has greater skill").
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    leader.merit_tally.illusionist_spell_casts = 20  # meets OFFICE_MIN_POINTS[Office.ILLUS_MAGE]
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.always_acts_first is True


def test_leader_combatant_defaults_always_acts_first_to_false_without_the_office():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.always_acts_first is False


def test_leader_combatant_reads_the_necro_mage_titles_regeneration():
    # Phase 666: Office.NECRO_MAGE's own Imp familiar -- "help <2
    # regenerate 1 hit point per 2 rounds of combat."
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    leader.merit_tally.necromancy_spell_casts = 20  # meets OFFICE_MIN_POINTS[Office.NECRO_MAGE]
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.regenerates_hp == 1
    assert combatant.regenerates_hp_interval == 2


def test_leader_combatant_no_necro_mage_regeneration_without_the_office():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.regenerates_hp == 0
    assert combatant.regenerates_hp_interval == 1


def test_leader_combatant_reads_the_melee_hit_points_advanced_ability():
    # Phase 516: AdvancedAbility.MELEE_HIT_POINTS.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(
        501, kingdom_id=1, name="Hero", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_HIT_POINTS}
    )
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.has_melee_hit_points_ability is True


def test_leader_combatant_reads_melee_mastery():
    # Phase 517: AdvancedAbility.MELEE_MASTERY/MELEE_TRUE_MASTERY.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_MASTERY})
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.offensive_hit_multiplier == pytest.approx(1.10)
    assert combatant.melee_damage_dealt_bonus == 1


def test_leader_combatant_reads_melee_true_mastery():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(
        501, kingdom_id=1, name="Hero", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_TRUE_MASTERY}
    )
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.offensive_hit_multiplier == 1.0
    assert combatant.melee_damage_dealt_bonus == 2


def test_leader_combatant_reads_equipped_weapon_hit_and_damage_bonus():
    # Phase 535: AKGEN_reverse_engineering_report (4).md SS7.2 -- Flaming
    # Scimitar (WEAPON_3) is +20% hit, +3 damage, composed multiplicatively/
    # additively with any AdvancedAbility bonus (none held here).
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.WEAPON_3, owner_leader_id=501)

    combatant = _leader_combatant(leader, state)

    assert combatant.offensive_hit_multiplier == pytest.approx(1.20)
    assert combatant.melee_damage_dealt_bonus == 3


def test_leader_combatant_composes_weapon_bonus_with_melee_mastery():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_MASTERY})
    state.add_leader(leader)
    state.add_item(Treasure.WEAPON_2, owner_leader_id=501)  # Shadow Sword: +15%/+1

    combatant = _leader_combatant(leader, state)

    assert combatant.offensive_hit_multiplier == pytest.approx(1.10 + 0.15)
    assert combatant.melee_damage_dealt_bonus == 1 + 1


def test_leader_combatant_reads_bow_of_the_elven_kings_archery_bonus():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.LEADERSHIP_ELVEN, owner_leader_id=501)
    state.add_item(Treasure.LEADERSHIP_ELVEN, owner_leader_id=501)  # doesn't stack

    combatant = _leader_combatant(leader, state)

    assert combatant.archery_hit_bonus == pytest.approx(0.25)
    assert combatant.missile_damage_dealt_bonus == 2
    # The Bow never occupies the sword slot -- no Melee bonus leaks from it.
    assert combatant.offensive_hit_multiplier == 1.0
    assert combatant.melee_damage_dealt_bonus == 0


def test_leader_combatant_reads_undead_alignment_as_undead_or_anti_holy():
    # Phase 682: SS7.1's Holy Sword vs-Undead bonus needs the combatant's
    # own nature, set independently of any weapon.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD, alignment=Alignment.ANTI_HOLY)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.is_undead_or_anti_holy is True


def test_leader_combatant_reads_non_undead_alignment_as_not_undead_or_anti_holy():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD, alignment=Alignment.GOOD)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.is_undead_or_anti_holy is False


def test_leader_combatant_reads_holy_sword_auto_protection():
    # Phase 536: AKGEN_reverse_engineering_report (4).md SS7.3 -- Holy
    # Sword grants an automatic, damage-free level-4 Holy Symbol
    # protection while equipped.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.WEAPON_1, owner_leader_id=501)

    combatant = _leader_combatant(leader, state)

    assert combatant.defensive_hit_multiplier == pytest.approx(0.6)
    assert combatant.is_invisible is False
    assert combatant.equipped_weapon is Treasure.WEAPON_1


def test_leader_combatant_reads_invisible_sword_auto_invisibility():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.WEAPON_5, owner_leader_id=501)

    combatant = _leader_combatant(leader, state)

    assert combatant.is_invisible is True
    assert combatant.defensive_hit_multiplier == pytest.approx(0.5)
    assert combatant.equipped_weapon is Treasure.WEAPON_5


def test_leader_combatant_equipped_weapon_field_is_none_with_no_weapon():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.equipped_weapon is None
    assert combatant.defensive_hit_multiplier == 1.0
    assert combatant.is_invisible is False


def test_leader_combatant_reads_arcane_valor_scepter_hit_points_bonus():
    # Phase 538: AKGEN_reverse_engineering_report (4).md SS11.2 -- +5
    # combat hit points for personally holding the Scepter of Life,
    # active only under GameType.ARCANES.
    state = GameState(game_type=GameType.ARCANES)
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=501)

    combatant = _leader_combatant(leader, state)

    assert combatant.hit_points == CHARACTER_HIT_POINTS + 5


def test_leader_combatant_arcane_valor_bonus_is_zero_outside_arcanes():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=501)

    combatant = _leader_combatant(leader, state)

    assert combatant.hit_points == CHARACTER_HIT_POINTS


def test_leader_combatant_reads_duellists_medal_and_kingdom_race_humanoid():
    # Phase 518: AdvancedAbility.MELEE_DUELLISTS_MEDAL + is_humanoid.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(
        501, kingdom_id=1, name="Hero", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_DUELLISTS_MEDAL}
    )
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.has_duellists_medal_ability is True
    assert combatant.is_humanoid is True


def test_leader_combatant_reads_control_temper_ability():
    # Phase 519: AdvancedAbility.MELEE_CONTROL_TEMPER.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(
        501, kingdom_id=1, name="Hero", location=FIELD, advanced_abilities={AdvancedAbility.MELEE_CONTROL_TEMPER}
    )
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.has_control_temper_ability is True


def test_leader_combatant_reads_archery_free_attack_bonus():
    # Phase 520: AdvancedAbility.ARCHERY_FREE_ATTACK/_MASTERY/_TRUE_MASTERY.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Braveland", Race.HUMAN, Alignment.GOOD, FIELD))
    leader = LeaderState(
        501, kingdom_id=1, name="Hero", location=FIELD, advanced_abilities={AdvancedAbility.ARCHERY_FREE_ATTACK}
    )
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.archery_free_attack_bonus == 1


def test_leader_combatant_non_humanoid_kingdom_race_is_not_humanoid():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Trollholm", Race.TROLLISH, Alignment.EVIL, FIELD))
    leader = LeaderState(501, kingdom_id=1, name="Hero", location=FIELD)
    state.add_leader(leader)

    combatant = _leader_combatant(leader, state)

    assert combatant.is_humanoid is False


# -- execute_challenge: co-location, not-found, peaceful bypass ---------


def _base_state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, FIELD))
    state.add_kingdom(KingdomState(2, "Defendia", Race.HUMAN, Alignment.GOOD, FIELD))
    return state


def test_execute_challenge_reports_not_found_when_challenger_missing():
    state = _base_state()
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))

    result = execute_challenge(state, 1, _peaceful_request(2))

    assert result.accepted is False
    assert result.reason == "challenger or target not found"


def test_execute_challenge_reports_not_found_when_target_missing():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD))

    result = execute_challenge(state, 1, _peaceful_request(2))

    assert result.accepted is False
    assert result.reason == "challenger or target not found"


def test_execute_challenge_refuses_when_not_co_located():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=ELSEWHERE))

    result = execute_challenge(state, 1, _peaceful_request(2))

    assert result.accepted is False
    assert result.reason == "not co-located"


def test_execute_challenge_peaceful_plan_bypasses_acceptance_and_combat():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD, is_king=True))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD, is_king=True))

    result = execute_challenge(state, 1, _peaceful_request(2), rng=ScriptedRandom([]))

    assert (result.accepted, result.combat_occurred, result.talked, result.talk_target_serves_a_king) == (True, False, True, True)
    assert 1 in state.leaders and 2 in state.leaders


def test_execute_challenge_king_target_refused_when_not_mutual_and_no_combat_happens():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD, is_king=True))

    result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([]))

    assert result.accepted is False
    assert result.reason == "encounter refused"
    assert 1 in state.leaders and 2 in state.leaders


def test_execute_challenge_hero_with_army_target_refused():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD, is_king=True))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=2))

    result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([]))

    assert result.accepted is False
    assert result.reason == "encounter refused"


# -- Phase 793: king_evasion_applies wired end to end --------------------


def test_execute_challenge_king_evasion_refuses_when_parity_favors_it_and_consumes_no_rng():
    # turn_number(1) + target(3) + challenger(1) + 1 = 6, even -- and the
    # plan carries an explicit Melee tactic, so Desktop/LCHALL.md's own
    # deterministic gate applies. ScriptedRandom([]) proves this decision
    # itself never rolls dice.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD, is_king=True))
    state.add_leader(LeaderState(3, kingdom_id=2, name="Target", location=FIELD))

    result = execute_challenge(state, 1, _melee_request(3), rng=ScriptedRandom([]))

    assert result.accepted is False
    assert result.reason == "encounter refused"


def test_execute_challenge_king_evasion_accepts_when_parity_does_not_favor_it():
    # turn_number(1) + target(2) + challenger(1) + 1 = 5, odd -- the gate
    # doesn't apply this turn, so the encounter proceeds normally.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD, is_king=True))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))

    with patch("ak_engine.turn.challenge_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner=None)
        result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([]))

    assert result.accepted is True
    assert result.combat_occurred is True
    assert result.used_spy_assassinate is False


def test_execute_challenge_spy_assassinate_bypasses_king_evasion_and_marks_the_result():
    # Same ids as the refusal test above (parity would otherwise favor
    # evasion) -- Assassinate bypasses it unconditionally, per Phase 698.
    state = _base_state()
    challenger = LeaderState(
        1, kingdom_id=1, name="Challenger", location=FIELD, is_king=True, advanced_abilities={AdvancedAbility.SPY_ASSASSINATE}
    )
    state.add_leader(challenger)
    state.add_leader(LeaderState(3, kingdom_id=2, name="Target", location=FIELD))

    with patch("ak_engine.turn.challenge_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner=None)
        result = execute_challenge(state, 1, _melee_request(3), rng=ScriptedRandom([]))

    assert result.accepted is True
    assert result.used_spy_assassinate is True


# -- execute_challenge: combat resolution + loser removal ---------------


def test_execute_challenge_combat_removes_the_decisive_loser():
    state = _base_state()
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.MELEE, 3, 9))
    )
    state.add_leader(
        LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 0, 9))
    )
    # A always acts first (higher melee skill, no initiative roll needed);
    # scripted so A always hits and B always misses.
    rng = ScriptedRandom([0.1, 0.5, 0.9] * 15)

    result = execute_challenge(state, 1, _melee_request(2), rng=rng)

    assert result.accepted is True
    assert result.combat_occurred is True
    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2
    assert result.loser_killed is True
    assert 2 not in state.leaders
    assert 1 in state.leaders


def test_execute_challenge_combat_loots_the_decisive_losers_items():
    # Phase 313, rulebook [5.9]: "looting a vanquished foe's treasure,
    # magic items changing hands" -- same setup as the removal test above.
    state = _base_state()
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.MELEE, 3, 9))
    )
    state.add_leader(
        LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 0, 9))
    )
    item = state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=2)
    rng = ScriptedRandom([0.1, 0.5, 0.9] * 15)

    result = execute_challenge(state, 1, _melee_request(2), rng=rng)

    assert result.loser_killed is True
    assert result.looted_item_ids == [item.item_id]
    assert state.items[item.item_id].owner_leader_id == 1


def test_execute_challenge_combat_with_no_decisive_winner_kills_nobody():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    # execute_challenge doesn't expose resolve_melee_duel's max_rounds, so
    # this exercises the real default (1000) all the way to its cap: both
    # combatants have equal (zero) melee skill, so every round's initiative
    # tie-break (a draw for each side, AK.OVR) plus both always-miss attack rolls consumes 4 scripted
    # values -- 1000 rounds * 4.
    rng = ScriptedRandom([0.99] * 4000)

    result = execute_challenge(state, 1, _melee_request(2), rng=rng)

    assert result.accepted is True
    assert result.combat_occurred is True
    assert result.winner_leader_id is None
    assert result.loser_killed is False
    assert 1 in state.leaders and 2 in state.leaders


# -- Fire Arrow (Phase 273): SHOOT now actually resolves via Fire Arrow --


def test_execute_challenge_shoot_tactic_resolves_via_fire_arrow_before_melee():
    state = _base_state()
    # A has real Archery skill (10 free attacks, guaranteed hit chance since
    # 0.30 + 0.10*10 > 1.0) and no Melee skill at all. B has real Melee
    # skill (9) but no Archery -- if this still fell straight to Melee (the
    # pre-Phase-273 bug), B's own higher skill would act first and A
    # wouldn't reliably win. A's 10 guaranteed archery hits (minimum 1
    # damage each) always total at least 10, guaranteeing B's death within
    # Fire Arrow alone, regardless of the exact (unscripted) damage rolled
    # per hit.
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ARCHERY, 10, 9))
    )
    state.add_leader(
        LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 9, 9))
    )
    rng = ScriptedRandom([0.01] * 25)
    shoot_request = ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.SHOOT)])

    result = execute_challenge(state, 1, shoot_request, rng=rng)

    assert result.combat_occurred is True
    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2
    assert result.loser_killed is True


def test_execute_challenge_mutual_king_encounter_can_result_in_combat():
    state = _base_state()
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="A", location=FIELD, is_king=True, skills=_skills_with(Ability.MELEE, 3, 9))
    )
    state.add_leader(
        LeaderState(2, kingdom_id=2, name="B", location=FIELD, is_king=True, skills=_skills_with(Ability.MELEE, 0, 9))
    )
    rng = ScriptedRandom([0.1, 0.5, 0.9] * 15)

    result = execute_challenge(state, 1, _melee_request(2), rng=rng, mutual_encounter=True)

    assert result.accepted is True
    assert result.winner_leader_id == 1
    # Phase 259: a King's death owes a Royal Heir under the same
    # leader_id rather than leaving the Kingdom leaderless -- not
    # installed until install_pending_royal_heirs() runs though
    # (2026-11-18 bug fix, user-confirmed): the dead King stays
    # genuinely gone from `leaders` for the rest of this turn.
    assert 2 in state.dead_leaders
    assert 2 not in state.leaders
    state.install_pending_royal_heirs()
    assert state.leaders[2].is_royal_heir is True


# -- Phase 290: Personal-Combat spells wired via resolve_challenge_combat --


def test_execute_challenge_cast_charm_success_makes_the_caster_flee():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.CHARM, Maneuver.MELEE)

    result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.1, 0.5, 0.5]))

    assert result.accepted is True
    assert result.combat_occurred is True
    assert result.fled is True
    assert result.winner_leader_id is None
    assert 1 in state.leaders and 2 in state.leaders
    # 2026-11-27: the Charm that came off earned Psychic experience, as an Action Cast does.
    assert state.leaders[1].experience_credit == 10


def test_execute_challenge_cast_fizzle_falls_through_to_melee_and_is_recorded():
    # Phase 858: end-to-end proof the fizzle reaches ChallengeExecutionResult,
    # not just the inner ChallengeCombatOutcome.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.CHARM, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.9]))

    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2
    assert result.fizzled_spells == (("A", Spell.CHARM),)


def test_resolve_personal_combat_cast_charm_blocked_by_analytical_psychology():
    # Phase 529: AKGEN_reverse_engineering_report (3).md SS8.3 -- Counter_
    # Science(target, Charm) is checked before the flee itself; when the
    # target's own Kingdom holds Discovery.ANALYTICAL_PSYCHOLOGY, the
    # spell is simply ineffective (combat continues), unlike the
    # Action-Cast form which still succeeds and only reverts later.
    state = _base_state()
    state.kingdoms[2].discoveries.add(Discovery.ANALYTICAL_PSYCHOLOGY)
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.CHARM.value)
    rng = ScriptedRandom([0.1])  # cast roll succeeds

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome is None  # ineffective -- no flee, combat continues


def test_resolve_personal_combat_cast_charm_unprotected_target_still_flees():
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.CHARM.value)
    rng = ScriptedRandom([0.1])

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome == "fled"


# -- Kill Enemy [4.25.2] (2026-10-31, user-requested Personal-Combat build) --


def test_resolve_personal_combat_cast_kill_enemy_defensive_use_is_blocked():
    # [4.25.2]: "un negromante non può usarlo per difendere sé stesso in
    # un piano incontro" -- `is_defensive=True` is `_resolve_target_cast()`'s
    # own signal that the designated target is casting back in self-
    # defense, which Kill Enemy can never do.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 9, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value)
    rng = ScriptedRandom([0.0])

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as mock_roll:
        outcome = _resolve_personal_combat_cast(
            caster,
            caster_leader,
            target,
            target_leader,
            tactic,
            state,
            rng,
            is_first_tactic=True,
            cast_slots_used={},
            cast_spells_attempted=set(),
            is_defensive=True,
        )

    assert outcome is None
    assert not mock_roll.called


def test_resolve_personal_combat_cast_kill_enemy_king_target_is_immune():
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 9, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD, is_king=True)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value)
    rng = ScriptedRandom([0.0])

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as mock_roll:
        outcome = _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
        )

    assert outcome is None
    assert not mock_roll.called


def test_resolve_personal_combat_cast_kill_enemy_undead_target_turns_berserk_instead_of_dying():
    # AK.OVR 0x7CC0: no "immunity" -- the cast roll is made, and a successful one against an Undead victim (which
    # cannot be killed) always turns it Berserk, without the coin toss.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 9, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.UNDEAD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value)
    rng = ScriptedRandom([0.0])

    observed_tempers = []

    def _record(a, b, rng, **kwargs):
        observed_tempers.append(a.temper)
        return EncounterCombatResult(winner="b", rounds=1)

    with patch(
        "ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True
    ) as mock_roll, patch("ak_engine.turn.challenge_execution.resolve_melee_duel", side_effect=_record):
        outcome = _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, ScriptedRandom([]), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
        )

    assert mock_roll.called
    assert observed_tempers == [Temper.BERSERK]
    assert outcome == "a"  # the caster survives the retaliation


def test_resolve_personal_combat_cast_kill_enemy_halving_is_a_coin_toss_after_the_cast_roll():
    # AK.OVR 0x7CC0: the cast roll itself is not halved; the spell's own coin toss is.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 9, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=2))
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value)
    rng = ScriptedRandom([0.9])

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True) as mock_roll, patch(
        "ak_engine.turn.challenge_execution.kill_enemy_backfires", return_value=False
    ) as mock_coin:
        _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
        )

    assert "success_chance_multiplier" not in mock_roll.call_args.kwargs
    assert mock_coin.call_args.kwargs == {"target_is_unkillable": False}


def test_resolve_personal_combat_cast_kill_enemy_success_kills_the_target():
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 9, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value)
    rng = ScriptedRandom([0.0])

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch("ak_engine.turn.challenge_execution.kill_enemy_backfires", return_value=False):
        outcome = _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
        )

    assert outcome == "a"


def test_resolve_personal_combat_cast_kill_enemy_hidden_tattoos_wards_the_target():
    state = _base_state()
    state.kingdoms[2].discoveries.add(Discovery.HIDDEN_TATTOOS)
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 9, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value)
    rng = ScriptedRandom([0.0])

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch("ak_engine.turn.challenge_execution.kill_enemy_backfires", return_value=False):
        outcome = _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
        )

    assert outcome is None  # warded -- survives, combat continues


def test_resolve_personal_combat_cast_kill_enemy_backfire_berserk_retaliation_kills_the_caster():
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 0, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value)
    rng = ScriptedRandom([0.99])
    original_temper = target.temper
    observed_tempers = []

    def _record_and_resolve(a, b, rng, **kwargs):
        observed_tempers.append(a.temper)
        return EncounterCombatResult(winner="a", rounds=1)

    # Phase 1042 bug fix regression: `resolve_melee_duel()` now mutates the
    # real `target` Combatant in place (temporarily set to Berserk, restored
    # right after) instead of a disconnected `dataclasses.replace()` copy --
    # the Berserk temper must be observed *during* the call (hence the
    # side_effect capture below), since it's gone again by the time this
    # test inspects `target`/`call_args` afterward.
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch("ak_engine.turn.challenge_execution.kill_enemy_backfires", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", side_effect=_record_and_resolve
    ) as mock_melee:
        outcome = _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
        )

    # the retaliator (the designated target) is passed first -- "a" means it won.
    assert observed_tempers == [Temper.BERSERK]
    assert mock_melee.call_args[0][0] is target  # the real object, not a disconnected copy
    assert target.temper == original_temper  # restored once the duel concludes
    assert outcome == "b"


def test_resolve_personal_combat_cast_kill_enemy_retaliator_gets_25_percent_more_hit_points_unless_already_berserk():
    # AK.OVR 0x7CC0 (emulated): a victim that is not Berserk gains 25% hit points (rounded half up) when it
    # turns on its caster; a victim that is already Berserk keeps its hit points.
    for original_temper, expected in ((Temper.CAUTIOUS, 25), (Temper.BERSERK, 20)):
        state = _base_state()
        caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 0, 9))
        target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
        state.add_leader(caster_leader)
        state.add_leader(target_leader)
        caster = _leader_combatant(caster_leader, state)
        target = _leader_combatant(target_leader, state)
        target.temper = original_temper
        target.hit_points = 20
        observed = []

        def _record(a, b, rng, **kwargs):
            observed.append(a.hit_points)
            return EncounterCombatResult(winner="b", rounds=1)

        with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch("ak_engine.turn.challenge_execution.kill_enemy_backfires", return_value=True), patch("ak_engine.turn.challenge_execution.resolve_melee_duel", side_effect=_record):
            _resolve_personal_combat_cast(
                caster, caster_leader, target, target_leader, SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value), state,
                ScriptedRandom([0.99]), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
            )
        assert observed == [expected]


def test_resolve_personal_combat_cast_kill_enemy_backfire_berserk_retaliation_the_caster_survives():
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 0, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value)
    rng = ScriptedRandom([0.99])

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch("ak_engine.turn.challenge_execution.kill_enemy_backfires", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner="b", rounds=1)
    ):
        outcome = _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
        )

    assert outcome == "a"


def test_resolve_personal_combat_cast_kill_enemy_retaliation_threads_skip_temper_setup_and_reports_melee_swings():
    # Phase 1042 bug fix: the retaliation duel used to call
    # resolve_melee_duel() with no skip_temper_setup at all (always
    # re-applying the encounter's one-time Temper/Ability bonus, even
    # when an earlier round in the same encounter already applied it)
    # and never reported its own melee swings back to the caller's own
    # accumulator -- so neither Melee XP crediting nor the turn
    # report's own narration ever saw them.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 0, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value)
    rng = ScriptedRandom([0.99])
    swing = MeleeSwing(attacker="a", hit=True, damage=4, weapon_proc=False, weapon_proc_hit_points=0)
    melee_swings: list[MeleeSwing] = []
    setup_box = [True]  # an earlier round in this same encounter already applied the bonus

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch("ak_engine.turn.challenge_execution.kill_enemy_backfires", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel",
        return_value=EncounterCombatResult(winner="b", rounds=1, melee_swings=(swing,)),
    ) as mock_melee:
        outcome = _resolve_personal_combat_cast(
            caster,
            caster_leader,
            target,
            target_leader,
            tactic,
            state,
            rng,
            is_first_tactic=True,
            cast_slots_used={},
            cast_spells_attempted=set(),
            melee_setup_done=setup_box,
            melee_swings=melee_swings,
        )

    assert mock_melee.call_args.kwargs["skip_temper_setup"] is True
    # the victim's blows are the target's ("b") in the encounter's own convention, and told after the cast
    assert melee_swings == [dataclasses.replace(swing, attacker="b", follows_cast=True)]
    assert setup_box == [True]
    assert outcome == "a"


def test_execute_challenge_cast_kill_enemy_kills_via_a_successful_roll():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 9, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))
    request = _cast_request(2, Spell.KILL_ENEMY)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.kill_enemy_backfires", return_value=False
    ):
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.0, 0.5, 0.5]))

    assert result.winner_leader_id == 1
    assert result.loser_killed is True
    assert 2 not in state.leaders


def test_resolve_personal_combat_cast_records_a_fizzle_on_a_failed_roll():
    # Phase 858: SBUNGLE.X's own real "personal-combat Cast that just
    # fizzles" trigger -- `resolve_personal_combat_spell_cast()` (real,
    # sourced "30% + 15%/level" roll) failing with no other precondition
    # involved. Skill 0 gives a flat 30% chance; a scripted 0.9 roll fails.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 0, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.CHARM.value)
    rng = ScriptedRandom([0.9])
    fizzled: list[tuple[str, Spell]] = []

    outcome = _resolve_personal_combat_cast(
        caster,
        caster_leader,
        target,
        target_leader,
        tactic,
        state,
        rng,
        is_first_tactic=True,
        cast_slots_used={},
        cast_spells_attempted=set(),
        fizzled_spells=fizzled,
    )

    assert outcome is None
    assert fizzled == [("A", Spell.CHARM)]


def test_resolve_personal_combat_cast_fizzle_defaults_to_none_without_a_list():
    # every pre-Phase-858 caller omits fizzled_spells entirely -- must
    # stay a safe no-op, not a crash.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 0, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.CHARM.value)
    rng = ScriptedRandom([0.9])

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome is None


def test_resolve_personal_combat_cast_charm_with_enhanced_ability_transfers_item():
    # Phase 529: AKGEN_reverse_engineering_report (3).md SS9.2 -- Enhanced
    # Charm's item transfer applies to Personal-Combat Charm too.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9))
    caster_leader.advanced_abilities.add(AdvancedAbility.ENHANCED_CHARM)
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    first_item = state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=2)
    state.add_item(Treasure.WAND_FIREBALL, owner_leader_id=2)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.CHARM.value)
    rng = ScriptedRandom([0.1])

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome == "fled"
    assert state.items[first_item.item_id].owner_leader_id == 1
    assert state.items_held_by(2) == [state.items[first_item.item_id + 1]]


def test_resolve_personal_combat_cast_charm_blocked_target_never_transfers_item_even_with_enhanced_ability():
    state = _base_state()
    state.kingdoms[2].discoveries.add(Discovery.ANALYTICAL_PSYCHOLOGY)
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9))
    caster_leader.advanced_abilities.add(AdvancedAbility.ENHANCED_CHARM)
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    item = state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=2)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.CHARM.value)
    rng = ScriptedRandom([0.1])

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome is None
    assert state.items[item.item_id].owner_leader_id == 2  # untouched


def test_resolve_personal_combat_cast_fireball_blocked_by_anti_elemental_amulet():
    # Phase 531: AKGEN_reverse_engineering_report (4).md SS8 -- the Orb
    # of Elemental Stability personally blocks Fireball.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 5, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    state.add_item(Treasure.AMULET_ANTI_ELEMENTAL, owner_leader_id=2)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    starting_hit_points = target.hit_points
    tactic = SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)
    rng = ScriptedRandom([0.1])

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome is None
    assert target.hit_points == starting_hit_points  # negated -- no damage at all


def test_resolve_personal_combat_cast_psychic_blast_blocked_by_anti_psychic_amulet():
    # Both AKGEN_reverse_engineering_report (3).md SS3.4 and (4).md SS8
    # name Psychic Blast specifically as negated by the Helm of Psychic
    # Dampening -- the one amulet case that survived the Phase 531
    # rework unchanged.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    state.add_item(Treasure.AMULET_ANTI_PSYCHIC, owner_leader_id=2)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    starting_bonus = caster.bonus_unanswered_attacks
    tactic = SearchTactic(Maneuver.CAST, Spell.PSYCHIC_BLAST.value)
    rng = ScriptedRandom([0.1])

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome is None
    assert caster.bonus_unanswered_attacks == starting_bonus


def test_resolve_personal_combat_cast_hand_of_death_blocked_by_anti_necromancy_amulet():
    # Proves the single Phase 531 checkpoint also covers Hand of Death,
    # the True Cross's own second blocked spell (alongside Kill_Enemy).
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 5, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    state.add_item(Treasure.AMULET_ANTI_NECROMANCY, owner_leader_id=2)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    starting_hit_points = target.hit_points
    tactic = SearchTactic(Maneuver.CAST, Spell.HAND_OF_DEATH.value)
    rng = ScriptedRandom([0.1])

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome is None
    assert target.hit_points == starting_hit_points


def test_resolve_personal_combat_cast_necro_mage_target_resists_the_successful_spell():
    # Phase 666: Office.NECRO_MAGE's own Imp familiar -- "25% magic
    # resistance, meaning that 25% of the spells cast against <2 will
    # fail." No amulet involved -- the resistance roll alone negates it.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 5, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    target_leader.merit_tally.necromancy_spell_casts = 20  # meets OFFICE_MIN_POINTS[Office.NECRO_MAGE]
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    starting_hit_points = target.hit_points
    tactic = SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)
    rng = ScriptedRandom([0.1, 0.1])  # [0] cast succeeds, [1] under the 25% resistance chance

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome is None
    assert target.hit_points == starting_hit_points  # resisted -- no damage at all


def test_resolve_personal_combat_cast_necro_mage_target_does_not_always_resist():
    # Same setup, but the resistance roll misses -- the spell lands normally.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 5, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    target_leader.merit_tally.necromancy_spell_casts = 20
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    starting_hit_points = target.hit_points
    tactic = SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)
    rng = ScriptedRandom([0.1, 0.99, 0.5])  # [0] cast succeeds, [1] over the 25% resistance chance, [2] damage roll

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome is None  # Fireball's own effect doesn't end the encounter outright
    assert target.hit_points < starting_hit_points  # not resisted -- damage landed


def test_resolve_personal_combat_cast_no_necro_mage_title_never_consumes_a_resistance_roll():
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 5, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)
    # [0] cast-success roll, [1] Fireball's own damage roll -- no 3rd
    # value: a non-titleholder never reaches the resistance roll at all,
    # confirmed by ScriptedRandom raising IndexError if it tried to.
    rng = ScriptedRandom([0.1, 0.5])

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome is None


def test_resolve_personal_combat_cast_control_undead_not_blocked_by_anti_necromancy_amulet():
    # Phase 531's own correction, made concrete: the True Cross blocks
    # only Kill_Enemy/Hand_of_Death, not every Necromancy spell -- Control
    # Undead (also Necromancy) still succeeds against the same amulet that
    # would have blocked it under Phase 530's blanket-school approach.
    # Proves the checkpoint's placement (right after the succeeded roll,
    # before Control Undead's own early-return branch) doesn't accidentally
    # over-block spells the real amulet leaves alone.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 5, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.UNDEAD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    state.add_item(Treasure.AMULET_ANTI_NECROMANCY, owner_leader_id=2)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.CONTROL_UNDEAD.value)
    rng = ScriptedRandom([0.1])

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome == "a"  # succeeds -- not in the True Cross's blocked set


def test_resolve_personal_combat_cast_invisibility_not_blocked_by_target_anti_magic_amulet():
    # Phase 531: Invisibility is self-only (never reads/writes target) --
    # excluded from the immunity check regardless. (The Anti-Illusion
    # Amulet -- Crystal of True Seeing -- isn't even in AMULET_BLOCKED_
    # SPELLS yet; its own, structurally different mechanic is deferred to
    # Phase 532.)
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ILLUSION, 5, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    state.add_item(Treasure.AMULET_ANTI_ILLUSION, owner_leader_id=2)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.INVISIBILITY.value)
    rng = ScriptedRandom([0.1])

    outcome = _resolve_personal_combat_cast(
        caster, caster_leader, target, target_leader, tactic, state, rng, is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
    )

    assert outcome is None
    assert caster.is_invisible is True  # self-buff still applies


def test_execute_challenge_cast_augur_combat_not_blocked_by_target_anti_magic_amulet():
    # Phase 531: Augur_Combat is self-only -- excluded from the immunity
    # check even when the target holds the matching Anti-Psychic Amulet.
    state = _base_state()
    caster = LeaderState(
        1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9), temper=Temper.CAUTIOUS
    )
    state.add_leader(caster)
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    state.add_item(Treasure.AMULET_ANTI_PSYCHIC, owner_leader_id=2)
    request = _cast_request(2, Spell.AUGUR_COMBAT)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner="b", rounds=1)
    ), patch("ak_engine.turn.challenge_execution.augur_combat_win_estimate", return_value=0.0):
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5, 0.5]))

    assert result.fled is True


def test_execute_challenge_cast_control_undead_success_kills_undead_target():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.UNDEAD))
    request = _cast_request(2, Spell.CONTROL_UNDEAD)

    result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.1, 0.5, 0.5]))

    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2
    assert result.loser_killed is True


def test_execute_challenge_cast_control_undead_ineligible_target_consumes_no_roll():
    # Target isn't Undead -- the same leader-only "else" branch `turn/
    # search_execution.py` already uses, re-derived here.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.GOOD))
    request = _cast_request(2, Spell.CONTROL_UNDEAD, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as mock_roll, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    assert not mock_roll.called
    assert mock_melee.called
    assert result.winner_leader_id == 1


def test_execute_challenge_cast_control_undead_without_ability_anti_holy_target_stays_ineligible():
    # Phase 502: AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS -- without the
    # ability, an Anti-Holy (not Undead) target is still ineligible.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.ANTI_HOLY))
    request = _cast_request(2, Spell.CONTROL_UNDEAD, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as mock_roll, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    assert not mock_roll.called
    assert mock_melee.called


def test_execute_challenge_cast_control_undead_enhanced_ability_makes_anti_holy_target_eligible():
    # Phase 502: with the ability, an Anti-Holy target becomes eligible;
    # forcing the resist chance to zero lets a successful cast neutralize
    # it exactly like an ordinary Undead target.
    state = _base_state()
    caster = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 5, 9))
    caster.advanced_abilities.add(AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS)
    state.add_leader(caster)
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.ANTI_HOLY))
    request = _cast_request(2, Spell.CONTROL_UNDEAD)

    with patch("ak_engine.turn.challenge_execution.control_undead_anti_holy_resist_chance", return_value=0.0):
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.1, 0.9, 0.5, 0.5]))

    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2
    assert result.loser_killed is True


def test_execute_challenge_cast_control_undead_anti_holy_resist_roll_blocks_neutralization():
    # Phase 502: forcing the resist chance to certainty makes an
    # otherwise successful cast fall through to ordinary Melee instead.
    state = _base_state()
    caster = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 5, 9))
    caster.advanced_abilities.add(AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS)
    state.add_leader(caster)
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.ANTI_HOLY))
    request = _cast_request(2, Spell.CONTROL_UNDEAD, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.control_undead_anti_holy_resist_chance", return_value=1.0), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.1, 0.5, 0.5, 0.5]))

    assert mock_melee.called


def test_execute_challenge_cast_holy_symbol_enhanced_grants_bonus_damage_against_evil_target():
    # Phase 497: AdvancedAbility.ENHANCED_HOLY_SYMBOL -- "the Holy Symbol
    # spell now has the same effect against opponents who have an Evil
    # alignment as it does against Undead creatures."
    state = _base_state()
    caster = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.WHITE, 2, 9))
    caster.advanced_abilities.add(AdvancedAbility.ENHANCED_HOLY_SYMBOL)
    state.add_leader(caster)
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.EVIL))
    request = _cast_request(2, Spell.HOLY_SYMBOL)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_holy_symbol_undead_damage", return_value=999
    ):
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2
    assert result.loser_killed is True


def test_execute_challenge_cast_holy_symbol_without_enhancement_no_bonus_against_evil_target():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.WHITE, 2, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.EVIL))
    request = _cast_request(2, Spell.HOLY_SYMBOL, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_holy_symbol_undead_damage", return_value=999
    ) as mock_damage, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert not mock_damage.called
    assert mock_melee.called


def test_execute_challenge_cast_fireball_kills_via_damage():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.FIREBALL)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_fireball_damage", return_value=99
    ):
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2
    assert result.loser_killed is True


def test_execute_challenge_cast_fireball_target_kingdom_holding_asbestos_clothing_reaches_the_damage_roll():
    # Phase 882: Discovery.ASBESTOS_CLOTHING -- "the damage caused will
    # be reduced by 67%" for a target whose own Kingdom holds it.
    # return_value=99 kills the target outright (matching the existing
    # test_execute_challenge_cast_fireball_kills_via_damage precedent)
    # so the encounter ends right after Fireball, with no further rng
    # draws needed for a fall-through to Melee.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    state.kingdoms[2].discoveries.add(Discovery.ASBESTOS_CLOTHING)
    request = _cast_request(2, Spell.FIREBALL)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_fireball_damage", return_value=99
    ) as mock_damage:
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_damage.call_args.kwargs["target_has_asbestos_clothing"] is True


def test_execute_challenge_cast_fireball_target_kingdom_without_asbestos_clothing_is_full_damage():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.FIREBALL)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_fireball_damage", return_value=99
    ) as mock_damage:
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_damage.call_args.kwargs["target_has_asbestos_clothing"] is False


def test_execute_challenge_cast_words_of_healing_heals_the_caster():
    # Bug fix: the caster never takes any damage before Heal resolves in
    # this plan (CAST(HEAL) is the first tactic), so `caster_combatant.
    # hit_points == CHARACTER_HIT_POINTS` held trivially either way --
    # a dropped `words_of_healing_heal()` call would leave the caster at
    # exactly the same already-full value. Verified concretely: with
    # the real `words_of_healing_heal()` call deleted from challenge_
    # execution.py's own Spell.HEAL branch, this assertion still passed.
    # Fixed to assert the real dispatch instead: words_of_healing_heal()
    # (already unit-tested on its own in test_encounter.py) must be
    # called once, with the real caster combatant that goes on to fight
    # the Melee duel, and the real CHARACTER_HIT_POINTS ceiling.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.WHITE, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 9, 9)))
    request = _cast_request(2, Spell.HEAL, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee, patch("ak_engine.turn.challenge_execution.words_of_healing_heal") as mock_heal:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    mock_heal.assert_called_once()
    healed_combatant, max_hit_points = mock_heal.call_args[0]
    assert healed_combatant is mock_melee.call_args[0][0]  # the real caster, not a disconnected object
    assert max_hit_points == CHARACTER_HIT_POINTS


def test_execute_challenge_cast_words_of_healing_level_gate_blocks_low_white_skill():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.WHITE, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 9, 9)))
    request = _cast_request(2, Spell.HEAL, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as mock_roll, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    assert not mock_roll.called
    assert mock_melee.called


# -- Phase 761: the same skill-5+ gate for Gate Demon/Lava Pool/Augur Combat ---


def test_execute_challenge_cast_gate_demon_level_gate_blocks_low_necromancy_skill():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 9, 9)))
    request = _cast_request(2, Spell.GATE_DEMON, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as mock_roll, patch(
        "ak_engine.turn.challenge_execution.roll_gate_demon_type"
    ) as mock_demon_type, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    assert not mock_roll.called
    assert not mock_demon_type.called
    assert mock_melee.called


def test_execute_challenge_cast_lava_pool_level_gate_blocks_low_elemental_skill():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 9, 9)))
    request = _cast_request(2, Spell.LAVA_POOL, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as mock_roll, patch(
        "ak_engine.turn.challenge_execution.resolve_lava_pool_escape"
    ) as mock_escape, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    assert not mock_roll.called
    assert not mock_escape.called
    assert mock_melee.called


def test_execute_challenge_cast_augur_combat_level_gate_blocks_low_psychic_skill():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 9, 9)))
    request = _cast_request(2, Spell.AUGUR_COMBAT, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as mock_roll, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    assert not mock_roll.called
    assert mock_melee.called


def test_execute_challenge_cast_hand_of_death_channel_win_kills_target():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.HAND_OF_DEATH)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_hand_of_death_channel"
    ) as mock_channel:
        mock_channel.return_value = EncounterCombatResult(winner="a", rounds=3)
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2


def test_execute_challenge_cast_hand_of_death_victims_lethal_counter_attack_wins():
    # Phase 1050 bug fix: resolve_hand_of_death_channel() can now return
    # winner="b" (the victim's own disrupting counter-attack was itself
    # lethal to the caster) -- this dispatcher used to only ever check
    # `is not None` and unconditionally report "a" (the caster) as the
    # winner whenever the channel's own result wasn't None, which used
    # to be correct only because "b" was previously unreachable.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.HAND_OF_DEATH)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_hand_of_death_channel"
    ) as mock_channel:
        mock_channel.return_value = EncounterCombatResult(winner="b", rounds=3)
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert result.winner_leader_id == 2
    assert result.loser_leader_id == 1


def _run_hand_of_death_challenge(channel_result, *, target_alignment=None, melee_winner="a"):
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9)))
    target_kwargs = {} if target_alignment is None else {"alignment": target_alignment}
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, **target_kwargs))
    request = _cast_request(2, Spell.HAND_OF_DEATH, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_hand_of_death_channel"
    ) as mock_channel, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_channel.return_value = channel_result
        mock_melee.return_value = EncounterCombatResult(winner=melee_winner, rounds=1)
        return execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))  # + the school experience


def test_execute_challenge_hand_of_death_records_a_winning_channel():
    # 2026-11-21: no Hand of Death channel used to reach the encounter report.
    result = _run_hand_of_death_challenge(EncounterCombatResult(winner="a", rounds=2, squeeze_hits=(2, 3)))

    assert result.hand_of_death_channels == (("A", "B", (2, 3), 0, "won", ()),)


def test_execute_challenge_hand_of_death_records_an_interrupted_channel():
    result = _run_hand_of_death_challenge(
        EncounterCombatResult(winner=None, rounds=2, squeeze_hits=(2,), interrupt_damage=4)
    )

    assert result.hand_of_death_channels == (("A", "B", (2,), 4, "interrupted", ()),)


def test_execute_challenge_hand_of_death_records_a_lethal_counter_attack():
    result = _run_hand_of_death_challenge(
        EncounterCombatResult(winner="b", rounds=2, squeeze_hits=(2,)), melee_winner="b"
    )

    assert result.hand_of_death_channels == (("A", "B", (2,), 0, "caster_killed", ()),)


def test_execute_challenge_hand_of_death_records_an_immune_target():
    result = _run_hand_of_death_challenge(
        EncounterCombatResult(winner=None, rounds=0), target_alignment=Alignment.UNDEAD
    )

    assert result.hand_of_death_channels == (("A", "B", (), None, "immune", ()),)


def test_execute_challenge_cast_hand_of_death_enhanced_ability_overrides_the_immune_flag():
    # Phase 500: AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS -- "'Hand of
    # Death' now works against all creatures." Without the ability, an
    # Undead target is immune; with it, the channel proceeds anyway.
    state = _base_state()
    caster = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9))
    caster.advanced_abilities.add(AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS)
    state.add_leader(caster)
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.UNDEAD))
    request = _cast_request(2, Spell.HAND_OF_DEATH)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_hand_of_death_channel"
    ) as mock_channel:
        mock_channel.return_value = EncounterCombatResult(winner="a", rounds=3)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_channel.call_args.kwargs["target_is_immune"] is False


def test_execute_challenge_cast_hand_of_death_target_kingdom_holding_artificial_organs_reaches_the_channel():
    # Phase 884: Discovery.ARTIFICIAL_ORGANS -- "no damage is caused"
    # for a target whose own Kingdom holds it. A decisive winner="a"
    # mock result ends the encounter immediately -- matches the
    # established "return_value=99"/decisive-winner precedent (Phase
    # 882) needed so no further RNG draws are required past an empty
    # ScriptedRandom.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    state.kingdoms[2].discoveries.add(Discovery.ARTIFICIAL_ORGANS)
    request = _cast_request(2, Spell.HAND_OF_DEATH)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_hand_of_death_channel"
    ) as mock_channel:
        mock_channel.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_channel.call_args.kwargs["target_has_artificial_organs"] is True


def test_execute_challenge_cast_hand_of_death_target_kingdom_without_artificial_organs_is_unaffected():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.HAND_OF_DEATH)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_hand_of_death_channel"
    ) as mock_channel:
        mock_channel.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_channel.call_args.kwargs["target_has_artificial_organs"] is False


def test_execute_challenge_cast_hand_of_death_blocks_a_non_immune_target_from_cast_and_archery():
    # Phase 887: Hand of Death's own baseline "victim cannot cast spells
    # nor shoot with a bow" restriction -- word for word identical to
    # Spiritwrack's own already-wired victim effect -- was never threaded
    # into either real call site (flagged at Phase 884). The target
    # Combatant passed to the (mocked) channel is the same object the
    # real function already mutated one line earlier.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.HAND_OF_DEATH)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_hand_of_death_channel"
    ) as mock_channel:
        mock_channel.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    target_combatant = mock_channel.call_args.args[1]
    assert target_combatant.blocked_from_cast is True
    assert target_combatant.blocked_from_archery is True


def test_execute_challenge_cast_hand_of_death_does_not_block_an_immune_target():
    # An Undead target (immune to the squeeze itself, no Enhanced Combat
    # NE Spells) is equally immune to the baseline block -- the exact
    # same target_is_immune value gates both effects.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.UNDEAD))
    request = _cast_request(2, Spell.HAND_OF_DEATH)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_hand_of_death_channel"
    ) as mock_channel:
        mock_channel.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    target_combatant = mock_channel.call_args.args[1]
    assert target_combatant.blocked_from_cast is False
    assert target_combatant.blocked_from_archery is False


def test_execute_challenge_cast_hand_of_death_enhanced_ability_still_blocks_an_undead_target():
    # AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS overrides target_is_immune
    # to False for an Undead target -- the baseline block follows suit.
    state = _base_state()
    caster = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9))
    caster.advanced_abilities.add(AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS)
    state.add_leader(caster)
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.UNDEAD))
    request = _cast_request(2, Spell.HAND_OF_DEATH)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_hand_of_death_channel"
    ) as mock_channel:
        mock_channel.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    target_combatant = mock_channel.call_args.args[1]
    assert target_combatant.blocked_from_cast is True
    assert target_combatant.blocked_from_archery is True


def test_execute_challenge_cast_hand_of_death_artificial_organs_blocks_cast_only():
    # Phase 889: Discovery.ARTIFICIAL_ORGANS's own second real clause --
    # "No damage is caused to the target, and archery can be used (but
    # not spells.)" -- relaxes only the archery half of the baseline
    # block for a target whose own Kingdom holds it.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    state.kingdoms[2].discoveries.add(Discovery.ARTIFICIAL_ORGANS)
    request = _cast_request(2, Spell.HAND_OF_DEATH)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_hand_of_death_channel"
    ) as mock_channel:
        mock_channel.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    target_combatant = mock_channel.call_args.args[1]
    assert target_combatant.blocked_from_cast is True
    assert target_combatant.blocked_from_archery is False


def test_execute_challenge_cast_mirror_image_caster_wins():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ILLUSION, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.MIRROR_IMAGE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_mirror_image_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=2)
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert result.winner_leader_id == 1


def test_execute_challenge_cast_mirror_image_caster_passes_own_detect_illusions_as_caster_bonus():
    # Phase 494: unlike turn/search_execution.py's own Search encounter
    # (always leader-vs-monster), a Challenge is leader-vs-leader -- both
    # sides can independently hold Detect Illusions, checked against
    # their own real LeaderState directly.
    state = _base_state()
    caster = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ILLUSION, 4, 9))
    caster.advanced_abilities.add(AdvancedAbility.DETECT_ILLUSIONS_TALENT)
    state.add_leader(caster)
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.MIRROR_IMAGE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_mirror_image_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_duel.call_args.kwargs["caster_has_detect_illusions"] is True
    assert mock_duel.call_args.kwargs["opponent_has_detect_illusions"] is False


def test_execute_challenge_cast_mirror_image_target_passes_own_detect_illusions_as_opponent_bonus():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ILLUSION, 4, 9)))
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    target.advanced_abilities.add(AdvancedAbility.DETECT_ILLUSIONS_TALENT)
    state.add_leader(target)
    request = _cast_request(2, Spell.MIRROR_IMAGE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_mirror_image_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_duel.call_args.kwargs["opponent_has_detect_illusions"] is True
    assert mock_duel.call_args.kwargs["caster_has_detect_illusions"] is False


def test_execute_challenge_cast_illusory_hero_caster_passes_own_detect_illusions_as_caster_bonus():
    state = _base_state()
    caster = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ILLUSION, 5, 9))
    caster.advanced_abilities.add(AdvancedAbility.DETECT_ILLUSIONS_TALENT)
    state.add_leader(caster)
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, None, "Hero", FIELD))
    request = _cast_request(2, Spell.ILLUS_HERO)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_illusory_hero_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_duel.call_args.kwargs["caster_has_detect_illusions"] is True
    assert mock_duel.call_args.kwargs["opponent_has_detect_illusions"] is False


def test_execute_challenge_cast_illusory_hero_target_passes_own_detect_illusions_as_opponent_bonus():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ILLUSION, 5, 9)))
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    target.advanced_abilities.add(AdvancedAbility.DETECT_ILLUSIONS_TALENT)
    state.add_leader(target)
    state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, None, "Hero", FIELD))
    request = _cast_request(2, Spell.ILLUS_HERO)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_illusory_hero_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_duel.call_args.kwargs["opponent_has_detect_illusions"] is True
    assert mock_duel.call_args.kwargs["caster_has_detect_illusions"] is False


def test_execute_challenge_cast_illusory_hero_turns_on_master_by_comparing_the_hero_with_the_opponent():
    # AK.OVR 0x3E0D: after beating the opponent the illusory hero turns on its master only if its alignment is more
    # than 3 ordinal positions from the *opponent's* -- the caster's own alignment plays no part.
    for hero_alignment, opponent_alignment, expected in (
        (Alignment.EVIL, Alignment.GOOD, True),
        (Alignment.EVIL, Alignment.NEUTRAL, False),
        (Alignment.GOOD, Alignment.UNDEAD, True),
    ):
        state = _base_state()
        state.add_leader(
            LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ILLUSION, 5, 9), alignment=Alignment.EVIL)
        )
        state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=opponent_alignment))
        state.add_leader(LeaderState(VALHALLA_VISITOR_LEADER_ID, None, "Hero", FIELD, alignment=hero_alignment))
        request = _cast_request(2, Spell.ILLUS_HERO)

        with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
            "ak_engine.turn.challenge_execution.resolve_illusory_hero_duel"
        ) as mock_duel:
            mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
            execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

        assert mock_duel.call_args.kwargs["turns_on_master"] is expected, (hero_alignment, opponent_alignment)


def test_execute_challenge_cast_invisibility_target_with_witchsight_is_unaffected():
    # Phase 496: AdvancedAbility.WITCHSIGHT_TALENT -- "the Necromancer can
    # still see his opponent and is unaffected by the spell" -- the
    # caster becomes invisible, but the *target* (whoever has to keep
    # fighting them) needs Witchsight to be unaffected.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    target.advanced_abilities.add(AdvancedAbility.WITCHSIGHT_TALENT)
    state.add_leader(target)
    request = _cast_request(2, Spell.INVISIBILITY, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    caster_combatant = mock_melee.call_args[0][0]
    assert caster_combatant.defensive_hit_multiplier == 1.0
    assert caster_combatant.is_invisible is True


def test_execute_challenge_cast_invisibility_target_without_witchsight_is_halved():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.INVISIBILITY, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    caster_combatant = mock_melee.call_args[0][0]
    assert caster_combatant.defensive_hit_multiplier == 0.5


def test_execute_challenge_cast_invisibility_target_kingdom_holding_infrared_goggles_is_only_reduced_to_20_percent():
    # Phase 881: Discovery.INFRARED_GOGGLES -- a weaker, partial
    # carve-out (20% reduction, not a full bypass) for whoever's
    # fighting the invisible caster, when that character's own Kingdom
    # holds the Discovery.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    state.kingdoms[2].discoveries.add(Discovery.INFRARED_GOGGLES)
    request = _cast_request(2, Spell.INVISIBILITY, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    caster_combatant = mock_melee.call_args[0][0]
    assert caster_combatant.defensive_hit_multiplier == 0.8
    assert caster_combatant.is_invisible is True


def test_execute_challenge_cast_invisibility_target_holding_crystal_of_true_seeing_is_unaffected():
    # Phase 532: AKGEN_reverse_engineering_report (4).md SS8 point 3 --
    # the Crystal of True Seeing (AMULET_ANTI_ILLUSION) lets its holder
    # see through Invisibility, same shape as Witchsight above but via
    # item possession rather than an Advanced Ability.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    state.add_item(Treasure.AMULET_ANTI_ILLUSION, owner_leader_id=2)
    request = _cast_request(2, Spell.INVISIBILITY, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    caster_combatant = mock_melee.call_args[0][0]
    assert caster_combatant.defensive_hit_multiplier == 1.0
    assert caster_combatant.is_invisible is True


def test_execute_challenge_cast_gate_demon_summons_and_the_demon_wins():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.GOOD))
    request = _cast_request(2, Spell.GATE_DEMON)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_gate_demon_type", return_value=Monster.SUCCUBUS
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5, 0.5]))

    assert result.winner_leader_id == 1
    demon_combatant = mock_melee.call_args[0][0]
    assert demon_combatant.name  # a real, named monster Combatant was summoned
    # Phase 682: Succubus is in HAND_OF_DEATH_ANTI_HOLY_MONSTERS -- the
    # summoned demon should carry the flag Holy Sword's vs-Undead bonus needs.
    assert demon_combatant.is_undead_or_anti_holy is True


def test_execute_challenge_gate_demon_is_drawn_among_the_species_alive_in_the_world():
    from ak_engine.models.feature import Feature, FeatureType

    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.GOOD))
    state.add_feature(Feature(feature_id=1, coord=FIELD, kind=FeatureType.CAVERN, guardian_monster=Monster.IMP))
    state.add_feature(Feature(feature_id=2, coord=FIELD, kind=FeatureType.CAVERN, guardian_monster=Monster.SUCCUBUS, looted=True))
    state.add_feature(Feature(feature_id=3, coord=FIELD, kind=FeatureType.CAVERN, guardian_monster=None))
    request = _cast_request(2, Spell.GATE_DEMON)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_gate_demon_type", return_value=Monster.IMP
    ) as roll, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5, 0.5]))

    # the Imp's place is untouched; the Succubus's has been sacked; the empty place holds nothing
    assert roll.call_args[0][2] == frozenset({Monster.IMP})


def _gate_demon_refusal_asked(alignment: Alignment) -> bool:
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=alignment))
    request = _cast_request(2, Spell.GATE_DEMON)
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_gate_demon_type", return_value=Monster.SUCCUBUS
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee, patch(
        "ak_engine.turn.challenge_execution.resolve_gate_demon_refusal", return_value=False
    ) as refusal:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5, 0.5]))
    return refusal.called


def test_gate_demon_may_refuse_only_an_evil_anti_holy_or_undead_opponent():
    # AK.OVR 0x916A: alignment ordinals 5..7 -- a Mechanical or Special opponent never makes the demon balk.
    assert _gate_demon_refusal_asked(Alignment.EVIL)
    assert _gate_demon_refusal_asked(Alignment.UNDEAD)
    assert not _gate_demon_refusal_asked(Alignment.GOOD)
    assert not _gate_demon_refusal_asked(Alignment.MECHANICAL)
    assert not _gate_demon_refusal_asked(Alignment.SPECIAL)


def test_execute_challenge_cast_gate_demon_duel_passes_skip_temper_setup_and_surfaces_its_swings():
    # Phase 1042 bug fix: the summoned demon's own duel used to call
    # resolve_melee_duel() with no skip_temper_setup at all (so it
    # always re-applied the encounter's one-time Temper/Ability bonus
    # a second time) and never extended its own melee swings into
    # ChallengeCombatOutcome.melee_swings, so neither Melee XP crediting
    # nor the turn report's own narration ever saw them.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.GOOD))
    request = _cast_request(2, Spell.GATE_DEMON)
    swing = MeleeSwing(attacker="a", hit=True, damage=5, weapon_proc=False, weapon_proc_hit_points=0)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_gate_demon_type", return_value=Monster.SUCCUBUS
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1, melee_swings=(swing,))
        # the surfaced swing now also credits Melee XP (add_experience()'s
        # own "1 + random() - random()" spread) -- two extra draws needed.
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5, 0.5, 0.5, 0.5]))

    # Gate Demon is the plan's own first and only tactic -- this is the
    # encounter's very first melee contact, so setup was not done yet.
    assert mock_melee.call_args.kwargs["skip_temper_setup"] is False
    assert swing in result.melee_swings


def test_execute_challenge_cast_psychic_blast_bonus_attacks_can_finish_the_target():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.PSYCHIC_BLAST)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_psychic_blast_stun_rounds", return_value=2
    ), patch("ak_engine.turn.challenge_execution.roll_melee_attack", return_value=99):
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5, 0.5, 0.5]))  # + the experience of the landed free swing

    assert result.winner_leader_id == 1
    assert result.loser_leader_id == 2


def test_execute_challenge_cast_psychic_blast_target_kingdom_holding_lead_lined_helmet_reaches_the_roll():
    # Phase 883: Discovery.LEAD_LINED_HELMET -- "the spell will allow
    # only 1-2 free attack rounds" for a target whose own Kingdom
    # holds it.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    state.kingdoms[2].discoveries.add(Discovery.LEAD_LINED_HELMET)
    request = _cast_request(2, Spell.PSYCHIC_BLAST)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_psychic_blast_stun_rounds", return_value=0
    ) as mock_stun, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_stun.call_args.kwargs["target_has_lead_lined_helmet"] is True


def test_execute_challenge_cast_psychic_blast_target_kingdom_without_lead_lined_helmet_uses_the_full_range():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 4, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.PSYCHIC_BLAST)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_psychic_blast_stun_rounds", return_value=0
    ) as mock_stun, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5]))

    assert mock_stun.call_args.kwargs["target_has_lead_lined_helmet"] is False


def test_augur_profile_for_leader_reads_schools_slots_enhancements_and_alignment():
    state = _base_state()
    leader = LeaderState(
        1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 3, 9), alignment=Alignment.UNDEAD
    )
    leader.advanced_abilities.add(AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS)
    state.add_leader(leader)

    profile = augur_profile_for_leader(state, leader, {Ability.NECROMANCY: 1}, {Spell.HAND_OF_DEATH})

    assert profile.school_levels[Ability.NECROMANCY] == 3
    assert profile.slots_used == {Ability.NECROMANCY: 1}
    assert profile.spells_used == frozenset({int(Spell.HAND_OF_DEATH)})
    assert profile.enhanced_necromancy_combat and not profile.enhanced_holy_symbol
    assert profile.is_hero and profile.undead and not profile.mechanical


def test_augur_profile_for_monster_side_uses_the_original_species_predicates():
    spectre = augur_profile_for_monster_side(Monster.SPECTRE)
    assert spectre.undead and spectre.ethereal and not spectre.is_hero
    golem = augur_profile_for_monster_side(Monster.GOLEM)
    assert golem.mechanical and golem.intelligence_tier == 0
    assert augur_profile_for_monster_side(Monster.IMP).demon
    assert not augur_profile_for_monster_side(Monster.IMP).ethereal  # the user's ruling adds Imp only to Hand of Death
    assert augur_profile_for_monster_side(Monster.GI_OCTOPUS).submarine


def test_augur_estimate_counts_the_casters_decisive_necromancy_against_an_undead_target():
    state = _base_state()
    caster_leader = LeaderState(
        1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9), temper=Temper.COWARDLY
    )
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.UNDEAD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    caster.hit_points = 1  # on melee alone the caster would be hopeless
    target.hit_points = 100

    estimate = _augur_estimate_for_cast(
        caster, caster_leader, target, target_leader, None, state, CombatRange.SPELL_RANGE, {}, set(), {}, set(), False
    )

    assert estimate >= 0.9  # (15 x 4 + 30)% guaranteed by Control Undead / Hand of Death against an Undead


def test_augur_combat_cast_first_shirks_and_flees_on_a_low_win_estimate():
    state = _base_state()
    caster_leader = LeaderState(
        1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9), temper=Temper.COWARDLY
    )
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.AUGUR_COMBAT.value)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee, patch("ak_engine.turn.challenge_execution.augur_combat_win_estimate", return_value=0.0):
        mock_melee.return_value = EncounterCombatResult(winner="b", rounds=1)
        outcome = _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, ScriptedRandom([]), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
        )

    assert outcome == "fled"


def test_augur_combat_cast_first_with_a_high_win_estimate_stays_and_fights():
    state = _base_state()
    caster_leader = LeaderState(
        1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9), temper=Temper.COWARDLY
    )
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.AUGUR_COMBAT.value)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.augur_combat_win_estimate", return_value=0.95
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        outcome = _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, ScriptedRandom([]), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set()
        )

    assert outcome is None
    assert not mock_melee.called  # the estimate is not a simulated duel


def test_augur_combat_cast_later_with_a_high_win_estimate_does_nothing():
    state = _base_state()
    caster_leader = LeaderState(
        1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9), temper=Temper.COWARDLY
    )
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.AUGUR_COMBAT.value)

    with patch("ak_engine.turn.challenge_execution.augur_combat_win_estimate", return_value=0.95):
        outcome = _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, ScriptedRandom([0.0]), is_first_tactic=False, cast_slots_used={}, cast_spells_attempted=set()
        )

    assert outcome is None  # a flee attempt would have succeeded on the 0.0 roll


def test_augur_combat_cast_later_flee_succeeds():
    # Phase 743: AUGUR_COMBAT_ACTS_AS_FLEE_WHEN_CAST_LATER, now wired via
    # this module's own real [5.6] Flee formula. Cowardly gives +30% on
    # top of the MonsterSpeed.MEDIUM 50% base ("... or other characters"),
    # so 0.79 (< 0.80) succeeds. resolve_personal_combat_spell_cast() is
    # never reached -- the "cast later" branch returns before any roll.
    state = _base_state()
    caster_leader = LeaderState(
        1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9), temper=Temper.COWARDLY
    )
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.AUGUR_COMBAT.value)

    with patch("ak_engine.turn.challenge_execution.augur_combat_win_estimate", return_value=0.0), patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as mock_roll:
        outcome = _resolve_personal_combat_cast(
            caster,
            caster_leader,
            target,
            target_leader,
            tactic,
            state,
            ScriptedRandom([0.79]),
            is_first_tactic=False,
            cast_slots_used={},
            cast_spells_attempted=set(),
        )

    assert outcome == "fled"
    assert not mock_roll.called


def test_augur_combat_cast_later_flee_fails_falls_through():
    state = _base_state()
    caster_leader = LeaderState(
        1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9), temper=Temper.BRAVE
    )
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.AUGUR_COMBAT.value)

    with patch("ak_engine.turn.challenge_execution.augur_combat_win_estimate", return_value=0.0), patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as mock_roll:
        outcome = _resolve_personal_combat_cast(
            caster,
            caster_leader,
            target,
            target_leader,
            tactic,
            state,
            ScriptedRandom([0.99]),
            is_first_tactic=False,
            cast_slots_used={},
            cast_spells_attempted=set(),
        )

    assert outcome is None
    assert not mock_roll.called


# -- Phase 292: the round-based range engine + real spell disruption ----


def _combatants(**overrides):
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, **overrides.pop("caster_kwargs", {}))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD, **overrides.pop("target_kwargs", {}))
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    return state, caster_leader, caster, target_leader, target


def test_close_to_advances_one_tier_at_a_time_and_never_widens():
    # Bug fix (2026-11-04): this test's own name always claimed "one
    # tier at a time," but its second assertion below used to encode
    # the actual (buggy) behavior instead -- a single call jumping
    # straight from Spell Range to Melee Range, two tiers at once. See
    # _close_to()'s own current docstring for the real RULES.AK [5.2]/
    # [5.3] sourcing ("closing the distance consumes a whole round").
    assert _close_to(CombatRange.BOW_RANGE, CombatRange.SPELL_RANGE) is CombatRange.BOW_RANGE
    assert _close_to(CombatRange.MELEE_RANGE, CombatRange.SPELL_RANGE) is CombatRange.BOW_RANGE
    assert _close_to(CombatRange.MELEE_RANGE, CombatRange.BOW_RANGE) is CombatRange.MELEE_RANGE
    assert _close_to(CombatRange.MELEE_RANGE, CombatRange.MELEE_RANGE) is CombatRange.MELEE_RANGE
    assert _close_to(CombatRange.SPELL_RANGE, CombatRange.MELEE_RANGE) is CombatRange.MELEE_RANGE  # never widens


def test_resolve_challenge_combat_last_melee_tactic_fights_atomically():
    # Every real caller and pre-Phase-292 test orders MELEE last -- that
    # exact shape must still resolve via the full atomic resolve_melee_
    # duel(), not the new one-round primitive.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel, patch(
        "ak_engine.turn.challenge_execution.resolve_one_melee_round"
    ) as mock_round:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([])
        )

    assert mock_duel.called
    assert not mock_round.called
    assert outcome.winner == "a"


def test_resolve_challenge_combat_non_last_melee_tactic_steps_one_round_then_falls_through():
    # A MELEE tactic followed by more tactics is the new plan shape --
    # only one round is fought, and (undecided) the walk continues,
    # eventually reaching the same exhausted-list atomic fallback.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.TALK)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner="b", rounds=1)
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([])
        )

    assert mock_round.called
    assert mock_duel.called  # the exhausted-list fallback still ran afterward
    assert outcome.winner == "b"


def test_resolve_challenge_combat_non_last_melee_tactic_ends_combat_on_a_decisive_round():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.TALK)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=EncounterCombatResult(winner="a", rounds=1))
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([])
        )

    assert outcome.winner == "a"
    assert not mock_duel.called  # a decisive round ends the encounter outright


def test_resolve_challenge_combat_shoot_ignored_once_at_melee_range():
    # [5.0]: "In the melee zone, only spells or hand-to-hand attacks" --
    # a SHOOT tactic ordered after range has already closed to MELEE_
    # RANGE is a pure no-op, never reaching resolve_fire_arrow_duel.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.SHOOT)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_fire_arrow_duel"
    ) as mock_shoot, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert not mock_shoot.called
    assert mock_duel.called  # falls through to the atomic fallback afterward


def test_resolve_challenge_combat_cast_at_melee_range_disrupted_by_a_landed_hit_never_attempts_the_cast():
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.WHITE, 5, 9)}
    )
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.CAST, Spell.HEAL.value)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=True, damage=5),
    ) as mock_swing, patch(
        "ak_engine.turn.challenge_execution.resolve_words_of_healing_disruption", return_value=True
    ) as mock_disrupt, patch(
        "ak_engine.turn.challenge_execution.resolve_words_of_healing_disruption_from_missed_attack"
    ) as mock_miss_disrupt, patch(
        "ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast"
    ) as mock_cast, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert mock_swing.called
    assert mock_disrupt.called  # Phase 730: Spell.HEAL routes through its own halved-rate roll, not the generic one
    assert not mock_miss_disrupt.called  # a landed hit uses the damage-scaled formula, not the flat-miss one
    assert not mock_cast.called  # disrupted -- "the caster loses a turn," no cast-chance roll at all


def test_resolve_challenge_combat_cast_at_melee_range_disrupted_by_a_missed_swing():
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.WHITE, 5, 9)}
    )
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.CAST, Spell.HEAL.value)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=False, damage=0),
    ), patch("ak_engine.turn.challenge_execution.resolve_words_of_healing_disruption") as mock_damage_disrupt, patch(
        "ak_engine.turn.challenge_execution.resolve_words_of_healing_disruption_from_missed_attack", return_value=True
    ) as mock_miss_disrupt, patch(
        "ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast"
    ) as mock_cast, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert mock_miss_disrupt.called
    assert not mock_damage_disrupt.called  # a miss uses the flat 30%, not the damage-scaled formula
    assert not mock_cast.called


def test_resolve_challenge_combat_cast_at_melee_range_not_disrupted_still_attempts_the_cast():
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.WHITE, 5, 9)}
    )
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.CAST, Spell.HEAL.value)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=True, damage=2),
    ), patch("ak_engine.turn.challenge_execution.resolve_words_of_healing_disruption", return_value=False), patch(
        "ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True
    ) as mock_cast, patch("ak_engine.turn.challenge_execution.words_of_healing_heal") as mock_heal, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert mock_cast.called  # not disrupted -- the cast-chance roll still happens
    assert mock_heal.called  # ... and, having succeeded, the spell's own effect still lands


# -- Phase 743: Maneuver.FLEE -----------------------------------------------


def test_effective_flee_chance_medium_speed_base_is_eighty_percent():
    # [5.6] says 50% for "medium-speed monsters or other characters"; AK.OVR for a game after April 1996 (the
    # rules version played here, author's ruling 2026-12-06) adds the +30 of the version switch: 80%.
    assert effective_flee_chance(FLEE_CHANCE[MonsterSpeed.MEDIUM], temper=None, is_invisible=False) == pytest.approx(0.80)


def test_effective_flee_chance_weak_temper_adds_its_own_bonus():
    assert effective_flee_chance(0.50, temper=Temper.CAUTIOUS, is_invisible=False) == pytest.approx(
        0.50 + WEAK_TEMPER_FLEE_CHANCE_BONUS
    )
    assert effective_flee_chance(0.50, temper=Temper.COWARDLY, is_invisible=False) == pytest.approx(
        0.50 + WEAK_TEMPER_FLEE_CHANCE_BONUS
    )
    assert effective_flee_chance(0.50, temper=Temper.BRAVE, is_invisible=False) == 0.50


def test_effective_flee_chance_invisibility_adds_nothing_beyond_the_post_april_1996_base():
    # The +30% of ADDEND.AK 4.23.4 is the same rules-version switch already inside FLEE_CHANCE.
    assert INVISIBILITY_FLEE_CHANCE_BONUS == 0.0
    assert effective_flee_chance(0.50, temper=None, is_invisible=True) == pytest.approx(0.50)


def test_effective_flee_chance_melee_evasion_adds_its_own_bonus_independently():
    assert effective_flee_chance(0.20, temper=None, is_invisible=False, has_melee_evasion=True) == pytest.approx(
        0.20 + MELEE_EVASION_FLEE_CHANCE_BONUS
    )


def test_effective_flee_chance_bonuses_stack_and_clamp_at_certainty():
    assert effective_flee_chance(0.80, temper=Temper.CAUTIOUS, is_invisible=True) == 1.0


def test_effective_flee_chance_from_an_ally_is_thirty_points_lower():
    # AK.OVR 0xCEFD: 50 + 30 x (speed - chaser's speed - ally + ...).
    assert ALLIED_FLEE_CHANCE_PENALTY == 0.30
    assert effective_flee_chance(0.80, temper=None, is_invisible=False, allied_with_opponent=True) == pytest.approx(0.50)
    assert effective_flee_chance(0.20, temper=None, is_invisible=False, allied_with_opponent=True) == pytest.approx(0.0)
    # it cancels a bonus instead of going below it: Cowardly +30, ally -30
    assert effective_flee_chance(
        0.50, temper=Temper.COWARDLY, is_invisible=False, allied_with_opponent=True
    ) == pytest.approx(0.50)


def test_flee_tactic_from_an_allied_leader_uses_the_lower_chance():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.FLEE)]

    free = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.6]))
    assert free.fled is True  # 80%: 0.6 gets away

    state.allied_kingdoms.add(frozenset({caster_leader.kingdom_id, target_leader.kingdom_id}))
    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        allied = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.6])
        )
    assert allied.fled is False  # from an ally only 50%


def test_effective_flee_chance_from_a_chaser_with_melee_evasion_is_thirty_points_lower():
    # AK.OVR 0x4CAC: a character's speed is 2 + his Melee Evasion slots, and the flee formula subtracts the chaser's.
    assert CHASER_MELEE_EVASION_FLEE_CHANCE_PENALTY == 0.30
    assert effective_flee_chance(0.80, temper=None, is_invisible=False, opponent_has_melee_evasion=True) == pytest.approx(0.50)
    # both have it: the two cancel, as the original's speed difference does
    assert effective_flee_chance(
        0.80, temper=None, is_invisible=False, has_melee_evasion=True, opponent_has_melee_evasion=True
    ) == pytest.approx(0.80)
    # and with an ally chasing as well it is 30 + 30 lower
    assert effective_flee_chance(
        0.80, temper=None, is_invisible=False, allied_with_opponent=True, opponent_has_melee_evasion=True
    ) == pytest.approx(0.20)


def test_flee_tactic_from_a_leader_with_melee_evasion_uses_the_lower_chance():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.FLEE)]

    target_leader.advanced_abilities.add(AdvancedAbility.MELEE_EVASION)
    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        chased = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.6])
        )
    assert chased.fled is False  # 80% - 30 = 50%

    caster_leader.advanced_abilities.add(AdvancedAbility.MELEE_EVASION)
    both = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.6]))
    assert both.fled is True  # his own Melee Evasion brings it back to 80%


def test_flee_base_chance_follows_the_species_speed_of_a_monster():
    # AK.OVR 0xCEFD with the per-species speed table: fast 50%, medium 80%, slow 100% (after April 1996).
    assert _flee_base_chance(None) == FLEE_CHANCE[MonsterSpeed.MEDIUM] == 0.80
    assert _flee_base_chance(Monster.ROC) == FLEE_CHANCE[MonsterSpeed.FAST] == 0.50
    assert _flee_base_chance(Monster.TROLL) == FLEE_CHANCE[MonsterSpeed.MEDIUM]
    assert _flee_base_chance(Monster.GOLEM) == FLEE_CHANCE[MonsterSpeed.SLOW] == 1.00


def test_flee_tactic_from_a_wandering_monster_uses_its_species_speed():
    tactics = [SearchTactic(Maneuver.FLEE)]
    for monster, roll, fled in ((Monster.ROC, 0.6, False), (Monster.ROC, 0.4, True), (Monster.GOLEM, 0.99, True)):
        state, caster_leader, caster, target_leader, target = _combatants()
        with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
            mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
            outcome = resolve_challenge_combat(
                tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([roll]),
                target_monster=monster,
            )
        assert outcome.fled is fled, (monster, roll)


def test_a_wandering_monsters_stand_in_leader_has_no_melee_evasion_to_chase_with():
    leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    leader.advanced_abilities.add(AdvancedAbility.MELEE_EVASION)
    assert _chaser_has_melee_evasion(leader, None)
    assert not _chaser_has_melee_evasion(leader, Monster.TROLL)
    assert not _chaser_has_melee_evasion(None, None)


def _pagan_state(*, with_title: bool):
    state = _base_state()
    state.kingdoms[1].alignment = Alignment.PAGAN
    state.kingdoms[2].alignment = Alignment.PAGAN
    caster = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    state.add_leader(caster)
    if with_title:
        # the Pagan King title: a King with the points for it (the fixture of the Action-Cast perk's tests)
        state.add_leader(LeaderState(501, 1, "Pagan King", FIELD, is_king=True))
        state.add_province(ProvinceState(ELSEWHERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, tax=30))
    return state, caster


def test_pagan_bonus_on_a_personal_combat_cast_is_every_school_but_white():
    state, caster = _pagan_state(with_title=False)
    for school in (Ability.NECROMANCY, Ability.ELEMENTAL, Ability.PSYCHIC, Ability.ILLUSION):
        assert personal_combat_pagan_bonus_applies(state, caster, school)
    assert not personal_combat_pagan_bonus_applies(state, caster, Ability.WHITE)


def test_pagan_bonus_is_for_every_character_of_the_kingdom_king_and_heroes_alike():
    # The ruling: all heroes of a Pagan Kingdom, besides its King, get the +10%, whatever their own alignment.
    state, hero = _pagan_state(with_title=False)
    hero.alignment = Alignment.GOOD
    king = LeaderState(2, kingdom_id=1, name="King", location=FIELD, is_king=True)
    state.add_leader(king)
    assert personal_combat_pagan_bonus_applies(state, hero, Ability.PSYCHIC)
    assert personal_combat_pagan_bonus_applies(state, king, Ability.PSYCHIC)


def test_pagan_bonus_reaches_white_magic_only_through_the_pagan_king_title():
    # AK.OVR 0x027B: the White branch compares the caster's Kingdom with that of the Pagan King title holder.
    state, caster = _pagan_state(with_title=True)
    assert personal_combat_pagan_bonus_applies(state, caster, Ability.WHITE)
    other = LeaderState(78, kingdom_id=2, name="Foreign", location=FIELD)
    state.add_leader(other)
    assert not personal_combat_pagan_bonus_applies(state, other, Ability.WHITE)  # another Pagan Kingdom
    assert personal_combat_pagan_bonus_applies(state, other, Ability.PSYCHIC)


def test_pagan_bonus_needs_a_pagan_kingdom_and_a_kingdom():
    state, caster = _pagan_state(with_title=True)
    state.kingdoms[1].alignment = Alignment.GOOD
    assert not personal_combat_pagan_bonus_applies(state, caster, Ability.PSYCHIC)
    assert not personal_combat_pagan_bonus_applies(state, caster, Ability.WHITE)
    independent = LeaderState(3, kingdom_id=None, name="C", location=FIELD)
    assert not personal_combat_pagan_bonus_applies(state, independent, Ability.PSYCHIC)
    assert not personal_combat_pagan_bonus_applies(state, None, Ability.PSYCHIC)


def test_a_white_magic_cast_of_the_pagan_king_titles_kingdom_rolls_with_the_bonus():
    state, caster_leader = _pagan_state(with_title=True)
    caster_leader.skills = _skills_with(Ability.WHITE, 2, 9)
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.HOLY_SYMBOL.value)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=False) as roll:
        _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, ScriptedRandom([]),
            is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
        )

    assert roll.call_args.kwargs["caster_is_pagan"] is True


def test_leaders_of_the_same_kingdom_and_independents():
    state = _base_state()
    first = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    same = LeaderState(2, kingdom_id=1, name="B", location=FIELD)
    independent = LeaderState(3, kingdom_id=None, name="C", location=FIELD)
    assert _leaders_are_allied(state, first, same)
    assert not _leaders_are_allied(state, first, independent)
    assert not _leaders_are_allied(state, independent, independent)
    assert not _leaders_are_allied(state, first, None)


def test_effective_flee_chance_air_elemental_familiar_guarantees_success():
    # Office.ELE_MAGE -- "all flee attempts are automatically successful,"
    # an unconditional override, not another additive bonus.
    assert effective_flee_chance(
        0.20, temper=Temper.BRAVE, is_invisible=False, has_air_elemental_familiar=True
    ) == 1.0


def test_resolve_challenge_combat_flee_tactic_success_ends_the_encounter():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.FLEE)]

    outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.49]))

    assert outcome.fled is True
    assert outcome.winner is None


def test_resolve_challenge_combat_flee_tactic_failure_falls_through_to_the_next_tactic():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.FLEE), SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.85])
        )

    assert outcome.fled is False
    assert outcome.winner == "a"
    mock_duel.assert_called_once()


def test_resolve_challenge_combat_flee_only_plan_still_falls_through_to_the_exhausted_list_melee_default():
    # A failed, standalone Flee tactic is the plan's own last (only)
    # tactic -- the pre-existing "exhausted tactic list defaults to
    # Melee" rule still applies, now reached via a real Flee branch
    # instead of the old unwired-tactic fallthrough.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.FLEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="b", rounds=1)
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.99])
        )

    assert outcome.fled is False
    assert outcome.winner == "b"
    mock_duel.assert_called_once()


def test_resolve_challenge_combat_a_fizzled_cast_falls_through_and_is_recorded():
    # Phase 858: a fizzled CAST tactic falls through to whatever tactic
    # follows (matching the "encounter continues" contract this function
    # already had for a fizzle before this phase), and the fizzle itself
    # reaches ChallengeCombatOutcome.fizzled_spells.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.CAST, Spell.CHARM.value), SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.9]))

    assert outcome.winner == "a"
    assert outcome.fizzled_spells == (("A", Spell.CHARM),)


def test_resolve_challenge_combat_flee_tactic_temper_bonus_reaches_through():
    state, caster_leader, caster, target_leader, target = _combatants(caster_kwargs={"temper": Temper.COWARDLY})
    tactics = [SearchTactic(Maneuver.FLEE)]

    # 0.79 fails the bare 50% base but succeeds once Cowardly's own +30%
    # is applied (0.50 + 0.30 = 0.80) -- proves the real LeaderState.temper
    # reaches the roll, not just the formula in isolation.
    outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.79]))

    assert outcome.fled is True


def test_resolve_challenge_combat_flee_tactic_melee_evasion_bonus_reaches_through():
    state, caster_leader, caster, target_leader, target = _combatants()
    caster_leader.advanced_abilities.add(AdvancedAbility.MELEE_EVASION)
    tactics = [SearchTactic(Maneuver.FLEE)]

    outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.79]))

    assert outcome.fled is True


def test_resolve_challenge_combat_flee_tactic_with_no_real_caster_leader_uses_degraded_defaults():
    # caster_leader=None only for turn/battle_orchestrator.py's own Duel/
    # garrison-commander reuse (Phase 291) -- no real LeaderState to read
    # Temper/abilities/Office from, so the flee roll uses the bare 50%
    # base with no crash.
    state, _caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.FLEE)]

    outcome = resolve_challenge_combat(tactics, None, caster, target_leader, target, state, ScriptedRandom([0.49]))

    assert outcome.fled is True


def test_resolve_cast_disruption_words_of_healing_uses_its_own_halved_damage_formula():
    # Phase 730: SPELL_DISRUPTION_CHANCE_PER_DAMAGE_POINT = 0.5/3, so 3
    # damage points is exactly 50% for an ordinary spell, 25% halved.
    tactic = SearchTactic(Maneuver.CAST, Spell.HEAL.value)
    assert _resolve_cast_disruption(tactic, 3, ScriptedRandom([0.3])) is False
    assert _resolve_cast_disruption(tactic, 3, ScriptedRandom([0.2])) is True


def test_resolve_cast_disruption_words_of_healing_uses_its_own_halved_missed_attack_chance():
    # Flat 30% ordinarily, 15% halved.
    tactic = SearchTactic(Maneuver.CAST, Spell.HEAL.value)
    assert _resolve_cast_disruption(tactic, 0, ScriptedRandom([0.2])) is False
    assert _resolve_cast_disruption(tactic, 0, ScriptedRandom([0.1])) is True


def test_resolve_cast_disruption_a_different_spell_uses_the_generic_formula():
    tactic = SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)
    assert _resolve_cast_disruption(tactic, 3, ScriptedRandom([0.4])) is True  # 0.4 < 0.5, the un-halved rate
    assert _resolve_cast_disruption(tactic, 0, ScriptedRandom([0.25])) is True  # 0.25 < the un-halved 30%


def test_resolve_cast_disruption_with_no_pending_cast_uses_the_generic_formula():
    assert _resolve_cast_disruption(None, 3, ScriptedRandom([0.4])) is True


def test_resolve_cast_disruption_with_an_out_of_range_sub_object_uses_the_generic_formula():
    # A non-CAST tactic (or any tactic whose own sub_object isn't a real
    # Spell ordinal) never crashes -- falls through to the generic roll.
    tactic = SearchTactic(Maneuver.MELEE)
    assert _resolve_cast_disruption(tactic, 3, ScriptedRandom([0.4])) is True


def test_resolve_challenge_combat_reactive_swing_killing_the_caster_ends_combat_immediately():
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.WHITE, 5, 9)}
    )
    caster.hit_points = 1
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.CAST, Spell.HEAL.value)]

    def _lethal_swing(attacker, defender, rng):
        defender.hit_points -= 5
        return ReactiveMeleeSwingResult(hit=True, damage=5)

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing", side_effect=_lethal_swing
    ), patch("ak_engine.turn.challenge_execution.resolve_spell_disruption") as mock_disrupt, patch(
        "ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast"
    ) as mock_cast:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([])
        )

    assert outcome.winner == "b"
    assert not mock_disrupt.called  # dead before a disruption check would even matter
    assert not mock_cast.called


def test_resolve_challenge_combat_cast_at_spell_range_never_checks_disruption():
    # Unchanged, established scope: disruption is only checked at
    # MELEE_RANGE -- a CAST as the very first tactic (still SPELL_RANGE)
    # never rolls it, matching every pre-Phase-292 CAST test unaffected.
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.WHITE, 5, 9)}
    )
    tactics = [SearchTactic(Maneuver.CAST, Spell.HEAL.value)]

    with patch("ak_engine.turn.challenge_execution.resolve_reactive_melee_swing") as mock_swing, patch(
        "ak_engine.turn.challenge_execution.resolve_spell_disruption"
    ) as mock_disrupt, patch(
        "ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True
    ), patch("ak_engine.turn.challenge_execution.words_of_healing_heal"), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert not mock_swing.called
    assert not mock_disrupt.called


# -- Phase 732: combat_slots_per_school / same_combat_spell_may_repeat_in_encounter --


def test_resolve_challenge_combat_casters_own_cast_slot_level_1_blocks_a_second_different_spell():
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.ELEMENTAL, 1, 9)}
    )
    tactics = [SearchTactic(Maneuver.CAST, Spell.FIREBALL.value), SearchTactic(Maneuver.CAST, Spell.ICE_SUSPEND.value)]

    with patch(
        "ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=False
    ) as mock_cast, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert mock_cast.call_count == 1  # the 2nd attempt never reached the roll -- slot exhausted


def test_resolve_challenge_combat_casters_own_cast_slot_level_2_allows_two_different_spells():
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.ELEMENTAL, 2, 9)}
    )
    tactics = [SearchTactic(Maneuver.CAST, Spell.FIREBALL.value), SearchTactic(Maneuver.CAST, Spell.ICE_SUSPEND.value)]

    with patch(
        "ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=False
    ) as mock_cast, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert mock_cast.call_count == 2


def test_resolve_challenge_combat_casters_own_same_spell_never_repeats_even_with_slots_free():
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.ELEMENTAL, 2, 9)}
    )
    tactics = [SearchTactic(Maneuver.CAST, Spell.FIREBALL.value), SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]

    with patch(
        "ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=False
    ) as mock_cast, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert mock_cast.call_count == 1


def test_resolve_challenge_combat_caster_and_target_cast_slots_track_independently():
    # The target's own leading Cast(s) (`target_tactics`, resolved via
    # `_resolve_target_casts()` before the caster's own tactics even
    # start) must never share a slot pool with the caster's own side,
    # even for the identical Ability.
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.ELEMENTAL, 2, 9)},
        target_kwargs={"skills": _skills_with(Ability.ELEMENTAL, 2, 9)},
    )
    tactics = [SearchTactic(Maneuver.CAST, Spell.FIREBALL.value), SearchTactic(Maneuver.CAST, Spell.ICE_SUSPEND.value)]
    target_tactics = [
        SearchTactic(Maneuver.CAST, Spell.FIREBALL.value),
        SearchTactic(Maneuver.CAST, Spell.ICE_SUSPEND.value),
    ]

    with patch(
        "ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=False
    ) as mock_cast, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]), target_tactics=target_tactics
        )

    assert mock_cast.call_count == 4  # 2 real rolls per side


# -- Phase 294: apply_temper_melee_setup fix for the non-last MELEE branch --


def test_resolve_challenge_combat_non_last_melee_applies_temper_setup_before_the_first_round():
    # A real bug found while building the analogous engine in turn/
    # search_execution.py (Phase 293): the non-last-MELEE round-stepping
    # branch never called apply_temper_melee_setup() at all, so a
    # Berserk caster's own bonus hit points (turn/encounter.py's own
    # Phase 284 addendum) silently never applied for this specific plan
    # shape. resolve_one_melee_round() is mocked (undecided) so only the
    # setup step's own effect is observed.
    state, caster_leader, caster, target_leader, target = _combatants(caster_kwargs={"temper": Temper.BERSERK})
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.TALK)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        # mock_duel guards the exhausted-tactic-list fallback (reached
        # once TALK, unwired, falls through) -- unmocked, it would run a
        # second, real apply_temper_melee_setup() internally and muddy
        # this test's own isolated observation of the fix's own single
        # explicit call.
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, random.Random(0))

    assert CHARACTER_HIT_POINTS < caster.hit_points <= CHARACTER_HIT_POINTS + 4


def test_resolve_challenge_combat_non_last_melee_only_applies_temper_setup_once():
    # Two separate non-last MELEE tactics (a genuinely new plan shape,
    # but a real one this project must not silently mishandle) must not
    # double-apply Berserk's own bonus hit points or consume an extra
    # roll the second time around.
    state, caster_leader, caster, target_leader, target = _combatants(caster_kwargs={"temper": Temper.BERSERK})
    tactics = [
        SearchTactic(Maneuver.MELEE),
        SearchTactic(Maneuver.TALK),
        SearchTactic(Maneuver.MELEE),
        SearchTactic(Maneuver.TALK),
    ]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.apply_temper_melee_setup"
    ) as mock_setup, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert mock_setup.call_count == 1


# -- Phase 297: the exhausted-fallback's own resolve_melee_duel() call must
# not re-apply Temper setup a second time --


def test_resolve_challenge_combat_non_last_melee_trailing_fallback_does_not_double_apply_temper_setup():
    # A real bug found in a dedicated bug-hunt audit: Phase 294's own fix
    # only guarded the *explicit* apply_temper_melee_setup() call before
    # round-stepping -- but resolve_melee_duel() itself always applies
    # setup again, internally, and the exhausted-tactic-list fallback
    # calls it unconditionally. So a non-last MELEE (round-stepping,
    # setup applied once) followed by an unwired tactic (TALK, falling
    # through to the fallback's own atomic resolve_melee_duel()) really
    # did apply Cautious' own dodge multiplier twice: 1.0 -> 0.9 -> 0.81
    # instead of the intended single 0.9. Unlike the two tests above,
    # resolve_melee_duel() is genuinely NOT mocked here -- the whole
    # point is observing its own real internal behavior.
    state, caster_leader, caster, target_leader, target = _combatants(caster_kwargs={"temper": Temper.CAUTIOUS})
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.TALK)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, random.Random(0))

    # Parrying now takes 10 points off the opponent's own chance to hit (1.0 -> 0.9, not 0.8 if applied twice).
    assert target.offensive_hit_multiplier == pytest.approx(0.9)


# -- Phase 674: the target's own Special Encounter Plan (rulebook [5.10], --
# -- "used in every Encounter solicited by another character") ------------


def test_resolve_challenge_combat_target_tactics_none_never_consults_the_target_plan():
    # The default -- every pre-Phase-674 caller/test above already
    # proves this byte-for-byte via the full unmodified suite, but this
    # pins it directly: an explicit target_tactics=None with a lone
    # last MELEE still takes the atomic fast path.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel, patch(
        "ak_engine.turn.challenge_execution.resolve_one_melee_round"
    ) as mock_round:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]), target_tactics=None
        )

    assert mock_duel.called
    assert not mock_round.called
    assert outcome.winner == "a"


def test_resolve_challenge_combat_targets_leading_cast_resolves_before_any_caster_tactic():
    # Mirrors search_execution.py's own _resolve_monster_casts() burst --
    # the target's own leading Cast fires before the caster's own first
    # tactic even runs, regardless of what that tactic is.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE)]
    target_tactics = [SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]

    with patch(
        "ak_engine.turn.challenge_execution._resolve_personal_combat_cast", return_value="a"
    ) as mock_cast, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        outcome = resolve_challenge_combat(
            tactics,
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=target_tactics,
        )

    assert mock_cast.called
    # the target played the "caster" role in that inner call, so its own
    # "a" (that call's caster wins) flips to this function's own "b".
    assert outcome.winner == "b"
    assert not mock_duel.called  # the burst already ended the encounter


def test_resolve_challenge_combat_target_leading_cast_that_resolves_nothing_lets_the_caster_proceed():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE)]
    target_tactics = [SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]

    with patch(
        "ak_engine.turn.challenge_execution._resolve_personal_combat_cast", return_value=None
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            tactics,
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=target_tactics,
        )

    assert mock_duel.called  # the target's own cast fizzled -- the caster's own Melee still runs
    assert outcome.winner == "a"


def test_resolve_challenge_combat_targets_pending_later_cast_disables_the_atomic_fast_path():
    # target_tactics' own immediate action is Melee (no leading cast to
    # burst), but a Cast further down its own plan must still disable
    # the atomic fast path -- mirrors search_execution.py's own
    # _monster_has_more_casts_pending() lookahead exactly.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE)]
    target_tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=False, damage=0),
    ), patch(
        "ak_engine.turn.challenge_execution.resolve_spell_disruption_from_missed_attack", return_value=False
    ), patch(
        "ak_engine.turn.challenge_execution._resolve_personal_combat_cast", return_value="b"
    ) as mock_cast:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        outcome = resolve_challenge_combat(
            tactics,
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=target_tactics,
        )

    assert mock_round.called  # round-stepped, not the atomic duel
    assert not mock_duel.called
    assert mock_cast.called  # the target's own later Cast eventually got its turn
    assert outcome.winner == "a"  # inner "b" (that call's target wins) flips to outer "a"


def test_resolve_challenge_combat_melee_vs_target_cast_caster_swing_lands_first():
    # [5.1]'s own melee-precedence rule: the caster's own swing at the
    # casting target happens before the target's own cast resolves.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE)]
    target_tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=True, damage=3),
    ) as mock_swing, patch(
        "ak_engine.turn.challenge_execution.resolve_spell_disruption", return_value=False
    ) as mock_disrupt, patch(
        "ak_engine.turn.challenge_execution._resolve_personal_combat_cast", return_value=None
    ) as mock_cast, patch(
        # the target's own plan is now exhausted after this round, so the
        # exhausted-tactic-list tail's own atomic fast path re-engages --
        # a separate, already-tested concern, just given a decisive
        # winner here so this test can focus on the round just above it.
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        resolve_challenge_combat(
            tactics,
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=target_tactics,
        )

    assert mock_swing.called  # attacker="a" (the caster) -- not a reactive swing against the caster
    assert mock_disrupt.called
    assert mock_cast.called  # not disrupted -- the target's own cast still gets attempted


def test_resolve_challenge_combat_melee_vs_target_cast_disrupted_never_attempts_the_cast():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE)]
    target_tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=True, damage=3),
    ), patch("ak_engine.turn.challenge_execution.resolve_spell_disruption", return_value=True), patch(
        "ak_engine.turn.challenge_execution._resolve_personal_combat_cast"
    ) as mock_cast, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        resolve_challenge_combat(
            tactics,
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=target_tactics,
        )

    assert not mock_cast.called  # disrupted -- the target's own cast never gets attempted


def test_resolve_challenge_combat_melee_vs_a_blocked_target_cast_skips_the_reactive_swing():
    # Phase 1042 bug fix: a target already blocked_from_cast (e.g. by an
    # earlier Spiritwrack/Hand of Death cast earlier in this same
    # encounter) has a guaranteed no-op CAST coming (_resolve_personal_
    # combat_cast()'s own first line) -- the caster's own reactive
    # melee swing against them, which could kill them outright before
    # that guaranteed no-op is ever discovered, must be skipped.
    state, caster_leader, caster, target_leader, target = _combatants()
    target.blocked_from_cast = True
    tactics = [SearchTactic(Maneuver.MELEE)]
    target_tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing"
    ) as mock_swing, patch(
        "ak_engine.turn.challenge_execution._resolve_personal_combat_cast", return_value=None
    ) as mock_cast, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(
            tactics,
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=target_tactics,
        )

    assert not mock_swing.called
    assert mock_cast.called  # the guaranteed no-op is still reached, just without a live-fire swing first


def test_resolve_challenge_combat_targets_leading_cast_can_end_with_the_caster_losing():
    # The leading-cast burst has no reactive swing of its own (only the
    # round-stepped Melee-vs-Cast branch does) -- the target's own
    # leading Cast just resolves directly and can decide the encounter
    # either way.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE)]
    target_tactics = [SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]

    with patch("ak_engine.turn.challenge_execution._resolve_personal_combat_cast", return_value="b") as mock_cast:
        outcome = resolve_challenge_combat(
            tactics,
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=target_tactics,
        )

    assert mock_cast.called
    # that inner call's "b" (its own target=caster wins) flips to this
    # function's own "a".
    assert outcome.winner == "a"


def test_resolve_challenge_combat_cast_vs_cast_both_sides_attempt_their_own_spell():
    # Caster orders CAST while the target's own peeked plan also wants
    # to Cast this round -- both attempt, no swings, no disruption.
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.WHITE, 5, 9)}
    )
    tactics = [
        SearchTactic(Maneuver.MELEE),  # closes range to MELEE_RANGE first
        SearchTactic(Maneuver.CAST, Spell.HEAL.value),
    ]
    target_tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]

    caster_cast_calls = []
    target_cast_calls = []

    def _fake_cast(caster_arg, caster_leader_arg, target_arg, target_leader_arg, tactic, state_arg, rng_arg, *, is_first_tactic, **_kwargs):
        if caster_arg is caster:
            caster_cast_calls.append(tactic)
        else:
            target_cast_calls.append(tactic)
        return None

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=False, damage=0),
    ), patch(
        "ak_engine.turn.challenge_execution.resolve_spell_disruption_from_missed_attack", return_value=False
    ), patch(
        "ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=_fake_cast
    ) as mock_cast, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        resolve_challenge_combat(
            tactics,
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=target_tactics,
        )

    assert mock_cast.called
    assert len(caster_cast_calls) == 1
    assert len(target_cast_calls) == 1  # the target's own later Cast also got attempted, same round


def test_resolve_challenge_combat_target_tactics_with_no_cast_at_all_behaves_like_none():
    # A real armyless target with an empty/Melee-only SEP is
    # indistinguishable from target_tactics=None throughout.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel, patch(
        "ak_engine.turn.challenge_execution.resolve_one_melee_round"
    ) as mock_round:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]), target_tactics=[]
        )

    assert mock_duel.called
    assert not mock_round.called
    assert outcome.winner == "a"


def _wounding_round(target):
    """A stand-in for ``resolve_one_melee_round`` that costs ``target`` half its hit points each call."""

    def _round(*_args, **_kwargs):
        target.hit_points = max(1, target.hit_points // 2)
        return MeleeRoundOutcome(result=None)

    return _round


def test_resolve_challenge_combat_wounded_target_retreats_when_its_plan_says_flee():
    state, caster_leader, caster, target_leader, target = _combatants()
    target.hit_points = 20
    target_tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.FLEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round", side_effect=_wounding_round(target)), patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=False, damage=0),
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        outcome = resolve_challenge_combat(
            [SearchTactic(Maneuver.MELEE)],
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=target_tactics,
            target_retreats_when_wounded=True,
        )

    assert outcome.target_fled is True
    assert outcome.winner == "a"
    assert outcome.fled is False


def test_resolve_challenge_combat_a_character_targets_flee_is_tried_in_its_round_without_any_wound():
    state, caster_leader, caster, target_leader, target = _combatants()
    target_tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.FLEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round", side_effect=_wounding_round(target)), patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=False, damage=0),
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            [SearchTactic(Maneuver.MELEE)],
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([0.0]),  # the flight comes off
            target_tactics=target_tactics,
        )

    assert (outcome.fled, outcome.target_fled, outcome.winner) == (True, False, None)


def test_resolve_challenge_combat_target_with_missiles_opens_with_a_volley_the_caster_never_ordered():
    state, caster_leader, caster, target_leader, target = _combatants()
    target.archery_skill = 1
    shot = FireArrowShot(shooter="b", hit=True, damage=3)

    with patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_volley, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_volley.return_value = EncounterCombatResult(winner=None, rounds=1, shots=(shot,))
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            [SearchTactic(Maneuver.MELEE)],
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=[SearchTactic(Maneuver.SHOOT), SearchTactic(Maneuver.MELEE)],
            target_opens_with_missiles=True,
        )

    assert mock_volley.call_count == 1
    assert mock_volley.call_args.kwargs == {"shooters": "b"}
    assert shot in outcome.fire_arrow_shots
    assert outcome.winner == "a"


def test_resolve_challenge_combat_no_opening_volley_unless_the_target_plan_has_missiles():
    state, caster_leader, caster, target_leader, target = _combatants()

    with patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_volley, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        resolve_challenge_combat(
            [SearchTactic(Maneuver.MELEE)],
            caster_leader,
            caster,
            target_leader,
            target,
            state,
            ScriptedRandom([]),
            target_tactics=[SearchTactic(Maneuver.MELEE)],
        )

    assert not mock_volley.called


# -- Phase 305: character-vs-character Steal [ST], rulebook [5.5] ------


def test_apply_successful_theft_transfers_items_independently_with_a_halving_threshold():
    # Phase 506: the real formula scans every eligible item, not just the
    # first -- each rolls independently against a 75%-then-halved
    # threshold. Here: the Fisher-Yates shuffle over 2 items is a no-op
    # (0.5 * 2 == 1, swaps item[1] with itself); the first-scanned item's
    # own 75% roll (0.5) succeeds; the second-scanned item's own halved
    # 37% roll (0.9) fails.
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    victim = LeaderState(2, kingdom_id=2, name="Victim", location=FIELD)
    state.add_leader(thief)
    state.add_leader(victim)
    first = state.add_item(Treasure.ABILITY_TACTICAL, owner_leader_id=2)
    second = state.add_item(Treasure.ABILITY_MARCH, owner_leader_id=2)

    # Trailing pair feeds Add_Experience's own `1 + random() - random()` spread.
    _apply_successful_theft(state, thief, victim, ScriptedRandom([0.5, 0.5, 0.9, 0.5, 0.5]))

    assert state.items[first.item_id].owner_leader_id == 1
    assert state.items[second.item_id].owner_leader_id == 2  # halved threshold roll failed


def test_apply_successful_theft_is_a_no_op_when_the_victim_holds_nothing():
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    victim = LeaderState(2, kingdom_id=2, name="Victim", location=FIELD)
    state.add_leader(thief)
    state.add_leader(victim)

    _apply_successful_theft(state, thief, victim, ScriptedRandom([0.5, 0.5]))  # must not raise

    assert state.items_held_by(1) == []


def test_apply_successful_theft_credits_the_thief_prince_merit_tally():
    # Phase 442: MeritTally.successful_thefts -- one of the real compiled
    # formula's own "two separate success paths" (thiefprince_merit_
    # points()'s own Phase 369 addendum). Credited regardless of whether
    # the victim actually held an item to take.
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    victim = LeaderState(2, kingdom_id=2, name="Victim", location=FIELD)
    state.add_leader(thief)
    state.add_leader(victim)

    _apply_successful_theft(state, thief, victim, ScriptedRandom([0.5, 0.5]))
    _apply_successful_theft(state, thief, victim, ScriptedRandom([0.5, 0.5]))

    assert thief.merit_tally.successful_thefts == 2
    assert victim.merit_tally.successful_thefts == 0


def test_apply_successful_theft_also_awards_real_add_experience_credit():
    # Phase 457: AKGEN_reverse_engineering_report (2).md SS3.3's own
    # Thief row -- base 15, the shared LeaderState.experience_credit
    # counter (Phase 456) gains round(15*(1+0.5-0.5)) == 15.
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    victim = LeaderState(2, kingdom_id=2, name="Victim", location=FIELD)
    state.add_leader(thief)
    state.add_leader(victim)

    _apply_successful_theft(state, thief, victim, ScriptedRandom([0.5, 0.5]))

    assert thief.experience_credit == 15


# -- Phase 443: Duellist/Cravenest/Bravest merit -------------------------


def test_apply_duel_encounter_merit_refusal_credits_stake_one_and_cravenest_penalty():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_duel_encounter_merit(
        state, challenger, target, accepted=False, winner_leader=None, loser_leader=None, challenger_combatant=None
    )

    assert challenger.merit_tally.duel_merit_net == 1
    assert target.merit_tally.duel_merit_net == -1
    assert target.merit_tally.courage_encounter_merit == -1
    assert challenger.merit_tally.courage_encounter_merit == 0
    assert challenger.merit_tally.bravery_merit == 0
    assert target.merit_tally.bravery_merit == 0


def test_apply_duel_encounter_merit_decisive_win_credits_stake_two_cravenest_and_bravery():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)
    # Challenger won but took 3 hit points of damage along the way.
    challenger_combatant = Combatant(name="Challenger", hit_points=CHARACTER_HIT_POINTS - 3)

    _apply_duel_encounter_merit(
        state,
        challenger,
        target,
        accepted=True,
        winner_leader=challenger,
        loser_leader=target,
        challenger_combatant=challenger_combatant,
    )

    assert challenger.merit_tally.duel_merit_net == 2
    assert target.merit_tally.duel_merit_net == -2
    assert target.merit_tally.courage_encounter_merit == -1
    assert challenger.merit_tally.courage_encounter_merit == 0
    assert challenger.merit_tally.bravery_merit == 3
    assert target.merit_tally.bravery_merit == 0


def test_apply_duel_encounter_merit_decisive_win_unscathed_credits_zero_bravery():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)
    challenger_combatant = Combatant(name="Challenger", hit_points=CHARACTER_HIT_POINTS)

    _apply_duel_encounter_merit(
        state,
        challenger,
        target,
        accepted=True,
        winner_leader=challenger,
        loser_leader=target,
        challenger_combatant=challenger_combatant,
    )

    assert challenger.merit_tally.bravery_merit == 0


def test_apply_duel_encounter_merit_target_wins_credits_no_bravery_to_anyone():
    # Bravest of the Brave only ever credits the protagonist (the
    # challenger) -- a target who successfully defends gets Duellist/
    # Cravenest credit but never Bravest, matching the source's own
    # protagonist-only semantics.
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)
    challenger_combatant = Combatant(name="Challenger", hit_points=CHARACTER_HIT_POINTS - 5)

    _apply_duel_encounter_merit(
        state,
        challenger,
        target,
        accepted=True,
        winner_leader=target,
        loser_leader=challenger,
        challenger_combatant=challenger_combatant,
    )

    assert target.merit_tally.duel_merit_net == 2
    assert challenger.merit_tally.duel_merit_net == -2
    assert challenger.merit_tally.courage_encounter_merit == -1
    assert target.merit_tally.bravery_merit == 0
    assert challenger.merit_tally.bravery_merit == 0


def test_apply_duel_encounter_merit_credits_zero_bravery_for_an_unscathed_arcane_valor_winner():
    # Bug fix: a challenger whose own real starting hit points exceed
    # the bare CHARACTER_HIT_POINTS constant (GameType.ARCANES's own
    # arcane_valor_hit_points_bonus(), Phase 538 -- personally holding
    # the Scepter of Life) used to be credited a *negative*
    # bravery_merit for winning cleanly, contradicting this function's
    # own documented "wins unscathed is credited 0, not skipped" rule.
    state = _base_state()
    state.game_type = GameType.ARCANES
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)
    # The challenger's own real starting hit points under this bonus:
    # CHARACTER_HIT_POINTS + 5 (personal Scepter possession alone).
    challenger_combatant = Combatant(name="Challenger", hit_points=CHARACTER_HIT_POINTS + 5)

    _apply_duel_encounter_merit(
        state,
        challenger,
        target,
        accepted=True,
        winner_leader=challenger,
        loser_leader=target,
        challenger_combatant=challenger_combatant,
    )

    assert challenger.merit_tally.bravery_merit == 0


def test_apply_duel_encounter_merit_credits_real_damage_taken_for_an_arcane_valor_winner():
    state = _base_state()
    state.game_type = GameType.ARCANES
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)
    # Started at CHARACTER_HIT_POINTS + 5, took 3 damage along the way.
    challenger_combatant = Combatant(name="Challenger", hit_points=CHARACTER_HIT_POINTS + 2)

    _apply_duel_encounter_merit(
        state,
        challenger,
        target,
        accepted=True,
        winner_leader=challenger,
        loser_leader=target,
        challenger_combatant=challenger_combatant,
    )

    assert challenger.merit_tally.bravery_merit == 3


def test_apply_duel_encounter_merit_no_op_when_no_winner_or_loser():
    # Draw or magical escape (fled) -- excluded from all three titles.
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_duel_encounter_merit(
        state, challenger, target, accepted=True, winner_leader=None, loser_leader=None, challenger_combatant=None
    )

    assert challenger.merit_tally.duel_merit_net == 0
    assert target.merit_tally.duel_merit_net == 0
    assert challenger.merit_tally.courage_encounter_merit == 0
    assert target.merit_tally.courage_encounter_merit == 0
    assert challenger.merit_tally.bravery_merit == 0
    assert target.merit_tally.bravery_merit == 0


def test_execute_challenge_refusal_credits_duellist_and_cravenest_merit():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD, is_king=True))

    result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([]))

    assert result.accepted is False
    assert state.leaders[1].merit_tally.duel_merit_net == 1
    assert state.leaders[2].merit_tally.duel_merit_net == -1
    assert state.leaders[2].merit_tally.courage_encounter_merit == -1
    assert state.leaders[1].merit_tally.bravery_merit == 0


def test_execute_challenge_decisive_combat_credits_duellist_cravenest_and_bravery_merit():
    state = _base_state()
    state.add_leader(
        LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.MELEE, 3, 9))
    )
    state.add_leader(
        LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=_skills_with(Ability.MELEE, 0, 9))
    )
    rng = ScriptedRandom([0.1, 0.5, 0.9] * 15)

    result = execute_challenge(state, 1, _melee_request(2), rng=rng)

    assert result.winner_leader_id == 1
    winner = state.leaders[1]
    assert winner.merit_tally.duel_merit_net == 2
    assert winner.merit_tally.courage_encounter_merit == 0
    # B always missed in this scripted combat, so the winner took no damage.
    assert winner.merit_tally.bravery_merit == 0


def test_execute_challenge_fled_credits_no_duel_encounter_merit():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    request = _cast_request(2, Spell.CHARM, Maneuver.MELEE)

    result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.1, 0.5, 0.5]))

    assert result.fled is True
    assert state.leaders[1].merit_tally.duel_merit_net == 0
    assert state.leaders[2].merit_tally.duel_merit_net == 0
    assert state.leaders[1].merit_tally.courage_encounter_merit == 0
    assert state.leaders[2].merit_tally.courage_encounter_merit == 0


def test_execute_challenge_draw_credits_no_duel_encounter_merit():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    rng = ScriptedRandom([0.99] * 4000)

    result = execute_challenge(state, 1, _melee_request(2), rng=rng)

    assert result.winner_leader_id is None
    assert state.leaders[1].merit_tally.duel_merit_net == 0
    assert state.leaders[2].merit_tally.duel_merit_net == 0
    assert state.leaders[1].merit_tally.courage_encounter_merit == 0
    assert state.leaders[2].merit_tally.courage_encounter_merit == 0


# -- Phase 469: Bravest of the Brave's own Talk-triggered temper rise ---


def test_apply_bravest_talk_inspiration_raises_a_talking_heros_temper():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD)
    challenger.merit_tally.bravery_merit = 15  # meets OFFICE_MIN_POINTS[Office.BRAVEST]
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, temper=Temper.CAUTIOUS)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_bravest_talk_inspiration(state, challenger, target)

    assert target.temper is Temper.BRAVE


def test_apply_bravest_talk_inspiration_caps_at_berserk():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD)
    challenger.merit_tally.bravery_merit = 15
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, temper=Temper.BERSERK)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_bravest_talk_inspiration(state, challenger, target)

    assert target.temper is Temper.BERSERK


def test_apply_bravest_talk_inspiration_does_not_inspire_a_king():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD)
    challenger.merit_tally.bravery_merit = 15
    target = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True, temper=Temper.CAUTIOUS)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_bravest_talk_inspiration(state, challenger, target)

    assert target.temper is Temper.CAUTIOUS


def test_apply_bravest_talk_inspiration_no_op_for_a_non_titleholder():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD)  # bravery_merit defaults to 0
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, temper=Temper.CAUTIOUS)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_bravest_talk_inspiration(state, challenger, target)

    assert target.temper is Temper.CAUTIOUS


def test_apply_bravest_talk_inspiration_no_op_when_target_has_no_recorded_temper():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD)
    challenger.merit_tally.bravery_merit = 15
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD)  # temper=None
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_bravest_talk_inspiration(state, challenger, target)

    assert target.temper is None


# -- Phase 697: Spy Brainwash's own Talk-triggered alignment shift ------


def test_apply_spy_brainwash_moves_target_one_step_toward_the_spys_alignment():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Spy", location=FIELD, alignment=Alignment.EVIL)
    challenger.advanced_abilities.add(AdvancedAbility.SPY_BRAINWASH)
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, alignment=Alignment.NEUTRAL)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_spy_brainwash_alignment_shift(challenger, target)

    assert target.alignment is Alignment.PAGAN  # one ordinal step from Neutral toward Evil


def test_apply_spy_brainwash_moves_the_other_direction_too():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Spy", location=FIELD, alignment=Alignment.DIVINE)
    challenger.advanced_abilities.add(AdvancedAbility.SPY_BRAINWASH)
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, alignment=Alignment.NEUTRAL)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_spy_brainwash_alignment_shift(challenger, target)

    assert target.alignment is Alignment.DRUID  # one ordinal step from Neutral toward Divine


def test_apply_spy_brainwash_no_op_once_already_aligned():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Spy", location=FIELD, alignment=Alignment.NEUTRAL)
    challenger.advanced_abilities.add(AdvancedAbility.SPY_BRAINWASH)
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, alignment=Alignment.NEUTRAL)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_spy_brainwash_alignment_shift(challenger, target)

    assert target.alignment is Alignment.NEUTRAL


def test_apply_spy_brainwash_does_not_shift_a_king():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Spy", location=FIELD, alignment=Alignment.EVIL)
    challenger.advanced_abilities.add(AdvancedAbility.SPY_BRAINWASH)
    target = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True, alignment=Alignment.NEUTRAL)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_spy_brainwash_alignment_shift(challenger, target)

    assert target.alignment is Alignment.NEUTRAL


def test_apply_spy_brainwash_no_op_without_the_advanced_ability():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Spy", location=FIELD, alignment=Alignment.EVIL)
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, alignment=Alignment.NEUTRAL)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_spy_brainwash_alignment_shift(challenger, target)

    assert target.alignment is Alignment.NEUTRAL


def test_apply_spy_brainwash_no_op_when_either_alignment_is_unrecorded():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Spy", location=FIELD)  # alignment=None
    challenger.advanced_abilities.add(AdvancedAbility.SPY_BRAINWASH)
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, alignment=Alignment.NEUTRAL)
    state.add_leader(challenger)
    state.add_leader(target)

    _apply_spy_brainwash_alignment_shift(challenger, target)

    assert target.alignment is Alignment.NEUTRAL


def test_execute_challenge_peaceful_talk_plan_shifts_the_targets_alignment():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Spy", location=FIELD, alignment=Alignment.EVIL)
    challenger.advanced_abilities.add(AdvancedAbility.SPY_BRAINWASH)
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, alignment=Alignment.NEUTRAL)
    state.add_leader(challenger)
    state.add_leader(target)

    result = execute_challenge(state, 1, _peaceful_request(2), rng=ScriptedRandom([]))

    assert (result.accepted, result.combat_occurred, result.talked, result.talk_target_serves_a_king) == (True, False, True, True)
    assert state.leaders[2].alignment is Alignment.PAGAN


def test_execute_challenge_opening_talk_with_an_independent_hero_learns_the_hire_price():
    # An Encounter whose plan opens with Talk (TA): the independent Hero names the price of hiring him.
    from ak_engine.turn.hire_pay import required_pay

    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Bard", location=FIELD, is_king=True))
    hero = LeaderState(2, kingdom_id=None, name="Wanderer", location=FIELD)
    state.add_leader(hero)

    result = execute_challenge(state, 1, _peaceful_request(2), rng=ScriptedRandom([]))

    assert result.talked is True
    assert result.talk_target_serves_a_king is False
    assert result.talk_hire_price == required_pay(state, hero, state.leaders[1])


def test_execute_challenge_opening_talk_with_a_vassal_only_speaks_with_him():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Bard", location=FIELD, is_king=True))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Vassal", location=FIELD))

    result = execute_challenge(state, 1, _peaceful_request(2), rng=ScriptedRandom([]))

    assert result.talked is True and result.talk_target_serves_a_king is True and result.talk_hire_price is None


def test_execute_challenge_opening_talk_reveals_the_heros_alignment_and_temper_and_earns_druid_experience():
    # "Il Talk con un Eroe rivela allineamento e temperamento" e, come ogni TA, dà esperienza in Druidismo (user, 2026-12-12).
    state = _base_state()
    bard = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD, is_king=True)
    state.add_leader(bard)
    state.add_leader(
        LeaderState(2, kingdom_id=None, name="Wanderer", location=FIELD, alignment=Alignment.EVIL, temper=Temper.BERSERK)
    )
    credit_before = bard.experience_credit

    result = execute_challenge(state, 1, _peaceful_request(2), rng=ScriptedRandom([]))

    # An estimate (user ruling 2026-12-24): one step off in Alignment for an even target seen by an odd observer.
    assert (result.talk_revealed_alignment, result.talk_revealed_temper) == (Alignment.PAGAN, Temper.BERSERK)
    assert state.kingdoms[1].known_character_traits == {2: (Alignment.PAGAN, Temper.BERSERK)}
    assert bard.experience_credit > credit_before


def test_execute_challenge_opening_talk_with_a_king_reveals_nothing_of_him():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Bard", location=FIELD, is_king=True))
    state.add_leader(
        LeaderState(2, kingdom_id=2, name="Rival", location=FIELD, is_king=True, alignment=Alignment.EVIL, temper=Temper.BRAVE)
    )

    result = execute_challenge(state, 1, _peaceful_request(2), rng=ScriptedRandom([]))

    assert result.talked is True and result.talk_revealed_alignment is None and result.talk_revealed_temper is None
    assert state.kingdoms[1].known_character_traits == {}


def test_execute_challenge_a_plan_opening_with_talk_never_fights_afterwards():
    # User ruling 2026-12-12: after an Encounter that starts with TA no combat follows ([TA, ME] included). An empty
    # ScriptedRandom would raise on the first combat roll.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Bard", location=FIELD, is_king=True))
    state.add_leader(LeaderState(2, kingdom_id=None, name="Wanderer", location=FIELD))

    result = execute_challenge(state, 1, _talk_then_melee_request(2), rng=ScriptedRandom([]))

    assert result.accepted is True and result.combat_occurred is False and result.talked is True
    assert result.winner_leader_id is None and result.melee_swings == ()


def test_a_plan_that_does_not_open_with_talk_records_no_talk():
    from ak_engine.turn.challenge_execution import _talk_snapshot

    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Bard", location=FIELD, is_king=True))
    state.add_leader(LeaderState(2, kingdom_id=None, name="Wanderer", location=FIELD))
    steal_first = ChallengeRequest(
        target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.STEAL), SearchTactic(Maneuver.TALK)]
    )

    assert _talk_snapshot(state, 1, steal_first) is None
    assert _talk_snapshot(state, 1, _talk_then_melee_request(2)) is not None  # Talk first, then a fight


def _talk_then_melee_request(target_id: int) -> ChallengeRequest:
    return ChallengeRequest(
        target_character_id=target_id,
        unconfirmed_extra0=0,
        tactics=[SearchTactic(Maneuver.TALK), SearchTactic(Maneuver.MELEE)],
    )


def test_execute_challenge_peaceful_talk_plan_inspires_the_titleholders_hero_target():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD)
    challenger.merit_tally.bravery_merit = 15
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, temper=Temper.CAUTIOUS)
    state.add_leader(challenger)
    state.add_leader(target)

    result = execute_challenge(state, 1, _peaceful_request(2), rng=ScriptedRandom([]))

    assert (result.accepted, result.combat_occurred, result.talked, result.talk_target_serves_a_king) == (True, False, True, True)
    assert state.leaders[2].temper is Temper.BRAVE


def test_execute_challenge_repeated_talk_tactics_inspire_only_one_temper_level():
    # SS18.8: "la prosa del titolo... limita... a una sola tattica Talk
    # utile nello stesso incontro" -- two TALK entries in the same plan
    # still only raise the target's temper by one level.
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD)
    challenger.merit_tally.bravery_merit = 15
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, temper=Temper.CAUTIOUS)
    state.add_leader(challenger)
    state.add_leader(target)
    request = ChallengeRequest(
        target_character_id=2, unconfirmed_extra0=0, tactics=[SearchTactic(Maneuver.TALK), SearchTactic(Maneuver.TALK)]
    )

    execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    assert state.leaders[2].temper is Temper.BRAVE


def test_execute_challenge_bravest_inspiration_also_fires_alongside_accepted_combat():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD)
    challenger.merit_tally.bravery_merit = 15
    target = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD, temper=Temper.CAUTIOUS)
    state.add_leader(challenger)
    state.add_leader(target)
    # Armyless Hero-vs-Hero always accepts without consuming a roll; the
    # combat itself is scripted to a draw (same all-misses sequence as
    # test_execute_challenge_draw_credits_no_duel_encounter_merit above).
    # One extra draw up front for the target's own Temper.CAUTIOUS refusal check (AK.OVR's rule: he refuses when the draw is
    # above half-way between his chance of winning and 1; 0.0 never is) -- 4001, not 4000, the one real behavioral
    # difference this fixture has from test_execute_challenge_draw_credits_no_duel_encounter_merit's own Temper-less target.
    rng = ScriptedRandom([0.0] + [0.99] * 4000)

    result = execute_challenge(state, 1, _talk_then_melee_request(2), rng=rng)

    assert result.accepted is True
    assert result.winner_leader_id is None
    assert state.leaders[2].temper is Temper.BRAVE


def test_execute_challenge_bravest_inspiration_does_not_fire_when_encounter_is_refused():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD)
    challenger.merit_tally.bravery_merit = 15
    target = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True, temper=Temper.CAUTIOUS)
    state.add_leader(challenger)
    state.add_leader(target)

    result = execute_challenge(state, 1, _talk_then_melee_request(2), rng=ScriptedRandom([]))

    assert result.accepted is False
    assert state.leaders[2].temper is Temper.CAUTIOUS


def _thief_combatant() -> Combatant:
    return Combatant(name="Thief", hit_points=CHARACTER_HIT_POINTS)


def test_resolve_steal_tactic_success_applies_theft():
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    victim = LeaderState(2, kingdom_id=2, name="Victim", location=FIELD)
    state.add_leader(thief)
    state.add_leader(victim)
    item = state.add_item(Treasure.ABILITY_TACTICAL, owner_leader_id=2)

    # 0.1 < 15% base success chance; then a single-item scan, whose own
    # 75% transfer roll (0.5) succeeds; the trailing pair feeds Add_
    # Experience's own `1 + random() - random()` spread.
    outcome, _, stolen_item_ids = _resolve_steal_tactic(
        thief, _thief_combatant(), victim, state, ScriptedRandom([0.1, 0.5, 0.5, 0.5])
    )

    assert outcome == "success"
    assert stolen_item_ids == [item.item_id]
    assert state.items[item.item_id].owner_leader_id == 1


def test_resolve_steal_tactic_failure_then_evaded_leaves_no_trace():
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    victim = LeaderState(2, kingdom_id=2, name="Victim", location=FIELD)
    state.add_leader(thief)
    state.add_leader(victim)

    # 0.2 fails the 15% base success chance; 0.09 < 10% base evasion chance.
    outcome, _, _ = _resolve_steal_tactic(thief, _thief_combatant(), victim, state, ScriptedRandom([0.2, 0.09]))

    assert outcome == "evaded"


def test_resolve_steal_tactic_hero_thief_caught_robbing_a_king_is_executed():
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    king = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True)
    state.add_leader(thief)
    state.add_leader(king)

    outcome, _, _ = _resolve_steal_tactic(thief, _thief_combatant(), king, state, ScriptedRandom([0.5, 0.5]))  # fail attempt, fail evasion

    assert outcome == "executed"


def test_resolve_steal_tactic_hero_thief_caught_robbing_an_army_commanding_hero_is_executed():
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    general = LeaderState(2, kingdom_id=2, name="General", location=FIELD)
    state.add_leader(thief)
    state.add_leader(general)
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=2))

    outcome, _, _ = _resolve_steal_tactic(thief, _thief_combatant(), general, state, ScriptedRandom([0.5, 0.5]))

    assert outcome == "executed"


def test_resolve_steal_tactic_king_vs_king_caught_pays_half_treasury_as_ransom():
    state = _base_state()
    state.kingdoms[1].treasury = 100
    state.add_province(ProvinceState(ELSEWHERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))  # a landless King is executed
    thief_king = LeaderState(1, kingdom_id=1, name="Thief King", location=FIELD, is_king=True)
    victim_king = LeaderState(2, kingdom_id=2, name="Victim King", location=FIELD, is_king=True)
    state.add_leader(thief_king)
    state.add_leader(victim_king)

    outcome, _, _ = _resolve_steal_tactic(thief_king, _thief_combatant(), victim_king, state, ScriptedRandom([0.5, 0.5]))

    assert outcome == "ransom"
    # Phase 506: ceil(treasury/2), transferred to the victim's own
    # kingdom -- not merely subtracted from the thief's, per the real
    # ransom formula's own bug fix (module docstring's own addendum).
    assert state.kingdoms[1].treasury == 50
    assert state.kingdoms[2].treasury == 50


def test_resolve_steal_tactic_landless_king_caught_with_gold_is_executed():
    # User ruling 2026-12-21: a wandering King (no province, land or sea) with gold is executed all the same.
    state = _base_state()
    state.kingdoms[1].treasury = 100
    for province in state.provinces.values():
        if province.owner_kingdom_id == 1:
            province.owner_kingdom_id = None
    thief_king = LeaderState(1, kingdom_id=1, name="Thief King", location=FIELD, is_king=True)
    victim_king = LeaderState(2, kingdom_id=2, name="Victim King", location=FIELD, is_king=True)
    state.add_leader(thief_king)
    state.add_leader(victim_king)

    outcome, _, _ = _resolve_steal_tactic(thief_king, _thief_combatant(), victim_king, state, ScriptedRandom([0.5, 0.5]))

    assert outcome == "executed"
    assert state.kingdoms[1].treasury == 100
    assert state.kingdoms[2].treasury != 150


def test_resolve_steal_tactic_king_vs_king_caught_with_no_gold_is_executed():
    state = _base_state()
    state.kingdoms[1].treasury = 0
    thief_king = LeaderState(1, kingdom_id=1, name="Thief King", location=FIELD, is_king=True)
    victim_king = LeaderState(2, kingdom_id=2, name="Victim King", location=FIELD, is_king=True)
    state.add_leader(thief_king)
    state.add_leader(victim_king)

    outcome, _, _ = _resolve_steal_tactic(thief_king, _thief_combatant(), victim_king, state, ScriptedRandom([0.5, 0.5]))

    assert outcome == "executed"
    assert state.kingdoms[1].treasury == 0


def test_resolve_steal_tactic_caught_targeting_a_non_army_hero_is_combat():
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    hero = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD)
    state.add_leader(thief)
    state.add_leader(hero)

    outcome, _, _ = _resolve_steal_tactic(thief, _thief_combatant(), hero, state, ScriptedRandom([0.5, 0.5]))

    assert outcome == "combat"


def test_resolve_steal_tactic_king_caught_targeting_a_non_army_hero_is_also_combat():
    state = _base_state()
    king = LeaderState(1, kingdom_id=1, name="King", location=FIELD, is_king=True)
    hero = LeaderState(2, kingdom_id=2, name="Hero", location=FIELD)
    state.add_leader(king)
    state.add_leader(hero)

    outcome, _, _ = _resolve_steal_tactic(king, _thief_combatant(), hero, state, ScriptedRandom([0.5, 0.5]))

    assert outcome == "combat"


def test_resolve_steal_tactic_king_thief_caught_robbing_a_non_king_army_hero_pays_ransom():
    # Phase 526: AKGEN_reverse_engineering_report (3).md SS42's own
    # capture table pays the same ransom whether the victim is
    # personally the King or merely an army-commanding Hero -- see
    # module docstring's own Phase 526 addendum. This combination used
    # to be "unresolved" (Phase 305) before that source was found.
    state = _base_state()
    state.kingdoms[1].treasury = 100
    state.add_province(ProvinceState(ELSEWHERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))  # a landless King is executed
    king = LeaderState(1, kingdom_id=1, name="King", location=FIELD, is_king=True)
    general = LeaderState(2, kingdom_id=2, name="General", location=FIELD)
    state.add_leader(king)
    state.add_leader(general)
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=2))

    outcome, _, _ = _resolve_steal_tactic(king, _thief_combatant(), general, state, ScriptedRandom([0.5, 0.5]))

    assert outcome == "ransom"
    assert state.kingdoms[1].treasury == 50
    assert state.kingdoms[2].treasury == 50


def test_resolve_steal_tactic_king_thief_caught_robbing_a_non_king_army_hero_with_no_gold_is_executed():
    # Same Phase 526 sourcing -- an empty thief treasury executes
    # regardless of whether the victim is a King or an army-commanding
    # Hero, matching the King-vs-King no-gold branch exactly.
    state = _base_state()
    state.kingdoms[1].treasury = 0
    king = LeaderState(1, kingdom_id=1, name="King", location=FIELD, is_king=True)
    general = LeaderState(2, kingdom_id=2, name="General", location=FIELD)
    state.add_leader(king)
    state.add_leader(general)
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=2))

    outcome, _, _ = _resolve_steal_tactic(king, _thief_combatant(), general, state, ScriptedRandom([0.5, 0.5]))

    assert outcome == "executed"
    assert state.kingdoms[1].treasury == 0


def test_resolve_steal_tactic_is_unresolved_with_no_rng_consumed_for_a_missing_leaderstate():
    # A garrison commander (Phase 291's own Duel reuse) has no LeaderState.
    state = _base_state()
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(target)

    # any .random() call would raise
    outcome, _, _ = _resolve_steal_tactic(None, _thief_combatant(), target, state, ScriptedRandom([]))

    assert outcome == "unresolved"


def test_resolve_challenge_combat_steal_executed_ends_the_encounter():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.STEAL)]

    with patch("ak_engine.turn.challenge_execution._resolve_steal_tactic", return_value=("executed", 0, [])):
        outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert outcome.winner == "b"
    assert outcome.steal_outcome == "executed"


def test_resolve_challenge_combat_steal_success_lets_the_plan_continue():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.STEAL), SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution._resolve_steal_tactic", return_value=("success", 0, [])), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert outcome.winner == "a"
    assert outcome.steal_outcome == "success"


def test_resolve_challenge_combat_steal_capture_combat_at_spell_range_lets_a_following_melee_tactic_decide():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.STEAL), SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution._resolve_steal_tactic", return_value=("combat", 0, [])), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([], choice_indices=[0])
        )

    assert outcome.winner == "a"  # decided by the following MELEE tactic, not an atomic Steal-side duel
    assert outcome.steal_outcome == "combat"
    assert outcome.steal_capture_range is CombatRange.SPELL_RANGE


def test_resolve_challenge_combat_steal_capture_sets_the_rolled_range_and_falls_through_to_the_exhausted_default():
    # Phase 306 correction: no follow-up tactic after STEAL -- being
    # caught no longer atomically resolves its own duel, so this falls
    # through to the pre-existing "exhausted tactic list defaults to
    # Melee" tail, the same way an unwired trailing tactic already would.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.STEAL)]

    with patch("ak_engine.turn.challenge_execution._resolve_steal_tactic", return_value=("combat", 0, [])), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="b", rounds=1)
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([], choice_indices=[1])
        )

    assert outcome.winner == "b"
    assert outcome.steal_outcome == "combat"
    assert outcome.steal_capture_range is CombatRange.BOW_RANGE
    mock_duel.assert_called_once()  # the exhausted-list tail, not an atomic Steal-side resolution


def test_resolve_challenge_combat_steal_capture_at_melee_range_then_a_following_melee_tactic_resolves_once():
    # [11.3]'s own worked example ("CA-IN, ST, FL, ME"): getting caught
    # hands control to the plan's own next tactic. Phase 743: FLEE is now
    # wired (base 50%, no bonuses on this fixture's default leaders) --
    # scripted to fail (0.50, not < 0.50) so the following MELEE still
    # picks up from the rolled range without re-closing it.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.STEAL), SearchTactic(Maneuver.FLEE), SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution._resolve_steal_tactic", return_value=("combat", 0, [])), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="b", rounds=1)
        outcome = resolve_challenge_combat(
            tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.85], choice_indices=[2])
        )

    assert outcome.winner == "b"
    assert outcome.steal_outcome == "combat"
    assert outcome.steal_capture_range is CombatRange.MELEE_RANGE
    mock_duel.assert_called_once()


def test_resolve_challenge_combat_repeated_steal_accumulates_loot_instead_of_overwriting():
    # Phase 1042 bug fix: a plan can carry more than one STEAL tactic (no
    # single-tactic-per-maneuver limit -- the same convention this
    # module's own GIVE addendum already documents). Plainly reassigning
    # gold_raided/stolen_item_ids on every STEAL tactic silently
    # discarded an earlier *successful* theft's own already-transferred
    # loot the moment a later Steal tactic in the same plan resolved to
    # anything else (here: evaded).
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.STEAL), SearchTactic(Maneuver.STEAL)]

    with patch(
        "ak_engine.turn.challenge_execution._resolve_steal_tactic",
        side_effect=[("success", 5, [101]), ("evaded", 0, [])],
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert outcome.steal_outcome == "evaded"  # the most recent attempt's own result
    assert outcome.gold_raided == 5  # the first attempt's gold must not be lost
    assert outcome.stolen_item_ids == [101]  # the first attempt's item must not be lost


# -- Phase 674: execute_challenge() threads a real armyless target's own --
# -- special_encounter_plan into resolve_challenge_combat() ---------------


def test_execute_challenge_threads_an_armyless_targets_special_encounter_plan():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    target.special_encounter_plan = (SearchTactic(Maneuver.CAST, Spell.FIREBALL.value),)
    state.add_leader(challenger)
    state.add_leader(target)
    tactics = [SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner="a")
        execute_challenge(state, 1, ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=tactics))

    assert mock_resolve.called
    assert mock_resolve.call_args.kwargs["target_tactics"] == list(target.special_encounter_plan)


# -- Phase 686: Melee/Archery combat-experience wiring --


def test_execute_challenge_landed_melee_hit_credits_the_challenger():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)
    tactics = [SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_challenge_combat") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.add_experience"
    ) as mock_add_experience:
        mock_resolve.return_value = ChallengeCombatOutcome(
            winner="a", melee_swings=(MeleeSwing(attacker="a", hit=True, damage=3),)
        )
        execute_challenge(state, 1, ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=tactics))

    mock_add_experience.assert_any_call(challenger, Ability.MELEE, 10, ANY)


def test_execute_challenge_landed_melee_hit_credits_the_target_independently():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)
    tactics = [SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_challenge_combat") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.add_experience"
    ) as mock_add_experience:
        mock_resolve.return_value = ChallengeCombatOutcome(
            winner="b", melee_swings=(MeleeSwing(attacker="b", hit=True, damage=3),)
        )
        execute_challenge(state, 1, ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=tactics))

    mock_add_experience.assert_any_call(target, Ability.MELEE, 10, ANY)
    for call in mock_add_experience.call_args_list:
        assert call.args[0] is not challenger


def test_execute_challenge_landed_fire_arrow_shot_credits_the_challenger():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)
    tactics = [SearchTactic(Maneuver.SHOOT)]

    with patch("ak_engine.turn.challenge_execution.resolve_challenge_combat") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.add_experience"
    ) as mock_add_experience:
        mock_resolve.return_value = ChallengeCombatOutcome(
            winner="a", fire_arrow_shots=(FireArrowShot(shooter="a", hit=True, damage=4),)
        )
        execute_challenge(state, 1, ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=tactics))

    mock_add_experience.assert_any_call(challenger, Ability.ARCHERY, 10, ANY)


def test_execute_challenge_all_miss_credits_nothing():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(challenger)
    state.add_leader(target)
    tactics = [SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_challenge_combat") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.add_experience"
    ) as mock_add_experience:
        mock_resolve.return_value = ChallengeCombatOutcome(
            winner=None,
            melee_swings=(MeleeSwing(attacker="a", hit=False, damage=0), MeleeSwing(attacker="b", hit=False, damage=0)),
        )
        execute_challenge(state, 1, ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=tactics))

    mock_add_experience.assert_not_called()


def test_execute_challenge_never_threads_an_army_commanding_targets_plan():
    # An ordinary (non-King) army-commanding target always refuses the
    # encounter outright (is_encounter_accepted's own real rule) --
    # resolve_challenge_combat() is never even reached for that case, so
    # this uses a King target with mutual_encounter=True (acceptance
    # independent of army command) to actually exercise the gate.
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="A", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="B", location=FIELD, is_king=True)
    target.special_encounter_plan = (SearchTactic(Maneuver.CAST, Spell.FIREBALL.value),)
    state.add_leader(challenger)
    state.add_leader(target)
    state.add_army(ArmyState(201, 2, ArmyType.AXEMEN, Quality.AVERAGE, FIELD, commanded_by=2))
    tactics = [SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner="a")
        execute_challenge(
            state,
            1,
            ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=tactics),
            mutual_encounter=True,
        )

    assert mock_resolve.called
    assert mock_resolve.call_args.kwargs["target_tactics"] is None


def test_execute_challenge_spy_assassinate_accepts_a_king_target_non_mutually():
    # Phase 698: a King target would normally require mutual_encounter=
    # True to be accepted at all -- the ability bypasses that
    # unconditionally, even for a non-mutual encounter.
    state = _base_state()
    challenger = LeaderState(
        1, kingdom_id=1, name="Spy", location=FIELD, advanced_abilities={AdvancedAbility.SPY_ASSASSINATE}
    )
    target = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True)
    state.add_leader(challenger)
    state.add_leader(target)

    with patch("ak_engine.turn.challenge_execution.resolve_challenge_combat") as mock_resolve:
        mock_resolve.return_value = ChallengeCombatOutcome(winner=None)
        result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([]))

    assert result.accepted is True
    assert result.combat_occurred is True


# -- Phase 700: AdvancedAbility.LONG_RANGE_ARCHERY -----------------------


def test_resolve_challenge_combat_long_range_archery_fires_from_spell_range():
    state = _base_state()
    caster_leader = LeaderState(
        1, kingdom_id=1, name="Archer", location=FIELD, advanced_abilities={AdvancedAbility.LONG_RANGE_ARCHERY}
    )
    target_leader = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    caster.archery_skill = 1

    with patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        mock_resolve.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(
            [SearchTactic(Maneuver.SHOOT)], caster_leader, caster, target_leader, target, state, ScriptedRandom([])
        )

    mock_resolve.assert_called_once_with(caster, target, ANY, shooters="a", long_range_archer="a")


def test_resolve_challenge_combat_without_the_ability_closes_to_bow_range():
    # Non-regression: the ordinary close-to-Bow-Range behavior is
    # unchanged for a caster who doesn't hold the ability.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="Archer", location=FIELD)
    target_leader = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    caster.archery_skill = 1

    with patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        mock_resolve.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(
            [SearchTactic(Maneuver.SHOOT)], caster_leader, caster, target_leader, target, state, ScriptedRandom([])
        )

    mock_resolve.assert_called_once_with(caster, target, ANY, shooters="a")


def test_resolve_challenge_combat_no_caster_leader_closes_to_bow_range():
    # Phase 291's own garrison/Duel-reuse case: no real LeaderState, so
    # no Advanced Ability to check -- falls back to ordinary behavior.
    state = _base_state()
    target_leader = LeaderState(2, kingdom_id=2, name="Target", location=FIELD)
    state.add_leader(target_leader)
    caster = Combatant(name="Garrison", hit_points=CHARACTER_HIT_POINTS)
    target = _leader_combatant(target_leader, state)
    caster.archery_skill = 1

    with patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        mock_resolve.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(
            [SearchTactic(Maneuver.SHOOT)], None, caster, target_leader, target, state, ScriptedRandom([])
        )

    mock_resolve.assert_called_once_with(caster, target, ANY, shooters="a")


# -- 2026-11-04: RULES.AK [5.2]/[5.3] -- closing from Spell Range costs
# the closer the round he closes in, with no attack of his own; the
# other side still acts completely normally that same round.


def test_resolve_challenge_combat_only_the_one_who_ordered_fire_shoots():
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.ARCHERY, 2, 9)},
        target_kwargs={"skills": _skills_with(Ability.ARCHERY, 1, 9)},
    )
    rng = ScriptedRandom([0.99, 0.99])

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        outcome = resolve_challenge_combat(
            [SearchTactic(Maneuver.SHOOT)], caster_leader, caster, target_leader, target, state, rng
        )

    assert [shot.shooter for shot in outcome.fire_arrow_shots] == ["a", "a"]


def test_resolve_challenge_combat_both_on_fire_in_the_same_round_take_turns():
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": _skills_with(Ability.ARCHERY, 2, 9)},
        target_kwargs={"skills": _skills_with(Ability.ARCHERY, 1, 9)},
    )

    with patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        mock_resolve.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(
            [SearchTactic(Maneuver.SHOOT)], caster_leader, caster, target_leader, target, state, ScriptedRandom([]),
            target_tactics=[SearchTactic(Maneuver.SHOOT)],
        )

    mock_resolve.assert_called_once_with(caster, target, ANY, closing_side="a")


def test_resolve_challenge_combat_melee_closing_from_spell_range_advances_one_tier_per_round():
    # Spell Range -> Bow Range -> Melee Range is two separate closing
    # rounds, each advancing exactly one tier -- never a single call
    # jumping straight from Spell Range to Melee Range (the bug this
    # round fixes). NB: a target_tactics plan whose own leading Cast(s)
    # would otherwise be reachable here gets them drained by _resolve_
    # target_casts()'s own pre-loop before this tactic (or any closing
    # round) is ever reached -- see the MELEE branch's own current
    # comment for why that makes a target-side assertion here always
    # vacuously true regardless of this fix, and so not a meaningful
    # test of it.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE)]

    with patch("ak_engine.turn.challenge_execution._close_to", wraps=_close_to) as mock_close, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ) as mock_duel:
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert [call.args for call in mock_close.call_args_list] == [
        (CombatRange.MELEE_RANGE, CombatRange.SPELL_RANGE),
        (CombatRange.MELEE_RANGE, CombatRange.BOW_RANGE),
    ]
    assert mock_duel.called  # melee itself still happens, once Melee Range is actually reached


def test_resolve_challenge_combat_melee_after_fire_arrow_only_needs_one_more_closing_round():
    # Fire Arrow's own closing already brought current_range to Bow
    # Range -- the following Melee tactic only needs one more step from
    # there, not a fresh two-step climb from Spell Range.
    state, caster_leader, caster, target_leader, target = _combatants()
    caster.archery_skill = 1
    tactics = [SearchTactic(Maneuver.SHOOT), SearchTactic(Maneuver.MELEE)]

    with patch(
        "ak_engine.turn.challenge_execution.resolve_fire_arrow_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ), patch("ak_engine.turn.challenge_execution._close_to", wraps=_close_to) as mock_close, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ) as mock_duel:
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert [call.args for call in mock_close.call_args_list] == [
        (CombatRange.BOW_RANGE, CombatRange.SPELL_RANGE),  # Fire Arrow's own closing
        (CombatRange.MELEE_RANGE, CombatRange.BOW_RANGE),  # Melee's own, one step from there
    ]
    assert mock_duel.called


# -- Phase 701: AdvancedAbility.SHORT_RANGE_ARCHERY ----------------------


def test_resolve_challenge_combat_short_range_archery_fires_with_a_reactive_swing_first():
    # Range closes to MELEE_RANGE via the leading Melee tactic (mocked to
    # a no-decision round); the ability then lets the second, SHOOT
    # tactic fire anyway -- the target gets a free reactive Melee swing
    # against the archer first (mirroring the Cast-at-Melee-Range
    # pattern), then a one-sided shot with no return fire.
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"advanced_abilities": {AdvancedAbility.SHORT_RANGE_ARCHERY}}
    )
    caster.archery_skill = 1
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.SHOOT)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing",
        return_value=ReactiveMeleeSwingResult(hit=True, damage=2),
    ) as mock_swing, patch(
        "ak_engine.turn.challenge_execution.resolve_fire_arrow_duel"
    ) as mock_shoot, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_shoot.return_value = EncounterCombatResult(winner=None, rounds=1)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    mock_swing.assert_called_once_with(target, caster, ANY)
    mock_shoot.assert_called_once_with(caster, target, ANY, shooters="a", short_range_archer="a")


def test_resolve_challenge_combat_short_range_archery_ends_early_if_the_swing_kills_the_archer():
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"advanced_abilities": {AdvancedAbility.SHORT_RANGE_ARCHERY}}
    )
    caster.archery_skill = 1
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.SHOOT)]

    def _lethal_swing(attacker, defender, rng):
        defender.hit_points = 0
        return ReactiveMeleeSwingResult(hit=True, damage=defender.hit_points)

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing", side_effect=_lethal_swing
    ), patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_shoot:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert outcome.winner == "b"
    assert not mock_shoot.called  # the archer died to the counter-swing before ever firing


def test_resolve_challenge_combat_without_short_range_archery_still_blocks_shoot_at_melee_range():
    # Non-regression: [5.0]'s own existing block stays in force for a
    # caster who doesn't hold the ability.
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.SHOOT)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_fire_arrow_duel"
    ) as mock_shoot, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert not mock_shoot.called
    assert mock_duel.called  # falls through to the atomic fallback afterward


# -- Phase 887: Combatant.blocked_from_archery now gates SHOOT --


def test_resolve_challenge_combat_shoot_is_refused_for_a_blocked_caster_at_spell_range():
    # Real, pre-existing bug found while wiring Hand of Death's own
    # baseline archery block: this branch never consulted the block
    # flag at all before this phase, so Spiritwrack's own already-
    # shipped "cannot ... shoot with a bow" restriction silently never
    # took effect here.
    state, caster_leader, caster, target_leader, target = _combatants()
    caster.archery_skill = 1
    caster.blocked_from_archery = True
    tactics = [SearchTactic(Maneuver.SHOOT)]

    with patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_shoot, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert not mock_shoot.called


def test_resolve_challenge_combat_long_range_archery_is_refused_for_a_blocked_caster():
    # Holding the ability doesn't bypass the block either -- the check
    # runs before Long Range Archery's own eligibility check.
    state, caster_leader, caster, target_leader, target = _combatants()
    caster.archery_skill = 1
    caster_leader.advanced_abilities.add(AdvancedAbility.LONG_RANGE_ARCHERY)
    caster.blocked_from_archery = True
    tactics = [SearchTactic(Maneuver.SHOOT)]

    with patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_shoot, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert not mock_shoot.called


def test_resolve_challenge_combat_short_range_archery_is_refused_for_a_blocked_caster():
    # Same block at Melee Range too, before Short Range Archery's own
    # reactive-swing-then-shot branch ever gets a chance to run.
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"advanced_abilities": {AdvancedAbility.SHORT_RANGE_ARCHERY}}
    )
    caster.blocked_from_archery = True
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.SHOOT)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing"
    ) as mock_swing, patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_shoot, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert not mock_swing.called
    assert not mock_shoot.called


# -- Phase 1042 bug fix: Combatant.blocked_from_cast now gates the target's --
# -- own reactive swing at a blocked caster's CAST, mirroring the SHOOT --
# -- block just above --------------------------------------------------


def test_resolve_challenge_combat_cast_at_melee_range_skips_the_targets_reactive_swing_for_a_blocked_caster():
    # Real bug found by review: a caster already blocked_from_cast (e.g.
    # by an earlier Spiritwrack/Hand of Death cast earlier in this same
    # encounter) has a guaranteed no-op CAST coming (_resolve_personal_
    # combat_cast()'s own first line) -- but this branch used to give
    # the target a full reactive melee swing anyway, which could kill
    # the already-blocked caster outright before that guaranteed no-op
    # was ever discovered.
    state, caster_leader, caster, target_leader, target = _combatants()
    caster.blocked_from_cast = True
    tactics = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]

    with patch("ak_engine.turn.challenge_execution.resolve_one_melee_round") as mock_round, patch(
        "ak_engine.turn.challenge_execution.resolve_reactive_melee_swing"
    ) as mock_swing, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_round.return_value = MeleeRoundOutcome(result=None)
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert not mock_swing.called


# -- Phase 702: AdvancedAbility.THIEF_TREASURY_RAIDS ---------------------


def test_apply_treasury_raid_moves_gold_not_items():
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    king = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True)
    state.add_leader(thief)
    state.add_leader(king)
    state.kingdoms[2].treasury = 1000
    item = state.add_item(Treasure.ABILITY_TACTICAL, owner_leader_id=2)

    # Phase 785: 0.5 -> treasury_raid_amount(1000, ...) = round(500*0.625)
    # = 312; trailing pair feeds Add_Experience's own spread.
    amount = _apply_treasury_raid(state, thief, king, ScriptedRandom([0.5, 0.5, 0.5]))

    assert amount == 312
    assert state.kingdoms[2].treasury == 688
    assert state.kingdoms[1].treasury == 312
    assert state.items[item.item_id].owner_leader_id == 2  # untouched -- gold, not items
    assert thief.merit_tally.successful_thefts == 1


def test_apply_treasury_raid_kingdomless_thief_keeps_the_gold_off_the_books():
    state = _base_state()
    thief = LeaderState(1, kingdom_id=None, name="Wandering Thief", location=FIELD)
    king = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True)
    state.add_leader(thief)
    state.add_leader(king)
    state.kingdoms[2].treasury = 1000

    # Phase 785: 0.5 -> treasury_raid_amount(1000, ...) = round(500*0.625) = 312.
    amount = _apply_treasury_raid(state, thief, king, ScriptedRandom([0.5, 0.5, 0.5]))

    assert amount == 312
    assert state.kingdoms[2].treasury == 688  # still deducted from the victim
    assert state.kingdoms[1].treasury == 0  # nowhere for a kingdomless thief to bank it


def test_resolve_steal_tactic_treasury_raid_success_raids_gold_and_items():
    state = _base_state()
    thief = LeaderState(
        1, kingdom_id=1, name="Thief", location=FIELD, advanced_abilities={AdvancedAbility.THIEF_TREASURY_RAIDS}
    )
    king = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True)
    state.add_leader(thief)
    state.add_leader(king)
    state.kingdoms[2].treasury = 1000
    item = state.add_item(Treasure.ABILITY_TACTICAL, owner_leader_id=2)

    # level 0 vs a King: raw=15, divisor=1+1+0=2 -> threshold 0.07;
    # 0.06 succeeds. Then treasury_raid_amount (0.5 -> round(500*0.625)=
    # 312, Phase 785), then the item roll (0.5 < 80%: taken, user ruling 2026-12-21: gold AND items) and Add_Experience's own
    # trailing pair (0.5, 0.5).
    outcome, gold_raided, stolen_item_ids = _resolve_steal_tactic(
        thief, _thief_combatant(), king, state, ScriptedRandom([0.06, 0.5, 0.5, 0.5, 0.5])
    )

    assert outcome == "success"
    assert gold_raided == 312
    assert stolen_item_ids == [item.item_id]
    assert state.kingdoms[2].treasury == 688
    assert state.items[item.item_id].owner_leader_id == 1  # the King's magic item comes along with the gold
    assert thief.merit_tally.successful_thefts == 1  # credited once
    assert state.kingdoms[2].treasury_raid_attempts_this_turn == 1


def test_resolve_steal_tactic_treasury_raid_guard_counter_only_increments_on_success():
    state = _base_state()
    thief = LeaderState(
        1, kingdom_id=1, name="Thief", location=FIELD, advanced_abilities={AdvancedAbility.THIEF_TREASURY_RAIDS}
    )
    king = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True)
    state.add_leader(thief)
    state.add_leader(king)
    state.kingdoms[2].treasury = 1000

    # First attempt: guard counter 0, divisor 1+1+0=2 -> threshold 0.07
    # -- 0.06 succeeds, incrementing the counter.
    outcome1, gold1, _ = _resolve_steal_tactic(thief, _thief_combatant(), king, state, ScriptedRandom([0.06, 0.5, 0.5, 0.5]))
    assert outcome1 == "success"
    assert gold1 > 0
    assert state.kingdoms[2].treasury_raid_attempts_this_turn == 1

    # Second attempt, same turn: guard counter now 1, divisor 1+1+1=3 ->
    # threshold 15//3/100 = 0.05. The same 0.06 roll that succeeded
    # before now fails -- but a FAILED attempt no longer increments the
    # counter (Phase 786's own real, binary-confirmed fix: only a
    # successful raid does), so it stays at 1, not 2.
    outcome2, gold2, _ = _resolve_steal_tactic(thief, _thief_combatant(), king, state, ScriptedRandom([0.06, 0.5]))
    assert outcome2 == "executed"  # failed attempt, failed evasion, Hero thief vs. King
    assert gold2 == 0
    assert state.kingdoms[2].treasury_raid_attempts_this_turn == 1


def test_resolve_steal_tactic_treasury_raid_not_triggered_for_a_same_kingdom_king():
    state = _base_state()
    thief = LeaderState(
        1, kingdom_id=1, name="Thief", location=FIELD, advanced_abilities={AdvancedAbility.THIEF_TREASURY_RAIDS}
    )
    king = LeaderState(2, kingdom_id=1, name="King", location=FIELD, is_king=True)  # same kingdom as the thief
    state.add_leader(thief)
    state.add_leader(king)
    state.kingdoms[1].treasury = 1000
    item = state.add_item(Treasure.ABILITY_TACTICAL, owner_leader_id=2)

    outcome, gold_raided, _ = _resolve_steal_tactic(thief, _thief_combatant(), king, state, ScriptedRandom([0.06, 0.5, 0.5, 0.5]))

    assert outcome == "success"
    assert gold_raided == 0  # not a "foreign" king -- ordinary item theft instead
    assert state.items[item.item_id].owner_leader_id == 1
    assert state.kingdoms[1].treasury_raid_attempts_this_turn == 0


def test_resolve_steal_tactic_treasury_raid_not_triggered_against_a_hero():
    state = _base_state()
    thief = LeaderState(
        1, kingdom_id=1, name="Thief", location=FIELD, advanced_abilities={AdvancedAbility.THIEF_TREASURY_RAIDS}
    )
    victim = LeaderState(2, kingdom_id=2, name="Victim", location=FIELD)
    state.add_leader(thief)
    state.add_leader(victim)
    item = state.add_item(Treasure.ABILITY_TACTICAL, owner_leader_id=2)

    outcome, gold_raided, _ = _resolve_steal_tactic(thief, _thief_combatant(), victim, state, ScriptedRandom([0.1, 0.5, 0.5, 0.5]))

    assert outcome == "success"
    assert gold_raided == 0  # never a King -- the ability makes no difference here
    assert state.items[item.item_id].owner_leader_id == 1


def test_target_evades_via_sense_danger_requires_the_ability():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(
        2, kingdom_id=2, name="Target", location=FIELD, special_encounter_plan=(SearchTactic(Maneuver.FLEE),)
    )
    state.add_leader(challenger)
    state.add_leader(target)

    assert target_evades_via_sense_danger(state, target, challenger) is False


def test_target_evades_via_sense_danger_requires_flee_first_in_the_sep():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(
        2,
        kingdom_id=2,
        name="Target",
        location=FIELD,
        advanced_abilities={AdvancedAbility.SENSE_DANGER_TALENT},
        special_encounter_plan=(SearchTactic(Maneuver.MELEE),),
    )
    state.add_leader(challenger)
    state.add_leader(target)

    assert target_evades_via_sense_danger(state, target, challenger) is False


def test_target_evades_via_sense_danger_requires_an_unfriendly_challenger():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(
        2,
        kingdom_id=1,  # same kingdom as the challenger -- allied by construction
        name="Target",
        location=FIELD,
        advanced_abilities={AdvancedAbility.SENSE_DANGER_TALENT},
        special_encounter_plan=(SearchTactic(Maneuver.FLEE),),
    )
    state.add_leader(challenger)
    state.add_leader(target)

    assert target_evades_via_sense_danger(state, target, challenger) is False


def test_target_evades_via_sense_danger_true_when_all_conditions_met():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(
        2,
        kingdom_id=2,
        name="Target",
        location=FIELD,
        advanced_abilities={AdvancedAbility.SENSE_DANGER_TALENT},
        special_encounter_plan=(SearchTactic(Maneuver.FLEE),),
    )
    state.add_leader(challenger)
    state.add_leader(target)

    assert target_evades_via_sense_danger(state, target, challenger) is True


def test_target_evades_via_sense_danger_ignores_an_army_commanding_targets_own_sep():
    # [5.10]'s own scoping: the SEP is only "used" for a leader who
    # commands no armies -- an army-commanding target's own Flee-first
    # plan is never consulted here either.
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(
        2,
        kingdom_id=2,
        name="Target",
        location=FIELD,
        advanced_abilities={AdvancedAbility.SENSE_DANGER_TALENT},
        special_encounter_plan=(SearchTactic(Maneuver.FLEE),),
    )
    state.add_leader(challenger)
    state.add_leader(target)
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=2))

    assert target_evades_via_sense_danger(state, target, challenger) is False


def test_is_encounter_accepted_sense_danger_evasion_accepts_under_50_percent():
    assert (
        is_encounter_accepted(
            target_is_king=False,
            target_leads_army=False,
            challenger_is_king=False,
            mutual_encounter=False,
            rng=ScriptedRandom([0.3]),
            has_sense_danger_evasion=True,
        )
        is True
    )


def test_is_encounter_accepted_sense_danger_evasion_refuses_at_or_over_50_percent():
    assert (
        is_encounter_accepted(
            target_is_king=False,
            target_leads_army=False,
            challenger_is_king=False,
            mutual_encounter=False,
            rng=ScriptedRandom([0.7]),
            has_sense_danger_evasion=True,
        )
        is False
    )


def test_is_encounter_accepted_without_sense_danger_evasion_reproduces_the_default_case():
    # Non-regression: default False reproduces the pre-Phase-706 result
    # (unconditional accept) with no roll consumed.
    assert (
        is_encounter_accepted(
            target_is_king=False,
            target_leads_army=False,
            challenger_is_king=False,
            mutual_encounter=False,
            rng=ScriptedRandom([]),
        )
        is True
    )


def test_execute_challenge_sense_danger_talent_can_refuse_an_ordinary_encounter():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(
        2,
        kingdom_id=2,
        name="Target",
        location=FIELD,
        advanced_abilities={AdvancedAbility.SENSE_DANGER_TALENT},
        special_encounter_plan=(SearchTactic(Maneuver.FLEE),),
    )
    state.add_leader(challenger)
    state.add_leader(target)

    result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([0.7]))

    assert result.accepted is False
    assert result.reason == "encounter refused"


def test_execute_challenge_sense_danger_talent_still_allows_the_encounter_sometimes():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(
        2,
        kingdom_id=2,
        name="Target",
        location=FIELD,
        advanced_abilities={AdvancedAbility.SENSE_DANGER_TALENT},
        special_encounter_plan=(SearchTactic(Maneuver.FLEE),),
    )
    state.add_leader(challenger)
    state.add_leader(target)

    with patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([0.3, 0.0]))  # the second draw: her flight comes off

    assert result.accepted is True


def test_execute_challenge_sense_danger_talent_does_not_apply_to_allied_challengers():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(
        2,
        kingdom_id=1,  # same kingdom -- allied, so the Talent never applies regardless of the roll
        name="Target",
        location=FIELD,
        advanced_abilities={AdvancedAbility.SENSE_DANGER_TALENT},
        special_encounter_plan=(SearchTactic(Maneuver.FLEE),),
    )
    state.add_leader(challenger)
    state.add_leader(target)

    with patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([0.0]))  # the talent draws nothing for an ally: this is her flight, which comes off

    assert result.accepted is True


# -- execute_challenge: Phase 898 refusal-to-Meet ([5.6]) --------------


def test_execute_challenge_cowardly_target_refuses_a_strong_challenger():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD, temper=Temper.COWARDLY)
    state.add_leader(challenger)
    state.add_leader(target)
    state.add_army(ArmyState(101, 1, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=1))

    # Cowardly + a challenger who leads an army -> refusal_to_meet_chance
    # is the range's own high end, 100% -- any roll refuses.
    result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([0.99]))

    assert result.accepted is False
    assert result.reason == "encounter refused"
    assert result.refused_by_temper is Temper.COWARDLY


def test_execute_challenge_cowardly_target_still_accepts_when_the_refusal_roll_misses():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD, temper=Temper.COWARDLY)
    state.add_leader(challenger)
    state.add_leader(target)
    # A Cowardly character refuses when the draw is above his estimate of winning (here 0.8): 0.51 is not.
    with patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ), patch("ak_engine.turn.challenge_execution.augur_combat_win_estimate", return_value=0.8):
        result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([0.51]))

    assert result.accepted is True


def test_execute_challenge_a_cowardly_challenger_can_turn_his_own_challenge_down():
    # AK.OVR's check runs for both characters of a meeting of two characters, the first one first.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD, temper=Temper.COWARDLY))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD))

    with patch("ak_engine.turn.challenge_execution.augur_combat_win_estimate", return_value=0.3):
        result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([0.9]))

    assert result.accepted is False
    assert result.reason == "encounter refused"
    assert result.refused_by_challenger is True
    assert result.refused_by_temper is Temper.COWARDLY


def test_execute_challenge_the_target_is_checked_only_when_the_challenger_goes_on():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD, temper=Temper.CAUTIOUS))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD, temper=Temper.COWARDLY))

    # The Cautious challenger draws 0.1 (not above (0.5 + 1) / 2): he goes on; the Cowardly target draws 0.9 (above 0.5).
    with patch("ak_engine.turn.challenge_execution.augur_combat_win_estimate", return_value=0.5):
        result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([0.1, 0.9]))

    assert result.accepted is False
    assert result.refused_by_challenger is False
    assert result.refused_by_temper is Temper.COWARDLY


def test_execute_challenge_the_refusal_check_does_not_look_at_the_plan():
    # In the original the plan lists are not loaded when the check is made: a Talk first is checked like a Melee first.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Target", location=FIELD, temper=Temper.COWARDLY))

    with patch("ak_engine.turn.challenge_execution.augur_combat_win_estimate", return_value=0.2):
        result = execute_challenge(state, 1, _talk_then_melee_request(2), rng=ScriptedRandom([0.9]))

    assert result.accepted is False
    assert result.refused_by_temper is Temper.COWARDLY


def test_execute_challenge_king_target_never_refuses_via_temper():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True, temper=Temper.COWARDLY)
    state.add_leader(challenger)
    state.add_leader(target)
    state.add_army(ArmyState(101, 1, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=1))

    # A King target only ever accepts via mutual_encounter ([3.12]) -- the
    # point here is that a guaranteed-refusal Temper roll (0.99, a
    # Cowardly target of a strong challenger) never even fires against a
    # King, so this stays accepted.
    with patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([0.99]), mutual_encounter=True)

    assert result.accepted is True


def test_execute_challenge_berserk_target_never_refuses():
    state = _base_state()
    challenger = LeaderState(1, kingdom_id=1, name="Challenger", location=FIELD)
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD, temper=Temper.BERSERK)
    state.add_leader(challenger)
    state.add_leader(target)
    state.add_army(ArmyState(101, 1, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=1))

    with patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([0.0]))

    assert result.accepted is True


def test_execute_challenge_spy_assassinate_bypasses_the_temper_refusal_gate():
    state = _base_state()
    challenger = LeaderState(
        1, kingdom_id=1, name="Assassin", location=FIELD, advanced_abilities={AdvancedAbility.SPY_ASSASSINATE}
    )
    target = LeaderState(2, kingdom_id=2, name="Target", location=FIELD, is_king=True, temper=Temper.COWARDLY)
    state.add_leader(challenger)
    state.add_leader(target)
    state.add_army(ArmyState(101, 1, ArmyType.GARRISON, Quality.GREEN, FIELD, commanded_by=1))

    with patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        result = execute_challenge(state, 1, _melee_request(2), rng=ScriptedRandom([]))

    assert result.accepted is True


def test_is_encounter_accepted_treasury_raid_attempt_bypasses_king_refusal():
    assert (
        is_encounter_accepted(
            target_is_king=True,
            target_leads_army=False,
            challenger_is_king=False,
            mutual_encounter=False,
            rng=ScriptedRandom([]),
            is_treasury_raid_attempt=True,
        )
        is True
    )


def test_execute_challenge_treasury_raid_remote_co_location_via_still_owned_home_province():
    state = _base_state()
    state.kingdoms[2].treasury = 1000
    thief = LeaderState(
        1, kingdom_id=1, name="Thief", location=FIELD, advanced_abilities={AdvancedAbility.THIEF_TREASURY_RAIDS}
    )
    king = LeaderState(2, kingdom_id=2, name="King", location=ELSEWHERE, is_king=True)  # king is elsewhere
    state.add_leader(thief)
    state.add_leader(king)
    # Kingdom 2's own home province (FIELD, per _base_state()) still belongs to it.
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)):
        result = execute_challenge(state, 1, _steal_request(2), rng=ScriptedRandom([0.06, 0.5, 0.5, 0.5]))

    assert result.accepted is True
    assert result.gold_raided == 312


def test_execute_challenge_treasury_raid_remote_co_location_requires_the_ability():
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)  # no ability
    king = LeaderState(2, kingdom_id=2, name="King", location=ELSEWHERE, is_king=True)
    state.add_leader(thief)
    state.add_leader(king)
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))

    result = execute_challenge(state, 1, _steal_request(2), rng=ScriptedRandom([]))

    assert result.accepted is False
    assert result.reason == "not co-located"


def test_execute_challenge_treasury_raid_remote_co_location_requires_the_kingdom_still_own_it():
    state = _base_state()
    thief = LeaderState(
        1, kingdom_id=1, name="Thief", location=FIELD, advanced_abilities={AdvancedAbility.THIEF_TREASURY_RAIDS}
    )
    king = LeaderState(2, kingdom_id=2, name="King", location=ELSEWHERE, is_king=True)
    state.add_leader(thief)
    state.add_leader(king)
    # Kingdom 2's own home province has since been captured by kingdom 1.
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))

    result = execute_challenge(state, 1, _steal_request(2), rng=ScriptedRandom([]))

    assert result.accepted is False
    assert result.reason == "not co-located"


def test_execute_challenge_treasury_raid_bypasses_the_king_refusal_even_when_co_located():
    state = _base_state()
    state.kingdoms[2].treasury = 1000
    thief = LeaderState(
        1, kingdom_id=1, name="Thief", location=FIELD, advanced_abilities={AdvancedAbility.THIEF_TREASURY_RAIDS}
    )
    king = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True)  # co-located
    state.add_leader(thief)
    state.add_leader(king)

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)):
        result = execute_challenge(state, 1, _steal_request(2), rng=ScriptedRandom([0.06, 0.5, 0.5, 0.5]))

    assert result.accepted is True
    assert result.gold_raided == 312


def test_execute_challenge_steal_only_plan_now_actually_attempts_the_steal():
    # Phase 305/306's own "consciously-not-fixed gap" corrected: a
    # Steal-only plan used to bypass resolve_challenge_combat() entirely
    # (accepted=True, combat_occurred=False, Steal never fires).
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    victim = LeaderState(2, kingdom_id=2, name="Victim", location=FIELD)
    state.add_leader(thief)
    state.add_leader(victim)

    with patch(
        "ak_engine.turn.challenge_execution._resolve_steal_tactic", return_value=("evaded", 0, [])
    ) as mock_steal, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        result = execute_challenge(state, 1, _steal_request(2), rng=ScriptedRandom([]))

    assert mock_steal.called
    assert result.accepted is True
    assert result.combat_occurred is True
    assert result.steal_outcome == "evaded"


def test_execute_challenge_steal_only_plan_against_a_king_is_accepted_without_the_ability():
    # [3.12] "Queste limitazioni non valgono se il Piano d'Incontro non prevede tattiche di combattimento o incantesimi":
    # a Steal-only plan meets a King (user report 2026-12-21: Encounter always failed against Kings and army leaders).
    state = _base_state()
    thief = LeaderState(1, kingdom_id=1, name="Thief", location=FIELD)
    king = LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True)
    state.add_leader(thief)
    state.add_leader(king)

    result = execute_challenge(state, 1, _steal_request(2), rng=random.Random(3))

    assert result.accepted is True
    assert result.steal_outcome is not None


def test_execute_challenge_steal_plan_with_a_combat_tactic_against_a_king_is_still_refused():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Thief", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="King", location=FIELD, is_king=True))
    request = ChallengeRequest(
        target_character_id=2, unconfirmed_extra0=0,
        tactics=[SearchTactic(Maneuver.STEAL), SearchTactic(Maneuver.MELEE)],
    )

    result = execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    assert result.accepted is False
    assert result.reason == "encounter refused"
    assert result.refused_by_temper is None  # a King's refusal is not a temper refusal


def _give_request(target_id: int, item_id: int, *following: Maneuver) -> ChallengeRequest:
    tactics = [SearchTactic(Maneuver.GIVE, item_id)]
    tactics += [SearchTactic(m) for m in following]
    return ChallengeRequest(target_character_id=target_id, unconfirmed_extra0=0, tactics=tactics)


def test_execute_challenge_give_only_plan_transfers_an_owned_item_to_the_target():
    # Rulebook (2026-11-01): "si può dare qualsiasi numero di oggetti a
    # chiunque si incontra" -- needed the same has_combat_intent gate
    # widening Steal already got above, or this never reaches resolve_
    # challenge_combat() at all.
    state = _base_state()
    giver = LeaderState(1, kingdom_id=1, name="Giver", location=FIELD)
    recipient = LeaderState(2, kingdom_id=2, name="Recipient", location=FIELD)
    state.add_leader(giver)
    state.add_leader(recipient)
    item = state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=1)

    with patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        result = execute_challenge(state, 1, _give_request(2, item.item_id), rng=ScriptedRandom([]))

    assert result.accepted is True
    assert result.combat_occurred is False  # a visit with gifts: no melee follows (2026-12-23)
    assert state.items[item.item_id].owner_leader_id == 2


def test_execute_challenge_give_tactic_is_a_noop_without_real_ownership():
    # Defense in depth: a tampered/stale item id the giver doesn't
    # actually own is silently skipped, same as search_execution.py's
    # own unrelated Druidic-Trades GIVE handler.
    state = _base_state()
    giver = LeaderState(1, kingdom_id=1, name="Giver", location=FIELD)
    recipient = LeaderState(2, kingdom_id=2, name="Recipient", location=FIELD)
    state.add_leader(giver)
    state.add_leader(recipient)
    item = state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=2)  # already the recipient's own item

    with patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        execute_challenge(state, 1, _give_request(2, item.item_id), rng=ScriptedRandom([]))

    assert state.items[item.item_id].owner_leader_id == 2  # unchanged


def test_execute_challenge_give_tactic_never_transfers_gold():
    # Rulebook's own explicit exclusion: "Non è però possibile scambiare
    # oggetti per denaro" -- there's no gold-sub-object reading in the
    # new branch at all, confirmed by a sub_object that doesn't resolve
    # to any real item leaving the giver's own treasury untouched.
    state = _base_state()
    giver = LeaderState(1, kingdom_id=1, name="Giver", location=FIELD)
    recipient = LeaderState(2, kingdom_id=2, name="Recipient", location=FIELD)
    state.add_leader(giver)
    state.add_leader(recipient)
    state.kingdoms[1].treasury = 50

    with patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)
    ):
        execute_challenge(state, 1, _give_request(2, 999), rng=ScriptedRandom([]))

    assert state.kingdoms[1].treasury == 50


def test_resolve_challenge_combat_give_tactic_is_a_safe_noop_with_no_caster_leaderstate():
    # Bug fix: a garrison-commander side (Phase 291's own Duel reuse,
    # caster_leader=None) used to crash with AttributeError evaluating
    # item.owner_leader_id == caster_leader.leader_id -- every other
    # tactic branch in this function already tolerates a None caster.
    state, caster_leader, caster, target_leader, target = _combatants()
    item = state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=caster_leader.leader_id)
    tactics = [SearchTactic(Maneuver.GIVE, item.item_id)]

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)):
        resolve_challenge_combat(tactics, None, caster, target_leader, target, state, ScriptedRandom([]))

    assert state.items[item.item_id].owner_leader_id == caster_leader.leader_id  # unchanged, no crash


def test_resolve_challenge_combat_give_tactic_never_transfers_the_valhalla_visitors_own_fixed_item():
    state, caster_leader, caster, target_leader, target = _combatants()
    item = state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=caster_leader.leader_id)
    caster_leader.valhalla_fixed_item_id = item.item_id
    tactics = [SearchTactic(Maneuver.GIVE, item.item_id)]

    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel", return_value=EncounterCombatResult(winner=None, rounds=1)):
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([]))

    assert state.items[item.item_id].owner_leader_id == caster_leader.leader_id  # never transferred


def test_execute_challenge_archery_experience_is_for_the_attempt_melee_only_for_a_hit():
    # Rulebook [3.13] "per tattica tentata" -- user decision 2026-11-23, Archery only: every arrow
    # missing still credits Archery, while Melee needs a swing that actually landed.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    tactics = [SearchTactic(Maneuver.SHOOT)]

    with patch("ak_engine.turn.challenge_execution.resolve_challenge_combat") as mock_resolve, patch(
        "ak_engine.turn.challenge_execution.add_experience"
    ) as mock_add_experience:
        mock_resolve.return_value = ChallengeCombatOutcome(
            winner=None,
            fire_arrow_shots=(FireArrowShot(shooter="a", hit=False, damage=0),),
            melee_swings=(MeleeSwing(attacker="a", hit=False, damage=0), MeleeSwing(attacker="b", hit=False, damage=0)),
        )
        execute_challenge(state, 1, ChallengeRequest(target_character_id=2, unconfirmed_extra0=0, tactics=tactics))

    credited = [(call.args[0].leader_id, call.args[1]) for call in mock_add_experience.call_args_list]
    assert credited == [(1, Ability.ARCHERY)]


@pytest.mark.parametrize("combat_range_name", ["SPELL_RANGE", "BOW_RANGE", "MELEE_RANGE"])
def test_telekinetic_storm_hurts_the_caster_according_to_the_range_it_is_cast_from(combat_range_name):
    # [4.22.5]: "se egli si trova in zona di mischia, riceve da 4 a 16 punti danno; da 2 a 8 se è a
    # portata d'arco e da 1 a 4 se è a portata di incantesimo."
    from ak_engine.turn.encounter import CombatRange

    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 4, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.TELEK_STORM.value)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_telekinetic_storm_victim_damage", return_value=0
    ), patch("ak_engine.turn.challenge_execution.roll_telekinetic_storm_caster_damage", return_value=0) as mock_self_damage:
        _resolve_personal_combat_cast(
            caster,
            caster_leader,
            target,
            target_leader,
            tactic,
            state,
            ScriptedRandom([0.1]),
            is_first_tactic=True,
            cast_slots_used={},
            cast_spells_attempted=set(),
            combat_range=CombatRange[combat_range_name],
        )

    assert mock_self_damage.call_args.args[0] is CombatRange[combat_range_name]


def _telekinetic_storm_hit_points(victim_damage: int, self_damage: int, *, caster_armor: int, target_armor: int):
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 4, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    caster.hit_points = target.hit_points = 100
    caster.damage_reduction, target.damage_reduction = caster_armor, target_armor
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_telekinetic_storm_victim_damage", return_value=victim_damage
    ), patch("ak_engine.turn.challenge_execution.roll_telekinetic_storm_caster_damage", return_value=self_damage):
        _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, SearchTactic(Maneuver.CAST, Spell.TELEK_STORM.value), state,
            ScriptedRandom([0.1]), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
        )
    return 100 - target.hit_points, 100 - caster.hit_points


def test_the_defenders_armor_takes_a_point_off_telekinetic_storm_damage_to_either_side():
    # AK.OVR 0x6884 (every spell's damage routine), checked in the emulator: the Defender loses one point less of any
    # damage of 2 or more -- the victim's, and the caster's own backlash too -- and a single point stays.
    assert _telekinetic_storm_hit_points(10, 6, caster_armor=0, target_armor=0) == (10, 6)
    assert _telekinetic_storm_hit_points(10, 6, caster_armor=0, target_armor=1) == (9, 6)
    assert _telekinetic_storm_hit_points(10, 6, caster_armor=1, target_armor=0) == (10, 5)
    assert _telekinetic_storm_hit_points(10, 1, caster_armor=1, target_armor=0) == (10, 1)
    assert _telekinetic_storm_hit_points(4, 2, caster_armor=1, target_armor=1) == (3, 1)


def test_kill_enemy_used_in_an_encounter_plan_is_always_halved_by_its_own_coin_toss():
    # User ruling 2026-11-25: the halving of Kill Enemy applies to its use in an encounter plan. In AK.OVR (0x7CC0)
    # it is the spell's own coin toss once the ordinary cast roll has succeeded, never a cut of that roll.
    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 4, 9))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    tactic = SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True) as roll, patch(
        "ak_engine.turn.challenge_execution.kill_enemy_backfires", return_value=True
    ) as coin, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as duel:
        duel.return_value = EncounterCombatResult(winner=None, rounds=1)
        _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, ScriptedRandom([0.5]),
            is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
        )

    assert "success_chance_multiplier" not in roll.call_args.kwargs
    assert coin.called

    # a cast roll that fails does nothing at all: no coin toss, no retaliation
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=False), patch(
        "ak_engine.turn.challenge_execution.kill_enemy_backfires"
    ) as coin2, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as duel2:
        outcome = _resolve_personal_combat_cast(
            caster, caster_leader, target, target_leader, tactic, state, ScriptedRandom([0.5]),
            is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
        )

    assert outcome is None
    assert not coin2.called
    assert not duel2.called


# -- a wandering monster as the target of the character's spells: the species rules (user audit 2026-11-26) --


def _cast_at_a_monster(spell, monster, *, skills=None, caster_kwargs=None, target_hit_points=30, mirror=None):
    """The character casts ``spell`` at a wandering ``monster`` (target_monster=...). Returns what the
    cast resolver gave back plus the two combatants and the caster leader."""

    from ak_engine.models.monster import MONSTER_NAMES

    state = _base_state()
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=skills, **(caster_kwargs or {}))
    state.add_leader(caster_leader)
    stand_in = LeaderState(-1000, None, MONSTER_NAMES[monster], FIELD)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(stand_in, state)
    target.hit_points = target_hit_points
    tactic = SearchTactic(Maneuver.CAST, spell.value)
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True):
        outcome = _resolve_personal_combat_cast(
            caster,
            caster_leader,
            target,
            stand_in,
            tactic,
            state,
            ScriptedRandom([0.5] * 20),
            is_first_tactic=True,
            cast_slots_used={},
            cast_spells_attempted=set(),
            target_monster=monster,
        )
    return outcome, caster, target, caster_leader


def test_telekinetic_storm_is_useless_against_a_submarine_monster_and_costs_the_caster_nothing():
    from ak_engine.models.monster import Monster

    _outcome, caster, target, _leader = _cast_at_a_monster(
        Spell.TELEK_STORM, Monster.GI_OCTOPUS, skills=_skills_with(Ability.PSYCHIC, 4, 9)
    )
    assert target.hit_points == 30 and caster.hit_points == CHARACTER_HIT_POINTS
    _outcome, caster, target, _leader = _cast_at_a_monster(
        Spell.TELEK_STORM, Monster.TROLL, skills=_skills_with(Ability.PSYCHIC, 4, 9)
    )
    assert target.hit_points < 30


def test_fireball_spares_a_submarine_monster_unless_the_caster_has_enhanced_elemental_spells():
    from ak_engine.models.advanced_ability import AdvancedAbility
    from ak_engine.models.monster import Monster

    skills = _skills_with(Ability.ELEMENTAL, 4, 9)
    _o, _c, target, _l = _cast_at_a_monster(Spell.FIREBALL, Monster.ELASMOSAURUS, skills=skills)
    assert target.hit_points == 30
    _o, _c, target, _l = _cast_at_a_monster(
        Spell.FIREBALL,
        Monster.ELASMOSAURUS,
        skills=skills,
        caster_kwargs={"advanced_abilities": {AdvancedAbility.ENHANCED_COMBAT_EL_SPELLS}},
    )
    assert target.hit_points < 30


def test_spiritwrack_is_ineffective_against_mechanical_and_undead_monsters_and_halved_against_animals():
    from ak_engine.models.monster import Monster

    skills = _skills_with(Ability.WHITE, 4, 9)
    with patch("ak_engine.turn.challenge_execution.spiritwrack_melee_damage_reduction", return_value=1.0) as reduction:
        for monster, immune, animal in (
            (Monster.GOLEM, True, False),
            (Monster.GI_AMOEBA, True, False),
            (Monster.GARGOYLE, False, False),  # base alignment Evil, not Mechanical
            (Monster.VAMPIRE, True, False),
            (Monster.GI_SPIDER, False, True),
            (Monster.BEHOLDER, False, True),
            (Monster.GRYPHON, False, False),  # tier 2 in the original, no longer "animal"
            (Monster.TROLL, False, False),
        ):
            _cast_at_a_monster(Spell.SPIRITWRACK, monster, skills=skills)
            kwargs = reduction.call_args.kwargs
            assert (kwargs["target_is_immune"], kwargs["target_is_animal_intelligence"]) == (immune, animal), monster


def test_spiritwrack_is_ineffective_against_undead_and_mechanical_aligned_characters():
    # AK.OVR 0x74FC: the same two tests as for monsters (Undead / Mechanical alignment) apply to a character.
    for alignment, immune in ((Alignment.UNDEAD, True), (Alignment.MECHANICAL, True), (Alignment.EVIL, False)):
        state = _base_state()
        caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.WHITE, 4, 9))
        target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=alignment)
        state.add_leader(caster_leader)
        state.add_leader(target_leader)
        caster = _leader_combatant(caster_leader, state)
        target = _leader_combatant(target_leader, state)
        with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
            "ak_engine.turn.challenge_execution.spiritwrack_melee_damage_reduction", return_value=1.0
        ) as reduction:
            _resolve_personal_combat_cast(
                caster, caster_leader, target, target_leader, SearchTactic(Maneuver.CAST, Spell.SPIRITWRACK.value), state,
                ScriptedRandom([0.5] * 4), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
            )
        assert reduction.call_args.kwargs["target_is_immune"] is immune, alignment


def test_hand_of_death_is_ineffective_against_mechanical_monsters_too():
    from ak_engine.models.monster import Monster

    skills = _skills_with(Ability.NECROMANCY, 3, 9)
    # AK.OVR's table (+ Imp and Rakshasha by the user's ruling): Titan, Genie and the Giant Amoeba are in; the
    # Gargoyle (base alignment Evil) is out.
    for monster, immune in (
        (Monster.GOLEM, True), (Monster.IMP, True), (Monster.RAKSHASHA, True), (Monster.TITAN, True),
        (Monster.GENIE, True), (Monster.GI_AMOEBA, True), (Monster.GARGOYLE, False), (Monster.TROLL, False),
    ):
        with patch("ak_engine.turn.challenge_execution.resolve_hand_of_death_channel") as channel:
            channel.return_value = type("R", (), {"winner": None, "squeeze_hits": (), "interrupt_damage": 0})()
            _cast_at_a_monster(Spell.HAND_OF_DEATH, monster, skills=skills)
            assert channel.call_args.kwargs["target_is_immune"] is immune, monster


def test_kill_enemy_always_turns_an_unkillable_monster_berserk_once_the_cast_succeeds():
    # AK.OVR 0x7CC0 with the original's species table (shared with Hand of Death): no coin toss for those species.
    from ak_engine.models.monster import Monster

    skills = _skills_with(Ability.NECROMANCY, 3, 9)
    for monster, unkillable in ((Monster.TITAN, True), (Monster.IMP, True), (Monster.GI_AMOEBA, True), (Monster.TROLL, False)):
        state = _base_state()
        caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=skills)
        state.add_leader(caster_leader)
        stand_in = LeaderState(-1000, None, "monster", FIELD)
        caster = _leader_combatant(caster_leader, state)
        target = _leader_combatant(stand_in, state)
        with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
            "ak_engine.turn.challenge_execution.kill_enemy_backfires", return_value=False
        ) as coin, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as duel:
            duel.return_value = EncounterCombatResult(winner=None, rounds=1)
            _resolve_personal_combat_cast(
                caster, caster_leader, target, stand_in, SearchTactic(Maneuver.CAST, Spell.KILL_ENEMY.value), state,
                ScriptedRandom([0.5] * 4), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
                target_monster=monster,
            )
        assert coin.call_args.kwargs == {"target_is_unkillable": unkillable}, monster


def test_ice_suspension_crashes_flying_monsters_and_spares_demons():
    from ak_engine.models.monster import Monster

    skills = _skills_with(Ability.ELEMENTAL, 3, 9)
    _o, caster, target, _l = _cast_at_a_monster(Spell.ICE_SUSPEND, Monster.ROC, skills=skills)
    assert target.hit_points < 30  # a flying monster crashes whatever its hit points
    assert caster.bonus_unanswered_attacks > 0
    outcome, caster, target, _l = _cast_at_a_monster(Spell.ICE_SUSPEND, Monster.BAL_DEMON, skills=skills, target_hit_points=1)
    assert outcome is None and target.hit_points == 1 and caster.bonus_unanswered_attacks == 0
    outcome, caster, _t, _l = _cast_at_a_monster(Spell.ICE_SUSPEND, Monster.TROLL, skills=skills, target_hit_points=1)
    # frozen: no win on the spot (user ruling 2026-12-20); three free rounds while it struggles in the ice
    assert outcome is None and caster.bonus_unanswered_attacks == 3 and caster.ice_bonus_rounds == 3


def test_mirror_image_against_a_monster_uses_its_species_intelligence_and_no_leader_bonus():
    from ak_engine.models.monster import Monster
    from ak_engine.turn.encounter import MIRROR_IMAGE_MONSTER_INTELLIGENCE_TIER

    with patch("ak_engine.turn.challenge_execution.resolve_mirror_image_duel") as duel:
        duel.return_value = type("D", (), {"winner": None})()
        _cast_at_a_monster(Spell.MIRROR_IMAGE, Monster.GI_SPIDER, skills=_skills_with(Ability.ILLUSION, 4, 9))
    args = duel.call_args
    assert args.args[2] is MIRROR_IMAGE_MONSTER_INTELLIGENCE_TIER[Monster.GI_SPIDER]
    assert args.kwargs["opponent_disbelief_bonus"] == 0.0


def test_mirror_image_between_characters_gets_no_sage_or_illusion_bonus_from_either_side():
    from ak_engine.models.enums import Ability as A

    state = _base_state()
    raw_caster = [0] * 30
    raw_caster[A.ILLUSION.value * 2] = 5  # the caster's own Illusion must not make the opponent doubt
    raw_caster[A.SAGE.value * 2] = 5
    raw_target = [0] * 30
    raw_target[A.SAGE.value * 2] = 3
    caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=SkillTable(raw_caster))
    target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD, skills=SkillTable(raw_target))
    state.add_leader(caster_leader)
    state.add_leader(target_leader)
    caster = _leader_combatant(caster_leader, state)
    target = _leader_combatant(target_leader, state)
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_mirror_image_duel"
    ) as duel:
        duel.return_value = type("D", (), {"winner": None})()
        _resolve_personal_combat_cast(
            caster,
            caster_leader,
            target,
            target_leader,
            SearchTactic(Maneuver.CAST, Spell.MIRROR_IMAGE.value),
            state,
            ScriptedRandom([0.5] * 10),
            is_first_tactic=True,
            cast_slots_used={},
            cast_spells_attempted=set(),
        )
    # AK.OVR 0xE11C has no Sage/Illusion term: neither the opponent's nor the caster's skills count
    assert duel.call_args.kwargs["opponent_disbelief_bonus"] == 0.0


def test_challenge_charm_does_nothing_against_a_mechanical_opponent():
    # AK.OVR 0x862B: the cast is made, but a Mechanical-aligned opponent is unaffected.
    for alignment, expected in ((Alignment.MECHANICAL, None), (Alignment.GOOD, "fled")):
        state = _base_state()
        caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9))
        target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=alignment)
        state.add_leader(caster_leader)
        state.add_leader(target_leader)
        caster = _leader_combatant(caster_leader, state)
        target = _leader_combatant(target_leader, state)
        with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True):
            outcome = _resolve_personal_combat_cast(
                caster, caster_leader, target, target_leader, SearchTactic(Maneuver.CAST, Spell.CHARM.value), state,
                ScriptedRandom([0.5] * 4), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
            )
        assert outcome == expected, alignment


def test_challenge_charm_does_nothing_to_a_lich_that_drifted_to_mechanical():
    # AK.OVR 0xAC2: a Lich is Mechanical one time in four (the others Undead or Hellish) and Charm then does nothing.
    for roll, expected in ((0.1, None), (0.6, "fled")):
        state = _base_state()
        caster_leader = LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.PSYCHIC, 5, 9))
        target_leader = LeaderState(2, kingdom_id=2, name="B", location=FIELD)
        state.add_leader(caster_leader)
        state.add_leader(target_leader)
        caster = _leader_combatant(caster_leader, state)
        target = _leader_combatant(target_leader, state)
        with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True):
            outcome = _resolve_personal_combat_cast(
                caster, caster_leader, target, target_leader, SearchTactic(Maneuver.CAST, Spell.CHARM.value), state,
                ScriptedRandom([roll]), is_first_tactic=True, cast_slots_used={}, cast_spells_attempted=set(),
                target_monster=Monster.LICH,
            )
        assert outcome == expected, roll


def test_resolve_challenge_combat_a_monster_that_runs_by_temper_ends_the_melee_with_the_hero_holding_the_field():
    state, caster_leader, caster, target_leader, target = _combatants()
    with patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner=None, rounds=2, fled_side="b")
        outcome = resolve_challenge_combat(
            [SearchTactic(Maneuver.MELEE)], caster_leader, caster, target_leader, target, state, ScriptedRandom([])
        )
    assert outcome.target_fled is True and outcome.winner == "a" and outcome.fled is False


# -- The opponent closes in while the caster casts; refused shots; chronology ----


def _stub_cast(caster, caster_leader, target, target_leader, tactic, state, rng, *, cast_events=None, **kwargs):
    from ak_engine.turn.challenge_execution import CombatCastEvent

    cast_events.append(CombatCastEvent(caster.name, target.name, Spell(tactic.sub_object), True, 0, 0))
    return None


def test_opponent_with_no_plan_closes_in_while_the_caster_casts_then_a_shot_is_refused():
    state, caster_leader, caster, target_leader, target = _combatants()
    caster.archery_skill = 1
    tactics = [
        SearchTactic(Maneuver.CAST, Spell.TELEK_STORM.value),
        SearchTactic(Maneuver.CAST, Spell.PSYCHIC_BLAST.value),
        SearchTactic(Maneuver.SHOOT),
    ]

    with patch("ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=_stub_cast), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel, patch("ak_engine.turn.challenge_execution.resolve_fire_arrow_duel") as mock_shoot:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.5] * 40))

    kinds = [(marker[0], marker[1], marker[2]) for marker in outcome.round_markers if marker[0] != "round"]
    assert kinds == [
        ("close", "b", CombatRange.BOW_RANGE),
        ("close", "b", CombatRange.MELEE_RANGE),
        ("skip_shot", "a", None),
    ]
    assert not mock_shoot.called  # nobody can shoot in the melee zone: the plan goes on, to the default melee
    assert mock_duel.called


def test_the_one_with_the_higher_talent_acts_first_in_the_round():
    # The caster's Psychic spell (skill 3) against an opponent who only closes in (Melee 0): the spell comes first,
    # so the opponent's move is recorded after one cast. Reverse the talents and he moves before the cast.
    psychic_high = _skills_with(Ability.PSYCHIC, 3, 3)
    melee_high = _skills_with(Ability.MELEE, 3, 3)
    tactics = [SearchTactic(Maneuver.CAST, Spell.PSYCHIC_BLAST.value)]

    def run(caster_skills, target_skills):
        state, caster_leader, caster, target_leader, target = _combatants(
            caster_kwargs={"skills": caster_skills}, target_kwargs={"skills": target_skills}
        )
        with patch("ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=_stub_cast), patch(
            "ak_engine.turn.challenge_execution.resolve_melee_duel"
        ) as mock_duel:
            mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
            outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.5] * 40))
        return [marker for marker in outcome.round_markers if marker[0] == "close" and marker[1] == "b"][0]

    assert run(psychic_high, SkillTable([0] * 30))[3] == 1  # cast first: one cast had happened when he moved
    assert run(SkillTable([0] * 30), melee_high)[3] == 0  # he moves first: no cast yet


def test_an_equal_talent_is_settled_by_a_stream_of_its_own_not_the_dice():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.CAST, Spell.PSYCHIC_BLAST.value)]
    with patch("ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=_stub_cast), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        rng = ScriptedRandom([])  # would raise IndexError if the tie drew from it
        resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, rng)


def _stub_cast_logging_side(caster, caster_leader, target, target_leader, tactic, state, rng, *, cast_events=None, **kwargs):
    from ak_engine.turn.challenge_execution import CombatCastEvent

    cast_events.append(
        CombatCastEvent(caster.name, target.name, Spell(tactic.sub_object), True, 0, 0, by_target=bool(kwargs.get("is_defensive")))
    )
    return None


def test_crossed_casts_go_in_order_of_magic_talent():
    psychic_high = _skills_with(Ability.PSYCHIC, 3, 3)
    caster_tactics = [SearchTactic(Maneuver.CAST, Spell.TELEK_STORM.value)]
    target_plan = [SearchTactic(Maneuver.CAST, Spell.PSYCHIC_BLAST.value)]

    def order(caster_skills, target_skills):
        state, caster_leader, caster, target_leader, target = _combatants(
            caster_kwargs={"skills": caster_skills}, target_kwargs={"skills": target_skills}
        )
        with patch(
            "ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=_stub_cast_logging_side
        ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
            mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
            outcome = resolve_challenge_combat(
                caster_tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.5] * 40),
                target_tactics=list(target_plan),
            )
        return [event.by_target for event in outcome.cast_events]

    assert order(SkillTable([0] * 30), psychic_high) == [True, False]  # his Psychic 3 against nothing: he casts first
    assert order(psychic_high, SkillTable([0] * 30)) == [False, True]  # the other way round


def test_a_crossed_cast_tie_does_not_draw_from_the_dice():
    state, caster_leader, caster, target_leader, target = _combatants()
    with patch(
        "ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=_stub_cast_logging_side
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            [SearchTactic(Maneuver.CAST, Spell.TELEK_STORM.value)], caster_leader, caster, target_leader, target, state,
            ScriptedRandom([]), target_tactics=[SearchTactic(Maneuver.CAST, Spell.PSYCHIC_BLAST.value)],
        )

    assert len(outcome.cast_events) == 2


# -- A spell that hurts the other caster can dissolve the spell he was about to cast ([5.1]) ----------


def _damaging_stub_cast(caster, caster_leader, target, target_leader, tactic, state, rng, *, cast_events=None, **kwargs):
    from ak_engine.turn.challenge_execution import CombatCastEvent

    cast_events.append(
        CombatCastEvent(caster.name, target.name, Spell(tactic.sub_object), True, 4, 0, by_target=bool(kwargs.get("is_defensive")))
    )
    return None


def _crossed_casts_with_disruption(caster_skills, target_skills, disrupted):
    state, caster_leader, caster, target_leader, target = _combatants(
        caster_kwargs={"skills": caster_skills}, target_kwargs={"skills": target_skills}
    )
    with patch("ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=_damaging_stub_cast), patch(
        "ak_engine.turn.challenge_execution._resolve_cast_disruption", return_value=disrupted
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        return resolve_challenge_combat(
            [SearchTactic(Maneuver.CAST, Spell.TELEK_STORM.value)], caster_leader, caster, target_leader, target, state,
            ScriptedRandom([0.5] * 40), target_tactics=[SearchTactic(Maneuver.CAST, Spell.PSYCHIC_BLAST.value)],
        )


def test_the_damage_of_the_quicker_spell_can_dissolve_the_other_one_caster_first():
    psychic_high = _skills_with(Ability.PSYCHIC, 3, 3)

    outcome = _crossed_casts_with_disruption(psychic_high, SkillTable([0] * 30), disrupted=True)

    assert [(event.by_target, event.disrupted) for event in outcome.cast_events] == [(False, False), (True, True)]


def test_the_damage_of_the_quicker_spell_can_dissolve_the_other_one_target_first():
    psychic_high = _skills_with(Ability.PSYCHIC, 3, 3)

    outcome = _crossed_casts_with_disruption(SkillTable([0] * 30), psychic_high, disrupted=True)

    assert [(event.by_target, event.disrupted) for event in outcome.cast_events] == [(True, False), (False, True)]


def test_without_a_dissolution_both_spells_come_off():
    psychic_high = _skills_with(Ability.PSYCHIC, 3, 3)

    outcome = _crossed_casts_with_disruption(psychic_high, SkillTable([0] * 30), disrupted=False)

    assert [event.disrupted for event in outcome.cast_events] == [False, False]
    assert all(event.succeeded for event in outcome.cast_events)


def test_a_reactive_swing_that_dissolves_a_cast_in_the_melee_zone_is_recorded():
    state, caster_leader, caster, target_leader, target = _combatants()
    tactics = [SearchTactic(Maneuver.CAST, Spell.TELEK_STORM.value)] * 3  # the opponent is in melee by the third

    with patch("ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=_stub_cast), patch(
        "ak_engine.turn.challenge_execution._resolve_cast_disruption", return_value=True
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(tactics, caster_leader, caster, target_leader, target, state, ScriptedRandom([0.5] * 60))

    assert any(event.disrupted and not event.by_target for event in outcome.cast_events)


def _stunning_stub_cast(spell):
    def stub(caster, caster_leader, target, target_leader, tactic, state, rng, *, cast_events=None, **kwargs):
        from ak_engine.turn.challenge_execution import CombatCastEvent

        cast_events.append(
            CombatCastEvent(caster.name, target.name, Spell(tactic.sub_object), True, 0, 0, by_target=bool(kwargs.get("is_defensive")))
        )
        if Spell(tactic.sub_object) is Spell.PSYCHIC_BLAST:
            target.stunned_by_psychic_blast = True
        return None

    return stub


def test_a_stunning_spell_dissolves_the_other_spell_without_a_roll():
    # Psychic Blast stuns: the opponent's spell, about to be cast, is dissolved for certain (no damage, no dice).
    psychic_high = _skills_with(Ability.PSYCHIC, 3, 3)
    state, caster_leader, caster, target_leader, target = _combatants(caster_kwargs={"skills": psychic_high})
    with patch(
        "ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=_stunning_stub_cast(Spell.PSYCHIC_BLAST)
    ), patch("ak_engine.turn.challenge_execution._resolve_cast_disruption") as mock_roll, patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            [SearchTactic(Maneuver.CAST, Spell.PSYCHIC_BLAST.value)], caster_leader, caster, target_leader, target, state,
            ScriptedRandom([0.5] * 40), target_tactics=[SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)],
        )

    assert [(event.by_target, event.disrupted) for event in outcome.cast_events] == [(False, False), (True, True)]
    assert not mock_roll.called


def test_a_stunning_spell_that_does_not_stun_leaves_the_other_spell_alone():
    # Psychic Blast that did not stun (flag not set) and did no damage: nothing to dissolve with.
    psychic_high = _skills_with(Ability.PSYCHIC, 3, 3)
    state, caster_leader, caster, target_leader, target = _combatants(caster_kwargs={"skills": psychic_high})

    def stub(caster_, caster_leader_, target_, target_leader_, tactic, state_, rng, *, cast_events=None, **kwargs):
        from ak_engine.turn.challenge_execution import CombatCastEvent

        cast_events.append(CombatCastEvent(caster_.name, target_.name, Spell(tactic.sub_object), True, 0, 0, by_target=bool(kwargs.get("is_defensive"))))
        return None

    with patch("ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=stub), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            [SearchTactic(Maneuver.CAST, Spell.PSYCHIC_BLAST.value)], caster_leader, caster, target_leader, target, state,
            ScriptedRandom([0.5] * 40), target_tactics=[SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)],
        )

    assert [event.disrupted for event in outcome.cast_events] == [False, False]


def test_the_free_attack_rounds_of_a_spell_are_swings_the_report_can_tell():
    # Ice Suspension / Psychic Blast give the caster 1-3 free, unanswered attack rounds: each is a logged swing, and a
    # "bonus" marker puts them after the spell that granted them.
    state, caster_leader, caster, target_leader, target = _combatants()

    def stub(caster_, caster_leader_, target_, target_leader_, tactic, state_, rng, *, cast_events=None, **kwargs):
        from ak_engine.turn.challenge_execution import CombatCastEvent

        cast_events.append(CombatCastEvent(caster_.name, target_.name, Spell(tactic.sub_object), True, 0, 0))
        caster_.bonus_unanswered_attacks += 2
        return None

    with patch("ak_engine.turn.challenge_execution._resolve_personal_combat_cast", side_effect=stub), patch(
        "ak_engine.turn.challenge_execution.roll_melee_attack", return_value=3
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_duel:
        mock_duel.return_value = EncounterCombatResult(winner="a", rounds=1)
        outcome = resolve_challenge_combat(
            [SearchTactic(Maneuver.CAST, Spell.ICE_SUSPEND.value)], caster_leader, caster, target_leader, target, state,
            ScriptedRandom([0.5] * 40),
        )

    assert [(swing.attacker, swing.hit, swing.damage) for swing in outcome.melee_swings[:2]] == [("a", True, 3), ("a", True, 3)]
    bonus = [marker for marker in outcome.round_markers if marker[0] == "bonus"]
    assert len(bonus) == 1 and bonus[0][3] == 1 and bonus[0][5] == 0  # after one cast, before any swing


def test_a_gate_demon_cast_records_the_demon_and_how_the_fight_went_for_the_report():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.NECROMANCY, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, alignment=Alignment.GOOD))
    request = _cast_request(2, Spell.GATE_DEMON)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.roll_gate_demon_type", return_value=Monster.SUCCUBUS
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5, 0.5]))

    (event,) = result.cast_events
    assert event.spell is Spell.GATE_DEMON and event.succeeded
    assert event.outcome == "won" and event.detail == "Succubus"


def test_a_lava_pool_cast_records_whether_the_victim_was_swallowed():
    for escaped, outcome in ((False, "won"), (True, "")):
        state = _base_state()
        state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 5, 9)))
        state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
        request = _cast_request(2, Spell.LAVA_POOL, Maneuver.MELEE)

        with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
            "ak_engine.turn.challenge_execution.resolve_lava_pool_escape", return_value=escaped
        ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
            mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
            result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5, 0.5]))

        assert result.cast_events[0].spell is Spell.LAVA_POOL
        assert result.cast_events[0].outcome == outcome


def test_a_lava_pool_victim_with_melee_evasion_dodges_at_the_fast_tier():
    # AK.OVR 0x7F3B: escape = 30% x (speed - 1), a hero's speed being 2 + Melee Evasion slots.
    for evasion, tier in ((False, MonsterSpeed.MEDIUM), (True, MonsterSpeed.FAST)):
        state = _base_state()
        state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 5, 9)))
        abilities = {AdvancedAbility.MELEE_EVASION} if evasion else set()
        state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD, advanced_abilities=abilities))
        request = _cast_request(2, Spell.LAVA_POOL, Maneuver.MELEE)

        with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
            "ak_engine.turn.challenge_execution.resolve_lava_pool_escape", return_value=True
        ) as mock_escape, patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
            mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
            execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5, 0.5]))

        assert mock_escape.call_args[0][0] is tier


def test_a_victim_of_a_lava_pool_melts_instead_of_being_pierced():
    from ak_engine.report.turn_report import describe_encounter_combat

    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Teleko", location=FIELD, skills=_skills_with(Ability.ELEMENTAL, 5, 9)))
    state.add_leader(LeaderState(2, kingdom_id=2, name="Kwoth", location=FIELD))
    request = _cast_request(2, Spell.LAVA_POOL, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_lava_pool_escape", return_value=False
    ), patch("ak_engine.turn.challenge_execution.resolve_melee_duel") as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.5, 0.5, 0.5]))

    text = " ".join(describe_encounter_combat(result, a_leader_id=1, a_name="Teleko", b_name="Kwoth", rng=random.Random(2), state=state))
    assert "Kwoth melted into the molten lava and died screaming in immense agony." in text
    assert "mortally pierced" not in text and "fatally pierced" not in text and "unseemly end" not in text


def test_execute_challenge_a_give_after_an_opening_talk_is_handed_over_and_nothing_else_is_played():
    # "Permettiamo anche di usare GIVE dopo un TALK" (user, 2026-12-12): [TA, GI, ME] -> the gift goes, the fight does not.
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="Bard", location=FIELD, is_king=True))
    state.add_leader(LeaderState(2, kingdom_id=None, name="Wanderer", location=FIELD))
    item = state.add_item(Treasure.ABILITY_TACTICAL, owner_leader_id=1)
    request = ChallengeRequest(
        target_character_id=2,
        unconfirmed_extra0=0,
        tactics=[SearchTactic(Maneuver.TALK), SearchTactic(Maneuver.GIVE, item.item_id), SearchTactic(Maneuver.MELEE)],
    )

    result = execute_challenge(state, 1, request, rng=ScriptedRandom([0.9] * 10))

    assert result.accepted is True and result.combat_occurred is False and result.talked is True
    assert state.items[item.item_id].owner_leader_id == 2


def test_a_challenge_fight_records_the_weapon_each_side_held():
    import random as _random
    from ak_engine.models.game_state import GameState
    from ak_engine.models.treasure import Treasure
    from ak_engine.turn.challenge_execution import resolve_challenge_combat
    from ak_engine.turn.encounter import Combatant

    outcome = resolve_challenge_combat(
        [], None, Combatant(name="a", hit_points=1, equipped_weapon=Treasure.WEAPON_5),
        None, Combatant(name="b", hit_points=1), GameState(), _random.Random(0),
    )

    assert outcome.wielded_weapons == (Treasure.WEAPON_5, None)


def test_execute_challenge_cast_invisibility_with_the_invisible_sword_does_not_halve_twice_and_says_why():
    state = _base_state()
    state.add_leader(LeaderState(1, kingdom_id=1, name="A", location=FIELD))
    state.add_leader(LeaderState(2, kingdom_id=2, name="B", location=FIELD))
    state.add_item(Treasure.WEAPON_5, owner_leader_id=1)
    request = _cast_request(2, Spell.INVISIBILITY, Maneuver.MELEE)

    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=True), patch(
        "ak_engine.turn.challenge_execution.resolve_melee_duel"
    ) as mock_melee:
        mock_melee.return_value = EncounterCombatResult(winner="a", rounds=1)
        result = execute_challenge(state, 1, request, rng=ScriptedRandom([]))

    caster_combatant = mock_melee.call_args[0][0]
    assert caster_combatant.defensive_hit_multiplier == 0.5  # the sword's halving only, not 0.25
    assert caster_combatant.is_invisible is True
    events = [event for event in result.cast_events if event.spell is Spell.INVISIBILITY]
    assert events and events[0].detail == "sword_invisible"
    assert result.wielded_weapons[0] is Treasure.WEAPON_5
