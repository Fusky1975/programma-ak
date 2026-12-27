"""Army Type Table, transcribed from ``RULES.AK`` [6.3].

``speed`` and ``pay`` (recruit/maintenance cost) support the Recruit
action (``turn/recruit.py``); ``BASE_STRENGTH`` and ``NEMESIS`` support
battle math (``turn/combat.py``). The quality-level multiplier system is
NOT army-type-specific and lives in ``turn/combat.py`` instead.

Garrison's "Str" is asymmetric in the rulebook (3 defending, 1 attacking)
and is handled as two named constants (``GARRISON_DEFENSE_STRENGTH``,
``GARRISON_ATTACK_STRENGTH``) rather than forced into ``BASE_STRENGTH``.
Elephants' "Str" is listed as "V" (variable) in the rulebook -- not a
plain number -- so it's excluded from ``BASE_STRENGTH`` entirely rather
than guessed; code that needs an Elephants base strength must handle that
gap explicitly.

``MONSTROUS_ARMY_RACE`` encodes which army types are tied to one specific
non-humanoid race (rulebook: "you can't recruit Dragons in a Human
province or vice versa"). Every other type here is a mundane/humanoid
military unit, recruitable in any humanoid province ("You CAN recruit any
humanoid army type in any humanoid province") -- this module treats that
as symmetric (non-humanoid provinces can't recruit humanoid-only types
either). **Confirmed directly by the user, Phase 929** (see this
module's own Phase 929 addendum below, next to ``MONSTROUS_ARMY_RACE``,
for the full quote): both directions of the symmetry are real, not
just this project's own interpretation.

**Phase 914 -- real per-province data corroborates this reading, without
being a full disassembly-level proof.** This project's own real
`Mod_PAT`-decoded per-province recruit slots (`ProvinceState.
recruit_type_1`/`recruit_type_2`, Phase 278, straight from a real world
file -- see `turn/recruit.py`'s own module docstring) already sit in
`tests/fixtures/world/G3/GW3__T1`, unread for this specific question
until now. Every one of that world's 27 real monstrous-race provinces
(Dragons x4, Eagles x5, Entish x2, Mermish x4, Trollish x4, Werefolk x2,
Whales x6) has `recruit_type_1` set to *exactly* its own native
monstrous type and `recruit_type_2` set to the real "no second recruit
type" sentinel, `None` -- zero exceptions, and never a humanoid type in
either slot. Contrast this with the same world's 94 humanoid provinces,
57 of which *do* carry a genuine second, different type in
`recruit_type_2` (e.g. Legion+Elephants, Legion+Chariots,
Phalanx+Camel Corps -- all still humanoid-compatible types, matching the
rulebook's own "1 or 2 army types" [3.4] text). A monstrous province
that could ever recruit a humanoid type too would be a natural
candidate to show up with a genuine second slot the same way -- none
ever does. This doesn't test `is_army_type_compatible_with_race()`
directly (`recruit_type_1`/`recruit_type_2` only ever refine native-vs-
double-cost for a type the race gate *already* allows through, per
`turn/recruit_execution.py`'s own Phase 407 addendum, so a humanoid
type would never even reach this data for a monstrous province under
the *current* code regardless of whether the interpretation is right)
-- but it is real, independent evidence from the game's own world
generation about which types a monstrous province is ever expected to
offer, and it lines up with the symmetric reading in all 27 real
samples. Corroborating, not dispositive: a rulebook quote or a
disassembly of the real recruit-validation routine would still settle
it outright.

**Phase 929 -- confirmed directly by the user, settling it outright.**
Asked plainly (not a Legion example specifically, but the general
case): can a King/Hero holding, say, a Legion recruit another Legion in
a Dragon/Troll/Ent/Werefolk/Eagle/Merfolk/Whale province? "No, non è
possibile. Nelle province con quelle razze è possibile reclutare solo
unità militari corrispondenti a quelle razze. In pratica solo le razze
umanoidi (umani, nani, elfi, orchi) sono così versatili." ("No, it's
not possible. In provinces of those races, only military units
matching those races can be recruited. In practice only the humanoid
races -- humans, dwarves, elves, orcs -- are that versatile.") And the
converse: "non è possibile reclutare un'unità mostruosa in una
provincia umanoide: esempio, un re o un eroe che ha un'unità militare
di Dragon wings non può reclutare Dragon wings in una provincia di
umani" ("you can't recruit a monstrous unit in a humanoid province:
e.g. a King/Hero who has a Dragon Wing army can't recruit Dragon Wings
in a human province"). Both directions of the symmetric reading
`is_army_type_compatible_with_race()` (`turn/recruit.py`) already
implements are now a direct, sourced confirmation, not an
interpretation -- no code change needed, since the existing logic
already matches exactly: a monstrous type's own `MONSTROUS_ARMY_RACE`
entry already restricts it to its one native race (never a humanoid
province), and every other (humanoid-compatible) type's own fallback
already requires `province_race in HUMANOID_RACES` (never a monstrous
province).

**9 more real `army` ordinals, 20-28 (Phase 383)**: the AKGEN
reverse-engineering material's own `tables.army_types` catalog gives real
`id`/`name`/`code` entries for these ordinals -- Dinosaurs(Di),
Vampires(Va), Marauders(Ma), Shamans(Sh), Crossbow(Cr), Javelins(Ja),
Artil'ry(Ar), Spiders(Sp), D-Turtle(Dt) -- closing the gap
`ARMY_TYPE_BY_ORDINAL`'s own docstring previously flagged as "aren't in
the rulebook's Army Type Table [6.3] and have no ArmyType here either."
That's still true for their rulebook mechanics: none of these 9 appear
in RULES.AK [6.3], so they get no `ArmyTypeStats`/`BASE_STRENGTH`/
`NEMESIS` entry, same as before. The catalog's own `name` field
cross-checks as `ARMY_TYPE_DESIGNATION` (the short `atdesig` form), not
`ARMY_TYPE_NAME` (`atname`) -- confirmed by 5 known ordinals that
disambiguate the two tables (`Lt Cav`/`Hvy Cav`/`Camels`/`Wargs`/
`League` are all `atdesig`, not `atname`'s own longer forms). 7 of the 9
new values read as complete, unabbreviated words already (Dinosaurs,
Vampires, Marauders, Shamans, Crossbow, Javelins, Spiders) and are
reused for `ARMY_TYPE_NAME` too, matching this module's own existing
convention wherever `atname`/`atdesig` coincide. The remaining 2
(`Artil'ry`, `D-Turtle`) are visibly abbreviated forms with no confirmed
full `atname` available, so `ARMY_TYPE_NAME` is deliberately left without
entries for them -- an honest gap, not a guess. `MONSTROUS_ARMY_RACE`
gains exactly 1 new entry, `ArmyType.VAMPIRES: Race.VAMPISH` -- not by
name-symmetry guesswork but by the same catalog's own separately-stated
``world_generation.province_recruit_slots.special_races`` field: "direct
native unit type: Dragons, Eagles, Whales, Mermen, Ents, Trolls,
Werefolk or Vampires" -- an exact, independently-sourced 8-item list
whose first 7 already match this dict's own pre-existing entries 1:1,
strongly confirming the 8th belongs too. That same list conspicuously
excludes Dinosaurs, so `ArmyType.DINOSAURS` is deliberately **not**
added here despite the tempting `Race.SAURIAN`/"Dinosaur" name match --
unconfirmed name-symmetry alone isn't this project's evidentiary bar.
The other 7 new types (Marauders, Shamans, Crossbow, Javelins, Artil'ry,
Spiders, D-Turtle) have no matching `Race` member and stay unmapped too.
This closes a gap ``worldgen/initial_armies.py``'s own docstring
previously flagged by name ("Vampires are named in the source's own
list too, but this project's `ArmyType` enum has no Vampire-native
entry") -- see that module's own updated docstring.

**Phase 691**: a completely separate, independent source --
``AdvancedAbility.DRUIDIC_DINOSAURS``'s own real description
(``models/advanced_ability.py``) -- resolves Dinosaurs directly:
"Race: Saurian," a full Speed/Pay/Terrain/Nemesis stat row (now in
``ARMY_TABLE``/``NEMESIS`` above), and a variable Strength (5-10, see
``turn/strength.py roll_dinosaurs_strength()``, the same "excluded
from ``BASE_STRENGTH``, rolled per-battle" treatment Elephants already
gets). Dinosaurs are **still not** added to ``MONSTROUS_ARMY_RACE`` --
that dict's own real semantic is "native to a race's own home
province, and excluded from every humanoid province" (Dragons/Eagles/
etc.), whereas Dinosaurs are Elven-*trained* ("trainable only by
skilled Elven riders"), a ``turn/recruit.py``-level gate checked
directly against ``Race.ELVEN``, not this dict.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ak_engine.models.map import Terrain
from ak_engine.models.race import Race


class ArmyType(Enum):
    GARRISON = "GA"
    BOWMEN = "BO"
    AXEMEN = "AX"
    PHALANX = "PH"
    LEGION = "LE"
    LT_CAVALRY = "LC"
    HVY_CAVALRY = "HC"
    CHARIOTS = "CH"
    ELEPHANTS = "EL"
    CAMEL_CORPS = "CC"
    WARG_RIDERS = "WR"
    DRAGON_WING = "DR"
    EAGLE_WING = "EA"
    WHALES = "WH"
    FLEET = "FL"
    MERMEN = "ME"
    ENTS = "EN"
    TROLLS = "TR"
    WEREBEASTS = "WE"
    DINOSAURS = "DI"
    VAMPIRES = "VA"
    MARAUDERS = "MA"
    SHAMANS = "SH"
    CROSSBOW = "CR"
    JAVELINS = "JA"
    ARTILLERY = "AR"
    SPIDERS = "SP"
    D_TURTLE = "DT"


@dataclass(frozen=True, slots=True)
class ArmyTypeStats:
    speed: int
    pay: int
    home_terrain: tuple[Terrain, ...]
    adverse_terrain: tuple[Terrain, ...]


ARMY_TABLE: dict[ArmyType, ArmyTypeStats] = {
    ArmyType.GARRISON: ArmyTypeStats(1, 1, (), ()),
    ArmyType.BOWMEN: ArmyTypeStats(2, 2, (Terrain.FOREST, Terrain.JUNGLE), ()),
    ArmyType.AXEMEN: ArmyTypeStats(2, 2, (Terrain.FOREST, Terrain.MTNS), ()),
    ArmyType.PHALANX: ArmyTypeStats(2, 2, (Terrain.PLAINS,), (Terrain.FOREST, Terrain.JUNGLE, Terrain.SEA)),
    ArmyType.LEGION: ArmyTypeStats(2, 2, (), (Terrain.SEA,)),
    ArmyType.LT_CAVALRY: ArmyTypeStats(4, 2, (Terrain.PLAINS, Terrain.DESERT), ()),
    ArmyType.HVY_CAVALRY: ArmyTypeStats(3, 3, (Terrain.PLAINS,), (Terrain.FOREST, Terrain.JUNGLE, Terrain.MTNS, Terrain.SEA)),
    ArmyType.CHARIOTS: ArmyTypeStats(3, 3, (Terrain.PLAINS, Terrain.DESERT), (Terrain.FOREST, Terrain.JUNGLE, Terrain.MTNS, Terrain.SEA)),
    ArmyType.ELEPHANTS: ArmyTypeStats(2, 3, (Terrain.JUNGLE,), (Terrain.FOREST, Terrain.MTNS, Terrain.SEA)),
    ArmyType.CAMEL_CORPS: ArmyTypeStats(3, 3, (Terrain.DESERT,), (Terrain.FOREST, Terrain.JUNGLE, Terrain.SEA)),
    ArmyType.WARG_RIDERS: ArmyTypeStats(3, 3, (Terrain.FOREST,), (Terrain.SEA,)),
    ArmyType.DRAGON_WING: ArmyTypeStats(5, 4, (), ()),
    ArmyType.EAGLE_WING: ArmyTypeStats(5, 3, (Terrain.MTNS,), (Terrain.FOREST, Terrain.JUNGLE)),
    ArmyType.WHALES: ArmyTypeStats(4, 3, (Terrain.SEA,), (Terrain.PLAINS, Terrain.DESERT, Terrain.JUNGLE, Terrain.FOREST, Terrain.MTNS)),
    ArmyType.FLEET: ArmyTypeStats(2, 3, (Terrain.SEA,), (Terrain.PLAINS, Terrain.DESERT, Terrain.JUNGLE, Terrain.FOREST, Terrain.MTNS)),
    ArmyType.MERMEN: ArmyTypeStats(3, 2, (Terrain.SEA, Terrain.JUNGLE), (Terrain.DESERT, Terrain.MTNS)),
    ArmyType.ENTS: ArmyTypeStats(1, 3, (Terrain.FOREST, Terrain.JUNGLE), (Terrain.SEA, Terrain.DESERT)),
    ArmyType.TROLLS: ArmyTypeStats(2, 3, (Terrain.MTNS,), (Terrain.SEA,)),
    ArmyType.WEREBEASTS: ArmyTypeStats(3, 3, (Terrain.FOREST, Terrain.MTNS), (Terrain.SEA,)),
    # Phase 691: `AdvancedAbility.DRUIDIC_DINOSAURS`'s own real
    # description (`models/advanced_ability.py`) -- "Speed: 3; Pay: 3;
    # Home Terrain: None; Adverse Terrain: Sea."
    ArmyType.DINOSAURS: ArmyTypeStats(3, 3, (), (Terrain.SEA,)),
}

# Army types tied to one specific non-humanoid race (rulebook [3.4] example:
# "you can't recruit Dragons in a Human province or vice versa"). Any
# ArmyType not listed here is a mundane/humanoid military unit.
MONSTROUS_ARMY_RACE: dict[ArmyType, Race] = {
    ArmyType.DRAGON_WING: Race.DRAGONS,
    ArmyType.EAGLE_WING: Race.EAGLES,
    ArmyType.WHALES: Race.WHALES,
    ArmyType.MERMEN: Race.MERMISH,
    ArmyType.ENTS: Race.ENTISH,
    ArmyType.TROLLS: Race.TROLLISH,
    ArmyType.WEREBEASTS: Race.WEREFOLK,
    # Phase 383: confirmed by `special_races`' own explicit 8-item list
    # (see module docstring) -- not name-symmetry guesswork.
    ArmyType.VAMPIRES: Race.VAMPISH,
    # Phase 980: `AdvancedAbility.DRUIDIC_DINOSAURS`'s own real
    # description -- "Race: Saurian" -- a genuine exception to this
    # dict's usual "same race gates recruiting and shows as the army's
    # own race" shape: Dinosaurs are recruited only in an *Elven*
    # province (`turn/recruit.py _ELVEN_ONLY_ARMY_TYPES`, checked
    # before this dict is ever consulted for that purpose -- unaffected
    # by this entry), but the resulting army itself displays and fights
    # as Saurian, never Elven. No province is ever actually native-race
    # Saurian (`worldgen/special_race_placement.py SPECIAL_RACE_BASE_
    # COUNT` has no Saurian entry), so inverting this dict for world-gen
    # purposes (`worldgen/initial_armies.py NATIVE_ARMY_TYPE`) gains an
    # inert `Race.SAURIAN -> ArmyType.DINOSAURS` entry that's simply
    # never looked up.
    ArmyType.DINOSAURS: Race.SAURIAN,
}

# "Str" column of the Army Type Table. Garrison and Elephants are excluded;
# see the module docstring.
BASE_STRENGTH: dict[ArmyType, int] = {
    ArmyType.BOWMEN: 2,
    ArmyType.AXEMEN: 2,
    ArmyType.PHALANX: 3,
    ArmyType.LEGION: 3,
    ArmyType.LT_CAVALRY: 2,
    ArmyType.HVY_CAVALRY: 4,
    ArmyType.CHARIOTS: 3,
    ArmyType.CAMEL_CORPS: 2,
    ArmyType.WARG_RIDERS: 3,
    ArmyType.DRAGON_WING: 6,
    ArmyType.EAGLE_WING: 4,
    ArmyType.WHALES: 5,
    ArmyType.FLEET: 3,
    ArmyType.MERMEN: 2,
    ArmyType.ENTS: 6,
    ArmyType.TROLLS: 5,
    ArmyType.WEREBEASTS: 3,
}

# The types the rulebook's table does not list cannot be recruited (no pay), but the GM's editor (or an imported world)
# can create them, and they must still move and fight: strength and speed of the original's own tables (CTBOTH.PAS
# ``atstren``/``atspeed``, the bytes at AK.EXE 0x4F251/0x4EDFE).
_EXTRA_STRENGTH_AND_SPEED: dict[ArmyType, tuple[int, int]] = {
    ArmyType.VAMPIRES: (4, 4),
    ArmyType.MARAUDERS: (3, 3),
    ArmyType.SHAMANS: (3, 3),
    ArmyType.CROSSBOW: (3, 3),
    ArmyType.JAVELINS: (3, 3),
    ArmyType.ARTILLERY: (3, 3),
    ArmyType.SPIDERS: (3, 3),
    ArmyType.D_TURTLE: (3, 3),
}
EXTRA_TYPE_STRENGTH: dict[ArmyType, int] = {t: strength for t, (strength, _) in _EXTRA_STRENGTH_AND_SPEED.items()}


def army_speed(army_type: ArmyType) -> int:
    """Movement points of a fresh army of ``army_type``."""

    stats = ARMY_TABLE.get(army_type)
    return stats.speed if stats is not None else _EXTRA_STRENGTH_AND_SPEED[army_type][1]


GARRISON_DEFENSE_STRENGTH = 3
GARRISON_ATTACK_STRENGTH = 1

# Rulebook [6.3] "Nemesis" column: each key is 2/3 strength when fighting
# any type in its value set. "Beasts" was, through Phase 913, an
# unsourced name-symmetry guess ({Elephants, Camel Corps}, plus Dinosaurs
# via a separate, independently-sourced confirmation, Phase 691) --
# Phase 913's own three-avenue due diligence (every in-project "Beasts"
# quote, the unrelated desert-camels rule, every real turn-report letter
# available) confirmed dead ends across the board, leaving the guess
# neither escalated nor walked back.
#
# **Phase 928 -- closed for real, user-supplied direct rulebook
# quotation of the "TABELLA DELLE UNITA' MILITARI" itself** (Regolamento
# AK.txt, line 3062, right after the table's own Nemesis column entries
# for Lt Cavalry/Hvy Cavalry/Chariots at lines 2977-2982): "Per Beasts si
# intendono Cammelli, Elefanti, Bestie Mannare, Warg, Aquile e Draghi. I
# cavalli ne hanno una gran paura." ("Beasts means Camels, Elephants,
# Werebeasts, Wargs, Eagles and Dragons. Horses are greatly afraid of
# them.") -- six real members, not two: Camel Corps, Elephants,
# Werebeasts, Warg Riders, Eagle Wing, Dragon Wing. Dinosaurs join this
# set too, exactly as Phase 691 already established via `AdvancedAbility.
# DRUIDIC_DINOSAURS`'s own independent "They qualify as 'Beasts'" text --
# a real, separate Druidic-only army type absent from the base 15-type
# table for an unrelated reason (it's obtained through an Advanced
# Ability, not ordinary Recruit), not a contradiction of this table.
# Phase 696: made public (was `_BEASTS`) -- `AdvancedAbility.DRUIDIC_
# HORSE_CONTROL`'s own real text ("cavalry units directly led by the
# Druid no longer have the 'Beasts' nemesis") needs `turn/battle_
# line.py`'s nemesis-application code to check specifically against
# this set, not just "is this a nemesis at all" (Chariots stays a real
# nemesis for cavalry regardless of the ability).
BEASTS = frozenset(
    {
        ArmyType.CAMEL_CORPS,
        ArmyType.ELEPHANTS,
        ArmyType.WEREBEASTS,
        ArmyType.WARG_RIDERS,
        ArmyType.EAGLE_WING,
        ArmyType.DRAGON_WING,
        ArmyType.DINOSAURS,
    }
)

NEMESIS: dict[ArmyType, frozenset[ArmyType]] = {
    ArmyType.PHALANX: frozenset({ArmyType.LEGION}),
    ArmyType.LEGION: frozenset({ArmyType.HVY_CAVALRY}),
    ArmyType.LT_CAVALRY: frozenset({ArmyType.CHARIOTS}) | BEASTS,
    ArmyType.HVY_CAVALRY: frozenset({ArmyType.CHARIOTS}) | BEASTS,
    ArmyType.CHARIOTS: BEASTS,
    # Phase 691: `AdvancedAbility.DRUIDIC_DINOSAURS`'s own real
    # description -- "Nemesis: Phalanx".
    ArmyType.DINOSAURS: frozenset({ArmyType.PHALANX}),
    ArmyType.WARG_RIDERS: frozenset({ArmyType.EAGLE_WING}),
    ArmyType.DRAGON_WING: frozenset({ArmyType.BOWMEN}),
    ArmyType.EAGLE_WING: frozenset({ArmyType.BOWMEN}),
    ArmyType.WHALES: frozenset({ArmyType.MERMEN}),
    ArmyType.MERMEN: frozenset({ArmyType.BOWMEN}),
    ArmyType.ENTS: frozenset({ArmyType.AXEMEN, ArmyType.DRAGON_WING}),
    ArmyType.TROLLS: frozenset({ArmyType.AXEMEN}),
}


def is_nemesis_of(attacker_type: ArmyType, opponent_type: ArmyType) -> bool:
    """True if ``opponent_type`` is ``attacker_type``'s nemesis (2/3 strength)."""

    return opponent_type in NEMESIS.get(attacker_type, frozenset())


# Rulebook [7.2]: "Non-humanoid units (Eagles, Dragons, Whales and Mermen)
# can attack from above or below and contribute 100% of their strength to
# the battle" regardless of battle-line depth. This is a narrower set than
# `MONSTROUS_ARMY_RACE` -- Ents, Trolls and Werebeasts are non-humanoid
# *races* but fight as ordinary melee units in the line, not overflight
# attackers, so they're excluded here.
#
# "Non-humanoid air units, non-humanoid sea units and humanoid units are
# considered three separate groups when halving strength" for the
# multiple-units-attacking-the-same-target stacking penalty -- hence two
# groups, not one.
OVERFLIGHT_AIR = frozenset({ArmyType.DRAGON_WING, ArmyType.EAGLE_WING})
OVERFLIGHT_SEA = frozenset({ArmyType.WHALES, ArmyType.MERMEN})
OVERFLIGHT_TYPES = OVERFLIGHT_AIR | OVERFLIGHT_SEA


def is_overflight_unit(army_type: ArmyType) -> bool:
    return army_type in OVERFLIGHT_TYPES


def overflight_group(army_type: ArmyType) -> str | None:
    """'air', 'sea', or None if ``army_type`` isn't an overflight unit."""

    if army_type in OVERFLIGHT_AIR:
        return "air"
    if army_type in OVERFLIGHT_SEA:
        return "sea"
    return None


# Phase 521: the three purely sea-going army types -- `OVERFLIGHT_SEA`'s
# own Whales/Mermen plus Fleet (not an overflight unit itself, since it
# has no strength-halving stacking rule, but equally not a "land army").
# Used to classify AdvancedAbility.MARCH_CAVALRY/_INFANTRY's own "land
# armies".
#
# **Phase 523 correction**: Phase 521 originally left Dragon Wing/Eagle
# Wing counted as land-eligible ("no source narrows March's own 'land
# armies' wording to exclude them"). `AKGEN_reverse_engineering_report
# (3).md` SS97/SS99 now supplies that source: the compiled `MovementBonus`
# dispatcher (`AKE.EXE:0x21F6A-0x22080`) has an explicit `Dragonwing,
# Eaglewing: MovementBonus := 0` branch *before* the March/Naval branches
# -- "Dragons ed Eagles ... non ricevono punti movimento da March o
# Naval." Air wings do use their commander's Naval strength multiplier in
# a sea battle (SS97/SS101), just never a March/Naval *movement-point*
# bonus -- a real speed-5 unit with a fixed rate, not a "land army" for
# this specific purpose. `is_land_army()` now excludes `OVERFLIGHT_AIR`
# too, superseding the stale Phase 521 reasoning above.
SEA_ARMY_TYPES = OVERFLIGHT_SEA | frozenset({ArmyType.FLEET})


def is_land_army(army_type: ArmyType) -> bool:
    return army_type not in SEA_ARMY_TYPES and army_type not in OVERFLIGHT_AIR


# Phase 714 -- Fleet/Whale cargo-capacity subsystem (`turn/sea_
# transport.py`). `Regolamento AK.txt` (lines 1917-1926): "Una flotta
# può trasportare due unità di fanteria (inclusi Troll e Bestie
# Mannare) o un'unità montata (inclusi Elefanti e Cammelli)." The
# rulebook's own parenthetical examples aren't exhaustive over the 23
# land-eligible ArmyType members (`is_land_army()` above already
# excludes the 3 sea types and 2 air types) -- classified here only for
# the types whose own name is unambiguous, per that module's own
# docstring for the full reasoning:
# - Infantry (plainly-named line infantry, plus the rulebook's own
#   explicit Troll/Werebeast examples).
FLEET_INFANTRY_ARMY_TYPES = frozenset(
    {
        ArmyType.GARRISON,  # AK.EXE 0x41CC3: ordinals 0..4 (Garrison..Legion) are all "class 1" cargo
        ArmyType.BOWMEN,
        ArmyType.AXEMEN,
        ArmyType.PHALANX,
        ArmyType.LEGION,
        ArmyType.TROLLS,
        ArmyType.WEREBEASTS,
    }
)
# - Mounted (plainly mounted, plus the rulebook's own explicit
#   Elephant/Camel Corps examples).
FLEET_MOUNTED_ARMY_TYPES = frozenset(
    {
        ArmyType.LT_CAVALRY,
        ArmyType.HVY_CAVALRY,
        ArmyType.CHARIOTS,
        ArmyType.WARG_RIDERS,
        ArmyType.ELEPHANTS,
        ArmyType.CAMEL_CORPS,
    }
)
# Every other land-eligible type (Ents and Dinosaurs only, with
# the Druidic Transport ability; Crossbow, Javelins, Marauders, Shamans,
# Vampires, Spiders, D Turtle and Artillery never board a Fleet) needs `Advanced
# Ability.DRUIDIC_TRANSPORT` to board a Fleet at all -- see `turn/
# sea_transport.py`'s own `can_board()`.

# "Una flotta può trasportare due unità di fanteria... o un'unità
# montata" -- exclusive-or, not additive slots (see `can_board()`).
FLEET_INFANTRY_CAPACITY = 2
FLEET_MOUNTED_CAPACITY = 1
# `AdvancedAbility.DRUIDIC_WHALE_TRANSPORT`'s own real text: "Each
# Whale unit may transport one infantry unit."
WHALE_INFANTRY_CAPACITY = 1
# `AdvancedAbility.DRUIDIC_TRANSPORT`'s own real text: "Each fleet may
# transport one such unit" (one of the otherwise-ineligible types
# above, e.g. Ents/Dinosaurs -- its own separate, 1-unit capacity, not
# shared with the ordinary infantry/mounted rule).
DRUIDIC_TRANSPORT_CAPACITY = 1
# AK.EXE 0x41CC3/0x41D35: each unit has a boarding "class" (infantry 1; mounted 2; Ents/Dinosaurs 2 with the Druidic
# Transport ability, else they cannot board) and a Fleet holds 2 -- so an Ent aboard fills the whole Fleet, like a mounted
# unit, and "one such unit" cannot share it with infantry.
FLEET_CAPACITY_POINTS = 2

# Phase 717 -- `Regolamento AK.txt` (lines 1932-1934): "Le unità aeree
# (Draghi e Aquile) possono muovere per terra e per mare e possono
# terminare un turno sul mare. Possono trasportare un'unità di fanteria
# ciascuna." A real BASE mechanic, unconditional (no Advanced Ability
# needed, unlike the two Druidic Fleet/Whale extensions above) -- see
# `turn/sea_transport.py can_board()`. Reuses `OVERFLIGHT_AIR` directly
# as the carrier-type set (already the exact Dragon Wing/Eagle Wing
# pair) and `FLEET_INFANTRY_ARMY_TYPES` for eligible cargo (the
# rulebook's own "un'unità di fanteria", the same classification the
# Fleet/Whale rules already use).
AIR_INFANTRY_CAPACITY = 1


# Rulebook [6.3] "ARMY STRENGTH NOTES": race bonuses to basic strength.
# "Elves: +1 when fighting as Bowmen, +1 in Forest. Dwarves: +1 as Axemen,
# +1 in Mountains. Orcs: +1 as Phalanx, +1 in Mountains. Humans: +1 as
# Legion (no bonus for any terrain.)" Two independent bonuses per race:
# one tied to the army type being fielded, one tied to terrain (see
# turn/strength.py for how they combine with everything else).
RACE_TYPE_BONUS: dict[tuple[Race, ArmyType], int] = {
    (Race.ELVEN, ArmyType.BOWMEN): 1,
    (Race.DWARVEN, ArmyType.AXEMEN): 1,
    (Race.ORCISH, ArmyType.PHALANX): 1,
    (Race.HUMAN, ArmyType.LEGION): 1,
}

RACE_TERRAIN_BONUS: dict[tuple[Race, Terrain], int] = {
    (Race.ELVEN, Terrain.FOREST): 1,
    (Race.DWARVEN, Terrain.MTNS): 1,
    (Race.ORCISH, Terrain.MTNS): 1,
}

# Ordinal position in CTBOTH.PAS's `army` enum declaration (line 1239):
# "army = (garrison,bowmen,axemen,phalanx,legion,lcav,hcav,chariots,
# elephants,camels,wargriders,dragonwing,eaglewing,whaleleague,fleet,
# noarmy,mermen,ents,trolls,weres,dinosaurs,vampires,marauders,ea3..ea20)".
# This is what move-file Recruit phases use to list requested army types
# (see turn/recruit_decode.py) -- confirmed against real AK3__T*.K1 data,
# where every observed value decodes to a plausible type with no garbage.
# Ordinal 15 ("noarmy") is a sentinel, not a real type, and is omitted;
# ordinals 20+ (dinosaurs, vampires, marauders, ea3-ea20) aren't in the
# rulebook's Army Type Table [6.3] and have no ArmyType here either.
ARMY_TYPE_BY_ORDINAL: dict[int, ArmyType] = {
    0: ArmyType.GARRISON,
    1: ArmyType.BOWMEN,
    2: ArmyType.AXEMEN,
    3: ArmyType.PHALANX,
    4: ArmyType.LEGION,
    5: ArmyType.LT_CAVALRY,
    6: ArmyType.HVY_CAVALRY,
    7: ArmyType.CHARIOTS,
    8: ArmyType.ELEPHANTS,
    9: ArmyType.CAMEL_CORPS,
    10: ArmyType.WARG_RIDERS,
    11: ArmyType.DRAGON_WING,
    12: ArmyType.EAGLE_WING,
    13: ArmyType.WHALES,
    14: ArmyType.FLEET,
    16: ArmyType.MERMEN,
    17: ArmyType.ENTS,
    18: ArmyType.TROLLS,
    19: ArmyType.WEREBEASTS,
    20: ArmyType.DINOSAURS,
    21: ArmyType.VAMPIRES,
    22: ArmyType.MARAUDERS,
    23: ArmyType.SHAMANS,
    24: ArmyType.CROSSBOW,
    25: ArmyType.JAVELINS,
    26: ArmyType.ARTILLERY,
    27: ArmyType.SPIDERS,
    28: ArmyType.D_TURTLE,
}

# CTBOTH.PAS `noleader = 255` -- used in Recruit phases' `obj` field to
# mean "no specific leader" (e.g. assign to the garrison commander).
NO_LEADER_SENTINEL = 255


def resolve_leader_id(raw: int) -> int | None:
    """``NO_LEADER_SENTINEL`` decoded to ``None`` -- shared by every
    decode module that reads a raw leader-id field able to carry this
    sentinel (``turn/recruit_decode.py``, ``turn/army_list_decode.py``).
    """

    return None if raw == NO_LEADER_SENTINEL else raw


# CTBOTH.PAS `atname` (~line 1316), verbatim, positional with the `army`
# enum -- confirmed real and used via RUMORS.PAS's own
# `Say(Concat(tms,' ',atname[_atype]),spytype)`, matching PROSE.TXT's own
class _CuratedNameTable(dict):
    """A ``dict`` that falls back to a title-cased identifier for a key
    with no curated entry, instead of raising ``KeyError`` on ``[...]``.

    Bug fix (crash): ``ARMY_TYPE_NAME`` deliberately excludes
    ``ArmyType.ARTILLERY``/``D_TURTLE`` (no confirmed full ``atname``
    form for them -- see this dict's own comment above) -- a correct,
    honest gap when every caller reads it with ``.get()``, but several
    real callers across report/turn_report.py use bare
    ``ARMY_TYPE_NAME[army_type]`` instead, and the webapp's own army
    editor lets a GM set an army's type to either of these 2 directly
    (``army_type=list(ArmyType)``, no filtering) -- an entirely ordinary
    editor action. The very next battle/report involving that army then
    crashed with an unhandled ``KeyError``. The fallback reuses this
    project's own already-established, tested convention for exactly
    this situation: ``webapp/app.py``'s ``display_name()`` filter
    already falls back to ``value.name.replace("_", " ").title()`` for
    an uncurated enum member (confirmed by its own test,
    ``test_display_name_falls_back_to_the_bare_identifier_when_uncurated``).
    """

    def __missing__(self, key):
        return key.name.replace("_", " ").title()


# documented marker `"|: Army type name (\"Legion\", \"Fleet\" etc.)"`
# (found continuing to mine CTBOTH.PAS the way Phases 79-89 found their
# own real data). Ordinal 15 (`noarmy`, a sentinel) and ordinals 20+
# (`dinosaurs`, `vampires`, `marauders`, `ea3`-`ea20`) are excluded, same
# as `ARMY_TYPE_BY_ORDINAL` above.
ARMY_TYPE_NAME: dict[ArmyType, str] = _CuratedNameTable({
    ArmyType.GARRISON: "Garrison",
    ArmyType.BOWMEN: "Bowmen",
    ArmyType.AXEMEN: "Axemen",
    ArmyType.PHALANX: "Phalanx",
    ArmyType.LEGION: "Legion",
    ArmyType.LT_CAVALRY: "Light Cavalry",
    ArmyType.HVY_CAVALRY: "Heavy Cavalry",
    ArmyType.CHARIOTS: "Chariots",
    ArmyType.ELEPHANTS: "Elephants",
    ArmyType.CAMEL_CORPS: "Camel Corps",
    ArmyType.WARG_RIDERS: "Warg Riders",
    ArmyType.DRAGON_WING: "Dragons",
    ArmyType.EAGLE_WING: "Eagles",
    ArmyType.WHALES: "Whales",
    ArmyType.FLEET: "Fleet",
    ArmyType.MERMEN: "Mermen",
    ArmyType.ENTS: "Ents",
    ArmyType.TROLLS: "Trolls",
    ArmyType.WEREBEASTS: "Were-Beasts",
    # Phase 383: ordinals 20-28, confirmed only where the AKGEN catalog's
    # own designation value is already a complete, unabbreviated word --
    # see module docstring. `ARTILLERY`/`D_TURTLE` are deliberately
    # excluded (no confirmed full `atname` form for their abbreviated
    # `Artil'ry`/`D-Turtle` designations).
    ArmyType.DINOSAURS: "Dinosaurs",
    ArmyType.VAMPIRES: "Vampires",
    ArmyType.MARAUDERS: "Marauders",
    ArmyType.SHAMANS: "Shamans",
    ArmyType.CROSSBOW: "Crossbow",
    ArmyType.JAVELINS: "Javelins",
    ArmyType.SPIDERS: "Spiders",
})

# CTBOTH.PAS `atdesig` (~line 1288), verbatim, positional with the `army`
# enum -- a shorter, 9-char-max form distinct from `atname` above.
# Confirmed real and used via REPORTS.PAS's own army-listing line
# (`IF astate[an] = Zomboid THEN strx:= Concat(s,' Skel ',
# atdesig[Mod_AType(an)]) ELSE strx:= Concat(s,' ',atname[Mod_AType(an)])`
# -- `atdesig` for the compact "Skel <desig>" skeletal-army case,
# `atname` for the normal case) and SAY.PAS's own
# `astring:= atdesig[Mod_LAType(an)]`. Note `WHALES` diverges from
# `ARMY_TYPE_NAME` here (`'League'`, not `'Whales'`) -- a real, confirmed
# quirk of the Pascal source table itself (`whaleleague`'s own designator
# entry), not a transcription error.
ARMY_TYPE_DESIGNATION: dict[ArmyType, str] = {
    ArmyType.GARRISON: "Garrison",
    ArmyType.BOWMEN: "Bowmen",
    ArmyType.AXEMEN: "Axemen",
    ArmyType.PHALANX: "Phalanx",
    ArmyType.LEGION: "Legion",
    ArmyType.LT_CAVALRY: "Lt Cav",
    ArmyType.HVY_CAVALRY: "Hvy Cav",
    ArmyType.CHARIOTS: "Chariots",
    ArmyType.ELEPHANTS: "Elephants",
    ArmyType.CAMEL_CORPS: "Camels",
    ArmyType.WARG_RIDERS: "Wargs",
    ArmyType.DRAGON_WING: "Dragons",
    ArmyType.EAGLE_WING: "Eagles",
    ArmyType.WHALES: "League",
    ArmyType.FLEET: "Fleet",
    ArmyType.MERMEN: "Mermen",
    ArmyType.ENTS: "Ents",
    ArmyType.TROLLS: "Trolls",
    ArmyType.WEREBEASTS: "Weres",
    # Phase 383: ordinals 20-28, the AKGEN catalog's own confirmed
    # `atdesig` field (see module docstring's Phase 383 addendum for the
    # atname/atdesig disambiguation evidence).
    ArmyType.DINOSAURS: "Dinosaurs",
    ArmyType.VAMPIRES: "Vampires",
    ArmyType.MARAUDERS: "Marauders",
    ArmyType.SHAMANS: "Shamans",
    ArmyType.CROSSBOW: "Crossbow",
    ArmyType.JAVELINS: "Javelins",
    ArmyType.ARTILLERY: "Artil'ry",
    ArmyType.SPIDERS: "Spiders",
    ArmyType.D_TURTLE: "D-Turtle",
}
