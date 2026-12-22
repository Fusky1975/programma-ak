"""Tests for turn/discovery_effects.py -- see its module docstring for the
stacking and MAX_SKILL_LEVEL-cap rationale.
"""

from __future__ import annotations

from ak_engine.models.alignment import Alignment
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.game_type import GameType
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.turn.discovery_effects import (
    ability_bonus_from_discoveries,
    ability_bonus_from_items,
    arcane_valor_artifact_bonus,
    arcane_valor_hit_points_bonus,
    effective_skill_level,
    emperor_holds_arcanes_valor_unification,
    equipped_combat_weapon,
    holder_is_immune_to_spell,
    holds_bow_of_elven_kings,
    holds_monster_command_item_for,
    kingdom_sees_through_illusory_terrain,
    province_halves_spell_chance,
    resolve_province_protection_block,
)
from ak_engine.turn.practice_execution import MAX_SKILL_LEVEL

from _helpers import ScriptedRandom

HOME = HexCoord(0, 0)


def make_state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testland", Race.HUMAN, Alignment.NEUTRAL, HOME))
    state.add_leader(LeaderState(1, 1, "Aldric", HOME))
    return state


def skills_with(**levels: int) -> SkillTable:
    raw_values = [0] * (len(Ability) * 2 + 1)
    for name, level in levels.items():
        i = Ability[name].value * 2
        raw_values[i] = level
        raw_values[i + 1] = level
    return SkillTable(raw_values)


def test_ability_bonus_from_discoveries_zero_when_none_owned():
    state = make_state()
    leader = state.leaders[1]

    assert ability_bonus_from_discoveries(state, leader, Ability.TACTICAL) == 0


def test_ability_bonus_from_discoveries_one_matching_discovery():
    state = make_state()
    leader = state.leaders[1]
    state.kingdoms[1].discoveries.add(Discovery.COMPASS)

    assert ability_bonus_from_discoveries(state, leader, Ability.EXPLORER) == 1
    assert ability_bonus_from_discoveries(state, leader, Ability.TACTICAL) == 0


def test_ability_bonus_from_discoveries_stacks_two_matching_discoveries():
    # LAND_SHIP and SCYTHED_CHARIOTS both bonus Tactical -- see module
    # docstring's stacking rationale.
    state = make_state()
    leader = state.leaders[1]
    state.kingdoms[1].discoveries.update({Discovery.LAND_SHIP, Discovery.SCYTHED_CHARIOTS})

    assert ability_bonus_from_discoveries(state, leader, Ability.TACTICAL) == 2


def test_ability_bonus_from_discoveries_independent_hero_is_zero():
    state = make_state()
    hero = LeaderState(9, None, "Wanderer", HOME)
    state.add_leader(hero)

    assert ability_bonus_from_discoveries(state, hero, Ability.TACTICAL) == 0


def test_ability_bonus_from_discoveries_kingdomless_id_not_in_state_is_zero():
    state = GameState()
    leader = LeaderState(1, 1, "Ghost", HOME)
    state.add_leader(leader)

    assert ability_bonus_from_discoveries(state, leader, Ability.TACTICAL) == 0


def test_effective_skill_level_no_skills_recorded():
    state = make_state()
    leader = state.leaders[1]

    assert effective_skill_level(state, leader, Ability.MELEE) == 0


def test_effective_skill_level_adds_discovery_bonus_to_stored_skill():
    state = make_state()
    leader = state.leaders[1]
    leader.skills = skills_with(EXPLORER=3)
    state.kingdoms[1].discoveries.add(Discovery.COMPASS)

    assert effective_skill_level(state, leader, Ability.EXPLORER) == 4


def test_effective_skill_level_caps_at_max_skill_level():
    state = make_state()
    leader = state.leaders[1]
    leader.skills = skills_with(TACTICAL=MAX_SKILL_LEVEL)
    state.kingdoms[1].discoveries.update({Discovery.LAND_SHIP, Discovery.SCYTHED_CHARIOTS})

    assert effective_skill_level(state, leader, Ability.TACTICAL) == MAX_SKILL_LEVEL


def test_ability_bonus_from_items_zero_when_none_held():
    state = make_state()
    leader = state.leaders[1]

    assert ability_bonus_from_items(state, leader, Ability.NAVAL) == 0


def test_ability_bonus_from_items_one_copy():
    state = make_state()
    leader = state.leaders[1]
    state.add_item(Treasure.ABILITY_NAVAL, owner_leader_id=1)

    assert ability_bonus_from_items(state, leader, Ability.NAVAL) == 1
    assert ability_bonus_from_items(state, leader, Ability.MELEE) == 0


def test_ability_bonus_from_items_stacks_per_copy_held():
    # Phase 534: AKGEN_reverse_engineering_report (4).md SS5 -- unlike
    # Discoveries (capped at 2 matching entries by the Pascal enum
    # itself), every held copy of an ability item counts.
    state = make_state()
    leader = state.leaders[1]
    state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=1)
    state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=1)
    state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=1)

    assert ability_bonus_from_items(state, leader, Ability.MELEE) == 3


def test_effective_skill_level_adds_item_bonus_to_stored_skill():
    state = make_state()
    leader = state.leaders[1]
    leader.skills = skills_with(NAVAL=3)
    state.add_item(Treasure.ABILITY_NAVAL, owner_leader_id=1)

    assert effective_skill_level(state, leader, Ability.NAVAL) == 4


def test_effective_skill_level_combines_discovery_and_item_bonuses_under_one_shared_cap():
    state = make_state()
    leader = state.leaders[1]
    leader.skills = skills_with(TACTICAL=MAX_SKILL_LEVEL - 1)
    state.kingdoms[1].discoveries.add(Discovery.LAND_SHIP)  # +1 Tactical
    state.add_item(Treasure.ABILITY_TACTICAL, owner_leader_id=1)  # +1 Tactical

    # MAX_SKILL_LEVEL - 1 + 1 (Discovery) + 1 (item) would be MAX_SKILL_LEVEL + 1
    # -- capped once, combined, not per-source.
    assert effective_skill_level(state, leader, Ability.TACTICAL) == MAX_SKILL_LEVEL


def test_effective_skill_level_reads_zero_for_a_comatose_leader():
    # Phase 310: Kill_Enemy's own [4.25.2] coma variant -- "tutti i suoi
    # Talenti sono ridotti a livello zero" -- a flat floor, not "0 plus
    # whatever Discovery bonus would otherwise apply."
    state = make_state()
    leader = state.leaders[1]
    leader.skills = skills_with(TACTICAL=MAX_SKILL_LEVEL)
    state.kingdoms[1].discoveries.update({Discovery.LAND_SHIP, Discovery.SCYTHED_CHARIOTS})
    leader.is_comatose = True

    assert effective_skill_level(state, leader, Ability.TACTICAL) == 0
    # The real, stored value is never mutated -- only hidden.
    assert leader.skills.pair_for_ability(Ability.TACTICAL)[0] == MAX_SKILL_LEVEL


# -- Phase 531: holder_is_immune_to_spell --------------------------------
# AKGEN_reverse_engineering_report (4).md SS8 -- each amulet blocks only
# specific named spells, not every spell of the matching magic college
# (replaces Phase 530's blanket-school approximation).


def test_holder_is_immune_to_spell_true_for_a_blocked_spell():
    state = make_state()
    state.add_item(Treasure.AMULET_ANTI_PSYCHIC, owner_leader_id=1)

    assert holder_is_immune_to_spell(state, 1, Spell.CHARM) is True
    assert holder_is_immune_to_spell(state, 1, Spell.PSYCHIC_BLAST) is True


def test_holder_is_immune_to_spell_false_for_a_same_college_but_unlisted_spell():
    # Anti-Psychic blocks Charm/Psychic Blast, but not every Psychic
    # spell -- Telekinetic Storm and Augur Combat are unaffected.
    state = make_state()
    state.add_item(Treasure.AMULET_ANTI_PSYCHIC, owner_leader_id=1)

    assert holder_is_immune_to_spell(state, 1, Spell.TELEK_STORM) is False
    assert holder_is_immune_to_spell(state, 1, Spell.AUGUR_COMBAT) is False


def test_holder_is_immune_to_spell_false_when_a_different_amulet_is_held():
    state = make_state()
    state.add_item(Treasure.AMULET_ANTI_WHITE, owner_leader_id=1)

    assert holder_is_immune_to_spell(state, 1, Spell.CHARM) is False


def test_holder_is_immune_to_spell_false_when_holder_owns_no_items():
    state = make_state()

    assert holder_is_immune_to_spell(state, 1, Spell.KILL_ENEMY) is False


def test_holder_is_immune_to_spell_covers_every_amulets_own_blocked_set():
    cases = (
        (Treasure.AMULET_ANTI_WHITE, Spell.HOLY_SYMBOL),
        (Treasure.AMULET_ANTI_NECROMANCY, Spell.KILL_ENEMY),
        (Treasure.AMULET_ANTI_NECROMANCY, Spell.HAND_OF_DEATH),
        (Treasure.AMULET_ANTI_ELEMENTAL, Spell.FIREBALL),
        (Treasure.AMULET_ANTI_PSYCHIC, Spell.CHARM),
        (Treasure.AMULET_ANTI_PSYCHIC, Spell.PSYCHIC_BLAST),
    )
    for amulet, spell in cases:
        solo_state = make_state()
        solo_state.add_item(amulet, owner_leader_id=1)
        assert holder_is_immune_to_spell(solo_state, 1, spell) is True


def test_holder_is_immune_to_spell_true_when_either_of_necromancys_two_amulet_spells_is_held():
    # The True Cross uniquely blocks *two* spells -- confirm both
    # independently reach the same amulet instance.
    state = make_state()
    state.add_item(Treasure.AMULET_ANTI_NECROMANCY, owner_leader_id=1)

    assert holder_is_immune_to_spell(state, 1, Spell.KILL_ENEMY) is True
    assert holder_is_immune_to_spell(state, 1, Spell.HAND_OF_DEATH) is True
    assert holder_is_immune_to_spell(state, 1, Spell.CONTROL_UNDEAD) is False


# -- Phase 533: province_halves_spell_chance -----------------------------
# AKGEN_reverse_engineering_report (4).md SS8 -- a genuinely whole-college
# effect, separate from holder_is_immune_to_spell()'s per-spell personal
# immunity: any spell of the matching college targeted at a province the
# amulet holder's own Kingdom owns has its cast-success chance halved.


def _province_owned_by(kingdom_id: int) -> ProvinceState:
    return ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=kingdom_id)


def test_province_halves_spell_chance_true_when_owning_kingdoms_leader_holds_matching_amulet():
    state = make_state()
    state.add_province(_province_owned_by(1))
    state.add_item(Treasure.AMULET_ANTI_ELEMENTAL, owner_leader_id=1)

    assert province_halves_spell_chance(state, HOME, Ability.ELEMENTAL) is True


def test_province_halves_spell_chance_false_for_unowned_province():
    state = make_state()
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN))  # owner_kingdom_id=None
    state.add_item(Treasure.AMULET_ANTI_ELEMENTAL, owner_leader_id=1)

    assert province_halves_spell_chance(state, HOME, Ability.ELEMENTAL) is False


def test_province_halves_spell_chance_false_for_unknown_province():
    state = make_state()
    state.add_item(Treasure.AMULET_ANTI_ELEMENTAL, owner_leader_id=1)

    assert province_halves_spell_chance(state, HOME, Ability.ELEMENTAL) is False


def test_province_halves_spell_chance_false_when_owning_kingdom_holds_a_different_amulet():
    state = make_state()
    state.add_province(_province_owned_by(1))
    state.add_item(Treasure.AMULET_ANTI_WHITE, owner_leader_id=1)

    assert province_halves_spell_chance(state, HOME, Ability.ELEMENTAL) is False


def test_province_halves_spell_chance_false_when_owning_kingdom_holds_no_items():
    state = make_state()
    state.add_province(_province_owned_by(1))

    assert province_halves_spell_chance(state, HOME, Ability.ELEMENTAL) is False


def test_province_halves_spell_chance_false_when_a_different_kingdom_holds_the_matching_amulet():
    # The amulet must belong to the *owning* Kingdom's own leader -- a
    # rival Kingdom holding the same amulet type has no effect on a
    # province it doesn't own.
    state = make_state()
    state.add_kingdom(KingdomState(2, "Rivalia", Race.HUMAN, Alignment.NEUTRAL, HOME))
    state.add_leader(LeaderState(2, 2, "Rival", HOME))
    state.add_province(_province_owned_by(1))
    state.add_item(Treasure.AMULET_ANTI_ELEMENTAL, owner_leader_id=2)

    assert province_halves_spell_chance(state, HOME, Ability.ELEMENTAL) is False


def test_province_halves_spell_chance_covers_every_amulet_ability():
    cases = (
        (Ability.WHITE, Treasure.AMULET_ANTI_WHITE),
        (Ability.NECROMANCY, Treasure.AMULET_ANTI_NECROMANCY),
        (Ability.ELEMENTAL, Treasure.AMULET_ANTI_ELEMENTAL),
        (Ability.PSYCHIC, Treasure.AMULET_ANTI_PSYCHIC),
        (Ability.ILLUSION, Treasure.AMULET_ANTI_ILLUSION),
    )
    for ability, amulet in cases:
        solo_state = make_state()
        solo_state.add_province(_province_owned_by(1))
        solo_state.add_item(amulet, owner_leader_id=1)
        assert province_halves_spell_chance(solo_state, HOME, ability) is True


# -- Phase 725: resolve_province_protection_block() -- SCAR.md 5.3/15.5's
# real coin-flip-then-ownership-check gate, replacing the flat arithmetic
# halving province_halves_spell_chance() alone used to feed. -----------


def _foreign_protected_province_state() -> GameState:
    state = make_state()
    state.add_kingdom(KingdomState(2, "Rivalia", Race.HUMAN, Alignment.NEUTRAL, HOME))
    state.add_leader(LeaderState(2, 2, "Rival", HOME))
    state.add_province(_province_owned_by(2))
    state.add_item(Treasure.AMULET_ANTI_ELEMENTAL, owner_leader_id=2)
    return state


def test_resolve_province_protection_block_no_protection_never_blocks_and_consumes_no_rng():
    state = make_state()
    state.add_province(_province_owned_by(1))  # caster's own province, no amulet at all

    assert resolve_province_protection_block(state, HOME, Ability.ELEMENTAL, 1, ScriptedRandom([])) is False


def test_resolve_province_protection_block_coin_miss_never_blocks():
    state = _foreign_protected_province_state()

    assert resolve_province_protection_block(state, HOME, Ability.ELEMENTAL, 1, ScriptedRandom([0.4])) is False


def test_resolve_province_protection_block_coin_hit_against_a_foreign_province_blocks():
    state = _foreign_protected_province_state()

    assert resolve_province_protection_block(state, HOME, Ability.ELEMENTAL, 1, ScriptedRandom([0.5])) is True


def test_resolve_province_protection_block_never_blocks_the_owning_kingdoms_own_cast_but_still_draws_the_coin():
    # Rulebook/SCAR.md: powner = LKing(caster) keeps blocked False
    # regardless of the coin -- the owning Kingdom casting on its own
    # protected province is never blocked by its own amulet. SCAR.md's own
    # "Dettaglio RNG" also says the coin is drawn unconditionally whenever
    # protection exists, before the ownership check -- the single-value
    # script (not consuming a 2nd value, not raising IndexError) proves
    # the coin fires even though it can never actually block here.
    state = _foreign_protected_province_state()

    assert resolve_province_protection_block(state, HOME, Ability.ELEMENTAL, 2, ScriptedRandom([0.5])) is False


def test_resolve_province_protection_block_treats_a_kingdomless_caster_as_foreign():
    state = _foreign_protected_province_state()

    assert resolve_province_protection_block(state, HOME, Ability.ELEMENTAL, None, ScriptedRandom([0.5])) is True


# -- Phase 532: Crystal of True Seeing (AMULET_ANTI_ILLUSION) joins the
# same holder_is_immune_to_spell() table -- see turn/discovery_effects.py
# module docstring's own Phase 532 addendum for why Phantasmal Armies is
# deliberately excluded (a separate battle-wide mechanic, not a personal
# spell immunity).


def test_holder_is_immune_to_spell_true_for_all_three_of_crystal_of_true_seeings_illusion_spells():
    state = make_state()
    state.add_item(Treasure.AMULET_ANTI_ILLUSION, owner_leader_id=1)

    assert holder_is_immune_to_spell(state, 1, Spell.INVISIBILITY) is True
    assert holder_is_immune_to_spell(state, 1, Spell.ILLUS_TERRAIN) is True
    assert holder_is_immune_to_spell(state, 1, Spell.HIDE_FEATURE) is True


def test_holder_is_immune_to_spell_false_for_phantasmal_armies_even_with_crystal_of_true_seeing():
    # Phantasmal Armies is a separate battle-wide strength-bonus halving
    # (turn/battle_orchestrator.py), not a personal spell immunity -- it's
    # deliberately absent from AMULET_ANTI_ILLUSION's own blocked set.
    state = make_state()
    state.add_item(Treasure.AMULET_ANTI_ILLUSION, owner_leader_id=1)

    assert holder_is_immune_to_spell(state, 1, Spell.ILLUS_ARMIES) is False


# -- Phase 886: kingdom_sees_through_illusory_terrain() --


def test_kingdom_sees_through_illusory_terrain_false_by_default():
    state = make_state()

    assert kingdom_sees_through_illusory_terrain(state, 1) is False


def test_kingdom_sees_through_illusory_terrain_true_via_crystal_of_true_seeing():
    state = make_state()
    state.add_item(Treasure.AMULET_ANTI_ILLUSION, owner_leader_id=1)

    assert kingdom_sees_through_illusory_terrain(state, 1) is True


def test_kingdom_sees_through_illusory_terrain_true_via_ultraviolet_lenses():
    state = make_state()
    state.kingdoms[1].discoveries.add(Discovery.ULTRAVIOLET_LENSES)

    assert kingdom_sees_through_illusory_terrain(state, 1) is True


def test_kingdom_sees_through_illusory_terrain_false_for_an_unrelated_kingdom():
    state = make_state()
    state.add_kingdom(KingdomState(2, "Rivalia", Race.HUMAN, Alignment.EVIL, HOME))
    state.add_item(Treasure.AMULET_ANTI_ILLUSION, owner_leader_id=1)  # held by kingdom 1's own leader

    assert kingdom_sees_through_illusory_terrain(state, 2) is False


def test_kingdom_sees_through_illusory_terrain_false_for_an_unregistered_kingdom():
    state = make_state()

    assert kingdom_sees_through_illusory_terrain(state, 99) is False


# -- Phase 535: equipped_combat_weapon / holds_bow_of_elven_kings --------
# AKGEN_reverse_engineering_report (4).md SS7.1/SS7.2 -- 8 of the 9 magic
# weapons share one mutually-exclusive "equipped" slot; the Bow of the
# Elven Kings is a separate, possession-gated, Archery-only bonus.


def test_equipped_combat_weapon_none_when_holder_owns_no_weapon():
    state = make_state()

    assert equipped_combat_weapon(state, 1) is None


def test_equipped_combat_weapon_returns_the_single_held_weapon():
    state = make_state()
    state.add_item(Treasure.WEAPON_3, owner_leader_id=1)

    assert equipped_combat_weapon(state, 1) is Treasure.WEAPON_3


def test_equipped_combat_weapon_is_the_bow_only_when_there_is_nothing_else():
    # AK.OVR 0xEAC9 takes up every weapon owned, the Bow included; it never takes the place of a Melee weapon here.
    state = make_state()
    state.add_item(Treasure.LEADERSHIP_ELVEN, owner_leader_id=1)
    assert equipped_combat_weapon(state, 1) is Treasure.LEADERSHIP_ELVEN

    state.add_item(Treasure.LEADERSHIP_DWARVEN, owner_leader_id=1)
    assert equipped_combat_weapon(state, 1) is Treasure.LEADERSHIP_DWARVEN


def test_equipped_combat_weapon_is_the_lowest_numbered_of_several():
    # AK.OVR 0xEAC9: from 43 down to 35, each replacing the one before.
    state = make_state()
    state.add_item(Treasure.LEADERSHIP_HUMAN, owner_leader_id=1)
    state.add_item(Treasure.WEAPON_1, owner_leader_id=1)  # picked up second, lower number

    assert equipped_combat_weapon(state, 1) is Treasure.WEAPON_1


def test_holds_bow_of_elven_kings_false_when_not_held():
    state = make_state()

    assert holds_bow_of_elven_kings(state, 1) is False


def test_holds_bow_of_elven_kings_true_regardless_of_copy_count():
    # A plain boolean, not a count -- SS7.1 point 5: "il bonus non si
    # moltiplica con le copie."
    state = make_state()
    state.add_item(Treasure.LEADERSHIP_ELVEN, owner_leader_id=1)
    state.add_item(Treasure.LEADERSHIP_ELVEN, owner_leader_id=1)

    assert holds_bow_of_elven_kings(state, 1) is True


# -- Phase 537: holds_monster_command_item_for ----------------------------
# AKGEN_reverse_engineering_report (4).md SS9's own "TA-lk skips the
# normal social roll" mechanic for the 3 racial-command items (49-51).


def test_holds_monster_command_item_for_false_when_not_held():
    state = make_state()

    assert holds_monster_command_item_for(state, 1, Monster.R_DRAGON) is False


def test_holds_monster_command_item_for_true_for_any_dragon_species():
    state = make_state()
    state.add_item(Treasure.MONSTER_AID_DRAGON, owner_leader_id=1)

    for species in (Monster.R_DRAGON, Monster.B_DRAGON, Monster.GR_DRAGON, Monster.S_DRAGON, Monster.GO_DRAGON):
        assert holds_monster_command_item_for(state, 1, species) is True


def test_holds_monster_command_item_for_eagle():
    state = make_state()
    state.add_item(Treasure.MONSTER_AID_EAGLE, owner_leader_id=1)

    assert holds_monster_command_item_for(state, 1, Monster.GI_EAGLE) is True


def test_holds_monster_command_item_for_whale():
    state = make_state()
    state.add_item(Treasure.MONSTER_AID_WHALE, owner_leader_id=1)

    assert holds_monster_command_item_for(state, 1, Monster.GW_WHALE) is True


def test_holds_monster_command_item_for_false_for_a_non_matching_species():
    # A Dragon-command item held, but the guardian is neither Dragon,
    # Eagle, nor Whale -- no item exists for this species at all.
    state = make_state()
    state.add_item(Treasure.MONSTER_AID_DRAGON, owner_leader_id=1)

    assert holds_monster_command_item_for(state, 1, Monster.TROLL) is False


def test_holds_monster_command_item_for_false_when_holding_the_wrong_species_item():
    state = make_state()
    state.add_item(Treasure.MONSTER_AID_EAGLE, owner_leader_id=1)

    assert holds_monster_command_item_for(state, 1, Monster.R_DRAGON) is False


# -- Phase 538: Arcane's Valor artifacts (93-98), gated behind GameType.ARCANES --
# AKGEN_reverse_engineering_report (4).md SS11.


def make_arcanes_state() -> GameState:
    """A King (leader 1) and a Hero (leader 2) of the same Kingdom, with
    ``game_type=GameType.ARCANES`` -- the King-combo tests need two
    distinct leaders to prove the combo checks the *King's own*
    possession, not "anyone in the Kingdom."
    """

    state = GameState(game_type=GameType.ARCANES)
    state.add_kingdom(KingdomState(1, "Testland", Race.HUMAN, Alignment.NEUTRAL, HOME))
    state.add_leader(LeaderState(1, 1, "The King", HOME, is_king=True))
    state.add_leader(LeaderState(2, 1, "A Hero", HOME))
    return state


def test_arcane_valor_artifact_bonus_zero_when_game_type_is_not_arcanes():
    # The gating itself -- most important test in this phase, per the
    # user's own explicit instruction that this variant isn't played.
    state = make_state()
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=1)

    assert arcane_valor_artifact_bonus(state, state.leaders[1], Ability.TACTICAL) == 0


def test_arcane_valor_artifact_bonus_crown_grants_tactical_and_march_per_copy():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=2)
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=2)

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.TACTICAL) == 2
    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.MARCH) == 2
    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.NAVAL) == 0


def test_arcane_valor_artifact_bonus_amulet_grants_white_elemental_psychic():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_AMULET_POWER, owner_leader_id=2)

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.WHITE) == 1
    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.ELEMENTAL) == 1
    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.PSYCHIC) == 1


def test_arcane_valor_artifact_bonus_scepter_grants_sage():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=2)

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.SAGE) == 1


def test_arcane_valor_artifact_bonus_map_grants_naval():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_MAP_MARAUDERS, owner_leader_id=2)

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.NAVAL) == 1


def test_arcane_valor_artifact_bonus_fang_and_hammer_both_grant_melee():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_FANG_VAMPIRE, owner_leader_id=2)
    state.add_item(Treasure.NAMED_UNIQUE_HAMMER_POWER, owner_leader_id=2)

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.MELEE) == 2


def test_arcane_valor_artifact_bonus_fang_grants_necromancy_only_if_undead():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_FANG_VAMPIRE, owner_leader_id=2)

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.NECROMANCY) == 0

    state.leaders[2].alignment = Alignment.UNDEAD

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.NECROMANCY) == 1


def test_arcane_valor_artifact_bonus_hammer_grants_druid_only_if_dwarf():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_HAMMER_POWER, owner_leader_id=2)

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.DRUID) == 0

    state.leaders[2].race = Race.DWARVEN

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.DRUID) == 1


def test_arcane_valor_artifact_bonus_king_combo_crown_plus_amulet_grants_tactical_to_kingdom():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_AMULET_POWER, owner_leader_id=1)

    # The Hero (leader 2) holds neither artifact personally, but the
    # King's own combo still grants the Kingdom-wide point.
    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.TACTICAL) == 1


def test_arcane_valor_artifact_bonus_king_combo_crown_plus_scepter_grants_illusion():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.ILLUSION) == 1


def test_arcane_valor_artifact_bonus_king_combo_amulet_plus_scepter_grants_melee():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_AMULET_POWER, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.MELEE) == 1


def test_arcane_valor_artifact_bonus_king_combo_requires_the_kings_own_possession():
    # Two different Heroes each holding one half doesn't trigger the
    # combo -- only the King's own personal possession of both counts.
    # Leader 2 still gets +1 Tactical for personally holding the Crown,
    # but not the extra +1 Kingdom-wide combo point.
    state = make_arcanes_state()
    state.add_leader(LeaderState(3, 1, "Another Hero", HOME))
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=2)
    state.add_item(Treasure.NAMED_UNIQUE_AMULET_POWER, owner_leader_id=3)

    assert arcane_valor_artifact_bonus(state, state.leaders[2], Ability.TACTICAL) == 1


def test_arcane_valor_hit_points_bonus_zero_when_game_type_is_not_arcanes():
    state = make_state()
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)

    assert arcane_valor_hit_points_bonus(state, state.leaders[1]) == 0


def test_arcane_valor_hit_points_bonus_personal_scepter_grants_five():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=2)

    assert arcane_valor_hit_points_bonus(state, state.leaders[2]) == 5


def test_arcane_valor_hit_points_bonus_kings_scepter_grants_two_to_the_kingdom():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)

    assert arcane_valor_hit_points_bonus(state, state.leaders[2]) == 2


def test_arcane_valor_hit_points_bonus_scepter_holding_king_gets_both_bonuses():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)

    assert arcane_valor_hit_points_bonus(state, state.leaders[1]) == 7


def test_arcane_valor_hit_points_bonus_amulet_alone_grants_nothing():
    # Bug-compatible with the compiled runtime (SS11.2): the Kingdom-wide
    # check never consults the Amulet, unlike TREASURE.X2's own flavor
    # text.
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_AMULET_POWER, owner_leader_id=1)

    assert arcane_valor_hit_points_bonus(state, state.leaders[2]) == 0


# -- Phase 543: Arcane's Valor "unification" report line -- SS11.3 --


def test_emperor_holds_arcanes_valor_unification_zero_when_game_type_is_not_arcanes():
    # The gating itself, same "most important test" convention as
    # Phase 538's own gating test.
    state = make_state()
    state.emperor_kingdom_id = 1
    state.leaders[1].is_king = True
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_AMULET_POWER, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)

    assert emperor_holds_arcanes_valor_unification(state) is False


def test_emperor_holds_arcanes_valor_unification_true_at_three_instances():
    state = make_arcanes_state()
    state.emperor_kingdom_id = 1  # leader 1 (the King) is the Emperor
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_AMULET_POWER, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)

    assert emperor_holds_arcanes_valor_unification(state) is True


def test_emperor_holds_arcanes_valor_unification_counts_raw_instances_not_distinct_types():
    # SS11.3's own caveat: NT_Owned counts instances across 93-95, not
    # "one of each distinct type" -- 3 Crowns alone is enough.
    state = make_arcanes_state()
    state.emperor_kingdom_id = 1
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=1)

    assert emperor_holds_arcanes_valor_unification(state) is True


def test_emperor_holds_arcanes_valor_unification_false_below_threshold():
    state = make_arcanes_state()
    state.emperor_kingdom_id = 1
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_AMULET_POWER, owner_leader_id=1)

    assert emperor_holds_arcanes_valor_unification(state) is False


def test_emperor_holds_arcanes_valor_unification_requires_the_emperors_own_possession():
    # The Hero (leader 2) holding all three doesn't count -- only the
    # Emperor's (the King's) own inventory is checked.
    state = make_arcanes_state()
    state.emperor_kingdom_id = 1
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=2)
    state.add_item(Treasure.NAMED_UNIQUE_AMULET_POWER, owner_leader_id=2)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=2)

    assert emperor_holds_arcanes_valor_unification(state) is False


def test_emperor_holds_arcanes_valor_unification_false_when_no_emperor_elected():
    state = make_arcanes_state()
    state.add_item(Treasure.NAMED_UNIQUE_CROWN_ROHAN, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_AMULET_POWER, owner_leader_id=1)
    state.add_item(Treasure.NAMED_UNIQUE_SCEPTER_LIFE, owner_leader_id=1)

    assert emperor_holds_arcanes_valor_unification(state) is False
