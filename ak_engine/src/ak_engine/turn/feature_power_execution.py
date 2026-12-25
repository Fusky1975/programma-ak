"""Feature -> Power [5.8] "special function or event" execution -- Phase 616.

`Special Features.md` (a user-supplied direct `AK.EXE`/`AKE.EXE`/
`AK.OVR`/`AKGEN.EXE` disassembly reverse-engineering report, 2026-08-22)
resolved the blocker Phase 613's own investigation found: "per-feature
target data ... is modeled nowhere at all." The real answer is that
nothing is stored per-Feature at all -- `magfeat`/`power`/its ability-
or-race-or-temper-or-spell parameter/its `PowerCondition`/its cost are
all a pure deterministic function of `(feature_index, feature_type,
feature_x, feature_y)`, recomputed by `Set_Event` every time, never a
stored byte. `worldgen/internal_magical_locations.py`'s own Phase
361/365 formulas (independently built, months earlier) already matched
this new document's own `Set_Event` formulas exactly when cross-checked
directly -- strong confirmation the document is trustworthy, not just
another claim to take on faith. This module is the genuine *new* half:
Phase 616 only wired the *derivation*, never its *execution*.

**Scope of this phase (9 of the 25 real `Power`s)**: every `Power` whose
real effect is a direct, already-modeled `LeaderState` mutation or a
discovery-reveal with an existing consumer, and no player-supplied
argument -- `NEW_SEX`, `NEW_TEMP`, `NEW_RACE`, `UP_SKILL`, `UP_APT`,
`DN_SKILL`, `DN_APT`, `MAP_FEAT`, `SAGE_DISC`. The full `PowerCondition`/
cost/consent gating (`resolve_feature_power_attempt()`'s own early
section) is built completely, all 7 conditions, since every later phase
needs the same system -- built once, correctly, here, even though this
phase's own 9 powers only ever reach `PC_NONE`/`PAY_UP`/`SAME_ALIGN`/
`DRAIN_COURAGE` in practice (confirmed by checking `POWER_CONDITION_
PAIRS` for exactly these 9 keys).

**`MAP_PROV` was deliberately excluded from this phase's own
"tractable" bucket, despite being scoped in there originally**: the
real effect ("reveal 3-5 unknown lands, their inhabitants, location and
ruler") needed a per-Kingdom "which provinces are currently known"
tracking concept -- confirmed absent anywhere in this project at the
time (`GameState`'s own `kingdoms_met`/`kingdoms_met_since` track
diplomatic contact only, nothing at the province level; `ProvinceState.
owner_kingdom_id` is ownership, not a visibility/knowledge flag).
**Closed as of Phase 623** -- see this module's own Phase 623 addendum
below for the tracking concept and the wired effect; every real `Power`
is now wired, nothing left deliberately excluded any more.

**`SAGE_DISC`'s own selection was corrected in Phase 796 via direct
disassembly** (`Desktop/PROGRAMMA AK/Special Features.md`'s own address
table, `AK.OVR raw 0x11A9F-0x11BEE`, cross-confirmed by `DISCVAL.md`
section 6 independently flagging two sub-addresses inside this same
range) -- the real routine samples `1 + (IRand AND 3)` batches of up to
100 tries each and keeps the single running-minimum-`discval` candidate
across the whole sample, granting exactly ONE Discovery per success,
not 1-4. `models/discovery.py DISCOVERY_DISPLAY_VALUE` genuinely IS the
real selection criterion here (confirmed byte-for-byte), superseding
this module's own earlier Phase 616/619 "no difficulty table, pick
uniformly at random" placeholder. See `_reveal_sage_discoveries()`'s
own docstring for the full algorithm.

**Not credited to any `MeritTally`**: `MAP_FEAT`/`SAGE_DISC` explicitly
grant no Chancellor-office merit (`FPDESC.X2`'s own text, corroborated
by section 5.3) -- this module never touches `MeritTally.features_
discovered_first`/`.discoveries_found_first`, both scoped to Explore's
own and Practice's own separate, already-wired mechanics.

**Phase 619 -- the 8 SA-argument powers**: the 5 Oracles (`ORAC_ALIGN`/
`ORAC_POWER`/`ORAC_OFFICE`/`ORAC_GOLD`/`ORAC_TREAS`), `RECHARGE`,
`GRANT_WISH`, `GAMBLE` (`Special Features.md` sections 5.4-5.7, 9.1,
9.4). Unlike the 9 `TRACTABLE_POWERS` above, each needs a player-
supplied numeric argument -- the Search Encounter Plan's own `SAY`
tactic ("SA-y the ... number"), only correctly decodable since Phase
618 fixed `SearchTactic.say_text`'s own recovery. `parse_sa_argument()`
below pulls the number back out of that free text: the document gives
example phrases ("SA Tell me about character 1.") but never states the
real engine's own text-parsing algorithm, so this is a labeled,
reasonable interpretation of unsourced *parsing*, not a guess at the
*mechanic* itself (which number, and what it does with it, are both
fully sourced).

**Phase 620 -- `CAST_SPELL`/`ANS_PRAYER`'s Part_Sea/Flood/Earthquake
subset (superseded by Phase 621, kept for history)**: `Set_Spell`
(section 3.6) gives a real formula for which spell one of these two
powers grants, but almost every real candidate needed `(miscwrit AND
2) = 2` -- `miscwrit`'s own value was confirmed nowhere in the
surviving Pascal at the time, the same "real mechanic, unsourced
magnitude" class of gap as `Chance`'s own `gdday`. Only `Part_Sea`/
`Flood`/`Earthquake` were fully sourced end to end (a territory filter
instead of `miscwrit`). The effect ("converge on `AK.OVR 0x11802-
0x1193B`, which validates the eventual target and triggers the
appropriate magical action; does not permanently modify the
character's magic skill") is an automatic-success cast targeting the
Feature's own province -- `turn/cast_execution.py execute_cast()`'s
own existing `wand_skill_level` path (rulebook [3.11]'s "a spell cast
from a magic item is always successful"), reused verbatim rather than
inventing a parallel no-skill-roll mechanism.

**Phase 621 -- the full `Set_Spell`, all 13 real candidates**: a
second, independent user-supplied reverse-engineering report
(`miscwrit.md`, 2026-08-22) resolved `miscwrit` precisely: a persistent
16-bit bitmask (`GameState.miscwrit`, `GW` header field #33), whose
bit `0x0002` is confirmed **always set** in every real `GW3__T1`-`T12`
file this project actually targets (`6`/`0x0006` and `14`/`0x000E`
respectively). `worldgen/internal_magical_locations.py resolve_spell_
candidate()` now implements `Set_Spell`'s own complete, literal
`REPEAT...UNTIL found` loop (including `AnsPrayer`'s own White-Magic-
favoring inner loop) rather than Phase 620's `tries = 0`-only
approximation, and always returns a real `Spell` (proven to terminate
-- see that function's own docstring) instead of sometimes `None`.
Cross-checked against `execute_cast()`'s own dispatch: all 13 real
candidates (`Part_Sea`, `Bless`, `Skeletal_Army`, `Kill_Enemy`,
`Plague`, `Flood`, `Tornado`, `Earthquake`, `Oratory`, `Clairvoyance`,
`Illus_Terrain`, `Illus_Armies`, `Hide_Feature`) are already fully-
implemented castable spells in this project -- nothing new needed on
the casting side, only the derivation.

**Phase 622 -- `Power.CHANCE`, the last real gap in this subsystem**:
a third, independent user-supplied reverse-engineering report
(`gdday.md`, 2026-08-22) resolved `gdday` (`Chance`'s own sub-power
roll needs `(gameturn + gdday) AND 7`): a persistent 16-bit integer,
the real day-of-month of the turn's own "Due" date (`GameState.gdday`,
`GW` header field index 13). `worldgen/internal_magical_locations.py
derive_chance_sub_power()` implements the selector -- always one of 6
already-implemented powers (`NEW_SEX`, `NEW_TEMP`, `UP_SKILL`,
`DN_SKILL`, `CAST_SPELL`, `SAGE_DISC`), deterministic and RNG-free
(the real randomness lives downstream, in each sub-power's own already-
built effect). `Chance` never calls `Set_FCon` (CERTO) -- no cost,
alignment, gameturn, or consent gate ever applies, which falls out of
the existing machinery for free since `Power.CHANCE` was never in
`POWER_CONDITION_PAIRS` to begin with (`condition` stays `PC_NONE`).
`_resolve_chance()` below returns a result stamped with the resolved
**sub**-power, not `Power.CHANCE` itself -- `report/turn_report.py
describe_feature_power_attempt()` already dispatches purely on
`outcome.power`, so every existing POWMSG template (including the
`CAST_SPELL` one, reused for `Chance`'s own `rspell`-table spell draw
via `_resolve_terrain_spell()`) renders correctly with zero new
report-layer code. This closed every real gap in the Feature ->
Power [5.8] subsystem except the deliberately-dropped `MAP_PROV` (see
this module's own Phase 616 addendum above) -- closed next, below.

**Phase 623 -- `MAP_PROV`, the true last gap**: the user specified the
missing "known provinces" tracking concept directly: a province is
known to a Kingdom once that Kingdom has at least 1% recorded
exploration of it (`models/game_state.py ProvinceState.known_to_
kingdom()`, reusing the existing `explored_percent_by_kingdom` field,
Phase 69) -- and `turn/move_execution.py reveal_adjacent_provinces()`
now grants that 1% floor to a province's own neighbors whenever a
Kingdom's army/leader moves into it (the user's own example: "passing
by way of an adjacent province"). `MAP_PROV`'s own reveal count is
sourced (`Special Features.md`: `3 + (IRand MOD 3)`, i.e. 3-5
provinces) and its condition/cost gate was already fully wired since
Phase 616 (`POWER_CONDITION_PAIRS[Power.MAP_PROV] = (PAY_UP,
SAME_ALIGN, 10)`) -- only the effect itself was missing. Every real
`Power` is now wired.

**Phase 688 -- the two-Scout-orders consent gate.** `PROSE/PCOND.X2`
(user-supplied, quoted 3 times verbatim, once per condition except for
the specific cost named) confirms "to accept these terms, a character
must give two Scout orders when Searching this feature" for exactly
the 3 conditions that cost the character something -- `PAY_UP`,
`DRAIN_SKILL`, `DRAIN_COURAGE`. `_apply_condition_gate()` now checks
this first, before any of those 3 conditions' own cost-specific
checks -- `turn/search_execution.py`'s own docstring used to say this
had "nothing to consume it yet"; it does now.

**Phase 801 (`Desktop/POWMSG.md`, a disassembly-level report on
`POWMSG.X2`'s own selection chain).** Two real findings:

1. **A real, pre-existing bug in `_apply_condition_gate()`'s own
   `DRAIN_SKILL` branch**: the real Pascal (`AK.OVR 0x11FB9-0x1214A`,
   quoted in full) checks the *sum* of all 15 skill levels against the
   cost *before* touching anything ("if SumSkills(hero) < fpay then
   Reject else begin ... repeat ... until removed = fpay end") -- a
   clean, all-or-nothing guard. The code here instead looped up to
   `event.cost` times, decrementing a real skill each iteration, and
   only checked sufficiency *after* the loop -- a refusal could follow
   several already-applied decrements, contradicting this very
   function's own docstring promise ("a refusal never partially
   applies a cost"). Fixed: precompute the total skill sum and reject
   before any mutation; once that guard passes, a candidate ability is
   guaranteed to exist at every one of the `event.cost` iterations, so
   the old post-loop check and the inner "no candidates" break are both
   now dead code, removed. The document's own "protected ability index"
   nuance (a specific talent excluded from the draw for the first 1001
   attempts) has no proven symbolic identity ("la sua identificazione
   simbolica non è ancora provata") -- correctly left unimplemented.
2. **`resolve_feature_power_attempt()`'s own wrapper gains two new
   stamped fields** (`condition_cost`, `condition_satisfied`), used by
   `report/turn_report.py`'s new PCOND/MCOND composers -- see
   `FeaturePowerAttemptResult`'s own docstring for both.

`_resolve_grant_wish()`'s own real "invalid argument" behavior
(`AK.OVR 0x11CEC-0x11E46`) is also now fully sourced: an out-of-range
SA argument (`a<0` or `a>=15`) emits POWMSG choice 30 (the "SA-y an
ability number..." tutorial sentence) then choice 31 unconditionally,
with no skill ever compared -- this is the ordinary invalid-argument
refusal, not the "fdisc tier 2" discovery narration an earlier
docstring guessed at. No code change needed here -- `reason==
"invalid target"` already exists exactly as needed; only `report/
turn_report.py describe_feature_power_attempt()`'s own GRANT_WISH
branch needed to actually render it (Phase 801).

Two further real POWMSG.md findings were deliberately NOT attempted
this phase, per the user's own confirmed scope choice: POWMSG.X2
choice 18's own Illusory-Terrain hypothesis (content recovered, trigger
unconfirmed), and ORAC_POWER's own "has armies" narration (the real
compiled routine enumerates armies via `_ArmSay`, not the generic
sentence Phase 782 wired) -- both real, flagged for a possible future
phase.

Phase 804 addendum: ORAC_POWER's own "has armies" narration above is
now closed -- see `report/turn_report.py describe_feature_power_
oracle_power_armies()`, the real per-army `_ArmSay` enumeration
(Desktop/POWMSG.md Approfondimento 10, byte-verified). No change was
needed in this module: `oracle_target_leader_id`/`oracle_armies` were
already the exact data that new composer needed. ~~Only POWMSG.X2 choice
18's own Illusory-Terrain hypothesis remains open.~~ -- **closed as of
Phase 801, in this very module**: the trigger this paragraph called
unconfirmed turned out to be `CAST_SPELL`/`ANS_PRAYER` granting a
derived `Spell.ILLUS_TERRAIN` specifically -- see this module's own
`power_terrain_parameter()` (`worldgen/internal_magical_locations.py`),
the `cast_spell`/`cast_illusory_terrain` fields below, and
`report/turn_report.py`'s own `_POWMSG_CAST_SPELL_ILLUS_TERRAIN_SUCCESS`
-- this module's own later Phase 801 additions closed the gap this
introduction never came back to update.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, replace

from ak_engine.models.alignment import Alignment
from ak_engine.models.discovery import DISCOVERY_DISPLAY_VALUE, Discovery
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.feature import Feature
from ak_engine.models.game_state import (
    KNOWN_PROVINCE_MIN_PERCENT,
    ArmyState,
    GameState,
    LeaderState,
    record_newly_known_column,
)
from ak_engine.models.magic_feature import MagicFeature
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.office import Office
from ak_engine.models.power import Power, PowerCondition
from ak_engine.models.race import Race
from ak_engine.models.sex import Sex
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import TREASURE_WAND_SPELL, Treasure
from ak_engine.turn.cast_decode import CHARACTER_TARGET_SPELLS, NO_TARGET_SPELLS, CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.movement import NORMAL_MAP_BOUNDS
from ak_engine.turn.office_holder import resolve_office_holder
from ak_engine.worldgen.internal_magical_locations import (
    CHANCE_SPELL_TABLE,
    POWER_CONDITION_PAIRS,
    damp_college_ability_parameter,
    derive_chance_sub_power,
    power_ability_parameter,
    power_condition_cost,
    power_race_parameter,
    power_temper_parameter,
    power_terrain_parameter,
    resolve_power,
    resolve_power_condition,
    resolve_required_alignment,
    resolve_spell_candidate,
    resolve_visible_location,
)

_SA_ARGUMENT_RE = re.compile(r"\d+")


def parse_sa_argument(say_text: str) -> int | None:
    """Pulls the player's own numeric argument out of a `SAY` tactic's
    free text (Phase 619) -- tries the whole (stripped) text as a bare
    integer first (the simplest literal reading of "SA-y the number",
    and what every test fixture uses), else the first run of digits
    anywhere in the text (covers the document's own full-sentence
    examples, e.g. "Tell me about character 1"). `None` if no digits
    appear at all.
    """

    stripped = say_text.strip()
    try:
        return int(stripped)
    except ValueError:
        pass
    match = _SA_ARGUMENT_RE.search(stripped)
    if match is None:
        return None
    try:
        return int(match.group())
    except ValueError:
        # Bug fix (crash): Python 3.11+ caps int(str) conversion at
        # sys.get_int_max_str_digits() (4300 by default) and raises
        # ValueError above that. say_text comes straight from a Search
        # order's SAY tactic free text (parser/k1_moves.py's own
        # _recover_say_text(), no length cap), so a player naming a
        # Feature with a 5000-digit SAY argument used to raise this
        # unhandled ValueError here -- the first int(stripped) call
        # already guards the same conversion, this second one didn't.
        return None

# FPDESC.X2's own "up to a maximum of 4" -- real for UP_SKILL, source-
# confirmed stale for UP_APT (see power_condition_cost's own module).
MAX_SKILL_LEVEL = 4
# AK.OVR:0x12828's own real binary cap, overriding FPDESC.X2's stale
# "maximum of 4" text for UP_APT specifically (Special Features.md
# section 3.1, "il limite da usare è 5; il testo è obsoleto/incoerente").
MAX_APTITUDE_LEVEL = 5

TRACTABLE_POWERS = frozenset(
    {
        Power.NEW_SEX,
        Power.NEW_TEMP,
        Power.NEW_RACE,
        Power.UP_SKILL,
        Power.UP_APT,
        Power.DN_SKILL,
        Power.DN_APT,
        Power.MAP_FEAT,
        Power.SAGE_DISC,
        # Phase 623: now that "known provinces" exists (`models/game_
        # state.py ProvinceState.known_to_kingdom()`), MAP_PROV is
        # tractable too -- see this module's own Phase 623 addendum.
        Power.MAP_PROV,
    }
)

# Phase 619: the 8 powers whose real effect needs the Search Encounter
# Plan's own SAY tactic argument (see module docstring). `_apply_scout()`
# (`turn/search_execution.py`) checks membership in this set the same
# way it already checks `TRACTABLE_POWERS`.
SA_ARGUMENT_POWERS = frozenset(
    {
        Power.ORAC_ALIGN,
        Power.ORAC_POWER,
        Power.ORAC_OFFICE,
        Power.ORAC_GOLD,
        Power.ORAC_TREAS,
        Power.RECHARGE,
        Power.GRANT_WISH,
        Power.GAMBLE,
    }
)

# Office.EMPEROR(0)..Office.MAGE(7) -- exactly `Special Features.md`
# section 9.1's own "0-Emp, 1-Chanc, 2-Treas, 3-Marsh, 4-Adm, 5-Def,
# 6-Priest, 7-Mage" table, confirmed identical ordinals, no remapping.
_ORACLE_OFFICE_RANGE = range(0, 8)

# Phase 620: CAST_SPELL/ANS_PRAYER are tractable only when `FeaturePower
# Event.spell_parameter` resolved to one of Part_Sea/Flood/Earthquake
# (see module docstring) -- checked by `_apply_scout()` alongside
# `TRACTABLE_POWERS`/`SA_ARGUMENT_POWERS`.
TERRAIN_SPELL_POWERS = frozenset({Power.CAST_SPELL, Power.ANS_PRAYER})


@dataclass(slots=True, frozen=True)
class FeaturePowerEvent:
    """One `Feature`'s own fully-derived `Set_Event` outcome -- the
    "closed at algorithm/data level" claim `Special Features.md` makes,
    finally assembled end to end. Always resolvable for *any* real
    `Feature` (this is what "nothing is stored, always recompute" means
    in practice) -- `power` is `Power.PNONE` for the ~55% of real
    Features with no power at all (parity/Gastrap-Seal, see
    `resolve_visible_location()`), not a missing value.
    """

    power: Power
    magic_feature: MagicFeature
    ability_parameter: Ability | None = None
    race_parameter: Race | None = None
    temper_parameter: Temper | None = None
    condition: PowerCondition = PowerCondition.PC_NONE
    cost: int = 0
    required_alignment: Alignment | None = None
    # Phase 620: CAST_SPELL/ANS_PRAYER's own derived spell, only when it
    # resolved to one of the 3 territory-filtered candidates -- see
    # TERRAIN_SPELL_POWERS and this module's own Phase 620 addendum.
    spell_parameter: Spell | None = None
    # Phase 801 (Desktop/POWMSG.md choice 18): the fake terrain a Feature
    # announces when `spell_parameter` resolves to `Spell.ILLUS_TERRAIN`
    # specifically -- see `power_terrain_parameter()`'s own docstring for
    # the project-original selection formula. `None` for every other
    # spell (or when `spell_parameter` itself is `None`).
    illusory_terrain_parameter: Terrain | None = None
    # Phase 622: Power.CHANCE's own resolved sub-power (one of NEW_SEX/
    # NEW_TEMP/UP_SKILL/DN_SKILL/CAST_SPELL/SAGE_DISC), only when `state`
    # was given -- see this module's own Phase 622 addendum.
    chance_sub_power: Power | None = None


def derive_feature_event(feature: Feature, state: GameState | None = None) -> FeaturePowerEvent:
    """The real `Set_Event` derivation, recomputed fresh from `feature`'s
    own immutable identity (`feature_id`, `kind`, `coord.x`) every call
    -- deliberately never reads `feature.magic_location`/`.magic_power`
    (Phase 365's own *cached* copy of the same two formulas), matching
    the real engine's own "never trust a stored value" semantics exactly
    rather than a project-specific optimization's side effect. Cross-
    checked directly against 6 of `Special Features.md`'s own section 8
    real-`GW3__T1` rows (F#5/7/16/27/42/51/62/85/91/113 across multiple
    powers) -- see `tests/test_feature_power_execution.py`.

    `state` (Phase 620, optional, `None` for every pre-Phase-620 caller/
    test) is only ever consulted for `CAST_SPELL`/`ANS_PRAYER`'s own
    territory-filtered spell derivation, which needs the Feature's own
    province terrain -- omitted or an unknown province leaves `spell_
    parameter` `None` (unresolved), not a guess. `Power.CHANCE`'s own
    sub-power (Phase 622) also needs `state` (for `turn_number`/`gdday`)
    -- omitted leaves `chance_sub_power` `None` too, same convention.
    """

    location = resolve_visible_location(feature.kind, feature.feature_id, feature.coord.x)
    power = resolve_power(location, feature.feature_id, feature.kind.value)

    ability_parameter: Ability | None = None
    race_parameter: Race | None = None
    temper_parameter: Temper | None = None
    spell_parameter: Spell | None = None
    illusory_terrain_parameter: Terrain | None = None
    chance_sub_power: Power | None = None
    if power in (Power.UP_SKILL, Power.UP_APT, Power.DN_SKILL, Power.DN_APT):
        ability_parameter = power_ability_parameter(feature.kind, feature.feature_id)
    elif power is Power.DAMP_COLLEGE:
        ability_parameter = damp_college_ability_parameter(feature.kind, feature.feature_id)
    elif power is Power.NEW_TEMP:
        temper_parameter = power_temper_parameter(feature.kind, feature.feature_id)
    elif power is Power.NEW_RACE:
        race_parameter = power_race_parameter(feature.kind, feature.feature_id)
    elif power in TERRAIN_SPELL_POWERS and state is not None:
        province = state.provinces.get(feature.coord)
        if province is not None:
            spell_parameter = resolve_spell_candidate(
                feature.kind, feature.feature_id, province.effective_terrain(), power, state.miscwrit
            )
            if spell_parameter is Spell.ILLUS_TERRAIN:
                illusory_terrain_parameter = power_terrain_parameter(feature.kind, feature.feature_id)
    elif power is Power.CHANCE and state is not None:
        chance_sub_power = derive_chance_sub_power(state.turn_number, state.gdday)
        if chance_sub_power in (Power.UP_SKILL, Power.DN_SKILL):
            ability_parameter = power_ability_parameter(feature.kind, feature.feature_id)
        elif chance_sub_power is Power.NEW_TEMP:
            temper_parameter = power_temper_parameter(feature.kind, feature.feature_id)

    condition = PowerCondition.PC_NONE
    cost = 0
    required_alignment: Alignment | None = None
    pair = POWER_CONDITION_PAIRS.get(power)
    if pair is not None:
        condition = resolve_power_condition(power, feature.kind, feature.feature_id, feature.coord.x)
        cost = power_condition_cost(condition, pair[2])
        if condition is PowerCondition.SAME_ALIGN:
            required_alignment = resolve_required_alignment(feature.kind, feature.feature_id, feature.coord.x)

    return FeaturePowerEvent(
        power=power,
        magic_feature=location,
        ability_parameter=ability_parameter,
        race_parameter=race_parameter,
        temper_parameter=temper_parameter,
        condition=condition,
        cost=cost,
        required_alignment=required_alignment,
        spell_parameter=spell_parameter,
        illusory_terrain_parameter=illusory_terrain_parameter,
        chance_sub_power=chance_sub_power,
    )


@dataclass(slots=True, frozen=True)
class FeaturePowerAttemptResult:
    """One resolved attempt to use a `Feature`'s own power -- `applied`
    tells the caller whether the real effect happened at all; the rest
    are populated only for the specific `power`/outcome that occurred,
    for `report/turn_report.py` to narrate.
    """

    power: Power
    applied: bool
    reason: str | None = None  # set when applied is False
    # Phase 782: the real `PowerCondition` `_apply_condition_gate()`
    # refused on -- `None` for every applied=True result AND for a
    # `reason` set by power-specific logic that never touches the
    # condition gate at all (e.g. `Power.GAMBLE`'s own internal wager-
    # shortfall check, which independently produces the *same* "insufficient
    # gold" string for an unrelated reason). `report/turn_report.py
    # describe_feature_power_attempt()` dispatches its own generic
    # condition-refusal templates on this field specifically, not on
    # `.reason` alone, to avoid exactly that collision.
    condition_refused: PowerCondition | None = None
    # Phase 801: `event.cost` for a `PAY_UP`/`DRAIN_SKILL` event,
    # regardless of refused/satisfied -- both PCOND.X2's own "#" (the
    # pre-attempt terms) and MCOND.X2's own "#" (the post-attempt,
    # in-character "sacrifice accepted" companion) need the real number.
    # `None` for every other condition.
    condition_cost: int | None = None
    # Phase 801: set only when `_apply_condition_gate()` actually let
    # the attempt through (`applied` is True) for one of the 3 real
    # Scout-consent conditions (`PAY_UP`/`DRAIN_SKILL`/`DRAIN_COURAGE`)
    # -- `report/turn_report.py describe_feature_power_condition_
    # satisfied()`'s own real trigger for rendering `MCOND_TEMPLATE`.
    # `None` for a refusal and for every other condition (including a
    # successful `NEED_KING`/`SAME_ALIGN`/`G_TURN`/`PC_NONE` attempt --
    # those 3/4 conditions' own PCOND/MCOND narration stays a real,
    # separate, unresolved question, see this module's own Phase 790
    # addendum).
    condition_satisfied: PowerCondition | None = None
    # The place's condition, met or not: a met King/alignment/once-a-turn condition is greeted by name (MCOND.X2).
    condition: PowerCondition = PowerCondition.PC_NONE
    # A Chance place reports its drawn sub-power in ``power``; it still describes itself as a place of Chance.
    by_chance: bool = False
    # Phase 803 (Desktop/PCCOND.md): `event.required_alignment` --
    # already computed by `derive_feature_event()` whenever `condition
    # is PowerCondition.SAME_ALIGN`, just never carried onto this
    # result until now. `report/turn_report.py`'s own `$o` marker
    # resolution (`Alignment.value`, the real `outname` table -- NOT
    # `ALIGNMENT_ABBREVIATION`/`outab`) reads this field directly.
    # `None` for every other condition, including a `SAME_ALIGN`
    # refusal's own sibling conditions (`NEED_KING`/`G_TURN`).
    required_alignment: Alignment | None = None
    already_matched: bool = False  # NEW_TEMP/NEW_RACE's own real no-op (already that value)
    at_limit: bool = False  # UP_SKILL/UP_APT/DN_SKILL/DN_APT's own real no-op (already capped/floored)
    ability: Ability | None = None
    new_skill_level: int | None = None
    new_aptitude_level: int | None = None
    new_temper: Temper | None = None
    new_race: Race | None = None
    new_sex: Sex | None = None
    revealed_feature_id: int | None = None
    revealed_discoveries: tuple[Discovery, ...] = ()
    # Phase 623: MAP_PROV's own 3-5 newly-known provinces.
    revealed_province_coords: tuple[HexCoord, ...] = ()
    # Phase 616: the Feature's own derived `MagicFeature` (``POWMSG.X2``'s
    # own ``$\`` marker, see ``report/turn_report.py describe_feature_
    # power_attempt()``) -- always populated by ``resolve_feature_power_
    # attempt()`` regardless of outcome, since every real POWMSG message
    # this project reaches names the magic object itself.
    magic_feature: MagicFeature | None = None
    # The geographic Feature the power belongs to -- picks which form of the
    # magic feature's name a report shows (``magic_feature_display_name()``).
    feature_id: int | None = None
    # Phase 619: the 5 Oracles/Recharge/Grant Wish/Gamble -- populated
    # only for the specific power/outcome that occurred, same convention
    # as every field above. `ability`/`new_skill_level` above are reused
    # for GRANT_WISH (already exactly the right shape).
    oracle_target_leader_id: int | None = None  # ORAC_ALIGN/ORAC_POWER's own "character number"
    oracle_alignment: Alignment | None = None  # ORAC_ALIGN's own answer
    oracle_armies: tuple[ArmyState, ...] | None = None  # ORAC_POWER's own answer
    oracle_office: Office | None = None
    oracle_office_holder_leader_id: int | None = None
    oracle_office_holder_merit_points: int | float | None = None
    oracle_kingdom_id: int | None = None
    oracle_treasury: int | None = None  # ORAC_GOLD's own answer
    oracle_feature_id: int | None = None
    oracle_treasure: Treasure | None = None  # ORAC_TREAS's own answer
    recharged_item_id: int | None = None
    gamble_amount: int | None = None
    gamble_character_roll: int | None = None
    gamble_house_roll: int | None = None
    gamble_won: bool | None = None
    # Phase 620: CAST_SPELL/ANS_PRAYER's own derived spell -- set
    # whenever an attempt was made (regardless of whether the cast
    # itself ultimately succeeded), for report/turn_report.py's own
    # ``~`` marker.
    cast_spell: Spell | None = None
    # Phase 801 (Desktop/POWMSG.md choice 18): the fake terrain a
    # Feature announced -- only set when `cast_spell is Spell.ILLUS_
    # TERRAIN`, regardless of whether the cast itself succeeded (same
    # "attempt was made" convention as `cast_spell` above).
    cast_illusory_terrain: Terrain | None = None
    # 2026-12-15: what the place's own description (FPDESC.X2/SPDESC.X2, "The Pentagram will try to increase your skill
    # in Element Magic ...") names -- the event's parameters, stamped on every outcome (a refusal too: a Scout whose
    # single order is not enough to accept the terms is still told what the place does).
    described_ability: Ability | None = None
    described_race: Race | None = None
    described_temper: Temper | None = None
    described_spell: Spell | None = None


_SCOUT_CONSENT_CONDITIONS = (PowerCondition.PAY_UP, PowerCondition.DRAIN_SKILL, PowerCondition.DRAIN_COURAGE)


def _grant_for_new_level(state: GameState | None, leader: LeaderState, ability: Ability, level: int) -> None:
    """A skill raised by a feature's power to a high level (5 and up) grants the Advanced Ability of that level, as
    one raised by experience or practice does."""

    if state is not None and level >= 5:
        from ak_engine.turn.practice_execution import grant_advanced_ability_for_level

        grant_advanced_ability_for_level(state, leader, ability, level)


def _apply_condition_gate(
    state: GameState,
    leader_id: int,
    feature: Feature,
    event: FeaturePowerEvent,
    rng: random.Random,
    *,
    scout_orders_given: int = 0,
) -> str | None:
    """Checks/applies `event.condition` -- returns a real refusal reason
    string, or `None` if the attempt may proceed. Mutates `state`
    (treasury debit, skill drain, temper drain) only on a real accepted
    cost; a refusal never partially applies a cost.

    `scout_orders_given` (Phase 688, default 0 -- fail-closed for a
    caller that forgets to pass it) is `turn/search_execution.py
    _apply_scout()`'s own real Scout-tactic count -- PCOND.X2's own "to
    accept these terms, a character must give two Scout orders when
    Searching this feature" is checked first, before any of `PAY_UP`/
    `DRAIN_SKILL`/`DRAIN_COURAGE`'s own cost-specific checks below,
    since it's a precondition for being offered the terms at all, not a
    tiebreaker among other refusal reasons.
    """

    leader = state.leaders[leader_id]

    if event.condition is PowerCondition.NEED_KING and not leader.is_king:
        return "only a King may use this power"
    if event.condition is PowerCondition.SAME_ALIGN and leader.alignment is not event.required_alignment:
        return "wrong alignment"
    if event.condition is PowerCondition.G_TURN and feature.power_used_turn == state.turn_number:
        return "already used this gameturn"
    if event.condition in _SCOUT_CONSENT_CONDITIONS and scout_orders_given < 2:
        return "needs two Scout orders to accept these terms"

    if event.condition is PowerCondition.PAY_UP:
        kingdom = state.kingdoms.get(leader.kingdom_id) if leader.kingdom_id is not None else None
        if kingdom is None or kingdom.treasury < event.cost:
            return "insufficient gold"
        kingdom.treasury -= event.cost
    elif event.condition is PowerCondition.DRAIN_SKILL:
        if leader.skills is None:
            return "insufficient skill levels"
        skills = leader.skills
        # Phase 801: the real guard is the SUM of all 15 skill levels
        # against the cost, checked before any mutation at all (`AK.OVR
        # 0x11FB9-0x1214A`) -- fixes a real bug where this project's own
        # earlier per-iteration loop could already have decremented
        # several real skill levels before discovering insufficiency.
        total_skill = sum(skills.pair_for_ability(ability)[0] for ability in Ability)
        if total_skill < event.cost:
            return "insufficient skill levels"
        for _ in range(event.cost):
            candidates = [ability for ability in Ability if skills.pair_for_ability(ability)[0] > 0]
            ability = candidates[rng.randrange(len(candidates))]
            skill, aptitude = skills.pair_for_ability(ability)
            skills.set_pair_for_ability(ability, skill - 1, aptitude)
    elif event.condition is PowerCondition.DRAIN_COURAGE:
        if leader.temper is None or leader.temper is Temper.COWARDLY:
            return "a Coward may not use this feature"
        leader.temper = Temper(leader.temper.value - 1)

    return None


def resolve_feature_power_attempt(
    state: GameState,
    leader_id: int,
    feature: Feature,
    event: FeaturePowerEvent,
    rng: random.Random,
    *,
    sa_argument: int | None = None,
    scout_orders_given: int = 0,
) -> FeaturePowerAttemptResult:
    """Applies `event`'s own real effect for `leader_id`, gating on
    `event.condition` first (`_apply_condition_gate()`). Only the 9
    `TRACTABLE_POWERS` plus (Phase 619) the 8 `SA_ARGUMENT_POWERS` have
    a real effect branch below -- called by `turn/search_execution.py
    _apply_scout()` only for those 17 (see that module's own Phase
    616/619 addenda); any other `Power` reaching here (a future phase's
    own bug, not a real caller today) returns an unapplied result rather
    than guessing an effect. `sa_argument` (Phase 619) is the Search
    Encounter Plan's own `SAY` tactic argument, already recovered and
    parsed by the caller (`parse_sa_argument()`) -- `None` for every
    `TRACTABLE_POWERS` caller (unused) and for a `SA_ARGUMENT_POWERS`
    call where no `SAY` tactic was given at all. `scout_orders_given`
    (Phase 688) is `_apply_scout()`'s own real Scout-tactic count for
    this attempt -- see `_apply_condition_gate()`'s own Phase 688
    addendum for what it gates.

    Thin wrapper around `_resolve_feature_power_attempt_effect()`: stamps
    `event.magic_feature` onto every real outcome (POWMSG.X2's own
    ``$\\`` marker, see `report/turn_report.py describe_feature_power_
    attempt()`) without every one of that function's own many early
    returns having to repeat it. Phase 801: also stamps `condition_cost`/
    `condition_satisfied` here, for the same reason -- `event` (not just
    `result`) is needed to know them, and every per-power `_resolve_*()`
    function stays unaware of the condition that gated it. Phase 803:
    same treatment for `required_alignment` -- stamped unconditionally
    from `event.required_alignment`, which `derive_feature_event()`
    already computes whenever `event.condition is PowerCondition.
    SAME_ALIGN`.
    """

    result = _resolve_feature_power_attempt_effect(
        state, leader_id, feature, event, rng, sa_argument, scout_orders_given=scout_orders_given
    )
    condition_cost = event.cost if event.condition in (PowerCondition.PAY_UP, PowerCondition.DRAIN_SKILL) else None
    condition_satisfied = (
        event.condition if result.applied and event.condition in _SCOUT_CONSENT_CONDITIONS else None
    )
    return replace(
        result,
        magic_feature=event.magic_feature,
        condition_cost=condition_cost,
        condition_satisfied=condition_satisfied,
        condition=event.condition,
        by_chance=event.power is Power.CHANCE,
        required_alignment=event.required_alignment,
        described_ability=event.ability_parameter,
        described_race=event.race_parameter,
        described_temper=event.temper_parameter,
        described_spell=event.spell_parameter,
    )


def _resolve_feature_power_attempt_effect(
    state: GameState,
    leader_id: int,
    feature: Feature,
    event: FeaturePowerEvent,
    rng: random.Random,
    sa_argument: int | None,
    *,
    scout_orders_given: int = 0,
) -> FeaturePowerAttemptResult:
    power = event.power
    if power in TERRAIN_SPELL_POWERS:
        if event.spell_parameter is None:
            return FeaturePowerAttemptResult(power=power, applied=False, reason="power not yet wired")
    elif power is Power.CHANCE:
        if event.chance_sub_power is None:
            return FeaturePowerAttemptResult(power=power, applied=False, reason="power not yet wired")
    elif power not in TRACTABLE_POWERS and power not in SA_ARGUMENT_POWERS:
        return FeaturePowerAttemptResult(power=power, applied=False, reason="power not yet wired")

    refusal = _apply_condition_gate(state, leader_id, feature, event, rng, scout_orders_given=scout_orders_given)
    if refusal is not None:
        return FeaturePowerAttemptResult(power=power, applied=False, reason=refusal, condition_refused=event.condition)

    if event.condition is PowerCondition.G_TURN:
        feature.power_used_turn = state.turn_number

    leader = state.leaders[leader_id]

    if power in TERRAIN_SPELL_POWERS:
        return _resolve_terrain_spell(
            state, leader_id, feature, power, event.spell_parameter, rng, event.illusory_terrain_parameter
        )

    if power is Power.CHANCE:
        return _resolve_chance(state, leader_id, feature, event, rng)

    if power in SA_ARGUMENT_POWERS:
        if sa_argument is None:
            return FeaturePowerAttemptResult(power=power, applied=False, reason="no SA argument given")
        if power is Power.ORAC_ALIGN:
            return _resolve_orac_align(state, sa_argument)
        if power is Power.ORAC_POWER:
            return _resolve_orac_power(state, sa_argument)
        if power is Power.ORAC_OFFICE:
            return _resolve_orac_office(state, sa_argument)
        if power is Power.ORAC_GOLD:
            return _resolve_orac_gold(state, sa_argument)
        if power is Power.ORAC_TREAS:
            return _resolve_orac_treas(state, sa_argument)
        if power is Power.RECHARGE:
            return _resolve_recharge(state, leader_id, sa_argument)
        if power is Power.GRANT_WISH:
            return _resolve_grant_wish(leader, sa_argument, state)
        # Power.GAMBLE
        return _resolve_gamble(state, leader, sa_argument, rng)

    if power is Power.NEW_SEX:
        # A leader whose sex was never recorded (`None`, e.g. most Heroes
        # -- only King creation writes this field, Phase 260) has no real
        # "current value" to invert; toggling from an assumed MALE is a
        # low-stakes default (either starting point is a real, symmetric
        # outcome), not a sourced magnitude.
        if leader.sex is Sex.NON_BINARY:
            # Nothing to invert for a non-binary leader: the power finds nothing to change (like Temper already matching).
            return FeaturePowerAttemptResult(power=power, applied=True, already_matched=True)
        leader.sex = Sex.FEMALE if leader.sex is Sex.MALE else Sex.MALE
        return FeaturePowerAttemptResult(power=power, applied=True, new_sex=leader.sex)

    if power is Power.NEW_TEMP:
        if leader.temper is event.temper_parameter:
            return FeaturePowerAttemptResult(
                power=power, applied=True, already_matched=True, new_temper=event.temper_parameter
            )
        leader.temper = event.temper_parameter
        return FeaturePowerAttemptResult(power=power, applied=True, new_temper=event.temper_parameter)

    if power is Power.NEW_RACE:
        if leader.race is event.race_parameter:
            return FeaturePowerAttemptResult(
                power=power, applied=True, already_matched=True, new_race=event.race_parameter
            )
        leader.race = event.race_parameter
        return FeaturePowerAttemptResult(power=power, applied=True, new_race=event.race_parameter)

    if power in (Power.UP_SKILL, Power.UP_APT, Power.DN_SKILL, Power.DN_APT):
        ability = event.ability_parameter
        assert ability is not None
        if leader.skills is None:
            return FeaturePowerAttemptResult(power=power, applied=False, reason="no skill data recorded")
        skill, aptitude = leader.skills.pair_for_ability(ability)

        if power is Power.UP_SKILL:
            if skill >= MAX_SKILL_LEVEL:
                return FeaturePowerAttemptResult(power=power, applied=True, at_limit=True, ability=ability)
            deficiency = max(0, skill - aptitude + 1)
            if rng.random() >= (0.5**deficiency):
                return FeaturePowerAttemptResult(power=power, applied=False, reason="the roll failed", ability=ability)
            leader.skills.set_pair_for_ability(ability, skill + 1, aptitude)
            _grant_for_new_level(state, leader, ability, skill + 1)
            return FeaturePowerAttemptResult(power=power, applied=True, ability=ability, new_skill_level=skill + 1)

        if power is Power.UP_APT:
            if aptitude >= MAX_APTITUDE_LEVEL:
                return FeaturePowerAttemptResult(power=power, applied=True, at_limit=True, ability=ability)
            leader.skills.set_pair_for_ability(ability, skill, aptitude + 1)
            return FeaturePowerAttemptResult(power=power, applied=True, ability=ability, new_aptitude_level=aptitude + 1)

        if power is Power.DN_SKILL:
            if skill <= 0:
                return FeaturePowerAttemptResult(power=power, applied=True, at_limit=True, ability=ability)
            leader.skills.set_pair_for_ability(ability, skill - 1, aptitude)
            return FeaturePowerAttemptResult(power=power, applied=True, ability=ability, new_skill_level=skill - 1)

        # Power.DN_APT
        if aptitude <= 0:
            return FeaturePowerAttemptResult(power=power, applied=True, at_limit=True, ability=ability)
        leader.skills.set_pair_for_ability(ability, skill, aptitude - 1)
        return FeaturePowerAttemptResult(power=power, applied=True, ability=ability, new_aptitude_level=aptitude - 1)

    if power is Power.MAP_FEAT:
        return _reveal_unknown_feature(state, leader, rng)

    if power is Power.MAP_PROV:
        return _reveal_unknown_provinces(state, leader, rng)

    # Power.SAGE_DISC
    return _reveal_sage_discoveries(state, leader, rng)


def _reveal_unknown_feature(state: GameState, leader: LeaderState, rng: random.Random) -> FeaturePowerAttemptResult:
    """`MAP_FEAT` (section 5.3): "tell you of one previously unknown
    feature in your Kingdom" -- bumps one still-undiscovered (`fdisc ==
    0`) Feature to `fdisc == 1` ("Feature noto", a `?` in the Special
    column -- knowing it exists, not its power), the weakest real
    non-zero tier, matching the text's own "tell you of" (existence)
    rather than a stronger reveal the text doesn't claim.
    """

    if leader.kingdom_id is None:
        return FeaturePowerAttemptResult(power=Power.MAP_FEAT, applied=False, reason="no Kingdom to record this for")
    unknown = [f for f in state.features.values() if f.discovery_level(leader.kingdom_id) == 0]
    if not unknown:
        return FeaturePowerAttemptResult(power=Power.MAP_FEAT, applied=False, reason="no more features to reveal")
    feature = unknown[rng.randrange(len(unknown))]
    feature.discovered_by_kingdom[leader.kingdom_id] = 1
    return FeaturePowerAttemptResult(power=Power.MAP_FEAT, applied=True, revealed_feature_id=feature.feature_id)


_SAGE_DISC_SAMPLE_ATTEMPTS_PER_ROUND = 100


def _reveal_sage_discoveries(state: GameState, leader: LeaderState, rng: random.Random) -> FeaturePowerAttemptResult:
    """`SAGE_DISC` -- direct disassembly of the real routine (`Desktop/
    PROGRAMMA AK/Special Features.md` section 5.3's own address table:
    `AK.OVR raw 0x11A9F-0x11BEE`), cross-confirmed by `DISCVAL.md`
    section 6 independently flagging two sub-addresses inside this same
    range (`0x11B3E`/`0x11B58`) as real `discval` (`DS:3038`) accesses.

    The real algorithm samples `rounds = 1 + (IRand() AND 3)` batches of
    up to 100 tries each (`cmp word ptr [bp-4], 0x64`); each try draws a
    candidate Discovery (`IRand() MOD 64`), skips it if already known,
    and otherwise keeps the running minimum `discval` (`models/
    discovery.py DISCOVERY_DISPLAY_VALUE`) candidate seen across the
    *entire* sample -- `best_value` is initialized once, outside the
    round loop, so a later round's own candidate can still beat an
    earlier round's. Exactly ONE Discovery is ever granted per success,
    not 1-4 -- Phase 616/619's own `1 + IRand&3` reading misread
    "rounds" (how many 100-try sampling batches run) as "how many
    Discoveries are granted." `discval` genuinely IS the real selection
    criterion for *this* resolver (a `jge` skips any candidate whose own
    value isn't strictly lower than the running best) -- this doesn't
    contradict Phase 795's own finding that `discval` is display-order-
    only for the separate `ResearchDiscovery` resolver; two different
    real routines read the same array two different ways. No Chancellor
    merit credit (confirmed, not touched).

    `int(rng.random() * N)` throughout, not `rng.randrange()` -- this
    project's own `ScriptedRandom` test helper only overrides `.random()`/
    `.choice()` (Phase 656/795 precedent).
    """

    if leader.kingdom_id is None:
        return FeaturePowerAttemptResult(power=Power.SAGE_DISC, applied=False, reason="no Kingdom to record this for")
    kingdom = state.kingdoms.get(leader.kingdom_id)
    if kingdom is None:
        return FeaturePowerAttemptResult(power=Power.SAGE_DISC, applied=False, reason="no Kingdom to record this for")
    unknown = {d for d in Discovery if d not in kingdom.discoveries}
    if not unknown:
        return FeaturePowerAttemptResult(power=Power.SAGE_DISC, applied=False, reason="no more discoveries to reveal")

    rounds = 1 + int(rng.random() * 4)
    best_value: int | None = None
    best_candidate: Discovery | None = None
    for _ in range(rounds):
        for _ in range(_SAGE_DISC_SAMPLE_ATTEMPTS_PER_ROUND):
            candidate = Discovery(int(rng.random() * 64))
            if candidate not in unknown:
                continue
            value = DISCOVERY_DISPLAY_VALUE[candidate]
            if best_value is None or value < best_value:
                best_value = value
                best_candidate = candidate
    if best_candidate is None:
        return FeaturePowerAttemptResult(power=Power.SAGE_DISC, applied=False, reason="no more discoveries to reveal")
    kingdom.discoveries.add(best_candidate)
    return FeaturePowerAttemptResult(power=Power.SAGE_DISC, applied=True, revealed_discoveries=(best_candidate,))


def _reveal_unknown_provinces(state: GameState, leader: LeaderState, rng: random.Random) -> FeaturePowerAttemptResult:
    """`MAP_PROV` (Phase 623, `Special Features.md`): "sceglie `3 +
    (IRand MOD 3)`, quindi tenta di rivelare 3, 4 o 5 province" --
    passed to `AK.OVR 0x12928-0x12947`, the real mapping routine.
    "Known" is `ProvinceState.known_to_kingdom()` (Phase 623, `models/
    game_state.py`) -- each revealed province is set to the same
    `KNOWN_PROVINCE_MIN_PERCENT` floor `turn/move_execution.py
    reveal_adjacent_provinces()` already uses for ordinary adjacency
    discovery, not a separate, guessed magnitude. No Chancellor merit
    credit -- `FPDESC.X2`'s own text never mentions one, and no
    `MeritTally` field exists for "provinces mapped."
    """

    if leader.kingdom_id is None:
        return FeaturePowerAttemptResult(power=Power.MAP_PROV, applied=False, reason="no Kingdom to record this for")
    unknown = [coord for coord, province in state.provinces.items() if not province.known_to_kingdom(leader.kingdom_id)]
    if not unknown:
        return FeaturePowerAttemptResult(power=Power.MAP_PROV, applied=False, reason="no more provinces to reveal")
    count = min(len(unknown), 3 + rng.randrange(3))
    rng.shuffle(unknown)
    revealed = tuple(unknown[:count])
    kingdom = state.kingdoms.get(leader.kingdom_id)
    for coord in revealed:
        state.provinces[coord].explored_percent_by_kingdom[leader.kingdom_id] = KNOWN_PROVINCE_MIN_PERCENT
        if kingdom is not None:
            record_newly_known_column(kingdom, coord.x, state.board_width)
    return FeaturePowerAttemptResult(power=Power.MAP_PROV, applied=True, revealed_province_coords=revealed)


# -- Phase 619: the 8 SA-argument powers --


def _resolve_orac_align(state: GameState, target_leader_id: int) -> FeaturePowerAttemptResult:
    """`ORAC_ALIGN` (section 5.4): "SA-y the character number... and the
    character's alignment will become known to you." POWMSG 23: `"[ is
    $o character."`
    """

    target = state.leaders.get(target_leader_id)
    if target is None or target.alignment is None:
        return FeaturePowerAttemptResult(power=Power.ORAC_ALIGN, applied=False, reason="invalid target")
    return FeaturePowerAttemptResult(
        power=Power.ORAC_ALIGN,
        applied=True,
        oracle_target_leader_id=target_leader_id,
        oracle_alignment=target.alignment,
    )


def _resolve_orac_power(state: GameState, target_leader_id: int) -> FeaturePowerAttemptResult:
    """`ORAC_POWER` (section 5.4): "SA-y the character number... and the
    Oracle will tell you the number and type of all armies led by that
    character (but not the location)." `GameState.armies_commanded_by()`
    already gives exactly this; an empty tuple is a real "leads no
    armies" answer (POWMSG 24), not a failure.
    """

    target = state.leaders.get(target_leader_id)
    if target is None:
        return FeaturePowerAttemptResult(power=Power.ORAC_POWER, applied=False, reason="invalid target")
    armies = tuple(state.armies_commanded_by(target_leader_id))
    return FeaturePowerAttemptResult(
        power=Power.ORAC_POWER, applied=True, oracle_target_leader_id=target_leader_id, oracle_armies=armies
    )


def _resolve_orac_office(state: GameState, office_ordinal: int) -> FeaturePowerAttemptResult:
    """`ORAC_OFFICE` (section 5.4): "SA-y the Office number (0-Emp,
    1-Chanc, 2-Treas, 3-Marsh, 4-Adm, 5-Def, 6-Priest, 7-Mage)... and
    the leader for that office will be pronounced." `turn/office_
    holder.py resolve_office_holder()` already resolves this; a vacant
    office (POWMSG 21, "No one has accomplished anything...") is a real
    answer, not a failure.
    """

    if office_ordinal not in _ORACLE_OFFICE_RANGE:
        return FeaturePowerAttemptResult(power=Power.ORAC_OFFICE, applied=False, reason="invalid target")
    office = Office(office_ordinal)
    holder = resolve_office_holder(state, office)
    return FeaturePowerAttemptResult(
        power=Power.ORAC_OFFICE,
        applied=True,
        oracle_office=office,
        oracle_office_holder_leader_id=holder.leader_id if holder is not None else None,
        oracle_office_holder_merit_points=holder.merit_points if holder is not None else None,
    )


def _resolve_orac_gold(state: GameState, target_leader_id: int) -> FeaturePowerAttemptResult:
    """`ORAC_GOLD` (section 5.4/9.1): FPDESC.X2's own summary says
    "SA-y the Kingdom number (not the King's name)," but POWMSG 22's
    own real operational text -- `"[ is not a King but a Hero, and has
    little gold to speak of"` -- names a *character*, not a bare
    Kingdom index. Reconciled the same way this document's own prose
    already reads a Kingdom externally through its King: the argument
    is a leader id; a real King's own Kingdom treasury is revealed
    (POWMSG 25), any other leader (a Hero, or no such leader at all)
    refuses with POWMSG 22's own wording.
    """

    target = state.leaders.get(target_leader_id)
    if target is None or not target.is_king or target.kingdom_id is None:
        return FeaturePowerAttemptResult(
            power=Power.ORAC_GOLD, applied=False, reason="not a King", oracle_target_leader_id=target_leader_id
        )
    kingdom = state.kingdoms.get(target.kingdom_id)
    if kingdom is None:
        return FeaturePowerAttemptResult(
            power=Power.ORAC_GOLD, applied=False, reason="not a King", oracle_target_leader_id=target_leader_id
        )
    return FeaturePowerAttemptResult(
        power=Power.ORAC_GOLD,
        applied=True,
        oracle_target_leader_id=target_leader_id,
        oracle_kingdom_id=target.kingdom_id,
        oracle_treasury=kingdom.treasury,
    )


def _resolve_orac_treas(state: GameState, target_feature_id: int) -> FeaturePowerAttemptResult:
    """`ORAC_TREAS` (section 5.4): "SA-y a feature number... and the
    Oracle will tell you what treasure is hidden there." POWMSG 27:
    `"The treasure in the & is the \\."` `feature.treasure` may be
    `None` (a real, treasure-less Feature) -- `applied` stays `True`
    whenever the Feature itself is valid; the document gives no
    separate "empty" case, so `report/turn_report.py`'s own composer
    simply has no message for that specific sub-case (same "no
    recovered id, narrate nothing" stance other outcomes already use).
    """

    target = state.features.get(target_feature_id)
    if target is None:
        return FeaturePowerAttemptResult(power=Power.ORAC_TREAS, applied=False, reason="invalid target")
    return FeaturePowerAttemptResult(
        power=Power.ORAC_TREAS, applied=True, oracle_feature_id=target_feature_id, oracle_treasure=target.treasure
    )


def _resolve_recharge(state: GameState, leader_id: int, item_id: int) -> FeaturePowerAttemptResult:
    """`RECHARGE` (section 5.5): validates (1) a real item, (2) owned by
    the scouting character, (3) `item.treasure in TREASURE_WAND_SPELL`
    (the document's own "spell-casting item ordinals 15-34," already
    exactly this set), then `+1` charge. POWMSG 35 ("didn't own it") is
    reused for a nonexistent item id too -- from the player's own
    perspective an unowned and a nonexistent item look identical (no
    separate POWMSG id exists for "no such item"). POWMSG 36 ("not a
    spell-casting item"), POWMSG 28 (success).
    """

    item = state.items.get(item_id)
    if item is None or item.owner_leader_id != leader_id:
        return FeaturePowerAttemptResult(power=Power.RECHARGE, applied=False, reason="item not owned", recharged_item_id=item_id)
    if item.treasure not in TREASURE_WAND_SPELL:
        return FeaturePowerAttemptResult(
            power=Power.RECHARGE, applied=False, reason="not a spell-casting item", recharged_item_id=item_id
        )
    item.charges += 1
    return FeaturePowerAttemptResult(power=Power.RECHARGE, applied=True, recharged_item_id=item_id)


def _resolve_grant_wish(
    leader: LeaderState, ability_ordinal: int, state: GameState | None = None
) -> FeaturePowerAttemptResult:
    """`GRANT_WISH` (section 5.6): "SA-y the ability number... `skill <
    min(4, aptitude)` -> skill+1", a deterministic grant distinct from
    `UP_SKILL`'s own probabilistic roll. POWMSG choice 31 (can't grant,
    skill already at the aptitude/4 ceiling -- `at_limit`, the same real
    no-op shape `UP_SKILL`/`UP_APT` already use), choice 32 (success).

    Phase 801 (`Desktop/POWMSG.md` Approfondimento 2, `AK.OVR
    0x11CEC-0x11E46`, address-verified): an out-of-range argument
    (`ability_ordinal not in range(15)`, the real `a<0 or a>=15` guard --
    covers both "no SA argument given at all" and a genuinely invalid
    one, since the real `EAFA` register defaults to -1 when no digits
    were ever typed) always emits POWMSG choice 30 (the "SA-y an
    ability number..." tutorial sentence) *then* choice 31
    unconditionally, with no character skill ever compared. This is the
    ordinary invalid-argument refusal, not the "fdisc tier 2" discovery
    narration an earlier docstring guessed at -- see `report/turn_
    report.py describe_feature_power_attempt()`'s own `GRANT_WISH`
    branch for where this renders.
    """

    if ability_ordinal not in range(15):
        return FeaturePowerAttemptResult(power=Power.GRANT_WISH, applied=False, reason="invalid target")
    ability = Ability(ability_ordinal)
    if leader.skills is None:
        return FeaturePowerAttemptResult(power=Power.GRANT_WISH, applied=False, reason="no skill data recorded")
    skill, aptitude = leader.skills.pair_for_ability(ability)
    if not (skill < min(MAX_SKILL_LEVEL, aptitude)):
        return FeaturePowerAttemptResult(power=Power.GRANT_WISH, applied=True, at_limit=True, ability=ability)
    leader.skills.set_pair_for_ability(ability, skill + 1, aptitude)
    _grant_for_new_level(state, leader, ability, skill + 1)
    return FeaturePowerAttemptResult(power=Power.GRANT_WISH, applied=True, ability=ability, new_skill_level=skill + 1)


def _resolve_gamble(
    state: GameState, leader: LeaderState, amount: int, rng: random.Random
) -> FeaturePowerAttemptResult:
    """`GAMBLE` (section 5.7): "SA-y how much you wish to gamble... two
    rolls as the sum of two dice calls. If the character's roll is
    *strictly greater*, add the stake; otherwise subtract it" -- a tie
    is a real loss (`FPDESC.X2`'s own confirmed reading). POWMSG 32
    (insufficient treasury), 33 (win), 34 (loss, tie included).
    """

    kingdom = state.kingdoms.get(leader.kingdom_id) if leader.kingdom_id is not None else None
    if kingdom is None or kingdom.treasury < amount:
        return FeaturePowerAttemptResult(
            power=Power.GAMBLE,
            applied=False,
            reason="insufficient gold",
            gamble_amount=amount,
            oracle_target_leader_id=leader.leader_id,  # reused: the scouting leader, for report-layer $K resolution
        )
    character_roll = rng.randint(1, 6) + rng.randint(1, 6)
    house_roll = rng.randint(1, 6) + rng.randint(1, 6)
    won = character_roll > house_roll
    kingdom.treasury += amount if won else -amount
    return FeaturePowerAttemptResult(
        power=Power.GAMBLE,
        applied=True,
        gamble_amount=amount,
        gamble_character_roll=character_roll,
        gamble_house_roll=house_roll,
        gamble_won=won,
        oracle_target_leader_id=leader.leader_id,  # reused: the scouting leader, for report-layer $K resolution
    )


def _resolve_terrain_spell(
    state: GameState,
    leader_id: int,
    feature: Feature,
    power: Power,
    spell: Spell,
    rng: random.Random,
    illusory_terrain_parameter: Terrain | None = None,
) -> FeaturePowerAttemptResult:
    """`CAST_SPELL`/`ANS_PRAYER`'s own `Set_Spell` effect (section 3.6,
    Phase 620/621): an automatic-success cast (`turn/cast_execution.py
    execute_cast()`'s own `wand_skill_level` path -- the value itself
    is irrelevant beyond being non-`None`, since `_roll_cast_success()`
    only checks that). `_execute_part_sea()`/`_execute_flood()`/etc.
    (already built, untouched by this phase) then apply their own real
    cast-time precondition -- narrower than the derivation-time filter
    (`resolve_spell_candidate()`'s own terrain check), so a real
    `applied=False` here (e.g. a derived Part_Sea candidate whose
    province isn't actually Sea) is a genuine, sourced possibility,
    not a bug.

    **Target resolution (Phase 621 -- not every one of the 13 real
    candidates is province-targeted)**: `turn/cast_decode.py`'s own
    already-confirmed `PROVINCE_TARGET_SPELLS`/`CHARACTER_TARGET_
    SPELLS`/`NO_TARGET_SPELLS` classify all 13 real ones as 8
    province-targeted (the Feature's own province), 4 character-
    targeted (`Kill_Enemy`, `Oratory`, `Clairvoyance`, `Illus_Armies`),
    and 1 no-target (`Skeletal_Army`, `target=0`). For the 3 self-
    or-co-located-character spells (`Oratory`/`Clairvoyance`/
    `Illus_Armies`), the scouting character is a real, rulebook-
    sanctioned target ("cast on yourself or a co-located character")
    -- no player chose it, but self *is* a valid target, not a guess.
    `Kill_Enemy` has no such option (the rulebook requires the caster
    to have "desired the death of" a specific, player-chosen
    opponent) -- refused here honestly rather than self-targeting it
    (which the rulebook never describes as a valid use) or inventing
    an enemy to target.

    Also called from `_resolve_chance()` (Phase 622) for `Power.
    CHANCE`'s own `CastSpell` sub-branch -- same targeting logic
    applies unchanged, since none of that branch's own `rspell` table
    spells is `Kill_Enemy` either.

    **Phase 780 audit note**: both `encode_hex_number(feature.coord,
    NORMAL_MAP_BOUNDS[0])` below and the `execute_cast(...,
    board_width=NORMAL_MAP_BOUNDS[0], ...)` call right after it are
    deliberately left exactly as they were -- investigated directly, not
    assumed safe. `execute_cast()`'s own `_resolve_province_target()`
    decodes this exact `request.target` with whatever `board_width` it
    receives; since both the encode here and that decode always use the
    identical literal `NORMAL_MAP_BOUNDS[0]`, the round trip is self-
    consistent and returns the exact coordinate encoded, regardless of
    the real board size. Switching *either one* alone (e.g. to `state.
    board_width`) without the other would break this round trip the
    instant `state.board_width != NORMAL_MAP_BOUNDS[0]` -- left as a
    matched pair on purpose.

    **Phase 801 (`Desktop/POWMSG.md` choice 18)**: a real, previously
    unnoticed bug -- `spell is Spell.ILLUS_TERRAIN` needs a fake
    terrain (`CastRequest.terrain`), but nothing ever supplied one here
    before this phase, so `_execute_illus_terrain()` always refused
    with "fake terrain not specified" -- a Feature could never actually
    grant Illusory Terrain. `illusory_terrain_parameter` (`event.
    illusory_terrain_parameter`, `power_terrain_parameter()`'s own
    project-original formula) fixes this; stamped back onto the result
    as `cast_illusory_terrain` for `report/turn_report.py`'s own new
    choice-18 narration. `None` for every other spell (the `_resolve_
    chance()` call site never needs it, `Power.CHANCE`'s own spell
    table never includes `ILLUS_TERRAIN`).
    """

    leader = state.leaders[leader_id]
    if spell is Spell.KILL_ENEMY:
        return FeaturePowerAttemptResult(
            power=power, applied=False, reason="no automatic target for Kill_Enemy", cast_spell=spell
        )
    if spell in NO_TARGET_SPELLS:
        target = 0
    elif spell in CHARACTER_TARGET_SPELLS:
        target = leader_id
    else:
        target = encode_hex_number(feature.coord, NORMAL_MAP_BOUNDS[0])
    request = CastRequest(spell=spell, target=target, terrain=illusory_terrain_parameter)
    cast_result = execute_cast(
        state, leader.kingdom_id, leader_id, request, rng, board_width=NORMAL_MAP_BOUNDS[0], wand_skill_level=1
    )
    return FeaturePowerAttemptResult(
        power=power,
        applied=cast_result.applied,
        reason=cast_result.reason,
        cast_spell=spell,
        cast_illusory_terrain=illusory_terrain_parameter if spell is Spell.ILLUS_TERRAIN else None,
    )


def _resolve_chance(
    state: GameState, leader_id: int, feature: Feature, event: FeaturePowerEvent, rng: random.Random
) -> FeaturePowerAttemptResult:
    """`Power.CHANCE`'s own real effect (Phase 622, `gdday.md` sections
    5-6): applies `event.chance_sub_power`'s own already-implemented
    effect and returns a result stamped with that **sub**-power (not
    `Power.CHANCE`) -- `report/turn_report.py describe_feature_power_
    attempt()` dispatches purely on `outcome.power`, so this renders
    exactly like a real top-level occurrence of that power with no new
    report-layer code. `Chance` never calls `Set_FCon` (CERTO) -- the
    caller's own `_apply_condition_gate()` already never fires here
    (`Power.CHANCE` isn't in `POWER_CONDITION_PAIRS`, so `event.
    condition` is always `PC_NONE`), so no cost/alignment/gameturn/
    consent check applies, matching the source exactly.

    Duplicates a small, bounded amount of logic from the top-level
    `NEW_SEX`/`NEW_TEMP`/`UP_SKILL`/`DN_SKILL` branches above rather
    than sharing a parameterized helper -- each branch is a few lines,
    and keeping the well-tested top-level dispatch untouched outweighs
    the modest duplication.

    Phase 803 (`Desktop/PCCOND.md`): the `NEW_TEMP` residue (1) is a
    real, confirmed dead branch in the compiled `AK.OVR` sub-dispatcher
    -- see that branch's own inline comment below for the full account.
    """

    leader = state.leaders[leader_id]
    sub_power = event.chance_sub_power
    assert sub_power is not None

    if sub_power is Power.NEW_SEX:
        if leader.sex is Sex.NON_BINARY:
            return FeaturePowerAttemptResult(power=sub_power, applied=True, already_matched=True)
        leader.sex = Sex.FEMALE if leader.sex is Sex.MALE else Sex.MALE
        return FeaturePowerAttemptResult(power=sub_power, applied=True, new_sex=leader.sex)

    if sub_power is Power.NEW_TEMP:
        # PCCOND.md Approfondimento 2 (AK.OVR raw 0x12A61, byte-verified):
        # the real compiled sub-dispatcher's own CMP chain (residues 1,
        # 3, 4, 6, 11, 15) never compares `fpow2` against `2` (NewTemp)
        # at all -- a confirmed, real compiled anomaly (deliberately NOT
        # "corrected" to the evidently-intended `CMP AL,2`, per the
        # document's own explicit warning against silently normalizing
        # this to an equivalence-with-the-original mode). A residue-1
        # `Chance` reaches the routine's own common exit with no
        # secondary effect applied at all, silently. `derive_feature_
        # event()`'s own `elif chance_sub_power is Power.NEW_TEMP:
        # temper_parameter = power_temper_parameter(...)` line is kept
        # unchanged -- `Set_Event` really does compute/write this value
        # for this residue in the real game (`prepara il temperamento
        # in EA F8`); only this downstream apply-step's own (non-)use
        # of it changes.
        return FeaturePowerAttemptResult(power=Power.CHANCE, applied=False, reason="no secondary effect for this residue")

    if sub_power in (Power.UP_SKILL, Power.DN_SKILL):
        ability = event.ability_parameter
        assert ability is not None
        if leader.skills is None:
            return FeaturePowerAttemptResult(power=sub_power, applied=False, reason="no skill data recorded")
        skill, aptitude = leader.skills.pair_for_ability(ability)

        if sub_power is Power.UP_SKILL:
            if skill >= MAX_SKILL_LEVEL:
                return FeaturePowerAttemptResult(power=sub_power, applied=True, at_limit=True, ability=ability)
            deficiency = max(0, skill - aptitude + 1)
            if rng.random() >= (0.5**deficiency):
                return FeaturePowerAttemptResult(
                    power=sub_power, applied=False, reason="the roll failed", ability=ability
                )
            leader.skills.set_pair_for_ability(ability, skill + 1, aptitude)
            _grant_for_new_level(state, leader, ability, skill + 1)
            return FeaturePowerAttemptResult(power=sub_power, applied=True, ability=ability, new_skill_level=skill + 1)

        # Power.DN_SKILL
        if skill <= 0:
            return FeaturePowerAttemptResult(power=sub_power, applied=True, at_limit=True, ability=ability)
        leader.skills.set_pair_for_ability(ability, skill - 1, aptitude)
        return FeaturePowerAttemptResult(power=sub_power, applied=True, ability=ability, new_skill_level=skill - 1)

    if sub_power is Power.SAGE_DISC:
        return _reveal_sage_discoveries(state, leader, rng)

    # Power.CAST_SPELL: `rspell[IRand AND 7]`, a fresh draw per
    # evaluation (section 6.5/7.2) -- reuses `_resolve_terrain_spell()`
    # verbatim, since none of `CHANCE_SPELL_TABLE`'s 8 spells is
    # `Kill_Enemy` (see this module's own Phase 622 addendum).
    spell = CHANCE_SPELL_TABLE[rng.randrange(len(CHANCE_SPELL_TABLE))]
    return _resolve_terrain_spell(state, leader_id, feature, Power.CAST_SPELL, spell, rng)
