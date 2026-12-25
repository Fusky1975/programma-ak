"""Monster-raid resolution -- rulebook [9.2]'s own "monster devastation"
tax reduction, plus the underlying guardian-maturation state machine that
feeds it, and Divine King's own raid-blocking perk. Fully resolved by
``Desktop/THUNDERBIRD.md`` (user-supplied reverse-engineering document,
2026-08-28), closing two previously-confirmed-absent gaps at once: this
project's own royal-title system had "no monster-raid mechanic anywhere"
as the last blocker on Divine King's perk (see ``turn/office_holder.py``
alignment-King bonuses and ``project_royal_titles_phase630_closed``
memory), and ``turn/tax_base.py``'s own module docstring named this exact
mechanic as "no recoverable trigger probability or magnitude anywhere in
the source" -- both now resolved with real, sourced formulas.

**Season -> phase mapping, user-confirmed directly (2026-08-28)**: this
project has no ``Season``/calendar concept anywhere. ~~(``models/turn.py
Turn.season`` is an unused, never-instantiated stub).~~ -- **stale as of
Phase 867**: that stub is gone outright, not merely unused -- ``models/
turn.py``'s own ``Turn`` class was deleted in full (Phase 867's "remove
confirmed-dead stub `models/army.py`/`turn.py`" sweep), this module's
own citation of it simply never got a strikethrough when that landed.
The broader claim stands unchanged: no replacement Season/calendar
concept exists anywhere, then or now. The 5 named seasons
(Spring/Early Summer/Late Summer/Fall/Early Winter) are simply this
project's own existing 5 phases per turn, in order -- ``P0=Spring,
P1=Early Summer, P2=Late Summer, P3=Fall, P4=Early Winter`` ("mimics
medieval reality: no fighting or moving in Winter"). Seasonal maturation
(``age_all_feature_guardians()``) is therefore gated on ``phase_index >=
3`` by its one caller, ``turn/turn_processor.py run_turn()`` -- not
modeled inside this module, which stays phase-agnostic.

**Guardian maturation** (``Age_Feature_Monsters``, THUNDERBIRD.md section
11): each turn, in Fall/Early Winter only, every feature with a real
guardian gets a 3% chance to attempt maturation; on a hit, a second roll
picks a "Worldly" or "Animal" alignment threshold (``models/alignment.py``
own docstring: "Worldly displays as Neutral... Animal displays as Pagan"
-- ``ALIGNMENT_ORDINAL[Alignment.NEUTRAL] == 3``/``[Alignment.PAGAN] ==
4``, exactly THUNDERBIRD.md's own two threshold values) that the
guardian's own ``Feature.guardian_alignment`` must meet or exceed; on a
pass, the guardian advances one step, ``Calm -> Mercenary -> Bold``
(every other state, including an already-``looted`` Dead feature, is a
no-op -- but the real Pascal consumes both rolls regardless, matching
that fidelity rather than adding an early-out this project's own sources
don't support).

**Raid resolution** (``Resolve_Feature_Raids``, THUNDERBIRD.md sections
9-10): only a ``BOLD``, non-looted, non-hidden guardian can raid. A
temperament-based activity check (Cowardly 25% / Cautious 50% / Brave
75% / Berserk 100%, via ``MONSTER_RUNTIME_PROFILE[monster].temper``) must
pass first.

**Phase 679 -- the ``Build_Raid_Profile``/``noarmy`` gate, fully
resolved by a targeted disassembly (``Desktop/NOARMY.md``, 2026-08-29)
of `AK.EXE 35EB:73FC`.** The routine is **not** a raid-army-profile
generator at all -- it's ``Get_Reply``, the same monster-dialogue
reply selector this project already partially ported as ``turn/
encounter.py MonsterTalkReply``/``select_monster_talk_reply()`` (Phase
382). The gate's own "``noarmy``" cancellation is a coincidental
ordinal collision: ``Ord(reply.RWFree) = Ord(army.noarmy) = 15`` -- the
raid caller passes ``noleader`` (255, previously misread as ``noarmy``
in the earlier reconstruction) and only ever checks the first output
byte against ``15``; the "second output" earlier notes called ``raid_
quality`` is really ``rep2``, a dialogue/quest-fallback byte the raid's
own caller never reads. See ``resolve_monster_raid_reply()`` below for
the real algorithm -- a self-contained, deterministic-per-(monster,
feature) reply selection, fully independent of the turn's own live
``rng``. Two real, separate follow-ups this same investigation
surfaced (see ``project_genuinely_blocked_backlog_2026_08_29``
memory): a walk-termination discrepancy in ``turn/druidic_monster_
aid.py monster_effective_alignment()`` -- **fixed in Phase 726**
(the walk was permanently breaking on the first even bit instead of
skipping just that one step and continuing through every remaining
iteration; both this module's own ``resolve_monster_raid_reply()``
above and ``turn/druidic_monster_aid.py``'s own Battle Assistance
consumer were silently skewed by it) -- and further algorithm
divergences in ``select_monster_talk_reply()`` itself -- **closed by
Phase 727**: ``turn/search_execution.py _resolve_talk()`` now calls
``resolve_monster_raid_reply()`` directly (the same function this
module already used for raids) instead of ``turn/encounter.py select_
monster_talk_reply()``'s own less-accurate approximation -- its own
pre-filter-then-roll shape vs. the real propose-then-check-in-order
loop, its own static ``base_view`` vs. the real per-feature ``Agent_
Align``-walked view, and its own live, non-deterministic ``rng`` vs.
the real per-(monster, feature) reseeded stream are no longer live
divergences for the Talk path specifically (``select_monster_talk_
reply()`` itself stays defined and tested, just no longer called from
here -- see ``turn/search_execution.py``'s own Phase 727 addendum).

Then the Thunderbird check: 40% chance, blocked ONLY IF the
province's owning King currently holds ``Office.DIVINE_KING`` (Divine
Archangel) AND no Thunderbird intervention has happened yet this ENTIRE
turn (one single global flag, max 1 intervention per turn across the
whole game) -- on success, zero damage, guardian reverts to
``MERCENARY``; on an ordinary raid, damage ``= floor(mtbasehp * current_
province_income / 70) + 1``, subtracted from the turn's calculated
income ONLY (never the persisted ``ProvinceState.tax``/tax base -- see
``turn/tax_base.py``'s own module docstring), guardian stays ``BOLD``.

**Phase 671 closed the other two pacification triggers** section 4.2
names: ``apply_fulfill_pacification()`` (the exact compiled ``AK.OVR``
snippet, applied -- per the user's own direct 2026-08-29 choice -- to
ANY successfully-honored Fulfill deal against a Feature's guardian,
since this project's own Fulfill mechanic is already deliberately
abstract about deal content) and, at the time, a project-original
guess at the intimidation trigger (no recoverable algorithm survived
anywhere in THUNDERBIRD.md for it -- only the resulting report message
ids). Phase 672 added report narration for both, also project-original
for lack of the literal English ``Say()`` text.

**Phase 673 supersedes the intimidation guess with the real, sourced
formula.** A second reverse-engineering document, ``Desktop/BOLD
OK.txt`` (2026-08-29), fully recovers it: intimidation is a
**per-damage-packet, independent roll** (``AK.OVR`` raw
``0x1651A-0x16607``), not an end-of-combat total-loss check --
``p(d,t,m) = min(1, d*(4-t)/mtbasehp[m])`` for each packet of damage
``d`` a ``Bold`` guardian takes, where ``t`` is its current combat
Temper ordinal and ``mtbasehp[m]`` is the species' own base HP constant
(``MONSTER_RUNTIME_PROFILE[monster].average_hit_points``, the same
value Phase 670's own raid-damage formula already uses). The first
successful packet sets a sticky per-encounter flag, applied to
``guardian_state`` only at combat closure -- see ``roll_guardian_
intimidation()`` below. BOLD OK.txt also recovers a second real
outcome this project never modeled, ``_MUnDt`` ("wounded but
undeterred" -- no state change, stays ``Bold``, see ``guardian_
undeterred()`` below), and the literal English ``Say()`` text for all
three of Phase 672's own project-original report lines (now wired
verbatim in ``report/turn_report.py``).

**Independent confirmation, not just new claims**: BOLD OK.txt's own
seasonal-promotion algorithm (its section 6) reconstructs the exact
same 3%/Worldly-Animal/``Calm->Mercenary->Bold`` mechanism Phase 670
already built independently from THUNDERBIRD.md -- real, external
confirmation that ``age_feature_guardian()`` below needed no changes.

Also out of scope, still: ``Maybe_Repopulate_Dead_Feature`` (no precise
algorithm given), seeding *initial* Bold guardians at world generation
(every world-generated feature starts at ``MERCENARY`` and matures
naturally via real turns' own Fall/Early-Winter rolls), and threading
damage-dealing spells (Fireball, Ice Suspension, Telekinetic Storm,
Holy Symbol, Spiritwrack) into the intimidation packet list -- only
Melee swings and Fire Arrow shots are modeled as packets (see ``turn/
search_execution.py``'s own Phase 673 addendum for why).
"""

from __future__ import annotations

import random

from ak_engine.models.alignment import ALIGNMENT_ORDINAL, Alignment
from ak_engine.models.feature import Feature, FeatureType, RaidEvent
from ak_engine.models.game_state import GameState, ProvinceState
from ak_engine.models.monster import (
    MONSTER_INTELLIGENCE_ORDINAL,
    MONSTER_RUNTIME_PROFILE,
    Monster,
    MonsterEngagementState,
    roll_monster_alignment,
)
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import Treasure
from ak_engine.turn.druidic_monster_aid import monster_effective_alignment
from ak_engine.turn.encounter import (
    MONSTER_TALK_REPLY_FREQUENCY,
    MONSTER_TALK_REPLY_INTELLIGENCE,
    MONSTER_TALK_REPLY_INTELLIGENCE_VARIANCE,
    MONSTER_TALK_REPLY_OUTCOME,
    MONSTER_TALK_REPLY_VIEW,
    MONSTER_TALK_REPLY_VIEW_VARIANCE,
    MonsterTalkReply,
    TalkReplyOutcome,
)
from ak_engine.worldgen.pascal_random import AK_RUNTIME_IRAND_RANGE, PascalRandom

MONSTER_MATURATION_ROLL_CHANCE = 0.03
# THUNDERBIRD.md section 11: the "Worldly" (Neutral) / "Animal" (Pagan)
# threshold roll, ``outlook(3 + RZero_One)`` -- a 50/50 pick, expressed as
# ``rng.random() < 0.5`` (this project's own established idiom for a
# binary roll, e.g. `turn/encounter.py`/`turn/battle_luck.py`) rather than
# `randrange(2)`, so `tests/_helpers.py ScriptedRandom` can control it.
MATURATION_THRESHOLD_ORDINALS = (ALIGNMENT_ORDINAL[Alignment.NEUTRAL], ALIGNMENT_ORDINAL[Alignment.PAGAN])
# THUNDERBIRD.md section 10: the temperament activity check (`mtemper >=
# (IRand AND 3)`) -- Cowardly 25% / Cautious 50% / Brave 75% / Berserk
# 100%, expressed here as a direct chance-per-`Temper` lookup (same
# `rng.random() >= chance` idiom as the other rolls in this module)
# rather than a die roll, for the same testability reason as above.
MONSTER_RAID_ACTIVITY_CHANCE: dict[Temper, float] = {
    Temper.COWARDLY: 0.25,
    Temper.CAUTIOUS: 0.50,
    Temper.BRAVE: 0.75,
    Temper.BERSERK: 1.0,
}
THUNDERBIRD_INTERVENTION_CHANCE = 0.40
RAID_DAMAGE_DIVISOR = 70
RAID_DAMAGE_FLAT_BONUS = 1
MONSTER_HIDE_DISSIPATION_CHANCE = 0.10

_MATURATION_STEPS: dict[MonsterEngagementState, MonsterEngagementState] = {
    MonsterEngagementState.CALM: MonsterEngagementState.MERCENARY,
    MonsterEngagementState.MERCENARY: MonsterEngagementState.BOLD,
}


def age_feature_guardian(state: GameState, feature: Feature, rng: random.Random) -> None:
    """``Age_Feature_Monsters``'s own per-feature body (THUNDERBIRD.md
    section 11) -- consumes the 3% roll always first, the Worldly/Animal
    threshold roll only on a hit, matching the real short-circuit exactly
    (including consuming both rolls even for an already-``looted`` Dead
    feature, or one with no guardian_alignment recorded).

    **Phase 1194 bug fix**: this used to also gate the whole roll behind
    ``state.provinces.get(feature.coord).owner_kingdom_id is not None``
    -- apparently copy-pasted from ``resolve_province_raids()``'s own,
    legitimately ownership-scoped sibling (that one only runs over
    *owned* provinces because unowned provinces generate no taxable
    income for a raid to reduce). Maturation has nothing to do with
    income: THUNDERBIRD.md's own text says "every feature with a real
    guardian," no ownership precondition named, and the module's own
    docstring already promised "consumes the 3% roll always first" --
    a promise this function broke for any feature in a never-claimed or
    no-longer-claimed province, consuming zero rolls there instead
    (desyncing every later feature's own rolls in the same ``age_all_
    feature_guardians()`` call against this module's own test suite's
    scripted sequences).
    """

    if feature.guardian_monster is None:
        return

    if rng.random() >= MONSTER_MATURATION_ROLL_CHANCE:
        return

    threshold = MATURATION_THRESHOLD_ORDINALS[0 if rng.random() < 0.5 else 1]
    if feature.guardian_alignment is None:
        return
    if ALIGNMENT_ORDINAL[feature.guardian_alignment] < threshold:
        return
    if feature.looted:
        return

    next_state = _MATURATION_STEPS.get(feature.guardian_state)
    if next_state is not None:
        feature.guardian_state = next_state


def age_all_feature_guardians(state: GameState, rng: random.Random) -> None:
    """Calls ``age_feature_guardian()`` for every feature, in deterministic
    ``feature_id`` order (matching THUNDERBIRD.md's own "FOR fn := 0 TO
    nfeatures-1" loop)."""

    for feature_id in sorted(state.features):
        age_feature_guardian(state, state.features[feature_id], rng)


def maybe_dissipate_hidden_feature(feature: Feature, rng: random.Random) -> None:
    """THUNDERBIRD.md section 12.3's own genuinely new 10%-per-turn Hide
    Feature dissipation roll -- no roll consumed when the feature isn't
    currently hidden at all."""

    if not feature.magically_hidden:
        return
    if rng.random() < MONSTER_HIDE_DISSIPATION_CHANCE:
        feature.magically_hidden = False
        feature.hidden_by_kingdom_id = None


# [Regolamento, Mappa e giocatori]: "Un Luogo Speciale a volte può venire occupato da un secondo mostro,
# dopo che il 'titolare' è stato eliminato." No algorithm survives (`Maybe_Repopulate_Dead_Feature`), so, by
# the user's ruling (2026-11-25): each turn a feature whose guardian is dead has this chance of being
# taken over by a new monster -- one of the species the world generator could have put in a feature of
# that kind (`worldgen/feature_generation.py MFEAT_RANGE`). The new tenant brings a little hoard with its
# belongings, 2 to 11 gold (user ruling 2026-12-25; before that the place stayed empty).
REPOPULATION_CHANCE = 0.05


def monsters_for_feature_kind(kind: FeatureType) -> list[Monster]:
    from ak_engine.worldgen.feature_generation import MFEAT_RANGE

    return [monster for monster, (first, last) in MFEAT_RANGE.items() if first.value <= kind.value <= last.value]


def maybe_repopulate_dead_feature(feature: Feature, rng: random.Random) -> bool:
    """Rolls the second occupant of a feature whose guardian is dead. No roll is consumed for a living
    feature. Returns True when a new monster moved in."""

    if not feature.looted or feature.guardian_monster is None:
        return False
    if rng.random() >= REPOPULATION_CHANCE:
        return False
    candidates = monsters_for_feature_kind(feature.kind)
    if not candidates:
        return False
    monster = rng.choice(candidates)
    feature.guardian_monster = monster
    feature.guardian_alignment = roll_monster_alignment(monster, rng)
    feature.guardian_state = MonsterEngagementState.MERCENARY
    feature.looted = False
    feature.treasure = Treasure.GOLD_HOARD_SMALL  # it brings a little treasure with its belongings
    feature.guardian_talk_reply_id = None
    feature.wish_granted = False
    feature.pending_deal_leader_id = None
    feature.pending_deal_ready_turn = None
    feature.psychic_mage_sensed_fulfill_honor = None
    return True


# Phase 679's own real cutoff for "is this a purchasable magic-item
# treasure, not a gold pile" -- `Treasure.GOLD_HOARD_LARGE == 67`
# already matches NOARMY.md's own literal `treaslist[fn] >= 67` gate.
_MIN_GOLD_HOARD_TREASURE_VALUE = Treasure.GOLD_HOARD_LARGE.value


def resolve_monster_raid_reply(
    monster: Monster, feature_id: int, feature_treasure: Treasure | None
) -> MonsterTalkReply:
    """``Get_Reply(noleader, 256+feature_id, rep, rep2)`` -- NOARMY.md's own
    disassembly of `AK.EXE 35EB:73FC`, the real routine behind the raid's
    own `Build_Raid_Profile`/`noarmy` gate (see module docstring's own
    Phase 679 addendum for the full story). Pure and fully deterministic
    per ``(monster, feature_id)`` -- the real routine saves/reseeds/
    restores the global ``RandSeed`` around its own call rather than
    consuming the turn's own live stream, so this takes no ``rng``
    parameter at all.

    Reuses this project's own already-shipped, Phase-382 ``MonsterTalkReply``
    tables directly -- NOARMY.md's own independently-disassembled
    per-reply tables match them exactly (spot-checked for ``R_WFREE``).
    The raid caller only ever checks the returned reply against
    ``MonsterTalkReply.R_WFREE`` (``Ord(RWFree) == Ord(noarmy) == 15``,
    the gate's own real ordinal collision) -- the routine's own "second
    output" (``rep2``, a dialogue/quest-fallback byte) is never read by
    the raid's own caller and isn't modeled here at all.
    """

    monster_id = monster.value
    generator = PascalRandom((monster_id << 8) + feature_id)

    if generator.random() < 0.5 and monster is Monster.SPHINX:
        return MonsterTalkReply.R_RIDDLE

    profile = MONSTER_RUNTIME_PROFILE[monster]
    effective_view = monster_effective_alignment(feature_id, monster_id, profile.base_view, profile.view_variation)
    can_sell = feature_treasure is not None and feature_treasure.value < _MIN_GOLD_HOARD_TREASURE_VALUE

    while True:
        candidate = MonsterTalkReply(generator.irand(irand_range=AK_RUNTIME_IRAND_RANGE) % 24)
        frequency_roll = generator.irand(irand_range=AK_RUNTIME_IRAND_RANGE) % 10
        if frequency_roll >= MONSTER_TALK_REPLY_FREQUENCY[candidate]:
            continue
        if candidate is MonsterTalkReply.R_MATE and not profile.can_offer_mate_quest:
            continue
        if candidate is MonsterTalkReply.R_WISH:  # never drawn: one Genie per game has it (ensure_wish_genie)
            continue
        if candidate is MonsterTalkReply.R_SELL and not can_sell:
            continue
        view_distance = abs(ALIGNMENT_ORDINAL[effective_view] - ALIGNMENT_ORDINAL[MONSTER_TALK_REPLY_VIEW[candidate]])
        if view_distance > MONSTER_TALK_REPLY_VIEW_VARIANCE[candidate]:
            continue
        intel_distance = abs(
            MONSTER_INTELLIGENCE_ORDINAL[profile.intelligence]
            - MONSTER_INTELLIGENCE_ORDINAL[MONSTER_TALK_REPLY_INTELLIGENCE[candidate]]
        )
        if intel_distance > MONSTER_TALK_REPLY_INTELLIGENCE_VARIANCE[candidate]:
            continue
        return candidate


# The quests that make the Hero pay: gold, his soul, half his abilities, his mortality, a magic item or a companion's
# life. A monster with no treasure left never asks for any of them (user ruling 2026-12-25).
COSTLY_QUESTS = frozenset(
    {
        MonsterTalkReply.R_SELL,
        MonsterTalkReply.R_SOUL,
        MonsterTalkReply.R_DRAIN,
        MonsterTalkReply.R_JUNDEAD,
        MonsterTalkReply.R_TRADE,
        MonsterTalkReply.R_REGAIN,
        MonsterTalkReply.R_SACH,
    }
)


def quest_of_a_monster_with_nothing(monster: Monster, feature_id: int) -> MonsterTalkReply:
    """The quest a monster with no treasure offers in place of a costly one: drawn, the same every time for the same
    lair, among the deals of its temper and wit that cost the Hero nothing, by their frequencies; the thorn in its foot
    if none suits it. A wish is not among them: it would hand over an item after all."""

    profile = MONSTER_RUNTIME_PROFILE[monster]
    view = monster_effective_alignment(feature_id, monster.value, profile.base_view, profile.view_variation)
    weighted: list[MonsterTalkReply] = []
    for reply in MonsterTalkReply:
        if reply in COSTLY_QUESTS or reply is MonsterTalkReply.R_WISH:
            continue
        if MONSTER_TALK_REPLY_OUTCOME[reply] in (TalkReplyOutcome.ATTACK, TalkReplyOutcome.IGNORE):
            continue
        if reply is MonsterTalkReply.R_MATE and not profile.can_offer_mate_quest:
            continue
        if abs(ALIGNMENT_ORDINAL[view] - ALIGNMENT_ORDINAL[MONSTER_TALK_REPLY_VIEW[reply]]) > MONSTER_TALK_REPLY_VIEW_VARIANCE[reply]:
            continue
        intelligence_gap = abs(
            MONSTER_INTELLIGENCE_ORDINAL[profile.intelligence]
            - MONSTER_INTELLIGENCE_ORDINAL[MONSTER_TALK_REPLY_INTELLIGENCE[reply]]
        )
        if intelligence_gap > MONSTER_TALK_REPLY_INTELLIGENCE_VARIANCE[reply]:
            continue
        weighted.extend([reply] * MONSTER_TALK_REPLY_FREQUENCY[reply])
    if not weighted:
        return MonsterTalkReply.R_PAIN
    generator = PascalRandom((monster.value << 8) + feature_id)
    return weighted[generator.irand(irand_range=AK_RUNTIME_IRAND_RANGE) % len(weighted)]


# A Genie's lairs (worldgen MFEAT_RANGE: Tower to Temple), and the kinds under water, where none would move to.
_GENIE_LAIRS = (FeatureType.TOWER, FeatureType.CASTLE, FeatureType.GREAT_HALL, FeatureType.MONASTERY, FeatureType.TEMPLE)
_WATER_LAIRS = (FeatureType.MAG_POOL, FeatureType.LOCH, FeatureType.UND_CAVERN, FeatureType.MAELSTROM)


def ensure_wish_genie(state: GameState, rng: random.Random) -> None:
    """Every game has one Genie, and only one, that grants a wish (user ruling 2026-12-25). Chosen once: a Genie that
    already granted or promised one, else a living Genie, else a Genie moves into a lair no Kingdom knows yet. A Genie
    slain before granting it takes the wish with it: another is not chosen."""

    if state.wish_genie_feature_id is not None:
        return
    features = sorted(state.features.values(), key=lambda feature: feature.feature_id)
    genies = [feature for feature in features if feature.guardian_monster is Monster.GENIE]
    wish = MonsterTalkReply.R_WISH.value
    chosen = next((genie for genie in genies if genie.wish_granted or genie.guardian_talk_reply_id == wish), None)
    if chosen is None:
        candidates = [genie for genie in genies if not genie.looted and genie.pending_deal_leader_id is None]
        # one that nobody has spoken to, and that no King finds in his own Home at the start
        for preferred in (lambda g: g.guardian_talk_reply_id is None, lambda g: not g.discovered_by_kingdom):
            candidates = [genie for genie in candidates if preferred(genie)] or candidates
        if not candidates:
            free = [
                feature for feature in features
                if feature.guardian_monster is not None and not feature.looted and feature.pending_deal_leader_id is None
                and not feature.discovered_by_kingdom and feature.kind not in _WATER_LAIRS
            ]
            candidates = [feature for feature in free if feature.kind in _GENIE_LAIRS] or free
        if not candidates:
            return
        chosen = candidates[int(rng.random() * len(candidates))]
        if chosen.guardian_monster is not Monster.GENIE:
            chosen.guardian_monster = Monster.GENIE
            chosen.guardian_alignment = roll_monster_alignment(Monster.GENIE, rng)
        if not chosen.wish_granted:
            chosen.guardian_talk_reply_id = wish
    state.wish_genie_feature_id = chosen.feature_id


# Monsters do not plunder yet in the first turns of a game (GM ruling, 2026-11-27: "the first turn is really too early for
# monster plunder", not before turn 4).
MONSTER_RAIDS_FIRST_TURN = 4


def resolve_province_raids(
    state: GameState,
    kingdom_id: int,
    province: ProvinceState,
    income: int,
    divine_archangel_kingdom_id: int | None,
    thunder_used: bool,
    rng: random.Random,
) -> tuple[int, bool, list[RaidEvent]]:
    """``Resolve_Feature_Raids``'s own per-province body (THUNDERBIRD.md
    sections 9-10). Returns ``(possibly_reduced_income, thunder_used,
    events)``.
    """

    if state.turn_number < MONSTER_RAIDS_FIRST_TURN:
        return income, thunder_used, []
    events: list[RaidEvent] = []
    for feature in sorted(state.features_at(province.coord), key=lambda f: f.feature_id):
        # Bug fix (crash): `Monster.NOMONSTER` (the "no monster" sentinel)
        # is a real, GM-selectable value of `guardian_monster` distinct
        # from `None` -- the webapp's own Feature editor offers it as a
        # literal dropdown option -- but `MONSTER_RUNTIME_PROFILE` has no
        # entry for it by design (models/monster.py's own docstring).
        # This `is None` check alone let NOMONSTER through to the bare
        # dict index below, crashing this function with an unhandled
        # KeyError the instant a GM set a Feature's guardian to "No
        # monster" + "Emboldened" -- an entirely ordinary editor action
        # -- on the very next turn's revenue processing, called
        # unconditionally for every kingdom-owned province.
        if (
            feature.guardian_monster is None
            or feature.guardian_monster is Monster.NOMONSTER
            or feature.looted
            or feature.magically_hidden
        ):
            continue
        if feature.guardian_state is not MonsterEngagementState.BOLD:
            continue

        profile = MONSTER_RUNTIME_PROFILE[feature.guardian_monster]
        if rng.random() >= MONSTER_RAID_ACTIVITY_CHANCE[profile.temper]:
            continue

        # Phase 679: the real Build_Raid_Profile/noarmy gate -- Get_Reply()'s
        # own deterministic reply for this (monster, feature) pair, consumed
        # before Thunderbird per NOARMY.md's own confirmed real gate order.
        reply = resolve_monster_raid_reply(feature.guardian_monster, feature.feature_id, feature.treasure)
        if reply is MonsterTalkReply.R_WFREE:
            continue

        if not thunder_used and divine_archangel_kingdom_id == kingdom_id and rng.random() < THUNDERBIRD_INTERVENTION_CHANCE:
            feature.guardian_state = MonsterEngagementState.MERCENARY
            thunder_used = True
            events.append(RaidEvent("thunderbird", province.coord, feature.feature_id, feature.guardian_monster, 0))
            continue

        damage = profile.average_hit_points * income // RAID_DAMAGE_DIVISOR + RAID_DAMAGE_FLAT_BONUS
        income -= damage
        events.append(RaidEvent("raid", province.coord, feature.feature_id, feature.guardian_monster, damage))

    return income, thunder_used, events


def apply_fulfill_pacification(feature: Feature) -> bool:
    """THUNDERBIRD.md section 4.2's own compiled pacification snippet
    (``AK.OVR`` raw ``0x1987C-0x19937``): ``IF fstate<>Calm THEN (IF
    fstate=Bold THEN Mercenary ELSE Calm)``. Per the user's own direct
    2026-08-29 choice, applied to ANY successfully-honored ``turn/
    encounter.py resolve_fulfill_honored()`` deal against a Feature's
    guardian, not gated on the real game's own narrower "was this
    specifically a stop-raiding promise" negotiation branch (`RUMORS.PAS
    Check_Raid`'s own 25th Talk-reply, gated on `fstate=Bold`, that this
    project's `MonsterTalkReply`/`TalkReplyOutcome` enum doesn't model)
    -- this project's own Fulfill mechanic is already deliberately
    abstract about deal content (see `turn/encounter.py`'s own module
    comment above `FULFILL_HELLISH_REFERENCE_ORDINAL`), so this reuses
    that same simplification rather than inventing new deal-type state.

    Returns ``True`` iff a transition actually happened (``guardian_
    state`` wasn't already ``CALM``).
    """

    if feature.guardian_state is MonsterEngagementState.CALM:
        return False
    feature.guardian_state = (
        MonsterEngagementState.MERCENARY
        if feature.guardian_state is MonsterEngagementState.BOLD
        else MonsterEngagementState.CALM
    )
    return True


def intimidation_packet_chance(damage: int, combat_temper: Temper, monster_base_hp: int) -> float:
    """``BOLD OK.txt`` section 9.5's own exact formula for one damage
    packet against a ``Bold`` guardian: ``min(1, damage*(4-temper)/
    mtbasehp)``. ``damage <= 0`` is always `0.0` (a miss/no-op packet
    can't intimidate). No explicit `Min(1,...)` exists in the compiled
    binary -- since `Random` is always in `[0,1)`, a ratio `>= 1` is
    already certain success without one; the `min()` here is purely a
    defensive clamp for callers, not a behavior difference.
    """

    if damage <= 0:
        return 0.0
    return min(1.0, damage * (4 - combat_temper.value) / monster_base_hp)


def roll_guardian_intimidation(
    feature: Feature, damage_packets: list[int], combat_temper: Temper, rng: random.Random
) -> bool:
    """``Check_Monster_Intimidation``'s own real per-encounter rolling
    (``BOLD OK.txt`` sections 9.1-9.8): every damage packet against a
    ``Bold`` guardian rolls independently via ``intimidation_packet_
    chance()``; the first success sets a sticky flag applied to
    ``guardian_state`` (``Bold -> Mercenary``) only here, at the
    encounter's own closure -- never mid-fight. Every packet is rolled
    regardless of whether an earlier one already succeeded (section
    9.8's own "ogni pacchetto... indipendente," matching real fidelity
    rather than an early-exit optimization).

    ``False`` immediately, no rolls consumed, unless ``feature.
    guardian_state`` is currently ``BOLD`` (section 9.2's own real
    precondition).
    """

    if feature.guardian_state is not MonsterEngagementState.BOLD:
        return False
    base_hp = MONSTER_RUNTIME_PROFILE[feature.guardian_monster].average_hit_points
    intimidated = False
    for damage in damage_packets:
        chance = intimidation_packet_chance(damage, combat_temper, base_hp)
        if chance > 0.0 and rng.random() < chance:
            intimidated = True
    if intimidated:
        feature.guardian_state = MonsterEngagementState.MERCENARY
    return intimidated


def guardian_undeterred(feature: Feature, took_damage: bool) -> bool:
    """``BOLD OK.txt`` section 10.4's own real ``_MUnDt`` precondition:
    the guardian took real damage this encounter (``took_damage``) but
    no intimidation packet ever succeeded, and it's still ``Bold``. Pure
    predicate -- ``_MUnDt`` never writes any state, the guardian simply
    stays ``Bold`` and can keep raiding.
    """

    return took_damage and feature.guardian_state is MonsterEngagementState.BOLD
