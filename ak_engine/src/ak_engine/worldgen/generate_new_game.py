"""Master world-generation orchestrator (Phase 365): ``AKGEN.EXE``'s own
confirmed top-level pipeline order (``world_generation.
province_population_order``), tying every phase-352-364 formula
together into a real, populated ``GameState``.

Tenth and final phase of the pipeline-integration sub-plan (Phase
362-365), which itself closed the spatial gaps the original 352-361
world-generation sub-plan had deliberately left open.

**Confirmed exactly** -- the pipeline's own stage order, quoted
verbatim from ``world_generation.province_population_order``:

    "initialize every province as Sea, Norace, owner 255, tax 0 and
    two noarmy recruit slots", "generate/import terrain", "assign base
    native race, automatic tax and recruit slots per province",
    "overwrite accepted provinces with the seven special-race
    populations and recompute their tax", "place Kings, independent
    lords, companions and remaining mercenary heroes", "create
    province armies and one extra mercenary band per King", "create
    features and their feature-bound treasure/magic-item records"

``generate_new_game()`` realizes every one of those seven stages that
this project has a real, sourced formula for:

1. ``worldgen.place_map.generate_map()`` (Phase 354) -- terrain.
2. ``worldgen.province_races.draw_base_race()`` (Phase 355) -- base
   native race, for every province.
3. Tax: ``worldgen.province_tax.ordinary_land_tax()``/``true_sea_tax()``
   (Phase 356), dispatched by terrain (Sea vs. the five ordinary land
   terrains -- ``place_map`` never produces ``Terrain.NO_TERRAIN``, so
   ``NOTERR_TAX`` never actually applies to a generated map).
4. ``worldgen.special_race_placement.place_all_special_races()``
   (Phase 362) overwrites accepted provinces' race, then
   ``recompute_tax()`` overwrites their tax -- run as two full passes
   (placement, then a second pass recomputing tax for every accepted
   coordinate) rather than interleaved with placement's own attempts,
   since ``special_race_placement.py`` already made ``recompute_tax()``
   a standalone caller-invoked step, not part of ``place_special_race()``
   itself. **Phase 755**: ``recompute_tax()`` now also threads the
   placed race through, so a Whales/Mermish province recomputed here
   correctly picks up the real ``sea_race_tax_bonus()`` (+1/+2).
5. King Home placement: for each caller-supplied ``KingSetup``,
   ``worldgen.leader_placement.king_home_effects()`` (Phase 357)
   overwrites the Home province's owner/tax/race and the King leader's
   own ``location``/``birth_x`` (the ``leader_born_coord`` this formula
   returns -- ``LeaderState`` has no full born-*coordinate* field, only
   the birth *x* Phase 139 already modeled for Temper_Est, so only that
   component is set). **Phase 425 addendum**: also sets that King's own
   ``KingdomState.treasury`` to ``STARTING_TREASURY`` -- a real, sourced
   fact this pipeline never set at all before this phase (every
   ``KingdomState`` a caller builds defaults to ``treasury=0``), caught
   by an actual multi-turn playtest showing 0 gold at "turn 0" when the
   user's own real reference reports all show 10. Confirmed across four
   independent real Turn-0 "BIRTHRIGHT REPORT"/FINANCES sections
   (`SE0__T0.K0.txt` "Mathlon the Newby", `SE3__T0.K1`/`K2`/`K3`), every
   one showing "Gold in treasury: 10" verbatim -- distinct from
   `HOME_OVERRIDE_TAX=10` (Phase 356/357), which is those same reports'
   own separate "Expected Revenues: 10" line (the Home province's tax
   yield, not starting cash). **Phase 427 addendum**: ``KingSetup.
   home_coord`` is now optional -- ``None`` triggers automatic selection
   via ``worldgen.king_home_placement.choose_king_home()``, a project-
   original (user-confirmed, not Pascal-sourced) fill for the real,
   confirmed-but-undocumented "distance/giocabilità" constraints the
   AKGEN material only ever names, never specifies (re-verified
   directly: no distance formula or scan order exists anywhere in that
   material). See that module's own docstring for the exact rules
   (minimum 3-hex separation, terrain never Sea/Desert, Naval-talent-
   gated sea-adjacency) and which three points came from the user's own
   direct clarification rather than being invented. An explicit
   ``home_coord`` still bypasses all of it, unchanged. **Phase 428
   addendum**: every King Home's own ``ProvinceState.explored_percent``
   (the shared scalar) and ``explored_percent_by_kingdom[owner_kingdom_id]``
   (the King's own per-kingdom entry) are now set to ``100`` -- confirmed
   verbatim ("Expl% 100%") across the same four independent real Turn-0
   PROVINCES sections cited above for Phase 425, spotted directly by the
   user re-reading the playtest report against those same real files.
   `worldgen.feature_placement.place_all_features()`'s own
   `first_2k_home_index()` (Phase 364) already correctly guaranteed
   exactly 2 features per King Home (also confirmed against the same
   four reports, each showing exactly 2 ADVENTURE entries for the Home
   province) -- the features were always there, just not yet fully
   visible in the ADVENTURE section (see the Phase 429 addendum right
   below for the second, separate field that closes that). **Phase 429
   addendum**: each King Home's own 2 pre-placed features now also get
   `Feature.discovered_by_kingdom[owner_kingdom_id] = 1` at creation
   time. `report/turn_report.py describe_adventure_report()` turned out
   to gate on a *different* field than the Phase 428 fix above assumed
   -- `Feature.discovery_level(kingdom_id) > 0`, not
   `explored_percent_by_kingdom` (that field only feeds the "(X%
   explored)" display text once a province already qualifies) -- caught
   by actually re-running the playtest after Phase 428 and finding the
   ADVENTURE section still empty. Level `1` ("detected, riches unknown")
   is confirmed exactly right: the same four real Turn-0 reports show a
   literal `"?"` next to each Home feature's own guardian, matching
   `describe_adventure_report()`'s own `discovery_level(kingdom_id) ==
   1` rendering rule precisely.
6. Initial armies: King Home provinces via
   ``worldgen.initial_armies.home_first_slot()`` + the confirmed
   ``KING_HOME_BUDGET=7`` (Phase 358); special-race provinces via
   ``special_race_recruit_slot()`` plus whichever of ``whale_budget()``/
   ``flying_or_special_budget()``/``ordinary_humanoid_budget()`` covers
   that race -- Trollish uses the last of these too, since Phase 902
   (``TROLL.md``) confirmed it falls through to the same default budget
   branch as an ordinary humanoid province (see that phase's own
   addendum below). All three feed the same confirmed
   ``build_initial_armies()`` creation loop.
7. Features: ``worldgen.feature_placement.place_all_features()``
   (Phase 364) for coordinates/monsters/types; the magic-item cursor
   (``worldgen.magic_item_placement.py``, Phase 360) in real
   feature-index order; internal magical location/power
   (``worldgen.internal_magical_locations.py``, Phase 361) against each
   feature's own real ``feature_index``/``feature_x``
   (``coord.x``)/``feature_type``; guardian Alignment via this
   project's own pre-existing ``models.monster.roll_monster_alignment()``
   (Phase 176), the same "confirmed, tested, previously unwired"
   mechanism ``turn/world_generation.py`` (Phase 246) already reuses
   for its own, unrelated feature-generation path.
   **Phase 430 addendum**: two more real gaps closed, both spotted by
   the user directly comparing a playtest run against real Turn-0
   reports again. First, a King Home's own first-2K features could
   share the same guardian monster (``place_feature()``'s own draw had
   no occupancy tracking at all) -- the real reports never show this,
   so ``place_all_features()`` now excludes a King Home's already-used
   monsters from that Home's remaining draws (see ``worldgen/
   feature_placement.py``'s own Phase 430 note; project-original, the
   AKGEN material's own confirmed "duplicate non-Home coordinates are
   allowed" note never says anything about *monster* duplication, and
   only ever describes later-placement features anyway). Second, a
   gold-slot feature (``feature_gets_item_slot()`` false) previously
   got `treasure=None` outright -- `magic_item_placement.py`'s own
   confirmed "the other half get gold" was never actually implemented,
   only documented. It now draws a real `GOLD_HOARD` tier via
   `_draw_gold_hoard_tier()` (originally a flat uniform draw across the
   3 tiers; Phase 985 recalibrated the weights against real data -- see
   that function's own docstring).
8. **Independent lords + King companions (Phase 426)** -- "place Kings,
   independent lords, companions and remaining mercenary heroes"'s own
   remaining two roles, closing the gap Phase 365 originally left open
   (it had blocked on "no roster leader" and "no name generator"; both
   were closed in between by ``models.hero_roster.py`` (Phase 366, real
   ``LNAMES.PAS`` names) and ``worldgen.hero_talent_generation.py``
   (Phase 385, the real "Init Tr" alignment/skill/aptitude formula) but
   never wired back into this pipeline until now). For every id in
   ``range(leader_count)`` except the King ids and the reserved last
   slot, rolls a real ``Alignment``/``SkillTable`` via ``roll_alignment()``
   + ``roll_skill_and_aptitude_table()`` (matching the source's own
   "Init Tr runs before Place L" order: the *entire* pool's talents are
   rolled before any placement happens) and looks up its real
   ``STANDARD_HERO_ROSTER`` name. Independent lords then take the free
   humanoid provinces (``leader_placement.owner_leader_count()`` minus
   ``king_count``, via ``independent_lord_effects()`` -- ``kingdom_id=
   None``, the same "independent Hero" convention Phase 104 already
   established, since ``ProvinceState`` has no leader-level ownership
   field of its own to set separately from ``owner_kingdom_id``'s
   kingdom-level one). Each King then gets exactly
   ``COMPANIONS_PER_KING=2`` companions at their own Home
   (``kingdom_id`` = that King's own kingdom, first companion the
   King's own race, second via the already-confirmed
   ``draw_second_companion_race()``).

9. **The King's own initial ``SkillTable`` (Phase 430)** -- unlike a
   Hero's, a King's own talent allocation is a genuine player choice at
   signup (rulebook [2.1], supplied verbatim by the user), not a
   Pascal-RNG draw, so it can't be rolled the way ``hero_talent_
   generation.py`` rolls a Hero's. ``worldgen.king_talent.
   build_king_skill_table()`` is a new, deliberately standalone pure
   function (no ``PascalRandom`` parameter -- the whole formula is
   deterministic) implementing that rule text exactly: the caller's own
   `talent_allocation` (<=4 points total, <=2 per Ability) plus every
   King's automatic +1 Melee/Archery/Sage, the Divine/Undead White<->
   Necromancy overrides, and aptitude = min(5, skill+2) with the same
   two overrides forced to 0. **Not called by ``generate_new_game()``
   itself** -- the same "caller sets ``KingSetup``'s own pre-existing
   ``LeaderState.skills`` before calling in" architecture already
   established for ``home_coord``/``race`` (this function's own
   docstring confirms `game_state.leaders[leader_id]` "must already
   exist" with real data). A caller (a real signup flow, or this
   project's own playtest script) calls ``build_king_skill_table()``
   directly and assigns the result before ever calling
   ``generate_new_game()``. **Independently corroborated, not a fresh
   guess**: ``models/kingdom.py SkillTable``'s own Phase-21 docstring
   already stated this exact formula (aptitude = skill+2 max 5, same
   Divine/Undead overrides) and had already verified it against a real
   ``AK3__T1.K1`` skill line -- this phase is the first time that
   already-confirmed formula became callable code.

**Two selection-order details are project-original, not recovered**
(both already flagged as unsourced narratives by Phase 357, not newly
discovered gaps): which of the free humanoid provinces each lord lands
on, and which unused roster id fills which role. This project resolves
both deterministically -- provinces in this function's own existing
``grid`` iteration order (the same order the province-building loop
below already uses), roster ids in ascending numeric order -- rather
than leaving lords/companions unplaced. Treat the *identity* of which
specific Hero ends up where as a project-original convention, not a
recovered fact; the *counts*, *race rules*, and *talent formula* are
all real and sourced as described above.

10. **Remaining mercenary heroes (Phase 979)** -- "place Kings,
    independent lords, companions and remaining mercenary heroes"'s own
    fourth and last role. **Reverses this module's own earlier Phase
    426 conclusion that this was unsourced and therefore left
    unmaterialized** -- found stale while chasing a real user-reported
    bug (a 2-King webapp game producing only 27 total leaders, far
    below the ~96 their own real historical games showed):
    ``worldgen/leader_placement.py``'s own ``draw_mercenary_relocation_
    coordinate()`` ("redraw coordinates while on Sea or in a King-owned
    province; sharing a lord-owned province is allowed") is listed in
    that module's own docstring under "Confirmed exactly and
    implemented here, each cross-checked against the source's own two
    worked real-game examples" -- the very same two examples
    ``remaining_mercenary_count()`` is checked against, including
    ``GW900_K4``'s own non-zero ``remaining_mercenaries: 46`` -- yet it
    sat unused, the exact same "confirmed formula, never wired into the
    orchestrator" shape as ``worldgen/king_talent.py
    build_king_skill_table()`` before this same investigation. The
    earlier "Earth_V-mode repositioning, not ordinary-mode starting
    location" caveat is not repeated here as settled fact -- it
    contradicts the sibling module's own, more specific sourcing
    citation, and this project has no surviving primary document in
    this environment to adjudicate between the two; a human with the
    original ``AKGEN`` reverse-engineering material should correct this
    if the caveat turns out to be right after all. Race is overwritten
    to the landing coordinate's own native race, reusing
    ``independent_lord_effects()``'s own convention for the one other
    non-Home leader role (no source covers a mercenary's race
    specifically). **Independently verified against two real, user-
    supplied ``GW`` world files from two different actual historical
    games** (3-King/``game_version=4``/250-slot roster: 247 real heroes;
    10-King/``game_version=3``/100-slot roster, cross-referenced against
    the pre-existing ``GW3__T1`` fixture): both match ``leader_count -
    king_count`` exactly, with zero unexplained gap -- this phase closes
    that gap for every king count, not just the ones with zero leftover
    mercenaries (``GW3_T1_K10``'s own worked example happens to have
    ``remaining_mercenaries: 0``, so it alone could never have caught
    this).

11. **The reserved last roster id (Phase 979 addendum)** -- Phase 357's
    own "attached separately to a Home" note flagged this id's
    placement as too ambiguous to code; left unmaterialized ever since.
    **A third and fourth real ``GW`` file, gathered chasing the same
    hero-count bug, resolve its name (if not yet its placement) for two
    of the three ``leader_count`` tiers**: a 100-slot-tier game shows
    "Kitralus" at this id; two genuinely different 250-slot-tier games
    -- a 3-King ``NORMAL``-type game and an unrelated 23-King ``EARTH``-
    type ("Super AK") game at turn 4, different ``game_number``,
    different ``valhalla_alignment_rotation_mask`` -- both independently
    show "Kelderek", settling that this is a fixed per-tier constant,
    not a per-game draw (a turn-4 snapshot's own two *other*, unrelated
    name mismatches at that same game's ids 75/106 are far more simply
    explained by the rulebook's own "you may rename your characters"
    option than by anything world-gen-time). Both names resolve via
    ``models/valhalla.py VALHALLA_HERO_BY_NAME`` to a complete, real
    Alignment/Temper/Race/``SkillTable`` -- not a guess, the same
    Valhalla-visitor roster `models/hero_roster.py`'s own Phase 366
    docstring already suspected this slot came from. Placement still has
    no better source than the mercenary-coordinate draw above, so it
    reuses that rather than inventing a "which Home" rule with less
    evidence behind it. The 175-slot ``Arcanes_V`` tier has no real file
    checked yet, so ``models/hero_roster.py RESERVED_ROSTER_HERO_NAME``
    deliberately omits it -- that one id stays unmaterialized, same as
    before this phase, rather than guessed.

**Deliberately NOT implemented here**, each a genuine, separately
documented gap carried over from the phases that already found it --
none invented past here:

- **Ordinary (non-Home, non-special-race) humanoid provinces' first
  recruit slot and army**: **closed, Phase 797** (backlog #22's own
  land-side half) -- ``worldgen/initial_armies.py humanoid_first_slot()``
  now supplies the real, terrain-weighted first-slot table
  (``Desktop/COASTFLEET.md``), wired via the ``recruit1_grid`` pass and
  the ``elif race in _HUMANOID_RACES:`` branch below. **The *second*
  recruit slot for these provinces is closed too, Phase 799**: the same
  loop now also builds ``recruit2_grid`` via ``worldgen/initial_armies.py
  humanoid_second_slot()`` (``Desktop/SECONDARMY.md`` -- the real
  "ordinary" non-Fleet army type, closing backlog #22 in full). A
  discrepancy found in the already-shipped Phase 776 ``fleet_second_
  slot_gate()`` (a flat uniform roll where the real engine uses a
  parity-biased draw) was corrected, Phase 798 -- see that function's
  own docstring.
- ~~**Trollish special-race armies**: ``budget_by_race_or_owner`` only
  covers King_Home, Human/Elf/Dwarf/Orc-nonhome, Whale, and
  Eagle/Dragon/Merman/Ent/Werefolk -- Trollish provinces get their
  correct recruit slot (``special_race_recruit_slot(Race.TROLLISH)``)
  but no budget formula to spend, so no army.~~ -- **closed, Phase 902**
  (``TROLL.md``, 2026-09-25, a targeted byte-level disassembly of this
  exact ``province_army_routine`` 0B57:A400): race code 10 (Trollish)
  has no dedicated ``CASE`` branch in the routine's own race dispatcher
  -- it falls straight through to the same default budget branch an
  ordinary humanoid province (races 0-3) already uses. This *also*
  found the already-shipped ``ordinary_humanoid_budget()`` formula
  itself was wrong (never independently byte-verified since its
  original Phase 358 sourcing) -- see ``worldgen/initial_armies.py``'s
  own Phase 902 addendum for the corrected formula and the full
  derivation. ``_special_race_army_budget()`` now routes
  ``Race.TROLLISH`` through ``ordinary_humanoid_budget()`` directly.
- ~~**The ``necromantic_home_exception``** (a "qualifying King property"
  can mark the first Home army Zomboid/Skeletal) -- the source never
  states what makes a King property "qualifying" (Phase 358's own gap).~~
  **Closed, Phase 903**: user-confirmed -- a King whose own Kingdom's
  ``Alignment`` is ``UNDEAD`` gets a Zomboid/Skeletal first Home army
  (``army_types[0]``) instead of an ordinary Hired one. See
  ``worldgen/initial_armies.py necromantic_home_first_army_is_
  skeletal()``'s own Phase 903 addendum for the full derivation
  (independently corroborated by ``models/game_state.py ArmyState.
  is_skeletal``'s own pre-existing ``RUMORS.PAS:354`` citation).
- **The extra mercenary band** (``worldgen.mercenary_band.py``, Phase
  363) -- **wired Phase 892**, closing the gap this same bullet flagged
  since Phase 891's own correction (see that addendum's own history:
  its earlier framing was found stale/self-contradicting). See the real
  call site's own comment, right after the province/army-creation loop
  above, for the two documented interpretation choices this needed
  (what counts as a "compatible" recruit type; where the resulting band
  is placed) -- neither is source-recovered, both are stated plainly as
  project choices, not recovered facts.

**Verification**: checked against a full, real-sized generation (18x9,
``king_count=10``) for internal consistency -- every one of the 162
provinces gets a real terrain/race/tax; every King Home has tax 10,
the King's own race, and a real initial-army list starting with
``BEST_ATYPE[king race]``; every King's own ``KingdomState.treasury``
is exactly ``STARTING_TREASURY`` (Phase 425); every special-race province's race matches
one of the seven confirmed special races and carries that race's own
native recruit slot; ``feature_count(gamevers)`` features exist, each
with a real coordinate/monster/type/alignment and a real (possibly
``MagicFeature.NONE``) magic location; the magic-item cursor assigns
a real magic-item ``Treasure`` to exactly the confirmed
``item_slot_count()`` of them, in a single shared cycling sequence, and
every other feature gets a real ``GOLD_HOARD`` tier instead (Phase
430 -- every feature now carries a real ``Treasure``, never `None`);
no King Home's own two features ever share a guardian monster (Phase
430); every King has exactly
``COMPANIONS_PER_KING`` companion ``LeaderState``s at their own Home,
each with a real name/``Alignment``/``SkillTable``, the first sharing
the King's own race and the second one of the other three humanoid
races; the independent-lord count matches
``owner_leader_count(...) - king_count`` exactly, each lord located at
a distinct free humanoid province with that province's own race.
Re-verified after Phase 427 with ``home_coord=None`` for every King on
the same 18x9/``king_count=10`` map: every pair of auto-selected Homes
is at least ``MIN_HOME_DISTANCE`` hexes apart, every Home's own terrain
is never Sea/Desert, a King pre-marked Naval (a nonzero
``Ability.NAVAL`` skill) always lands on a Home with a real Sea
neighbor and gets ``ArmyType.FLEET`` as its second recruit slot, and a
non-Naval King's second slot always matches the terrain rule (Jungle ->
Elephants, otherwise Light Cavalry/Heavy Cavalry/Chariots) -- including
the Jungle/Elephants case, which required its own real-but-previously-
unwired ``ELEPHANTS_STRENGTH_RANGE`` fix (see ``_elephants_aware_strength_of()``'s
own docstring) since ``build_initial_armies()``'s default strength
lookup has no fixed entry for Elephants' rulebook "variable" Str.
Re-verified after Phase 428: every King Home's own
``explored_percent``/``explored_percent_by_kingdom[owner_kingdom_id]``
equal exactly ``100``, and each Home carries exactly 2 features (the
same real Turn-0 reports cited in Phase 428's own addendum above each
show exactly 2 ADVENTURE entries per Home). Re-verified after Phase
429: each of those 2 features' own ``discovery_level(owner_kingdom_id)``
equals exactly ``1`` -- and, end-to-end, an actual
``report.turn_report.compose_letter_report()`` call for a fresh Home
now renders both features under ADVENTURE with a real ``"?"``, matching
the real reports exactly, instead of "None at present".
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from ak_engine.models.alignment import ALIGNMENT_ORDINAL, Alignment
from ak_engine.models.army_type import ARMY_TABLE, BASE_STRENGTH, ArmyType
from ak_engine.models.feature import Feature
from ak_engine.models.game_state import ArmyState, GameState, LeaderState, ProvinceState, record_newly_known_column
from ak_engine.models.hero_roster import (
    LEADER_COUNT_BY_GAME_VERSION,
    RESERVED_ROSTER_HERO_NAME,
    STANDARD_HERO_ROSTER,
    default_hero_sex,
)
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import roll_monster_alignment
from ak_engine.models.race import Race
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import Treasure
from ak_engine.models.valhalla import VALHALLA_HERO_BY_NAME
from ak_engine.turn.move_execution import reveal_adjacent_provinces
from ak_engine.turn.movement import MapBounds
from ak_engine.turn.rename_province import assign_province_name
from ak_engine.turn.strength import ELEPHANTS_STRENGTH_RANGE
from ak_engine.worldgen.feature_placement import place_all_features
from ak_engine.worldgen.hero_talent_generation import (
    ORDINARY_ALIGNMENT_ROLL,
    roll_alignment,
    roll_skill_and_aptitude_table,
    roll_temper,
)
from ak_engine.worldgen.initial_armies import (
    COMMANDER_NONE,
    INITIAL_ARMY_QUALITY,
    KING_HOME_BUDGET,
    build_initial_armies,
    flying_or_special_budget,
    home_first_slot,
    humanoid_first_slot,
    humanoid_second_slot,
    necromantic_home_first_army_is_skeletal,
    ordinary_humanoid_budget,
    resolve_commander,
    special_race_recruit_slot,
    whale_budget,
)
from ak_engine.worldgen.internal_magical_locations import resolve_power, resolve_visible_location
from ak_engine.worldgen.king_home_placement import (
    choose_king_home,
    ensure_home_wealth,
    king_is_naval,
    second_recruit_slot,
)
from ak_engine.worldgen.leader_placement import (
    COMPANIONS_PER_KING,
    draw_mercenary_relocation_coordinate,
    draw_second_companion_race,
    independent_lord_effects,
    king_home_effects,
    owner_leader_count,
)
from ak_engine.worldgen.magic_item_placement import (
    cursor_to_treasure,
    feature_gets_item_slot,
    initial_item_cursor,
    next_item_cursor,
)
from ak_engine.worldgen.mercenary_band import MERCENARY_BAND_RACE_BY_TYPE, find_mercenary_recruit_type
from ak_engine.worldgen.pascal_random import PascalRandom
from ak_engine.worldgen.place_map import DEFAULT_HEIGHT, DEFAULT_WIDTH, generate_map
from ak_engine.worldgen.province_races import draw_base_race
from ak_engine.worldgen.province_tax import (
    compute_edge_score,
    coast_score,
    ordinary_land_tax,
    true_sea_tax,
)
from ak_engine.worldgen.special_race_placement import (
    SPECIAL_RACE_BASE_COUNT,
    place_all_special_races,
    recompute_tax,
)

# Phase 425: every King's own starting treasury -- confirmed verbatim
# ("Gold in treasury: 10") across four independent real Turn-0 reports
# (SE0__T0.K0.txt, SE3__T0.K1/K2/K3). See module docstring's own Phase
# 425 addendum for why this is distinct from HOME_OVERRIDE_TAX (that
# same reports' own separate "Expected Revenues: 10" line).
STARTING_TREASURY = 10

# Special-race army budget formula, by race -- see module docstring for
# why Trollish has no entry (no sourced budget formula).
_FLYING_OR_SPECIAL_BUDGET_RACES: frozenset[Race] = frozenset(
    {Race.DRAGONS, Race.EAGLES, Race.MERMISH, Race.ENTISH, Race.WEREFOLK}
)

# Phase 426: the four humanoid races -- provinces bearing one of these
# (after special-race overwrite and King Home overwrite) are the "H"
# province count leader_placement.owner_leader_count() takes, and the
# pool independent lords are placed into. Same set leader_placement.py's
# own private _HUMANOID_RACES already uses for draw_second_companion_race().
_HUMANOID_RACES: frozenset[Race] = frozenset({Race.HUMAN, Race.ELVEN, Race.DWARVEN, Race.ORCISH})

# Phase 426: default hero-roster size -- models.hero_roster's own
# confirmed "100 for game version 3 and earlier" (LNAMES.PAS's own
# leader_count by game version). This project's generate_new_game()
# only ever models the pre-Arcanes_V/pre-v4 pipeline (no gametyp
# parameter), so this is the only one of the three real values that
# applies here; a caller may still override it via leader_count=.
_DEFAULT_LEADER_COUNT = LEADER_COUNT_BY_GAME_VERSION["game_version_3_or_earlier"]

# 2026-11-21, user-confirmed ("ogni provincia deve avere almeno un eroe"):
# every neutral humanoid province must have an independent lord. With a
# fixed 100-hero roster that stops being possible as the number of Kings
# grows (each King also takes 2 companions and shrinks the lord pool), so
# a caller that doesn't pin `leader_count` gets the smallest real roster
# tier that covers every one of them. 250 is deliberately not offered:
# its id range would collide with VALHALLA_VISITOR_LEADER_ID (199).
_AUTO_LEADER_COUNT_TIERS = (_DEFAULT_LEADER_COUNT, LEADER_COUNT_BY_GAME_VERSION["game_version_4_or_later_Arcanes_V"])


def _leader_count_covering_every_lord(king_count: int, lord_province_count: int) -> int:
    """Smallest tier with ``leader_count >= lord_province_count + 3*king_count + 1``
    (``owner_leader_count()``'s own ``leader_count - (2*king_count + 1)``
    cap, minus the Kings themselves), else the largest tier offered."""

    needed = lord_province_count + 3 * king_count + 1
    for tier in _AUTO_LEADER_COUNT_TIERS:
        if tier >= needed:
            return tier
    return _AUTO_LEADER_COUNT_TIERS[-1]


@dataclass(frozen=True, slots=True)
class KingSetup:
    """One caller-supplied King: the interactively-chosen leader/race, and
    optionally a Home coordinate -- see module docstring.
    ``game_state.leaders[leader_id]`` must already exist with a real
    ``kingdom_id`` set (this orchestrator only mutates its
    ``location``/``birth_x``, never creates or reassigns kingdom
    membership).

    **Phase 427**: ``home_coord`` is now optional. ``None`` means "pick
    it automatically" via ``worldgen/king_home_placement.py``'s own
    project-original (user-confirmed, not Pascal-sourced) rules --
    terrain never Sea/Desert, at least ``MIN_HOME_DISTANCE`` hexes from
    every other King's Home, and (if this King's own pre-set
    ``LeaderState.skills`` show Naval training) at least one Sea-
    adjacent neighbor. An explicit ``home_coord`` bypasses all of that
    and is honored as-is (this project's original "interactively-chosen"
    convention, unchanged) -- it still only needs to satisfy whatever
    the caller already trusts it to.
    """

    leader_id: int
    race: Race
    home_coord: HexCoord | None = None


def _special_race_army_budget(race: Race, tax: int, rng: PascalRandom) -> int | None:
    """``None`` when this race's budget formula isn't sourced -- no longer
    ever the case for a real ``SPECIAL_RACE_BASE_COUNT`` member as of
    Phase 902: Trollish's own real formula turned out to be ``ordinary_
    humanoid_budget()`` itself (see that function's own Phase 902
    addendum) -- race 10 has no dedicated dispatcher branch in
    ``province_army_routine``, only the default one every other unlisted
    race (including ordinary humanoids) already falls through to.
    """

    if race is Race.WHALES:
        return whale_budget(tax, rng)
    if race in _FLYING_OR_SPECIAL_BUDGET_RACES:
        return flying_or_special_budget(tax, rng)
    if race is Race.TROLLISH:
        return ordinary_humanoid_budget(tax, rng)
    return None


def _draw_gold_hoard_tier(rng: PascalRandom) -> Treasure:
    """Which of the 3 ``GOLD_HOARD`` tiers a gold-slot feature gets --
    still genuinely unsourced (no AKGEN reverse-engineering note covers
    it, see the call site's own comment below) -- but no longer a flat
    uniform 1/3 each (Phase 430's own original, explicitly-flagged
    guess). User-reported anomaly, Phase 985: a real game should show
    far more Large hoards than Huge ones, confirmed directly by parsing
    the real ``GW3__T1`` world file's own 64 real gold-hoard features
    (``parser/gw_world.py parse_gw_features()``): **55 Large (85.9%), 9
    Huge (14.1%), 0 Fabulous** -- a uniform 1/3 split would show roughly
    equal counts of all three, which real data flatly contradicts.

    Realized as two independent 1-in-8 "upgrade" rolls (``IRand AND 7``,
    this module's own established idiom for an unsourced-but-plausible
    power-of-two draw, e.g. ``second_recruit_slot()``'s own cavalry/
    chariots choice) rather than a single 3-way weighted table, since
    that shape is both simple and lands close to the one real sample
    available: 7/8 Large (87.5%, vs 85.9% observed), 1/8 * 7/8 Huge
    (10.9%, vs 14.1% observed), 1/8 * 1/8 Fabulous (1.6% -- a real,
    nonzero chance, not ruled out by a single sample showing zero
    occurrences in 64 draws, just confirmed rare). A project-original
    calibration from real data, not a disassembly-sourced formula --
    flagged as such, the same honesty standard every other unsourced
    value in this module already follows.
    """

    if rng.irand() & 7:
        return Treasure.GOLD_HOARD_LARGE
    if rng.irand() & 7:
        return Treasure.GOLD_HOARD_HUGE
    return Treasure.GOLD_HOARD_FABULOUS


def _elephants_aware_strength_of(rng: PascalRandom):
    """Phase 427 (renamed Phase 799, no longer King-Home-only): ``build_
    initial_armies()``'s own default ``strength_of`` (``BASE_STRENGTH``
    lookup) has no entry for ``ArmyType.ELEPHANTS`` -- its rulebook "Str"
    is listed as "V" (variable), deliberately excluded from that fixed
    table (see ``models/army_type.py``'s own docstring). King Home's own
    second recruit slot can genuinely be Elephants (a Jungle-terrain,
    non-Naval King, Phase 427), and -- Phase 799 -- so can an ordinary
    humanoid province's own second slot (``Desktop/SECONDARMY.md``'s own
    Jungle substitution, ``initial_armies.py ordinary_second_army()``),
    so this closure resolves both cases via the already-confirmed,
    already-used-elsewhere ``turn/strength.py ELEPHANTS_STRENGTH_RANGE``
    (``turn/battle_orchestrator.py``'s own ``roll_elephants_strength()``),
    reimplemented against this project's own ``PascalRandom`` rather than
    the ``random.Random`` that function expects -- the same "same real
    range, different RNG on hand" adaptation this project already used
    elsewhere (e.g. ``leader_placement.py draw_second_companion_race()``).
    """

    def strength_of(army_type: ArmyType) -> int:
        if army_type is ArmyType.ELEPHANTS:
            low, high = ELEPHANTS_STRENGTH_RANGE
            return low + rng.irand() % (high - low + 1)
        return BASE_STRENGTH[army_type]

    return strength_of


def generate_new_game(
    rng: PascalRandom,
    game_state: GameState,
    kings: list[KingSetup],
    *,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    gamevers: int = 1,
    new_rules: bool = True,
    leader_count: int | None = None,
) -> GameState:
    """Runs the full sourced pipeline in-place against ``game_state``, returning it."""

    # Phase 780: record the real board size this world was actually built
    # at, so downstream turn-engine code no longer has to fall back to
    # `turn/movement.py NORMAL_MAP_BOUNDS` (confirmed the *Super-AK* size,
    # `Regolamento AK.txt` 12.1) for a "normale" 18x9 game.
    game_state.board_width = width
    game_state.board_height = height

    king_count = len(kings)
    bounds = MapBounds(width, height, wrap_x=False)  # generation keeps the original algorithm's flat rectangle
    grid = generate_map(rng, width=width, height=height, king_count=king_count)

    race_grid: dict[HexCoord, Race] = {coord: draw_base_race(terrain, rng) for coord, terrain in grid.items()}

    # 2026-11-20 -- moved ahead of King Home selection (was previously
    # built only after homes were chosen, further below) so a Home's
    # own candidate search can see every other province's real tax --
    # `king_home_placement.py choose_king_home()`'s own new "exactly one
    # Rich neighbor" rule (user-confirmed, project-original) needs it.
    # This also brings the implementation a step closer to the real,
    # confirmed AKGEN.EXE stage order quoted at the top of this
    # docstring ("assign base native race, automatic tax and recruit
    # slots per province" is stage 3, strictly before stage 5's "place
    # Kings... ") -- tax was previously computed after Home selection
    # purely because special-race placement (below) needs `king_home_
    # set` first; the *base* ordinary tax roll has no such dependency
    # and can move up on its own. User-confirmed (2026-11-20): this
    # reshuffles every later `rng` draw for every seed, so a very large
    # share of this project's own existing world-gen tests needed their
    # expected values updated -- not a sign anything else was wrong,
    # just a different (and, for Home placement, more correct) draw
    # order. Special-race coordinates still get their own `recompute_
    # tax()` overwrite afterward, unchanged -- a neighbor's *base* tax
    # used for the Home search below can therefore end up superseded by
    # a later special-race recompute; this rule is a best-effort
    # heuristic over the base tax map, not a guarantee that survives
    # every subsequent overwrite (the same category of approximation as
    # every other "documented, not a hard invariant" choice this module
    # already makes elsewhere).
    tax_grid: dict[HexCoord, int] = {}
    for coord, terrain in grid.items():
        if terrain is Terrain.SEA:
            coast = coast_score(coord, grid, bounds)
            is_edge_row = coord.y in (0, bounds.height - 1)
            edge = compute_edge_score(coast, is_edge_row, rng)
            tax_grid[coord] = true_sea_tax(edge, rng)
        else:
            tax_grid[coord] = ordinary_land_tax(terrain, rng)

    # Phase 427: resolve each King's own Home coordinate -- an explicit
    # KingSetup.home_coord is honored as-is; None triggers the
    # project-original (user-confirmed) automatic selection. Kept as a
    # separate lookup rather than mutating the frozen KingSetup.
    home_coord_by_king: dict[int, HexCoord] = {}
    for king in kings:
        if king.home_coord is not None:
            home_coord_by_king[king.leader_id] = king.home_coord
            continue
        naval = king_is_naval(game_state.leaders[king.leader_id].skills)
        home_coord_by_king[king.leader_id] = choose_king_home(
            grid, race_grid, bounds, list(home_coord_by_king.values()), rng, naval=naval, tax_grid=tax_grid
        )

    king_homes = [home_coord_by_king[king.leader_id] for king in kings]
    king_home_set = frozenset(king_homes)
    king_by_coord = {home_coord_by_king[king.leader_id]: king for king in kings}

    special_race_placements = place_all_special_races(
        grid, race_grid, bounds, king_home_set, rng, new_rules=new_rules
    )

    for race, placed_coords in special_race_placements.items():
        for coord in placed_coords:
            tax_grid[coord] = recompute_tax(coord, grid[coord], grid, bounds, bounds.height - 1, rng, race)

    # User 2026-11-27: every King starts with at least one Rich and one Prosperous province next to his Home --
    # whatever the special-race taxes just recomputed above did to the neighbourhood the Home was chosen on.
    ensure_home_wealth(
        king_homes,
        grid,
        tax_grid,
        bounds,
        rng,
        protected=frozenset(coord for coords in special_race_placements.values() for coord in coords),
    )

    # Phase 797 (backlog #22, land-side half): the ordinary-humanoid-
    # province first recruit slot, `COASTFLEET.md`'s own real terrain-
    # weighted table. Run right after race_grid reflects every special-
    # race overwrite (above) and before any King Home overwrite (below)
    # -- King Home coordinates are excluded here entirely, since a King
    # Home's own first slot is already `home_first_slot(king.race)`
    # (Phase 358), an RNG-neutral identical result (see module docstring
    # of worldgen/initial_armies.py for the proof). A special-race-
    # overwritten coordinate's race_grid entry is already the special
    # race by this point, so it's naturally skipped with no extra
    # bookkeeping.
    #
    # Phase 799 (backlog #22, closes it in full): the same loop also
    # builds recruit2_grid, `Desktop/SECONDARMY.md`'s own real B-then-F-
    # then-helper chain (`initial_armies.py humanoid_second_slot()`).
    # `effective_sea_neighbors` is computed fresh here, per land
    # province, the same way the tax loop above already computes it for
    # Sea provinces (`coast_score()`/`compute_edge_score()`) -- it was
    # never needed for land tax, only for this second-slot Fleet check.
    recruit1_grid: dict[HexCoord, ArmyType] = {}
    recruit2_grid: dict[HexCoord, ArmyType] = {}
    for coord, terrain in grid.items():
        if coord in king_home_set:
            continue
        race = race_grid[coord]
        if race in _HUMANOID_RACES:
            recruit1_grid[coord] = humanoid_first_slot(terrain, race, coord.x, coord.y, rng)
            coast = coast_score(coord, grid, bounds)
            is_edge_row = coord.y in (0, bounds.height - 1)
            edge = compute_edge_score(coast, is_edge_row, rng)
            second = humanoid_second_slot(terrain, race, coord.x, coord.y, tax_grid[coord], edge, rng)
            if second is not None:
                recruit2_grid[coord] = second

    for king in kings:
        home_coord = home_coord_by_king[king.leader_id]
        effects = king_home_effects(king.leader_id, king.race, home_coord)
        race_grid[home_coord] = effects.province_race
        tax_grid[home_coord] = effects.province_tax
        leader = game_state.leaders[king.leader_id]
        leader.location = effects.leader_current_coord
        leader.birth_x = effects.leader_born_coord.x
        leader.birth_y = effects.leader_born_coord.y
        # GM interface Phase 4: a caller-supplied KingSetup.home_coord was
        # always already this same value (the only path any real caller
        # exercised before now, e.g. cli.py's own _cmd_new_game), so this
        # is a no-op for that path -- but a `None` home_coord (auto-placed
        # above via `choose_king_home()`) previously left this Kingdom's
        # own `home_province` stuck at whatever placeholder the caller
        # constructed it with, silently disagreeing with the King's real,
        # just-chosen `leader.location`. Closing that gap here, the one
        # place both values are already in scope together.
        game_state.kingdoms[leader.kingdom_id].home_province = home_coord
        game_state.kingdoms[leader.kingdom_id].treasury = STARTING_TREASURY

    # Phase 426: independent lords + King companions ("place Kings,
    # independent lords, companions and remaining mercenary heroes",
    # world_generation.province_population_order stage 5) -- see module
    # docstring's own Phase 426 addendum for exactly what's implemented
    # here versus still deferred (mercenaries, the reserved roster slot).
    king_leader_ids = frozenset(king.leader_id for king in kings)
    humanoid_coords = [coord for coord in grid if race_grid[coord] in _HUMANOID_RACES]
    if leader_count is None:
        leader_count = _leader_count_covering_every_lord(
            king_count, sum(1 for coord in humanoid_coords if coord not in king_home_set)
        )
    reserved_roster_id = leader_count - 1
    hero_pool: dict[int, tuple[Alignment, SkillTable, Temper]] = {}
    for hero_id in range(leader_count):
        if hero_id in king_leader_ids or hero_id == reserved_roster_id:
            continue
        alignment = roll_alignment(rng)
        # Phase 982: roll_temper()'s own docstring explains why this
        # draw (unlike roll_alignment() right above it) has no real
        # source -- a uniform pick added only to close the "every
        # ordinary generated hero's CHARACTERS row says Unkn" gap,
        # user-confirmed over leaving it unset.
        hero_pool[hero_id] = (alignment, roll_skill_and_aptitude_table(hero_id, alignment, rng), roll_temper(rng))
    unused_hero_ids = iter(sorted(hero_pool))

    lord_count = max(0, owner_leader_count(len(humanoid_coords), leader_count, king_count) - king_count)
    lord_coords = [coord for coord in humanoid_coords if coord not in king_home_set][:lord_count]
    # 2026-11-19 bug fix, user-confirmed ("Tutti gli eroi indipendenti
    # dovrebbero avere una provincia. L'esercito è quello che viene
    # creato nella provincia."): recorded here so the real army-linking
    # loop below -- which must run *after* the ordinary-humanoid-
    # province loop further down actually builds each coord's own
    # armies -- knows which lord governs which coord. See that loop's
    # own comment for the full reasoning.
    lord_hero_id_by_coord: dict[HexCoord, int] = {}

    for coord in lord_coords:
        hero_id = next(unused_hero_ids, None)
        if hero_id is None:
            break
        alignment, skills, temper = hero_pool[hero_id]
        lord_effects = independent_lord_effects(hero_id, coord, race_grid[coord])
        game_state.add_leader(
            LeaderState(
                leader_id=hero_id,
                kingdom_id=None,
                name=STANDARD_HERO_ROSTER[hero_id],
                sex=default_hero_sex(hero_id),
                location=lord_effects.leader_current_coord,
                skills=skills,
                birth_x=lord_effects.leader_born_coord.x,
                birth_y=lord_effects.leader_born_coord.y,
                alignment=alignment,
                temper=temper,
                race=lord_effects.leader_race,
            )
        )
        lord_hero_id_by_coord[coord] = hero_id

    for king in kings:
        king_kingdom_id = game_state.leaders[king.leader_id].kingdom_id
        king_alignment = game_state.kingdoms[king_kingdom_id].alignment
        king_temper = game_state.leaders[king.leader_id].temper
        home_coord = home_coord_by_king[king.leader_id]
        for companion_index in range(COMPANIONS_PER_KING):
            hero_id = next(unused_hero_ids, None)
            if hero_id is None:
                break
            alignment, skills, temper = hero_pool[hero_id]
            companion_race = king.race if companion_index == 0 else draw_second_companion_race(king.race, rng)
            # Bug fix, sourced directly from the user (2026-10-25) and
            # independently confirmed by this project's own real sample
            # (SE3__T0.K1: Uga-Buga Makumb, Elf/Undead, has companion
            # Guerin -- same race as the King (Elf), Undead-aligned --
            # and companion Teleko -- a different, drawn race (Dwarf),
            # Evil-aligned): an Undead King's first companion (same race
            # as the King, companion_index 0) is always Undead-aligned;
            # the second (companion_index 1, a drawn race) is Evil or
            # Pagan -- a fresh 50/50 draw, the user's own "uno evil o
            # pagan" being a choice between the two, not a fixed one.
            # Both overrides also re-roll the skill/aptitude table,
            # since roll_aptitude() (inside roll_skill_and_aptitude_
            # table()) depends on the alignment passed in -- reusing the
            # pre-rolled hero_pool table here would leave aptitudes
            # rolled for the wrong alignment.
            if king_alignment is Alignment.UNDEAD:
                if companion_index == 0:
                    alignment = Alignment.UNDEAD
                else:
                    alignment = Alignment.EVIL if rng.irand() % 2 == 0 else Alignment.PAGAN
                skills = roll_skill_and_aptitude_table(hero_id, alignment, rng)
            elif king_alignment is Alignment.DIVINE:
                # Rulebook [2.2]: "i Re Divini hanno Eroi Buoni".
                if alignment is not Alignment.GOOD:
                    alignment = Alignment.GOOD
                    skills = roll_skill_and_aptitude_table(hero_id, alignment, rng)
            elif companion_index == 0 and alignment is not king_alignment:
                # User 2026-11-27: of the two Heroes a King starts with, one has the King's own alignment (rulebook
                # [2.2]: "un Eroe di allineamento uguale al loro"); the aptitudes follow the alignment, so re-rolled.
                alignment = king_alignment
                skills = roll_skill_and_aptitude_table(hero_id, alignment, rng)
            elif companion_index == 1:
                # User 2026-11-27 (rulebook [2.2]: "uno di allineamento adiacente"): the other one's alignment is 1 or 2
                # places from the King's on the real scale (Divine, Good, Druidic, Neutral, Pagan, Evil) -- a Druidic
                # King's at most Pagan, an Evil King's at most Neutral...
                distance = abs(ALIGNMENT_ORDINAL[alignment] - ALIGNMENT_ORDINAL[king_alignment])
                if not 1 <= distance <= 2:
                    near = [
                        a
                        for a in ORDINARY_ALIGNMENT_ROLL
                        if 1 <= abs(ALIGNMENT_ORDINAL[a] - ALIGNMENT_ORDINAL[king_alignment]) <= 2
                    ]
                    alignment = near[rng.irand() % len(near)]
                    skills = roll_skill_and_aptitude_table(hero_id, alignment, rng)
            # ... and the other has the King's own temper (user 2026-11-27).
            if companion_index == 1 and king_temper is not None:
                temper = king_temper
            game_state.add_leader(
                LeaderState(
                    leader_id=hero_id,
                    kingdom_id=king_kingdom_id,
                    name=STANDARD_HERO_ROSTER[hero_id],
                    sex=default_hero_sex(hero_id),
                    location=home_coord,
                    skills=skills,
                    birth_x=home_coord.x,
                    birth_y=home_coord.y,
                    alignment=alignment,
                    temper=temper,
                    race=companion_race,
                    # Phase 984: turn/hire_pay.py required_pay()'s own
                    # "conquest surcharge" would otherwise fire for a
                    # misaligned starting companion simply for being
                    # born at the King's own Home -- real-sample-
                    # confirmed wrong, see that function's own docstring.
                    is_starting_companion=True,
                )
            )

    # Phase 979: "remaining mercenary heroes" -- the third and last of
    # "place Kings, independent lords, companions and remaining
    # mercenary heroes"'s own four roles, closing the gap this module's
    # own docstring previously left open. worldgen/leader_placement.py's
    # own `draw_mercenary_relocation_coordinate()` ("redraw coordinates
    # while on Sea or in a King-owned province; sharing a lord-owned
    # province is allowed") is already confirmed and Monte Carlo-tested
    # against the real GW900_K4 example -- the same worked example whose
    # own `remaining_mercenaries: 46` is what `remaining_mercenary_
    # count()` matches exactly -- but was never actually called from
    # here. Race is overwritten to the landing province's own native
    # race, the same convention independent_lord_effects() already uses
    # for a lord (no sourced rule covers a non-owning mercenary's race
    # specifically, so this reuses the one other role's own precedent
    # rather than inventing a new one).
    is_sea = lambda coord: grid[coord] is Terrain.SEA  # noqa: E731
    is_king_owned = lambda coord: coord in king_home_set  # noqa: E731
    for hero_id in unused_hero_ids:
        alignment, skills, temper = hero_pool[hero_id]
        coord = draw_mercenary_relocation_coordinate(rng, width, height, is_sea, is_king_owned)
        game_state.add_leader(
            LeaderState(
                leader_id=hero_id,
                kingdom_id=None,
                name=STANDARD_HERO_ROSTER[hero_id],
                sex=default_hero_sex(hero_id),
                location=coord,
                skills=skills,
                birth_x=coord.x,
                birth_y=coord.y,
                alignment=alignment,
                temper=temper,
                race=race_grid[coord],
            )
        )

    # Phase 979 addendum: the reserved last roster id, closed for the two
    # leader_count tiers with a confirmed real name behind them
    # (models/hero_roster.py RESERVED_ROSTER_HERO_NAME's own docstring --
    # "Kitralus"/"Kelderek", both independently confirmed real-world
    # names that resolve to a full, real Valhalla stat block). Its own
    # "attached separately to a Home" placement rule is still too
    # ambiguous to know *which* Home, so this reuses the same mercenary-
    # coordinate draw as every other non-Home independent leader above,
    # rather than inventing a Home-attachment rule with even less
    # evidence behind it. Any leader_count without a confirmed name here
    # (e.g. the 175-slot Arcanes_V tier) still leaves this id
    # unmaterialized, unchanged from before.
    reserved_hero_name = RESERVED_ROSTER_HERO_NAME.get(leader_count)
    if reserved_hero_name is not None:
        valhalla_hero = VALHALLA_HERO_BY_NAME[reserved_hero_name]
        coord = draw_mercenary_relocation_coordinate(rng, width, height, is_sea, is_king_owned)
        game_state.add_leader(
            LeaderState(
                leader_id=reserved_roster_id,
                kingdom_id=None,
                name=valhalla_hero.name,
                sex=default_hero_sex(reserved_roster_id),
                location=coord,
                skills=valhalla_hero.skills,
                birth_x=coord.x,
                birth_y=coord.y,
                alignment=valhalla_hero.true_alignment,
                temper=valhalla_hero.temper,
                race=valhalla_hero.race,
            )
        )

    for coord, terrain in grid.items():
        race = race_grid[coord]
        tax = tax_grid[coord]
        is_king_home = coord in king_home_set

        recruit_type_1: ArmyType | None = None
        recruit_type_2: ArmyType | None = None
        owner_kingdom_id: int | None = None
        army_types: list[ArmyType] = []
        explored_percent = 0
        explored_percent_by_kingdom: dict[int, int] = {}

        if is_king_home:
            king = king_by_coord[coord]
            recruit_type_1 = home_first_slot(king.race)
            # Phase 427: the Home province's own second recruit slot --
            # see worldgen/king_home_placement.py's own module docstring
            # for the user-confirmed terrain/Naval-talent rules.
            naval = king_is_naval(game_state.leaders[king.leader_id].skills)
            recruit_type_2 = second_recruit_slot(terrain, rng, naval=naval, king_race=king.race)
            owner_kingdom_id = game_state.leaders[king.leader_id].kingdom_id
            # Phase 987: King Home spends each army's `pay` (recruit/
            # maintenance cost), not `BASE_STRENGTH` ("Str") -- see
            # KING_HOME_BUDGET's own docstring for the real-data
            # derivation. Every real Home second-slot type already has
            # a fixed, non-"variable" `pay` in ARMY_TABLE (Elephants
            # included), so no RNG-consuming strength roll is needed
            # here at all, unlike the generic ordinary-province budget
            # loop below.
            army_types = build_initial_armies(
                recruit_type_1, recruit_type_2, KING_HOME_BUDGET, strength_of=lambda t: ARMY_TABLE[t].pay
            )
            # Phase 428: every King Home starts 100% explored (confirmed
            # verbatim -- "Expl% 100%" -- across four independent real
            # Turn-0 PROVINCES sections: SE0__T0.K0.txt "Acacia", SE3__
            # T0.K1/K2/K3 "the Dolphin Sea"/"Mongu"/"Ngara"). Both the
            # shared scalar (PROVINCES table) and the King's own kingdom
            # entry in the per-kingdom tracker (ADVENTURE section) are
            # set -- see describe_provinces_report()/describe_adventure_
            # report()'s own read sites in report/turn_report.py.
            explored_percent = 100
            explored_percent_by_kingdom = {owner_kingdom_id: 100}
            record_newly_known_column(game_state.kingdoms[owner_kingdom_id], coord.x, game_state.board_width)
        elif race in SPECIAL_RACE_BASE_COUNT:
            recruit_type_1 = special_race_recruit_slot(race)
            budget = _special_race_army_budget(race, tax, rng)
            if budget is not None:
                # 2026-11-21 bug fix, user-confirmed (same rule as the
                # ordinary-humanoid branch below, which the 2026-11-20 fix
                # had scoped alone): `flying_or_special_budget()`'s own
                # `tax + R4 - R4` is <= 0 for most Poor Entish/Eagle/Dragon/
                # Werefolk/Mermish provinces, so they ended up with no
                # defender at all -- a king walking in conquered them with
                # no battle. Every neutral province now keeps at least one
                # native defender; the budget only governs how many more.
                army_types = build_initial_armies(recruit_type_1, None, budget, guarantee_minimum=True)
        elif race in _HUMANOID_RACES:
            # Phase 797 (backlog #22, land-side half): an ordinary
            # (non-Home, non-special-race) humanoid province -- mirrors
            # the SPECIAL_RACE_BASE_COUNT branch's own exact shape.
            # owner_kingdom_id stays None, matching every other non-Home,
            # non-owned province today. Phase 799 (backlog #22, closes it
            # in full): recruit_type_2 now comes from recruit2_grid, the
            # real "ordinary" (non-Fleet) second-slot army type or Fleet
            # itself -- `Desktop/SECONDARMY.md`.
            recruit_type_1 = recruit1_grid.get(coord)
            if recruit_type_1 is not None:
                recruit_type_2 = recruit2_grid.get(coord)
                budget = ordinary_humanoid_budget(tax, rng)
                # 2026-11-20 bug fix, user-confirmed via two separate
                # live playtests: see `worldgen/initial_armies.py
                # build_initial_armies()`'s own `guarantee_minimum`
                # docstring addendum -- a Poor (tax 0-1) province's
                # budget can never afford even one unit on its own,
                # which used to leave it with no garrison at all.
                army_types = build_initial_armies(
                    recruit_type_1,
                    recruit_type_2,
                    budget,
                    strength_of=_elephants_aware_strength_of(rng),
                    guarantee_minimum=True,
                )

        game_state.provinces[coord] = ProvinceState(
            coord=coord,
            terrain=terrain,
            race=race,
            owner_kingdom_id=owner_kingdom_id,
            tax=tax,
            recruit_type_1=recruit_type_1,
            recruit_type_2=recruit_type_2,
            explored_percent=explored_percent,
            explored_percent_by_kingdom=explored_percent_by_kingdom,
        )

        commander = resolve_commander(None, is_king_home)
        commanded_by = None if commander == COMMANDER_NONE else commander
        # Phase 903 (necromantic_home_exception, user-confirmed): only the
        # King Home province's own first recruit-slot army (index 0 of
        # `army_types`, i.e. `home_first_slot(king.race)`) can ever be
        # raised Zomboid/Skeletal, and only for an Undead King -- see
        # `worldgen/initial_armies.py necromantic_home_first_army_is_
        # skeletal()`'s own docstring.
        first_army_is_skeletal = is_king_home and owner_kingdom_id is not None and (
            necromantic_home_first_army_is_skeletal(game_state.kingdoms[owner_kingdom_id].alignment)
        )
        for index, army_type in enumerate(army_types):
            game_state.add_army(
                ArmyState(
                    army_id=game_state.new_army_id(),
                    kingdom_id=owner_kingdom_id,
                    army_type=army_type,
                    quality=INITIAL_ARMY_QUALITY,
                    location=coord,
                    commanded_by=commanded_by,
                    # Real per-turn movement rate (RULES.AK [6.3]) -- a
                    # freshly created army starts with a full pool, same as
                    # every later turn's own replenishment (`turn_processor.py
                    # run_turn()`'s own start-of-turn housekeeping).
                    movement_points=ARMY_TABLE[army_type].speed,
                    is_skeletal=index == 0 and first_army_is_skeletal,
                )
            )

    # 2026-11-19 bug fix, user-confirmed ("Tutti gli eroi indipendenti
    # dovrebbero avere una provincia. L'esercito è quello che viene
    # creato nella provincia."): the ordinary-humanoid-province branch
    # above already built each lord-governed coord's own real garrison
    # army(ies) (kingdom_id=None, is_mercenary=False, same as every
    # other non-Home humanoid province) -- but at that point no lord
    # existed yet to command them, so they were left `commanded_by=
    # None` ("the provincial garrison commander"). Run only now, after
    # this loop has actually created them (the lord-placement loop
    # above runs *before* this one, so it could only ever have found
    # an empty `armies_at(coord)` itself). An independent lord taking a
    # province takes command of that same army instead -- it never had
    # any other commander to begin with, so this can never steal an
    # army out from under an existing leader. `IndependentLordEffects.
    # province_owner_id` (a confirmed, real disassembly finding:
    # "province owner becomes leader id") is deliberately NOT written
    # to `ProvinceState.owner_kingdom_id` -- that field is this
    # project's own established "real Kingdom id" index everywhere
    # else it's read (`state.kingdoms[province.owner_kingdom_id]`), and
    # an independent lord's own leader_id is not one; `commanded_by`
    # plus the lord's own real physical presence already conveys the
    # same real-world effect without that risk (the same "an
    # independent Hero resolves to None legitimately" convention this
    # project's own GW-import bridge already uses for the identical
    # case).
    for lord_coord, lord_hero_id in lord_hero_id_by_coord.items():
        for army in game_state.armies_at(lord_coord):
            army.commanded_by = lord_hero_id

    # Phase 982: a King starts physically present in their own Home
    # province, the same real "known provinces" floor `turn/move_
    # execution.py reveal_adjacent_provinces()` already grants any
    # Kingdom entering a province during a turn (Phase 623) -- confirmed
    # missing here directly: every real Turn-0 report the user supplied
    # describes the Home province's own 6 real neighbors by name/race/
    # ruler (`report/turn_report.py describe_home_province_neighbors()`,
    # Phase 981), which requires each neighbor to already be `known_to_
    # kingdom()` (>=1% explored) at world-creation time -- before this,
    # only the Home province itself ever got an `explored_percent_by_
    # kingdom` entry, so `describe_map_report()`'s own ASCII map showed
    # just that one cell. Run once per King, after every `ProvinceState`
    # above already exists (`reveal_adjacent_provinces()` looks up each
    # neighbor's own real `ProvinceState`, which the loop above may not
    # have reached yet mid-iteration).
    for king in kings:
        king_kingdom_id = game_state.leaders[king.leader_id].kingdom_id
        home_coord = home_coord_by_king[king.leader_id]
        reveal_adjacent_provinces(
            game_state, game_state.provinces[home_coord], king_kingdom_id, MapBounds(width, height)
        )

    # Phase 983: every generated province gets a real name -- confirmed
    # missing here directly: no call site anywhere in this function ever
    # set `ProvinceState.name`, so every province fell back to its own
    # `(x, y)` coordinate everywhere a report/the webapp displays one
    # (the PROVINCES table, the Phase 981 home-province neighbor
    # paragraph, the hex map tooltip). `turn/rename_province.py
    # assign_province_name()` and `models/province_names.py`'s own
    # terrain-keyed pools (`PRNAMES.PAS`, real and already fixture-
    # verified -- see that module's own docstring) already existed,
    # fully built, just never called from world generation. Uses a
    # fresh `random.Random` seeded from this same call's own
    # `PascalRandom` stream (one more `irand()` draw) rather than the
    # `PascalRandom` itself, which has no `choice()` method and isn't
    # what `assign_province_name()` expects -- no real source documents
    # a selection formula here anyway (that function's own docstring:
    # "no real source documents how the original engine avoided
    # collisions, since it never generated names at runtime at all").
    # Seeding from `rng.irand()` instead of an unseeded `random.Random()`
    # keeps `generate_new_game(PascalRandom(seed=N), ...)` fully
    # reproducible for a given `N`, matching every other RNG consumption
    # in this function.
    naming_rng = random.Random(rng.irand())
    for coord in game_state.provinces:
        assign_province_name(game_state, coord, naming_rng)

    # Phase 892: "create province armies and one extra mercenary band per
    # King" -- world_generation.province_population_order's own stage 6
    # names both halves as one stage; the province/army half above has
    # been real since Phase 358/797/799, but `worldgen/mercenary_band.py`
    # itself (Phase 363) was never wired in, since its own two caller-
    # supplied parameters -- what counts as a "compatible" recruit type,
    # and the fallback army type -- were never resolved (see this
    # module's own Phase 891 addendum below). Resolved here as a
    # documented interpretation, not a source-recovered rule (the source
    # itself never states either): a candidate coordinate's own recruit
    # type is "compatible" when the pipeline above already assigned that
    # coordinate's own `ProvinceState` a real recruit slot -- i.e. a
    # place the world-generation pass itself already decided could
    # locally muster a unit, checked at whichever of its own two slots is
    # populated; the fallback, per `mercenary_band.py`'s own docstring
    # already suggesting it, is `home_first_slot(king.race)` (already
    # exactly `BEST_ATYPE[king_race]`, Phase 358 -- reused directly
    # rather than importing a second name for the identical value). The
    # resulting band is placed at the King's own Home, uncommanded and
    # kingdomless (`kingdom_id=None`, this project's own established
    # "mercenary" convention -- see `GameState.mercenaries_at()`) -- the
    # source names no other coordinate for it, and every one of this
    # pipeline's own other per-King entities (companions, the King's own
    # initial armies) is likewise anchored at the King's Home.
    for king in kings:
        home_coord = home_coord_by_king[king.leader_id]

        def _compatible_recruit_type(coord: HexCoord) -> ArmyType | None:
            province = game_state.provinces.get(coord)
            if province is None:
                return None
            return province.recruit_type_1 if province.recruit_type_1 is not None else province.recruit_type_2

        band_type = find_mercenary_recruit_type(
            home_coord, bounds, _compatible_recruit_type, home_first_slot(king.race), rng
        )
        game_state.add_army(
            ArmyState(
                army_id=game_state.new_army_id(),
                kingdom_id=None,
                army_type=band_type,
                quality=INITIAL_ARMY_QUALITY,
                location=home_coord,
                commanded_by=None,
                movement_points=ARMY_TABLE[band_type].speed,
                # Bug fix, sourced directly from the user (2026-10-25):
                # this is the one genuinely sourced "mercenary" army per
                # King -- see `ArmyState.is_mercenary`'s own docstring.
                # Every *other* `kingdom_id=None` army created elsewhere
                # in this function (an ordinary unclaimed province's own
                # native garrison) is deliberately left at the default
                # `is_mercenary=False`.
                is_mercenary=True,
                race=MERCENARY_BAND_RACE_BY_TYPE.get(band_type),
            )
        )

    # Phase 429: which King's own kingdom owns each Home coordinate --
    # used below to seed that King Home's own 2 features as already
    # "detected" (Feature.discovered_by_kingdom, level 1: "?" -- riches
    # unknown) for their own kingdom, matching the same real Turn-0
    # reports Phase 428 already cited: each shows both Home features
    # with a "?" in the Special column, not "None at present".
    kingdom_id_by_home_coord = {
        coord: game_state.leaders[king.leader_id].kingdom_id for coord, king in king_by_coord.items()
    }

    placements = place_all_features(king_homes, king_count, grid, bounds, rng, gamevers=gamevers)
    cursor = initial_item_cursor(rng)
    for placement in placements:
        if feature_gets_item_slot(placement.feature_index):
            treasure = cursor_to_treasure(cursor)
            cursor = next_item_cursor(cursor)
        else:
            # Phase 430: `feature_gets_item_slot()` only ever says
            # *which* half of the 4-gold/4-item repeating pattern a
            # feature falls in (magic_item_placement.py's own docstring:
            # "the other half get gold") -- it never assigns the actual
            # gold-tier treasure. Phase 985: see `_draw_gold_hoard_tier()`'s
            # own docstring for the real-sample-calibrated weighting
            # (no longer a flat uniform 1/3 each).
            treasure = _draw_gold_hoard_tier(rng)

        magic_location = resolve_visible_location(
            placement.feature_type, placement.feature_index, placement.coord.x
        )
        magic_power = resolve_power(magic_location, placement.feature_index, placement.feature_type.value)

        discovered_by_kingdom: dict[int, int] = {}
        home_kingdom_id = kingdom_id_by_home_coord.get(placement.coord)
        if home_kingdom_id is not None:
            discovered_by_kingdom[home_kingdom_id] = 1

        game_state.add_feature(
            Feature(
                feature_id=game_state.new_feature_id(),
                coord=placement.coord,
                kind=placement.feature_type,
                guardian_monster=placement.monster,
                treasure=treasure,
                guardian_alignment=roll_monster_alignment(placement.monster, rng),
                magic_location=magic_location,
                magic_power=magic_power,
                discovered_by_kingdom=discovered_by_kingdom,
            )
        )

    return game_state
