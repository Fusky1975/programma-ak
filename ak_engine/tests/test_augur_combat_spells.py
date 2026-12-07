"""Augur Combat's spell terms (AK.OVR 0x5885 / 0x563B / 0x57EC, estimator 0x62D4).

The vectors below were produced by running the original's own routine in an x86 emulator (AK.EXE + AK.OVR overlay 2)
on random sides -- hit points, school levels and spent slots, spells already used, species predicates, hero abilities,
range -- and recording the win chance it returns; the port must give the same number. Each side's melee rate and archery
value (verified separately) are fed in as the original computed them, so only the spell terms, the floors and the 16-bit
squares are under test."""

from __future__ import annotations

import pytest

import ak_engine.turn.encounter as encounter
from ak_engine.models.enums import Ability
from ak_engine.turn.encounter import (
    AugurCombatProfile,
    CombatRange,
    Combatant,
    augur_combat_figure_with_spells,
    augur_combat_school_damper,
    augur_combat_win_estimate,
)

SCHOOLS = {5: Ability.WHITE, 6: Ability.NECROMANCY, 7: Ability.ELEMENTAL, 8: Ability.PSYCHIC, 9: Ability.ILLUSION}
RANGES = {1: CombatRange.BOW_RANGE, 2: CombatRange.SPELL_RANGE}

# (side A, side B, original range, number of Kings, spell state, [(rate, archery) of A, of B], win chance of A)
VECTORS = [
    ({'id': 2, 'hp': 15, 'meldie': 2, 'levels': {5: 4, 6: 2, 7: 2, 8: 2, 9: 0}, 'usage': {5: 0, 6: 1, 7: 2, 8: 2, 9: 0}, 'used': [], 'align': 4, 'abil': [43], 'pred': ['undead'], 'tier': 0},
     {'id': 3, 'hp': 100, 'meldie': 2, 'levels': {5: 1, 6: 2, 7: 5, 8: 1, 9: 4}, 'usage': {5: 0, 6: 0, 7: 0, 8: 2, 9: 0}, 'used': [3, 28], 'align': 3, 'abil': [31, 43], 'pred': ['undead', 'sub'], 'tier': 2},
     1, 0, 34, [(1, 0), (4, 0)], 0.02),
    ({'id': 2, 'hp': 1, 'meldie': 2, 'levels': {5: 0, 6: 7, 7: 0, 8: 4, 9: 5}, 'usage': {5: 0, 6: 0, 7: 2, 8: 2, 9: 0}, 'used': [], 'align': 6, 'abil': [31, 37, 43], 'pred': ['undead', 'eth', 'demon'], 'tier': 1},
     {'id': 320, 'hp': 8, 'meldie': 4, 'levels': {5: 3, 6: 0, 7: 0, 8: 7, 9: 4}, 'usage': {5: 1, 6: 2, 7: 0, 8: 0, 9: 1}, 'used': [], 'align': 0, 'abil': [31, 43], 'pred': [], 'tier': 0},
     2, 0, 0, [(8, 0), (200, 0)], 0.5),
    ({'id': 2, 'hp': 8, 'meldie': 8, 'levels': {5: 3, 6: 1, 7: 4, 8: 0, 9: 5}, 'usage': {5: 0, 6: 0, 7: 0, 8: 0, 9: 0}, 'used': [], 'align': 0, 'abil': [37, 43], 'pred': ['undead', 'demon'], 'tier': 2},
     {'id': 320, 'hp': 8, 'meldie': 2, 'levels': {5: 7, 6: 5, 7: 0, 8: 5, 9: 0}, 'usage': {5: 0, 6: 0, 7: 1, 8: 0, 9: 0}, 'used': [20], 'align': 1, 'abil': [31, 37], 'pred': ['undead', 'demon', 'sub', 'fly'], 'tier': 1},
     2, 3, 0, [(45, 0), (8, 0)], 0.099999999999),
    ({'id': 304, 'hp': 300, 'meldie': 4, 'levels': {5: 4, 6: 2, 7: 3, 8: 4, 9: 2}, 'usage': {5: 0, 6: 0, 7: 0, 8: 0, 9: 0}, 'used': [22, 28], 'align': 6, 'abil': [31, 43], 'pred': ['undead', 'eth', 'demon', 'sub'], 'tier': 0},
     {'id': 288, 'hp': 3, 'meldie': 6, 'levels': {5: 7, 6: 0, 7: 3, 8: 3, 9: 1}, 'usage': {5: 0, 6: 0, 7: 2, 8: 1, 9: 1}, 'used': [15, 19], 'align': 6, 'abil': [31], 'pred': ['eth', 'demon'], 'tier': 3},
     2, 3, 34, [(80, 0), (1, 0)], 0.941176470588),
    ({'id': 304, 'hp': 8, 'meldie': 8, 'levels': {5: 1, 6: 0, 7: 7, 8: 3, 9: 4}, 'usage': {5: 0, 6: 0, 7: 0, 8: 0, 9: 0}, 'used': [15], 'align': 0, 'abil': [31, 37], 'pred': ['undead'], 'tier': 1},
     {'id': 288, 'hp': 3, 'meldie': 8, 'levels': {5: 5, 6: 2, 7: 2, 8: 0, 9: 7}, 'usage': {5: 0, 6: 2, 7: 1, 8: 0, 9: 0}, 'used': [], 'align': 5, 'abil': [37, 43], 'pred': [], 'tier': 0},
     2, 0, 34, [(120, 0), (45, 0)], 0.287779905428),
    ({'id': 5, 'hp': 15, 'meldie': 8, 'levels': {5: 5, 6: 0, 7: 7, 8: 3, 9: 1}, 'usage': {5: 0, 6: 0, 7: 2, 8: 0, 9: 1}, 'used': [28], 'align': 3, 'abil': [31, 37, 43], 'pred': ['mech'], 'tier': 0},
     {'id': 3, 'hp': 40, 'meldie': 6, 'levels': {5: 5, 6: 5, 7: 0, 8: 2, 9: 2}, 'usage': {5: 0, 6: 2, 7: 0, 8: 1, 9: 1}, 'used': [], 'align': 2, 'abil': [31, 37], 'pred': ['undead', 'eth'], 'tier': 3},
     1, 0, 34, [(9, 0), (20, 0)], 0.842461538462),
    ({'id': 2, 'hp': 10, 'meldie': 2, 'levels': {5: 5, 6: 4, 7: 7, 8: 4, 9: 5}, 'usage': {5: 2, 6: 2, 7: 0, 8: 1, 9: 0}, 'used': [3, 15], 'align': 0, 'abil': [37], 'pred': ['undead', 'eth', 'demon', 'sub'], 'tier': 0},
     {'id': 3, 'hp': 3, 'meldie': 6, 'levels': {5: 0, 6: 7, 7: 3, 8: 2, 9: 4}, 'usage': {5: 0, 6: 0, 7: 0, 8: 1, 9: 2}, 'used': [20], 'align': 5, 'abil': [37], 'pred': ['mech'], 'tier': 3},
     2, 0, 0, [(20, 0), (30, 0)], 0.099999999999),
    ({'id': 304, 'hp': 1, 'meldie': 2, 'levels': {5: 7, 6: 7, 7: 7, 8: 7, 9: 0}, 'usage': {5: 0, 6: 2, 7: 0, 8: 0, 9: 1}, 'used': [], 'align': 0, 'abil': [37, 43], 'pred': ['demon', 'sub'], 'tier': 2},
     {'id': 288, 'hp': 8, 'meldie': 2, 'levels': {5: 7, 6: 0, 7: 4, 8: 3, 9: 0}, 'usage': {5: 0, 6: 1, 7: 0, 8: 2, 9: 2}, 'used': [], 'align': 1, 'abil': [31, 43], 'pred': ['mech', 'eth'], 'tier': 2},
     1, 0, 0, [(8, 0), (60, 0)], 0.259898477158),
    ({'id': 261, 'hp': 10, 'meldie': 8, 'levels': {5: 3, 6: 7, 7: 5, 8: 4, 9: 0}, 'usage': {5: 2, 6: 0, 7: 0, 8: 2, 9: 0}, 'used': [], 'align': 2, 'abil': [43], 'pred': ['sub'], 'tier': 2},
     {'id': 3, 'hp': 300, 'meldie': 6, 'levels': {5: 2, 6: 0, 7: 1, 8: 4, 9: 2}, 'usage': {5: 0, 6: 0, 7: 2, 8: 0, 9: 0}, 'used': [], 'align': 5, 'abil': [37, 43], 'pred': [], 'tier': 0},
     2, 0, 34, [(1, 0), (30, 0)], 0.900000000001),
    ({'id': 2, 'hp': 40, 'meldie': 4, 'levels': {5: 0, 6: 0, 7: 0, 8: 7, 9: 0}, 'usage': {5: 1, 6: 0, 7: 0, 8: 0, 9: 0}, 'used': [], 'align': 2, 'abil': [], 'pred': [], 'tier': 0},
     {'id': 288, 'hp': 100, 'meldie': 4, 'levels': {5: 0, 6: 1, 7: 0, 8: 3, 9: 2}, 'usage': {5: 0, 6: 1, 7: 1, 8: 1, 9: 2}, 'used': [], 'align': 1, 'abil': [37, 43], 'pred': ['mech', 'sub'], 'tier': 0},
     2, 0, 0, [(2, 0), (6, 0)], 0.038461538462),
    ({'id': 2, 'hp': 40, 'meldie': 2, 'levels': {5: 3, 6: 3, 7: 3, 8: 7, 9: 2}, 'usage': {5: 0, 6: 2, 7: 1, 8: 0, 9: 0}, 'used': [], 'align': 0, 'abil': [31], 'pred': ['fly'], 'tier': 3},
     {'id': 320, 'hp': 3, 'meldie': 6, 'levels': {5: 2, 6: 0, 7: 5, 8: 1, 9: 0}, 'usage': {5: 0, 6: 1, 7: 0, 8: 1, 9: 1}, 'used': [3, 15], 'align': 4, 'abil': [], 'pred': ['undead', 'eth'], 'tier': 0},
     2, 0, 0, [(20, 0), (8, 0)], 0.995135135136),
    ({'id': 304, 'hp': 40, 'meldie': 8, 'levels': {5: 5, 6: 7, 7: 0, 8: 4, 9: 1}, 'usage': {5: 0, 6: 0, 7: 1, 8: 0, 9: 0}, 'used': [22], 'align': 5, 'abil': [], 'pred': [], 'tier': 3},
     {'id': 320, 'hp': 20, 'meldie': 4, 'levels': {5: 4, 6: 2, 7: 0, 8: 0, 9: 0}, 'usage': {5: 2, 6: 0, 7: 2, 8: 0, 9: 1}, 'used': [], 'align': 5, 'abil': [31, 37, 43], 'pred': ['undead', 'eth', 'demon', 'sub'], 'tier': 1},
     2, 0, 0, [(18, 0), (6, 0)], 0.990417886612),
    ({'id': 5, 'hp': 100, 'meldie': 6, 'levels': {5: 0, 6: 3, 7: 5, 8: 0, 9: 7}, 'usage': {5: 0, 6: 0, 7: 0, 8: 1, 9: 0}, 'used': [], 'align': 4, 'abil': [31], 'pred': ['eth', 'demon', 'fly'], 'tier': 1},
     {'id': 320, 'hp': 3, 'meldie': 8, 'levels': {5: 4, 6: 3, 7: 0, 8: 1, 9: 3}, 'usage': {5: 0, 6: 1, 7: 0, 8: 1, 9: 0}, 'used': [], 'align': 0, 'abil': [], 'pred': [], 'tier': 3},
     1, 0, 34, [(100, 0), (4, 0)], 0.997831978319),
    ({'id': 2, 'hp': 10, 'meldie': 6, 'levels': {5: 3, 6: 0, 7: 0, 8: 3, 9: 3}, 'usage': {5: 0, 6: 1, 7: 1, 8: 0, 9: 1}, 'used': [], 'align': 0, 'abil': [], 'pred': ['mech', 'demon'], 'tier': 1},
     {'id': 320, 'hp': 40, 'meldie': 8, 'levels': {5: 4, 6: 3, 7: 3, 8: 0, 9: 3}, 'usage': {5: 0, 6: 0, 7: 0, 8: 0, 9: 0}, 'used': [], 'align': 6, 'abil': [37, 43], 'pred': ['eth', 'demon', 'fly'], 'tier': 3},
     1, 3, 34, [(8, 0), (36, 0)], 0.003891050584),
]


def _combatant(side: dict, c33a: int, state: int) -> Combatant:
    predicates = set(side["pred"])
    abilities = set(side["abil"])
    profile = AugurCombatProfile(
        school_levels={SCHOOLS[s]: level for s, level in side["levels"].items()},
        slots_used={SCHOOLS[s]: 1 for s, used in side["usage"].items() if used > 0},
        spells_used=frozenset(side["used"]),
        enhanced_holy_symbol=0x1F in abilities,
        enhanced_necromancy_combat=0x25 in abilities,
        enhanced_elemental_combat=0x2B in abilities,
        is_hero=side["id"] < 0x100,
        is_king=side["id"] < c33a,
        alignment_ordinal=side["align"],
        undead="undead" in predicates,
        mechanical="mech" in predicates,
        demon="demon" in predicates,
        ethereal="eth" in predicates,
        submarine="sub" in predicates,
        flying="fly" in predicates,
        intelligence_tier=side["tier"],
        illusory_hero_active=state == 0x22,
    )
    return Combatant("x", hit_points=side["hp"], melee_damage_range=(1, side["meldie"]), augur_profile=profile)


@pytest.mark.parametrize("a, b, original_range, c33a, state, rates, expected", VECTORS)
def test_win_estimate_matches_the_original(monkeypatch, a, b, original_range, c33a, state, rates, expected):
    feed = iter(rates)
    monkeypatch.setattr(encounter, "_augur_melee_rate_and_archery", lambda own, opp, rng: next(feed))
    caster, target = _combatant(a, c33a, state), _combatant(b, c33a, state)
    assert augur_combat_win_estimate(caster, target, RANGES[original_range]) == pytest.approx(expected, abs=1e-9)


def _plain(hp: int = 10, **profile) -> Combatant:
    return Combatant("x", hit_points=hp, augur_profile=AugurCombatProfile(**profile))


def test_no_spell_known_leaves_the_figure_of_the_melee_alone():
    with_profile_a, with_profile_b = _plain(), _plain()
    bare_a, bare_b = Combatant("x", hit_points=10), Combatant("x", hit_points=10)
    for combat_range in (CombatRange.SPELL_RANGE, CombatRange.BOW_RANGE, CombatRange.MELEE_RANGE):
        assert augur_combat_figure_with_spells(with_profile_a, with_profile_b, combat_range) == (
            augur_combat_figure_with_spells(bare_a, bare_b, combat_range)
        )


def test_spells_never_count_in_melee_range():
    caster = _plain(school_levels={Ability.ELEMENTAL: 4})
    victim = _plain()
    in_melee = augur_combat_figure_with_spells(caster, victim, CombatRange.MELEE_RANGE)[0]
    at_spell_range = augur_combat_figure_with_spells(caster, victim, CombatRange.SPELL_RANGE)[0]
    assert in_melee < at_spell_range


def test_hand_of_death_like_decisive_floor_against_undead():
    # A level-1 Necromancer facing an Undead guarantees itself the whole (15 x 1 + 30) / 100 = 45% of the win chance
    # (no discount: the opponent has no school of its own), even though its melee figure is the same as the victim's.
    caster = _plain(school_levels={Ability.NECROMANCY: 1})
    undead = _plain(undead=True, is_hero=False)
    _, floor = augur_combat_figure_with_spells(caster, undead, CombatRange.SPELL_RANGE)
    assert floor == 45
    assert augur_combat_win_estimate(caster, undead) >= 0.45


def test_decisive_floor_is_skipped_against_a_first_side_opponent_unless_the_flag_is_set():
    # AK.OVR 0x5885: the floor against an ordinary (non-King, non-Undead) opponent is skipped when that opponent is the
    # first side of the combat (its id is the word at +0x10 of the outer routine) and the flag at +6 is false.
    caster = _plain(school_levels={Ability.NECROMANCY: 1})
    hero = _plain(is_hero=True)
    assert augur_combat_figure_with_spells(caster, hero, CombatRange.SPELL_RANGE, opponent_is_first_side=False)[1] == 45
    assert augur_combat_figure_with_spells(caster, hero, CombatRange.SPELL_RANGE, opponent_is_first_side=True)[1] == 0
    assert (
        augur_combat_figure_with_spells(
            caster, hero, CombatRange.SPELL_RANGE, opponent_is_first_side=True, decisive_flag_a=True
        )[1]
        == 45
    )
    # the win estimate puts the caster on the first side by default
    assert augur_combat_win_estimate(caster, hero, caster_is_second_side=True) < augur_combat_win_estimate(caster, hero)


def test_a_stronger_opponent_discounts_the_spells():
    caster = _plain(school_levels={Ability.NECROMANCY: 1})
    strong = _plain(undead=True, school_levels={Ability.WHITE: 4})
    weak = _plain(undead=True)
    floor_strong = augur_combat_figure_with_spells(caster, strong, CombatRange.SPELL_RANGE)[1]
    floor_weak = augur_combat_figure_with_spells(caster, weak, CombatRange.SPELL_RANGE)[1]
    assert floor_strong < floor_weak == 45


class _Coins:
    def __init__(self, *values):
        self.values = list(values)

    def random(self):
        return self.values.pop(0)


def test_school_damper_follows_the_places_field():
    nothing = augur_combat_school_damper()
    assert [nothing(school) for school in Ability] == [False] * len(list(Ability))
    college = augur_combat_school_damper(damp_college=Ability.ELEMENTAL)
    assert college(Ability.ELEMENTAL) is True and college(Ability.WHITE) is False
    # Dampening Magic: a coin toss for every school asked, the original's Random(2) = 1 (one draw per school)
    coins = _Coins(0.2, 0.7, 0.49)
    magic = augur_combat_school_damper(damp_magic=True, rng=coins)
    assert [magic(Ability.WHITE), magic(Ability.NECROMANCY), magic(Ability.ELEMENTAL)] == [True, False, True]
    assert coins.values == []


def test_a_damped_school_adds_nothing_to_the_estimate():
    # AK.OVR 0x177E, checked in the emulator over random sides in all three modes (same win chance, same coin draws).
    caster = _plain(school_levels={Ability.NECROMANCY: 1})
    undead = _plain(undead=True)
    free = augur_combat_figure_with_spells(caster, undead, CombatRange.SPELL_RANGE)
    damped = augur_combat_figure_with_spells(
        caster, undead, CombatRange.SPELL_RANGE, school_damped=lambda school: school is Ability.NECROMANCY
    )
    assert free[1] == 45  # the decisive floor against an Undead
    assert damped[1] == 0
    elsewhere = augur_combat_figure_with_spells(
        caster, undead, CombatRange.SPELL_RANGE, school_damped=lambda school: school is Ability.WHITE
    )
    assert elsewhere == free


def test_squares_wrap_to_sixteen_bits_like_the_original():
    # A figure of 300 squares to 90000, which the original's 16-bit arithmetic wraps to 24464 (a signed word).
    assert encounter._int16(300 * 300) == 24464
    assert encounter._int16(200 * 200) == -25536
    assert encounter._idiv(-7, 2) == -3  # truncates toward zero, like the processor's idiv
