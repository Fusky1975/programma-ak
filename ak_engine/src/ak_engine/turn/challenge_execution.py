"""Executing a Challenge (rulebook [3.12] "Encounter Character") order -- Phase 50.

Reuses ``turn/encounter.py``'s combat core (Phase 48), the same way
``turn/battle_orchestrator.py``'s Duel wiring did (Phase 49) -- built
once, reused by whichever consumer is ready for it next.

**Fire Arrow (Phase 273)**: combat resolution now walks ``request.
tactics`` via ``turn/encounter.py resolve_encounter_combat()`` instead
of always calling ``resolve_melee_duel()`` directly -- a ``SHOOT``
tactic listed before ``MELEE`` genuinely fires first now, per [5.10]'s
"Special Encounter Plan" (Talk/Fulfill/Steal excluded, but Fire Arrow
and Melee both real Encounter Plan tactics). Previously ``Maneuver.
SHOOT`` was only ever consulted by ``has_combat_intent`` to decide
*whether* the King/Hero acceptance restrictions apply -- the actual
duel always resolved as Melee regardless, a real, previously
undocumented gap this phase closes. ``_leader_combatant`` now also
reads ``Ability.ARCHERY`` (previously left at ``Combatant``'s own
default of 0, which would have made Fire Arrow a guaranteed 0-free-
attacks no-op even once wired).

**[3.12] Encounter Character, quoted in full** (also quoted in
``turn/challenge_pursue_decode.py``'s own docstring):

    The character attempts to Encounter another character in the same
    province, to talk to him, steal from him or engage in personal
    combat. If a character wants to Encounter another character with
    combat in mind, there are some limitations. Heroes who don't lead
    armies can always be Encountered by other Heroes, but evade
    encounters from Kings 50% of the time. Kings only accept a
    non-peaceful encounter if both King and challenger attempt to
    Encounter each other in the same province in the same phase. Heroes
    who lead armies also do not accept encounters. If the encounter
    plan has no combat tactics or personal combat spells (including
    Charm), these restrictions do not apply.

``is_encounter_accepted`` implements that decision tree directly, no
guessing needed -- every branch has a concrete rulebook answer.

**``mutual_encounter`` is caller-supplied, not auto-detected**: knowing
whether the *target* King also ordered a Challenge back at the
challenger this same phase needs visibility into another leader's own
order, which ``turn/plan_dispatch.py``'s single-leader dispatch doesn't
have -- the same structural gap ``turn/turn_processor.py`` (Phase 45)
was built to close for Multiple Contingents and Practice's own
multi-character coordination (Phase 46). Wiring Challenge's mutual-
encounter detection into ``run_turn()`` is a natural follow-up, not
attempted this phase; ``execute_challenge`` defaults ``mutual_encounter``
to ``False`` when driven directly -- a documented, conservative choice
(a King target is never wrongly accepted when the caller can't actually
confirm mutuality).

**Combat-intent detection**: ``ChallengeRequest.tactics`` (already
decoded, ``turn/challenge_pursue_decode.py``) is checked for
``Maneuver.MELEE``/``Maneuver.SHOOT`` -- "If the encounter plan has no
combat tactics or personal combat spells (including Charm), these
restrictions do not apply" -- a peaceful plan (no combat tactics
present) always succeeds, skipping the King/Hero acceptance checks
entirely. Cast's own personal-combat-spell nuance *is* checked (Phase
290 addendum below, once Search's own spell-effect system existed to
classify it). Steal is deliberately never checked here -- not because
it's unmodeled (Phase 305 built it), but because [3.12]'s own text
names "combat tactics or personal combat spells" and Steal is neither;
see this function's own ``has_combat_intent()`` docstring and the
Phase 305 addendum's own "one combination the [5.5] text doesn't
cover" paragraph below for the full sourcing (**Phase 526 addendum**:
corrects this paragraph's own earlier "Steal is a separate, unmodeled
tactic" claim, stale since Phase 305).

**Unlike Duel's own special case ([7.1], Phase 49), a Challenge loser
*is* killed**: personal combat's generic rule ([5.0]: "until one
combatant is killed") applies here in full -- Duel's "only demoralizes
armies, never kills the commander" rule is specific to [7.1] and
doesn't generalize to every Encounter. A decisive loser is removed from
``state`` via ``GameState.remove_leader()``, the same mechanism Cast's
own Kill_Enemy execution already uses (Phase 29).

**Wired into ``plan_dispatch.py``'s CHALLENGE dispatch since Phase 54**
(this paragraph's own earlier "stays decode-only" claim predates that
wiring, stale since): ``_dispatch_challenge()`` calls ``execute_
challenge()`` directly for every real CHALLENGE phase. ``mutual_
encounter`` still defaults to ``False`` at that single-leader dispatch
layer (a single leader's own dispatch has no visibility into whether
the target also ordered a Challenge back this same phase) -- Phase 56
closes that separately, one level up: ``turn/turn_processor.py
_dispatch_mutual_encounter()`` detects a real same-phase reciprocal
Challenge/Pursue pair before either leader is dispatched individually,
and resolves the pair as one shared encounter with ``mutual_encounter=
True``.

**Phase 290 addendum -- Personal-Combat spells wired in, generalized for
a leader-vs-leader Encounter.** ``turn/search_execution.py``'s own
Phase 289 addendum flagged this module's own combat resolution as still
Melee/Fire-Arrow-only, with a stale docstring claim above ("classifying
which spells count as personal combat spells needs a spell-effect
system this project doesn't have") that predates Phase 209-238 actually
building that system for Search. ``ChallengeRequest.tactics`` already
decodes a ``CAST`` entry's own spell id via the shared ``SearchTactic``
type (``turn/challenge_pursue_decode.py``'s own ``_TACTICS_WITH_SUB_
OBJECT``) -- only the *effect* was never dispatched, since ``resolve_
encounter_combat()`` (the walk this module previously called) only
ever recognizes ``Maneuver.SHOOT``/``MELEE``, silently skipping every
other tactic including ``CAST``.

``_resolve_personal_combat_cast()`` below is **not** a straight reuse of
``turn/search_execution.py _resolve_cast_tactic()`` -- that function is
a private closure tied to Search's own concepts (a ``Feature``'s
guardian monster, ``MONSTER_MAGIC_ABILITIES``, a rolled monster combat
stat block). An Encounter/Pursue combatant is *always* another leader,
never a monster, so every one of that function's own "target is a
monster" branches is structurally unreachable here -- this is a
genuine simplification, re-derived branch-for-branch from Search's own
"target is a leader" branches (the ``else`` half of each ``if
target_is_monster: ... else: ...``), not a guess at new behavior:

- **Holy Symbol/Spiritwrack/Hand of Death's own Undead-or-Anti-Holy
  eligibility** reads straight off ``target_leader.alignment`` (no
  species lookup possible or needed).
- **Telekinetic Storm/Fireball's own submarine-monster immunity** never
  applies (no leader is ever "submarine") -- always ``target_is_immune=
  False``.
- **Ice Suspension's own ghost/demon-immune and flying-monster branches**
  never apply either -- a leader target always falls through to the
  freeze-or-slow HP-threshold branch.
- **Mirror-Image/Illusory Hero's own opponent-intelligence tier** is
  always ``MIRROR_IMAGE_LEADER_INTELLIGENCE_TIER_DEFAULT`` (Medium
  Human, corrected from High Human by Phase 470 -- see that constant's
  own docstring in ``turn/encounter.py``) plus the caster's own Sage/
  Illusion-driven bonus -- the same branch Search already uses for its
  own leader-target case.
- **Gate Demon** still summons a real monster ``Combatant`` (the demon
  itself, not the opponent) via ``MONSTER_COMBAT_STATS``/``roll_gate_
  demon_type()`` -- this part is identical to Search's own code, a
  monster stat lookup for the *summoned creature*, unrelated to the
  leader-vs-leader opponent classification above.
- **Lava Pool's own speed-keyed escape chance** defaults to
  ``MonsterSpeed.MEDIUM``, per [5.6]'s own text Search already reads
  this way for a leader target ("medium-speed monsters or other
  characters is a 50-50 proposition").
- **Augur Combat's "cast first" branch** (silent simulation -> courage-
  gated shirk) is wired identically to Search's own leader-caster case
  -- ``caster_is_leader`` is unconditionally true here (nothing but a
  leader ever initiates a Challenge/Pursue). **The "cast later -> acts
  as Flee" branch is now wired too (Phase 743)**, via this module's own
  real ``Maneuver.FLEE`` mechanic below -- previously a genuine, sourced
  gap (no Flee tactic or [5.6] base-chance table existed anywhere in
  this module or ``turn/pursue_execution.py``).
- **``Maneuver.FLEE`` (Phase 743, rulebook [5.6])**: "The chance of
  fleeing from fast monsters is 20%, from medium-speed monsters or
  other characters 50%, and slow monsters can be escaped from 80% of
  the time." A leader-vs-leader Flee here always resolves against
  ``FLEE_CHANCE[MonsterSpeed.MEDIUM]`` ("... or other characters") --
  no per-unit speed lookup is needed, the same reading the Lava Pool
  branch above already established. ``FLEE_CHANCE``/``effective_flee_
  chance()``/``_has_air_elemental_familiar()`` are duplicated verbatim
  from ``turn/search_execution.py``'s own copies (Phase 169/286/312/
  515/665) -- this project's own established "small, duplicated per-
  consumer" convention between these two peer modules (neither imports
  from the other anywhere; only genuinely shared primitives like
  ``resolve_augur_combat()`` live in ``turn/encounter.py``). A failed
  roll falls through to the plan's next tactic, matching [11.3]'s own
  worked example ("CA-IN, ST, FL, ME"). **Deliberately still out of
  scope**: the *target's* own SEP-driven Flee agency (``target_
  tactics`` today only ever peeks for leading ``CAST`` tactics) --
  wiring Flee only for the primary walked ``tactics`` list matches
  every other tactic in this loop's own existing scope; a genuinely
  Flee-capable target SEP is a separate, larger follow-up.
  ``turn/pursue_execution.py``'s own armyless case inherits this for
  free via the shared ``resolve_challenge_combat()`` call, no code
  change needed there.

**Phase 292 addendum -- the real round-based range engine, and spell
disruption, both now wired.** ``turn/search_execution.py``'s own Phase
289 addendum (and this module's own docstring, until now) both flagged
disruption as structurally unwireable without "the same round-based,
three-``CombatRange`` state machine ``turn/encounter.py``'s own module
docstring has flagged as unbuilt since Phase 60/179/209-211/237-238."
**User direction, confirmed via ``AskUserQuestion``**: build that real
engine (rather than a documented approximation or leaving the gap open)
here in ``resolve_challenge_combat()`` specifically -- ``turn/
search_execution.py``'s own richer tactic set (Steal/Talk/Fulfill/
Scout/Use_MI/Beg, interleaved with Cast/Melee/Shoot) is explicitly
**out of scope**, a distinct future phase, not attempted alongside this
one. See ``resolve_challenge_combat()``'s own docstring for the full
range-tracking design, and ``turn/encounter.py``'s own Phase 292
addendum for the corrected disruption formula itself (RULES.AK [5.1]:
"3 hit points will disrupt your spell 50% of the time, while a missed
swing will disrupt you 30% of the time" -- **also user-confirmed via
``AskUserQuestion``** as a linear-on-damage rate, replacing this
project's own earlier "20% cumulative per hit" paraphrase, which did
not match the primary source once located and read directly).

**Charm and Words of Healing** both need no monster-related
simplification at all -- Charm's "guaranteed Flee" (Phase 529 addendum:
unless the target's own Kingdom holds Discovery.ANALYTICAL_PSYCHOLOGY,
in which case the spell is simply ineffective -- see ``_resolve_
personal_combat_cast``'s own Phase 529 comment) and Words of Healing's
"heal to ``CHARACTER_HIT_POINTS``" already only ever reference the
caster.

**A successful Charm/Augur-Combat-first flee needs a new outcome this
module's own result types never had**: ``ChallengeExecutionResult``/
``PursueExecutionResult`` (``turn/pursue_execution.py``) both gain a
new ``fled: bool = False`` field, the same "won, lost, or nobody died"
tri-state ``SearchExecutionResult.fled`` already models for Search --
default ``False`` keeps every existing caller and test unaffected.

**``resolve_challenge_combat()``** replaces the previous raw
``resolve_encounter_combat([tactic.maneuver for tactic in request.
tactics], ...)`` call in both ``execute_challenge`` (here) and
``execute_pursue`` (``turn/pursue_execution.py``, which imports this
function the same way it already imports ``has_combat_intent``/``is_
encounter_accepted``) -- it walks the *full* ``SearchTactic`` list
(not just each entry's own ``.maneuver``), dispatching ``CAST`` through
``_resolve_personal_combat_cast()`` and falling through to Melee/Fire
Arrow exactly as ``resolve_encounter_combat()`` already did for every
other tactic, including the same "exhausted list defaults to Melee"
rule. A stat-modifier spell (Spiritwrack, Invisibility, Holy Symbol
against a non-Undead target, etc.) that grants ``bonus_unanswered_
attacks`` (Psychic Blast, Ice Suspension's own "slowed" branch) has
those bonus swings resolved immediately via ``_consume_bonus_attacks()``
-- the same "resolved right after the CAST tactic that granted them"
rule Search's own docstring already establishes, simplified here since
the bonus attacker is always the caster and the bonus defender is
always the target (no monster-side complexity to thread through).

**Phase 457 -- Add_Experience's own Thief call site.** ``AKGEN_reverse_
engineering_report (2).md`` SS3.3's own table gives Thief a fixed,
fully-sourced base value (15, unlike the "variable"/"contextual" entries
every other ability's own row carries) for "furto e azioni avanzate di
banditry/piracy" (theft and advanced banditry/piracy actions). Two real,
non-Practice-triggered "qualifying theft event" moments already exist in
this project, both already sitting next to the identical Phase 442
``MeritTally.successful_thefts`` credit the dossier's own Prince of
Thieves formula names as "two separate success paths" -- this module's
own ``_apply_successful_theft()`` (character-vs-character Steal) and
``turn/search_execution.py _resolve_steal()``'s own success branch
(guarded-feature Steal) -- so both now also call ``turn/experience.py
add_experience(thief, Ability.THIEF, 15, rng)``. **Not** wired here:
Practice's own Banditry/Piracy side effects (``turn/practice_execution.
py``'s own SS2.5 addendum) -- those fire only as a byproduct of a ``PR
TH`` session, whose own skill growth is already fully accounted for by
Practice's own credit mechanism (SS2's general rule); wiring Add_
Experience there too would double-credit the same session. Only the two
genuine Steal-tactic successes above are events *Practice never already
covers*, and are read here as the real, distinct trigger SS3.3's own
"furto" half of that table row refers to -- a documented interpretation
of a summary description, not a literal quote of the compiled call site
(the same category of judgment call this project's own "eligibility
lives in the formula, not the loop" and similar unsourced-but-documented
choices already fall into elsewhere).

**Phase 692 addendum**: Banditry/Piracy's own real gold-looting effect
(``turn/practice_execution.py _maybe_raid_as_bandit()``) is now wired,
but it credits ``Ability.SPY`` experience (Banditry/Piracy's own real
text: "This action also counts as a normal 'Spy' action in all
respects"), not ``Ability.THIEF`` -- a separate counter from the one
this addendum's own "don't double-credit THIEF" reasoning above is
about, so there is no conflict between the two.

**Phase 697 -- `AdvancedAbility.SPY_BRAINWASH`.** "When the spy uses
the Talk tactic on any hero, that character will move one step closer
in alignment to the Spy's alignment. Not usable on Kings." Wired the
same way, at the same two ``has_talk_tactic`` call sites, as
``_apply_bravest_talk_inspiration()`` right below the Phase 103 note
above -- see ``_apply_spy_brainwash_alignment_shift()``'s own docstring.

**Phase 700 -- `AdvancedAbility.LONG_RANGE_ARCHERY`.** Resolves a
"genuinely ambiguous" flag from Phase 520/later surveys: ``resolve_
challenge_combat()``'s own ``SHOOT`` branch now lets a caster holding
this ability fire from Spell Range itself (half accuracy, one-sided --
see ``turn/encounter.py resolve_fire_arrow_duel()``'s own Phase 700
addendum) instead of the ordinary unconditional close-to-Bow-Range.
``SHORT_RANGE_ARCHERY`` (fire at Melee Range) is untouched by this
phase -- see that same addendum. **Phase 719 -- ``turn/search_
execution.py``'s own separate, duplicated ``CombatRange`` engine now
wires both abilities too**, adapted for a real structural difference
(no intermediate Bow-Range step exists in that engine) -- see that
module's own Phase 719 addendum.
"""

from __future__ import annotations

from contextvars import ContextVar

from collections.abc import Callable, Sequence

import copy
import random
from dataclasses import dataclass, field, replace

from ak_engine.models.advanced_ability import LAVA_POOL_IMMUNE_MONSTERS, AdvancedAbility, knows_spell
from ak_engine.models.alignment import ALIGNMENT_BY_ORDINAL, ALIGNMENT_ORDINAL, Alignment
from ak_engine.models.discovery import Discovery
from ak_engine.models.treasure import ENHANCED_CHARM_ELIGIBLE_CATEGORIES, TREASURE_CATEGORY, Treasure
from ak_engine.models.enums import Ability, Maneuver, Spell
from ak_engine.models.item import ItemInstance
from ak_engine.models.game_state import ANALYTICAL_PSYCHOLOGY_REFUSAL, GameState, LeaderState
from ak_engine.models.monster import (
    HAND_OF_DEATH_ANTI_HOLY_MONSTERS,
    HAND_OF_DEATH_IMMUNE_MONSTERS,
    KILL_ENEMY_UNKILLABLE_MONSTERS,
    ICE_SUSPENSION_FLYING_MONSTERS,
    ICE_SUSPENSION_IMMUNE_MONSTERS,
    MONSTER_COMBAT_STATS,
    MONSTER_MAGIC_ABILITIES,
    MONSTER_NAMES,
    MONSTER_RUNTIME_PROFILE,
    SPIRITWRACK_ANIMAL_INTELLIGENCE_MONSTERS,
    SPIRITWRACK_MECHANICAL_MONSTERS,
    SPIRITWRACK_UNDEAD_MONSTERS,
    SUBMARINE_MONSTERS,
    Monster,
    MonsterSpeed,
    monster_reads_as_mechanical,
    roll_gate_demon_type,
    roll_monster_alignment,
)
from ak_engine.models.office import Office
from ak_engine.models.race import HUMANOID_RACES
from ak_engine.models.sex import Sex
from ak_engine.models.temper import Temper, raise_temper_one_level
from ak_engine.models.valhalla import VALHALLA_VISITOR_LEADER_ID
from ak_engine.turn.expenses import leader_pay
from ak_engine.turn.leader_queries import find_king_of_kingdom
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
from ak_engine.turn.discovery_effects import (
    arcane_valor_hit_points_bonus,
    effective_skill_level,
    equipped_combat_weapon,
    holder_is_immune_to_spell,
    holds_bow_of_elven_kings,
)
from ak_engine.models.monster_encounter_plan import hold_charm_in_reserve
from ak_engine.turn.encounter import (
    monster_is_dying,
    take_temper_switches,
    take_unanswered_round_kind,
    SUMMON_SPELLS,
    CHARACTER_HIT_POINTS,
    FIRE_ARROW_DAMAGE_RANGE,
    INFRARED_GOGGLES_HIT_CHANCE_MULTIPLIER,
    INVISIBILITY_HIT_CHANCE_MULTIPLIER,
    MIRROR_IMAGE_LEADER_INTELLIGENCE_TIER_DEFAULT,
    MIRROR_IMAGE_MONSTER_INTELLIGENCE_TIER,
    STEAL_THIEF_MASTERY_ABILITIES,
    PERSONAL_COMBAT_SPELL_ABILITY,
    combat_cast_slot_refusal,
    combat_spell_ability,
    PERSONAL_COMBAT_SPELL_SELF_ONLY,
    Combatant,
    CombatRange,
    EncounterCombatResult,
    MirrorImageIntelligenceTier,
    FireArrowShot,
    fire_arrow_shot_count,
    MeleeSwing,
    apply_temper_melee_setup,
    control_temper_adjust,
    mercy_chance,
    wield_weapon,
    archery_free_attack_bonus,
    blocks_cast_and_archery,
    cannot_cast,
    bow_of_elven_kings_archery_damage_bonus,
    bow_of_elven_kings_archery_hit_bonus,
    control_undead_anti_holy_resist_chance,
    initiative_tiebreak,
    melee_swing_terms,
    monsters_alive_in_world,
    melee_mastery_damage_bonus,
    combine_melee_hit_multipliers,
    melee_mastery_offensive_hit_multiplier,
    weapon_melee_damage_bonus,
    weapon_offensive_hit_multiplier,
    resolve_refusal_to_meet,
    control_undead_failure_new_hit_points,
    weapon_defensive_hit_multiplier,
    holy_symbol_hit_chance,
    ICE_SUSPENSION_FROZEN_BONUS_ROUNDS,
    ice_suspension_is_frozen,
    roll_ice_suspension_flying_bonus_rounds,
    roll_ice_suspension_flying_crash_damage,
    ice_suspension_slowed_bonus_rounds,
    illusory_hero_alignments_are_implacably_hostile,
    loot_defeated_leader,
    AUGUR_COMBAT_SPELL_SCHOOLS,
    AugurCombatProfile,
    augur_combat_shirks,
    augur_detail,
    augur_combat_win_estimate,
    meeting_refusal_by_estimate,
    augur_profile_for_monster,
    weapon_grants_auto_invisibility,
    resolve_fire_arrow_duel,
    resolve_gate_demon_refusal,
    resolve_hand_of_death_channel,
    resolve_illusory_hero_duel,
    lava_pool_leader_speed,
    resolve_lava_pool_escape,
    mark_summoned_duel,
    resolve_melee_duel,
    resolve_mirror_image_duel,
    resolve_one_melee_round,
    kill_enemy_backfires,
    kill_enemy_retaliator_hit_points,
    resolve_personal_combat_spell_cast,
    resolve_reactive_melee_swing,
    resolve_spell_disruption,
    resolve_spell_disruption_from_missed_attack,
    resolve_steal_attempt,
    resolve_steal_character_item_transfer,
    resolve_steal_evasion,
    resolve_words_of_healing_disruption,
    resolve_words_of_healing_disruption_from_missed_attack,
    try_consume_combat_cast_slot,
    roll_fireball_damage,
    roll_holy_symbol_undead_damage,
    roll_melee_attack,
    roll_psychic_blast_stun_rounds,
    roll_telekinetic_storm_caster_damage,
    spell_damage_after_armor,
    roll_telekinetic_storm_victim_damage,
    spiritwrack_melee_damage_reduction,
    steal_ransom_amount,
    treasury_raid_amount,
    words_of_healing_heal,
)
from ak_engine.turn.experience import add_experience
from ak_engine.turn.office_holder import cached_office_holder_leader_id, resolve_office_holder
from ak_engine.turn.sensed_traits import sensed_traits, spy_exact_roll
from ak_engine.turn.search_decode import SearchTactic
from ak_engine.turn.sickness import make_sick
from ak_engine.turn.sep_decode import plan_intent, sep_accepts_challenge, target_uses_special_encounter_plan
from ak_engine.turn.hire_pay import required_pay
from ak_engine.turn.command_experience import award_talk_experience
from ak_engine.turn.weapon_switch import (
    WAND_CAST_SKILL_LEVEL,
    split_opening_weapons,
    wand_cast_tactic,
    wand_is_charged,
    weapon_of_tactic,
)

_COMBAT_MANEUVERS = frozenset({Maneuver.MELEE, Maneuver.SHOOT})

# plan_needs_combat_dispatch()'s own widening set -- neither Maneuver
# counts as "combat intent" under has_combat_intent()'s [3.12]-scoped
# definition, but both still need real dispatch to fire at all.
_COMBAT_DISPATCH_MANEUVERS = frozenset({Maneuver.STEAL, Maneuver.GIVE})

SUMMON_READY = "summon_ready"  # the probe result: this summon would have taken effect

# Office.NECRO_MAGE's own Imp familiar (Phase 666, `models/office.py
# OFFICE_TITLE_DESCRIPTION`): "25% magic resistance, meaning that 25% of
# the spells cast against <2 will fail."
NECROMANCER_MAGE_SPELL_RESIST_CHANCE = 0.25


def _necromancer_mage_resists_spell(state: GameState, target_leader_id: int, rng: random.Random) -> bool:
    """Same single checkpoint `holder_is_immune_to_spell()` already
    established (post-success, pre-effect, excluding `PERSONAL_COMBAT_
    SPELL_SELF_ONLY` and a `None` target) -- the caller checks the
    Anti-Magic Amulet first (a static, rng-free fact) and only calls
    this when it doesn't already explain the miss, so a non-titleholder
    never consumes a roll (every pre-Phase-666 caller/test unaffected).
    Duplicated in `turn/search_execution.py`, this project's own
    established "small per-consumer lookup" convention (see this
    module's own `_leader_combatant()` docstring).
    """

    holder = resolve_office_holder(state, Office.NECRO_MAGE)
    if holder is None or holder.leader_id != target_leader_id:
        return False
    return rng.random() < NECROMANCER_MAGE_SPELL_RESIST_CHANCE


# Phase 743: rulebook [5.6] Flee, transcribed verbatim -- "The chance of
# fleeing from fast monsters is 20%, from medium-speed monsters or other
# characters 50%, and slow monsters can be escaped from 80% of the time."
# Duplicated from `turn/search_execution.py`'s own copy (Phase 169) --
# see that module's own docstring for the full sourcing of every bonus
# below. A leader-vs-leader Flee here always uses `MonsterSpeed.MEDIUM`
# ("... or other characters") -- no per-unit speed lookup is needed,
# the same reading `_resolve_personal_combat_cast()`'s own Lava Pool
# branch already uses for this exact reason.
# AK.OVR: 50 + 30 x (own speed - the pursuer's + 1) for a game started after April 1996 (author's ruling 2026-12-06):
# the "+1" is the rules-version switch, so the old 20/50/80% table of [5.6] becomes 50/80/100%.
FLEE_CHANCE: dict[MonsterSpeed, float] = {
    MonsterSpeed.FAST: 0.50,
    MonsterSpeed.MEDIUM: 0.80,
    MonsterSpeed.SLOW: 1.00,
}

# Rulebook [5.6] Weak-Temperament/Invisibility/Melee-Evasion flee bonuses
# -- see `turn/search_execution.py`'s own Phase 286/312/515 addenda for
# the full sourcing (including the Cowardly extension and the +30%-vs-
# +20% rulebook contradiction, resolved in favor of +30%).
WEAK_TEMPER_FLEE_CHANCE_BONUS = 0.30
WEAK_FLEE_TEMPERS = frozenset({Temper.CAUTIOUS, Temper.COWARDLY})
# Already inside the post-April-1996 base chance above (the same switch): nothing more for an invisible character.
INVISIBILITY_FLEE_CHANCE_BONUS = 0.0
MELEE_EVASION_FLEE_CHANCE_BONUS = 0.30
# AK.OVR 0xCEFD: ``50 + 30 x (own speed - chaser's speed - ally + ...)``, where ``ally`` is 1 when the two characters
# belong to the same Kingdom or to allied Kingdoms (relation 2 or more): a character runs 30 points worse from an
# ally than from anybody else.
ALLIED_FLEE_CHANCE_PENALTY = 0.30
# The same formula counts the chaser's speed too, and a character's speed is 2 + one per Melee Evasion slot (AK.OVR
# 0x4CAC: ``2 + abilities(Melee Evasion)``): running from a character who has Melee Evasion costs the runner as many
# points as his own Melee Evasion gains him.
CHASER_MELEE_EVASION_FLEE_CHANCE_PENALTY = 0.30


def effective_flee_chance(
    base_chance: float,
    *,
    temper: Temper | None,
    is_invisible: bool,
    has_melee_evasion: bool = False,
    has_air_elemental_familiar: bool = False,
    allied_with_opponent: bool = False,
    opponent_has_melee_evasion: bool = False,
) -> float:
    """``allied_with_opponent`` lowers the chance by ``ALLIED_FLEE_CHANCE_PENALTY`` and
    ``opponent_has_melee_evasion`` (the chaser is a character with Melee Evasion) by
    ``CHASER_MELEE_EVASION_FLEE_CHANCE_PENALTY`` (AK.OVR 0xCEFD).

    Phase 286 (via Phase 743): applies the Weak-Temperament,
    Invisibility, Melee Evasion, and Air Elemental flee bonuses to a
    base [5.6] chance. Duplicated verbatim from `turn/search_execution.
    py`'s own copy -- see that module's own Phase 286/515/665 addenda
    for the full sourcing, the additive-not-multiplicative reasoning,
    and the Cautious-plus-Cowardly extension. Clamped to 1.0.
    """

    if has_air_elemental_familiar:
        return 1.0
    bonus = WEAK_TEMPER_FLEE_CHANCE_BONUS if temper in WEAK_FLEE_TEMPERS else 0.0
    if is_invisible:
        bonus += INVISIBILITY_FLEE_CHANCE_BONUS
    if has_melee_evasion:
        bonus += MELEE_EVASION_FLEE_CHANCE_BONUS
    if allied_with_opponent:
        bonus -= ALLIED_FLEE_CHANCE_PENALTY
    if opponent_has_melee_evasion:
        bonus -= CHASER_MELEE_EVASION_FLEE_CHANCE_PENALTY
    return max(0.0, min(1.0, base_chance + bonus))


def personal_combat_pagan_bonus_applies(state: GameState, leader: LeaderState | None, ability: Ability) -> bool:
    """The +10% of a Pagan Kingdom's Order of Mages on a Personal-Combat cast (AK.OVR 0x027B).

    A caster of a Pagan Kingdom gets it on every spell *except White Magic* ([3.10]); a White Magic spell gets it only
    when the caster's Kingdom holds the Pagan King title (the original compares the Kingdom of the caster with that of
    ``holders[Paganking]``, its table of title holders -- the same perk ``turn/cast_execution.py`` gives Action
    spells). An independent character has no Kingdom and never gets it.

    Not applied here: the original also requires the caster's own alignment to be Pagan, so a character of another
    outlook serving a Pagan Kingdom would not get it. **Ruling of the project's owner**: all the heroes of a Pagan
    Kingdom, besides its King, get the +10%, whatever their own alignment ("all characters of that Realm").
    """

    if leader is None or leader.kingdom_id is None:
        return False
    kingdom = state.kingdoms.get(leader.kingdom_id)
    if kingdom is None or kingdom.alignment is not Alignment.PAGAN:
        return False
    if ability is not Ability.WHITE:
        return True
    holder = resolve_office_holder(state, Office.PAGAN_KING)
    if holder is None:
        return False
    holder_leader = state.leaders.get(holder.leader_id)
    return holder_leader is not None and holder_leader.kingdom_id == leader.kingdom_id


def _leaders_are_allied(state: GameState, leader: LeaderState | None, other: LeaderState | None) -> bool:
    """AK.OVR 0x1B21 (with the first two flags off): the two characters serve the same Kingdom or Kingdoms that are
    allied. An independent character (no Kingdom) is nobody's ally."""

    if leader is None or other is None:
        return False
    return state.is_allied(leader.kingdom_id, other.kingdom_id)


def _flee_base_chance(target_monster: Monster | None) -> float:
    """The chance of running from what chases: a wandering monster's own speed (``MONSTER_COMBAT_STATS``, equal to the
    original's per-species speed table for all 60 species -- fast 50%, medium 80%, slow 100%), or the medium one of
    "other characters" for a leader."""

    if target_monster is None or target_monster not in MONSTER_COMBAT_STATS:
        return FLEE_CHANCE[MonsterSpeed.MEDIUM]
    return FLEE_CHANCE[MONSTER_COMBAT_STATS[target_monster].speed]


def _chaser_has_melee_evasion(target_leader: LeaderState | None, target_monster: Monster | None) -> bool:
    """The leader a character runs from has Melee Evasion (a wandering monster's stand-in leader has no talents:
    its speed is the species')."""

    return (
        target_leader is not None
        and target_monster is None
        and AdvancedAbility.MELEE_EVASION in target_leader.advanced_abilities
    )


def _has_air_elemental_familiar(state: GameState, leader_id: int) -> bool:
    """Office.ELE_MAGE's own Air Elemental familiar (Phase 665) -- "<2",
    the titleholder personally, not his whole Kingdom. Duplicated from
    `turn/search_execution.py`'s own copy, this project's own established
    "small per-consumer lookup" convention.
    """

    holder = resolve_office_holder(state, Office.ELE_MAGE)
    return holder is not None and holder.leader_id == leader_id


def _resolve_cast_disruption(pending_cast: SearchTactic | None, damage: int, rng: random.Random) -> bool:
    """Phase 730: rolls whether a queued ``CAST`` tactic is disrupted this
    round by damage (or a missed/dodged attack, ``damage <= 0``) --
    ``resolve_spell_disruption()``/``resolve_spell_disruption_from_
    missed_attack()`` for every spell except Words of Healing, whose own
    halved rate (``turn/encounter.py``'s Phase 200 addendum) was computed
    but never actually reached either roll here (Phase 655's own
    correction). Duplicated verbatim in `turn/search_execution.py`, this
    project's own established "small per-consumer lookup" convention.
    """

    if pending_cast is not None and pending_cast.wand_item_id is not None:
        return False  # [5.1]: a magic item's spell succeeds by itself, a blow does not dissolve it
    is_words_of_healing = False
    if pending_cast is not None:
        try:
            is_words_of_healing = Spell(pending_cast.sub_object) is Spell.HEAL
        except ValueError:
            is_words_of_healing = False
    if is_words_of_healing:
        if damage > 0:
            return resolve_words_of_healing_disruption(damage, rng)
        return resolve_words_of_healing_disruption_from_missed_attack(rng)
    if damage > 0:
        return resolve_spell_disruption(damage, rng)
    return resolve_spell_disruption_from_missed_attack(rng)


def has_combat_intent(request: ChallengeRequest, state: GameState | None = None, leader_id: int | None = None) -> bool:
    """Rulebook [3.12]: "If the encounter plan has no combat tactics or personal combat
    spells (including Charm), these restrictions do not apply." True if
    any decoded tactic is Melee, Fire Arrow, or a ``CAST`` tactic whose
    own sub-object decodes to a real ``Spell`` -- see module docstring's
    own Phase 290 addendum for why *every* ``CAST`` tactic inside an
    Encounter Plan is necessarily attempting a Personal-Combat spell
    (Action-Cast spells never appear here, only as a top-level
    ``ActionCode.CAST`` phase, confirmed against all real sample data
    elsewhere in this project) -- no further classification is needed.

    **Steal isn't checked here, deliberately -- not because it's
    unmodeled** (``Maneuver.STEAL`` has been a real, wired tactic since
    Phase 305), **but because [3.12]'s own English text scopes this
    check to "combat tactics or personal combat spells," and Steal is
    neither.** ``turn/challenge_execution.py``'s own module docstring
    (Phase 305 addendum, "one combination the [5.5] text doesn't cover")
    already establishes this reading in detail: Steal's ability to fire
    at all is never gated on ``has_combat_intent``, only its own success
    *chance* is (per [3.12]'s separate halving clause, itself still
    unaddressed -- see that same addendum). **Phase 526 addendum**:
    this paragraph itself used to read "a separate, still-unmodeled
    tactic," which stopped being true at Phase 305 -- corrected here
    rather than silently rewritten, matching this project's own
    "correct via addendum" convention.
    """

    for tactic in _with_wand_casts(request, state, leader_id):
        if tactic.maneuver in _COMBAT_MANEUVERS:
            return True
        if tactic.maneuver is Maneuver.CAST:
            try:
                Spell(tactic.sub_object)
            except (TypeError, ValueError):
                continue
            return True
    return False


def _with_wand_casts(request: ChallengeRequest, state: GameState | None, leader_id: int | None) -> list[SearchTactic]:
    """The plan with a Use Item naming a wand read as the Cast of its spell (a personal combat spell like any other);
    without ``state`` the plan as written."""

    if state is None:
        return list(request.tactics)
    return [wand_cast_tactic(state, leader_id, tactic) for tactic in request.tactics]


def has_hostile_combat_intent(
    request: ChallengeRequest, state: GameState | None = None, leader_id: int | None = None
) -> bool:
    """What lifts the [3.12] King / army-leader limits: a plan with a combat tactic or a personal combat spell, **except** a
    cast of Invisibility -- the thief's own stealth spell (the rulebook's "CA-IN, ST, FL" plan) attacks nobody. Without
    this, the standard thief plan could never meet a King or a Hero who leads an army (user report 2026-12-21: "Encounter
    always fails against Kings and Heroes"). Inferred reading, not in the original: the rulebook speaks of "combat
    tactics or personal combat spells" without saying whether a defensive spell counts."""

    for tactic in _with_wand_casts(request, state, leader_id):
        if tactic.maneuver in _COMBAT_MANEUVERS:
            return True
        if tactic.maneuver is Maneuver.CAST:
            try:
                spell = Spell(tactic.sub_object)
            except (TypeError, ValueError):
                continue
            if spell is not Spell.INVISIBILITY:
                return True
    return False


def plan_needs_combat_dispatch(
    request: ChallengeRequest, state: GameState | None = None, leader_id: int | None = None
) -> bool:
    """``has_combat_intent(request)`` widened for Steal and Give --
    neither counts as "combat intent" by that function's own [3.12]-
    scoped definition, but both still need to reach ``resolve_
    challenge_combat()`` to fire at all (Steal's own dispatch, Give's
    own item transfer). Without this widening, a Steal- or Give-only
    plan hits the early peaceful-bypass return both real callers
    (``execute_challenge()``, ``execute_pursue()``) make around that
    early return, and never reaches real dispatch.

    One shared function for both callers, rather than each
    independently re-deriving this same OR -- Steal's own gap here was
    found and fixed at both call sites independently on the same day
    (2026-11-01); a single shared check means a third Maneuver needing
    the same treatment only has to be added to
    ``_COMBAT_DISPATCH_MANEUVERS`` below, not to every caller.

    **2026-11-06 -- now reused by ``turn/patrol_execution.py
    execute_patrol()`` too.** Until this addendum, Patrol never
    dispatched into ``resolve_challenge_combat()``'s own tactic walk at
    all (its own post-gate path was a single, unconditional ``resolve_
    melee_duel()`` call, no Steal/Give handling of any kind) -- widening
    its gate here alone, without also switching its combat resolution
    to this same function, would have silently forced a melee fight onto
    a GM's own deliberately peaceful Steal- or Give-only Patrol plan
    instead of actually making either tactic fire, a worse behavior
    change than the gap it would "fix." ``execute_patrol()`` now does
    both together -- this gate *and* ``resolve_challenge_combat()``
    itself, the same pairing Pursue's own armyless case already uses --
    so Patrol genuinely gains Steal/Give dispatch, not just a wider gate
    in front of the same narrow duel.
    """

    return has_combat_intent(request, state, leader_id) or any(
        tactic.maneuver in _COMBAT_DISPATCH_MANEUVERS for tactic in request.tactics
    )


def target_evades_via_sense_danger(state: GameState, target: LeaderState, challenger: LeaderState) -> bool:
    """Phase 706 -- ``AdvancedAbility.SENSE_DANGER_TALENT``'s own real
    description: "The Psychic is able to sense the approach of
    dangerous enemies... encounters with unfriendly characters can be
    avoided 50% of the time. It is used only when the Flee tactic is
    the first one in the special encounter plan." True only when the
    *target* holds the ability, the *challenger* isn't a friend (same
    Kingdom or formally allied, ``GameState.is_allied()``), and the
    target's own real Special Encounter Plan leads with ``Maneuver.
    FLEE`` -- ``sep_accepts_challenge()`` (Phase 669) already reduces
    to exactly that condition (``False`` iff Flee is the plan's own
    first tactic), the same primitive ``rulebook [5.10]``'s own Duel-
    trigger logic reuses. ``target_uses_special_encounter_plan()``
    (Phase 674, "used in every Encounter... only when the target
    commands no armies") gates whether the target's own SEP is even in
    play at all -- an army-commanding target's plan is never consulted
    here either, matching that same rulebook scoping rather than
    inventing a separate one.

    The "random encounters" half of this ability's own text has no
    consumer to gate -- this project has no monster/random-encounter-
    generation mechanism at all (confirmed by the SEP roadmap's own
    investigation) -- so only the "unfriendly characters" half is
    modeled here, deliberately, not silently.
    """

    if AdvancedAbility.SENSE_DANGER_TALENT not in target.advanced_abilities:
        return False
    if state.is_allied(target.kingdom_id, challenger.kingdom_id):
        return False
    target_sep = list(target.special_encounter_plan) if target_uses_special_encounter_plan(state, target) else []
    return not sep_accepts_challenge(target_sep, state)


def king_challenge_evasion_applies(
    state: GameState, challenger: LeaderState, target: LeaderState, request: ChallengeRequest
) -> bool:
    """Phase 793 -- `Desktop/LCHALL.md` (a disassembly of `ResolveChallenge`,
    `AK.EXE raw 0xD68C-0xDAB3`) shows [3.12]'s own "evade encounters from
    Kings 50% of the time" is not a coin flip in the real engine
    (`D89E-D8F4`). It's a deterministic alternation for this exact
    ``(turn, actor, target)`` triple, reached only when the challenger's
    own plan carries an *explicit* Melee tactic (`FindTacticPosition`,
    which -- unlike `Plan_Intent`'s own `CShoot`-inclusive Melee
    classification -- searches for `Maneuver.MELEE` specifically) whose
    overall classified intent is *also* Melee (`Plan_Intent`, already
    ported verbatim as `turn/sep_decode.py plan_intent()`, Phase 659):

        ((gameturn + target + actor + 1) AND 1) = 0
        AND FindTacticPosition(CMelee, plan) > 0
        AND Plan_Intent(plan) = CMelee

    Returns ``True`` iff the target evades (the encounter should be
    refused) -- ``False`` means either the gate's own precondition
    (explicit Melee + Melee intent) never applies, or it applies but the
    parity doesn't favor evasion this turn; both cases fall through to
    an accepted encounter, exactly like the real resolver's own "if
    condition is false, keep going" control flow.

    **Scoped to CHALLENGE only.** ``is_encounter_accepted()`` is also
    called by `turn/patrol_execution.py`/`turn/pursue_execution.py`,
    but LCHALL.md only resolves `ResolveChallenge`'s own resolver --
    those two callers keep the rulebook's plain 50% roll until/unless a
    comparable disassembly confirms they share this exact mechanism.
    """

    if not any(tactic.maneuver is Maneuver.MELEE for tactic in request.tactics):
        return False
    if plan_intent(request.tactics, state) is not Maneuver.MELEE:
        return False
    return (state.turn_number + target.leader_id + challenger.leader_id + 1) % 2 == 0


def is_encounter_accepted(
    *,
    target_is_king: bool,
    target_leads_army: bool,
    challenger_is_king: bool,
    mutual_encounter: bool,
    rng: random.Random,
    has_spy_assassinate: bool = False,
    is_treasury_raid_attempt: bool = False,
    has_sense_danger_evasion: bool = False,
    king_evasion_applies: bool | None = None,
) -> bool:
    """Rulebook [3.12]'s King/Hero acceptance decision tree -- see module docstring
    for the full quoted text this implements branch-for-branch.

    Phase 698 -- `AdvancedAbility.SPY_ASSASSINATE`'s own real
    description: "The spy can encounter kings and army leaders even if
    he has an attacking encounter plan. Also, King characters can now
    encounter other characters freely, without being avoided half the
    time." Read as one unified override -- whoever holds this ability
    (a Spy targeting a King/army-leader, or a King challenger who'd
    otherwise be evaded half the time) always gets an accepted
    encounter, bypassing every restriction below unconditionally. The
    "attacking encounter plan" clause is descriptive context for why
    this override matters (this function's own `target_leads_army`
    check has no separate "was the plan aggressive" input to begin
    with), not a fourth, narrower condition -- the two named benefits
    unify cleanly into one early return.

    Phase 702 -- `AdvancedAbility.THIEF_TREASURY_RAIDS`'s own real
    description: "The Raid Treasury ability is activated by giving an
    order to Encounter that king number." Without a bypass, an ordinary
    one-sided Challenge against a King is refused unless `mutual_
    encounter` (rare) -- contradicting that plain framing. User-
    confirmed directly: `is_treasury_raid_attempt` (computed by the
    caller from the challenger's own real eligibility, not just from
    holding the ability -- see `execute_challenge()`'s own Phase 702
    addendum) is a second, independent unconditional-accept condition,
    the same shape as `has_spy_assassinate` -- holding both abilities
    at once is not a conflict, exactly like Phase 698's own precedent.

    Phase 706 -- `AdvancedAbility.SENSE_DANGER_TALENT`: "encounters with
    unfriendly characters can be avoided 50% of the time." Deliberately
    scoped to only the final, ordinary fallback below -- the King/army-
    leader/King-challenger branches above each already have their own
    real, more specific rule ([3.12]'s own text carves no exception into
    any of them for this Talent), so this Talent's own veto only ever
    replaces the unconditional "Heroes who don't lead armies can always
    be Encountered" default, matching the narrowest reading that
    doesn't invent a stacking interaction the source never describes.
    `has_sense_danger_evasion` (computed by the caller via `target_
    evades_via_sense_danger()`, which already folds in ability
    possession, the SEP's own Flee-first condition, and "unfriendly")
    is a single pre-combined eligibility flag, the same shape `is_
    treasury_raid_attempt` already established.

    Phase 793 -- `king_evasion_applies` (computed by the caller via
    `king_challenge_evasion_applies()`, CHALLENGE-only) replaces the
    plain 50% roll below with `Desktop/LCHALL.md`'s own confirmed
    deterministic formula when supplied. Left `None` (the default),
    every existing caller keeps the rulebook's own literal roll
    unchanged -- see `king_challenge_evasion_applies()`'s own docstring
    for why `turn/patrol_execution.py`/`turn/pursue_execution.py` stay
    on the old behavior.
    """

    if has_spy_assassinate or is_treasury_raid_attempt:
        return True
    if target_is_king:
        return mutual_encounter
    if target_leads_army:
        return False
    if challenger_is_king:
        if king_evasion_applies is not None:
            return not king_evasion_applies
        return rng.random() < 0.5  # "evade encounters from Kings 50% of the time"
    if has_sense_danger_evasion:
        return rng.random() < 0.5  # "avoided... 50% of the time"
    return True  # "Heroes who don't lead armies can always be Encountered by other Heroes"


def character_meeting_refusal(
    state: GameState,
    first: LeaderState,
    second: LeaderState,
    first_combatant: Combatant,
    second_combatant: Combatant,
    rng: random.Random,
) -> str | None:
    """AK.OVR's refusal to go into a combat (0xEBB2..0xED05) for a meeting of two characters, as the original runs it for *both*
    of them: ``"a"`` when the first (the challenger, pursuer or patroller) turns the meeting down, ``"b"`` when the second
    (the target) does, ``None`` when they go on. For each of the two in turn: a King, a character with Melee Control Temper
    and a Brave or Berserk one never refuse; a Cowardly one refuses when a draw is above his estimate of winning, a Cautious
    one when it is above half-way between that and 1 (``meeting_refusal_by_estimate()``, the estimate being Augur Combat's, at
    spell range; the second side's is the "second side" estimate). One draw per Cowardly or Cautious character, the second
    only if the first goes on. The plans play no part: the plan lists are not loaded yet when the original makes the check
    (the same estimate is made whatever the first tactic is, as the emulator shows)."""

    for label, me, other, me_combatant, other_combatant in (
        ("a", first, second, first_combatant, second_combatant),
        ("b", second, first, second_combatant, first_combatant),
    ):
        if me.temper not in (Temper.COWARDLY, Temper.CAUTIOUS) or me.is_king:
            continue
        if AdvancedAbility.MELEE_CONTROL_TEMPER in me.advanced_abilities:
            continue
        me_combatant.augur_profile = augur_profile_for_leader(state, me, {}, set())
        other_combatant.augur_profile = augur_profile_for_leader(state, other, {}, set())
        estimate = augur_combat_win_estimate(
            me_combatant, other_combatant, CombatRange.SPELL_RANGE, caster_is_second_side=(label == "b")
        )
        if meeting_refusal_by_estimate(me.temper, estimate, rng):
            return label
    return None


def _leader_combatant(
    leader: LeaderState, state: GameState, *, office_cache: dict[Office, int | None] | None = None
) -> Combatant:
    """Same construction as ``battle_orchestrator.py _commander_combatant`` (Phase 49),
    duplicated rather than shared -- a Duel commander and an Encounter
    participant are different concepts that happen to need the same
    small lookup, not worth a cross-module dependency for.
    """

    melee_skill = effective_skill_level(state, leader, Ability.MELEE)
    archery_skill = effective_skill_level(state, leader, Ability.ARCHERY)

    neutral_bonus = False
    if leader.kingdom_id is not None:
        kingdom = state.kingdoms.get(leader.kingdom_id)
        neutral_bonus = kingdom is not None and kingdom.alignment is Alignment.NEUTRAL

    defender_leader_id = cached_office_holder_leader_id(state, Office.DEFENDER, office_cache)
    damage_reduction = 1 if defender_leader_id == leader.leader_id else 0
    illus_mage_leader_id = cached_office_holder_leader_id(state, Office.ILLUS_MAGE, office_cache)
    always_acts_first = illus_mage_leader_id == leader.leader_id
    necro_mage_leader_id = cached_office_holder_leader_id(state, Office.NECRO_MAGE, office_cache)
    is_necro_mage = necro_mage_leader_id == leader.leader_id
    has_melee_hit_points_ability = AdvancedAbility.MELEE_HIT_POINTS in leader.advanced_abilities
    effective_race = leader.race
    if effective_race is None and leader.kingdom_id is not None:
        leader_kingdom = state.kingdoms.get(leader.kingdom_id)
        effective_race = leader_kingdom.race if leader_kingdom is not None else None
    is_humanoid = effective_race in HUMANOID_RACES

    weapon = equipped_combat_weapon(state, leader.leader_id)
    holds_bow = holds_bow_of_elven_kings(state, leader.leader_id)

    return Combatant(
        name=leader.name,
        hit_points=CHARACTER_HIT_POINTS + arcane_valor_hit_points_bonus(state, leader),
        melee_skill=melee_skill,
        archery_skill=archery_skill,
        neutral_duelist_bonus=neutral_bonus,
        temper=leader.temper,
        damage_reduction=damage_reduction,
        has_melee_hit_points_ability=has_melee_hit_points_ability,
        offensive_hit_multiplier=(
            combine_melee_hit_multipliers(
                melee_mastery_offensive_hit_multiplier(leader.advanced_abilities), weapon_offensive_hit_multiplier(weapon)
            )
        ),
        melee_damage_dealt_bonus=(
            melee_mastery_damage_bonus(leader.advanced_abilities) + weapon_melee_damage_bonus(weapon)
        ),
        archery_hit_bonus=bow_of_elven_kings_archery_hit_bonus(holds_bow),
        missile_damage_dealt_bonus=bow_of_elven_kings_archery_damage_bonus(holds_bow),
        is_humanoid=is_humanoid,
        has_duellists_medal_ability=AdvancedAbility.MELEE_DUELLISTS_MEDAL in leader.advanced_abilities,
        has_control_temper_ability=AdvancedAbility.MELEE_CONTROL_TEMPER in leader.advanced_abilities,
        archery_free_attack_bonus=archery_free_attack_bonus(leader.advanced_abilities),
        defensive_hit_multiplier=weapon_defensive_hit_multiplier(weapon),
        is_invisible=weapon_grants_auto_invisibility(weapon),
        equipped_weapon=weapon,
        always_acts_first=always_acts_first,
        regenerates_hp=(1 if is_necro_mage else 0),
        regenerates_hp_interval=(2 if is_necro_mage else 1),
        is_undead_or_anti_holy=leader.alignment in (Alignment.UNDEAD, Alignment.ANTI_HOLY),
    )


def _mirror_image_opponent(
    state: GameState, target_leader: LeaderState | None, target_monster: Monster | None
) -> tuple[MirrorImageIntelligenceTier, float]:
    """Who has to believe in the illusion, and how hard it is to fool them: a monster by its species'
    intelligence tier, a King or Hero as a Medium Human -- with no bonus for their own skills (AK.OVR 0xE11C has
    none; the second value is the always-zero disbelief bonus the duel functions still take)."""

    if target_monster is not None:
        return MIRROR_IMAGE_MONSTER_INTELLIGENCE_TIER[target_monster], 0.0
    return MIRROR_IMAGE_LEADER_INTELLIGENCE_TIER_DEFAULT, 0.0


def _resolve_personal_combat_cast(
    caster: Combatant,
    caster_leader: LeaderState | None,
    target: Combatant,
    target_leader: LeaderState | None,
    tactic: SearchTactic,
    state: GameState,
    rng: random.Random,
    *,
    cast_events: list[CombatCastEvent] | None = None,
    **kwargs,
) -> str | None:
    """``_resolve_personal_combat_cast_inner()`` plus the record of the spell for the report (``cast_events``): a
    cast that came off (the inner function logged it in ``cast_successes``) or fizzled (``fizzled_spells``), with
    the hit points it cost each side."""

    wand = None
    wand_applied: list[bool] = []
    if tactic.wand_item_id is not None:
        wand = state.items.get(tactic.wand_item_id)
        if wand is None or wand.charges <= 0:
            return None  # spent: never to be mistaken for a cast of the caster's own
        kwargs["wand_applied"] = wand_applied
    if cast_events is None:
        result = _resolve_personal_combat_cast_inner(
            caster, caster_leader, target, target_leader, tactic, state, rng, **kwargs
        )
        if wand_applied:
            _spend_wand_charge(state, wand)
        return result
    events_before = len(cast_events)
    if cannot_cast(caster, tactic) and caster_leader is not None:
        try:
            blocked_spell = Spell(tactic.sub_object)
        except (ValueError, TypeError):
            return None
        cast_events.append(
            CombatCastEvent(caster.name, target.name, blocked_spell, False, by_target=bool(kwargs.get("is_defensive")), blocked=True)
        )
        return None
    successes = kwargs.get("cast_successes")
    fizzles = kwargs.get("fizzled_spells")
    successes_before = len(successes) if successes is not None else 0
    fizzles_before = len(fizzles) if fizzles is not None else 0
    target_hit_points, caster_hit_points = target.hit_points, caster.hit_points
    COMBAT_CAST_DETAIL.set("")
    COMBAT_CAST_ILLUSION_LOG.set(())
    COMBAT_CAST_ITEMS.set(())
    result = _resolve_personal_combat_cast_inner(
        caster, caster_leader, target, target_leader, tactic, state, rng, **kwargs
    )
    try:
        spell = Spell(tactic.sub_object)
    except (ValueError, TypeError):
        return result
    if successes is not None and len(successes) > successes_before:
        cast_events.append(
            CombatCastEvent(
                caster.name, target.name, spell, True,
                max(0, target_hit_points - target.hit_points), max(0, caster_hit_points - caster.hit_points),
                by_target=bool(kwargs.get("is_defensive")),
                outcome={"a": "won", "b": "lost", "fled": "fled"}.get(result, ""),
                healed=max(0, caster.hit_points - caster_hit_points),
                detail=COMBAT_CAST_DETAIL.get(),
                illusion_log=COMBAT_CAST_ILLUSION_LOG.get(),
                items=COMBAT_CAST_ITEMS.get(),
            )
        )
    elif fizzles is not None and len(fizzles) > fizzles_before:
        cast_events.append(
            CombatCastEvent(
                caster.name, target.name, spell, False, by_target=bool(kwargs.get("is_defensive")),
                detail=COMBAT_CAST_DETAIL.get(),
            )
        )
    elif COMBAT_CAST_DETAIL.get() == "warded":
        cast_events.append(
            CombatCastEvent(
                caster.name, target.name, spell, False, by_target=bool(kwargs.get("is_defensive")), detail="warded"
            )
        )
    elif result is None and caster_leader is not None and COMBAT_CAST_DETAIL.get() in COMBAT_CAST_REFUSALS:
        cast_events.append(
            refused_cast_event(
                caster_leader, caster.name, target.name, spell, COMBAT_CAST_DETAIL.get(),
                by_target=bool(kwargs.get("is_defensive")),
            )
        )
    elif caster_leader is not None and not kwargs.get("summon_probe"):
        # Every other way out of the resolver (a victim the spell cannot touch, a secret spell not mastered, no combat
        # cast left...) is told too: an order is never silent.
        by_target = bool(kwargs.get("is_defensive"))
        if spell is Spell.AUGUR_COMBAT and COMBAT_CAST_DETAIL.get().startswith("augur"):
            # A later Augur Combat takes no roll, and is told like the first: the odds and what came of them.
            cast_events.append(
                CombatCastEvent(
                    caster.name, target.name, spell, True, by_target=by_target,
                    outcome="fled" if result == "fled" else "", detail=COMBAT_CAST_DETAIL.get(),
                )
            )
        elif result is None:
            cast_events.append(
                CombatCastEvent(caster.name, target.name, spell, False, by_target=by_target, detail="no_effect")
            )
    if wand_applied:
        treasure = wand.treasure
        exhausted = _spend_wand_charge(state, wand)
        if len(cast_events) > events_before:
            cast_events[-1] = replace(cast_events[-1], wand=treasure, wand_exhausted=exhausted)
        else:
            # Nothing came of the spell (an amulet, a summon that met another): the invocation is still told.
            cast_events.append(
                CombatCastEvent(
                    caster.name, target.name, spell, True, by_target=bool(kwargs.get("is_defensive")),
                    wand=treasure, wand_exhausted=exhausted, detail="wand_only",
                )
            )
    return result


def _spend_wand_charge(state: GameState, wand: ItemInstance) -> bool:
    """One charge of a wand used in a duel; ``True`` when it was the last and the wand is gone ([5.9] "si
    disintegrano")."""

    wand.charges -= 1
    if wand.charges > 0:
        return False
    state.remove_item(wand.item_id)
    return True


def augur_profile_for_leader(
    state: GameState,
    leader: LeaderState,
    slots_used: dict[Ability, int] | None = None,
    spells_attempted: set[Spell] | None = None,
) -> AugurCombatProfile:
    """What Augur Combat's estimator reads of a character (``AugurCombatProfile``): the effective level of each magic
    school, the combat-cast slots and spells it has already spent, the three Enhanced abilities the original tests
    (Enhanced Holy Symbol, Enhanced Combat NE, Enhanced Combat EL), and its alignment (Undead and Mechanical
    characters read as such)."""

    alignment = leader.alignment
    return AugurCombatProfile(
        school_levels={school: effective_skill_level(state, leader, school) for school in AUGUR_COMBAT_SPELL_SCHOOLS},
        slots_used=dict(slots_used or {}),
        spells_used=frozenset(int(spell) for spell in (spells_attempted or ())),
        enhanced_holy_symbol=AdvancedAbility.ENHANCED_HOLY_SYMBOL in leader.advanced_abilities,
        enhanced_necromancy_combat=AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS in leader.advanced_abilities,
        enhanced_elemental_combat=AdvancedAbility.ENHANCED_COMBAT_EL_SPELLS in leader.advanced_abilities,
        is_hero=True,
        is_king=leader.is_king,
        alignment_ordinal=ALIGNMENT_ORDINAL[alignment] if alignment is not None else None,
        undead=alignment is Alignment.UNDEAD,
        mechanical=alignment is Alignment.MECHANICAL,
    )


def augur_profile_for_monster_side(
    monster: Monster,
    slots_used: dict[Ability, int] | None = None,
    spells_attempted: set[Spell] | None = None,
) -> AugurCombatProfile:
    """``augur_profile_for_monster`` for a species of ``MONSTER_RUNTIME_PROFILE``: its base alignment and its own
    spell levels (``MONSTER_MAGIC_ABILITIES``)."""

    return augur_profile_for_monster(
        monster,
        MONSTER_RUNTIME_PROFILE[monster].base_view,
        school_levels=dict(MONSTER_MAGIC_ABILITIES.get(monster, {})),
        slots_used=slots_used,
        spells_used=set(spells_attempted or ()),
    )


def _augur_estimate_for_cast(
    caster: Combatant,
    caster_leader: LeaderState | None,
    target: Combatant,
    target_leader: LeaderState | None,
    target_monster: Monster | None,
    state: GameState,
    combat_range: CombatRange,
    caster_slots_used: dict[Ability, int],
    caster_spells_attempted: set[Spell],
    opponent_slots_used: dict[Ability, int] | None,
    opponent_spells_attempted: set[Spell] | None,
    caster_is_second_side: bool,
) -> float:
    """Augur Combat's win estimate with both sides' spell data filled in (``augur_combat_win_estimate``)."""

    if caster_leader is not None:
        caster.augur_profile = augur_profile_for_leader(state, caster_leader, caster_slots_used, caster_spells_attempted)
    if target_monster is not None:
        target.augur_profile = augur_profile_for_monster_side(target_monster, opponent_slots_used, opponent_spells_attempted)
    elif target_leader is not None:
        target.augur_profile = augur_profile_for_leader(state, target_leader, opponent_slots_used, opponent_spells_attempted)
    return augur_combat_win_estimate(caster, target, combat_range, caster_is_second_side=caster_is_second_side)


def _resolve_personal_combat_cast_inner(
    caster: Combatant,
    caster_leader: LeaderState | None,
    target: Combatant,
    target_leader: LeaderState | None,
    tactic: SearchTactic,
    state: GameState,
    rng: random.Random,
    *,
    is_first_tactic: bool,
    cast_slots_used: dict[Ability, int],
    cast_spells_attempted: set[Spell],
    fizzled_spells: list[tuple[str, Spell]] | None = None,
    cast_successes: list[tuple[int, Ability]] | None = None,
    hand_of_death_channels: list[tuple[str, str, tuple[int, ...], int | None, str, tuple[int, ...]]] | None = None,
    victim_turn=None,
    is_defensive: bool = False,
    melee_setup_done: list[bool] | None = None,
    melee_swings: list[MeleeSwing] | None = None,
    summon_probe: bool = False,
    opponent_summon_counter: "Callable[[], Spell | None] | None" = None,
    combat_range: CombatRange = CombatRange.SPELL_RANGE,
    target_monster: Monster | None = None,
    opponent_cast_slots_used: dict[Ability, int] | None = None,
    opponent_cast_spells_attempted: set[Spell] | None = None,
    wand_applied: list[bool] | None = None,
) -> str | None:
    """``wand_applied``: given when the spell comes from a magic item (Use Item): it is cast at the item's own level,
    succeeds by itself and uses none of the caster's combat casts; ``True`` is appended once the item really acts.

    ``opponent_cast_slots_used`` / ``opponent_cast_spells_attempted``: the *other* side's own per-encounter
    cast bookkeeping, which Augur Combat's estimate reads for the spells that side can still use.

    ``target_monster``: the species of the wandering monster ``target`` stands for (its stand-in leader
    carries the alignment and talents, but the species decides what the spells of the *character* do to
    it -- the same rules ``turn/search_execution.py`` applies to a guardian: submarine monsters shrug off
    Telekinetic Storm and Fireball, mechanical and Undead ones Spiritwrack, animals take half of it, flying
    ones crash under Ice Suspension, and a monster's intelligence decides who believes in a Mirror Image).

    Leader-vs-leader Personal-Combat spell dispatch -- see module
    docstring's own Phase 290 addendum for how this was re-derived
    branch-for-branch from ``turn/search_execution.py
    _resolve_cast_tactic()``'s own leader-target branches. Returns
    ``"a"`` (caster wins), ``"b"`` (target wins), ``"fled"`` (Charm, or
    Augur Combat cast first and shirking), or ``None`` if the encounter
    continues (a failed cast, a stat-modifier effect, or an ineligible
    target).

    **``caster_leader``/``target_leader`` are ``None``-able (Phase 291)**:
    ``turn/battle_orchestrator.py``'s own Duel wiring reuses this same
    dispatcher, and a Duel side can be the provincial garrison commander
    ([7.1]: "has no abilities") -- no real ``LeaderState`` exists for it
    at all. ``caster_leader is None`` makes any ``CAST`` tactic an
    immediate no-op (a commander with no abilities cannot cast a
    spell); ``target_leader is None`` is read as an ordinary,
    alignment-unrecorded target -- every branch below already treats an
    unset ``alignment`` as "not eligible/not immune," the same
    permissive-missing-data convention used everywhere else in this
    project.

    **``is_defensive`` (2026-10-31)**: ``True`` only when this call is
    the encounter's own *target* casting back in defense of itself --
    i.e. ``_resolve_target_cast()``'s own call below, where the overall
    target plays this function's ``caster`` role. ``False`` (default)
    for every other call site, including the overall caster's own
    ordinary offensive ``CAST`` tactic. The only consumer today is Kill
    Enemy's own [4.25.2] "un negromante non può usarlo per difendere sé
    stesso in un piano incontro" restriction -- every other spell is
    unaffected either way.

    **Phase 1042 bug fix -- ``melee_setup_done``/``melee_swings``**:
    Kill Enemy's own failed-cast retaliation duel and Gate Demon's own
    summoned-monster duel each resolve a real ``resolve_melee_duel()``
    call, but this function previously had no way to tell that duel
    whether the encounter's own one-time ``apply_temper_melee_setup()``
    had already run, nor anywhere to surface the swings it produced --
    so those two sub-duels always re-applied the setup (silently
    compounding a Temper/Ability bonus that should only ever apply
    once per encounter) and their own melee swings never reached
    ``ChallengeCombatOutcome.melee_swings``, so neither Melee XP
    crediting nor the turn report's own narration ever saw them.

    ``melee_setup_done`` is a **single-element mutable list**, not a
    plain ``bool`` -- deliberately, so this function can report back
    "a sub-duel just applied it" to its own two real callers below
    without widening this function's own ``str | None`` return type
    (far more invasive, touching every one of its ~15 return
    statements). A plain bool read-only parameter would tempt a caller
    into unconditionally setting its own local to ``True`` right after
    *any* call here "to be safe" -- wrong for the large majority of
    spells (Charm, Fireball, Invisibility, Telek Storm, ...) that never
    touch melee at all, which would wrongly suppress the Temper/Ability
    bonus for a genuine melee round still to come later in the same
    plan. ``None`` (the default) means "not tracked" -- both real
    callers always pass a real one-element box.
    """

    if cannot_cast(caster, tactic):
        return None
    if caster_leader is None:
        return None
    try:
        spell = Spell(tactic.sub_object)
    except (TypeError, ValueError):
        return None

    caster_is_undead = caster_leader.alignment is Alignment.UNDEAD
    if spell is Spell.CHARM:
        ability = Ability.NECROMANCY if caster_is_undead else Ability.PSYCHIC
    elif spell is Spell.ILLUS_HERO:
        ability = Ability.ILLUSION
    elif spell is Spell.GATE_DEMON:
        ability = Ability.NECROMANCY
    elif spell is Spell.LAVA_POOL:
        ability = Ability.ELEMENTAL
    elif spell is Spell.AUGUR_COMBAT:
        ability = Ability.PSYCHIC
    elif spell is Spell.HEAL:
        ability = Ability.WHITE
    elif spell in PERSONAL_COMBAT_SPELL_ABILITY:
        ability = PERSONAL_COMBAT_SPELL_ABILITY[spell]
    else:
        return None  # not modeled (any spell outside the 16 Personal-Combat spells)

    if spell is Spell.CONTROL_UNDEAD:
        target_is_undead = target_leader is not None and target_leader.alignment is Alignment.UNDEAD
        # Phase 502: AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS -- "'Control
        # Undead' will work against anti-holy creatures, in addition to
        # affecting the Undead (but... there is a percentage chance that
        # they will resist the spell, equal to half their current hit
        # points)." `control_undead_target_is_anti_holy_only` records
        # which eligibility branch let the target through, so the
        # resist roll below only applies to a genuinely anti-holy (not
        # also Undead) target -- an ordinary Undead one never resists.
        control_undead_target_is_anti_holy_only = (
            not target_is_undead
            and target_leader is not None
            and target_leader.alignment is Alignment.ANTI_HOLY
            and AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS in caster_leader.advanced_abilities
        )
        if not (target_is_undead or control_undead_target_is_anti_holy_only):
            return None

    if spell is Spell.KILL_ENEMY:
        # Kill Enemy's own eligibility preconditions, same "ineligible
        # means no roll at all" pattern as Control Undead above:
        # [4.25.2]'s "un negromante non può usarlo per difendere sé
        # stesso in un piano incontro" (checked first -- a defensive
        # cast never even reaches the King/Undead checks below), "I Re
        # sono immuni a questo incantesimo", and "inefficace contro
        # Non-Morti...". This module has no Monster-target concept
        # (leader-vs-leader only, per this function's own docstring),
        # so only the character-alignment half of the Undead clause
        # applies here.
        if is_defensive:
            return None
        if target_leader is not None and target_leader.is_king:
            return None

    from_wand = wand_applied is not None
    level = WAND_CAST_SKILL_LEVEL if from_wand else effective_skill_level(state, caster_leader, ability)
    # [4.2]: "un personaggio può lanciare un incantesimo solo se ha un livello di abilità di almeno 1 nel relativo
    # Talento" (a caster with no skills recorded at all is not judged, as for an Action Cast).
    if not from_wand and caster_leader.skills is not None and level < 1:
        COMBAT_CAST_DETAIL.set("no_skill")
        return None
    if not from_wand and not knows_spell(caster_leader, spell):
        COMBAT_CAST_DETAIL.set("unknown")
        return None

    caster_is_pagan = not from_wand and personal_combat_pagan_bonus_applies(state, caster_leader, ability)

    if spell is Spell.AUGUR_COMBAT and not is_first_tactic:
        # `turn/encounter.py`'s own Phase 205 addendum: "if it comes
        # later, then the result will be an attempt to flee." Phase 743:
        # now wired via this module's own real Flee formula -- mirrors
        # `turn/search_execution.py`'s own identical AUGUR_COMBAT branch.
        # AK.OVR 0x8C94: only when the win estimate is under the caster's Temper threshold.
        estimate = _augur_estimate_for_cast(
            caster, caster_leader, target, target_leader, target_monster, state, combat_range,
            cast_slots_used, cast_spells_attempted, opponent_cast_slots_used, opponent_cast_spells_attempted,
            is_defensive,
        )
        COMBAT_CAST_DETAIL.set(augur_detail("augur_late", estimate))
        if caster_leader.temper is None or not augur_combat_shirks(estimate, caster_leader.temper):
            return None
        flee_chance = effective_flee_chance(
            _flee_base_chance(target_monster),
            temper=caster_leader.temper,
            is_invisible=caster.is_invisible,
            has_melee_evasion=AdvancedAbility.MELEE_EVASION in caster_leader.advanced_abilities,
            has_air_elemental_familiar=_has_air_elemental_familiar(state, caster_leader.leader_id),
            allied_with_opponent=_leaders_are_allied(state, caster_leader, target_leader),
            opponent_has_melee_evasion=_chaser_has_melee_evasion(target_leader, target_monster),
        )
        if rng.random() < flee_chance:
            return "fled"
        COMBAT_CAST_DETAIL.set(augur_detail("augur_caught", estimate))
        return None

    # A genuine cast spends one of the caster's combat casts, right before the success roll, once every other
    # precondition above has passed; a wand has no such limit ([5.1]).
    if not from_wand and not try_consume_combat_cast_slot(ability, spell, level, cast_slots_used, cast_spells_attempted):
        COMBAT_CAST_DETAIL.set(combat_cast_slot_refusal(ability, level, cast_slots_used))
        return None

    # Kill Enemy [4.25.2]: "la possibilità di riuscita è ridotta alla metà in un incontro in un
    # Luogo Speciale o contro un Eroe che comanda unità militari" -- used in an encounter plan
    # (this duel) it is always halved; see the ruling below.
    # User ruling 2026-11-25: the halving applies whenever Kill Enemy is used in an encounter plan (it needs the
    # figurine prepared on guesswork), not only inside a Special Place. In AK.OVR (0x7CC0) the halving is the spell's
    # own coin toss once the ordinary cast roll has succeeded (``kill_enemy_backfires``), not a reduction of that roll.
    if from_wand:
        wand_applied.append(True)
        succeeded = True  # [3.11]/[5.1]: a spell cast from a magic item is automatically successful
    else:
        succeeded = resolve_personal_combat_spell_cast(level, rng, caster_is_pagan=caster_is_pagan)

    # Phase 531: AKGEN_reverse_engineering_report (4).md SS8 -- a target
    # holding the Anti-Magic Amulet that personally blocks this exact
    # spell (models/treasure.py AMULET_BLOCKED_SPELLS -- e.g. Fireball is
    # blocked, but Ice Suspend, also Elemental, is not) negates it
    # outright, checked once here (before every per-spell branch,
    # including Control Undead's own early-return shape) rather than
    # duplicated per branch. Excludes the 3 Personal-Combat spells whose
    # entire effect is self-only and never reads or mutates `target` at
    # all (Augur_Combat's silent flee-simulation, Invisibility's own
    # defensive buff, Words of Healing) -- an amulet that protects its
    # wearer "from spells" has nothing to negate for a spell that was
    # never cast *at* them in the first place.
    if succeeded and spell not in PERSONAL_COMBAT_SPELL_SELF_ONLY and target_leader is not None:
        if holder_is_immune_to_spell(state, target_leader.leader_id, spell) or _necromancer_mage_resists_spell(
            state, target_leader.leader_id, rng
        ):
            if not summon_probe:
                COMBAT_CAST_DETAIL.set("warded")  # an amulet (or the Necromancer Mage): told as `_SFizz`, never silent
            return None

    # A relevant spell that came off earns its school experience ([3.13]); the caller awards it once the
    # whole combat is over (``award_combat_cast_experience``). A summon probe settles nothing yet.
    if succeeded and cast_successes is not None and caster_leader is not None and not summon_probe:
        cast_successes.append((caster_leader.leader_id, ability))

    if spell is Spell.CONTROL_UNDEAD:
        if succeeded:
            if control_undead_target_is_anti_holy_only and rng.random() < control_undead_anti_holy_resist_chance(
                target.hit_points
            ):
                COMBAT_CAST_DETAIL.set("resisted")  # AK.OVR 0x17643: the victim holds out, told as `_LSpIneff`
                return None
            return "a"
        target.hit_points = control_undead_failure_new_hit_points(target.hit_points, rng)
        COMBAT_CAST_DETAIL.set("enraged")  # told with `_LBers`
        if fizzled_spells is not None:
            fizzled_spells.append((caster.name, spell))  # it failed (and the victim grew stronger): told as bungled
        return None

    if spell is Spell.KILL_ENEMY and succeeded:
        # AK.OVR 0x7CC0: a cast roll that has succeeded kills only on the winning side of the spell's own coin toss;
        # otherwise -- and always against an Undead victim, which cannot be killed -- the victim turns Berserk. A cast
        # roll that fails does nothing (the generic fizzle below).
        target_is_undead = (
            target_leader is not None and target_leader.alignment in (Alignment.UNDEAD, Alignment.MECHANICAL)
        ) or (target_monster is not None and target_monster in KILL_ENEMY_UNKILLABLE_MONSTERS)
        if not kill_enemy_backfires(rng, target_is_unkillable=target_is_undead):
            # Hidden Tattoos (Discovery.txt, Phase 270): "neutralize the
            # Kill Enemy spell of Necromancers... All characters of the
            # Kingdom are protected." Checked after the generic Anti-
            # Necromancy-Amulet immunity above (lines 910-914), same
            # order as `cast_execution.py _execute_kill_enemy()`'s own
            # True-Cross-then-Hidden-Tattoos sequence.
            target_has_hidden_tattoos = (
                target_leader is not None
                and target_leader.kingdom_id is not None
                and Discovery.HIDDEN_TATTOOS in state.kingdoms[target_leader.kingdom_id].discoveries
            )
            if target_has_hidden_tattoos:
                make_sick(state, target_leader.leader_id)
                return None
            # "Se l'incantesimo riesce, la vittima viene uccisa" --
            # unlike the Action-Cast form's documented coma substitute,
            # a Personal-Combat success is the real kill.
            return "a"
        # "Se fallisce, la vittima designata attaccherà l'autore
        # dell'incantesimo assumendo per l'occasione un temperamento
        # Berserk, se necessario anche aggredendolo in quella stessa
        # fase" -- an immediate `resolve_melee_duel()` between the
        # designated victim (temper forced to Berserk "for the
        # occasion", mirroring `cast_execution.py
        # _kill_enemy_combatant()`'s own Action-Cast precedent) and the
        # caster, resolved inline. The retaliator (`target`) is passed
        # first (this sub-duel's own local "a"=retaliator/"b"=caster
        # convention), then translated back into this function's outer
        # "a"=caster/"b"=target convention.
        # Phase 1042 bug fix -- this used to duel a `replace(target, ...)`
        # COPY ("retaliator") instead of the real `target` object, while
        # `caster` was passed directly. `resolve_melee_duel()` mutates
        # both its arguments in place, so on the "vanishingly rare"
        # draw below, the real `target.hit_points` silently never
        # reflected the damage exchanged (only the disposable copy
        # did), while `caster.hit_points` was correctly reduced --
        # giving the target an unearned HP advantage for the rest of
        # the encounter. The real `target` object now takes part
        # directly; its Temper is forced to Berserk "for the occasion"
        # only for this one call, then restored (the rule's own "per
        # l'occasione" wording -- not a permanent Temper change).
        original_temper = target.temper
        if original_temper is not Temper.BERSERK:  # AK.OVR 0x7CC0: +25% hit points, rounded half up
            target.hit_points = kill_enemy_retaliator_hit_points(target.hit_points)
        target.temper = Temper.BERSERK
        skip_setup = melee_setup_done[0] if melee_setup_done is not None else True
        duel_result = resolve_melee_duel(target, caster, rng, skip_temper_setup=skip_setup)
        target.temper = original_temper
        if melee_setup_done is not None:
            melee_setup_done[0] = True
        COMBAT_CAST_DETAIL.set("backfired")  # _LSIBers: "... serving only to enrage [ to a berserk temper."
        if melee_swings is not None:
            # the retaliator (the victim) is the sub-duel's "a": the encounter's "b" unless the victim started it
            retaliation = _swings_in_outer_convention(duel_result.melee_swings, flip=not is_defensive)
            for swing in retaliation:
                swing.follows_cast = True
            melee_swings.extend(retaliation)
        if duel_result.winner == "a":  # the designated victim's Berserk retaliation kills the caster
            return "b"
        if duel_result.winner == "b":  # the caster survives and wins the retaliation
            return "a"
        return None  # the vanishingly rare max-rounds-exhausted draw -- the encounter continues

    if not succeeded:
        # Phase 858: SBUNGLE.X's own real "personal-combat Cast that just
        # fizzles" text -- see `ChallengeCombatOutcome.fizzled_spells`'s
        # own docstring for why this is the one precise, unambiguous
        # trigger point.
        if fizzled_spells is not None:
            fizzled_spells.append((caster.name, spell))
        return None

    if spell in SUMMON_SPELLS:
        # Two summons meeting dissolve each other (turn/encounter.py SUMMON_SPELLS).
        # ``summon_probe`` is the opponent's side of that meeting: every precondition,
        # slot and roll above has been settled, and the effect is not carried out.
        if summon_probe:
            return SUMMON_READY
        if opponent_summon_counter is not None:
            opponent_spell = opponent_summon_counter()
            if opponent_spell is not None:
                state.summon_nullifications.append(
                    (
                        caster.name,
                        spell,
                        target.name,
                        opponent_spell,
                        tuple(
                            leader.kingdom_id
                            for leader in (caster_leader, target_leader)
                            if leader is not None and leader.kingdom_id is not None
                        ),
                    )
                )
                COMBAT_CAST_DETAIL.set("nullified")  # told in place (_LM2Diss): "... and both summoned phantasms dissipated."
                return None

    if spell is Spell.CHARM:
        # AK.OVR 0x862B: Charm does nothing against a Mechanical-aligned opponent (a Golem, a Giant Amoeba, one Lich in four), the cast
        # having been made all the same.
        if (target_leader is not None and target_leader.alignment is Alignment.MECHANICAL) or (
            target_monster is not None and monster_reads_as_mechanical(target_monster, rng)
        ):
            COMBAT_CAST_DETAIL.set("ineffective")
            return None
        # Phase 529: AKGEN_reverse_engineering_report (3).md SS8.3/SS10.1
        # (AK.OVR:0x18237-0x18251) -- Counter_Science(target, Charm) is
        # checked *before* Enhanced Charm's item transfer and the flee
        # itself. When the target's own Kingdom holds Discovery.
        # ANALYTICAL_PSYCHOLOGY, the spell is simply ineffective in
        # Personal Combat -- no flee, no item transfer, combat continues.
        # This genuinely diverges from the Action-Cast form (which still
        # succeeds and only reverts at end of turn) -- SS8.3 is explicit
        # the two branches differ: "Analytical Psychology contro un
        # Combat Charm equivale a nessun effetto operativo". A target
        # with no recorded Kingdom reads as not immune, the same
        # permissive-missing-data convention this function already uses
        # elsewhere (e.g. an unset alignment above).
        target_is_immune = (
            target_leader is not None
            and target_leader.kingdom_id is not None
            and Discovery.ANALYTICAL_PSYCHOLOGY in state.kingdoms[target_leader.kingdom_id].discoveries
        )
        if target_is_immune:
            COMBAT_CAST_DETAIL.set("ineffective")
            return None
        # SS9.2 (AK.OVR:0x18254-0x182EE) -- Enhanced Charm's item
        # transfer applies to Personal-Combat Charm too, not only the
        # Action-Cast form (``cast_execution.py._execute_charm``'s own
        # Phase 499 addendum) -- same lowest-``item_id`` deterministic
        # pick, since the source names no selection rule here either.
        if (
            target_leader is not None
            and AdvancedAbility.ENHANCED_CHARM in caster_leader.advanced_abilities
        ):
            # A wandering monster's stand-in is not a character: there is nobody to ask.
            if target_leader.leader_id in state.leaders:
                target_items = [
                    item
                    for item in state.items_held_by(target_leader.leader_id)
                    if TREASURE_CATEGORY.get(item.treasure) in ENHANCED_CHARM_ELIGIBLE_CATEGORIES
                ]
                COMBAT_CAST_DETAIL.set("enhanced_charm")  # _SANote 49, told whether or not there is something to give
                if target_items:
                    state.transfer_item(target_items[0].item_id, caster_leader.leader_id)
                    COMBAT_CAST_ITEMS.set((target_items[0].treasure,))
        return "fled"

    if spell is Spell.HOLY_SYMBOL:
        # Phase 497: AdvancedAbility.ENHANCED_HOLY_SYMBOL -- "the Holy
        # Symbol spell now has the same effect against opponents who
        # have an Evil alignment as it does against Undead creatures."
        # Extending target_is_undead_or_anti_holy itself (rather than a
        # separate flag) widens both downstream effects it drives --
        # the higher hit-chance-reduction rate and the bonus damage roll.
        naturally_vulnerable = target_leader is not None and target_leader.alignment in (Alignment.UNDEAD, Alignment.ANTI_HOLY)
        target_is_undead_or_anti_holy = target_leader is not None and (
            naturally_vulnerable
            or (
                target_leader.alignment is Alignment.EVIL
                and AdvancedAbility.ENHANCED_HOLY_SYMBOL in caster_leader.advanced_abilities
            )
        )
        if target_is_undead_or_anti_holy:
            # _LVuln ("the spell caused [ to moan in excruciating pain"), told after the cast; when only the Enhanced Holy
            # Symbol makes the target vulnerable the original adds _SANote 31, "By <'s special Advanced White Magic powers,".
            COMBAT_CAST_DETAIL.set("vulnerable" if naturally_vulnerable else "vulnerable_enhanced")
        caster.defensive_hit_multiplier *= holy_symbol_hit_chance(
            1.0, level, target_is_undead_or_anti_holy=target_is_undead_or_anti_holy
        )
        if target_is_undead_or_anti_holy:
            target.hit_points -= roll_holy_symbol_undead_damage(level, rng)
            if target.hit_points <= 0:
                return "a"
        return None

    if spell is Spell.SPIRITWRACK:
        if target_monster is not None:
            target_is_immune = target_monster in (SPIRITWRACK_UNDEAD_MONSTERS | SPIRITWRACK_MECHANICAL_MONSTERS)
            target_is_animal = target_monster in SPIRITWRACK_ANIMAL_INTELLIGENCE_MONSTERS
        else:
            target_is_immune = target_leader is not None and target_leader.alignment in (
                Alignment.UNDEAD,
                Alignment.MECHANICAL,
            )
            target_is_animal = False
        target.melee_damage_dealt_reduction += spiritwrack_melee_damage_reduction(
            level, rng, target_is_immune=target_is_immune, target_is_animal_intelligence=target_is_animal
        )
        target.blocked_from_cast = target.blocked_from_archery = blocks_cast_and_archery(target_is_immune=target_is_immune)
        return None

    if spell is Spell.PSYCHIC_BLAST:
        # Phase 883: Discovery.LEAD_LINED_HELMET -- narrows the free-
        # attack-round roll to 1-2 for a target whose own Kingdom
        # holds it.
        target_kingdom = state.kingdoms.get(target_leader.kingdom_id) if target_leader is not None else None
        target_has_lead_lined_helmet = target_kingdom is not None and Discovery.LEAD_LINED_HELMET in target_kingdom.discoveries
        stun_rounds = roll_psychic_blast_stun_rounds(rng, target_has_lead_lined_helmet=target_has_lead_lined_helmet)
        if target_has_lead_lined_helmet:
            COMBAT_CAST_DETAIL.set("reduced_helmet")
        caster.bonus_unanswered_attacks += stun_rounds
        caster.stun_bonus_rounds += stun_rounds
        # Phase 1050 -- records that `target` is now a real Psychic-Blast
        # stun victim, for Psychic Flail's own "+1 additional round if
        # already under Psychic Blast" stacking clause (`turn/encounter.py
        # Combatant.stunned_by_psychic_blast`'s own docstring).
        target.stunned_by_psychic_blast = True
        return None

    if spell is Spell.TELEK_STORM:
        telek_immune = target_monster in SUBMARINE_MONSTERS
        if telek_immune:
            COMBAT_CAST_DETAIL.set("submarine")  # SPNOTE.X2: ", which proved useless in the underwater environs of the &."
        target.hit_points -= spell_damage_after_armor(
            roll_telekinetic_storm_victim_damage(rng, target_is_immune=telek_immune), target
        )
        caster.hit_points -= spell_damage_after_armor(
            roll_telekinetic_storm_caster_damage(combat_range, rng, target_is_immune=telek_immune), caster
        )
        # Phase 1042 -- reviewed and confirmed intentional (user-decided):
        # on a genuine double-KO (both target and caster drop to <= 0 HP
        # from this same cast), the target's own death is checked first
        # and the caster is credited as the winner, never the reverse --
        # the engine has no representation for "both combatants die" in
        # a single personal-combat-spell outcome (only "a"/"b"/None), and
        # the defender-dies-first priority is the one this project keeps.
        if target.hit_points <= 0:
            return "a"
        if caster.hit_points <= 0:
            return "b"
        return None

    if spell is Spell.INVISIBILITY:
        if caster.is_invisible:
            if caster.invisibility_spell_multiplier is None:
                caster.invisibility_spell_multiplier = INVISIBILITY_HIT_CHANCE_MULTIPLIER
            # Already invisible (the Invisible Sword, or an earlier Invisibility cast): no second halving of the hit chance.
            COMBAT_CAST_DETAIL.set("sword_invisible" if caster.equipped_weapon is Treasure.WEAPON_5 else "already_invisible")
            return None
        # Phase 496: AdvancedAbility.WITCHSIGHT_TALENT -- "whenever an
        # opponent turns Invisible in combat, the Necromancer can still
        # see his opponent and is unaffected by the spell." The
        # Necromancer here is whoever is fighting the invisible caster,
        # i.e. this dispatcher's own target_leader, not the caster.
        opponent_has_witchsight = (
            target_leader is not None and AdvancedAbility.WITCHSIGHT_TALENT in target_leader.advanced_abilities
        )
        # Phase 532: same carve-out for a target_leader holding the
        # Crystal of True Seeing (models/treasure.py AMULET_BLOCKED_
        # SPELLS) -- "sees through" Invisibility the same way Witchsight
        # does, via the shared holder_is_immune_to_spell() primitive.
        opponent_sees_through_illusion = target_leader is not None and holder_is_immune_to_spell(
            state, target_leader.leader_id, spell
        )
        # Phase 881: Discovery.INFRARED_GOGGLES -- a weaker, partial
        # carve-out for whoever's fighting the invisible caster (not a
        # full bypass like Witchsight/the Crystal above): "defensive
        # protection will be only 20%, not 50%."
        opponent_kingdom = state.kingdoms.get(target_leader.kingdom_id) if target_leader is not None else None
        opponent_has_infrared_goggles = (
            opponent_kingdom is not None and Discovery.INFRARED_GOGGLES in opponent_kingdom.discoveries
        )
        # AK.OVR 0x1862B/0x186A5: the amulet stops the spell (_SFizz) and Witchsight laughs at it (_SANote 41); either
        # way the caster is not invisible at all -- no protection, and no bonus to Steal or Flee. The Infrared Goggles
        # (0x186D0, _SComRed) only weaken the protection.
        if opponent_sees_through_illusion:
            COMBAT_CAST_DETAIL.set("warded")
            return None
        if opponent_has_witchsight:
            COMBAT_CAST_DETAIL.set("witchsight")
            return None
        multiplier = INVISIBILITY_HIT_CHANCE_MULTIPLIER
        if opponent_has_infrared_goggles:
            multiplier = INFRARED_GOGGLES_HIT_CHANCE_MULTIPLIER
            COMBAT_CAST_DETAIL.set("reduced_goggles")
        caster.defensive_hit_multiplier *= multiplier
        caster.invisibility_spell_multiplier = multiplier
        caster.is_invisible = True
        return None

    if spell is Spell.FIREBALL:
        # Phase 882: Discovery.ASBESTOS_CLOTHING -- reduces the damage
        # by 67% for a target whose own Kingdom holds it.
        target_kingdom = state.kingdoms.get(target_leader.kingdom_id) if target_leader is not None else None
        target_has_asbestos_clothing = target_kingdom is not None and Discovery.ASBESTOS_CLOTHING in target_kingdom.discoveries
        # [4.2.4] "Fireball can be cast against underwater monsters" only with ENHANCED_COMBAT_EL_SPELLS.
        fireball_immune = target_monster in SUBMARINE_MONSTERS and (
            AdvancedAbility.ENHANCED_COMBAT_EL_SPELLS not in caster_leader.advanced_abilities
        )
        if fireball_immune:
            COMBAT_CAST_DETAIL.set("submarine")
        elif target_monster in SUBMARINE_MONSTERS:
            COMBAT_CAST_DETAIL.set("submarine_enhanced")  # AK.OVR 0x7B95: _SANote 43 is told, then the Fireball burns
        elif target_has_asbestos_clothing:
            COMBAT_CAST_DETAIL.set("reduced_asbestos")
        target.hit_points -= spell_damage_after_armor(
            roll_fireball_damage(
                level, rng, target_is_immune=fireball_immune, target_has_asbestos_clothing=target_has_asbestos_clothing
            ),
            target,
        )
        if target_monster is Monster.TROLL:
            target.regenerates_hp = 0  # a Fireball stops the Troll's regeneration for good
        if target.hit_points <= 0:
            return "a"
        return None

    if spell is Spell.ICE_SUSPEND:
        suffix = ""
        if target_monster is not None:
            ethereal = target_monster in ICE_SUSPENSION_IMMUNE_MONSTERS
            if ethereal and AdvancedAbility.ENHANCED_COMBAT_EL_SPELLS not in caster_leader.advanced_abilities:
                COMBAT_CAST_DETAIL.set("ice_immune")  # _LIceGh: "but [''s translucent form easily glided through the ice."
                return None
            suffix = "+enhanced" if ethereal else ""  # _SANote 43 tells the Enhanced Elemental Combat first
            if target_monster in ICE_SUSPENSION_FLYING_MONSTERS:
                # Flying monsters are never frozen or slowed ([4.2.4]): they crash, whatever their hit points (_LIceCr),
                # and lose 1-3 rounds stunned.
                COMBAT_CAST_DETAIL.set("ice_flying" + suffix)
                target.hit_points -= spell_damage_after_armor(roll_ice_suspension_flying_crash_damage(rng), target)
                crash_rounds = roll_ice_suspension_flying_bonus_rounds(rng)
                caster.bonus_unanswered_attacks += crash_rounds
                caster.stun_bonus_rounds += crash_rounds
                return "a" if target.hit_points <= 0 else None
        if ice_suspension_is_frozen(target.hit_points, level):
            # AK.OVR 0x83AF: _LShIce, _LWMelt, and the victim loses the next ICE_SUSPENSION_FROZEN_BONUS_ROUNDS rounds in the
            # shell (struggling, then breaking out): the caster gets that many free rounds, or flees with no roll. (A hero's
            # own items are what he carries and are frozen in with him: nothing is seized; see search_execution for a guardian.)
            COMBAT_CAST_DETAIL.set("ice_frozen" + suffix)
            caster.bonus_unanswered_attacks += ICE_SUSPENSION_FROZEN_BONUS_ROUNDS
            caster.ice_bonus_rounds += ICE_SUSPENSION_FROZEN_BONUS_ROUNDS
            return None
        COMBAT_CAST_DETAIL.set("ice_slowed" + suffix)  # _LPIce, then _LBIce / _LFIce round by round
        slowed_rounds = ice_suspension_slowed_bonus_rounds(target.hit_points, level)
        caster.bonus_unanswered_attacks += slowed_rounds
        caster.ice_bonus_rounds += slowed_rounds
        return None

    if spell is Spell.HAND_OF_DEATH:
        # Phase 500: AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS -- "'Hand
        # of Death' now works against all creatures." A leader-vs-leader
        # target is never Mechanical (no such alignment applies to a
        # LeaderState), so overriding the Undead/Anti-Holy check to
        # False is the whole widening here.
        if AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS in caster_leader.advanced_abilities:
            target_is_immune = False
        elif target_monster is not None:
            target_is_immune = target_monster in HAND_OF_DEATH_IMMUNE_MONSTERS  # also the mechanical ones
        else:
            target_is_immune = target_leader is not None and target_leader.alignment in (
                Alignment.UNDEAD,
                Alignment.ANTI_HOLY,
                Alignment.MECHANICAL,
            )
        # Discovery.ARTIFICIAL_ORGANS: the squeeze does nothing and the caster lets go. Spells and bow of the victim
        # are not marked as blocked: the channel is played here to its end, and the original lifts the block the moment
        # the caster is hit or gives up (AK.OVR 0x160DE).
        target_kingdom = state.kingdoms.get(target_leader.kingdom_id) if target_leader is not None else None
        target_has_artificial_organs = target_kingdom is not None and Discovery.ARTIFICIAL_ORGANS in target_kingdom.discoveries
        channel_result = resolve_hand_of_death_channel(
            caster, target, level, rng, target_is_immune=target_is_immune, target_has_artificial_organs=target_has_artificial_organs,
            victim_turn=victim_turn,
        )
        if hand_of_death_channels is not None:
            if target_is_immune:
                channel_ending = "immune"
            elif target_has_artificial_organs:
                channel_ending = "no_damage"
            elif channel_result.winner == "a":
                channel_ending = "won"
            elif channel_result.winner == "b":
                channel_ending = "caster_killed"
            elif channel_result.fled_side == "b":
                channel_ending = "fled"
            else:
                channel_ending = "interrupted"
            hand_of_death_channels.append(
                (
                    caster.name,
                    target.name,
                    channel_result.squeeze_hits,
                    None if target_is_immune else channel_result.interrupt_damage,
                    channel_ending,
                    channel_result.counter_misses,
                )
            )
        if channel_result.winner == "a":
            # "a" in resolve_hand_of_death_channel's own convention always means the caster.
            return "a"
        if channel_result.fled_side == "b":
            return "victim_fled"  # the one squeezed got away
        if channel_result.winner == "b":
            # Phase 1050 bug fix -- "b" means the victim's own disrupting
            # counter-attack was itself lethal to the caster; this used to
            # be unreachable (the channel only ever returned "a" or None),
            # so a caster already dead by this point was previously
            # carried forward as if the channel had merely fizzled.
            return "b"
        return None

    if spell is Spell.MIRROR_IMAGE:
        opponent_tier, opponent_disbelief_bonus = _mirror_image_opponent(state, target_leader, target_monster)
        # Phase 494: same wiring as turn/search_execution.py's own Mirror-
        # Image branch -- see that call site's comment. Here both sides
        # can be a real leader (or None for a Duel-side garrison
        # commander, which can never hold an Advanced Ability), so each
        # is checked against its own LeaderState directly.
        illusion_log: list = []
        duel_result = resolve_mirror_image_duel(
            caster,
            target,
            opponent_tier,
            level,
            rng,
            opponent_disbelief_bonus=opponent_disbelief_bonus,
            opponent_has_detect_illusions=(
                target_leader is not None and AdvancedAbility.DETECT_ILLUSIONS_TALENT in target_leader.advanced_abilities
            ),
            caster_has_detect_illusions=AdvancedAbility.DETECT_ILLUSIONS_TALENT in caster_leader.advanced_abilities,
            log=illusion_log,
        )
        COMBAT_CAST_ILLUSION_LOG.set(tuple(illusion_log))
        if duel_result.winner == "a":
            return "a"
        if duel_result.winner == "b":
            return "b"
        return None

    if spell is Spell.ILLUS_HERO:
        hero = state.leaders.get(VALHALLA_VISITOR_LEADER_ID)
        if hero is None:
            return None
        hero_combatant = _leader_combatant(hero, state)
        COMBAT_CAST_DETAIL.set(hero.name)
        opponent_tier, opponent_disbelief_bonus = _mirror_image_opponent(state, target_leader, target_monster)
        # AK.OVR 0x3E0D compares the illusory hero with the *opponent* it has just beaten (not with the caster).
        opponent_alignment = target_leader.alignment if target_leader is not None else None
        if opponent_alignment is None and target_monster is not None:
            opponent_alignment = roll_monster_alignment(target_monster, rng)
        turns_on_master = (
            hero.alignment is not None
            and opponent_alignment is not None
            and illusory_hero_alignments_are_implacably_hostile(hero.alignment, opponent_alignment)
        )
        # Phase 494: same Detect Illusions wiring as the Mirror-Image branch above.
        illusion_log = []
        duel_result = resolve_illusory_hero_duel(
            caster,
            target,
            hero_combatant,
            opponent_tier,
            level,
            rng,
            opponent_disbelief_bonus=opponent_disbelief_bonus,
            opponent_has_detect_illusions=(
                target_leader is not None and AdvancedAbility.DETECT_ILLUSIONS_TALENT in target_leader.advanced_abilities
            ),
            caster_has_detect_illusions=AdvancedAbility.DETECT_ILLUSIONS_TALENT in caster_leader.advanced_abilities,
            turns_on_master=turns_on_master,
            opponent_is_leader=target_leader is not None,
            log=illusion_log,
        )
        COMBAT_CAST_ILLUSION_LOG.set(tuple(illusion_log))
        if duel_result.winner == "a":
            return "a"
        if duel_result.winner == "b":
            return "b"
        return None

    if spell is Spell.GATE_DEMON:
        target_alignment = target_leader.alignment if target_leader is not None else None
        # AK.OVR 0x916A: the demon may refuse an opponent of alignment Evil, Anti-Holy or Undead (ordinals 5..7) only.
        opponent_eligible_for_refusal = (
            target_alignment is not None
            and ALIGNMENT_ORDINAL[Alignment.EVIL] <= ALIGNMENT_ORDINAL[target_alignment] <= ALIGNMENT_ORDINAL[Alignment.UNDEAD]
        )
        if opponent_eligible_for_refusal and resolve_gate_demon_refusal(rng):
            COMBAT_CAST_DETAIL.set("refused")
            return None  # the gate opened, but the demon refused to fight
        demon_species = roll_gate_demon_type(rng, target_monster, monsters_alive_in_world(state))
        demon_stats = MONSTER_COMBAT_STATS.get(demon_species)
        if demon_stats is None:
            return None
        COMBAT_CAST_DETAIL.set(MONSTER_NAMES.get(demon_species, "demon"))
        demon = Combatant(
            name=MONSTER_NAMES.get(demon_species, "demon"),
            hit_points=rng.randint(*demon_stats.hit_points_range),
            melee_skill=demon_stats.melee_skill,
            melee_damage_range=demon_stats.melee_damage,
            archery_skill=demon_stats.missile_skill,
            missile_damage_range=demon_stats.missile_damage if demon_stats.missile_damage is not None else FIRE_ARROW_DAMAGE_RANGE,
            is_undead_or_anti_holy=demon_species in (HAND_OF_DEATH_ANTI_HOLY_MONSTERS | SPIRITWRACK_UNDEAD_MONSTERS),
        )
        # Phase 1042 bug fix -- threads the same skip_temper_setup/
        # melee_swings this function's own docstring addendum
        # describes, mirroring the identical fix on Kill Enemy's own
        # retaliation duel just above.
        skip_setup = melee_setup_done[0] if melee_setup_done is not None else True
        duel_result = resolve_melee_duel(demon, target, rng, skip_temper_setup=skip_setup)
        if melee_setup_done is not None:
            melee_setup_done[0] = True
        mark_summoned_duel(
            duel_result.melee_swings, f"the {MONSTER_NAMES.get(demon_species, 'demon')}",
            slain=duel_result.winner == "b", demon=demon_species,  # the report names the demon, not the caster
        )
        if melee_swings is not None:
            # the demon is the sub-duel's "a" and fights for the caster: that is the encounter's "a" unless it answered
            melee_swings.extend(_swings_in_outer_convention(duel_result.melee_swings, flip=bool(is_defensive)))
        if duel_result.winner == "a":
            return "a"
        return None

    if spell is Spell.LAVA_POOL:
        if target_monster is not None:  # a wandering monster: its own immunities and speed
            if target_monster in LAVA_POOL_IMMUNE_MONSTERS:
                COMBAT_CAST_DETAIL.set("immune")  # _LSpInEff
                return None
            target_speed = MONSTER_COMBAT_STATS[target_monster].speed
        else:
            target_speed = lava_pool_leader_speed(AdvancedAbility.MELEE_EVASION in target_leader.advanced_abilities)
        if resolve_lava_pool_escape(target_speed, rng):
            return None
        return "a"

    if spell is Spell.AUGUR_COMBAT:
        # is_first_tactic is guaranteed True here (the "cast later" case
        # already returned above, before the cast roll).
        # AK.OVR's own estimator (``augur_combat_win_estimate``): deterministic, no simulated duel and no roll.
        estimate = _augur_estimate_for_cast(
            caster, caster_leader, target, target_leader, target_monster, state, combat_range,
            cast_slots_used, cast_spells_attempted, opponent_cast_slots_used, opponent_cast_spells_attempted,
            is_defensive,
        )
        COMBAT_CAST_DETAIL.set(augur_detail("augur", estimate))
        if caster_leader.temper is not None and augur_combat_shirks(estimate, caster_leader.temper):
            return "fled"
        return None

    if spell is Spell.HEAL:
        # "completely healed": up to his own maximum, the Scepter of Life's points included (as in the Search).
        bonus = arcane_valor_hit_points_bonus(state, caster_leader) if caster_leader is not None else 0
        words_of_healing_heal(caster, CHARACTER_HIT_POINTS + bonus)
        return None

    return None


def _swings_in_outer_convention(swings, *, flip: bool):
    """A sub-duel's swings ("a" is whoever the sub-duel passed first) in the encounter's own convention, where "a" is the
    side that started it; ``flip`` swaps the two labels."""

    if not flip:
        return list(swings)
    return [replace(swing, attacker="b" if swing.attacker == "a" else "a") for swing in swings]


def _consume_bonus_attacks(
    attacker: Combatant,
    defender: Combatant,
    rng: random.Random,
    *,
    melee_swings: list[MeleeSwing] | None = None,
    side: str = "a",
    mark: "Callable[[str], None] | None" = None,
) -> str | None:
    """Psychic Blast's/Ice Suspension's own "bonus attack rounds" -- free,
    unanswered Melee swings, resolved immediately after the CAST tactic
    that granted them (same convention as ``turn/search_execution.py``'s
    own ``_consume_bonus_attacks()``). ``attacker``/``defender`` are
    generic, caller-supplied roles (not hardcoded to this module's own
    outer ``caster``/``target`` convention) -- Phase 674's own ``_
    resolve_target_cast()`` calls this with the target playing
    ``attacker`` when *its* own Cast granted the bonus, flipping the
    ``"a"`` result back to the outer convention itself.

    Each free swing is logged in ``melee_swings`` (``side`` is the attacker's own label, ``"a"``/``"b"``) so the report
    can tell it, and ``mark("bonus")`` is called first so the report puts it after the spell that granted it.
    """

    if attacker.bonus_unanswered_attacks > 0 and mark is not None:
        mark("bonus")
    while attacker.bonus_unanswered_attacks > 0:
        attacker.bonus_unanswered_attacks -= 1
        kind = take_unanswered_round_kind(attacker)
        control_temper_adjust(attacker, defender)
        if melee_swings is not None:
            pair = (attacker, defender) if side == "a" else (defender, attacker)
            melee_swings.extend(take_temper_switches(*pair))
        raw_damage = roll_melee_attack(
            rng,
            damage_range=attacker.melee_damage_range,
            **melee_swing_terms(attacker, defender),
        )
        damage = max(0, raw_damage - attacker.melee_damage_dealt_reduction)
        if melee_swings is not None:
            melee_swings.append(MeleeSwing(attacker=side, hit=raw_damage > 0, damage=damage, unanswered=kind))
        defender.hit_points -= damage
        if defender.hit_points <= 0:
            return "a"
    return None


def _apply_successful_theft(
    state: GameState, thief: LeaderState, victim: LeaderState, rng: random.Random, *, credit: bool = True
) -> list[int]:
    """The theft's own tangible effect -- Phase 305, superseded by
    Phase 506's own full item-scan-with-decay (``turn/encounter.py``'s
    own Phase 506 addendum, ``steal_character_item_transfer_chance()``):
    the victim's own eligible items are scanned in a randomly-shuffled
    order, each independently rolled against a threshold that starts at
    75% and is halved (integer right-shift) after every item *actually
    transferred* -- a hidden item does not itself halve the threshold,
    only a successful transfer does. Gold theft stays unmodeled for an
    ordinary thief (see module docstring's own Phase 305 addendum) --
    [5.5]'s own "depends on how much he has in the treasury" clause
    never got a magnitude. **Phase 702**: `AdvancedAbility.THIEF_
    TREASURY_RAIDS`'s own text finally supplies one ("up to half of the
    treasury"), but only for a holder targeting a foreign King --
    `_resolve_steal_tactic()` below redirects that specific success case
    to `_apply_treasury_raid()` instead of calling this function at all
    (see that function's own docstring for why gold and items are
    alternatives, not cumulative, per [5.5]'s own "oro o... oggetti").

    **Phase 442**: also credits ``MeritTally.successful_thefts`` -- the
    other of the real compiled formula's own "two separate success paths
    that award the [Prince of Thieves] point" (`turn/merit_points.py
    thiefprince_merit_points()`'s own Phase 369 addendum), sibling to
    `turn/search_execution.py _resolve_steal()`'s own credit for a
    guarded-feature Steal. This one fires on every real theft ["success"]
    outcome, regardless of whether the victim held an item to actually
    take -- the rulebook's own "+1 per successful theft result" reads as
    "the Steal attempt itself succeeded," not "and something was
    physically stolen," matching the unconditional gold-or-item wording
    that already treats an empty-handed success as still a success.

    **Phase 457**: also awards the thief's own real ``Add_Experience``
    credit (`turn/experience.py`, `AKGEN_reverse_engineering_report
    (2).md` SS3.3's own Thief row -- base 15, "evento di furto
    qualificante"). See module docstring's own Phase 457 addendum for
    why this specific success branch (not Practice's own Banditry/
    Piracy side effects) is the real, non-Practice-triggered "qualifying
    theft event" this base-15 call site refers to.

    **Phase 777**: returns the real item ids actually transferred (in
    shuffle order, possibly empty) -- backlog #19's own STEAL-family
    narration (`report/turn_report.py describe_steal()`) needs to know
    what was stolen, not just that the attempt succeeded.
    """

    if credit:  # False when a Treasury raid on the same theft already credited the merit point and the experience
        thief.merit_tally.successful_thefts += 1
    items = list(state.items_held_by(victim.leader_id))
    # A manual Fisher-Yates over rng.random() rather than rng.shuffle():
    # shuffle() draws through _randbelow()/getrandbits() instead of
    # random(), which every other roll in this project (and the test
    # suite's own ScriptedRandom) doesn't script -- see this project's
    # standing RNG convention of only ever consuming .random()/.choice().
    for i in range(len(items) - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        items[i], items[j] = items[j], items[i]
    items_already_stolen = 0
    stolen_item_ids: list[int] = []
    for item in items:
        if resolve_steal_character_item_transfer(items_already_stolen, rng):
            state.transfer_item(item.item_id, thief.leader_id)
            items_already_stolen += 1
            stolen_item_ids.append(item.item_id)
    if credit:
        add_experience(thief, Ability.THIEF, 15, rng)
    return stolen_item_ids


def _apply_pay_theft(state: GameState, thief: LeaderState, victim: LeaderState, rng: random.Random) -> int:
    """What a successful Steal also takes from a Hero of another Kingdom besides his items (user ruling 2026-12-21): gold, "al
    massimo i soldi della sua paga" -- at most what the Hero is paid each turn (the "Pay" of CHARACTERS) -- taken from the treasury
    of the Kingdom he serves and given to the thief's own Kingdom. Nothing from a King (he is not paid; a Treasury Raid is his
    case), from a free Hero (no treasury), to a thief who serves no Kingdom (no treasury to receive it) or inside the same
    Kingdom. Returns the gold taken."""

    if victim.is_king or victim.kingdom_id is None or thief.kingdom_id is None or victim.kingdom_id == thief.kingdom_id:
        return 0
    victim_kingdom = state.kingdoms.get(victim.kingdom_id)
    thief_kingdom = state.kingdoms.get(thief.kingdom_id)
    if victim_kingdom is None or thief_kingdom is None or victim_kingdom.treasury <= 0:
        return 0
    pay = leader_pay(state, victim, find_king_of_kingdom(state, victim.kingdom_id))
    if pay <= 0:
        return 0
    amount = min(rng.randint(1, pay), victim_kingdom.treasury)
    victim_kingdom.treasury -= amount
    thief_kingdom.treasury += amount
    return amount


def _apply_treasury_raid(state: GameState, thief: LeaderState, king: LeaderState, rng: random.Random) -> int:
    """``AdvancedAbility.THIEF_TREASURY_RAIDS``' own real effect (Phase
    702) -- a successful Steal against a foreign King's treasury
    *replaces* ``_apply_successful_theft()``'s own item transfer above,
    rather than adding to it: [5.5]'s own Italian text already frames
    "oro o uno o piu' oggetti magici" (gold OR one or more magic items)
    as alternatives, and only this ability's own text supplies a real
    magnitude for the gold half.

    Same merit/XP crediting as ``_apply_successful_theft()`` (the Steal
    attempt itself succeeded either way), but raids ``turn/encounter.py
    treasury_raid_amount()``'s own "up to half" cut of the King's
    kingdom treasury instead of scanning for items. Returns the amount
    raided.
    """

    thief.merit_tally.successful_thefts += 1
    kingdom = state.kingdoms[king.kingdom_id]
    amount = treasury_raid_amount(kingdom.treasury, rng)
    kingdom.treasury -= amount
    if thief.kingdom_id is not None:
        state.kingdoms[thief.kingdom_id].treasury += amount
    add_experience(thief, Ability.THIEF, 15, rng)
    return amount


def _resolve_steal_tactic(
    caster_leader: LeaderState | None,
    caster: Combatant,
    target_leader: LeaderState | None,
    state: GameState,
    rng: random.Random,
) -> tuple[str, int, list[int]]:
    """Steal [ST], rulebook [5.5] -- Phase 305, superseded by Phase 506
    with the real disassembly-sourced success/evasion formulas (see
    ``turn/encounter.py``'s own Phase 506 addendum) and a ransom-formula
    fix. See module docstring's own Phase 305 addendum for the full
    quoted rulebook text and the reasoning behind every branch below.

    Returns an ``(outcome, gold_raided, stolen_item_ids)`` triple.
    ``outcome`` is ``"success"`` (theft applied, plan continues),
    ``"evaded"`` (failed but not caught, plan continues), ``"executed"``
    (thief killed outright, no combat), ``"ransom"`` (King-thief
    captured by a King or an army-commanding Hero, nobody dies -- Phase
    526 extended this beyond King-vs-King specifically, see module
    docstring's own Phase 526 addendum), ``"combat"`` (caller must
    resolve a forced personal-combat encounter at a freshly-rolled
    range), or ``"unresolved"`` (a garrison commander with no
    ``LeaderState``, below -- the one remaining case no sourced branch
    covers). ``gold_raided`` (Phase 702) is non-zero only for a
    successful ``AdvancedAbility.THIEF_TREASURY_RAIDS`` raid against a
    foreign King -- see below. ``stolen_item_ids`` (Phase 777) is the
    real item ids `_apply_successful_theft()` actually transferred --
    non-empty only for an ordinary (non-Treasury-Raid) ``"success"``.

    A garrison commander (``caster_leader``/``target_leader`` is
    ``None``, Phase 291's own Duel reuse) can neither attempt nor be a
    Steal target -- no ``LeaderState`` exists to read a Thief skill,
    royal status, or army command from.
    """

    if caster_leader is None or target_leader is None:
        return "unresolved", 0, []

    level = effective_skill_level(state, caster_leader, Ability.THIEF)
    target_leads_army = bool(state.armies_commanded_by(target_leader.leader_id))
    target_leads_army_or_is_king = target_leader.is_king or target_leads_army
    has_thief_mastery = bool(caster_leader.advanced_abilities & STEAL_THIEF_MASTERY_ABILITIES)
    has_enhanced_invisibility = AdvancedAbility.ENHANCED_INVISIBILITY in caster_leader.advanced_abilities
    # Phase 702/786: AdvancedAbility.THIEF_TREASURY_RAIDS -- "targets the
    # treasury of a foreign king." Phase 786 (`AKGEN_reverse_engineering_
    # report (3).md` SS39.2, the same document already cited for Phase
    # 785's own amount formula) found the real, disassembled binary only
    # ever increments the guard counter after a SUCCESSFUL raid -- not
    # "in either case, success or failure alike" the way the manual's own
    # text (and Phase 702's own original reading of it) says. Per this
    # project's own standing "manual vs. AKGEN-report conflict -- ask the
    # user" rule, the user confirmed following the binary: the counter is
    # only read here (no increment), and incremented only inside the
    # `is_treasury_raid` success branch below.
    # User ruling 2026-12-21: gold is taken from a foreign King by ANY thief ([5.5] point 2: "se la vittima è un Re, c'è la
    # possibilità di sottrargli una certa quantità di oro"), not only by one with the Treasury Raids ability, which only widens
    # the reach (the King's home province) and the acceptance of the encounter (see ``execute_challenge``). Same amount
    # formula and same guard counter for everybody.
    is_treasury_raid = (
        target_leader.is_king
        and target_leader.kingdom_id is not None
        and caster_leader.kingdom_id is not None
        and target_leader.kingdom_id != caster_leader.kingdom_id
    )
    treasury_raid_guard_counter = 0
    if is_treasury_raid:
        victim_kingdom = state.kingdoms.get(target_leader.kingdom_id)
        if victim_kingdom is not None:
            treasury_raid_guard_counter = victim_kingdom.treasury_raid_attempts_this_turn
    if resolve_steal_attempt(
        level,
        rng,
        has_thief_mastery=has_thief_mastery,
        is_invisible=caster.is_invisible,
        has_enhanced_invisibility=has_enhanced_invisibility,
        target_leads_army_or_is_king=target_leads_army_or_is_king,
        treasury_raid_guard_counter=treasury_raid_guard_counter,
    ):
        if is_treasury_raid:
            victim_kingdom = state.kingdoms.get(target_leader.kingdom_id)
            if victim_kingdom is not None:
                victim_kingdom.treasury_raid_attempts_this_turn += 1
            # User ruling 2026-12-21: a King is robbed of gold AND of magic items if he has any ("oro e oggetti").
            gold = _apply_treasury_raid(state, caster_leader, target_leader, rng)
            return "success", gold, _apply_successful_theft(state, caster_leader, target_leader, rng, credit=False)
        stolen_item_ids = _apply_successful_theft(state, caster_leader, target_leader, rng)
        return "success", _apply_pay_theft(state, caster_leader, target_leader, rng), stolen_item_ids
    if resolve_steal_evasion(level, rng):
        return "evaded", 0, []

    if not target_leads_army_or_is_king:
        return "combat", 0, []
    if not caster_leader.is_king:
        return "executed", 0, []
    # Phase 526: AKGEN_reverse_engineering_report (3).md SS42's own capture
    # table/pseudocode pays ransom to "LKing(victim)" whenever the victim
    # is king_or_army_leader -- no separate branch for a King thief caught
    # by a King versus by a non-King army-commanding Hero. See module
    # docstring's own Phase 526 addendum for the full sourcing.
    thief_kingdom = state.kingdoms.get(caster_leader.kingdom_id) if caster_leader.kingdom_id is not None else None
    if thief_kingdom is None or thief_kingdom.treasury <= 0:
        return "executed", 0, []
    # User ruling 2026-12-21: a King with gold but without a single province, land or sea (a wandering King), is executed all the
    # same -- he has no realm to pay a ransom from.
    if not any(province.owner_kingdom_id == caster_leader.kingdom_id for province in state.provinces.values()):
        return "executed", 0, []
    ransom = steal_ransom_amount(thief_kingdom.treasury)
    thief_kingdom.treasury -= ransom
    victim_kingdom = state.kingdoms.get(target_leader.kingdom_id) if target_leader.kingdom_id is not None else None
    if victim_kingdom is not None:
        victim_kingdom.treasury += ransom
    return "ransom", ransom, []  # the gold in the second slot is what the King paid, told by the report (user request 2026-12-21)


@dataclass(frozen=True, slots=True)
class CombatCastEvent:
    """One spell a fighter tried in a personal combat, in the order it was cast: who cast it at whom, whether it took
    effect and how many hit points it cost the target and the caster -- what the report needs to tell it ("Garin let
    fly a Fireball spell and scored 11 damage points on the Giant Eagle.")."""

    caster_name: str
    target_name: str
    spell: Spell
    succeeded: bool
    damage_dealt: int = 0
    damage_taken: int = 0
    # The spell came from the target of the encounter (it answered), not from the one who started it.
    by_target: bool = False
    # The damage taken just before dissolved the spell the character was about to cast ([5.1]); ``succeeded`` is False.
    disrupted: bool = False
    # The caster tried to cast but a Spiritwrack / Hand of Death had taken the power to cast from him ("La vittima non può
    # lanciare incantesimi"): nothing happens, and the report says that he tried; ``succeeded`` is False.
    blocked: bool = False
    # Mirror Image: what the illusion and the victim did to each other (see ``resolve_mirror_image_duel()``'s ``log``).
    illusion_log: tuple = ()
    # What the five secret combat spells did, for the report (they have no Pascal text): how the fight went for the
    # caster -- "won" (the target is dead), "lost" (the caster is), "fled", "" (it goes on) --, the hit points a Words
    # of Healing gave back, and ``detail`` (the demon that answered a Gate Demon, "refused" when it would not fight, the
    # Valhalla hero an Illusory Hero showed).
    outcome: str = ""
    healed: int = 0
    detail: str = ""
    # The spell was cast with a magic item (a wand, Use_MI in the Encounter Plan): SAY.PAS `_LUse` tells the invocation, and
    # ``wand_exhausted`` (its last charge) `_TrDust` ("it crumbled to dust and merged with the sands of time").
    wand: Treasure | None = None
    wand_exhausted: bool = False
    # The magic items a spell took from its victim on the spot (Ice Suspension on a guardian: SAY.PAS ``G_ISpoils``).
    items: tuple = ()
    # For a spell the character could not even try (``detail`` in ``COMBAT_CAST_REFUSALS``): the talent it needs and the
    # caster's own "his"/"her"/"their".
    ability: Ability | None = None
    possessive: str = "his"
    # The Place of Power that raised the chance of this cast (Search only): (the feature's type, the spell's talent).
    place_of_power: tuple | None = None


# Why a character may not try a spell of the Encounter Plan: no skill in its talent, the same spell already tried in this
# fight, the talent's combat casts all used, a secret spell beyond him.
COMBAT_CAST_REFUSALS = ("no_skill", "repeated", "no_slots", "unknown")


def refused_cast_event(caster_leader: LeaderState, caster_name: str, target_name: str, spell: Spell, detail: str, **kwargs) -> CombatCastEvent:
    """The record of a spell that was refused before any roll, with what the report needs to tell why."""

    return CombatCastEvent(
        caster_name, target_name, spell, False, detail=detail,
        ability=combat_spell_ability(spell, caster_is_undead=caster_leader.alignment is Alignment.UNDEAD),
        possessive={Sex.FEMALE: "her", Sex.NON_BINARY: "their"}.get(caster_leader.sex, "his"),
        **kwargs,
    )


# Set by the combat-spell resolvers for the report (see ``CombatCastEvent.detail``); read and cleared by the wrapper that
# builds the event.
COMBAT_CAST_DETAIL: ContextVar[str] = ContextVar("combat_cast_detail", default="")
# The Mirror Image duel's own log (``resolve_mirror_image_duel(log=...)``), handed to the event the same way.
COMBAT_CAST_ILLUSION_LOG: ContextVar[tuple] = ContextVar("combat_cast_illusion_log", default=())
# The magic items a spell took from the monster it froze (``CombatCastEvent.items``), handed over the same way.
COMBAT_CAST_ITEMS: ContextVar[tuple] = ContextVar("combat_cast_items", default=())


@dataclass(slots=True)
class ChallengeCombatOutcome:
    winner: str | None  # "a" (challenger/pursuer) / "b" (target) / None (inconclusive)
    fled: bool = False
    # The target (a wandering monster, with a plan of its own) ran away wounded: its plan's FLEE came up
    # once it was down to half its hit points or less. ``winner`` is "a" then.
    target_fled: bool = False
    # Phase 306: whichever Steal outcome `_resolve_steal_tactic()` returned
    # ("success"/"evaded"/"executed"/"ransom"/"combat"/"unresolved"), if the
    # plan contained a STEAL tactic at all -- carried through to whatever
    # this function eventually returns (not just a terminal STEAL branch),
    # so `report/turn_report.py describe_steal()` can narrate it even when
    # the encounter's actual winner was decided by a later tactic.
    steal_outcome: str | None = None
    # Set only when steal_outcome == "combat" -- the freshly-rolled range
    # the capture-combat happened at, needed to pick the right `SNEAKUP_
    # RANGE_*` clause.
    steal_capture_range: CombatRange | None = None
    # Phase 702: non-zero only for a successful AdvancedAbility.THIEF_
    # TREASURY_RAIDS raid against a foreign King -- see `_apply_
    # treasury_raid()`'s own docstring for why this replaces, not adds
    # to, an ordinary item theft.
    gold_raided: int = 0
    # Phase 777: the real item ids `_apply_successful_theft()` actually
    # transferred -- non-empty only for an ordinary (non-Treasury-Raid)
    # successful Steal. Backlog #19's own STEAL-family narration
    # (`report/turn_report.py describe_steal()`) needs this to know what
    # was stolen, not just that the attempt succeeded.
    stolen_item_ids: list[int] = field(default_factory=list)
    # Phase 417: per-shot/per-swing combat detail, mirroring `turn/
    # search_execution.py SearchExecutionResult`'s own `fire_arrow_shots`/
    # `melee_swings` fields (Phase 175/415/416) -- accumulated across
    # every real combat call site in `resolve_challenge_combat()` below,
    # not just whichever one happened to be decisive, so `report/
    # turn_report.py` can narrate the whole encounter, not only its
    # final blow.
    fire_arrow_shots: tuple[FireArrowShot, ...] = ()
    melee_swings: tuple[MeleeSwing, ...] = ()
    # Phase 858 (continuing the manual report-completeness sweep):
    # `turn/encounter.py resolve_personal_combat_spell_cast()` is a real,
    # sourced (AKGEN_reverse_engineering_report (2).md SS21.1) probabilistic
    # cast-success roll -- the module comment above `report/turn_report.py
    # render_spell_fizzled_in_combat()` (SBUNGLE.X) claimed "this project's
    # combat resolution has no probabilistic spell-fizzle roll of its own
    # either," which was stale: this roll IS exactly that, at both real
    # call sites (this module and `turn/search_execution.py`). One
    # `(caster_name, spell)` entry per `CAST` tactic whose roll came back
    # `False` with no other precondition failure -- excludes `CONTROL_
    # UNDEAD`'s own failure (a real, distinct, differently-narrated effect
    # via `control_undead_failure_new_hit_points()`, checked in its own
    # branch *before* the generic `if not succeeded: return None` this
    # list is populated from).
    fizzled_spells: tuple[tuple[str, Spell], ...] = ()
    # 2026-11-21: every Hand of Death channel this encounter ran, one
    # ``(caster_name, target_name, squeeze_hits, interrupt_damage, ending)``
    # entry each; ``ending`` is "won" / "interrupted" / "caster_killed" /
    # "immune" (the spell never engaged). Previously none of it reached the
    # report -- not even a winning channel -- so a real cast looked like it
    # was never carried out.
    hand_of_death_channels: tuple[tuple[str, str, tuple[int, ...], int | None, str, tuple[int, ...]], ...] = ()
    # Every personal-combat spell that came off, as ``(caster leader id, its school)`` -- what the caller
    # credits with school experience (``award_combat_cast_experience``).
    cast_successes: tuple[tuple[int, Ability], ...] = ()
    # Every spell tried, in order (fizzles included): see ``CombatCastEvent``.
    cast_events: tuple[CombatCastEvent, ...] = ()
    # Where the range changed / a shot was refused, with how many casts, shots, swings and channels came before (the report
    # tells them in order): ``(kind, side, range, casts, shots, swings, channels)``.
    round_markers: tuple[tuple, ...] = ()
    wielded_weapons: tuple[Treasure | None, Treasure | None] = (None, None)  # (a, b): what each side held when the fight began (_LWield)


def award_combat_cast_experience(
    state: GameState, cast_successes: tuple[tuple[int, Ability], ...], rng: random.Random
) -> None:
    """School experience (base 10, [3.13]) for each spell cast in a personal combat that took effect --
    "skill 0 stays excluded", as for an Action Cast."""

    for leader_id, ability in cast_successes:
        caster = state.leaders.get(leader_id)
        if caster is None or caster.skills is None or caster.skills.pair_for_ability(ability)[0] < 1:
            continue
        add_experience(caster, ability, 10, rng)


def _close_to(target_range: CombatRange, current_range: CombatRange) -> CombatRange:
    """Phase 292, one-tier-per-call fixed 2026-11-04 (RULES.AK [5.2]/
    [5.3], quoted in full at this function's own call sites below):
    advances ``current_range`` by exactly **one** tier toward
    ``target_range`` -- closing the distance is pure movement, consumes
    no roll of its own (the same "movement itself consumes no RNG"
    convention this project's own Move/Pursue/Trail chase-step
    primitives already established), but **does consume the whole
    round it happens in** for whoever is closing -- no attack from them
    that same round. A caller whose own target range is more than one
    tier away must call this once per round and let the loop run; it no
    longer silently jumps straight to ``target_range`` in one call (this
    docstring's own "one tier per round" was already the intent even
    before this fix -- the code just never matched it). Never widens
    the range back out -- there is no rulebook mechanic for retreating
    to a farther range mid-Encounter.
    """

    if current_range.value < target_range.value:
        return CombatRange(current_range.value + 1)
    return current_range


def resolve_challenge_combat(
    tactics: list[SearchTactic],
    caster_leader: LeaderState | None,
    caster: Combatant,
    target_leader: LeaderState | None,
    target: Combatant,
    state: GameState,
    rng: random.Random,
    *,
    target_tactics: list[SearchTactic] | None = None,
    target_retreats_when_wounded: bool = False,
    target_opens_with_missiles: bool = False,
    target_monster: Monster | None = None,
    flight_always: bool = False,
) -> ChallengeCombatOutcome:
    """Walks an Encounter Plan's full ``SearchTactic`` list (not just each
    entry's own ``.maneuver``, unlike ``turn/encounter.py resolve_
    encounter_combat()``), dispatching ``Maneuver.CAST`` through
    ``_resolve_personal_combat_cast()`` in addition to the Fire-Arrow-
    then-Melee walk that function already implements. See module
    docstring's own Phase 290 addendum.

    ``caster_leader``/``target_leader`` accept ``None`` (Phase 291) for
    ``turn/battle_orchestrator.py``'s own Duel reuse, where a side can be
    the provincial garrison commander -- no real ``LeaderState`` exists
    for it. See ``_resolve_personal_combat_cast()``'s own docstring for
    what ``None`` means on each side.

    **Phase 292 -- the real round-based range engine.** Tracks a single
    ``current_range`` (``turn/encounter.py CombatRange``, starting at
    ``SPELL_RANGE`` per [5.0]'s own "Encounters usually begin at spell
    range" -- see ``turn/encounter.py``'s own Phase 179 addendum for the
    full quoted rulebook text this models):

    - **``CAST`` never needs to close range** -- "spell range... allows
      only the use of spells" through "melee zone[:] only spells or
      hand-to-hand attacks" confirms spells are usable at every range.
      At ``MELEE_RANGE`` specifically, [5.0]'s own "[melee attacks]
      will always have precedence" is modeled as a real *disruption*
      check: the target (which has no Encounter Plan of its own -- this
      project's established one-directional-target scoping) gets one
      reactive Melee swing at the caster (``resolve_reactive_melee_
      swing()``) *before* the cast is even attempted. A landed hit rolls
      ``resolve_spell_disruption()`` against the actual damage dealt; a
      miss rolls ``resolve_spell_disruption_from_missed_attack()``'s own
      flat 30% instead ([5.1], corrected formula -- see ``turn/
      encounter.py``'s own Phase 292 addendum). A disrupted cast never
      reaches ``_resolve_personal_combat_cast()`` at all -- "the caster
      loses a turn" is modeled as the tactic being consumed with no
      effect, the same outcome a failed cast-chance roll already
      produces, so no new outcome branch is needed. Disruption is
      deliberately **not** checked at ``SPELL_RANGE``/``BOW_RANGE``
      (module docstring's own established scope: the target has no
      reciprocal Fire Arrow of its own modeled here).
    - **``SHOOT`` closes ``SPELL_RANGE`` -> ``BOW_RANGE`` first** (one
      free round, per the helper above), then fires atomically via the
      existing ``resolve_fire_arrow_duel()`` -- unchanged from before
      this phase, still a whole self-contained duel in one call, not
      stepped round-by-round. **At ``MELEE_RANGE``, ``SHOOT`` is
      ignored outright** ("In the melee zone, only spells or hand-to-
      hand attacks") -- the tactic is skipped with no effect, exactly
      like an already-unwired tactic.
    - **``MELEE`` closes all the way to ``MELEE_RANGE``** (up to two
      free rounds from ``SPELL_RANGE``), then fights via ``turn/
      encounter.py resolve_one_melee_round()``/``resolve_melee_duel()``.
      **Which of the two depends on whether it is this Encounter Plan's
      own last tactic**: if more tactics follow it in the list (the
      real shape a plan needs to genuinely interleave "swing this
      round, cast next round" -- the Marzials/Ablamor worked example's
      own "mutual Melee exchanges" interrupted by disrupted casts), only
      **one round** is fought (``resolve_one_melee_round()``) before
      falling through to whatever tactic comes next -- a decisive kill
      still ends the encounter immediately, but an undecided round lets
      a following ``CAST`` genuinely see ``current_range is MELEE_
      RANGE`` and trigger the disruption check above. If it is the
      *last* tactic (or the only one), the full atomic ``resolve_melee_
      duel()`` still runs to its own conclusion in one call, exactly as
      before this phase -- **every real caller and test today only ever
      orders ``MELEE`` last**, so this preserves 100% of existing RNG-
      consumption sequences unchanged; only a genuinely new plan shape
      (``MELEE`` followed by more tactics) exercises the new one-round
      path at all.
    - **An exhausted tactic list still defaults to Melee** (unchanged
      from before this phase), forcing ``current_range`` to
      ``MELEE_RANGE`` first via the same closing helper, then fighting
      the same atomic ``resolve_melee_duel()`` to its own conclusion --
      this still runs even when a preceding non-last ``MELEE`` tactic
      already stepped some rounds without a decisive winner, simply
      continuing from wherever hit points currently stand.

    **Phase 294 addendum -- a real Temper-setup gap, found while building
    the analogous (correct) engine in ``turn/search_execution.py``
    (Phase 293), fixed here.** ``apply_temper_melee_setup()`` (Furia/
    Intimidazione/Slancio/Schivare, Phase 284) is normally applied
    exactly once, internally, by ``resolve_melee_duel()`` itself -- but
    the non-last-``MELEE`` round-stepping branch never went through that
    function at all, so a caster's/target's own Temper effects silently
    never applied for that one specific plan shape (a ``MELEE`` tactic
    followed by more tactics). A new one-shot ``melee_setup_done`` flag
    now calls ``apply_temper_melee_setup()`` directly, exactly once,
    right before the *first* ``resolve_one_melee_round()`` call. Every
    real caller/test today only ever orders ``MELEE`` last, so this fix
    is inert for all of them -- it only changes behavior for the same
    genuinely new plan shape Phase 292's own docstring already flagged
    as the only thing exercising the one-round path at all.

    **Phase 297 correction -- the "guarded so it never also runs" claim
    above was wrong, a real bug found in a dedicated bug-hunt audit.**
    Both places this function still calls the atomic ``resolve_melee_
    duel()`` (the last-tactic path just below, and the exhausted-
    tactic-list fallback at the end of this function) called it
    unconditionally -- and ``resolve_melee_duel()`` itself always applies
    Temper setup internally. So a plan like ``[MELEE, TALK, MELEE]``
    (a non-last ``MELEE`` that sets ``melee_setup_done`` via round-
    stepping, followed by a *second* ``MELEE`` that happens to be the
    plan's own last tactic) really did double-apply -- confirmed live,
    not just read: a Cautious combatant's own defensive multiplier
    compounded 1.0 -> 0.9 -> 0.81 instead of the intended single 0.9,
    and a Berserk combatant's own bonus hit points could apply twice.
    Fixed by giving ``resolve_melee_duel()`` a new ``skip_temper_setup``
    parameter (``turn/encounter.py``'s own Phase 297 addendum) and
    passing ``skip_temper_setup=melee_setup_done`` at both call sites --
    inert whenever ``melee_setup_done`` is still ``False`` (the setup
    genuinely hasn't run yet, so the atomic path should still do it
    itself), and skips exactly the redundant second call otherwise.

    **Phase 305 addendum -- character-vs-character Steal [ST], rulebook
    [5.5], generalizing ``turn/search_execution.py _resolve_steal()``'s
    own monster-target case (Phase 239) to a leader target.** Quoted in
    full: "Il personaggio tenta di rubare il suo avversario, Re, Eroe o
    mostro che sia. Ci sono due possibilita': o ci riesce oppure viene
    scoperto. Se la tattica Steal riesce il personaggio puo' portar via
    oro o uno o piu' oggetti magici (sempre che siano presenti). La
    probabilita' base di riuscita e' del 15% piu' 15% per livello di
    abilita', ma si applicano le seguenti modifiche. 1) Se il ladro
    prende di mira un personaggio che e' alla guida di un esercito le sue
    probabilita' di riuscita sono dimezzate. 2) Se la vittima e' un Re,
    c'e' la possibilita' di sottrargli una certa quantita' di oro (dipende
    da quanto ha nella tesoreria in quel momento). Se il ladro fallisce
    nei suoi tentativi di furto non verra' necessariamente arrestato: le
    probabilita' di evitare la cattura sono in funzione del livello di
    abilita' del ladro. In caso di cattura le possibilita' sono tre: se
    il ladro e' un Eroe che ha provato a derubare un Re o un altro Eroe
    che comanda unita' militari, viene giustiziato; se il ladro e' un
    personaggio che ha tentato di derubare un mostro o un Eroe che non
    comanda unita' militari, si ha un combattimento individuale, a una
    distanza scelta a caso; se il ladro e' un Re che ha tentato di
    derubare un altro Re, perde meta' dell'oro della sua tesoreria come
    prezzo del riscatto (se non ha oro verra' giustiziato)."

    Reuses ``turn/encounter.py``'s own ``steal_success_chance()``/
    ``resolve_steal_attempt()``/``resolve_steal_evasion()`` (Phase 239)
    unchanged -- the base 15%+15%/level success formula, the target-
    leads-an-army halving, and the evasion-after-failure roll are all
    already sourced primitives with no leader-vs-monster assumption
    baked in.

    ~~**Gold theft's own magnitude is still not modeled** -- ``turn/
    encounter.py``'s own Phase 239 addendum already confirmed this
    formula "confirmed absent" for the King-victim case specifically,
    noting "a future Challenge/Pursue-side Steal would still need it";
    this phase *is* that future consumer, and the text still gives no
    number to build against. Generalizing further: only a King's own
    ``KingdomState.treasury`` is a real gold pool in this project's
    model at all (an ordinary Hero holds no gold of his own), so gold
    theft stays unmodeled for every target, not just Kings.~~ --
    **partially closed as of Phase 702**: ``AdvancedAbility.THIEF_
    TREASURY_RAIDS``'s own text supplied a real magnitude after all
    ("up to half of the treasury"), for a holder targeting a foreign
    King specifically -- see ``_apply_successful_theft()``'s own Phase
    702 addendum just below and ``_apply_treasury_raid()``. Gold theft
    stays genuinely unmodeled only for the remaining case: an ordinary
    thief with no ``THIEF_TREASURY_RAIDS`` (or any thief targeting a
    non-King, who holds no gold pool to begin with).
    ``_apply_successful_theft()`` below models the other half of "oro o
    uno o piu' oggetti magici" instead -- item theft, which has both a
    clean mechanism (``GameState.transfer_item()``, Phase 140) and no
    magnitude ambiguity once "how many" is read as one (see that
    function's own docstring for why).

    **The three capture consequences, and one combination the [5.5] text
    doesn't cover.** ``_resolve_steal_tactic()`` below implements all
    three sourced branches directly off ``LeaderState.is_king`` and
    ``target_leads_army``: Hero-thief-vs-(King-or-army-Hero) is executed;
    King-thief-vs-King pays half the thief's own kingdom treasury as
    ransom (or is executed if that treasury is already empty); anyone
    (Hero or King) caught targeting a monster or a non-army-commanding
    Hero is moved to a freshly-rolled random combat range ("a una
    distanza scelta a caso") for the encounter to continue from. **A King
    caught robbing an army-commanding Hero who isn't also a King matched
    none of the three literal [5.5] branches** (the execution rule is
    scoped to a Hero thief, the ransom rule to a King *victim*) -- left
    genuinely unresolved (the thief is caught, nothing further happens)
    rather than borrowing an outcome from either neighboring branch on a
    guess.

    **Phase 526 addendum -- the dossier resolves this exact combination.**
    ``AKGEN_reverse_engineering_report (3).md`` SS42 ("Se STEAL fallisce")
    gives the real compiled capture table and pseudocode, disassembled
    from `AK.OVR:0x1AC8D-0x1AF99`. Its own capture table has a row this
    [5.5] text alone doesn't: "Re con tesoreria >0 | Eroe che conduce un
    esercito | stesso riscatto al Regno dell'Eroe" (a King thief with
    treasury > 0, caught by an army-commanding Hero, pays the very same
    ransom to the Hero's own Kingdom) and "Re con tesoreria =0 | Re/Eroe
    con esercito | esecuzione e confisca" (empty treasury -- executed,
    same as the King-vs-King case). The pseudocode makes this explicit --
    the real branch condition is only `IsKing(thief)` and `victim_is_
    king_or_army_leader(victim)`, paying ransom to `LKing(victim)` (the
    King of the victim's own Kingdom) unconditionally, with **no separate
    check for whether the victim personally is that King** -- a King
    thief and an army-commanding-Hero victim were never a genuinely
    unaddressed combination in the real engine, only in the [5.5] rulebook
    prose alone. ``_resolve_steal_tactic()`` below now merges the two
    branches: any King-thief capture (`target_leads_army_or_is_king`)
    pays ransom to the victim's own Kingdom treasury (already how this
    project models "the Hero's own Kingdom", since only ``KingdomState.
    treasury`` is a real gold pool here) or is executed if the thief's own
    treasury is already empty, regardless of whether the victim is
    personally the King or an army-commanding Hero. ``"unresolved"`` is
    now reserved solely for the pre-existing garrison-commander case (no
    ``LeaderState`` to read from at all), a structurally different,
    still-genuinely-unaddressed situation.

    **Resolved (backlog #12, closed 2026-09-10, comment-only)**:
    [3.12]'s own English-only clause ("If the Steal tactic is used in
    such a restricted encounter, the chance of success is halved") and
    the Italian [5.5] target-leads-an-army halving are **the same rule**,
    not two independently stacking halvings -- confirmed by the exact
    same dossier already cited above for the success formula itself
    (``AKGEN_reverse_engineering_report (3).md`` SS35, the sentence
    immediately preceding the compiled formula): "Le normali
    restrizioni di incontro non impediscono il furto, ma lasciano un
    malus: contro un Re o contro un Eroe che conduce un esercito la
    probabilita' viene dimezzata" (the ordinary encounter-acceptance
    restrictions don't block Steal outright, but leave a malus --
    against a King or an army-leading Hero, the chance is halved). The
    compiled formula itself (``AK.OVR:0x1AADA-0x1AB94``, quoted in full
    two sections above) has exactly one halving term in its own
    divisor (``H``, "1 against a King/army-leading Hero, 0 otherwise")
    -- no second, independent term for "the plan also carries combat
    tactics" exists anywhere in it. Re-reading the full Italian [3.12]
    text directly (``Regolamento AK.txt`` lines 771-787) confirms why:
    "questi incontri 'limitati'" ("these 'restricted' encounters") is
    the rulebook's own paraphrase for exactly the encounters where the
    King/Hero acceptance restrictions apply in the first place -- i.e.
    targeting a King or an army-leading Hero -- not a separate condition
    about the plan's own tactic composition. ``target_leads_army_or_
    is_king`` (already wired above, unchanged by this fix) is already
    the complete, correct implementation of both clauses at once.

    **Not wired for Search's own monster-target case** -- ``turn/
    search_execution.py _resolve_steal()`` keeps its own, narrower
    implementation unchanged (a guardian monster is never a King, never
    commands an army, and never holds an ``ItemInstance`` in this
    project's model), so nothing here replaces it.

    **Phase 306 correction -- capture no longer atomically resolves a
    duel.** Phase 305's original "combat" branch called ``resolve_melee_
    duel()``/``resolve_fire_arrow_duel()`` directly, self-contained,
    exactly mirroring Search's own ``_resolve_steal()``. A real worked
    example, [11.3]'s own "ESEMPI DI PIANI D'INCONTRO", reads: "CA-IN,
    ST, FL, ME. Lanciare l'incantesimo invisibilita' e tentare di rubare.
    Se scoperti tentare di fuggire e, se nel caso non riuscisse, lanciarsi
    in mischia." ("Cast Invisibility and attempt to steal. If discovered,
    try to Flee, and if that doesn't work, engage in Melee.") -- getting
    caught is meant to hand control back to the plan's *own next tactic*
    (Flee, then Melee), not short-circuit straight into an atomic duel
    that skips over it. The fix: the STEAL branch now sets ``current_
    range`` outright to the freshly-rolled range (not merely advanced via
    ``_close_to()`` -- "a randomly chosen distance" is a fresh
    confrontation, not a continuation) and ``continue``s the walk, the
    same way a SHOOT/MELEE tactic already leaves ``current_range`` for
    whatever comes next. **Stale as of Phase 743** (this paragraph is
    frozen at the time it was written): ``Maneuver.FLEE`` is real and
    wired in this module now (`effective_flee_chance()`/`FLEE_CHANCE`,
    the caster's own main-loop branch) -- a following ``FLEE`` picks up
    from the rolled range exactly like the ``MELEE`` case this paragraph
    already describes; only the *target's* own reactive Flee agency
    stays unwired (Phase 743's own explicit scope boundary). No test exercised
    the old atomic path with a following tactic, so this is a correction
    caught before it shipped a wrong default, not a regression fix.

    **Phase 702 addendum -- a Steal-only plan now reaches this function.**
    Previously (Phase 305/306): ``execute_challenge()``'s own ``not has_
    combat_intent(request)`` short-circuit (Phase 50) returned before
    ever calling this function for a plan with no Melee/Fire-Arrow/
    decodable-Cast tactic alongside ``STEAL``, since [3.12]'s own text
    deliberately excludes Steal from "combat intent" -- a real, then-
    consciously-not-fixed gap, since no available real data attested a
    Steal-only plan (both of [11.3]'s own worked examples always pair
    ``ST`` with a real combat tactic). ``AdvancedAbility.THIEF_TREASURY_
    RAIDS``'s own text ("Of course, there must be a ST-eal tactic in the
    encounter plan" -- no mention of also needing a combat tactic) made
    this gap concretely block the ability's own most natural plan shape,
    so the user confirmed fixing it directly: ``execute_challenge()``'s
    guard now also passes through whenever the plan contains ``STEAL``,
    regardless of whether it's a treasury raid -- a small, generally-
    scoped fix, not narrowly gated to this one ability.

    **Phase 674 -- `target_tactics` (rulebook [5.10]'s own "used in
    every Encounter solicited by another character," for a target who
    commands no armies).** `None` (every pre-Phase-674 caller,
    including `turn/battle_orchestrator.py`'s own Duel reuse, which
    deliberately keeps the one-directional behavior this phase doesn't
    touch -- see `turn/sep_decode.py target_uses_special_encounter_
    plan()`) reproduces every existing behavior above byte-for-byte.
    When given, the target gets the exact same kind of mid-fight `CAST`-
    timing agency `turn/search_execution.py`'s own monster-plan engine
    already gives a Search guardian (Phase 293) -- a tactic cursor
    peeked/advanced via `_peek_target_cast()`/`_advance_target_tactic()`
    below, consulted by the `MELEE` branch (now `_resolve_melee_round()`)
    and the `CAST` branch. Deliberately NOT given: `Maneuver.FLEE`
    agency for the *target's* own tactic list specifically (real and
    wired for the caster's own primary tactics since Phase 743, but
    this project has no mechanism anywhere for a target to react with
    its own Flee mid-fight -- a real, still-open, narrower gap than
    this paragraph originally claimed) and any "does the target want to
    Shoot" gate (`resolve_fire_arrow_duel()` is already a fully mutual
    exchange in one call, regardless of either side's own plan).
    """

    current_range = CombatRange.SPELL_RANGE
    melee_setup_done = False
    target_tactic_index = 0
    target_starting_hit_points = target.hit_points
    # Summons that dissolved each other (turn/encounter.py SUMMON_SPELLS): the caster's
    # tactics already used up as the answer to the target's own summon, and where the
    # caster stands in his own plan (what he would do next).
    consumed_caster_tactics: set[int] = set()
    caster_tactic_cursor = 0
    # Phase 732: this encounter's own Personal-Combat cast-slot trackers
    # (`turn/encounter.py try_consume_combat_cast_slot()`'s own docstring
    # has the full sourced rule) -- one pair per side, never persisted
    # beyond this one call. `turn/battle_orchestrator.py`'s own Duel
    # reuse of this function picks these up for free.
    caster_cast_slots_used: dict[Ability, int] = {}
    caster_cast_spells_attempted: set[Spell] = set()
    target_cast_slots_used: dict[Ability, int] = {}
    target_cast_spells_attempted: set[Spell] = set()
    # Phase 306: carried into every ``ChallengeCombatOutcome`` returned
    # below (not just a terminal STEAL branch) -- see that dataclass's own
    # Phase 306 addendum for why a non-terminal Steal outcome (success/
    # evaded/ransom/unresolved) still needs to reach the report layer even
    # when a later tactic decides the encounter's actual winner.
    steal_outcome: str | None = None
    steal_capture_range: CombatRange | None = None
    # Phase 702: non-zero only for a successful Treasury Raid -- see
    # `ChallengeCombatOutcome.gold_raided`'s own Phase 702 addendum.
    gold_raided: int = 0
    # Phase 777: the real item ids transferred by an ordinary (non-
    # Treasury-Raid) successful Steal -- see `ChallengeCombatOutcome.
    # stolen_item_ids`'s own Phase 777 addendum.
    stolen_item_ids: list[int] = []
    # Phase 417: accumulated across every real combat call site below,
    # regardless of whether that particular call ended the encounter --
    # mirrors `turn/search_execution.py`'s own `fire_arrow_shots`/
    # `melee_swings` nonlocal-accumulator pattern (Phase 175/415), just
    # as plain locals here since this function has no nested closures.
    fire_arrow_shots: list[FireArrowShot] = []
    melee_swings: list[MeleeSwing] = []
    # Phase 858: see `ChallengeCombatOutcome.fizzled_spells`'s own docstring.
    fizzled_spells: list[tuple[str, Spell]] = []
    cast_successes: list[tuple[int, Ability]] = []
    cast_events: list[CombatCastEvent] = []
    hand_of_death_channels: list[tuple[str, str, tuple[int, ...], int | None, str, tuple[int, ...]]] = []
    # Chronology for the report: where a side closed the distance, where a shot was refused, where a new round began
    # (``(kind, side, range, casts, shots, swings, channels)``, the counts being what had happened by then).
    round_markers: list[tuple] = []
    round_number = 0

    # Use Item orders at the head of a plan choose the weapon the fight begins with (``turn/weapon_switch.py``).
    caster_id = caster_leader.leader_id if caster_leader is not None else None
    target_id = target_leader.leader_id if target_leader is not None else None
    opening, tactics = split_opening_weapons(state, caster_id, tactics)
    if opening is not None:
        wield_weapon(caster, opening)
    if target_tactics is not None:
        opening, target_tactics = split_opening_weapons(state, target_id, target_tactics)
        if opening is not None:
            wield_weapon(target, opening)
    opening_weapons = (caster.equipped_weapon, target.equipped_weapon)
    if caster_leader is not None and target_leader is not None:  # two characters: each can beg the other for mercy
        caster.plea_chance = mercy_chance(target_leader.alignment, caster_leader.alignment)
        target.plea_chance = mercy_chance(caster_leader.alignment, target_leader.alignment)
    # A Use Item naming a wand is, from here on, the Cast of its spell (it spends a charge instead of a combat cast).
    tactics = [wand_cast_tactic(state, caster_id, t) for t in tactics]
    if target_tactics is not None:
        target_tactics = [wand_cast_tactic(state, target_id, t) for t in target_tactics]

    # The challenged character's own Flee (2026-12-24): each of his plan's tactics is one round, so a FL in the n-th
    # place is tried in the n-th round (Use Item and Say take no time). A monster's retreat is handled apart.
    flight_rounds: set[int] = set()
    if target_leader is not None and target_monster is None and not target_retreats_when_wounded and target_tactics:
        timed = [
            t for t in target_tactics
            if t.maneuver is not Maneuver.SAY and weapon_of_tactic(state, target_id, t) is None
        ]
        flight_rounds = {number for number, t in enumerate(timed, 1) if t.maneuver is Maneuver.FLEE}
    # A monster keeps its Charm for when it is dying (user ruling 2026-12-25); a character's plan is his own.
    charm_reserve = None
    if target_monster is not None and target_tactics:
        target_tactics, charm_reserve = hold_charm_in_reserve(tuple(target_tactics))
        target_tactics = list(target_tactics)
    target_round = 0
    target_busy = False  # this round of his went on a flight that failed: he does nothing else in it

    def _target_tries_to_flee() -> bool:
        """Starts the challenged character's round; True if he gets away in it. Fleeing goes before any other tactic."""

        nonlocal target_round, target_busy, target_tactic_index
        target_round += 1
        target_busy = False
        if target_round not in flight_rounds or target.hit_points <= 0:
            return False
        if rng.random() < (1.0 if flight_always else _target_flee_chance()):
            _mark("fled", "b")
            return True
        _mark("flee_failed", "b")
        target_busy = True
        if target_tactic_index < len(target_tactics) and target_tactics[target_tactic_index].maneuver is Maneuver.FLEE:
            target_tactic_index += 1
        return False

    def _target_flee_chance() -> float:
        return effective_flee_chance(
            _flee_base_chance(None),
            temper=target.temper,
            is_invisible=target.is_invisible,
            has_melee_evasion=AdvancedAbility.MELEE_EVASION in target_leader.advanced_abilities,
            has_air_elemental_familiar=_has_air_elemental_familiar(state, target_leader.leader_id),
            allied_with_opponent=_leaders_are_allied(state, target_leader, caster_leader),
            opponent_has_melee_evasion=_chaser_has_melee_evasion(caster_leader, None),
        )

    def _caster_flee_chance() -> float:
        return effective_flee_chance(
            _flee_base_chance(target_monster),
            temper=caster_leader.temper if caster_leader is not None else None,
            is_invisible=caster.is_invisible,
            has_melee_evasion=caster_leader is not None and AdvancedAbility.MELEE_EVASION in caster_leader.advanced_abilities,
            has_air_elemental_familiar=caster_leader is not None and _has_air_elemental_familiar(state, caster_leader.leader_id),
            allied_with_opponent=_leaders_are_allied(state, caster_leader, target_leader),
            opponent_has_melee_evasion=_chaser_has_melee_evasion(target_leader, target_monster),
        )

    def _switch_weapon(side: str, weapon: Treasure) -> None:
        """A later Use Item: the weapon changes where the plan says, at no cost in rounds."""

        holder, other = (caster, target) if side == "a" else (target, caster)
        if weapon is holder.equipped_weapon:
            return
        wield_weapon(holder, weapon, opponent=other, setup_done=melee_setup_done)
        _mark("wield", side, weapon)

    def _mark(kind: str, side: str | None = None, to_range: CombatRange | None = None) -> None:
        if kind in ("fled", "flee_failed", "steal"):
            runner, runner_leader = (caster, caster_leader) if side == "a" else (target, target_leader)
            if (
                runner.is_invisible
                and runner_leader is not None
                and AdvancedAbility.ENHANCED_INVISIBILITY in runner_leader.advanced_abilities
            ):
                _mark("improved_invisibility", side)  # _SANote 55: told in front of the theft or the flight
        round_markers.append(
            (kind, side, to_range, len(cast_events), len(fire_arrow_shots), len(melee_swings), len(hand_of_death_channels))
        )

    def _note_disrupted(pending: SearchTactic, *, by_target: bool) -> None:
        """The damage taken dissolved the spell that was about to be cast: the cast is lost ([5.1], "chi ha perso
        l'incantesimo perde anche il turno") and the report says so."""

        try:
            spell = Spell(pending.sub_object)
        except (ValueError, TypeError):
            return
        loser, other = (target, caster) if by_target else (caster, target)
        cast_events.append(CombatCastEvent(loser.name, other.name, spell, False, by_target=by_target, disrupted=True))

    def _spell_damage_disrupts(events_before: int, pending: SearchTactic, *, pending_by_target: bool) -> bool:
        """Both cast this round and the first spell hurt the other caster ([5.1]: a character attempting a spell who is
        damaged by another spell may lose it): rolls the dissolution against the damage the spell just did."""

        new_events = [
            event for event in cast_events[events_before:] if event.succeeded and event.by_target is not pending_by_target
        ]
        victim = target if pending_by_target else caster
        # A spell that stuns (Psychic Blast, Ice Suspension) dissolves the other's spell outright; any other damage
        # only may.
        stunned = any(
            (event.spell is Spell.PSYCHIC_BLAST and victim.stunned_by_psychic_blast) or event.spell is Spell.ICE_SUSPEND
            for event in new_events
        )
        damage = sum(event.damage_dealt for event in new_events)
        if not stunned and (damage <= 0 or not _resolve_cast_disruption(pending, damage, rng)):
            return False
        _note_disrupted(pending, by_target=pending_by_target)
        return True

    def _close(side: str, goal: CombatRange) -> None:
        """``side`` spends its round moving one tier toward ``goal`` (no roll of its own, see ``_close_to``)."""

        nonlocal current_range
        closer = _close_to(goal, current_range)
        if closer is not current_range:
            current_range = closer
            _mark("close", side, closer)

    def _target_closing_goal() -> CombatRange | None:
        """The range the *opponent* is heading for while the caster stays where he is (rulebook [5.0]-[5.3]: a
        character or a monster ordered to shoot or fight in melee from farther away spends its round closing in): its
        own plan decides (MELEE: all the way; SHOOT: to bow range); once its plan has run out the computer picks the
        apparently best tactic, here Melee, so it closes in too."""

        if target.hit_points <= 0:
            return None
        plan = target_tactics or ()
        if target_tactic_index >= len(plan):
            goal = CombatRange.MELEE_RANGE
        else:
            maneuver = plan[target_tactic_index].maneuver
            if maneuver is Maneuver.MELEE:
                goal = CombatRange.MELEE_RANGE
            elif maneuver is Maneuver.SHOOT and not target.blocked_from_archery and fire_arrow_shot_count(target):
                goal = CombatRange.BOW_RANGE
            else:
                return None
        return goal if current_range.value < goal.value else None

    def _target_acts_first(caster_ability: Ability | None, target_goal: CombatRange) -> bool:
        """Initiative of the round ([5.0]): the character with the greater skill in the ability of the tactic he uses
        goes first, equal skills in random order. Here the caster casts (his spell's talent) while the opponent closes
        in (his Melee or Archery). The tie is drawn from a stream of its own, so it never disturbs the dice."""

        caster_skill = 0
        if caster_leader is not None and caster_ability is not None:
            caster_skill = effective_skill_level(state, caster_leader, caster_ability)
        target_skill = target.melee_skill if target_goal is CombatRange.MELEE_RANGE else target.archery_skill
        if caster_skill != target_skill:
            target_first = target_skill > caster_skill
        else:
            # AK.OVR: equal abilities fall back to the Melee levels, then to a 0-15 draw with +4 for whoever went
            # first the round before; a perfect tie goes to the second side (the target).
            tie = random.Random(f"initiative:{state.game_number}:{state.turn_number}:{caster.name}:{target.name}:{round_number}")
            target_first = not initiative_tiebreak(
                tie,
                melee_a=caster.melee_skill,
                melee_b=target.melee_skill,
                a_first_last=caster.went_first_last_round,
                b_first_last=target.went_first_last_round,
            )
        target.went_first_last_round, caster.went_first_last_round = target_first, not target_first
        return target_first

    def _cast_talent(leader: LeaderState | None, tactic: SearchTactic) -> int:
        """The talent a spell is cast with: the level in the college it belongs to."""

        if leader is None or tactic.sub_object is None:
            return 0
        if tactic.wand_item_id is not None:
            return WAND_CAST_SKILL_LEVEL
        try:
            ability = combat_spell_ability(Spell(tactic.sub_object), caster_is_undead=leader.alignment is Alignment.UNDEAD)
        except ValueError:
            return 0
        return effective_skill_level(state, leader, ability) if ability is not None else 0

    def _target_casts_first(caster_tactic: SearchTactic, target_tactic: SearchTactic) -> bool:
        """Both sides cast this round: the one with the higher talent in his magic goes first, a tie is a coin toss
        (drawn from a stream of its own, like the one above)."""

        caster_talent = _cast_talent(caster_leader, caster_tactic)
        target_talent = _cast_talent(target_leader, target_tactic)
        if caster_talent != target_talent:
            return target_talent > caster_talent
        tie = random.Random(
            f"cast-initiative:{state.game_number}:{state.turn_number}:{caster.name}:{target.name}:{round_number}:{target_tactic_index}"
        )
        return tie.random() < 0.5

    def _outcome(
        *, winner: str | None = None, fled: bool = False, target_fled: bool = False
    ) -> ChallengeCombatOutcome:
        return ChallengeCombatOutcome(
            winner=winner,
            fled=fled,
            target_fled=target_fled,
            steal_outcome=steal_outcome,
            steal_capture_range=steal_capture_range,
            gold_raided=gold_raided,
            stolen_item_ids=list(stolen_item_ids),
            fire_arrow_shots=tuple(fire_arrow_shots),
            melee_swings=tuple(melee_swings),
            fizzled_spells=tuple(fizzled_spells),
            hand_of_death_channels=tuple(hand_of_death_channels),
            cast_successes=tuple(cast_successes),
            cast_events=tuple(cast_events),
            round_markers=tuple(round_markers),
            wielded_weapons=opening_weapons,
        )

    def _got_away(result: EncounterCombatResult, swings) -> bool:
        """The challenger got away, or one character let the other go after a plea: both live, nobody wins. (A
        monster that runs from the character is ``target_fled`` instead.)"""

        return result.fled_side == "a" or (result.fled_side is not None and any(s.plea == "mercy" for s in swings))

    def _round_outcome(round_result: str | None) -> ChallengeCombatOutcome:
        if round_result == "fled":
            return _outcome(fled=True)
        if round_result == "target_fled":
            return _outcome(winner="a", target_fled=True)
        return _outcome(winner=round_result)

    def _peek_target_cast() -> SearchTactic | None:
        """Phase 674 -- mirrors `turn/search_execution.py _peek_monster_
        action()` exactly, just walking the target's own real
        `target_tactics` instead of a monster's canned plan: the next
        `CAST` tactic from `target_tactic_index` onward, skipping any
        `SHOOT` entry (Fire Arrow is already resolved bidirectionally in
        one call whenever the *caster's* own plan orders it -- see the
        docstring above), or `None` once the target's own plan calls for
        `MELEE` or has run out.
        """

        nonlocal target_tactic_index
        if charm_reserve is not None and not target.blocked_from_cast and monster_is_dying(target, caster):
            return charm_reserve
        plan = target_tactics or ()
        while target_tactic_index < len(plan):
            current = plan[target_tactic_index]
            weapon = weapon_of_tactic(state, target_id, current)
            if weapon is not None:
                _switch_weapon("b", weapon)
                target_tactic_index += 1
                continue
            if current.maneuver is Maneuver.SHOOT:
                target_tactic_index += 1
                continue
            if current.maneuver is Maneuver.SAY:
                if current.say_text:
                    _mark("say", "b", current.say_text)
                target_tactic_index += 1
                continue
            if current.maneuver is Maneuver.MELEE:
                return None
            if current.maneuver is Maneuver.CAST:
                if current.wand_item_id is not None and not wand_is_charged(state, target_id, current):
                    target_tactic_index += 1  # the wand is spent: nothing happens
                    continue
                return current
            if current.maneuver is Maneuver.FLEE and flight_rounds:
                return None  # his flight waits for its round (``_target_tries_to_flee()``); nothing past it yet
            if current.maneuver is Maneuver.FLEE and target_retreats_when_wounded:
                # A wounded retreat (a wandering monster's own plan; a character target's Flee stays
                # unwired, see above): only once the target is down to half its starting hit points or
                # less; until then it keeps fighting.
                if target.hit_points * 2 <= target_starting_hit_points:
                    return current
                return None
            target_tactic_index += 1  # unwired for the target's own side too -- skip defensively
        return None

    def _advance_target_tactic(played: SearchTactic | None = None) -> None:
        """``played`` is what ``_peek_target_cast()`` answered (``None``: a Melee round)."""

        nonlocal target_tactic_index, charm_reserve
        if played is not None and played is charm_reserve:
            charm_reserve = None  # the Charm a monster kept aside, not a place of the plan
            return
        if target_tactics is not None and target_tactic_index < len(target_tactics):
            if target_retreats_when_wounded and target_tactics[target_tactic_index].maneuver is Maneuver.FLEE:
                return  # a pending wounded retreat stays pending
            target_tactic_index += 1

    def _target_has_more_casts_pending() -> bool:
        pending = (Maneuver.CAST, Maneuver.FLEE) if target_retreats_when_wounded else (Maneuver.CAST,)
        return charm_reserve is not None or any(number > target_round for number in flight_rounds) or any(
            t.maneuver in pending or weapon_of_tactic(state, target_id, t) is not None
            for t in (target_tactics or ())[target_tactic_index:]
        )

    def _is_summon_cast(tactic: SearchTactic) -> bool:
        if tactic.maneuver is not Maneuver.CAST or tactic.sub_object is None:
            return False
        try:
            return Spell(tactic.sub_object) in SUMMON_SPELLS
        except ValueError:
            return False

    def _target_counters_summon() -> Spell | None:
        """The caster is summoning: if the target's next queued tactic is a summon that
        also takes effect, both dissolve -- returns the target's spell then."""

        pending = _peek_target_cast()
        if pending is None or not _is_summon_cast(pending):
            return None
        is_first = target_tactic_index == 0
        _advance_target_tactic(pending)
        probe = _resolve_personal_combat_cast(
            target,
            target_leader,
            caster,
            caster_leader,
            pending,
            state,
            rng,
            is_first_tactic=is_first,
            cast_slots_used=target_cast_slots_used,
            cast_spells_attempted=target_cast_spells_attempted,
            opponent_cast_slots_used=caster_cast_slots_used,
            opponent_cast_spells_attempted=caster_cast_spells_attempted,
            fizzled_spells=fizzled_spells,
            is_defensive=True,
            summon_probe=True,
        )
        return Spell(pending.sub_object) if probe == SUMMON_READY else None

    def _caster_counters_summon() -> Spell | None:
        """The target is summoning: if the caster's next tactic is a summon that also
        takes effect, both dissolve -- returns the caster's spell then."""

        cursor = caster_tactic_cursor
        if cursor >= len(tactics) or cursor in consumed_caster_tactics or not _is_summon_cast(tactics[cursor]):
            return None
        consumed_caster_tactics.add(cursor)
        probe = _resolve_personal_combat_cast(
            caster,
            caster_leader,
            target,
            target_leader,
            tactics[cursor],
            state,
            rng,
            is_first_tactic=(cursor == 0),
            cast_slots_used=caster_cast_slots_used,
            cast_spells_attempted=caster_cast_spells_attempted,
            opponent_cast_slots_used=target_cast_slots_used,
            opponent_cast_spells_attempted=target_cast_spells_attempted,
            fizzled_spells=fizzled_spells,
            summon_probe=True,
            target_monster=target_monster,
        )
        return Spell(tactics[cursor].sub_object) if probe == SUMMON_READY else None

    # -- the turns of a character squeezed by a Hand of Death: its own plan goes on, spells and bow left out ----

    caster_next = 0  # the first of the challenger's tactics not yet played
    squeeze_escape: dict[str, object] = {}  # how the encounter ends when the one squeezed runs

    def _tell_squeeze_so_far(caster_name: str, victim_name: str, hits: list[int], misses: list[int]) -> None:
        """Before the victim does something that is told: the squeezes already made go first."""
        if hits or misses:
            hand_of_death_channels.append((caster_name, victim_name, tuple(hits), None, "ongoing", tuple(misses)))
            hits.clear()
            misses.clear()
        _mark("channel")

    def _squeezed_wand(tactic: SearchTactic, *, by_target: bool) -> str:
        nonlocal melee_setup_done
        setup_box = [melee_setup_done]
        saved = (COMBAT_CAST_DETAIL.get(), COMBAT_CAST_ILLUSION_LOG.get(), COMBAT_CAST_ITEMS.get())
        user, user_leader, other, other_leader = (
            (target, target_leader, caster, caster_leader) if by_target else (caster, caster_leader, target, target_leader)
        )
        outcome = _resolve_personal_combat_cast(
            user, user_leader, other, other_leader, tactic, state, rng,
            is_first_tactic=False,
            cast_slots_used=target_cast_slots_used if by_target else caster_cast_slots_used,
            cast_spells_attempted=target_cast_spells_attempted if by_target else caster_cast_spells_attempted,
            opponent_cast_slots_used=caster_cast_slots_used if by_target else target_cast_slots_used,
            opponent_cast_spells_attempted=caster_cast_spells_attempted if by_target else target_cast_spells_attempted,
            fizzled_spells=fizzled_spells, cast_successes=cast_successes, cast_events=cast_events,
            hand_of_death_channels=hand_of_death_channels, is_defensive=by_target, melee_setup_done=setup_box,
            melee_swings=melee_swings, combat_range=current_range,
            target_monster=None if by_target else target_monster,
        )
        melee_setup_done = setup_box[0]
        COMBAT_CAST_DETAIL.set(saved[0])
        COMBAT_CAST_ILLUSION_LOG.set(saved[1])
        COMBAT_CAST_ITEMS.set(saved[2])
        if outcome == "fled":
            squeeze_escape.update(fled=True)
            return "fled"
        return "busy"

    def _squeezed_blocked_cast(tactic: SearchTactic, *, by_target: bool) -> None:
        try:
            spell = Spell(tactic.sub_object)
        except (ValueError, TypeError):
            return
        user, other = (target, caster) if by_target else (caster, target)
        cast_events.append(CombatCastEvent(user.name, other.name, spell, False, by_target=by_target, blocked=True))

    def _squeezed_target_turn(hits: list[int], misses: list[int]) -> str:
        nonlocal target_tactic_index, target_round, target_step
        plan = target_tactics or ()

        def tell() -> None:
            _tell_squeeze_so_far(caster.name, target.name, hits, misses)

        while target_tactic_index < len(plan):
            current = plan[target_tactic_index]
            weapon = weapon_of_tactic(state, target_id, current)
            if weapon is not None:
                if weapon is not target.equipped_weapon:
                    tell()
                    _switch_weapon("b", weapon)
                target_tactic_index += 1
                continue
            if current.maneuver is Maneuver.SAY:
                if current.say_text:
                    tell()
                    _mark("say", "b", current.say_text)
                target_tactic_index += 1
                continue
            if current.maneuver is Maneuver.FLEE and target_retreats_when_wounded:
                if target.hit_points * 2 > target_starting_hit_points:
                    return "melee"  # a retreat still waiting for its wounds
                tell()
                squeeze_escape.update(winner="a", target_fled=True)
                return "fled"
            number = sum(
                t.maneuver is not Maneuver.SAY and weapon_of_tactic(state, target_id, t) is None
                for t in plan[: target_tactic_index + 1]
            )
            target_tactic_index += 1
            target_round = max(target_round, number)  # a later flight of his keeps its turn
            if current.maneuver is Maneuver.MELEE:
                return "melee"
            if current.maneuver is Maneuver.CAST:
                if current.wand_item_id is None:
                    tell()
                    _squeezed_blocked_cast(current, by_target=True)
                elif wand_is_charged(state, target_id, current):
                    tell()
                    return _squeezed_wand(current, by_target=True)
                continue
            if current.maneuver is Maneuver.SHOOT:
                tell()
                _mark("blocked_shot", "b")
                target_step = None
                continue
            if current.maneuver is Maneuver.FLEE and number in flight_rounds:
                flight_rounds.discard(number)
                tell()
                if rng.random() < (1.0 if flight_always else _target_flee_chance()):
                    _mark("fled", "b")
                    squeeze_escape.update(fled=True)
                    return "fled"
                _mark("flee_failed", "b")
                return "busy"
        return "melee"

    def _squeezed_caster_turn(hits: list[int], misses: list[int]) -> str:
        def tell() -> None:
            _tell_squeeze_so_far(target.name, caster.name, hits, misses)

        for index in range(caster_next, len(tactics)):
            if index in consumed_caster_tactics:
                continue
            current = tactics[index]
            weapon = weapon_of_tactic(state, caster_id, current)
            if weapon is not None:
                if weapon is not caster.equipped_weapon:
                    tell()
                    _switch_weapon("a", weapon)
                consumed_caster_tactics.add(index)
                continue
            if current.maneuver not in (Maneuver.MELEE, Maneuver.SAY, Maneuver.CAST, Maneuver.SHOOT, Maneuver.FLEE):
                return "melee"  # a theft or a gift waits until the spell is broken
            consumed_caster_tactics.add(index)
            if current.maneuver is Maneuver.MELEE:
                return "melee"
            if current.maneuver is Maneuver.SAY:
                if current.say_text:
                    tell()
                    _mark("say", "a", current.say_text)
                continue
            if current.maneuver is Maneuver.CAST:
                if current.wand_item_id is None:
                    tell()
                    _squeezed_blocked_cast(current, by_target=False)
                elif wand_is_charged(state, caster_id, current):
                    tell()
                    return _squeezed_wand(current, by_target=False)
                continue
            if current.maneuver is Maneuver.SHOOT:
                tell()
                _mark("blocked_shot", "a")
                continue
            tell()
            if rng.random() < (1.0 if flight_always else _caster_flee_chance()):
                _mark("fled", "a")
                squeeze_escape.update(fled=True)
                return "fled"
            _mark("flee_failed", "a")
            return "busy"
        return "melee"

    def _resolve_target_cast(tactic: SearchTactic, *, is_first: bool) -> str | None:
        """Resolves the target's own queued `CAST`, roles swapped (the
        target plays `_resolve_personal_combat_cast()`'s own `caster`
        role here) -- flips the returned `"a"/"b"` back to this
        function's own outer `"a"=caster,"b"=target` convention.
        """

        nonlocal melee_setup_done
        # Phase 1042 bug fix -- a one-element box, not the plain bool
        # itself: only a Kill Enemy/Gate Demon sub-duel this call might
        # resolve ever actually applies the one-time Temper/Ability
        # setup, and only that sub-duel's own code should report "now
        # done" back out -- most spells never touch melee at all, and
        # blindly setting this function's own `melee_setup_done = True`
        # after *every* call here (the previous, buggy shape) would
        # silently skip the real bonus for a genuine melee round still
        # to come later in the same plan. See `_resolve_personal_combat_
        # cast()`'s own Phase 1042 docstring addendum for the full reasoning.
        setup_box = [melee_setup_done]
        channels_before = len(hand_of_death_channels)
        outcome = _resolve_personal_combat_cast(
            target,
            target_leader,
            caster,
            caster_leader,
            tactic,
            state,
            rng,
            victim_turn=_squeezed_caster_turn,
            is_first_tactic=is_first,
            cast_slots_used=target_cast_slots_used,
            cast_spells_attempted=target_cast_spells_attempted,
            opponent_cast_slots_used=caster_cast_slots_used,
            opponent_cast_spells_attempted=caster_cast_spells_attempted,
            fizzled_spells=fizzled_spells,
            cast_successes=cast_successes,
            cast_events=cast_events,
            hand_of_death_channels=hand_of_death_channels,
            is_defensive=True,
            melee_setup_done=setup_box,
            melee_swings=melee_swings,
            opponent_summon_counter=_caster_counters_summon,
            combat_range=current_range,
        )
        melee_setup_done = setup_box[0]
        if len(hand_of_death_channels) > channels_before:
            _mark("channel")
        if outcome in ("fled", "victim_fled"):
            return "fled"
        if outcome == "a":
            return "b"
        if outcome == "b":
            return "a"
        bonus_winner = _consume_bonus_attacks(target, caster, rng, melee_swings=melee_swings, side="b", mark=_mark)
        return "b" if bonus_winner == "a" else None

    def _resolve_melee_round(*, is_last_tactic: bool) -> tuple[bool, str | None]:
        """One round of Melee at `MELEE_RANGE`, consulting the target's
        own peeked Cast -- mirrors `turn/search_execution.py _resolve_
        melee_range_round()`'s own Melee-vs-Melee/Melee-vs-Cast
        branches. Returns `(encounter_over, outcome)`: `outcome` is
        `"a"`/`"b"`/`"fled"`/`None`; `encounter_over` is `True` whenever
        nothing more should be walked -- including an atomic duel's own
        genuine draw (`outcome=None` there still means "no winner," not
        "round undecided, keep walking," unlike the round-stepped
        branch's own `None`, so this can't be collapsed into a single
        sentinel the way a first draft of this function tried).
        """

        nonlocal melee_setup_done
        if target_busy:  # he spent the round trying to get away: the caster's blow goes unanswered
            if not melee_setup_done:
                apply_temper_melee_setup(caster, target, rng)
                melee_setup_done = True
            swing = resolve_reactive_melee_swing(caster, target, rng)
            melee_swings.extend(take_temper_switches(caster, target))
            melee_swings.append(
                MeleeSwing(
                    attacker="a", hit=swing.hit, damage=swing.damage, weapon_proc=swing.weapon_proc,
                    weapon_proc_hit_points=swing.weapon_proc_hit_points,
                )
            )
            return (True, "a") if target.hit_points <= 0 else (False, None)
        target_cast = _peek_target_cast()
        if target_cast is not None and target_cast.maneuver is Maneuver.FLEE:
            return True, "target_fled"
        if target_cast is None:
            if is_last_tactic and not _target_has_more_casts_pending():
                result = resolve_melee_duel(caster, target, rng, skip_temper_setup=melee_setup_done, may_plead=True)
                melee_swings.extend(result.melee_swings)
                if _got_away(result, result.melee_swings):
                    return True, "fled"
                if result.fled_side == "b":
                    return True, "target_fled"  # its own Temper made the monster run
                return True, result.winner
            if not melee_setup_done:
                apply_temper_melee_setup(caster, target, rng)
                melee_setup_done = True
            round_outcome = resolve_one_melee_round(caster, target, rng, may_plead=True)
            melee_swings.extend(round_outcome.swings)
            # Phase 674: this Melee "entry" in the target's own plan (if
            # its current one really is Melee, not just an exhausted/
            # None plan) has now been "used" for this round -- advance
            # past it so a later Cast further down its own plan is
            # eventually reached, mirroring search_execution.py's own
            # identical `_advance_monster_tactic()` call here exactly
            # (otherwise the peek would land on this same entry forever).
            _advance_target_tactic()
            if round_outcome.result is not None:
                if _got_away(round_outcome.result, round_outcome.swings):
                    return True, "fled"
                if round_outcome.result.fled_side == "b":
                    return True, "target_fled"
                return True, round_outcome.result.winner
            return False, None
        # Phase 674: mirrors search_execution.py's own "Melee vs Cast"
        # branch -- [5.1]'s own melee-precedence rule still applies, so
        # the caster's own swing lands on the casting target first.
        # (Reviewed at Phase 1042: unlike the sibling Melee-vs-Melee
        # branch just above, this branch never calls apply_temper_
        # melee_setup() itself -- but that's provably not a gap in
        # practice, not a silent bug. The one-time setup is always
        # already applied by the time this branch can ever run: the
        # pre-loop above (_resolve_target_casts()) fully drains every
        # *leading* Cast in the target's own plan before the main
        # tactics walk -- and this function's own -- even starts, so
        # _peek_target_cast() cannot return a real Cast on this
        # function's first-ever call; and the sibling "no cast" branch
        # just above, which runs on every such first call instead,
        # always applies setup -- via this exact `apply_temper_melee_
        # setup()` call or via `resolve_melee_duel()`'s own internal
        # `skip_temper_setup` handling -- before it ever advances the
        # target's own plan index onto a later Cast entry this branch
        # could then see.)
        # Phase 1042 bug fix -- mirrors the main loop's own symmetric
        # fix: a target already blocked_from_cast has a guaranteed
        # no-op CAST coming (`_resolve_target_cast()` below resolves to
        # the same blocked_from_cast check, role-swapped), so the
        # caster's own reactive swing against them -- which could kill
        # them outright -- is skipped instead of landing before that
        # guaranteed no-op is discovered.
        if not cannot_cast(target, target_cast):
            swing_result = resolve_reactive_melee_swing(caster, target, rng)
            melee_swings.extend(take_temper_switches(caster, target))
            melee_swings.append(
                MeleeSwing(
                    attacker="a",
                    hit=swing_result.hit,
                    damage=swing_result.damage,
                    weapon_proc=swing_result.weapon_proc,
                    weapon_proc_hit_points=swing_result.weapon_proc_hit_points,
                )
            )
            if target.hit_points <= 0:
                return True, "a"
            disrupted = _resolve_cast_disruption(target_cast, swing_result.damage, rng)
            if disrupted:
                _note_disrupted(target_cast, by_target=True)
        else:
            disrupted = False
        is_first_target_tactic = target_tactic_index == 0
        _advance_target_tactic(target_cast)
        if disrupted:
            return False, None
        target_outcome = _resolve_target_cast(target_cast, is_first=is_first_target_tactic)
        if target_outcome is None:
            return False, None
        return True, target_outcome

    def _resolve_target_casts() -> str | None:
        """Mirrors `turn/search_execution.py _resolve_monster_casts()`:
        burns through the target's own *leading* `CAST` tactics before
        any real combat phase begins (whatever the caster's own first
        tactic is), stopping without consuming at the target's own
        first `MELEE` or once its plan runs out. A no-op, no rng
        consumed, when `target_tactics` is `None`.
        """

        while True:
            tactic = _peek_target_cast()
            if tactic is None:
                return None
            if tactic.maneuver is Maneuver.FLEE:  # a wounded retreat: it only runs once the fight is on
                return "target_fled" if current_range is CombatRange.MELEE_RANGE else None
            is_first = target_tactic_index == 0
            _advance_target_tactic(tactic)
            outcome = _resolve_target_cast(tactic, is_first=is_first)
            if outcome is not None:
                return outcome

    # The opponent's leading spells come off before anything else, unless the caster casts too: then they are cast
    # round by round, side by side with his, the one with the higher talent going first (see the CAST branch below).
    # Each side shoots only if its own plan orders Fire Arrow (AK.OVR, Shoot handler): a lone archer looses all his
    # arrows in his round; two on Shoot in the same round take turns (``resolve_fire_arrow_duel``).
    def _fire_step(plan, leader_id) -> int | None:
        """The round (0 the first) in which a plan orders Fire Arrow, ``None`` if it never does before its Melee."""
        step = 0
        for planned in plan:
            if planned.maneuver is Maneuver.SHOOT:
                return step
            if planned.maneuver is Maneuver.MELEE:
                return None
            if planned.maneuver is not Maneuver.SAY and weapon_of_tactic(state, leader_id, planned) is None:
                step += 1
        return None

    target_step = _fire_step(target_tactics or (), target_id)  # ``None`` once he has had his shot
    if target_step is None and target_opens_with_missiles:
        target_step = 0  # a wandering monster with a missile attack in its plan
    if target_step is not None and not fire_arrow_shot_count(target):
        if target_leader is not None:
            _mark("no_bow", "b")  # ILLEG.X2: he ordered it without any skill in Archery
        target_step = None
    caster_step = _fire_step(tactics, caster_id)
    target_fires_first = target_step is not None and (caster_step is None or target_step < caster_step)
    casts_side_by_side = any(t.maneuver is Maneuver.CAST for t in tactics) and not target_fires_first

    def _drain_target_casts() -> ChallengeCombatOutcome | None:
        drained = _resolve_target_casts()
        return _round_outcome(drained) if drained is not None else None

    if not casts_side_by_side:
        drained_outcome = _drain_target_casts()
        if drained_outcome is not None:
            return drained_outcome

    caster_has_shot = False  # one Fire Arrow order per plan: the arrows are gone after it

    def _target_arrows_spent() -> None:
        orders = sum(t.maneuver is Maneuver.SHOOT for t in target_tactics or ())
        if target_leader is not None and orders > 1:
            _mark("no_arrows", "b")  # a second order finds no arrows left

    def _target_volley() -> ChallengeCombatOutcome | None:
        """The opponent's own Fire Arrow order, when the caster is not shooting in the same round."""
        nonlocal target_step
        target_step = None
        if target.hit_points <= 0:
            return None
        if target.blocked_from_archery:
            if target_leader is not None:
                _mark("blocked_shot", "b")
            return None
        abilities = target_leader.advanced_abilities if target_leader is not None else ()
        reach: dict[str, str] = {}
        if current_range is CombatRange.MELEE_RANGE:
            if AdvancedAbility.SHORT_RANGE_ARCHERY not in abilities:
                if target_leader is not None:
                    _mark("skip_shot", "b")  # [5.2]: in the melee zone the order is ignored
                return None
            reach["short_range_archer"] = "b"
        elif current_range is CombatRange.SPELL_RANGE and AdvancedAbility.LONG_RANGE_ARCHERY in abilities:
            reach["long_range_archer"] = "b"
        else:
            _close("b", CombatRange.BOW_RANGE)  # [5.2]: the one told to shoot moves to bow range
        result = resolve_fire_arrow_duel(caster, target, rng, shooters="b", **reach)
        fire_arrow_shots.extend(result.shots)
        if result.winner is not None:
            return _outcome(winner=result.winner)
        _target_arrows_spent()
        return None

    def _caster_shot() -> ChallengeCombatOutcome | None:
        """The caster's own Fire Arrow order; the opponent shoots with him only if his plan says so this round."""
        nonlocal caster_has_shot, target_step
        if caster_has_shot:
            _mark("no_arrows", "a")  # a second FI order finds no arrows left
            return None
        caster_has_shot = True
        if not fire_arrow_shot_count(caster):
            _mark("no_bow", "a")  # ILLEG.X2: no skill in Archery, so no closing in and no shot
            return None
        together = False
        if current_range is CombatRange.MELEE_RANGE:
            # Phase 701: AdvancedAbility.SHORT_RANGE_ARCHERY -- "may now use the Fire tactic at Melee Range, with the
            # normal chance to hit." The target stands right next to the archer, so it gets a free reactive Melee
            # swing against him first (the user's confirmed design choice). Phase 887: not for a caster whom
            # Spiritwrack/Hand of Death keep from his bow.
            if (
                caster.blocked_from_archery
                or caster_leader is None
                or AdvancedAbility.SHORT_RANGE_ARCHERY not in caster_leader.advanced_abilities
            ):
                # [5.2]: "in zona di mischia ignorerà il comando e userà invece la successiva tattica".
                _mark("skip_shot", "a")
                return None
            if not target_busy:
                swing_result = resolve_reactive_melee_swing(target, caster, rng)
                melee_swings.extend(take_temper_switches(caster, target))
                melee_swings.append(
                    MeleeSwing(
                        attacker="b",
                        hit=swing_result.hit,
                        damage=swing_result.damage,
                        weapon_proc=swing_result.weapon_proc,
                        weapon_proc_hit_points=swing_result.weapon_proc_hit_points,
                    )
                )
                if caster.hit_points <= 0:
                    return _outcome(winner="b")
            result = resolve_fire_arrow_duel(caster, target, rng, shooters="a", short_range_archer="a")
        elif caster.blocked_from_archery:
            _mark("blocked_shot", "a")  # the report tells that he reached for the bow in vain
            return None
        elif (
            current_range is CombatRange.SPELL_RANGE
            and caster_leader is not None
            and AdvancedAbility.LONG_RANGE_ARCHERY in caster_leader.advanced_abilities
        ):
            # Phase 700: "may now use the Fire tactic at Spell Range, with half the normal chance to hit".
            result = resolve_fire_arrow_duel(caster, target, rng, shooters="a", long_range_archer="a")
        else:
            # RULES.AK [5.2]: ordered to shoot from Spell Range he first moves to bow range, losing that moment.
            needs_closing = current_range is not CombatRange.BOW_RANGE
            _close("a", CombatRange.BOW_RANGE)
            together = target_step is not None and not target_busy and not target.blocked_from_archery
            if together:
                target_step = None
                result = resolve_fire_arrow_duel(caster, target, rng, closing_side="a" if needs_closing else None)
            else:
                result = resolve_fire_arrow_duel(caster, target, rng, shooters="a")
        fire_arrow_shots.extend(result.shots)
        if result.winner is not None:
            return _outcome(winner=result.winner)
        for side in result.dry_archers:
            _mark("dry", side)  # SAY.PAS 32101: all his tries, and never an arrow
        if together:
            _target_arrows_spent()
        return None

    if target_fires_first:
        ended = _target_volley()
        if ended is not None:
            return ended

    for index, tactic in enumerate(tactics):
        caster_next = index
        if index in consumed_caster_tactics:
            continue  # dissolved together with the target's own summon, or played while squeezed
        weapon = weapon_of_tactic(state, caster_id, tactic)
        if weapon is not None:
            _switch_weapon("a", weapon)
            continue
        if tactic.wand_item_id is not None and not wand_is_charged(state, caster_id, tactic):
            continue  # the wand is spent: nothing happens, no round passes
        if tactic.maneuver is Maneuver.SAY:
            if tactic.say_text:  # SAY.PAS `Say_Stuff`: the words are told; speaking takes no combat time ([5.0])
                _mark("say", "a", tactic.say_text)
            continue
        caster_tactic_cursor = index + 1
        round_number += 1
        _mark("round")
        if _target_tries_to_flee():
            return _outcome(fled=True)
        if casts_side_by_side and tactic.maneuver is not Maneuver.CAST and not target_busy:
            drained_outcome = _drain_target_casts()  # not a casting round of his: the opponent's spells come first
            if drained_outcome is not None:
                return drained_outcome
            if index in consumed_caster_tactics:
                continue  # played while squeezed

        if tactic.maneuver is Maneuver.FLEE:
            # Phase 743: rulebook [5.6], "from ... other characters
            # [50%]" -- MonsterSpeed.MEDIUM needs no per-unit lookup
            # here, see this function's own module-docstring addendum.
            flee_chance = _caster_flee_chance()
            if rng.random() < (1.0 if flight_always else flee_chance):
                _mark("fled", "a")  # the report tells it where it happened in the plan
                return _outcome(fled=True)
            _mark("flee_failed", "a")
            continue
        if tactic.maneuver is Maneuver.SHOOT:
            ended = _caster_shot()
            if ended is None and target_step is not None and not target_busy:
                ended = _target_volley()  # his own order comes later in his plan: he shoots on his own
            if ended is not None:
                return ended
            continue
        if tactic.maneuver is Maneuver.MELEE:
            # RULES.AK [5.3]: "Se un personaggio riceve l'ordine di
            # sferrare un attacco di mischia a portata d'incantesimo o
            # di arco, cercherà di ridurre la distanza, avvicinandosi,
            # consumando così il suo round. Combatterà corpo a corpo
            # dopo aver raggiunto la zona di mischia." -- each closing
            # round is the caster's alone (no swing of his own that
            # round). May take more than one round when starting from
            # Spell Range (Spell -> Bow -> Melee), hence the loop --
            # this is the *same* "ME" tactic's own closing-then-fighting
            # sequence, not a separate plan entry consumed per round.
            #
            # Confirmed with the user: the target still acts normally
            # meanwhile. No separate check is needed to make that real
            # here, though: _resolve_target_casts()'s own pre-loop
            # (above, run once before this function's main tactics loop
            # even starts) already drains every *leading* Cast the
            # target's own plan could expose via _peek_target_cast() --
            # and a plan that instead leads with its own MELEE makes
            # that same peek return `None` until an ordinary *completed*
            # melee round specifically advances past it
            # (_advance_target_tactic(), inside _resolve_melee_round()'s
            # own "no cast" branch below) -- which can only happen once
            # real melee combat has actually started, i.e. after closing
            # is done. So during these closing rounds specifically, the
            # target genuinely has nothing reachable to act on either --
            # this is what "normal" already means for them here, not a
            # gap to special-case.
            while current_range is not CombatRange.MELEE_RANGE:
                _close("a", CombatRange.MELEE_RANGE)
            caster_next = index + 1  # this Melee of his is the one being played
            encounter_over, round_result = _resolve_melee_round(is_last_tactic=(index == len(tactics) - 1))
            if encounter_over:
                return _round_outcome(round_result)
            continue
        if tactic.maneuver is Maneuver.CAST:
            # While the caster stays put and casts, the opponent spends his round closing in on him (spell range ->
            # bow range -> melee zone); who moves first this round is a matter of initiative (talent of the spell
            # against Melee/Archery of the opponent), which also decides whether the cast already happens in melee.
            closing_goal = None if target_busy else _target_closing_goal()
            moves_first = False
            if closing_goal is not None:
                cast_ability = None
                if tactic.sub_object is not None:
                    try:
                        cast_ability = combat_spell_ability(
                            Spell(tactic.sub_object),
                            caster_is_undead=caster_leader is not None and caster_leader.alignment is Alignment.UNDEAD,
                        )
                    except ValueError:
                        cast_ability = None
                moves_first = _target_acts_first(cast_ability, closing_goal)
                if moves_first:
                    _close("b", closing_goal)
            target_cast_at_melee = _peek_target_cast() if closing_goal is None and not target_busy else None
            if target_cast_at_melee is not None and target_cast_at_melee.maneuver is Maneuver.FLEE:
                if current_range is not CombatRange.MELEE_RANGE:
                    target_cast_at_melee = None  # it only runs once the fight is on
                else:
                    return _outcome(winner="a", target_fled=True)
            target_cast_first = False
            if target_cast_at_melee is not None and _target_casts_first(tactic, target_cast_at_melee):
                # Both cast and his spell is the quicker: it comes off before the caster's own.
                is_first_target_tactic = target_tactic_index == 0
                _advance_target_tactic(target_cast_at_melee)
                events_before = len(cast_events)
                target_outcome = _resolve_target_cast(target_cast_at_melee, is_first=is_first_target_tactic)
                if target_outcome == "fled":
                    return _outcome(fled=True)
                if target_outcome in ("a", "b"):
                    return _outcome(winner=target_outcome)
                target_cast_first = True
                target_cast_at_melee = None
                if index in consumed_caster_tactics:  # squeezed: this spell of his is already lost
                    if closing_goal is not None and not moves_first:
                        _close("b", closing_goal)
                    continue
                if _spell_damage_disrupts(events_before, tactic, pending_by_target=False):
                    # His spell hurt the caster and dissolved the one he was about to cast.
                    if closing_goal is not None and not moves_first:
                        _close("b", closing_goal)
                    continue
            # Phase 1042 bug fix -- mirrors the SHOOT-at-Melee-Range
            # branch's own explicit `not caster.blocked_from_archery`
            # guard just above: a caster already blocked_from_cast is
            # guaranteed a no-op CAST (see _resolve_personal_combat_
            # cast()'s own first line), but this branch used to give
            # the target a full reactive melee swing anyway -- which
            # could even kill the blocked caster outright -- before
            # that guaranteed no-op was ever discovered.
            if (
                current_range is CombatRange.MELEE_RANGE
                and target_cast_at_melee is None
                and not target_cast_first
                and not target_busy
                and not cannot_cast(caster, tactic)
            ):
                # Phase 417: the target's own reactive swing (attacker="b",
                # since the caster="a" is the one attempting to cast here)
                # is now logged into melee_swings too, reading .hit/.damage
                # off resolve_reactive_melee_swing()'s own Phase 416
                # ReactiveMeleeSwingResult -- disruption itself is
                # unchanged, still keyed off .damage > 0, not .hit.
                # Phase 674: only the target's own *reactive* swing here
                # -- if it has a Cast of its own queued instead, it casts
                # too (Cast-vs-Cast, below) rather than reactively swinging.
                swing_result = resolve_reactive_melee_swing(target, caster, rng)
                melee_swings.extend(take_temper_switches(caster, target))
                damage = swing_result.damage
                melee_swings.append(
                    MeleeSwing(
                        attacker="b",
                        hit=swing_result.hit,
                        damage=swing_result.damage,
                        weapon_proc=swing_result.weapon_proc,
                        weapon_proc_hit_points=swing_result.weapon_proc_hit_points,
                    )
                )
                if caster.hit_points <= 0:
                    return _outcome(winner="b")
                disrupted = _resolve_cast_disruption(tactic, damage, rng)
                if disrupted:
                    _note_disrupted(tactic, by_target=False)
                    if closing_goal is not None and not moves_first:
                        _close("b", closing_goal)
                    continue
            setup_box = [melee_setup_done]
            caster_events_before = len(cast_events)
            channels_before = len(hand_of_death_channels)
            target_index_before = target_tactic_index
            caster_next = index + 1
            outcome = _resolve_personal_combat_cast(
                caster,
                caster_leader,
                target,
                target_leader,
                tactic,
                state,
                rng,
                is_first_tactic=(index == 0),
                cast_slots_used=caster_cast_slots_used,
                cast_spells_attempted=caster_cast_spells_attempted,
                opponent_cast_slots_used=target_cast_slots_used,
                opponent_cast_spells_attempted=target_cast_spells_attempted,
                fizzled_spells=fizzled_spells,
                cast_successes=cast_successes,
                cast_events=cast_events,
                hand_of_death_channels=hand_of_death_channels,
                melee_setup_done=setup_box,
                melee_swings=melee_swings,
                opponent_summon_counter=None if target_busy else _target_counters_summon,
                combat_range=current_range,
                target_monster=target_monster,
                victim_turn=_squeezed_target_turn,
            )
            # Phase 1042 bug fix -- see _resolve_personal_combat_cast()'s
            # own Phase 1042 docstring addendum and _resolve_target_cast()'s
            # own identical fix above: only read back `setup_box[0]`, never
            # blindly set `melee_setup_done = True` here -- most spells
            # never touch melee at all, and doing so unconditionally would
            # silently skip the real Temper/Ability bonus for a genuine
            # melee round still to come later in the same plan.
            melee_setup_done = setup_box[0]
            if len(hand_of_death_channels) > channels_before:
                _mark("channel")
            if len(hand_of_death_channels) > channels_before and target_tactic_index != target_index_before:
                target_cast_at_melee = None  # squeezed out of him: that turn of his has been played
            if outcome == "victim_fled":
                return _outcome(**squeeze_escape)
            if outcome == "fled":
                return _outcome(fled=True)
            if outcome in ("a", "b"):
                return _outcome(winner=outcome)
            bonus_winner = _consume_bonus_attacks(caster, target, rng, melee_swings=melee_swings, side="a", mark=_mark)
            if bonus_winner is not None:
                return _outcome(winner=bonus_winner)
            if target_cast_at_melee is not None:
                # Phase 674: Cast-vs-Cast -- both sides attempt their own spell this round, no swings. If the
                # caster's spell, the quicker, hurt the target before its own, the damage may dissolve it ([5.1]).
                is_first_target_tactic = target_tactic_index == 0
                _advance_target_tactic(target_cast_at_melee)
                if _spell_damage_disrupts(caster_events_before, target_cast_at_melee, pending_by_target=True):
                    target_outcome = None
                else:
                    target_outcome = _resolve_target_cast(target_cast_at_melee, is_first=is_first_target_tactic)
                if target_outcome == "fled":
                    return _outcome(fled=True)
                if target_outcome in ("a", "b"):
                    return _outcome(winner=target_outcome)
            if closing_goal is not None and not moves_first:
                _close("b", closing_goal)
            continue
        if tactic.maneuver is Maneuver.STEAL:
            # Phase 1042 bug fix -- a plan can carry more than one STEAL
            # tactic (the same "no single-tactic-per-maneuver limit"
            # convention this function's own Phase 2026-11-01 GIVE
            # addendum already documents). Plainly reassigning
            # `gold_raided`/`stolen_item_ids` here silently discarded an
            # earlier *successful* theft's own loot the moment a later
            # Steal tactic in the same plan resolved to anything else
            # (evaded/ransom/unresolved) -- the real `state.transfer_item()`
            # / treasury debit from that earlier success had already
            # happened, but the report layer would never hear about it.
            # Accumulated below, mirroring `melee_swings`/`fire_arrow_
            # shots`'s own extend/append pattern just above; `steal_
            # outcome`/`steal_capture_range` stay single-valued (the most
            # recent attempt's own result) -- `ChallengeCombatOutcome.
            # steal_outcome` has no shape for "narrate every attempt",
            # and the loot fields above already guarantee nothing actually
            # stolen is ever lost from the report.
            this_steal_outcome, this_gold_raided, this_stolen_item_ids = _resolve_steal_tactic(
                caster_leader, caster, target_leader, state, rng
            )
            steal_outcome = this_steal_outcome
            gold_raided += this_gold_raided
            stolen_item_ids.extend(this_stolen_item_ids)
            _mark("steal", "a")  # the report tells the theft here, after what the thief did before it (Invisibility)
            if steal_outcome == "executed":
                return _outcome(winner="b")
            if steal_outcome == "ransom":
                # User ruling 2026-12-21: a King caught is never fought: he pays the ransom and is let go -- the rest of
                # his plan (the flight, a Melee) is not played.
                return _outcome(winner=None)
            if steal_outcome == "combat":
                # Phase 306 correction: a real worked example ([11.3] "CA-IN,
                # ST, FL, ME") confirms getting caught doesn't atomically
                # resolve a duel on its own -- it moves the encounter to the
                # rolled-random range ("a una distanza scelta a caso") and
                # the plan's own *next* tactic decides what happens from
                # there (here: try to Flee, and if that fails, Melee), the
                # same way a SHOOT/MELEE tactic already leaves `current_
                # range` for whatever tactic follows it. Only jumping
                # straight to an atomic duel (Phase 305's original design)
                # would skip that following tactic entirely -- wrong per
                # this example. `current_range` is set outright, not just
                # advanced via `_close_to`, since "a randomly chosen
                # distance" describes a fresh confrontation, not a
                # continuation of wherever the encounter previously stood.
                current_range = steal_capture_range = rng.choice(
                    (CombatRange.SPELL_RANGE, CombatRange.BOW_RANGE, CombatRange.MELEE_RANGE)
                )
                continue
            continue  # success / evaded / unresolved -- plan continues
        if tactic.maneuver is Maneuver.GIVE:
            # Rulebook (2026-11-01): "Nel Piano d'Incontro, si può dare
            # qualsiasi numero di oggetti a chiunque si incontra... Non
            # è però possibile scambiare oggetti per denaro" -- extends
            # the top-level Give [GI] Action's own single-item-per-
            # phase limit by letting the same Encounter Plan carry
            # several separate GIVE tactic tokens, one item each
            # (``turn/search_decode.py``'s own wire format has no
            # list-valued sub-object -- confirmed by research, "more
            # than one item" is composed as more than one GIVE slot,
            # not one slot carrying several). ``state.transfer_item()``
            # itself enforces nothing at all (a bare reassignment,
            # ``turn/trade_execution.py``'s own real caller is what
            # checks ownership) -- mirrored here explicitly, the same
            # "item.owner_leader_id != leader_id -> no-op" guard
            # ``turn/search_execution.py _resolve_give_tactic()``'s own
            # unrelated Druidic-Trades mechanic already uses (confirmed
            # unrelated: that one only ever trades with a Search
            # feature's own monster guardian, never a character). Never
            # gold (the rulebook's own explicit exclusion) -- there is
            # no gold-sub-object reading anywhere in this branch.
            # Co-location is already guaranteed by the encounter itself
            # (both sides are already resolving it together); no
            # Kingdom-crossing restriction, matching the top-level
            # Give's own item path ("crosses kingdoms freely"). Caster-
            # side only -- the target's own queued Special Encounter
            # Plan has no GIVE agency, matching this module's own Phase
            # 674 "Flee" scope decision (``_peek_target_cast()``'s own
            # docstring) rather than Cast's dedicated target-side path;
            # a Give tactic never ends the encounter either way, so it
            # simply continues the plan regardless.
            if target_monster is not None:
                offered = state.items.get(tactic.sub_object)
                if offered is not None and offered.owner_leader_id == caster_id:
                    _mark("give_refused", "a", offered.treasure)
                continue
            outcome_of_gift = _give_item_tactic(state, tactic, caster_leader, target_leader)
            if outcome_of_gift is not None:
                _mark(outcome_of_gift[0], "a", outcome_of_gift[1])
            continue
        # every other tactic is unwired -- skip it and keep walking
    # The plan ran out: the computer fights on in melee, so whoever is still far away closes in first.
    _mark("round")
    if _target_tries_to_flee():
        return _outcome(fled=True)
    if casts_side_by_side and not target_busy:
        drained_outcome = _drain_target_casts()
        if drained_outcome is not None:
            return drained_outcome
    if target_step is not None and not target_busy:
        ended = _target_volley()
        if ended is not None:
            return ended
    while current_range is not CombatRange.MELEE_RANGE:
        _close("a", CombatRange.MELEE_RANGE)
    if not target_busy and not _target_has_more_casts_pending():
        result = resolve_melee_duel(caster, target, rng, skip_temper_setup=melee_setup_done, may_plead=True)
        melee_swings.extend(result.melee_swings)
        if _got_away(result, result.melee_swings):
            return _outcome(fled=True)
        if result.fled_side == "b":
            return _outcome(winner="a", target_fled=True)
        return _outcome(winner=result.winner)
    # Phase 674: the exhausted tactic list still defaults to Melee, but
    # the target's own remaining Cast(s) must still get their own
    # agency -- mirrors search_execution.py's own "combat_attempted"
    # tail loop, round-stepping instead of jumping straight to the
    # atomic duel.
    caster_next = len(tactics)
    while True:
        encounter_over, round_result = _resolve_melee_round(is_last_tactic=True)
        if encounter_over:
            return _round_outcome(round_result)
        if _target_tries_to_flee():
            return _outcome(fled=True)


@dataclass(slots=True)
class ChallengeExecutionResult:
    accepted: bool
    reason: str | None = None
    # The temper of the target who turned the meeting down by his own temper ([5.6]'s Refusal column); ``None``
    # for every other outcome. Lets the report tell the refusal with the original's text (AK.OVR 0xE342).
    refused_by_temper: "Temper | None" = None
    # True when it is the challenger himself who turned his own meeting down (the original's check runs for both).
    refused_by_challenger: bool = False
    # The plan opened with Talk (TA) and the meeting took place: what the talk told, fixed when it happened -- before a later
    # tactic, or another phase, can kill or hire the target. ``talk_target_serves_a_king``: the character talked to is a King
    # or serves one ("X spoke with Y", the original's ``_LInfo``); otherwise he is an independent Hero, who tells the price
    # of hiring him (``talk_hire_price``, ``LTALKOK.X``; ``None`` when the challenger has no Kingdom to hire him for).
    talked: bool = False
    talk_target_serves_a_king: bool = False
    talk_hire_price: int | None = None
    # What the talk revealed of a Hero (not of a King): his Alignment and Temper, as they were when he spoke.
    talk_revealed_alignment: "Alignment | None" = None
    talk_revealed_temper: "Temper | None" = None
    # A Spy with Brainwash moved the Hero's alignment one step with the Talk (told in the report); the Spy's sex for it.
    brainwashed: bool = False
    brainwasher_sex: "Sex | None" = None
    # The magic items handed over by the Give tactics that follow an opening Talk.
    talk_gifts: tuple = ()
    # Gifts of the plan that could not be made (``("give_missing", item number)`` / ``("give_bound", Treasure)``).
    gifts_refused: tuple = ()
    # What a Say tactic said in a meeting where nothing else was played.
    spoken: tuple[str, ...] = ()
    combat_occurred: bool = False
    winner_leader_id: int | None = None
    loser_leader_id: int | None = None
    loser_killed: bool = False
    # Phase 290: a successful Charm, or Augur Combat cast first and
    # shirking -- the caster escapes unharmed, distinct from an
    # inconclusive draw (combat_occurred=True, winner_leader_id=None).
    fled: bool = False
    # Phase 306: copied straight from `ChallengeCombatOutcome` when the
    # plan's own tactics included a STEAL -- lets `report/turn_report.py
    # describe_steal()` narrate the Steal sub-event even when the
    # encounter's overall winner (if any) was decided by a later tactic.
    steal_outcome: str | None = None
    steal_capture_range: CombatRange | None = None
    # Phase 702: copied straight from `ChallengeCombatOutcome` -- non-
    # zero only for a successful `AdvancedAbility.THIEF_TREASURY_RAIDS`
    # raid against a foreign King.
    gold_raided: int = 0
    # Phase 777: copied straight from `ChallengeCombatOutcome` -- the
    # real item ids an ordinary (non-Treasury-Raid) successful Steal
    # actually transferred, for `report/turn_report.py describe_steal()`
    # to narrate.
    stolen_item_ids: list[int] = field(default_factory=list)
    # Phase 313: item ids transferred from the loser to the winner via
    # `turn/encounter.py loot_defeated_leader()` -- [5.9]'s "looting a
    # vanquished foe's treasure, magic items changing hands". Empty (not
    # None) when `loser_killed` is True but the loser owned nothing; stays
    # `[]` when there's no death at all.
    looted_item_ids: list[int] = field(default_factory=list)
    # Phase 417: same field, same reason as `ChallengeCombatOutcome`'s own
    # Phase 417 addendum -- copied straight through so `report/turn_
    # report.py` can narrate the whole encounter's combat, not only its
    # final blow.
    fire_arrow_shots: tuple[FireArrowShot, ...] = ()
    melee_swings: tuple[MeleeSwing, ...] = ()
    # Phase 417: the originating request, so a caller (report/turn_report.py
    # describe_turn_results()) can resolve the target's own display name --
    # set by plan_dispatch.py's own dispatcher, not by execute_challenge()
    # itself, the same Phase 213 convention `PursueExecutionResult.request`/
    # `SearchExecutionResult.request` already established.
    request: ChallengeRequest | None = None
    mutual_initiator_id: int | None = None  # set on the one result two characters share
    # Phase 793: True only when `AdvancedAbility.SPY_ASSASSINATE`'s own
    # unconditional-accept bypass (Phase 698) is why this encounter was
    # accepted at all -- lets `report/turn_report.py describe_challenge()`
    # render SANOTE.X2 record 79 (`Desktop/LCHALL.md` section 9.2a)
    # right after the ENCATT.X search line.
    used_spy_assassinate: bool = False
    # Phase 858: copied straight from `ChallengeCombatOutcome` -- see that
    # dataclass's own `fizzled_spells` docstring.
    fizzled_spells: tuple[tuple[str, Spell], ...] = ()
    # Every spell tried, in order (``CombatCastEvent``), for the report.
    cast_events: tuple[CombatCastEvent, ...] = ()
    # Where the range changed / a shot was refused, with how many casts, shots, swings and channels came before (the report
    # tells them in order): ``(kind, side, range, casts, shots, swings, channels)``.
    round_markers: tuple[tuple, ...] = ()
    wielded_weapons: tuple[Treasure | None, Treasure | None] = (None, None)  # (a, b): what each side held when the fight began (_LWield)
    # 2026-11-21: every Hand of Death channel this encounter ran, one
    # ``(caster_name, target_name, squeeze_hits, interrupt_damage, ending)``
    # entry each; ``ending`` is "won" / "interrupted" / "caster_killed" /
    # "immune" (the spell never engaged). Previously none of it reached the
    # report -- not even a winning channel -- so a real cast looked like it
    # was never carried out.
    hand_of_death_channels: tuple[tuple[str, str, tuple[int, ...], int | None, str, tuple[int, ...]], ...] = ()


def _apply_bravest_talk_inspiration(state: GameState, challenger: LeaderState, target: LeaderState) -> None:
    """Report SS18.8: "Il titolare ispira gli altri personaggi: quando parla a un Hero,
    il temperamento di quel Hero sale di un livello, salvo che sia gia'
    al massimo." -- ``models/office.py OFFICE_PERK_DESCRIPTION[Office.
    BRAVEST]`` already names this exact effect ("Improve Temper, by
    using Talk tactic"), independently corroborating the report's own
    reading (that perk string predates this phase, Phase 103).

    No roll: SS18.8's own text states the effect plainly, with no
    associated success chance -- unlike Silver Tongue/King of Cowards
    (Phase 468), which also fire unconditionally once their own trigger
    condition is met.

    Only a Hero (``not target.is_king``) is inspired -- the source's own
    "Hero" wording. Fires at most once per ``execute_challenge()`` call
    regardless of how many TALK tactics the plan queues -- "la prosa del
    titolo... limita... a una sola tattica Talk utile nello stesso
    incontro" -- since the caller below checks ``Maneuver.TALK``
    *presence*, not per-tactic occurrence.

    **Scope: leader-vs-leader CHALLENGE only**, matching ``_apply_duel_
    encounter_merit()``'s own established precedent just below (Phase
    443) -- ``turn/pursue_execution.py execute_pursue()``'s own armyless-
    case Encounter resolution deliberately never calls that function
    either, the same "Challenge-only" scope this phase follows, not a new
    narrowing.
    """

    holder = resolve_office_holder(state, Office.BRAVEST)
    if holder is None or holder.leader_id != challenger.leader_id:
        return
    if target.is_king or target.temper is None:
        return
    target.temper = raise_temper_one_level(target.temper)


def _apply_spy_brainwash_alignment_shift(challenger: LeaderState, target: LeaderState) -> None:
    """`AdvancedAbility.SPY_BRAINWASH`'s own real description
    (`models/advanced_ability.py`): "When the spy uses the Talk tactic
    on any hero, that character will move one step closer in alignment
    to the Spy's alignment. Not usable on Kings."

    Same shape as `_apply_bravest_talk_inspiration()` right above --
    unconditional (no roll) once the trigger fires, "Hero" read literally
    (`not target.is_king`), scoped to leader-vs-leader CHALLENGE only,
    firing at most once per `execute_challenge()` call regardless of how
    many TALK tactics the plan queues (same `Maneuver.TALK` *presence*
    check both callers below already share with the Bravest hook).

    A no-op when either side's own `alignment` isn't recorded (nothing
    to move from or toward), or when they're already aligned the same
    way. "One step" is `models/alignment.py ALIGNMENT_ORDINAL`'s own
    real Pascal `outlook` ordinal sequence, moved toward the Spy's own
    ordinal by exactly 1 -- the sourced magnitude, not an interpretation.
    """

    if AdvancedAbility.SPY_BRAINWASH not in challenger.advanced_abilities:
        return
    if target.is_king or target.alignment is None or challenger.alignment is None:
        return
    target_ordinal = ALIGNMENT_ORDINAL[target.alignment]
    challenger_ordinal = ALIGNMENT_ORDINAL[challenger.alignment]
    if target_ordinal == challenger_ordinal:
        return
    step = 1 if challenger_ordinal > target_ordinal else -1
    ordinal = target_ordinal + step
    if ordinal == ALIGNMENT_ORDINAL[Alignment.ANTI_HOLY]:  # no character is Anti-Holy: Evil and Undead are one step apart
        ordinal += step
    target.alignment = ALIGNMENT_BY_ORDINAL[ordinal]


def _brainwash_outcome(state: GameState, challenger_leader_id: int, request: ChallengeRequest) -> "Alignment | None":
    """The alignment the Talk of this Encounter will give the one met, if the challenger's Brainwash applies; else ``None``."""

    challenger = state.leaders.get(challenger_leader_id)
    target = state.leaders.get(request.target_character_id)
    if challenger is None or target is None or not any(tactic.maneuver is Maneuver.TALK for tactic in request.tactics):
        return None
    trial = copy.copy(target)
    _apply_spy_brainwash_alignment_shift(challenger, trial)
    return trial.alignment if trial.alignment is not target.alignment else None


def _apply_duel_encounter_merit(
    state: GameState,
    challenger: LeaderState,
    target: LeaderState,
    *,
    accepted: bool,
    winner_leader: LeaderState | None,
    loser_leader: LeaderState | None,
    challenger_combatant: Combatant | None,
) -> None:
    """Phase 443: Duellist (id 44), Cravenest/King of Cowards (id 49), and
    Bravest of the Brave (id 50) merit, wired at the personal CHALLENGE
    encounter's own close point -- ``AKGEN_reverse_engineering_report
    (2).md`` SS17/SS18 give the exact, disassembly-sourced formulas (all
    three share the same real "close encounter" dispatcher). Scope:
    leader-vs-leader CHALLENGE only -- this project's ``execute_challenge``
    never faces a monster opponent (that path is ``search_execution.py``/
    ``turn/encounter.py``'s own wandering-encounter mechanics).

    ``accepted=False`` (ordinary refusal, ``_LAvoid``/``_LCow``) is the
    "avoided" case: stake is 1 rather than 2, and the *refusing* leader
    (``target``, since ``is_encounter_accepted`` decides whether the
    target accepts) is the Cravenest loser. A magical escape (``fled``)
    or an inconclusive draw (``winner is None``) are both excluded from
    all three titles -- the source's own "successful Cowardly bluff"
    exclusion (recoded result outside the +-1/+-2 range) is the closest
    real analogue for an exceptional non-ordinary outcome, so neither
    caller passes ``winner_leader``/``loser_leader`` for those cases and
    this function is simply not called for them.

    Cravenest's dispatcher deliberately skips the *winner's* branch --
    only the loser is ever credited (``-1``), which is exactly why the
    source shows ``King of Cowards`` as structurally unreachable in the
    real build (a positive ``minpts=5`` threshold a negative-only
    accumulator can never cross). That is replicated faithfully here, not
    "fixed".

    Bravest is not a transfer: only the *protagonist* (the challenger, in
    this project's framing -- the leader whose own CHALLENGE order is
    executing) is ever credited, and only when they win, for however many
    of their own starting hit points they never got back (their own real
    starting hit points -- ``CHARACTER_HIT_POINTS`` plus whatever
    ``arcane_valor_hit_points_bonus()`` gave them, the same total
    ``_leader_combatant()`` seeded them with -- minus ``challenger_
    combatant.hit_points``). **Bug fix**: this used to subtract from the
    bare ``CHARACTER_HIT_POINTS`` constant instead, crediting a negative
    ``bravery_merit`` to any Scepter-of-Life-boosted challenger who won
    cleanly. A challenger who wins unscathed is credited 0, not skipped
    -- the ``Inc_Tit`` triplet still gets created, per the source.
    """

    if not accepted:
        challenger.merit_tally.duel_merit_net += 1
        target.merit_tally.duel_merit_net -= 1
        target.merit_tally.courage_encounter_merit -= 1
        return

    if winner_leader is None or loser_leader is None:
        return

    winner_leader.merit_tally.duel_merit_net += 2
    loser_leader.merit_tally.duel_merit_net -= 2
    loser_leader.merit_tally.courage_encounter_merit -= 1

    if winner_leader is challenger and challenger_combatant is not None:
        # Bug fix: the challenger's own real starting hit points can
        # exceed the bare CHARACTER_HIT_POINTS constant (_leader_
        # combatant()'s own arcane_valor_hit_points_bonus() under
        # GameType.ARCANES, Phase 538) -- using the bare constant here
        # instead credited a negative bravery_gain for any such
        # challenger winning cleanly, contradicting this function's own
        # docstring ("a challenger who wins unscathed is credited 0,
        # not skipped").
        starting_hit_points = CHARACTER_HIT_POINTS + arcane_valor_hit_points_bonus(state, challenger)
        bravery_gain = starting_hit_points - challenger_combatant.hit_points
        winner_leader.merit_tally.bravery_merit += bravery_gain


def _give_item_tactic(
    state: GameState, tactic: SearchTactic, caster_leader: LeaderState | None, target_leader: LeaderState | None
) -> tuple[str, object] | None:
    """One GIVE tactic of an Encounter Plan: the caster hands the named item over to the character he meets (never gold, only
    what he owns and is free to part with). The outcome as a report marker: ``("give", Treasure)``, ``("give_missing",
    item number)`` for an item he does not have, ``("give_bound", Treasure)`` for the Valhalla visitor's own; ``None`` with
    nobody to give to or no number."""

    if tactic.sub_object is None or caster_leader is None or target_leader is None:
        return None
    item = state.items.get(tactic.sub_object)
    if item is None or item.owner_leader_id != caster_leader.leader_id:
        return "give_missing", tactic.sub_object
    if item.item_id == caster_leader.valhalla_fixed_item_id:
        return "give_bound", item.treasure
    state.transfer_item(item.item_id, target_leader.leader_id)
    return "give", item.treasure


def words_of_peaceful_plan(state: GameState, leader_id: int, tactics: Sequence[SearchTactic]) -> tuple[str, ...]:
    """The Say tactics of a plan with nothing to play out (no fight, no theft, no gift): the words are still spoken.
    After an opening Talk nothing else of the plan is played (user ruling, 2026-12-12)."""

    plan = split_opening_weapons(state, leader_id, tactics)[1]
    if plan and plan[0].maneuver is Maneuver.TALK:
        return ()
    return tuple(tactic.say_text for tactic in plan if tactic.maneuver is Maneuver.SAY and tactic.say_text)


def play_peaceful_gifts(
    state: GameState, tactics: Sequence[SearchTactic], challenger: LeaderState, target: LeaderState
) -> tuple[tuple[Treasure, ...], tuple[tuple[str, object], ...]]:
    """The Give (GI) tactics of a meeting that ends without a fight -- a plan that opens with Talk (TA; anything else after
    the Talk is not played, user ruling 2026-12-12) or one that only gives: ``(treasures handed over, gifts that could not
    be made)``, each in plan order."""

    given: list[Treasure] = []
    refused: list[tuple[str, object]] = []
    for tactic in split_opening_weapons(state, challenger.leader_id, tactics)[1]:
        if tactic.maneuver is Maneuver.GIVE:
            outcome = _give_item_tactic(state, tactic, challenger, target)
            if outcome is None:
                continue
            if outcome[0] == "give":
                given.append(outcome[1])
            else:
                refused.append(outcome)
    return tuple(given), tuple(refused)


def plan_only_gives(state: GameState, leader_id: int, request: ChallengeRequest) -> bool:
    """A plan with a gift and nothing that fights or steals: a visit, not an attack. The original's own ``Plan_Intent``
    (RUMORS.PAS) counts ``CGive`` with ``CTalk``; no melee follows the gifts."""

    return (
        any(tactic.maneuver is Maneuver.GIVE for tactic in request.tactics)
        and not any(tactic.maneuver is Maneuver.STEAL for tactic in request.tactics)
        and not has_combat_intent(request, state, leader_id)
    )


def is_friendly_meeting(state: GameState, leader_id: int, request: ChallengeRequest) -> bool:
    """An Encounter that does the other one no harm -- the "Incontri" of [3]'s waiting rule: it opens with Talk (the talk
    ends it), or it has no Steal and nothing that fights (a gift, or just a meeting)."""

    plan = split_opening_weapons(state, leader_id, request.tactics)[1]
    if plan and plan[0].maneuver is Maneuver.TALK:
        return True
    return not any(tactic.maneuver is Maneuver.STEAL for tactic in request.tactics) and not has_hostile_combat_intent(
        request, state, leader_id
    )


def _talk_snapshot(
    state: GameState,
    challenger_leader_id: int,
    request: ChallengeRequest,
    *,
    require_colocated: bool = True,
) -> tuple[bool, int | None, Alignment | None, Temper | None] | None:
    """What a Talk (TA) at the head of the plan finds out about the target, read before anything else happens in the
    encounter: ``(target serves a King, price to hire him, his Alignment, his Temper)``; ``None`` when the plan does not
    open with Talk or the two are not together. An independent Hero names the gold per turn he asks of the challenger's
    King (``required_pay``); a Hero (not a King) also lets his Alignment and Temper be judged (``sensed_traits()``:
    an estimate, exact for the Psychic Mage or by the Spy roll)."""

    plan = split_opening_weapons(state, challenger_leader_id, request.tactics)[1]
    if not plan or plan[0].maneuver is not Maneuver.TALK:
        return None
    challenger = state.leaders.get(challenger_leader_id)
    target = state.leaders.get(request.target_character_id)
    if challenger is None or target is None or (require_colocated and challenger.location != target.location):
        return None
    alignment, temper = (None, None)
    if not target.is_king:
        # Its own derived stream, so the roll never shifts any other roll of the encounter.
        stream = random.Random(f"talk:{state.game_number}:{state.turn_number}:{challenger.leader_id}:{target.leader_id}")
        spy_exact = spy_exact_roll(state, challenger, stream)
        alignment, temper = sensed_traits(state, challenger, target, spy_exact=spy_exact)
    if target.is_king or target.kingdom_id is not None:
        return True, None, alignment, temper
    king = state.leaders.get(challenger.kingdom_id) if challenger.kingdom_id is not None else None
    if king is None or not king.is_king:
        return False, None, alignment, temper
    return False, required_pay(state, target, king), alignment, temper


def stamp_opening_talk(
    result: object, state: GameState, challenger_leader_id: int, target_id: int, talk: tuple
) -> None:
    """Records on an Encounter/Pursue/Patrol result what an opening Talk (TA) found out (``talked``, whether the target serves a
    King, the hire price of an independent Hero, his revealed Alignment and Temper), remembers the Hero's traits in the
    talker's Kingdom, and gives the talker Druidism experience like every Talk."""

    result.talked = True
    result.talk_target_serves_a_king, result.talk_hire_price = talk[0], talk[1]
    result.talk_revealed_alignment, result.talk_revealed_temper = talk[2], talk[3]
    challenger = state.leaders.get(challenger_leader_id)
    if talk[2] is not None or talk[3] is not None:
        kingdom = (
            state.kingdoms.get(challenger.kingdom_id) if challenger is not None and challenger.kingdom_id is not None else None
        )
        if kingdom is not None:
            kingdom.known_character_traits[target_id] = (talk[2], talk[3])
    if challenger is not None:
        award_talk_experience(state, challenger, target_id)


def execute_challenge(
    state: GameState,
    challenger_leader_id: int,
    request: ChallengeRequest,
    rng: random.Random | None = None,
    *,
    mutual_encounter: bool = False,
) -> ChallengeExecutionResult:
    """``_execute_challenge()`` plus the record of what an opening Talk told (``ChallengeExecutionResult.talked``)."""

    challenger = state.leaders.get(challenger_leader_id)
    if challenger is not None and challenger.analytical_psychology_revert_kingdom_id is not None:
        return ChallengeExecutionResult(accepted=False, reason=ANALYTICAL_PSYCHOLOGY_REFUSAL)
    talk = _talk_snapshot(state, challenger_leader_id, request)
    brainwashed_to = _brainwash_outcome(state, challenger_leader_id, request)
    result = _execute_challenge(state, challenger_leader_id, request, rng, mutual_encounter=mutual_encounter)
    target = state.leaders.get(request.target_character_id)
    if brainwashed_to is not None and result.accepted and target is not None and target.alignment is brainwashed_to:
        result.brainwashed, result.brainwasher_sex = True, challenger.sex
    if talk is not None and result.accepted and result.reason is None:
        stamp_opening_talk(result, state, challenger_leader_id, request.target_character_id, talk)
    return result


def _execute_challenge(
    state: GameState,
    challenger_leader_id: int,
    request: ChallengeRequest,
    rng: random.Random | None = None,
    *,
    mutual_encounter: bool = False,
) -> ChallengeExecutionResult:
    """Resolve a Challenge order end-to-end: co-location, acceptance, and (if accepted
    and combat is intended) a real Melee duel. See module docstring for
    ``mutual_encounter``'s caller-supplied-only status and why a
    decisive loser is removed from ``state`` (unlike Duel's own rule).

    Phase 702 -- ``AdvancedAbility.THIEF_TREASURY_RAIDS``: "the thief
    must be in either the hex where the king is located, or his home
    province, if he still owns it... Of course, there must be a ST-eal
    tactic in the encounter plan." A treasury-raid-eligible challenger
    (holds the ability, targeting a foreign King, plan contains
    ``STEAL``) may satisfy co-location by standing in the target
    King's own Kingdom's home province instead of the King's literal
    current hex, but only while that Kingdom still owns it -- both
    conditions the ability's own text states explicitly. See ``turn/
    challenge_execution.py``'s own module docstring for why this also
    widens the ``has_combat_intent`` gate below (a Steal-only plan
    otherwise never reaches ``resolve_challenge_combat()`` at all) and
    why it bypasses ``is_encounter_accepted()``'s own King-refusal via
    a new, dedicated parameter there.

    Phase 706 -- ``AdvancedAbility.SENSE_DANGER_TALENT``: "encounters
    with unfriendly characters can be avoided 50% of the time... used
    only when the Flee tactic is the first one in the special
    encounter plan." See ``target_evades_via_sense_danger()``'s own
    docstring for the full eligibility computation and why the
    "random encounters" half of this ability's own text stays
    unmodeled (this project has no random-encounter mechanism at all).

    Phase 793 -- ``Desktop/LCHALL.md`` (a disassembly of the real
    ``ResolveChallenge``) resolves three things at once: (1) ENCATT.X's
    own opening "searched for the target" sentence (``report/turn_
    report.py render_challenge_search()``) fires unconditionally, wired
    into ``describe_challenge()`` as its own first line regardless of
    outcome; (2) the King-challenges-Hero "50%" evasion is really a
    deterministic parity test, see ``king_challenge_evasion_applies()``;
    (3) ``AdvancedAbility.SPY_ASSASSINATE``'s own real accompanying
    sentence (SANOTE.X2 record 79) was never wired -- ``used_spy_
    assassinate`` on the result records whenever this encounter was
    accepted via that ability's own bypass, so the report layer can
    render it right after the search line.

    **Phase 898 addendum -- the Temper Table's own "refusal to Meet"
    gate ([5.6]).** A genuinely separate rule from [3.12]'s own King/
    Hero acceptance tree above: "I personaggi Codardi e Cauti che non
    siano Re possono... rifiutare l'ordine di Incontrare... a seconda
    della forza dell'avversario" -- see ``turn/encounter.py resolve_
    refusal_to_meet()``'s own module comment for the full quote and the
    percentage-range design choice. Checked once combat is actually
    intended (a peaceful plan already returned above, unaffected --
    [5.6] sits in the Flee/refusal cluster, the same combat-only scoping
    [3.12]'s own text already carves out for its King/Hero rules),
    keyed on the *target's* own Temper against whether the *challenger*
    leads an army (``challenger_leads_army`` -- the target's own "how
    strong is my opponent" signal). Deliberately skipped whenever
    ``has_spy_assassinate``/``is_treasury_raid_attempt`` already forced
    an accept above -- both abilities' own real text reads as an
    unconditional override ("King characters can now encounter other
    characters freely"), the same "bypasses every restriction below"
    framing ``is_encounter_accepted()``'s own docstring already gives
    them, not a narrower King-only carve-out this project should
    re-litigate here. A refusal here reuses the exact same ``reason=
    "encounter refused"``/merit-tally treatment as an ordinary [3.12]
    refusal -- [5.6] gives no separate consequence for this specific
    refusal path.
    """

    rng = rng if rng is not None else random.Random()

    challenger = state.leaders.get(challenger_leader_id)
    target = state.leaders.get(request.target_character_id)
    if challenger is None or target is None:
        return ChallengeExecutionResult(accepted=False, reason="challenger or target not found")

    has_steal_tactic = any(tactic.maneuver is Maneuver.STEAL for tactic in request.tactics)
    is_treasury_raid_attempt = (
        has_steal_tactic
        and target.is_king
        and target.kingdom_id is not None
        and challenger.kingdom_id is not None
        and challenger.kingdom_id != target.kingdom_id
        and AdvancedAbility.THIEF_TREASURY_RAIDS in challenger.advanced_abilities
    )

    co_located = challenger.location == target.location
    remote_treasury_raid = False
    if is_treasury_raid_attempt and not co_located:
        victim_kingdom = state.kingdoms.get(target.kingdom_id)
        if victim_kingdom is not None and challenger.location == victim_kingdom.home_province:
            home_province = state.provinces.get(victim_kingdom.home_province)
            remote_treasury_raid = home_province is not None and home_province.owner_kingdom_id == target.kingdom_id
    if not co_located and not remote_treasury_raid:
        return ChallengeExecutionResult(accepted=False, reason="not co-located")

    has_talk_tactic = any(tactic.maneuver is Maneuver.TALK for tactic in request.tactics)

    if not plan_needs_combat_dispatch(request, state, challenger.leader_id):
        if has_talk_tactic:
            _apply_bravest_talk_inspiration(state, challenger, target)
            _apply_spy_brainwash_alignment_shift(challenger, target)
        return ChallengeExecutionResult(
            accepted=True, combat_occurred=False, spoken=words_of_peaceful_plan(state, challenger.leader_id, request.tactics)
        )

    target_leads_army = bool(state.armies_commanded_by(target.leader_id))
    has_spy_assassinate = AdvancedAbility.SPY_ASSASSINATE in challenger.advanced_abilities
    # [3.12]: the King / army-leader / King-challenger limits "do not apply if the Encounter Plan has no combat tactics or
    # personal combat spells" -- a plan of Steal (or Give, Flee...) alone can meet a King or a Hero who leads an army; the
    # Steal chance is then halved (``_resolve_steal_tactic``). A cast of Invisibility alone (the thief's CA-IN) does not
    # count as combat (``has_hostile_combat_intent``).
    limits_apply = has_hostile_combat_intent(request, state, challenger.leader_id)
    accepted = is_encounter_accepted(
        target_is_king=target.is_king and limits_apply,
        target_leads_army=target_leads_army and limits_apply,
        challenger_is_king=challenger.is_king and limits_apply,
        mutual_encounter=mutual_encounter,
        rng=rng,
        has_spy_assassinate=has_spy_assassinate,
        is_treasury_raid_attempt=is_treasury_raid_attempt,
        has_sense_danger_evasion=target_evades_via_sense_danger(state, target, challenger),
        king_evasion_applies=king_challenge_evasion_applies(state, challenger, target, request),
    )
    refused_by_temper = None
    refused_by_challenger = False
    # Efficiency (Phase 1193): one shared office-holder cache for both
    # sibling Combatants built in this one call -- see
    # cached_office_holder_leader_id()'s own docstring.
    office_cache: dict[Office, int | None] = {}
    challenger_combatant = _leader_combatant(challenger, state, office_cache=office_cache)
    target_combatant = _leader_combatant(target, state, office_cache=office_cache)
    # Phase 674: rulebook [5.10]'s own "used in every Encounter
    # solicited by another character" (only when the target commands no
    # armies -- `target_leads_army` above already gives that answer).
    target_tactics = list(target.special_encounter_plan) if target_uses_special_encounter_plan(state, target) else None
    # [5.6]'s Refusal column, as AK.OVR decides it (2026-12-07): a Cowardly or Cautious non-King character, the challenger as
    # well as the target, turns the meeting down by his estimated chance of winning (``character_meeting_refusal()``). Skipped
    # when an unconditional-accept ability already fired (see this function's own Phase 898 addendum above).
    if accepted and not has_spy_assassinate and not is_treasury_raid_attempt:
        refusing = character_meeting_refusal(state, challenger, target, challenger_combatant, target_combatant, rng)
        if refusing is not None:
            accepted = False
            refused_by_challenger = refusing == "a"
            refused_by_temper = challenger.temper if refused_by_challenger else target.temper
    if not accepted:
        _apply_duel_encounter_merit(
            state, challenger, target, accepted=False, winner_leader=None, loser_leader=None, challenger_combatant=None
        )
        return ChallengeExecutionResult(
            accepted=False,
            reason="encounter refused",
            refused_by_temper=refused_by_temper,
            refused_by_challenger=refused_by_challenger,
        )

    # Phase 793: only meaningful once `accepted` is True -- `SANOTE.X2`
    # record 79 accompanies a real, successful bypass, not a refusal.
    used_spy_assassinate = has_spy_assassinate

    if has_talk_tactic:
        _apply_bravest_talk_inspiration(state, challenger, target)
        _apply_spy_brainwash_alignment_shift(challenger, target)
        # The Talk's own effects (an inspired alignment, a brainwashed one) are part of what a Combatant is built from.
        challenger_combatant = _leader_combatant(challenger, state, office_cache=office_cache)
        target_combatant = _leader_combatant(target, state, office_cache=office_cache)
        # An Encounter whose plan opens with Talk (TA) ends with the talk: no fight follows, whatever tactics come after
        # (user ruling, 2026-12-12). The meeting itself was still checked above (acceptance, refusal by temper).
        if split_opening_weapons(state, challenger.leader_id, request.tactics)[1][0].maneuver is Maneuver.TALK:
            gifts, refused = play_peaceful_gifts(state, request.tactics, challenger, target)
            return ChallengeExecutionResult(
                accepted=True, combat_occurred=False, used_spy_assassinate=used_spy_assassinate, talk_gifts=gifts,
                gifts_refused=refused,
            )

    if plan_only_gives(state, challenger.leader_id, request):
        gifts, refused = play_peaceful_gifts(state, request.tactics, challenger, target)
        return ChallengeExecutionResult(
            accepted=True, combat_occurred=False, used_spy_assassinate=used_spy_assassinate, talk_gifts=gifts,
            gifts_refused=refused, spoken=words_of_peaceful_plan(state, challenger.leader_id, request.tactics),
        )

    combat_result = resolve_challenge_combat(
        request.tactics,
        challenger,
        challenger_combatant,
        target,
        target_combatant,
        state,
        rng,
        target_tactics=target_tactics,
    )

    # Phase 686: AKGEN_reverse_engineering_report (2).md SS3.3's own
    # Melee/Archery rows -- "evento di mischia/duello qualificante"/
    # "evento di tiro riuscito" -- Melee: a landed hit; Archery: an attempted shot, a miss counts too (rulebook [3.13] "per tattica tentata", user decision 2026-11-23, Archery only), credited once per
    # encounter per side, independent of who ultimately wins.
    if any(s.hit for s in combat_result.melee_swings if s.attacker == "a"):
        add_experience(challenger, Ability.MELEE, 10, rng)
    if any(s.hit for s in combat_result.melee_swings if s.attacker == "b"):
        add_experience(target, Ability.MELEE, 10, rng)
    if any(s.shooter == "a" for s in combat_result.fire_arrow_shots):
        add_experience(challenger, Ability.ARCHERY, 10, rng)
    if any(s.shooter == "b" for s in combat_result.fire_arrow_shots):
        add_experience(target, Ability.ARCHERY, 10, rng)
    award_combat_cast_experience(state, combat_result.cast_successes, rng)

    if combat_result.fled:
        return ChallengeExecutionResult(
            accepted=True,
            combat_occurred=True,
            fled=True,
            steal_outcome=combat_result.steal_outcome,
            steal_capture_range=combat_result.steal_capture_range,
            gold_raided=combat_result.gold_raided,
            stolen_item_ids=combat_result.stolen_item_ids,
            fire_arrow_shots=combat_result.fire_arrow_shots,
            melee_swings=combat_result.melee_swings,
            fizzled_spells=combat_result.fizzled_spells,
            cast_events=combat_result.cast_events,
            round_markers=combat_result.round_markers,
            wielded_weapons=combat_result.wielded_weapons,
            hand_of_death_channels=combat_result.hand_of_death_channels,
            used_spy_assassinate=used_spy_assassinate,
        )
    if combat_result.winner is None:
        return ChallengeExecutionResult(
            accepted=True,
            combat_occurred=True,
            steal_outcome=combat_result.steal_outcome,
            steal_capture_range=combat_result.steal_capture_range,
            gold_raided=combat_result.gold_raided,
            stolen_item_ids=combat_result.stolen_item_ids,
            fire_arrow_shots=combat_result.fire_arrow_shots,
            melee_swings=combat_result.melee_swings,
            fizzled_spells=combat_result.fizzled_spells,
            cast_events=combat_result.cast_events,
            round_markers=combat_result.round_markers,
            wielded_weapons=combat_result.wielded_weapons,
            hand_of_death_channels=combat_result.hand_of_death_channels,
            used_spy_assassinate=used_spy_assassinate,
        )

    winner_id, loser_id = (
        (challenger_leader_id, request.target_character_id)
        if combat_result.winner == "a"
        else (request.target_character_id, challenger_leader_id)
    )
    winner_leader, loser_leader = (challenger, target) if combat_result.winner == "a" else (target, challenger)
    _apply_duel_encounter_merit(
        state,
        challenger,
        target,
        accepted=True,
        winner_leader=winner_leader,
        loser_leader=loser_leader,
        challenger_combatant=challenger_combatant,
    )
    state.remove_leader(loser_id)
    looted_items = loot_defeated_leader(state, winner_id=winner_id, loser_id=loser_id)

    return ChallengeExecutionResult(
        accepted=True,
        combat_occurred=True,
        winner_leader_id=winner_id,
        loser_leader_id=loser_id,
        loser_killed=True,
        looted_item_ids=[item.item_id for item in looted_items],
        steal_outcome=combat_result.steal_outcome,
        steal_capture_range=combat_result.steal_capture_range,
        gold_raided=combat_result.gold_raided,
        stolen_item_ids=combat_result.stolen_item_ids,
        fire_arrow_shots=combat_result.fire_arrow_shots,
        melee_swings=combat_result.melee_swings,
        fizzled_spells=combat_result.fizzled_spells,
            cast_events=combat_result.cast_events,
            round_markers=combat_result.round_markers,
            wielded_weapons=combat_result.wielded_weapons,
        hand_of_death_channels=combat_result.hand_of_death_channels,
        used_spy_assassinate=used_spy_assassinate,
    )
