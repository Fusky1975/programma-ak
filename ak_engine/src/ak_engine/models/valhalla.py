"""VALHALLA hero roster (Gate Angel [AdvancedAbility.GATE_ANGEL_SPELL],
Phase 196) -- the user-supplied source for the Valhalla visitor Gate
Angel's own confirmed effect draws from.

**Sourced verbatim from 5 user-supplied files** (``VALHALLA GOOD.txt``,
``VALHALLA DRUID.txt``, ``VALHALLA NEUTRAL.txt``, ``VALHALLA PAGAN.txt``,
``VALHALLA EVIL.txt``, one per ``turn/cast_execution.py
GATE_ANGEL_ELIGIBLE_ALIGNMENTS`` bucket), 137 named legendary heroes
total. Each source line-block gives, per hero: a name; the hero's own
*true* ``Alignment`` (frequently ``DIVINE``/``UNDEAD`` even inside the
``GOOD``/``EVIL`` bucket files -- confirms the user's own VALHALLA rule
text directly: "I re Non-Morti e Divini possono entrare nel Vahlalla
come Buoni o Malvagi, ma non ricevono visite dal Vahlalla" describes
which *bucket* a Divine/Undead hero's own legendary character joins,
not who can *receive* a visit -- see ``turn/cast_execution.py``'s own
"Phase 195 addendum" for the full distinction); a ``Temper``; a race
(its ``sex`` comes from the original ``*2.X2`` roster files, which carry it for every hero); a ``Race``; and two rows of 15 numbers each in the exact
column order ``Ta Ma Na Ar Me Wh Ne El Ps Il Dr Th Ex Sp Sa`` --
confirmed to match ``models/enums.py Ability``'s own declared member
order exactly (``TACTICAL, MARCH, NAVAL, ARCHERY, MELEE, WHITE,
NECROMANCY, ELEMENTAL, PSYCHIC, ILLUSION, DRUID, THIEF, EXPLORER, SPY,
SAGE``) -- row 1 is each ability's current skill level, row 2 its
aptitude, interleaved directly into ``SkillTable.raw_values`` the same
``(skill, aptitude)`` pair format Phase 21 already resolved. Finally,
an ``Oggetto:`` line names the hero's own fixed, always-the-same magic
item ("Re Artù avrà sempre Excalibur" -- confirmed directly: the GOOD
file's own "Arthur" entry carries "Sword Excalibur").

**Two source typos, corrected to their obvious intent, not silently
dropped**: the GOOD file's "Kurator" has ``Temp: Breve`` (a typo for
"Brave" -- every other ``Temper`` value in this 137-hero corpus reads
cleanly); the EVIL file's Marius/Severius/Dietrich all read ``Race:
Humam`` (a typo for "Human").

**``fixed_item`` resolution against ``models/treasure.py``'s own
``TREASURE_NAME``**: all 63 distinct item names transcribed here now
resolve, either directly, via an obvious wording variant already
present in this corpus (e.g. "Sword Excalibur" -> ``LEADERSHIP_HUMAN``'s
own "Excalibur", "The True Cross" -> ``AMULET_ANTI_NECROMANCY``'s own
"True Cross", "Quaagoth's Portable Laboratory" -> ``ABILITY_SAGE``'s own
"Portable Laboratory of Qua'al Naggoth"), or via three items the user
confirmed directly once this project flagged them as unresolved:
**"Feather of the Great Eagle" filled ``MONSTER_AID_EAGLE``'s own
``TREASURE_NAME`` gap (Phase 196)**, **"Horn of Neptune" (Gelenor,
PAGAN) filled ``MONSTER_AID_WHALE``'s own gap (Phase 197)**, and
**"Hannibal's Grimoire" (Xerxes, PAGAN) filled ``BOOK_TACTICAL``'s own
gap (Phase 198)** -- see ``models/treasure.py``'s own docstring
addenda for each item's sourcing. No hero's own item is left
unresolved anymore.

**No new ``LeaderState`` is spawned by this module itself** -- see
``turn/valhalla_execution.py finalize_gate_angel_visit()`` for the
actual hero-synthesis consumer. **Phase 650 correction, kept for the
record**: an earlier version of this note called the ``turn_
processor.py`` integration "a future... not yet wired" -- stale even
when this correction was written: ``turn_processor.py`` has called
``finalize_gate_angel_visit()`` once per turn since Phase 199 (see that
module's own "GATE ANGEL / VALHALLA VISIT" section).

**Phase 551**'s reserve list (heroes found in the game data with neither
their item nor their true Alignment, so never able to visit) was deleted
on the user's ruling of 2026-12-24.

**Phase 560 -- the real roster is a 178-slot array, not 164 unique
heroes.** A second, independently-generated catalog of the same
underlying data (the user's own ``AKGEN_complete_name_lists.md``,
audited this phase) lists every one of the real ``GOOD2.X2``/
``DRUIDIC2.X2``/``NEUTRAL2.X2``/``PAGAN2.X2``/``EVIL2.X2`` roster
files' own raw entries by source index: 43/25/46/30/34 (178 total),
not the 32/23/34/21/27 (137) this module's own narrative-sourced
``VALHALLA_ROSTER`` had, nor the 164 unique names Phase 551 landed on
after its own by-name extraction. Cross-checked programmatically
against ``AKGEN_name_catalogs.json.txt valhalla_hero_rosters.rosters``
(the same JSON Phase 551 already used, which turns out to already
carry every one of the 178 raw records -- Phase 551 just deduplicated
by display name when it built its reserve list, losing
the real slot count): every single one of the 178 raw entries' own
*name* (case-normalized) already matched a name already present in
``VALHALLA_ROSTER`` or that reserve list -- there are no
further hitherto-unseen hero identities to add. What was missing is
that **13 already-confirmed names occupy more than one real slot**
(``Winner`` x3 and ``Kalko``/``Swk`` x2 each in Good; ``Fire`` x2 in
Druidic; ``La-La`` x3 and ``Rogvold``/``Skilza`` x2 each in Neutral;
``Mary``/``Lancelot`` x2 each in Pagan; ``Skilza`` x3 in Evil), plus
one already-unconfirmed name (``Artur``, Neutral) occupying 2 slots --
confirmed by direct byte comparison of a sample duplicate's own
``skills_raw`` (two of ``Winner``'s three raw Good entries are
byte-identical; the third differs slightly, and ``Arthur``'s own
single raw entry differs from this module's narrative-sourced version
by exactly one point of Sage aptitude -- both patterns consistent with
real players independently reusing a common nickname, or the same
character's stats drifting slightly between whatever moment each
source document captured them, not a data error either way). This
matters because ``turn/valhalla_execution.py
_select_visitor_template()``'s own turn-6-onward selection picks a
**slot index** uniformly (``n = len(roster)``) -- a name occupying 3
real slots is 3x as likely to actually visit as one occupying 1,
information the deduplicated 137-hero list couldn't represent. Fixed
by repeating each affected hero's own already-fully-sourced
``ValhallaHero`` entry the correct additional number of times (never
touching each alignment's own final list entry -- SS386's own confirmed
"turns 1-5 always pick the last record" default must stay put), rather
than inventing new stat blocks: ``VALHALLA_ROSTER`` grows from 137 to
150 (32->36 Good, 23->24 Druidic, 34->38 Neutral, 21->23 Pagan, 27->29
Evil).
"""

from __future__ import annotations

from dataclasses import dataclass

from ak_engine.models.alignment import Alignment
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.race import Race
from ak_engine.models.sex import Sex
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import Treasure

# The Valhalla visitor's own leader id is always this fixed value
# ("Il numero d'ordine del visitatore dal Vahlalla sara' sempre #199"),
# never allocated via GameState.new_army_id()-style monotonic counting
# the way every other leader in this project is.
VALHALLA_VISITOR_LEADER_ID = 199


@dataclass(slots=True)
class ValhallaHero:
    name: str
    true_alignment: Alignment
    temper: Temper
    race: Race
    skills: SkillTable
    fixed_item: Treasure | None  # None for the 2 unresolved items -- see module docstring
    fixed_item_name: str  # raw "Oggetto:" source text, always populated
    sex: Sex = Sex.MALE  # the F/M of the original GOOD2.X2 ... EVIL2.X2 record


def _valhalla_stay_phase_count(active_turn: int) -> int:
    """Phase 546 -- ``VALHALLA.txt``'s own escalating action table,
    quoted in full: "Nei turni 1 e 2, i visitatori dal Vahlalla hanno
    diritto ad una sola azione e questa facolta' aumenta al ritmo di una
    azione ogni due turni. Quindi, due azioni [...] se il Vahlalla
    arriva nei turni 3-4. Tre azioni nei turni 5-6, quattro azioni nei
    turni 7-8, cinque nei turni dal 9 in poi."

    A real ``ActionPlan`` already has exactly 5 phases (P0-P4) within
    *one* game turn (``models/plan.py``/``turn/plan_dispatch.py run_
    leader_plan()``), and the table's own cap tops out at exactly 5 --
    confirmed (via the user's own explicit choice) to describe how many
    of the visitor's 5 phases in their *one* active turn may carry a
    real order, not a multi-turn stay. See ``turn/valhalla_execution.py
    finalize_gate_angel_visit()``'s own Phase 546 addendum for how
    ``active_turn`` itself is derived.
    """

    if active_turn <= 2:
        return 1
    if active_turn <= 4:
        return 2
    if active_turn <= 6:
        return 3
    if active_turn <= 8:
        return 4
    return 5


# Keyed by the VALHALLA bucket (turn/cast_execution.py's own
# GATE_ANGEL_ELIGIBLE_ALIGNMENTS) a hero appears under -- not necessarily
# the hero's own `true_alignment` (see module docstring).
VALHALLA_ROSTER: dict[Alignment, tuple[ValhallaHero, ...]] = {
    Alignment.GOOD: (
        ValhallaHero(
            name="Basil",
            true_alignment=Alignment.DIVINE,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 2, 2, 0, 2, 1, 3, 1, 3, 6, 6, 0, 0, 5, 4, 2, 2, 1, 2, 2, 2, 0, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.WEAPON_2,
            fixed_item_name="Shadow Sword",
            sex=Sex.FEMALE,
        ),
        # Phase 560: "Winner" occupies 3 real raw slots (source indices
        # 1/3/5 in GOOD2.X2), not 1 -- repeated verbatim below rather
        # than deduplicated, so turn/valhalla_execution.py
        # _select_visitor_template()'s own by-index selection weighs it
        # correctly. See this module's own Phase 560 docstring note for
        # the full account (applies to every other repeated block in
        # this file too).
        ValhallaHero(
            name="Winner",
            true_alignment=Alignment.DIVINE,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 2, 2, 4, 0, 2, 1, 3, 3, 3, 7, 6, 0, 0, 2, 2, 1, 2, 0, 2, 2, 2, 0, 2, 0, 2, 0, 2, 3, 3]),
            fixed_item=Treasure.AMULET_ANTI_NECROMANCY,
            fixed_item_name="The True Cross",
        ),
        ValhallaHero(
            name="Winner",
            true_alignment=Alignment.DIVINE,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 2, 2, 4, 0, 2, 1, 3, 3, 3, 7, 6, 0, 0, 2, 2, 1, 2, 0, 2, 2, 2, 0, 2, 0, 2, 0, 2, 3, 3]),
            fixed_item=Treasure.AMULET_ANTI_NECROMANCY,
            fixed_item_name="The True Cross",
        ),
        ValhallaHero(
            name="Winner",
            true_alignment=Alignment.DIVINE,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 2, 2, 4, 0, 2, 1, 3, 3, 3, 7, 6, 0, 0, 2, 2, 1, 2, 0, 2, 2, 2, 0, 2, 0, 2, 0, 2, 3, 3]),
            fixed_item=Treasure.AMULET_ANTI_NECROMANCY,
            fixed_item_name="The True Cross",
        ),
        ValhallaHero(
            name="Kalko",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 4, 3, 4, 0, 2, 1, 3, 3, 3, 2, 4, 0, 2, 0, 2, 2, 2, 0, 2, 1, 2, 0, 2, 0, 2, 1, 2, 2, 5]),
            fixed_item=Treasure.WAND_ORATORY,
            fixed_item_name="Silver Horn of Oratory",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Kalko",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 4, 3, 4, 0, 2, 1, 3, 3, 3, 2, 4, 0, 2, 0, 2, 2, 2, 0, 2, 1, 2, 0, 2, 0, 2, 1, 2, 2, 5]),
            fixed_item=Treasure.WAND_ORATORY,
            fixed_item_name="Silver Horn of Oratory",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Kurator",
            true_alignment=Alignment.DIVINE,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 4, 2, 4, 0, 2, 3, 3, 1, 3, 7, 6, 0, 0, 0, 2, 0, 2, 0, 2, 3, 2, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.WAND_CLAIRVOYANCE,
            fixed_item_name="Crystal of Seeing",
        ),
        ValhallaHero(
            name="Alex",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 2, 3, 4, 1, 2, 2, 3, 3, 3, 7, 7, 0, 2, 5, 4, 0, 2, 0, 2, 2, 2, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.ABILITY_NECROMANCY,
            fixed_item_name="Amulet of Orgoth",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Mactep",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 3, 3, 4, 0, 2, 1, 3, 3, 3, 8, 7, 5, 4, 6, 5, 3, 2, 6, 6, 1, 2, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.WAND_KILL_ENEMY,
            fixed_item_name="Needles of the Black Mage",
        ),
        ValhallaHero(
            name="Santa",
            true_alignment=Alignment.DIVINE,
            temper=Temper.CAUTIOUS,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[2, 4, 0, 2, 0, 2, 1, 3, 1, 3, 3, 5, 0, 0, 0, 2, 0, 2, 0, 2, 0, 2, 0, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_SAGE,
            fixed_item_name="Quaagoth's Portable Laboratory",
        ),
        ValhallaHero(
            name="Nataniel",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 2, 3, 4, 0, 2, 1, 3, 6, 3, 8, 6, 4, 2, 8, 7, 4, 2, 5, 2, 2, 2, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.BOOK_SAGE,
            fixed_item_name="Library of Science",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Bouh",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.ORCISH,
            skills=SkillTable(raw_values=[4, 3, 3, 4, 0, 2, 1, 3, 2, 3, 5, 5, 3, 2, 2, 2, 2, 2, 0, 2, 3, 3, 0, 2, 0, 2, 1, 2, 3, 5]),
            fixed_item=Treasure.WAND_FIREBALL,
            fixed_item_name="Wand of Fire",
        ),
        ValhallaHero(
            name="Delirium",
            true_alignment=Alignment.DIVINE,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 4, 2, 4, 0, 2, 2, 3, 1, 3, 7, 6, 0, 0, 0, 2, 0, 2, 0, 2, 1, 2, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.WAND_HOLY_SYMBOL,
            fixed_item_name="Golden Cross",
        ),
        ValhallaHero(
            name="Endriel",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 4, 3, 4, 0, 2, 1, 3, 4, 3, 9, 7, 2, 2, 2, 2, 3, 2, 2, 2, 2, 3, 2, 2, 0, 2, 1, 2, 1, 5]),
            fixed_item=Treasure.WAND_CHARM,
            fixed_item_name="Cologne of Charming",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Iosif",
            true_alignment=Alignment.GOOD,
            temper=Temper.BERSERK,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[6, 6, 4, 3, 1, 2, 5, 4, 4, 3, 5, 5, 0, 2, 3, 2, 0, 2, 0, 2, 3, 3, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.WAND_PLAGUE,
            fixed_item_name="Obsidian Vermin",
        ),
        ValhallaHero(
            name="Lyvra",
            true_alignment=Alignment.GOOD,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 3, 3, 3, 1, 2, 2, 3, 3, 5, 6, 5, 2, 2, 2, 2, 2, 2, 0, 2, 2, 2, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.ABILITY_EXPLORER,
            fixed_item_name="Crystal of Direction",
        ),
        ValhallaHero(
            name="Xela",
            true_alignment=Alignment.DIVINE,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[0, 2, 3, 4, 0, 2, 1, 3, 5, 4, 8, 7, 0, 0, 0, 2, 0, 2, 0, 2, 0, 2, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.WAND_BLESS,
            fixed_item_name="Tome of Blessings",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Endriel",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 2, 2, 4, 0, 2, 4, 4, 5, 4, 8, 8, 0, 2, 0, 2, 6, 5, 0, 2, 0, 2, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.WAND_RESURRECTION,
            fixed_item_name="Rod of Resurrection",
        ),
        ValhallaHero(
            name="John",
            true_alignment=Alignment.GOOD,
            temper=Temper.BERSERK,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[5, 3, 3, 4, 0, 2, 4, 3, 1, 3, 6, 6, 2, 2, 3, 2, 5, 6, 2, 2, 2, 2, 0, 2, 0, 2, 1, 2, 1, 5]),
            fixed_item=Treasure.ABILITY_WHITE,
            fixed_item_name="Holy Grail",
        ),
        ValhallaHero(
            name="Rumata",
            true_alignment=Alignment.DIVINE,
            temper=Temper.BERSERK,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[1, 2, 2, 2, 0, 2, 3, 3, 2, 3, 6, 6, 0, 0, 2, 2, 5, 4, 2, 2, 5, 3, 0, 2, 3, 2, 1, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_ARCHERY,
            fixed_item_name="Longbow of Accuracy",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Alf",
            true_alignment=Alignment.GOOD,
            temper=Temper.BERSERK,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[5, 4, 3, 2, 0, 2, 3, 4, 5, 5, 7, 6, 2, 2, 0, 2, 0, 2, 0, 2, 1, 2, 0, 2, 1, 3, 1, 2, 3, 5]),
            fixed_item=Treasure.AMULET_ANTI_WHITE,
            fixed_item_name="Shrunken-Head Amulet",
        ),
        ValhallaHero(
            name="Delvin",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 4, 4, 5, 0, 2, 2, 3, 2, 3, 7, 8, 0, 2, 0, 2, 0, 2, 0, 2, 0, 2, 0, 2, 1, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.ABILITY_ELEMENTAL,
            fixed_item_name="Crucible of Elements",
        ),
        ValhallaHero(
            name="Swk",
            true_alignment=Alignment.DIVINE,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 2, 1, 2, 0, 2, 1, 3, 6, 5, 9, 8, 0, 0, 1, 2, 0, 2, 2, 2, 2, 2, 1, 3, 1, 2, 1, 2, 1, 3]),
            fixed_item=Treasure.BOOK_SPY,
            fixed_item_name="Manual of Spying",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Swk",
            true_alignment=Alignment.DIVINE,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 2, 1, 2, 0, 2, 1, 3, 6, 5, 9, 8, 0, 0, 1, 2, 0, 2, 2, 2, 2, 2, 1, 3, 1, 2, 1, 2, 1, 3]),
            fixed_item=Treasure.BOOK_SPY,
            fixed_item_name="Manual of Spying",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Mike",
            true_alignment=Alignment.GOOD,
            temper=Temper.BERSERK,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[5, 4, 2, 3, 0, 2, 6, 5, 4, 3, 7, 6, 0, 0, 1, 2, 4, 5, 2, 2, 2, 2, 0, 2, 1, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.LEADERSHIP_DWARVEN,
            fixed_item_name="Axe of the Dwarven Lords",
        ),
        ValhallaHero(
            name="Arthur",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 4, 2, 4, 1, 3, 1, 3, 3, 4, 1, 3, 0, 2, 0, 2, 0, 2, 0, 2, 1, 3, 0, 2, 1, 3, 0, 2, 2, 5]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="Nouvelle",
            true_alignment=Alignment.GOOD,
            temper=Temper.BERSERK,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[3, 2, 2, 2, 2, 2, 1, 3, 2, 3, 1, 4, 1, 2, 0, 2, 3, 4, 0, 2, 3, 3, 0, 2, 1, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.WEAPON_5,
            fixed_item_name="Invisible Sword",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Scipio",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 6, 2, 4, 2, 2, 1, 3, 1, 3, 1, 4, 0, 2, 3, 2, 1, 2, 0, 2, 3, 3, 1, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.ABILITY_THIEF,
            fixed_item_name="Cloak of Stealth",
        ),
        ValhallaHero(
            name="Balin",
            true_alignment=Alignment.GOOD,
            temper=Temper.CAUTIOUS,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[3, 2, 2, 2, 2, 3, 1, 3, 1, 3, 4, 4, 3, 4, 4, 3, 1, 2, 0, 2, 4, 4, 0, 2, 1, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.WAND_SKELETAL_ARMY,
            fixed_item_name="Horn of Ghastly Revenge",
        ),
        ValhallaHero(
            name="Ambrosius",
            true_alignment=Alignment.GOOD,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[6, 5, 4, 5, 0, 3, 1, 3, 4, 3, 0, 4, 0, 2, 2, 2, 2, 2, 0, 2, 3, 3, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.WAND_PSYCHIC_BLAST,
            fixed_item_name="Antennae of Psychic Blasting",
        ),
        ValhallaHero(
            name="Gambit",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 3, 3, 3, 0, 2, 1, 3, 3, 3, 5, 4, 4, 6, 4, 3, 2, 4, 3, 2, 2, 2, 0, 2, 2, 2, 1, 2, 1, 5]),
            fixed_item=Treasure.ABILITY_ILLUSION,
            fixed_item_name="Spectral Crystal",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Felix",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 3, 4, 3, 0, 2, 1, 3, 1, 3, 4, 4, 3, 2, 5, 4, 3, 3, 2, 2, 2, 2, 0, 2, 0, 2, 0, 2, 1, 5]),
            fixed_item=Treasure.WAND_SKELETAL_ARMY,
            fixed_item_name="Horn of Ghastly Revenge",
        ),
        ValhallaHero(
            name="Tornedain",
            true_alignment=Alignment.GOOD,
            temper=Temper.BERSERK,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[3, 3, 3, 2, 0, 2, 1, 3, 3, 3, 4, 4, 0, 2, 0, 2, 1, 3, 2, 2, 2, 3, 0, 2, 0, 2, 1, 2, 1, 5]),
            fixed_item=Treasure.AMULET_ANTI_PSYCHIC,
            fixed_item_name="Helm of Psychic Dampening",
        ),
        ValhallaHero(
            name="Mazinga",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 4, 4, 3, 0, 2, 1, 3, 5, 3, 5, 5, 1, 2, 4, 2, 4, 4, 1, 2, 1, 2, 0, 2, 1, 2, 1, 2, 1, 5]),
            fixed_item=Treasure.WAND_EARTHQUAKE,
            fixed_item_name="Stone of Shaking",
        ),
        ValhallaHero(
            name="Balgran",
            true_alignment=Alignment.GOOD,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[2, 2, 4, 4, 0, 2, 2, 3, 3, 3, 6, 7, 3, 3, 3, 3, 0, 2, 5, 2, 2, 2, 0, 2, 0, 2, 0, 2, 2, 5]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="Quintilian",
            true_alignment=Alignment.GOOD,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 4, 5, 5, 0, 2, 2, 3, 3, 3, 0, 4, 0, 2, 0, 2, 4, 3, 0, 2, 4, 4, 0, 2, 1, 2, 0, 2, 2, 5]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
    ),
    Alignment.DRUID: (
        ValhallaHero(
            name="Labutin",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[4, 3, 2, 3, 0, 2, 1, 3, 3, 3, 4, 2, 3, 3, 6, 6, 4, 5, 0, 2, 1, 5, 0, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.WAND_ORATORY,
            fixed_item_name="Silver Horn of Oratory",
        ),
        ValhallaHero(
            name="Smolit",
            true_alignment=Alignment.DRUID,
            temper=Temper.COWARDLY,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[5, 5, 4, 4, 0, 2, 1, 3, 1, 3, 0, 2, 0, 2, 2, 2, 4, 5, 2, 2, 3, 4, 0, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_ARCHERY,
            fixed_item_name="Longbow of Accuracy",
        ),
        ValhallaHero(
            name="Tommy",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[4, 4, 2, 2, 0, 2, 1, 3, 1, 3, 0, 2, 0, 2, 4, 3, 0, 4, 2, 2, 2, 5, 0, 2, 0, 2, 0, 2, 2, 3]),
            fixed_item=Treasure.ABILITY_SPY,
            fixed_item_name="X-Ray Spyglass",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Fantir",
            true_alignment=Alignment.DRUID,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 3, 4, 5, 0, 2, 1, 3, 2, 3, 1, 2, 4, 3, 0, 2, 2, 5, 0, 2, 2, 4, 0, 2, 1, 3, 0, 2, 3, 3]),
            fixed_item=Treasure.WAND_ORATORY,
            fixed_item_name="Silver Horn of Oratory",
        ),
        ValhallaHero(
            name="Fire",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 2, 3, 1, 3, 3, 3, 3, 3, 5, 4, 3, 2, 3, 2, 4, 4, 0, 2, 3, 4, 2, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="Fire",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 2, 3, 1, 3, 3, 3, 3, 3, 5, 4, 3, 2, 3, 2, 4, 4, 0, 2, 3, 4, 2, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="Phoenix",
            true_alignment=Alignment.DRUID,
            temper=Temper.CAUTIOUS,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[4, 2, 4, 4, 1, 2, 1, 3, 2, 3, 0, 2, 3, 4, 0, 2, 1, 4, 0, 2, 2, 4, 0, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_ELVEN,
            fixed_item_name="Bow of the Elven Kings",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Gandalf",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[0, 2, 0, 2, 0, 2, 1, 3, 3, 3, 5, 5, 2, 2, 2, 2, 5, 6, 2, 2, 4, 4, 0, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.WEAPON_2,
            fixed_item_name="Shadow Sword",
        ),
        ValhallaHero(
            name="Tnstfl",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[2, 2, 5, 4, 0, 2, 2, 3, 2, 3, 4, 4, 2, 3, 3, 2, 3, 4, 2, 2, 5, 4, 1, 2, 2, 2, 0, 2, 3, 3]),
            fixed_item=Treasure.BOOK_PSYCHIC,
            fixed_item_name="Codex of Mental Prowess",
        ),
        ValhallaHero(
            name="Fezbin",
            true_alignment=Alignment.DRUID,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[0, 2, 0, 2, 2, 3, 3, 3, 3, 4, 3, 4, 3, 2, 2, 4, 4, 3, 4, 2, 2, 4, 1, 2, 0, 2, 0, 2, 2, 3]),
            fixed_item=Treasure.WEAPON_2,
            fixed_item_name="Shadow Sword",
        ),
        ValhallaHero(
            name="Richard",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 3, 2, 2, 3, 4, 3, 5, 5, 8, 6, 2, 2, 5, 4, 4, 5, 2, 2, 2, 4, 2, 2, 0, 2, 0, 2, 2, 3]),
            fixed_item=Treasure.AMULET_ANTI_ELEMENTAL,
            fixed_item_name="Golden Orb of Elemental Stability",
        ),
        ValhallaHero(
            name="Viridovix",
            true_alignment=Alignment.DRUID,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 4, 5, 0, 2, 2, 3, 4, 4, 4, 4, 2, 2, 0, 2, 0, 4, 0, 2, 5, 4, 0, 2, 2, 2, 1, 2, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_ORCISH,
            fixed_item_name="Scimitar of Orc Mastery",
        ),
        ValhallaHero(
            name="Quagga",
            true_alignment=Alignment.DRUID,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 1, 2, 2, 2, 4, 4, 2, 3, 3, 3, 3, 3, 2, 3, 3, 3, 4, 4, 3, 3, 0, 2, 1, 3, 1, 4, 1, 3]),
            fixed_item=Treasure.WEAPON_4,
            fixed_item_name="Psychic Flail",
        ),
        ValhallaHero(
            name="Alexander",
            true_alignment=Alignment.DRUID,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[0, 2, 0, 2, 0, 2, 2, 3, 1, 3, 4, 4, 2, 2, 1, 2, 5, 5, 2, 2, 1, 5, 0, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.BOOK_NECROMANCY,
            fixed_item_name="Necronomicon",
        ),
        ValhallaHero(
            name="Xerxes",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 2, 5, 3, 3, 3, 1, 3, 2, 3, 5, 4, 0, 2, 3, 3, 1, 4, 3, 2, 3, 5, 0, 2, 1, 3, 0, 2, 1, 3]),
            fixed_item=Treasure.WAND_ILLUS_TERRAIN,
            fixed_item_name="Projector of Scenic Illusions",
        ),
        ValhallaHero(
            name="Dredd",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[3, 3, 2, 2, 5, 5, 1, 3, 2, 3, 0, 2, 0, 2, 4, 4, 4, 4, 1, 2, 6, 5, 0, 2, 3, 3, 2, 2, 1, 3]),
            fixed_item=Treasure.WAND_HAND_OF_DEATH,
            fixed_item_name="Glove of Death",
        ),
        ValhallaHero(
            name="Casanova",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[4, 3, 6, 5, 1, 2, 3, 3, 1, 3, 3, 2, 0, 2, 1, 2, 3, 5, 0, 2, 4, 5, 1, 2, 2, 2, 2, 2, 2, 3]),
            fixed_item=Treasure.WAND_INVISIBILITY,
            fixed_item_name="Ring of Invisibility",
        ),
        ValhallaHero(
            name="Eugene",
            true_alignment=Alignment.DRUID,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 2, 2, 0, 2, 1, 3, 6, 5, 5, 2, 2, 2, 3, 2, 5, 5, 3, 2, 0, 4, 0, 2, 0, 2, 1, 3, 2, 4]),
            fixed_item=Treasure.ABILITY_MELEE,
            fixed_item_name="Bracelets of Swordsmanship",
        ),
        ValhallaHero(
            name="Bruenor",
            true_alignment=Alignment.DRUID,
            temper=Temper.BERSERK,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[3, 3, 3, 3, 1, 2, 3, 3, 1, 3, 0, 2, 1, 2, 0, 2, 3, 5, 2, 2, 4, 5, 0, 2, 0, 2, 0, 2, 2, 3]),
            fixed_item=Treasure.ABILITY_ARCHERY,
            fixed_item_name="Longbow of Accuracy",
        ),
        ValhallaHero(
            name="Nixie",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[2, 2, 1, 2, 5, 3, 1, 3, 2, 3, 4, 4, 0, 2, 0, 2, 3, 4, 0, 2, 4, 4, 0, 2, 1, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.WAND_ILLUS_TERRAIN,
            fixed_item_name="Projector of Scenic Illusions",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Nephiritie",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[1, 2, 2, 3, 9, 6, 2, 3, 3, 3, 3, 3, 4, 2, 2, 2, 4, 4, 0, 2, 2, 5, 1, 2, 1, 2, 0, 2, 2, 4]),
            fixed_item=Treasure.WAND_KILL_ENEMY,
            fixed_item_name="Needles of the Black Mage",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Gil-galad",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[6, 5, 5, 5, 3, 2, 1, 3, 3, 3, 0, 2, 2, 2, 0, 2, 5, 6, 1, 2, 3, 5, 1, 2, 2, 2, 0, 2, 1, 4]),
            fixed_item=Treasure.AMULET_ANTI_ILLUSION,
            fixed_item_name="Crystal of True Seeing",
        ),
        ValhallaHero(
            name="Bo",
            true_alignment=Alignment.DRUID,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 3, 4, 2, 1, 2, 5, 3, 2, 3, 5, 6, 1, 2, 5, 4, 5, 5, 1, 2, 2, 5, 1, 2, 1, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.BOOK_MELEE,
            fixed_item_name="Handbook of Swordsmanship",
        ),
        # User ruling 2026-12-24: Gilgamesh closes the Druid list (Bo did in the original), so he is the visitor of the
        # first two turns.
        ValhallaHero(
            name="Gilgamesh",
            true_alignment=Alignment.DRUID,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 4, 1, 3, 1, 3, 1, 3, 3, 4, 3, 4, 2, 4, 0, 2, 1, 3, 0, 2, 2, 4, 0, 2, 1, 3, 0, 2, 1, 3]),
            fixed_item=Treasure.WEAPON_4,
            fixed_item_name="Psychic Flail",
        ),
    ),
    Alignment.NEUTRAL: (
        ValhallaHero(
            name="La-La",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 5, 3, 3, 3, 3, 3, 4, 3, 3, 4, 4, 1, 2, 4, 3, 3, 2, 3, 4, 2, 3, 0, 2, 1, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="La-La",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 5, 3, 3, 3, 3, 3, 4, 3, 3, 4, 4, 1, 2, 4, 3, 3, 2, 3, 4, 2, 3, 0, 2, 1, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="La-La",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 5, 3, 3, 3, 3, 3, 4, 3, 3, 4, 4, 1, 2, 4, 3, 3, 2, 3, 4, 2, 3, 0, 2, 1, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="Dubrava",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 4, 6, 4, 2, 3, 1, 3, 3, 3, 4, 4, 5, 4, 3, 2, 0, 2, 1, 4, 4, 3, 0, 2, 1, 3, 0, 4, 1, 3]),
            fixed_item=Treasure.AMULET_ANTI_PSYCHIC,
            fixed_item_name="Helm of Psychic Dampening",
        ),
        ValhallaHero(
            name="Otto",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[4, 2, 3, 2, 3, 2, 2, 3, 2, 3, 0, 2, 0, 2, 1, 2, 4, 4, 0, 4, 4, 4, 0, 2, 1, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.MONSTER_AID_EAGLE,
            fixed_item_name="Feather of the Great Eagle",
        ),
        ValhallaHero(
            name="Alex",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 3, 2, 3, 1, 3, 3, 3, 2, 3, 0, 2, 0, 2, 0, 2, 0, 2, 2, 4, 3, 3, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_ELVEN,
            fixed_item_name="Bow of the Elven Kings",
        ),
        ValhallaHero(
            name="Rogvold",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.CAUTIOUS,
            race=Race.ORCISH,
            skills=SkillTable(raw_values=[7, 5, 2, 2, 0, 2, 3, 5, 3, 3, 3, 3, 0, 2, 0, 2, 9, 7, 0, 4, 3, 2, 0, 2, 1, 3, 0, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_ORCISH,
            fixed_item_name="Scimitar of Orc Mastery",
        ),
        ValhallaHero(
            name="Rogvold",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.CAUTIOUS,
            race=Race.ORCISH,
            skills=SkillTable(raw_values=[7, 5, 2, 2, 0, 2, 3, 5, 3, 3, 3, 3, 0, 2, 0, 2, 9, 7, 0, 4, 3, 2, 0, 2, 1, 3, 0, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_ORCISH,
            fixed_item_name="Scimitar of Orc Mastery",
        ),
        ValhallaHero(
            name="Ioan",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.COWARDLY,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[6, 5, 5, 5, 1, 2, 1, 3, 1, 3, 2, 2, 2, 2, 1, 2, 0, 2, 0, 4, 3, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.ABILITY_MARCH,
            fixed_item_name="Magical Register of March Orders",
        ),
        ValhallaHero(
            name="Skilza",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[0, 2, 1, 2, 0, 2, 3, 3, 2, 3, 3, 2, 0, 2, 3, 3, 6, 5, 4, 5, 2, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.BOOK_WHITE,
            fixed_item_name="Scriptures of Holy Thoughts",
        ),
        ValhallaHero(
            name="Skilza",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[0, 2, 1, 2, 0, 2, 3, 3, 2, 3, 3, 2, 0, 2, 3, 3, 6, 5, 4, 5, 2, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.BOOK_WHITE,
            fixed_item_name="Scriptures of Holy Thoughts",
        ),
        ValhallaHero(
            name="Gvidon",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.COWARDLY,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[6, 6, 2, 4, 0, 2, 1, 3, 1, 3, 0, 2, 0, 2, 3, 3, 0, 2, 0, 4, 1, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.WAND_FLOOD,
            fixed_item_name="Feathers of Rain-Dancing",
        ),
        ValhallaHero(
            name="Goat",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 5, 4, 4, 0, 2, 4, 4, 5, 4, 7, 7, 9, 6, 6, 4, 4, 3, 5, 5, 2, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.WAND_PSYCHIC_BLAST,
            fixed_item_name="Antennae of Psychic Blasting",
        ),
        ValhallaHero(
            name="Fess",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 1, 2, 0, 2, 2, 2, 3, 2, 3, 5, 5, 4, 5, 4, 3, 3, 5, 5, 1, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.BOOK_MARCH,
            fixed_item_name="Manual of Speedy Marches",
        ),
        ValhallaHero(
            name="Metepompop",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.ORCISH,
            skills=SkillTable(raw_values=[4, 4, 7, 6, 0, 2, 1, 3, 1, 3, 0, 2, 0, 2, 0, 2, 0, 2, 0, 4, 1, 3, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_ELVEN,
            fixed_item_name="Bow of the Elven Kings",
        ),
        ValhallaHero(
            name="Kida",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[5, 4, 2, 4, 0, 2, 1, 3, 3, 3, 0, 2, 0, 2, 3, 2, 2, 2, 6, 5, 1, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_ELVEN,
            fixed_item_name="Bow of the Elven Kings",
        ),
        ValhallaHero(
            name="Neo",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[6, 5, 2, 4, 0, 2, 1, 3, 1, 3, 0, 2, 0, 2, 0, 2, 0, 2, 3, 4, 1, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.ABILITY_SAGE,
            fixed_item_name="Quaagoth's Portable Laboratory",
        ),
        ValhallaHero(
            name="Minder",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.CAUTIOUS,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[5, 4, 4, 4, 0, 2, 1, 3, 1, 3, 0, 2, 0, 2, 2, 2, 0, 2, 5, 5, 2, 3, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.ABILITY_TACTICAL,
            fixed_item_name="Standard of Command",
        ),
        ValhallaHero(
            name="July",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[3, 2, 2, 2, 0, 2, 3, 4, 3, 4, 4, 3, 1, 2, 2, 2, 2, 2, 0, 4, 2, 2, 0, 2, 0, 2, 0, 4, 2, 4]),
            fixed_item=Treasure.WAND_HIDE_FEATURE,
            fixed_item_name="Dome of Opacity",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Rumata",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[0, 2, 2, 2, 0, 2, 5, 3, 5, 5, 3, 3, 3, 2, 7, 5, 4, 4, 4, 5, 1, 2, 0, 2, 1, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.WEAPON_1,
            fixed_item_name="Holy Sword",
        ),
        ValhallaHero(
            name="Hassan",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.COWARDLY,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[6, 5, 4, 4, 0, 2, 2, 3, 1, 3, 2, 2, 0, 2, 0, 2, 0, 2, 6, 5, 3, 2, 0, 2, 2, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.WAND_ILLUS_ARMIES,
            fixed_item_name="Reflector of Armies",
        ),
        ValhallaHero(
            name="Wilco",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 5, 5, 0, 2, 2, 3, 3, 3, 4, 5, 0, 2, 2, 2, 0, 2, 4, 4, 3, 2, 0, 2, 0, 2, 1, 4, 1, 3]),
            fixed_item=Treasure.AMULET_ANTI_PSYCHIC,
            fixed_item_name="Helm of Psychic Dampening",
        ),
        ValhallaHero(
            name="Durin",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[2, 2, 2, 2, 0, 2, 1, 3, 3, 5, 3, 2, 0, 2, 0, 2, 3, 4, 1, 4, 1, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="Alcore",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 3, 3, 3, 0, 2, 3, 3, 2, 3, 2, 2, 3, 2, 2, 2, 5, 5, 2, 4, 4, 3, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.BOOK_MELEE,
            fixed_item_name="Handbook of Swordsmanship",
        ),
        ValhallaHero(
            name="Alazar",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 2, 4, 0, 2, 1, 3, 4, 5, 6, 5, 3, 2, 2, 2, 3, 3, 4, 4, 2, 3, 1, 2, 0, 2, 1, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_DWARVEN,
            fixed_item_name="Axe of the Dwarven Lords",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Hrolf",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 2, 1, 4, 4, 4, 1, 3, 3, 4, 0, 2, 0, 2, 2, 3, 0, 2, 0, 4, 1, 3, 0, 2, 1, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.WAND_RESURRECTION,
            fixed_item_name="Rod of Resurrection",
        ),
        ValhallaHero(
            name="Henry",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 3, 2, 3, 4, 2, 2, 4, 2, 3, 3, 3, 2, 2, 0, 2, 2, 2, 2, 4, 3, 4, 0, 2, 1, 2, 0, 4, 1, 4]),
            fixed_item=Treasure.ABILITY_ILLUSION,
            fixed_item_name="Spectral Crystal",
        ),
        ValhallaHero(
            name="Lee",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 2, 4, 4, 0, 2, 3, 3, 3, 3, 4, 4, 0, 2, 0, 2, 2, 2, 0, 4, 2, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="Conan",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 4, 2, 2, 1, 2, 1, 3, 4, 4, 2, 3, 2, 2, 2, 2, 1, 2, 1, 4, 3, 2, 0, 2, 0, 2, 1, 4, 1, 3]),
            fixed_item=Treasure.WEAPON_3,
            fixed_item_name="Flaming Scimitar",
        ),
        ValhallaHero(
            name="Ironhand",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[5, 3, 6, 4, 1, 2, 1, 3, 2, 3, 2, 3, 2, 2, 2, 2, 3, 3, 3, 4, 1, 3, 1, 2, 0, 2, 0, 4, 2, 3]),
            fixed_item=Treasure.AMULET_ANTI_WHITE,
            fixed_item_name="Shrunken-Head Amulet",
        ),
        ValhallaHero(
            name="Sinister",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 4, 5, 3, 4, 2, 2, 4, 3, 4, 0, 2, 0, 2, 2, 2, 6, 5, 6, 5, 5, 2, 0, 2, 0, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.BOOK_ILLUSION,
            fixed_item_name="Libram of Illusions",
        ),
        ValhallaHero(
            name="Koryo",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.ORCISH,
            skills=SkillTable(raw_values=[0, 2, 2, 3, 1, 2, 1, 3, 1, 3, 2, 2, 0, 2, 0, 2, 3, 4, 0, 4, 2, 3, 0, 2, 0, 2, 1, 4, 1, 3]),
            fixed_item=Treasure.ABILITY_WHITE,
            fixed_item_name="Holy Grail",
        ),
        ValhallaHero(
            name="Haschish",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[7, 4, 7, 4, 2, 2, 1, 3, 1, 3, 0, 2, 1, 2, 0, 2, 2, 3, 2, 4, 0, 2, 0, 2, 0, 2, 0, 4, 2, 3]),
            fixed_item=Treasure.WAND_TORNADO,
            fixed_item_name="Bag of Dust-Devil Seeds",
        ),
        ValhallaHero(
            name="Bleys",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 3, 4, 3, 2, 2, 3, 3, 2, 3, 5, 2, 2, 2, 2, 3, 2, 3, 3, 4, 4, 3, 1, 2, 3, 2, 3, 4, 4, 5]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="Orionair",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.ORCISH,
            skills=SkillTable(raw_values=[0, 2, 1, 2, 0, 2, 1, 3, 3, 3, 4, 2, 4, 2, 4, 4, 4, 3, 4, 4, 3, 3, 0, 2, 0, 2, 0, 4, 2, 3]),
            fixed_item=Treasure.LEADERSHIP_DWARVEN,
            fixed_item_name="Axe of the Dwarven Lords",
        ),
        ValhallaHero(
            name="Dusty",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.ORCISH,
            skills=SkillTable(raw_values=[3, 3, 1, 3, 1, 2, 3, 4, 6, 5, 6, 6, 0, 2, 0, 2, 0, 2, 0, 4, 2, 2, 0, 2, 1, 2, 0, 4, 1, 3]),
            fixed_item=Treasure.WAND_PART_SEA,
            fixed_item_name="Staff of Sea Mastery",
        ),
        ValhallaHero(
            name="Kitralus",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 3, 6, 4, 3, 3, 3, 3, 3, 3, 3, 2, 3, 2, 4, 2, 4, 4, 4, 4, 2, 2, 1, 2, 2, 2, 2, 4, 2, 3]),
            fixed_item=Treasure.WEAPON_1,
            fixed_item_name="Holy Sword",
        ),
        # User ruling 2026-12-24: Hercules closes the Neutral list (Kitralus did in the original), so he is the visitor
        # of the first two turns.
        ValhallaHero(
            name="Hercules",
            true_alignment=Alignment.NEUTRAL,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 3, 1, 3, 1, 3, 4, 4, 4, 4, 0, 2, 0, 2, 0, 2, 0, 2, 0, 4, 0, 2, 0, 2, 3, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_MELEE,
            fixed_item_name="Bracelets of Swordsmanship",
        ),
    ),
    Alignment.PAGAN: (
        ValhallaHero(
            name="Mary",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 2, 3, 4, 0, 2, 3, 3, 3, 4, 4, 3, 1, 2, 6, 6, 7, 7, 1, 2, 2, 2, 0, 2, 0, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.BOOK_ILLUSION,
            fixed_item_name="Libram of Illusions",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Mary",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 2, 3, 4, 0, 2, 3, 3, 3, 4, 4, 3, 1, 2, 6, 6, 7, 7, 1, 2, 2, 2, 0, 2, 0, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.BOOK_ILLUSION,
            fixed_item_name="Libram of Illusions",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Athar",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 2, 5, 4, 1, 2, 1, 3, 2, 3, 2, 3, 2, 3, 1, 4, 3, 2, 0, 2, 3, 2, 0, 2, 0, 4, 1, 2, 1, 3]),
            fixed_item=Treasure.BOOK_ELEMENTAL,
            fixed_item_name="Periodic Table of Elements",
        ),
        ValhallaHero(
            name="Olaf",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BERSERK,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[3, 4, 2, 2, 2, 2, 1, 3, 4, 3, 6, 5, 0, 2, 9, 6, 0, 2, 0, 2, 3, 2, 0, 2, 0, 4, 2, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_WHITE,
            fixed_item_name="Holy Grail",
        ),
        ValhallaHero(
            name="Dragkh",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 2, 4, 0, 2, 3, 3, 3, 3, 7, 7, 5, 3, 7, 5, 4, 3, 4, 4, 1, 2, 0, 2, 0, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.BOOK_ARCHERY,
            fixed_item_name="Manual of Archery",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Sredna",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[1, 2, 2, 2, 0, 2, 4, 4, 5, 4, 9, 7, 5, 4, 9, 7, 5, 6, 7, 5, 0, 2, 0, 2, 0, 4, 0, 2, 2, 3]),
            fixed_item=Treasure.ABILITY_ILLUSION,
            fixed_item_name="Spectral Crystal",
        ),
        ValhallaHero(
            name="Blakes",
            true_alignment=Alignment.PAGAN,
            temper=Temper.CAUTIOUS,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[2, 2, 3, 2, 0, 2, 1, 3, 3, 3, 4, 3, 3, 2, 6, 7, 4, 3, 3, 3, 2, 3, 0, 2, 1, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_PSYCHIC,
            fixed_item_name="Helm of Psychic Projection",
        ),
        ValhallaHero(
            name="Lancelot",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 3, 2, 3, 0, 2, 2, 3, 2, 3, 6, 7, 2, 2, 0, 4, 6, 5, 0, 2, 3, 2, 0, 2, 1, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.BOOK_SAGE,
            fixed_item_name="Library of Science",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Lancelot",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 3, 2, 3, 0, 2, 2, 3, 2, 3, 6, 7, 2, 2, 0, 4, 6, 5, 0, 2, 3, 2, 0, 2, 1, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.BOOK_SAGE,
            fixed_item_name="Library of Science",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Erinyes",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 4, 0, 2, 0, 2, 1, 3, 2, 3, 2, 2, 3, 2, 3, 4, 4, 4, 3, 2, 3, 2, 0, 2, 0, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.WEAPON_1,
            fixed_item_name="Holy Sword",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Iguana",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 6, 5, 1, 2, 2, 3, 2, 3, 2, 2, 2, 2, 5, 4, 6, 5, 0, 2, 2, 2, 1, 2, 1, 4, 2, 2, 1, 3]),
            fixed_item=Treasure.BOOK_DRUID,
            fixed_item_name="Book of Druidic Incantations",
        ),
        ValhallaHero(
            name="Gelenor",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 2, 5, 4, 2, 2, 4, 3, 5, 4, 4, 3, 0, 2, 7, 6, 5, 5, 0, 2, 3, 2, 1, 2, 2, 4, 1, 2, 1, 3]),
            fixed_item=Treasure.MONSTER_AID_WHALE,  # Phase 197: user-confirmed, see models/treasure.py's own gap note
            fixed_item_name="Horn of Neptune",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Saruman",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 3, 0, 2, 0, 2, 1, 3, 3, 4, 3, 2, 4, 2, 8, 6, 2, 3, 4, 2, 0, 2, 0, 2, 0, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.WAND_HAND_OF_DEATH,
            fixed_item_name="Glove of Death",
        ),
        ValhallaHero(
            name="Dellums",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 2, 0, 2, 0, 2, 1, 3, 2, 3, 3, 2, 3, 2, 4, 4, 3, 2, 4, 4, 3, 2, 0, 2, 0, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.WEAPON_1,
            fixed_item_name="Holy Sword",
        ),
        ValhallaHero(
            name="Ganelon",
            true_alignment=Alignment.PAGAN,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 3, 5, 5, 1, 2, 2, 3, 2, 3, 2, 2, 2, 2, 5, 4, 2, 2, 0, 2, 1, 3, 1, 2, 1, 4, 0, 2, 2, 3]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="Fafnir",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 2, 3, 3, 0, 2, 1, 3, 1, 3, 2, 2, 1, 2, 5, 5, 2, 3, 2, 3, 1, 3, 0, 2, 0, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.MONSTER_AID_EAGLE,
            fixed_item_name="Feather of the Great Eagle",
        ),
        ValhallaHero(
            name="Maverick",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BERSERK,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[5, 5, 4, 2, 0, 2, 1, 3, 1, 3, 6, 4, 0, 2, 3, 4, 4, 2, 1, 2, 1, 3, 0, 2, 0, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_TACTICAL,
            fixed_item_name="Standard of Command",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Bryan",
            true_alignment=Alignment.PAGAN,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 3, 3, 3, 2, 2, 4, 3, 1, 3, 1, 2, 0, 2, 2, 4, 4, 3, 2, 2, 3, 2, 0, 2, 1, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        ValhallaHero(
            name="Xerxes",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[2, 2, 1, 2, 2, 2, 1, 3, 3, 4, 4, 4, 3, 2, 2, 4, 5, 6, 1, 2, 0, 2, 0, 2, 1, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.BOOK_TACTICAL,  # Phase 198: user-confirmed, see models/treasure.py's own gap note
            fixed_item_name="Hannibal's Grimoire",
        ),
        ValhallaHero(
            name="Taliesin",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 3, 5, 3, 3, 2, 5, 3, 6, 4, 4, 4, 0, 2, 2, 4, 3, 3, 0, 2, 4, 3, 2, 2, 1, 4, 2, 2, 1, 3]),
            fixed_item=Treasure.WAND_RESURRECTION,
            fixed_item_name="Rod of Resurrection",
        ),
        ValhallaHero(
            name="Theodain",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BERSERK,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[3, 4, 3, 2, 0, 2, 3, 3, 5, 5, 4, 4, 0, 2, 0, 4, 1, 2, 0, 2, 2, 3, 0, 2, 1, 4, 1, 2, 1, 3]),
            fixed_item=Treasure.WAND_FLOOD,
            fixed_item_name="Feathers of Rain-Dancing",
        ),
        ValhallaHero(
            name="Kelderek",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 2, 3, 1, 2, 3, 3, 3, 3, 3, 3, 3, 4, 4, 4, 7, 5, 1, 2, 2, 2, 1, 2, 0, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.WEAPON_2,
            fixed_item_name="Shadow Sword",
        ),
        # User ruling 2026-12-24: Beowulf closes the Pagan list (Kelderek did in the original), so he is the visitor
        # of the first two turns.
        ValhallaHero(
            name="Beowulf",
            true_alignment=Alignment.PAGAN,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 4, 1, 3, 3, 4, 2, 4, 5, 4, 0, 2, 0, 2, 1, 5, 0, 2, 0, 2, 0, 2, 1, 3, 2, 4, 0, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_MELEE,
            fixed_item_name="Bracelets of Swordsmanship",
        ),
    ),
    Alignment.EVIL: (
        ValhallaHero(
            name="Theresa",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 3, 2, 4, 0, 2, 1, 3, 1, 3, 0, 2, 2, 4, 3, 3, 0, 2, 0, 2, 4, 3, 0, 4, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.WAND_HOLY_SYMBOL,
            fixed_item_name="Golden Cross",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Randall",
            true_alignment=Alignment.UNDEAD,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 4, 3, 4, 0, 2, 1, 3, 2, 3, 0, 0, 8, 6, 2, 2, 0, 2, 1, 2, 2, 2, 0, 4, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.WAND_HAND_OF_DEATH,
            fixed_item_name="Glove of Death",
        ),
        ValhallaHero(
            name="Baltowyn",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 4, 3, 2, 0, 2, 1, 3, 1, 3, 3, 3, 4, 5, 2, 2, 6, 6, 1, 2, 1, 2, 0, 4, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.WAND_EARTHQUAKE,
            fixed_item_name="Stone of Shaking",
        ),
        ValhallaHero(
            name="Ukir",
            true_alignment=Alignment.UNDEAD,
            temper=Temper.BRAVE,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[4, 3, 2, 2, 0, 2, 1, 3, 1, 3, 0, 0, 7, 6, 0, 2, 0, 2, 0, 2, 1, 3, 0, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.WAND_TORNADO,
            fixed_item_name="Bag of Dust-Devil Seeds",
        ),
        ValhallaHero(
            name="Zarka",
            true_alignment=Alignment.UNDEAD,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 4, 3, 4, 0, 2, 1, 3, 1, 3, 0, 0, 6, 5, 0, 2, 0, 2, 0, 2, 1, 2, 0, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_ELVEN,
            fixed_item_name="Bow of the Elven Kings",
        ),
        ValhallaHero(
            name="Tim",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 3, 4, 4, 2, 2, 1, 3, 1, 3, 0, 2, 0, 4, 0, 2, 5, 4, 0, 2, 3, 2, 0, 4, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.BOOK_THIEF,
            fixed_item_name="Black Notebook of Thievery",
        ),
        ValhallaHero(
            name="Marihuana",
            true_alignment=Alignment.UNDEAD,
            temper=Temper.BRAVE,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[3, 4, 4, 4, 0, 2, 1, 3, 1, 3, 0, 0, 7, 6, 0, 2, 0, 2, 2, 2, 2, 2, 0, 2, 1, 2, 2, 2, 1, 3]),
            fixed_item=Treasure.WAND_HAND_OF_DEATH,
            fixed_item_name="Glove of Death",
        ),
        ValhallaHero(
            name="Son",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.ELVEN,
            skills=SkillTable(raw_values=[4, 3, 0, 2, 5, 5, 1, 3, 1, 3, 1, 2, 4, 5, 5, 5, 0, 2, 0, 2, 3, 3, 0, 4, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.WAND_KILL_ENEMY,
            fixed_item_name="Needles of the Black Mage",
        ),
        ValhallaHero(
            name="Kirk",
            true_alignment=Alignment.EVIL,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 3, 2, 4, 0, 2, 1, 3, 1, 3, 4, 3, 7, 6, 4, 5, 3, 2, 5, 3, 3, 2, 0, 4, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.AMULET_ANTI_NECROMANCY,
            fixed_item_name="The True Cross",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Ash",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[6, 5, 3, 4, 0, 2, 1, 3, 3, 3, 2, 2, 2, 4, 2, 2, 0, 2, 0, 3, 2, 2, 0, 4, 1, 2, 0, 2, 6, 4]),
            fixed_item=Treasure.WAND_FIREBALL,
            fixed_item_name="Wand of Fire",
        ),
        ValhallaHero(
            name="Skilza",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 2, 2, 0, 2, 2, 3, 1, 3, 6, 5, 6, 4, 4, 4, 6, 5, 4, 4, 2, 2, 3, 4, 0, 2, 1, 2, 1, 4]),
            fixed_item=Treasure.WAND_ORATORY,
            fixed_item_name="Silver Horn of Oratory",
        ),
        ValhallaHero(
            name="Skilza",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 2, 2, 0, 2, 2, 3, 1, 3, 6, 5, 6, 4, 4, 4, 6, 5, 4, 4, 2, 2, 3, 4, 0, 2, 1, 2, 1, 4]),
            fixed_item=Treasure.WAND_ORATORY,
            fixed_item_name="Silver Horn of Oratory",
        ),
        ValhallaHero(
            name="Skilza",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 2, 2, 0, 2, 2, 3, 1, 3, 6, 5, 6, 4, 4, 4, 6, 5, 4, 4, 2, 2, 3, 4, 0, 2, 1, 2, 1, 4]),
            fixed_item=Treasure.WAND_ORATORY,
            fixed_item_name="Silver Horn of Oratory",
        ),
        ValhallaHero(
            name="Targhaz",
            true_alignment=Alignment.EVIL,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 5, 4, 4, 0, 0, 5, 5, 4, 4, 0, 2, 4, 4, 7, 6, 2, 2, 3, 3, 2, 2, 0, 4, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_WHITE,
            fixed_item_name="Holy Grail",
        ),
        ValhallaHero(
            name="Wosha",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[0, 2, 0, 2, 0, 2, 1, 3, 3, 3, 4, 3, 0, 4, 7, 8, 6, 4, 0, 2, 1, 2, 0, 4, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.WEAPON_2,
            fixed_item_name="Shadow Sword",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Patz",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.DWARVEN,
            skills=SkillTable(raw_values=[7, 6, 4, 3, 0, 2, 1, 3, 2, 3, 3, 2, 7, 5, 2, 3, 2, 2, 0, 2, 3, 2, 0, 4, 1, 2, 0, 2, 2, 3]),
            fixed_item=Treasure.ABILITY_EXPLORER,
            fixed_item_name="Crystal of Direction",
        ),
        ValhallaHero(
            name="Typhon",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[0, 2, 1, 2, 3, 4, 2, 3, 3, 3, 0, 2, 7, 6, 1, 2, 3, 2, 3, 2, 2, 2, 2, 4, 1, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_ORCISH,
            fixed_item_name="Scimitar of Orc Mastery",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Gelenor",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[4, 5, 4, 5, 0, 2, 1, 3, 1, 3, 0, 2, 5, 6, 0, 2, 0, 2, 0, 2, 1, 2, 0, 4, 0, 2, 0, 2, 4, 3]),
            fixed_item=Treasure.AMULET_ANTI_ELEMENTAL,
            fixed_item_name="Golden Orb of Elemental Stability",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Wooz",
            true_alignment=Alignment.EVIL,
            temper=Temper.COWARDLY,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 3, 2, 4, 0, 2, 2, 3, 2, 3, 2, 2, 1, 4, 2, 2, 0, 2, 0, 2, 2, 3, 0, 4, 2, 2, 0, 2, 2, 3]),
            fixed_item=Treasure.ABILITY_DRUID,
            fixed_item_name="Everlasting Mistletoe",
        ),
        ValhallaHero(
            name="Enkil",
            true_alignment=Alignment.EVIL,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[1, 2, 5, 4, 0, 2, 1, 3, 3, 3, 5, 5, 3, 4, 1, 2, 5, 5, 2, 2, 2, 2, 0, 4, 1, 2, 0, 2, 3, 3]),
            fixed_item=Treasure.ABILITY_SPY,
            fixed_item_name="X-Ray Spyglass",
        ),
        ValhallaHero(
            name="Strahd",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 5, 5, 2, 2, 2, 3, 2, 3, 2, 2, 2, 4, 3, 4, 0, 2, 2, 2, 2, 2, 0, 4, 3, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.BOOK_PSYCHIC,
            fixed_item_name="Codex of Mental Prowess",
        ),
        ValhallaHero(
            name="Masha",
            true_alignment=Alignment.EVIL,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[3, 2, 2, 2, 2, 2, 2, 3, 1, 3, 0, 2, 5, 6, 0, 2, 4, 4, 0, 2, 2, 2, 0, 4, 1, 2, 0, 2, 2, 3]),
            fixed_item=Treasure.WAND_CLAIRVOYANCE,
            fixed_item_name="Crystal of Seeing",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Isabella",
            true_alignment=Alignment.EVIL,
            temper=Temper.BERSERK,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[5, 3, 6, 4, 2, 2, 2, 3, 1, 3, 0, 2, 1, 4, 0, 2, 0, 2, 0, 2, 5, 4, 0, 4, 2, 2, 0, 2, 6, 5]),
            fixed_item=Treasure.WAND_FIREBALL,
            fixed_item_name="Wand of Fire",
            sex=Sex.FEMALE,
        ),
        ValhallaHero(
            name="Solomon",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[6, 4, 7, 5, 1, 2, 3, 3, 3, 3, 2, 2, 4, 5, 2, 2, 2, 3, 2, 2, 3, 2, 2, 4, 2, 2, 2, 2, 1, 5]),
            fixed_item=Treasure.ABILITY_NECROMANCY,
            fixed_item_name="Amulet of Orgoth",
        ),
        ValhallaHero(
            name="Fist",
            true_alignment=Alignment.EVIL,
            temper=Temper.BRAVE,
            race=Race.ORCISH,
            skills=SkillTable(raw_values=[7, 5, 6, 3, 2, 2, 2, 3, 2, 3, 1, 2, 6, 5, 6, 5, 6, 5, 8, 7, 5, 3, 2, 4, 2, 2, 1, 2, 3, 3]),
            fixed_item=Treasure.WAND_PART_SEA,
            fixed_item_name="Staff of Sea Mastery",
        ),
        ValhallaHero(
            name="Marius",
            true_alignment=Alignment.EVIL,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 5, 4, 0, 2, 1, 3, 1, 3, 2, 2, 6, 6, 0, 2, 3, 2, 4, 4, 0, 2, 0, 2, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_PSYCHIC,
            fixed_item_name="Helm of Psychic Projection",
        ),
        ValhallaHero(
            name="Severius",
            true_alignment=Alignment.EVIL,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 2, 4, 2, 1, 2, 1, 3, 2, 3, 4, 3, 5, 5, 5, 3, 2, 2, 1, 2, 2, 2, 0, 4, 0, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.ABILITY_NECROMANCY,
            fixed_item_name="Amulet of Orgoth",
        ),
        ValhallaHero(
            name="Dietrich",
            true_alignment=Alignment.EVIL,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[6, 4, 9, 7, 2, 2, 2, 3, 2, 3, 2, 2, 0, 4, 0, 2, 0, 2, 0, 2, 2, 2, 0, 4, 1, 2, 0, 2, 1, 3]),
            fixed_item=Treasure.LEADERSHIP_HUMAN,
            fixed_item_name="Sword Excalibur",
        ),
        # User ruling 2026-12-24: Dracula closes the Evil list (Dietrich did in the original), so he is the visitor
        # of the first two turns.
        ValhallaHero(
            name="Dracula",
            true_alignment=Alignment.EVIL,
            temper=Temper.CAUTIOUS,
            race=Race.HUMAN,
            skills=SkillTable(raw_values=[2, 4, 1, 3, 0, 2, 1, 3, 3, 4, 0, 2, 4, 4, 0, 2, 3, 4, 2, 4, 1, 3, 2, 4, 1, 3, 1, 3, 1, 3]),
            fixed_item=Treasure.ABILITY_THIEF,
            fixed_item_name="Cloak of Stealth",
        ),
    ),}


# Phase 979: name -> full stat block, built from VALHALLA_ROSTER. Keeps the *last* occurrence on a duplicate name (the
# Phase 560 docstring above already names every real duplicate --
# "Winner" x3, "Kalko"/"Swk"/"Rogvold"/"Skilza"/"Mary"/"Lancelot"/
# "La-La"/"Fire"/"Artur" -- none of which this project currently looks
# up by name here; a future lookup for one of those names would need
# its own disambiguation). Used by worldgen/generate_new_game.py to
# resolve a world-gen-time reserved roster id's real name (e.g.
# "Kitralus", "Kelderek") to its full Alignment/Temper/Race/SkillTable.
VALHALLA_HERO_BY_NAME: dict[str, ValhallaHero] = {
    hero.name: hero for bucket in VALHALLA_ROSTER.values() for hero in bucket
}


def visitor_sex(name: str, item: Treasure | None) -> Sex | None:
    """The sex of the roster hero of that name, for a visitor saved before the roster carried it. The item tells
    two namesakes apart (there is a female and a male Endriel)."""

    namesakes = [hero for roster in VALHALLA_ROSTER.values() for hero in roster if hero.name == name]
    if not namesakes:
        return None
    return next((hero for hero in namesakes if hero.fixed_item is item), namesakes[0]).sex
