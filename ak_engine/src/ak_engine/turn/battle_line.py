"""Battle line-up (rulebook [7.2]).

Builds on ``turn/combat.py``'s isolated formulas to answer "how do two
forces line up, and what's each column's total strength". It does NOT
decide who wins, eliminate armies, or handle duels/pursuit/retreat/
aftermath -- see ``turn/combat.py`` and ``ak_engine/README.md``.

Units arrive here with a pre-computed ``effective_strength`` -- see
``turn/strength.py`` for the race/terrain/quality/special-factors
calculator that produces it; this module only handles line-up and
column aggregation.

**Line-up algorithm**, from the rulebook text: "The length of the line is
limited to the line length of the smallest force... The two opposing
forces place their best armies in the front of the line. The weaker
armies usually line up behind the front line, and contribute 50% of their
strength... If there are enough armies for a third line, they are only
25%... and so on." Read literally, this is: sort each side's units
strongest-first, then deal them across ``line_length`` columns filling
the front line first, then the second line, etc. (a "snake draft").

**Terrain-based line-length shortening** ("The line may be shortened by
mountainous or wooded terrain on the flanks of the defender... see the
Terrain Table") is now sourced: the rulebook's Terrain Table [1.6] gives a
"Length of battle line (in #armies)" range per terrain (e.g. Mountain
1-3, Plains 5-10) -- see ``models.map.TERRAIN_LINE_LENGTH_RANGE`` and
``roll_terrain_line_length_cap`` below. The rulebook gives a range, not a
formula for picking within it, so that pick is a uniform random roll --
a documented choice, not a sourced rule.

Tactical-ability switching (``switch_chance``, ``maybe_switch_front_line``,
``apply_tactical_switches``) implements "The switch will only be made if
the army strength of the current front-line unit is less than the
strength of a rearward unit, after adjustments are made for all nemesis
effects... the defender always gets the last chance to switch" --
``apply_tactical_switches`` is the per-column orchestrator (attacker
switch, then defender), wired into ``resolve_battle`` since Phase 34;
``maybe_switch_front_line``/``switch_chance`` stay available standalone
for direct use.

**Nemesis penalty across columns** (Phase 33, ``apply_nemesis_penalties``):
``turn/strength.py compute_effective_strength``'s own ``opponent_army_type``
parameter can only apply the rulebook [6.3] 2/3 nemesis penalty when a
single known opponent is given upfront (e.g. a 1v1 Duel/Pursuit check) --
the main battle line's actual pairings only exist here, after
``assign_battle_lines`` runs. ``apply_nemesis_penalties`` fills that gap
for stacked, multi-unit columns; see its own docstring for the pairing
interpretation. Applied *after* ``apply_tactical_switches`` in
``resolve_battle``, against the final post-switch lineup -- see that
function's docstring for why.

**Phase 875 -- removed confirmed-dead ``contest_columns``/``ColumnContest``**
(a zero-caller sweep across ``turn/`` found both had no real consumer
anywhere in ``src/``, only their own 3 direct unit tests). Both were early
scaffolding around the same ``estimate_win_probability`` logistic curve
this project still uses elsewhere for a genuinely different purpose
(``turn/battle_orchestrator.py``'s own 1v1 Duel-outcome approximation) --
but the real, per-column battle resolution has used ``turn/battle_
resolution.py resolve_battle()``'s own deterministic BRES-score pipeline
(Phase 370) since well before this session, which decides an actual
winner instead of merely estimating a probability per column with no
elimination. ``estimate_win_probability`` itself is untouched, still real
and used.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace

from ak_engine.models.alignment import Alignment
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.models.army_type import BEASTS, ArmyType, is_overflight_unit, overflight_group
from ak_engine.models.map import TERRAIN_LINE_LENGTH_RANGE, Terrain
from ak_engine.turn.combat import Quality, apply_nemesis_penalty, line_contribution, win_probability


@dataclass(slots=True)
class BattleUnit:
    army_type: ArmyType
    effective_strength: float
    source_id: int | None = None  # opaque caller id (e.g. an ArmyState id), for post-battle bookkeeping
    # Phase 43, rulebook [4.32]/[7.2]: an overflight unit whose controller
    # has insufficient Druidic ability for it is "held back" instead of
    # rear-targeting -- see column_strength's docstring. False for every
    # non-overflight unit regardless of this field (irrelevant to them).
    druidic_rear_targeting_blocked: bool = False
    # Phase 298, rulebook [7.5]: "If it fought as a Green or Depleted
    # unit because of insufficient Druidic ability, it has 60%/20% of
    # the normal chance to improve" -- turn/aftermath.py roll_quality_
    # change()'s own led_by_insufficient_druid parameter. True whenever
    # this unit's own strength was actually computed with a nonzero
    # druidic_shortfall (turn/battle_orchestrator.py's own
    # druidic_shortfall_for()), independent of army_type -- unlike
    # druidic_rear_targeting_blocked above, this isn't limited to
    # overflight units.
    led_by_insufficient_druid: bool = False
    # The quality the unit actually fought as when led with a Druidic
    # shortfall (all modifiers applied); None when there was no shortfall.
    druid_fought_as: Quality | None = None
    # The same, had the random fanaticism roll not counted (it is void outside the front line).
    druid_fought_as_unfanatic: Quality | None = None
    # The size of that shortfall (rulebook [4.32] Druid Table level minus the commander's Druidic skill), the race
    # the army belongs to and the leader who commanded it -- what NODRU.X's report sentence ("The Elves commanded by X
    # were not impressed by his lack of leadership ability") is written from: the variant is the shortfall itself.
    druidic_shortfall: int = 0
    army_race: Race | None = None
    commander_leader_id: int | None = None
    # Phase 392: this unit's own owning Kingdom's race is one of the four
    # rulebook-defined humanoids (Human/Elven/Dwarven/Orcish, ``models/
    # race.py HUMANOID_RACES``) -- set once at ``turn/battle_orchestrator.py
    # _build_battle_units()`` time (where Kingdom context still exists;
    # a bare ``BattleUnit`` has no race of its own to derive this from
    # later). Consumed by the Werebeast bite-transform check -- see
    # that module's own Phase 392 addendum.
    is_humanoid_race: bool = False
    # The type of the unit whose presence cost this one a third of its strength ([6.3]: "a unit is a nemesis to its
    # opponent..."), set by ``apply_nemesis_penalties()`` only when the penalty really applied -- what the battle
    # narrative's NEMESIS.X2 sentence ("The poor horses of the 70th Chariots were frightened by the fearsome Beasts they
    # beheld") is written from.
    nemesis_inflictor_type: ArmyType | None = None
    # Phase 471, AKGEN_reverse_engineering_report (2).md SS17.7 (Duellist
    # / "Captain of the Musketeers"): ``None`` means this unit's own side
    # isn't eligible this battle (its Supreme Commander doesn't currently
    # hold Office.DUELLIST). A non-``None`` float -- set for every unit
    # on an eligible side, via ``turn/battle_orchestrator.py
    # _build_battle_units()``'s own ``duellist_side`` parameter -- is the
    # exact strength delta *this specific unit* would gain if it turns
    # out to be the one randomly chosen front-line unit ("one temporary
    # quality level higher", computed by re-running ``turn/strength.py
    # compute_effective_strength()`` with ``is_fanatical`` forced True and
    # diffing against the unit's own already-computed strength -- exact,
    # not an approximation, and naturally 0.0 whenever the unit was
    # already fanatical for some other reason, matching SS17.7's own "non
    # si accumulano più incrementi di qualità sulla stessa concessione").
    # ``turn/battle_resolution.py resolve_battle()`` is the real consumer:
    # only *after* ``assign_battle_lines`` does a genuine front line
    # (column depth 0) exist to draw from -- see that function's own
    # Phase 471 addendum.
    duellist_bonus_if_selected: float | None = None
    # Phase 661: the 7 alignment-King titles' own shared "supreme
    # commander -> one random front-line unit becomes fanatic" bonus
    # (Divine/Good/Druid/Neutral/Pagan/Evil/Undead King -- Thunderbird/
    # Knights Hospitaller/Druids/berserking freedom fighters/Pagan
    # Clerics/Black Knights/Circle of Wraiths, `models/office.py
    # OFFICE_TITLE_DESCRIPTION`). Same exact shape as `duellist_bonus_
    # if_selected` above -- a separate field (not reused), since the two
    # bonuses are computed and applied independently even though they
    # never actually co-occur on the same side in practice: **Phase 896
    # (real bug fix)** -- `OFFICE_TITLE_DESCRIPTION[Office.DUELLIST]`'s
    # own real text ("if < holds another Title giving a similar
    # fanatical assist, the Musketeers will instead retire to a tavern
    # instead") confirms the two do NOT stack. `turn/battle_orchestrator.
    # py fight_battle()` enforces this by forcing `duellist_side` to
    # `False` whenever this side's own commander also holds an
    # alignment-King title, before `_build_battle_units()` is ever
    # called -- so a unit's `duellist_bonus_if_selected` and
    # `alignment_king_bonus_if_selected` are never both non-`None` at
    # once for the same side.
    # ``None`` for a unit whose own side isn't eligible this battle, or
    # (Undead King's own real "non-skeletal unit" restriction) for a
    # skeletal unit even on an eligible Undead King side.
    alignment_king_bonus_if_selected: float | None = None
    # Phase 696: `AdvancedAbility.DRUIDIC_HORSE_CONTROL`'s own real text
    # -- "cavalry units directly led by the Druid no longer have the
    # 'Beasts' nemesis listed in the Army Type Table." Set only for a
    # Light/Heavy Cavalry unit whose commanding leader holds the
    # Advanced Ability (`turn/battle_orchestrator.py _build_battle_
    # units()`); always ``False`` for every other unit, matching
    # `druidic_rear_targeting_blocked`'s own "irrelevant to them"
    # convention. Consulted by `apply_nemesis_penalties()` below to
    # exempt specifically the `models/army_type.py BEASTS` nemesis --
    # Chariots stays a real nemesis for cavalry regardless.
    has_druidic_horse_control: bool = False
    # Phase 1035: snapshot of the owning ``ArmyState``'s own quality/
    # Skeletal/ownership/command facts, captured here at build time (the
    # same "compute now, don't re-derive from `state.armies` later"
    # reasoning already documented above for `is_humanoid_race`/
    # `attacker_home_province_leader_ids`) -- a destroyed army is
    # ``state.remove_army()``-ed before ``report/turn_report.py``'s own
    # `render_battle_line_diagram()` ever runs (battle resolution and
    # report composition are two separate passes over `state`), so these
    # facts would otherwise be unrecoverable for a unit the battle itself
    # destroyed. Defaults match a bare/manually-constructed ``BattleUnit``
    # (every pre-Phase-1035 caller), not a real unit's own data.
    quality: Quality = Quality.AVERAGE
    is_skeletal: bool = False
    # The alignment of the Kingdom the unit fights for when it became fanatical by that alignment's own roll (the
    # report tells it: "who sang out their fiery battle hymns, inspired ... by their exalted King"), and whether it is
    # the front-line unit an alignment King's title made fanatic ("who were blessed by a band of priests sent by the
    # League of Pagan Clerics"). Report-only: the strength already carries both bonuses.
    fanatic_alignment: Alignment | None = None
    # Strength that only the random fanaticism roll added (0 when not fanatical); the initial line-up sorts without it.
    fanatic_strength_bonus: float = 0.0
    # The unit fights as fanatical (alignment roll, title-race roll or an always-fanatical Skeletal army). Two
    # fanaticisms never add up, so the Duellist / alignment-King "one front-line unit becomes fanatic" grants skip it.
    is_fanatical: bool = False
    alignment_king_selected: bool = False
    # Report-only: the unit fought in a desert with no Camel Corps and no water-finder ("suffered from thirst"), and its
    # commander had cast Phantasmal Armies ("Magical phantasmal armies fought with his soldiers").
    desert_thirst: bool = False
    # Report-only (SAY.PAS `_BEleph`, ELEPHANT.X): the roll an Elephants army made this battle (2..6), or a Dinosaurs
    # army's (its strength - 4, 1..6) -- the narrative line is picked by it.
    elephant_roll: int | None = None
    phantasmal_armies: bool = False
    # Report-only: what the enemy's Discoveries/Talents took away from the unit's magic ("the Illusory Armies fighting for
    # ... had only 33% of their normal effect because they were detected by their enemy's Observation Balloons", "... were
    # reduced by 50% because of their enemy's magical power to detect illusions" -- once for each halving --, "the Skeletal
    # Armies ... were reduced in quality one level because of their enemy's Osteopathic Germ Warfare").
    phantasmal_balloons_detected: bool = False
    phantasmal_halvings: int = 0
    osteopathic_reduced: bool = False
    oratory_jammed: bool = False  # an enemy's Propaganda Megaphones jammed the Oratory cast on its commander
    # Report-only: the army fought under an Oratory speech of its commander ("Using my magical powers of Oratory, I
    # started with an inspiring harangue to my army"), and the race-matching leadership item it fought under (the
    # commander "waved his Sword Excalibur and his Humans were virtually hypnotized!"): (treasure, race).
    oratory_boosted: bool = False
    rallied_by_item: "tuple[Treasure, Race] | None" = None
    kingdom_id: int | None = None
    commanded_by: int | None = None


Column = list[BattleUnit]


def line_length_for_battle(
    attacker_count: int, defender_count: int, *, terrain_line_length_cap: int | None = None
) -> int:
    """Number of battle-line columns (rulebook: capped by the smaller force)."""

    if attacker_count < 0 or defender_count < 0:
        raise ValueError("unit counts must be >= 0")
    length = min(attacker_count, defender_count)
    if terrain_line_length_cap is not None:
        length = min(length, terrain_line_length_cap)
    return length


def roll_terrain_line_length_cap(terrain: Terrain, rng: random.Random) -> int | None:
    """Roll a terrain-based battle-line-length cap (rulebook [1.6] Terrain Table).

    Returns None for terrains with no entry in ``TERRAIN_LINE_LENGTH_RANGE``
    (currently only ``NO_TERRAIN``).
    """

    bounds = TERRAIN_LINE_LENGTH_RANGE.get(terrain)
    if bounds is None:
        return None
    low, high = bounds
    return rng.randint(low, high)


def assign_battle_lines(units: list[BattleUnit], line_length: int) -> list[Column]:
    """Deal ``units`` (strongest first) into ``line_length`` columns.

    Fills every column's front line before starting a second line, per the
    rulebook's "place their best armies in front" rule. Caller is
    responsible for sorting ``units`` strongest-first; this function only
    deals them out.
    """

    if line_length <= 0:
        raise ValueError(f"line_length must be > 0, got {line_length}")

    columns: list[Column] = [[] for _ in range(line_length)]
    for index, unit in enumerate(units):
        columns[index % line_length].append(unit)
    return columns


def _nemesis_aware_strength_key(opposing_column: Column):
    """A ``strength_key`` (e.g. for ``maybe_switch_front_line``) that nemesis-adjusts
    against the opposing column's *current* front-line ``ArmyType`` -- an
    ephemeral comparison only, never persisted to the unit itself (the
    persistent penalty is applied by ``apply_nemesis_penalties`` below).

    **Front-line-only, deliberately not widened for Phase 65's
    overflight-reaches-rear-units eligibility** -- this pre-switch
    heuristic only ever compares against a hypothetical front-line
    matchup (the unit being considered *for* the front line), where an
    opposing rearward overflight unit was never eligible to begin with
    (``apply_nemesis_penalties``'s own rule only widens eligibility for
    a unit *behind* its own front line). Not a scope gap, just a
    reminder this helper and the persistent-penalty function below stay
    intentionally different in shape.
    """

    if not opposing_column:
        return lambda unit: unit.effective_strength
    opponent_type = opposing_column[0].army_type
    return lambda unit: apply_nemesis_penalty(unit.effective_strength, unit.army_type, opponent_type)


def apply_nemesis_penalties(
    attacker_columns: list[Column],
    defender_columns: list[Column],
    rng: random.Random | None = None,
    *,
    attacker_outflank_eligible: bool = False,
    defender_outflank_eligible: bool = False,
) -> None:
    """Apply the rulebook [6.3] nemesis penalty (2/3 strength) across paired columns.

    Mutates both column lists in place, replacing any nemesis-penalized
    unit with a copy at its reduced strength (same pattern as
    ``turn/battle_resolution.py``'s front-line luck: never mutate a
    ``BattleUnit`` in place, since it's the same object the caller's own
    ``attacker_units``/``defender_units`` lists still reference).

    **Pairing interpretation** (documented, not verbatim rulebook text
    for the multi-deep-stack case, but now grounded directly in
    ``RULES.AK``'s own nemesis-eligibility sentence, quoted in full):
    "A unit's strength is 2/3 normal when fighting against its nemesis...
    A unit is a nemesis to its opponent if it's on the front line or
    it's an air unit flying against a unit behind the front line. If
    more than one of your units are eligible to be a nemesis due to
    overflight or outflanking, one of them is chosen at random."

    For each of ``own_column``'s units, the set of *eligible* opposing
    nemesis-inflictors is:

    1. ``opposing_column``'s own front-line (depth 0) unit -- always
       eligible, against every one of ``own_column``'s units regardless
       of depth ("if it's on the front line"). This is the sole
       eligible unit -- no ambiguity, no ``rng`` consumed -- whenever
       ``opposing_column`` has no *effectively* overflight units (Phase
       43's Druidic held-back carve-out, see ``_is_effective_overflight``)
       and isn't outflank-eligible (rule 3 below), which is every
       fixture in this project's test suite prior to Phase 65.
    2. Every *effectively* overflight unit anywhere in ``opposing_column``
       (any depth, since overflight "flies" regardless of position) is
       **also** eligible, but *only* against ``own_column``'s units at
       depth >= 1 ("flying against a unit **behind** the front line") --
       never against ``own_column``'s own front-line unit, which is
       already exhaustively covered by rule 1.
    3. **``opposing_column``'s own outflank-boosted second-line unit
       (index 1), when that side is outflank-eligible** (Phase 905,
       user-confirmed 2026-09-25, superseding Phase 904's own
       disassembly-based "not modeled" conclusion below) -- eligible
       against ``own_column``'s units **at any depth, front line
       included**. This is the one place outflanking eligibility differs
       from overflight: an outflanking unit is physically going around
       the enemy line, not attacking from above/below a specific rear
       unit, so it can reach the opposing front line directly. Confirmed
       by two worked examples from actual play: (a) a front-line Legion
       fighting a front-line Phalanx already penalizes the Phalanx
       (rule 1); a *second*, unrelated outflanking Legion elsewhere in
       the same battle does **not** double that penalty -- automatic
       here, since each of ``own_column``'s units is checked against
       *one* chosen inflictor, never against every eligible one; (b) a
       front-line Phalanx facing a front-line Bowmen whose own second
       line is an outflanking Legion (terrain permits) **does** take the
       nemesis penalty from that Legion, even though the opposing front
       line (Bowmen) isn't itself Phalanx's nemesis -- only explained by
       rule 3 above, since rule 1/2 alone would find no eligible
       inflictor there at all (Bowmen isn't Legion, and the Legion isn't
       overflight). ``attacker_outflank_eligible``/``defender_outflank_
       eligible`` are each side's own Phase 64 numeric-superiority
       eligibility (``resolve_battle`` computes and passes them in,
       *before* calling this function, precisely so rule 3 has them
       available) -- the same condition that already drives
       ``column_strength``'s ``outflank_second_line`` 100%-strength
       boost for that identical unit; this only widens *nemesis*
       eligibility, using the exact same eligibility test, not a new one.

    When the resulting eligible set has more than one member, one is
    chosen via ``rng.choice`` -- "chosen at random" -- before the
    nemesis-type check runs against just that one; this is also what
    keeps rule 3 from ever *stacking* with rule 1/2 on the same unit:
    exactly one inflictor is checked, exactly one penalty (or none)
    results, regardless of how many candidates were eligible. ``rng``
    defaults to a fresh ``random.Random()``, but is only ever actually
    called in a genuinely ambiguous case, keeping every caller that
    passes no outflank eligibility (and faces no stacked overflight
    unit) at its pre-Phase-65 ``rng`` consumption.

    **History -- Phase 904's disassembly-based "not modeled" conclusion,
    superseded by Phase 905's direct user confirmation.** A byte-level
    disassembly the user supplied (``NEMESIS.md``, 2026-09-25, ``AK.OVR``
    raw ``0x8CD2-0xA85A`` plus the ``Nemo()`` predicate at ``AK.EXE`` raw
    ``0x252D5-0x253A1``) found that routine's own two outflanking
    branches (raw ``0x9923-0x9A13``) only set the per-position strength
    divisor to ``1`` (matching ``column_strength``'s own boost) and never
    write an opponent type or extend a candidate set -- a real, honestly
    negative finding for those two specific compiled binaries, not an
    invented one. Phase 904 briefly closed this gap on that basis. The
    user then directly corrected this from personal play experience with
    the two worked examples quoted in rule 3 above, which pin down a
    real, different mechanic than the disassembled routine implements.
    Both facts are kept on record rather than one silently overwriting
    the other: the disassembly's own hedge ("version difference,
    outdated description, or another not-yet-identified path" --
    ``NEMESIS.md`` section 7) already allowed for exactly this outcome,
    and this project treats a direct, worked-example confirmation from
    actual play (the same standard already used for ``worldgen/
    initial_armies.py necromantic_home_first_army_is_skeletal``, Phase
    903) as authoritative over a hedged disassembly of one specific,
    possibly-different build.

    In ``resolve_battle``, this runs *after* ``apply_tactical_switches``
    (Phase 34), so "front-line" here already reflects any switch that
    just happened -- this function only needs to know the final lineup,
    not whether a switch caused it.

    Requires ``attacker_columns``/``defender_columns`` to be paired
    index-for-index (as ``resolve_battle`` produces); callers with a
    different pairing scheme need a different function.

    **Phase 696 -- `AdvancedAbility.DRUIDIC_HORSE_CONTROL`**: "cavalry
    units directly led by the Druid no longer have the 'Beasts' nemesis
    listed in the Army Type Table." A unit flagged ``BattleUnit.has_
    druidic_horse_control`` (set only for Light/Heavy Cavalry whose
    commanding leader holds the ability, `turn/battle_orchestrator.py
    _build_battle_units()`) skips the nemesis check entirely when the
    chosen inflictor's own type is in `models/army_type.py BEASTS` --
    Chariots stays a real nemesis for cavalry regardless, since the
    sourced text names "Beasts" specifically, not every nemesis.
    """

    rng = rng if rng is not None else random.Random()
    for attacker_column, defender_column in zip(attacker_columns, defender_columns):
        _apply_nemesis_to_column(
            attacker_column, defender_column, rng, opposing_outflank_eligible=defender_outflank_eligible
        )
        _apply_nemesis_to_column(
            defender_column, attacker_column, rng, opposing_outflank_eligible=attacker_outflank_eligible
        )


def _eligible_nemesis_inflictors(
    opposing_column: Column, own_depth: int, opposing_outflank_eligible: bool = False
) -> list[BattleUnit]:
    """The opposing units eligible to inflict a nemesis check on one of ``own_column``'s
    units at ``own_depth`` -- see ``apply_nemesis_penalties``'s own docstring.
    """

    if not opposing_column:
        return []

    eligible_indices = {0}
    if own_depth >= 1:
        eligible_indices.update(
            index for index, unit in enumerate(opposing_column) if index > 0 and _is_effective_overflight(unit)
        )
    if opposing_outflank_eligible and len(opposing_column) >= 2:
        eligible_indices.add(1)  # rule 3: any own_depth, front line included
    return [opposing_column[index] for index in sorted(eligible_indices)]


def _apply_nemesis_to_column(
    own_column: Column, opposing_column: Column, rng: random.Random, *, opposing_outflank_eligible: bool = False
) -> None:
    for index, unit in enumerate(own_column):
        candidates = _eligible_nemesis_inflictors(opposing_column, index, opposing_outflank_eligible)
        if not candidates:
            continue
        inflictor = candidates[0] if len(candidates) == 1 else rng.choice(candidates)
        # Phase 696: AdvancedAbility.DRUIDIC_HORSE_CONTROL -- exempted
        # specifically from the Beasts nemesis (Chariots stays real).
        if unit.has_druidic_horse_control and inflictor.army_type in BEASTS:
            continue
        adjusted_strength = apply_nemesis_penalty(unit.effective_strength, unit.army_type, inflictor.army_type)
        if adjusted_strength != unit.effective_strength:
            # Bug fix (this phase): a bare `BattleUnit(army_type, strength,
            # source_id=..., druidic_rear_targeting_blocked=...)` here used
            # to silently drop every field added to BattleUnit since Phase
            # 43 (led_by_insufficient_druid/Phase 298, is_humanoid_race/
            # Phase 392, duellist_bonus_if_selected/Phase 471, alignment_
            # king_bonus_if_selected/Phase 661, has_druidic_horse_control/
            # Phase 696) back to their own defaults -- the exact same
            # "reconstruction drops newer fields" bug this project already
            # found and fixed twice in `turn/duel.py apply_duel_
            # demoralization()` (Phase 471/661) and in the Mirror-Image/
            # Illusory-Hero illusion clones (Phase 783, fixed there via
            # `dataclasses.replace()`). A real, live consequence: a
            # humanoid front-line unit that also happens to be nemesis-
            # penalized would wrongly read `is_humanoid_race=False`
            # downstream (`turn/battle_orchestrator.py
            # _apply_werebeast_bites()` reads it straight off `BattleResult.
            # columns`' own post-nemesis units), and a Duellist/alignment-
            # King-eligible side's own nemesis-penalized front-line unit
            # would wrongly lose its `duellist_bonus_if_selected`/
            # `alignment_king_bonus_if_selected` eligibility (`turn/
            # battle_resolution.py _apply_duellist_bonus()`/`_apply_
            # alignment_king_bonus()` both run after `apply_nemesis_
            # penalties()` and read `column[0]` directly). Fixed with
            # `dataclasses.replace()`, which carries every field --
            # current and future -- forward automatically instead of
            # re-listing them by hand.
            own_column[index] = replace(
                unit, effective_strength=adjusted_strength, nemesis_inflictor_type=inflictor.army_type
            )


def column_strength(column: Column, *, outflank_second_line: bool = False) -> float:
    """Total effective strength contributed by one column.

    Ordinary (non-overflight) units halve per line depth (front=100%,
    second=50%, third=25%, ...), per ``line_contribution``. Overflight
    units (air/sea, see ``models.army_type.OVERFLIGHT_TYPES``) instead
    contribute 100% regardless of depth, halving only when stacked with
    another overflight unit of the *same* group (air or sea) in this
    column -- "Non-humanoid air units, non-humanoid sea units and humanoid
    units are considered three separate groups when halving strength."

    ``outflank_second_line=True`` boosts the ordinary unit at depth index
    1 (the second line) to 100% strength instead of 50% -- the numeric
    effect shared by **two distinct rulebook triggers**:

    1. "Flanking second-line units of a force which is superior in
       numbers may outflank the enemy force. If they do that, they count
       as 100% strength instead of 50%." Eligibility (numeric superiority
       and a shorter-than-terrain-allows line) depends on
       ``terrain_line_length_cap``, which this module can't derive --
       callers decide it. **Wired into ``turn/battle_resolution.py
       resolve_battle`` as of Phase 64** -- see that module's own
       docstring for the exact eligibility computation.
    2. **Non-humanoid rear-targeting** (Phase 39, rulebook [7.2]): "If
       there is an enemy unit behind the front lines for the non-human
       unit to attack instead of a unit on the front line, it will
       attack the rear unit instead (the non-human unit and the
       rearward unit will both be at 100% strength in this case.)" --
       i.e. an *opposing* overflight unit (see ``column_has_overflight_
       unit``) triggers this same 100%-instead-of-50% boost on this
       column's own ordinary second-line unit. Wired into
       ``resolve_battle`` since Phase 39. **The rulebook's own carve-out**
       ("if the non-human unit has low strength because its leader has
       insufficient Druidic ability, it will be held back and will throw
       its low strength into the attack on the front-line unit" -- i.e.
       no rear-targeting, no boost, in that case) **is modeled as of
       Phase 43** via ``BattleUnit.druidic_rear_targeting_blocked``
       (set by ``battle_orchestrator.py _build_battle_units`` from
       ``turn/strength.py compute_druidic_shortfall`` > 0 for an
       overflight-type unit): a blocked unit is treated as an *ordinary*
       unit here (falls through to the ``elif``/``else`` branches below,
       normal depth-based halving) instead of getting the unconditional
       overflight 100%, and ``column_has_overflight_unit`` no longer
       counts it either -- "held back... throws its low strength into
       the attack on the front-line unit" reads as this unit behaving
       exactly like a non-overflight one, on both sides of the
       interaction.

    Only affects ordinary units at depth index 1 -- an overflight unit
    already gets 100% unconditionally (the ``is_overflight_unit`` branch
    below runs first), so it's never double-boosted by this.
    """

    overflight_group_counts: dict[str, int] = {}
    total = 0.0
    for depth, unit in enumerate(column):
        if _is_effective_overflight(unit):
            group = overflight_group(unit.army_type)
            stack_index = overflight_group_counts.get(group, 0)
            total += unit.effective_strength * line_contribution(stack_index)
            overflight_group_counts[group] = stack_index + 1
        elif outflank_second_line and depth == 1:
            total += unit.effective_strength
        else:
            total += unit.effective_strength * line_contribution(depth)
    return total


def _is_effective_overflight(unit: BattleUnit) -> bool:
    """An overflight-type unit that isn't held back by ``druidic_rear_targeting_blocked``
    (Phase 43) -- see ``column_strength``'s docstring.
    """

    return is_overflight_unit(unit.army_type) and not unit.druidic_rear_targeting_blocked


def column_has_overflight_unit(column: Column) -> bool:
    """True if any unit in ``column`` (any depth) is an *effectively* overflight type
    (air or sea, and not held back by insufficient Druidic ability -- Phase 43).

    Used to drive ``column_strength``'s ``outflank_second_line`` for the
    rear-targeting rule -- checked across the *whole* column, not just
    the front, since overflight units "attack from above or below"
    regardless of their own depth (the same reason they contribute 100%
    strength unconditionally themselves).
    """

    return any(_is_effective_overflight(unit) for unit in column)


def switch_chance(tactical_ability: int, line_length: int) -> float:
    """Probability of a Tactical-ability-based front/rear switch in a column.

    Rulebook: "The chance of being able to make a switch in any column is
    (Tactical-Ability / Line-Length)." Clamped to 1.0 since it's used as a
    probability and the rulebook doesn't address ability values large
    enough to exceed line length.
    """

    if line_length <= 0:
        raise ValueError(f"line_length must be > 0, got {line_length}")
    if tactical_ability < 0:
        raise ValueError(f"tactical_ability must be >= 0, got {tactical_ability}")
    return min(1.0, tactical_ability / line_length)


def maybe_switch_front_line(
    column: Column,
    line_length: int,
    tactical_ability: int,
    rng: random.Random,
    *,
    strength_key=lambda unit: unit.effective_strength,
) -> bool:
    """Maybe swap a column's front unit with its strongest eligible rearward unit.

    "The switch will only be made if the army strength of the current
    front-line unit is less than the strength of a rearward unit, after
    adjustments are made for all nemesis effects." Pass ``strength_key``
    to compare nemesis-adjusted strength instead of raw
    ``effective_strength`` when the opposing army type is known (nemesis
    is opponent-dependent, so this module can't compute it itself).

    Mutates ``column`` in place and returns True if a switch happened.
    """

    if len(column) < 2:
        return False
    front_strength = strength_key(column[0])
    best_index = max(range(1, len(column)), key=lambda i: strength_key(column[i]))
    if strength_key(column[best_index]) <= front_strength:
        return False
    if rng.random() >= switch_chance(tactical_ability, line_length):
        return False
    column[0], column[best_index] = column[best_index], column[0]
    return True


def apply_tactical_switches(
    attacker_columns: list[Column],
    defender_columns: list[Column],
    line_length: int,
    attacker_tactical_ability: int,
    defender_tactical_ability: int,
    rng: random.Random,
) -> tuple[list[bool], list[bool]]:
    """Rulebook [7.2]: run the Tactical-ability switch check for every column,
    attacker first, then defender ("the defender always gets the last
    chance to switch").

    Processed column by column rather than side by side, so the
    defender's per-column decision reads whatever ``attacker_columns[i]``
    looks like *after* that same column's attacker switch just ran --
    "last chance" read as temporal ordering within each column's own
    contest, not a separate global pass. Each side's switch decision uses
    ``_nemesis_aware_strength_key`` against the *other* side's current
    front-line ``ArmyType`` at that column, matching "adjustments are made
    for all nemesis effects" -- but this only decides *whether front and
    rear swap*; it doesn't persist a strength change itself. Callers must
    still run ``apply_nemesis_penalties`` afterward, against the final
    (possibly just-swapped) lineup, to get the persistent strength
    adjustment the rest of battle resolution reads.

    Mutates both column lists in place (via ``maybe_switch_front_line``).
    Returns ``(attacker_switched, defender_switched)``, one bool per
    column, for callers that want to record it (e.g.
    ``BattleColumnResult``).
    """

    attacker_switched: list[bool] = []
    defender_switched: list[bool] = []
    for attacker_column, defender_column in zip(attacker_columns, defender_columns):
        attacker_switched.append(
            maybe_switch_front_line(
                attacker_column,
                line_length,
                attacker_tactical_ability,
                rng,
                strength_key=_nemesis_aware_strength_key(defender_column),
            )
        )
        defender_switched.append(
            maybe_switch_front_line(
                defender_column,
                line_length,
                defender_tactical_ability,
                rng,
                strength_key=_nemesis_aware_strength_key(attacker_column),
            )
        )
    return attacker_switched, defender_switched


def estimate_win_probability(attacker_strength: float, defender_strength: float) -> float:
    """``win_probability`` with the zero-defender-strength edge case handled."""

    if defender_strength <= 0:
        return 1.0 if attacker_strength > 0 else 0.5
    return win_probability(attacker_strength / defender_strength)
