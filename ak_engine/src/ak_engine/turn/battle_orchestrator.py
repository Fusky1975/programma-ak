"""End-to-end battle orchestration on top of a persistent ``GameState``.

Wires together, in order: ``turn/strength.py`` (per-army effective
strength) -> ``turn/duel.py`` (Supreme Commander selection + demoralization,
[7.1]) -> ``turn/battle_resolution.py`` (line-up, luck, column winners) ->
``turn/pursuit.py`` (chasing a clean-swept loser's retreaters, [7.3]) ->
``turn/aftermath.py`` (quality changes) -> ``turn/retreat.py`` (retreat/
disband for whoever pursuit doesn't catch) -> province ownership.

**Duel** ([7.1]): each side's armies are grouped by ``commanded_by`` into
``turn/duel.py`` ``Commander``s (contingent size = army count;
``tactical_ability`` is a real skill level read from
``LeaderState.skills`` as of Phase 30 -- 0 if that leader has no
``skills`` recorded, the same placeholder behavior this project used
before Phase 30 for every leader). Defenders fall back to
``provincial_garrison_commander()`` for any unled armies, per the
rulebook's explicit fallback ("has no abilities" -- always 0); attackers
have no such fallback (none is specified), so a duel only happens when
the attacker side has at least one led army. The duel *fight itself*
still isn't modeled (rulebook points to the unbuilt Special Encounter
Plan system, [5.10]) -- its outcome is instead approximated the same way
``turn/pursuit.py``'s own one-on-one standstill check already is:
``estimate_win_probability()`` compares the two commanders' own led
units' total strength, rng decides the loser, and
``apply_duel_demoralization()`` reduces that loser's own led units by
25% before the main battle resolves. Not a sourced mechanic -- a
documented approximation, same spirit and precedent as Pursuit's own.
Each side's Supreme Commander is now selected *before* ``_build_battle_units``
runs (Phase 30), specifically so their real ability level can also feed
the rulebook [6.3] "Tactical Ability +20%/level (or Naval in Sea
provinces)" strength bonus for their *entire* side, not just their own
led units -- previously always 0 (``turn/strength.py
compute_effective_strength``'s ``combat_ability_level`` parameter was
never passed by this module at all). That same ability level is now
also passed to ``resolve_battle``'s ``attacker_tactical_ability``/
``defender_tactical_ability`` (Phase 34), feeding the [7.2] front/rear
switch chance too -- one commander ability level driving three rulebook
effects (Duel tiebreak, strength bonus, switch chance) instead of three
independently-derived numbers.

**Pursuit** ([7.3]): once a side is judged clean-swept and
``loser_retreats=True``, before its armies retreat/disband, the winning
side's own real post-battle formation (``BattleResult.columns``, per
column, front line first) gets a chance to catch and destroy some of the
retreaters (``turn/pursuit.py resolve_pursuit()``, fully replaced Phase
906 by a byte-confirmed speed-driven mechanism -- see that module's own
docstring) -- both strengths of a caught pair are worked out again as for a battle (``_apply_pursuit()``: the
fleeing army as a defender one quality level down, the pursuer not as a defender). Caught armies are
removed outright (``BattleReport.pursuit_destroyed_army_ids``) instead of
reaching ``_retreat_or_disband`` at all.

**Multiple Contingents** ([7.8]): ``fight_battle()`` itself still only
ever fights one attacking party against one province's defenders.
``fight_multi_attacker_battle()`` is a separate, additional entry point
for when several leaders attack the *same* province in the *same*
phase: it partitions them into one or more actual battles via
``turn/multiple_contingents.py group_attackers_into_battles()`` (same
origin -> very likely to unite; different origins -> probably separate
battles) and calls ``fight_battle()`` once per resulting group, with
that group's army ids combined -- returning one ``MultiAttackerBattle``
per resulting battle (``leader_ids`` + its own ``BattleReport``), so a
caller driving several leaders at once can tell which report belongs to
which leader without re-deriving the (rng-consuming) grouping itself.
**Now reachable from real multi-leader play as of Phase 45**:
``turn/turn_processor.py run_turn()`` is a phase-by-phase (not
per-leader) orchestrator that detects same-phase LMOVEs converging on
one province and routes them through here -- see that module's
docstring for the detection rule and its own documented scope limits.
``execute_move()``/``plan_dispatch.py run_leader_plan()`` themselves are
unchanged and still only ever fight a single attacker's battle -- they
remain the right call for driving one leader's plan in isolation (most
of this project's own tests still do exactly that).

**Simplifications made to keep this tractable, all documented in
ak_engine/README.md:**

- Outcome is judged at the *side* level from ``BattleResult.winner``, not
  per-column elimination. **The loser of every decided battle either leaves
  (retreats, disbands or turns mercenary, "clean swept" in the code below) or
  regroups and stays to fight for the province** -- ``turn/stay_decision.py``,
  the original program's own rule read from ``AK.OVR`` (the ratio of the two
  sides' remaining strength against a threshold made of the capital, the
  tax base and whether the attacker can force another battle). A stay, like a
  tie, leaves the province **contested** -- no retreat, just the pursuit that
  already happened and a quality-change roll, matching [7.5]/[7.6]
  ("contested provinces" rather than individual units); the invader stays in
  it (``BattleReport.stayed_side`` says who regrouped, for ``_LStays``).
  (Before, only a loser that had lost *every* column left, and any other
  result was contested.)
- ~~The exploration-advantage special factor, fanaticism, and the
  desert-without-camels penalty are NOT wired in here~~ **fanaticism and
  desert-without-camels are wired in, as of Phase 35** -- see
  `_build_battle_units`'s docstring. **Exploration-advantage stays
  unwired**, and not for lack of trying: `models/game_state.py
  ProvinceState.explored_percent` is a single value per province, not
  per-kingdom, so there's no data anywhere in this project to compute a
  meaningful "own side's exploration vs. the enemy's" comparison for the
  same province -- a structural data-model gap, not a guess avoided.
  Fixing it would mean redesigning how every Explore/Move-triggered
  partial-exploration write updates state (`turn/move_execution.py`,
  `turn/plan_dispatch.py`'s own EXPLORE branch), out of scope here.
  ~~Tactical/Naval-ability~~ **is** wired in, as of Phase 30 (see
  `combat_ability_level` above). Strength here is race + terrain +
  quality + defender bonus + Tactical/Naval ability + fanaticism +
  desert-without-camels only.
- ~~The nemesis penalty is NOT applied~~ **fixed in Phase 33**: it
  depends on which specific unit ends up paired against which in a
  column, and that pairing only exists *inside* `resolve_battle` (after
  line-up) -- so it's applied there, not here, by
  `turn/battle_line.py apply_nemesis_penalties` right after line-up,
  before this module's `compute_effective_strength` output is used any
  further (luck, column contests, and whatever `BattleUnit`s a caller
  like `_apply_pursuit` keeps reading afterward).
- A clean-swept loser's retreat destination always uses
  ``find_retreat_destination`` (nearest friendly neighboring province),
  even for an attacker forced to retreat -- the more precise "back to the
  province it invaded from, or adjacent to that" rule
  (``retreat.attacker_retreat_candidates``) is used when
  ``attacker_origin`` is supplied, and skipped otherwise. **As of Phase
  409, every real caller supplies it**: ``move_execution.py``,
  ``pursue_execution.py``, and ``fight_multi_attacker_battle()`` already
  did; ``turn_processor.py _dispatch_contested_rebattles()`` was the one
  gap (a forced rebattle for an already-contested province had no
  origin to pass), now closed via ``ProvinceState.contested_from_coord``
  (see that field's own docstring) -- so the wrong-rule fallback is now
  dead code for every path this project drives, kept only as a defensive
  default for a hypothetical future caller that genuinely doesn't know
  the origin. **Phase 912 closes what was left "unresolved" above --
  it was a validity bug, not really an unsourced tie-break**: this
  project used to always pick the origin itself
  (``attacker_retreat_candidates(...)[0]``) with no check at all,
  which (1) could hand the army straight to an enemy if a third
  Kingdom had captured the origin province earlier the same turn, and
  (2) could pick ``province_coord`` itself -- the very battlefield the
  army is fleeing -- since it's structurally always one of the origin's
  own neighbors (they're adjacent by definition, having just marched
  from one to the other). ``retreat.select_attacker_retreat_destination``
  now filters every origin-or-adjacent candidate against the same real
  ``friendly_provinces`` set (minus ``province_coord``) the
  ``attacker_origin is None`` branch already used, falling back to
  ``find_retreat_destination`` only if none of them qualify. The
  rulebook still names no "best" candidate among several *equally
  valid* ones, and this still doesn't invent one -- it only stops an
  invalid one from ever being picked. **Whales are
  the one exception** (Phase 37): "When fighting in any terrain other
  than Sea, they have zero strength [``compute_effective_strength``'s
  own early-return]. However, if they lose a battle in such terrain,
  they can retreat into a Sea hex automatically without fear of being
  destroyed" -- a clean-swept Whale army in a non-Sea battle always
  retreats to the nearest adjacent Sea province (``_whale_sea_retreat_
  destination``, any ownership, not just friendly), bypassing both
  ``loser_retreats`` and the outright-destroy branch entirely. Two
  documented edge cases, not silently guessed around: if no adjacent
  province is Sea terrain at all, `_retreat_or_disband` falls back to
  its ordinary quality-based disband/mercenary rule (the rulebook's
  guarantee can't be literally honored by this project's map data); and
  Pursuit isn't exempted -- a retreating Whale can still be caught and
  destroyed by ``_apply_pursuit`` before reaching this branch at all,
  since the rulebook's guarantee is specifically about the *ordinary,
  no-retreat-destination* disband path, not about the separate [7.3]
  pursuit mechanic.
- **Fleets are a second, separate exception** (Phase 38, [7.2]):
  "Fleets fighting on land provinces would generally be reduced to
  Depleted status instead of being eliminated" -- unlike Whales, no
  forced retreat, just quality forced to ``DEPLETED`` *in place* instead
  of removal. Only the two branches that actually remove an army from
  ``state`` needed intercepting (``_fleet_avoids_elimination``): the
  outright "clean-swept, `loser_retreats=False`" destroy, and
  ``_retreat_or_disband``'s "no retreat destination, GREEN/DEPLETED"
  disband (now takes an ``avoid_elimination`` flag). A successful
  ordinary retreat already avoids elimination on its own, and becoming a
  mercenary already isn't elimination either, so neither needed
  changing. Same non-extension to Pursuit as Whales, for the same reason.
- **Whether a losing side even attempts to retreat vs. fights on** is a
  rulebook decision with no formula (capital status, wealth, retreat path,
  etc. -- see `turn/retreat.py`); exposed here as ``loser_retreats: bool``,
  the caller's call.
- **Every genuine battle death is recorded in ``GameState.battle_graveyard``**
  (Phase 60) -- the sites here that actually kill an army
  (``_apply_pursuit``'s catch-and-destroy, direct destruction and each
  side's own clean-swept elimination) all call ``state.record_battle_death()``
  first, giving Skeletal Army and Bless's corpse-cleanup addendum
  (``turn/cast_execution.py``) something concrete to act on. A Fleet
  forced to ``DEPLETED`` in place, or a demoted-to-mercenary unit, isn't
  a death and isn't recorded. Neither is ``_retreat_or_disband``'s
  no-retreat-destination disband: rulebook [4.21.3] ("Armies 'Paroled
  into population' in a battle are not eligible to become skeletons")
  -- the army leaves play but leaves no body behind.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from ak_engine.models.advanced_ability import AdvancedAbility, advanced_ability_count
from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import (
    MONSTROUS_ARMY_RACE,
    OVERFLIGHT_AIR,
    ArmyType,
    is_overflight_unit,
    overflight_group,
    army_speed,
    SEA_ARMY_TYPES,
)
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Ability, Maneuver
from ak_engine.models.game_state import (
    ArmyState, DiplomaticRelation, GameState, KingdomState, LeaderState, ProvinceState, RaceTitleTally,
)
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.office import Office
from ak_engine.models.race import HUMANOID_RACES, Race
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import MONSTER_SUMMONING_TREASURE, RACE_LEADERSHIP_TREASURE, Treasure
from ak_engine.turn.aftermath import (
    FORMATION_DIVISOR,
    real_quality,
    roll_quality_change,
    set_real_quality,
)
from ak_engine.turn.battle_line import BattleUnit, Column, estimate_win_probability, line_length_for_battle, roll_terrain_line_length_cap
from ak_engine.turn.battle_resolution import BattleResult, resolve_battle
from ak_engine.turn.cast_execution import (
    end_mystic_winds_movement,
    is_illusory_fog_affected_air_unit,
    quality_one_level_down,
)
from ak_engine.turn.challenge_execution import (
    ChallengeCombatOutcome,
    award_combat_cast_experience,
    resolve_challenge_combat,
)
from ak_engine.turn.combat import Quality, direct_destruction_probability
from ak_engine.turn.diplomacy import is_attackable_at
from ak_engine.turn.discovery_effects import (
    arcane_valor_hit_points_bonus,
    effective_skill_level,
    equipped_combat_weapon,
    holds_bow_of_elven_kings,
)
from ak_engine.turn.druidic_monster_aid import DruidicMonsterAssistance, find_druidic_monster_assistance
from ak_engine.turn.duel import Commander, apply_duel_demoralization, provincial_garrison_commander, select_supreme_commander
from ak_engine.turn.encounter import (
    CHARACTER_HIT_POINTS,
    Combatant,
    archery_free_attack_bonus,
    loot_defeated_leader,
    bow_of_elven_kings_archery_damage_bonus,
    bow_of_elven_kings_archery_hit_bonus,
    weapon_defensive_hit_multiplier,
    melee_mastery_damage_bonus,
    combine_melee_hit_multipliers,
    melee_mastery_offensive_hit_multiplier,
    resolve_refusal_to_meet,
    weapon_grants_auto_invisibility,
    weapon_melee_damage_bonus,
    weapon_offensive_hit_multiplier,
)
from ak_engine.turn.command_experience import award_battle_command_experience
from ak_engine.turn.experience import add_experience, record_experience
from ak_engine.turn.initiative import character_initiative
from ak_engine.turn.leader_queries import find_king_of_kingdom
from ak_engine.turn.merit_points import battle_quality_points
from ak_engine.turn.movement import MapBounds, neighbors
from ak_engine.turn.multiple_contingents import Attacker, group_attackers_into_battles, is_march_immune_party
from ak_engine.turn.office_holder import cached_office_holder_leader_id, resolve_office_holder
from ak_engine.turn.phase_battles import armies_out_of_battle, current_phase_battles
from ak_engine.turn.pursuit import resolve_pursuit
from ak_engine.turn.race_titles import RACE_TITLE_OFFICE
from ak_engine.turn.retreat import attacker_retreat_candidates, find_retreat_destination, retreat_candidates
from ak_engine.turn.sea_transport import (
    apply_battle_carrier_destruction,
    board_army,
    can_board,
    cargo_aboard,
    disembark_army,
)
from ak_engine.turn.search_decode import SearchTactic
from ak_engine.turn.stay_decision import StayInputs, loser_stays, stay_threshold
from ak_engine.turn.sep_decode import sep_accepts_challenge, sep_is_aggressive
from ak_engine.turn.army_race import derive_army_race, freeze_army_race
from ak_engine.turn.strength import (
    NON_KINGDOM_EXPLORED_PERCENT,
    PHANTASMAL_ARMIES_BONUS_PER_LEVEL,
    compute_druidic_shortfall,
    compute_effective_strength,
    quality_modifier_delta,
    roll_dinosaurs_strength,
    elephants_battle_compression,
    roll_elephants_strength,
    roll_fanaticism,
    roll_title_fanaticism,
)

# Observation Balloons (Discovery.txt, Phase 270): "army strength is
# increased by only 5% per skill level" by Phantasmal Armies, instead of
# the base 15%, when the opposing Kingdom in a battle owns the
# Discovery -- see _build_battle_units's own Phase 270 addendum.
OBSERVATION_BALLOONS_PHANTASMAL_ARMIES_BONUS_PER_LEVEL = 0.05


@dataclass(slots=True, frozen=True)
class QualityChange:
    """An army's ``Quality`` before and after one battle-triggered change
    (``turn/aftermath.py roll_quality_change()``, or a direct DEPLETED
    demotion on avoiding elimination). ``old``/``new`` together are what
    ``report/turn_report.py describe_quality_changes()`` needs to pick
    between HostAK/TP/PROSE/DECQ.X (``new`` worse than ``old``) and
    INCQ.X (``new`` better) -- a bare post-change ``Quality`` value alone
    can't tell those apart once the mutation has already happened.
    """

    old: Quality
    new: Quality


@dataclass(slots=True)
class BattleReport:
    battle_result: BattleResult
    conquered: bool
    destroyed_army_ids: list[int] = field(default_factory=list)
    retreated_army_ids: list[int] = field(default_factory=list)
    disbanded_army_ids: list[int] = field(default_factory=list)
    mercenary_army_ids: list[int] = field(default_factory=list)
    # Rulebook ([8], Trolls): "If they die in battle they may regenerate...they are reduced one rank and become
    # mercenaries." The Troll armies this battle destroyed that came back (AK.EXE 0x41B89: the same call that destroys an
    # army makes a non-mercenary, non-skeletal Troll army above Green a mercenary band one rank lower and raises the flag
    # of SAY.PAS ``_TrReg``). They are put back into ``state`` when the battle is over.
    regenerated_troll_armies: list[ArmyState] = field(default_factory=list)
    # (Werebeast army id, bitten army id), in order: told by SAY.PAS `_BBite` ("... bit the 334th Bowmen, and they will
    # become werebeasts at the end of the year!").
    werebeast_bites: list[tuple[int, int]] = field(default_factory=list)
    pursuit_destroyed_army_ids: list[int] = field(default_factory=list)
    # Every pursuit that caught its target, in order: (pursuer army id, pursued army id, whether it was destroyed). The
    # others "were beaten off by" the rearguard (SAY.PAS `_BPFail`).
    pursuit_outcomes: list[tuple[int, int, bool]] = field(default_factory=list)
    # The summoned monster armies that were asked to join a side's commander (a Dragon/Eagle/Whale item): ("attacker" or
    # "defender", army id, whether it defected to him) -- the others "stayed loyal to their brethren".
    monster_defections: list[tuple[str, int, bool]] = field(default_factory=list)
    # The loser that regrouped and stayed to contest the province ("attacker"/"defender") instead of retreating
    # ([7.5], SAY.PAS `_LStays`); None when the loser left (or the battle was a tie).
    stayed_side: str | None = None
    # For the GM's log: how the loser's "stay or retreat" decision came out ("the defender could stay if the winners'
    # strength / its remaining strength is under the threshold: 17.50 / 3.50 = 5.00 vs 2.31 -> retreats").
    stay_decision_note: str = ""
    # The defenders lost and would have stayed, but the attackers had no leader left (their commander was killed in the
    # duel with no other leader of his side there, or the Valhalla hero who led them is gone): the attackers, though
    # victorious, turned back ("The leaderless attacking armies turned back", SAY.PAS ``_LNLRet``).
    leaderless_attackers_turned_back: bool = False
    quality_changes: dict[int, QualityChange] = field(default_factory=dict)
    # For a forced rebattle of a contested province (told in no leader's letter): the phase whose story it follows, i.e. the one
    # before the phase it was fought at the start of -- so the King's report tells it where it happened, not at the very end.
    rebattle_after_phase: int | None = None
    attacker_commander_leader_id: int | None = None
    defender_commander_leader_id: int | None = None
    duel_loser_side: str | None = None  # "attacker" / "defender" / None if no duel occurred
    # Phase 739: True only when the loser's own duel-ending Special
    # Encounter Plan led with Maneuver.FLEE (`_maybe_fight_duel()`'s own
    # dedicated branch) -- a real, structurally distinct "the commander
    # fled" outcome from an ordinary lost duel (the probability-estimate
    # roll, or a real-combat defeat via `use_real_duel_combat`), both of
    # which leave this `False`. `report/turn_report.py describe_battle()`
    # uses this to pick between `_ADishK` ("died") and `_ADishF` ("fled/
    # was cowardly") -- that composer's own docstring already states no
    # source distinguishes the two narrations, "the caller decides"; this
    # is that decision, grounded in the one real structural signal this
    # project actually has for it, not an arbitrary pick.
    duel_loser_fled: bool = False
    # "succeeded" / "failed": a Cowardly commander's excuse for refusing the duel (see _DuelOutcome.bluff).
    duel_bluff: str | None = None
    # Who volunteered the challenge, the personal combat as it was fought, the skill/aptitude rises it earned and
    # what the winner took from the slain (see ``_DuelOutcome``) -- for the report's account of the duel.
    duel_challenger_side: str | None = None
    duel_combat: ChallengeCombatOutcome | None = None
    duel_experience: list[tuple[int, Ability, str]] = field(default_factory=list)
    duel_looted_item_ids: list[int] = field(default_factory=list)
    # Phase 231 -- GENERAL INTELLIGENCE REPORT's own raw material
    # (`report/turn_report.py record_battle_world_events()`). Both are
    # already computed locally in `fight_battle()` for its own
    # exploration-advantage lookup (`province_coord`/`defender_kingdom_id`
    # = `province.owner_kingdom_id` *before* any conquest this battle
    # causes) and its own parameter (`attacker_kingdom_id`) -- stored
    # here rather than re-derived, since a caller several layers away
    # (turn_report.py) has no other way to recover which two kingdoms
    # fought or where.
    province_coord: HexCoord | None = None
    attacker_kingdom_id: int | None = None
    defender_kingdom_id: int | None = None
    # Every Kingdom with armies on each side ([7.8]/[8.1]: allies fight together): all of them are told the battle.
    attacker_kingdom_ids: tuple[int, ...] = ()
    defender_kingdom_ids: tuple[int, ...] = ()
    # Phase 649 -- SAY.PAS `_BLList`'s own per-side leader roster (BATLDR.X):
    # every distinct leader who commands at least one army actually
    # fighting on that side, sorted by leader_id (the real tent-assignment
    # order this project can't reconstruct -- see `fight_battle()`'s own
    # Phase 649 note). Includes the side's own Supreme Commander -- no
    # separate handling needed, they're just one more commanding leader.
    # Empty for the instant-conquest shortcut (no real battle fought).
    attacker_commanding_leader_ids: list[int] = field(default_factory=list)
    defender_commanding_leader_ids: list[int] = field(default_factory=list)
    # Phase 657 -- SAY.PAS `_BMonst`'s own MCOME.X/MFIGHT.X pair: a
    # Druidic side's own assisting Feature monster(s), keyed by which
    # battle column each one joined (turn/druidic_monster_aid.py
    # find_druidic_monster_assistance()). Empty for a non-Druidic battle
    # or the instant-conquest shortcut (no real battle fought).
    attacker_monster_assistance: dict[int, DruidicMonsterAssistance] = field(default_factory=dict)
    defender_monster_assistance: dict[int, DruidicMonsterAssistance] = field(default_factory=dict)
    # Phase 658 -- SAY.PAS `_BLList`'s other half: a leader present at
    # the battle province but commanding none of that side's own
    # fighting armies (`"< was there, leading no armies."`). Sorted by
    # leader_id, the same unsourced-but-reasonable tie-break the
    # commanding roster above already uses.
    attacker_present_leader_ids: list[int] = field(default_factory=list)
    defender_present_leader_ids: list[int] = field(default_factory=list)
    # Phase 711 -- `report/turn_report.py describe_battle()`'s own
    # `destination_names` parameter needs each retreating army's real
    # destination province -- `_retreat_or_disband()` already computes
    # it (to actually move the army) but used to discard it right after.
    # Keyed by `army_id`, only ever populated for ids also present in
    # `retreated_army_ids`.
    retreat_destination_coord: dict[int, HexCoord] = field(default_factory=dict)
    # The commanders who retreated (with their armies, or alone when no army of theirs could
    # follow) and where to -- `leaders_retreated_alone` is the subset that went without armies.
    leader_retreat_destination_coord: dict[int, HexCoord] = field(default_factory=dict)
    leaders_retreated_alone: list[int] = field(default_factory=list)
    # Phase 712 -- SAY.PAS `_BTac`'s own real input (TACTICS.X2,
    # `report/turn_report.py render_tactical_comparison()`, already
    # sourced and render-tested since Phase 109 but never carried onto
    # this report). Already computed locally in `fight_battle()` as
    # `attacker_ability_level`/`defender_ability_level` for its own
    # `resolve_battle()` call -- stored here rather than re-derived.
    attacker_tactical_ability: int = 0
    defender_tactical_ability: int = 0
    # Phase 852 -- SAY.PAS `_BHome`'s own real trigger: rulebook [6.3]'s
    # "+1 if in home province" quality bonus (already applied per-army in
    # `_build_battle_units()` via `is_home_province`, see that function's
    # own docstring) has never been narrated. Every distinct commanding
    # leader (a subset of `attacker_commanding_leader_ids`/`defender_
    # commanding_leader_ids` above) whose own army's Kingdom calls this
    # battle's province home, computed here from `attacker_armies`/
    # `defender_armies` -- the same raw, pre-battle army lists
    # `attacker_commanding_leader_ids` is itself derived from -- rather
    # than re-deriving it from `state.armies` at report time, since a
    # home-province-boosted army that's destroyed in this very battle
    # would otherwise vanish from `state.armies` before the report ever
    # reads it (the same "compute now, don't re-derive from state.armies
    # later" lesson `retreat_destination_coord` above already applies).
    attacker_home_province_leader_ids: list[int] = field(default_factory=list)
    defender_home_province_leader_ids: list[int] = field(default_factory=list)
    # Phase 895 -- SAY.PAS `Check_BFace`'s own `_ARFan` branch (`RACE.X2`,
    # `models/race.py RACE_FANATICISM_TITLE`): every army that actually
    # rolled a *successful* race-loyalty-title fanaticism check (`turn/
    # strength.py roll_title_fanaticism()`, Phase 390) this battle, as
    # `(army_id, race, title_holder_leader_id)` -- recorded at the moment
    # of the roll in `_build_battle_units()`, not re-derived later, since
    # the army can be destroyed in this very battle before any report
    # ever reads `state.armies` again (the same lesson `attacker_home_
    # province_leader_ids` above already applies). Empty whenever
    # `apply_fanaticism` is off or no title-race match ever rolled.
    attacker_race_fanatic_units: tuple[tuple[int, Race, int], ...] = ()
    defender_race_fanatic_units: tuple[tuple[int, Race, int], ...] = ()


def _summoned_wild_explored_percent(side_explored_percent: int, explored_by_kingdom: Mapping[int, int] | None) -> int:
    """A wild army called to a battle by a summoning item gets no exploration bonus, unlike the other armies of no
    Kingdom (user ruling 2026-12-26); only an Admiral / Druid King commander's 100% for the whole side reaches it."""

    return side_explored_percent if explored_by_kingdom is None else 0


def _army_explored_percent(
    army: ArmyState, side_explored_percent: int, explored_by_kingdom: Mapping[int, int] | None
) -> int:
    """How much of the province counts as explored for ``army``: 100 for an army of no Kingdom, else its own Kingdom's
    percentage (``explored_by_kingdom``), or the whole side's figure when there is none to read (a supreme commander who
    is Admiral / Druid King gives it to the whole side)."""

    if army.kingdom_id is None:
        return NON_KINGDOM_EXPLORED_PERCENT
    if explored_by_kingdom is None:
        return side_explored_percent
    return explored_by_kingdom.get(army.kingdom_id, 0)


def _build_battle_units(
    armies: list[ArmyState],
    state: GameState,
    *,
    is_defender: bool,
    terrain,
    province_coord: HexCoord,
    rng: random.Random,
    combat_ability_level: int = 0,
    combat_ability_mastery_bonus: float = 0.0,
    apply_fanaticism: bool = False,
    own_explored_percent: int = 0,
    explored_by_kingdom: Mapping[int, int] | None = None,
    opponent_kingdom_ids: frozenset[int] = frozenset(),
    is_island: bool = False,
    illusory_terrain: Terrain | None = None,
    illusory_terrain_enhanced: bool = False,
    duellist_side: bool = False,
    alignment_king_office: Office | None = None,
    explorer_find_water: bool = False,
    race_fanatic_units: list[tuple[int, Race, int]] | None = None,
    camel_corps_armies: list[ArmyState] | None = None,
    skeletal_fervour: bool = False,
    summoned_wild: bool = False,
) -> list[BattleUnit]:
    """Build BattleUnits for one side of a battle at ``province_coord``.

    "Home province" is judged against ``province_coord`` -- the province
    the battle is actually happening in -- not ``army.location``. Before a
    Move that triggers a battle completes, an attacking army's
    ``location`` is still its *origin*, not the contested province, so
    comparing against ``army.location`` would ask the wrong question.

    ``combat_ability_level`` (Phase 30) is this side's Supreme Commander's
    Tactical (or Naval, in Sea provinces) skill level -- rulebook [6.3]:
    "+20%/level", applied to every unit on the side, not just the
    commander's own led units (see ``fight_battle``'s docstring for why).

    ``combat_ability_mastery_bonus`` (Phase 512): the same Supreme
    Commander's flat Tactical/Naval Mastery Advanced Ability bonus (see
    ``_mastery_bonus_for``), applied alongside ``combat_ability_level``
    via ``turn/strength.py compute_effective_strength()``'s own
    parameter of the same name. Defaults to 0.0 (no change) for every
    pre-Phase-512 caller.

    **Exploration advantage** (Phase 69, real formula Phase 507):
    ``own_explored_percent`` is a single side-level value (not
    per-army), computed once by ``fight_battle`` and applied uniformly
    to every unit on this side via ``turn/strength.py
    exploration_advantage_multiplier`` -- see ``fight_battle``'s own
    docstring for exactly which kingdom's ``ProvinceState.
    explored_percent_by_kingdom`` entry each side reads. Defaults to 0
    (no advantage) for any caller that doesn't pass it. No longer takes
    the opposing side's own value (Phase 507 -- the real formula reads
    each side's own accumulated knowledge only, never a relative gap).

    **Desert without camels** (Phase 35): "In a desert battle, one camel
    unit should be present (it sees double duty as a supply train.) If
    not, all armies have their quality reduced by 1 level." -- checked
    once per side (not per unit): if the battle is in a Desert province
    and this side's ``armies`` include no ``ArmyType.CAMEL_CORPS``, every
    unit on the side gets the penalty, including any Elephants (the
    rulebook names "Camels" specifically here, not the broader "Beasts"
    grouping used for the nemesis table -- a confident reading, not a
    guess). Fully deterministic, no ``rng`` involved.

    ``camel_corps_armies`` (Phase 1043 bug fix, default ``None`` ->
    falls back to ``armies`` itself, unchanged for every pre-existing
    caller): lets a caller building units for only *part* of a side
    (``_apply_monster_summoning_aid``'s own nested call for a single
    player-led aiding army) still check the above rule against the
    side's real, full committed army list instead of the narrow
    ``armies`` list this one call happens to be building units from --
    see that function's own Phase 1043 addendum for the real bug this
    closes.

    **Find Water** (Advanced Ability, Phase 511 -- ``explorer_find_
    water``): quoted directly from ``models/advanced_ability.py
    ADVANCED_ABILITY_DESCRIPTION[EXPLORER_FIND_WATER]``: "If the
    Explorer is present at a battle, no units fighting with his side
    will suffer from thirst and penalties in a Desert province." This
    project has no separate "thirst" state -- the one Desert-province
    penalty this engine models is exactly the Desert-without-camels
    quality downgrade above, so Find Water is read as suppressing that
    same, already-real mechanic for this side, not a second unmodeled
    one. Resolved once by ``fight_battle()`` (any leader physically
    present at the battle province who belongs to this side and holds
    the Advanced Ability -- not necessarily the Supreme Commander, since
    the rulebook says "present," not "commanding") and passed through
    the same side-level-boolean convention as ``is_island``/
    ``duellist_side`` above.

    **Fanaticism** (Phase 35, ``apply_fanaticism``): "An army fighting
    for a Divine/Good/Evil kingdom has a 50%/40%/25% chance of becoming
    fanatical" -- rolled once per army via ``turn/strength.py
    roll_fanaticism(kingdom.alignment, rng)``. This function's own
    default stays ``False`` (unlike ``combat_ability_level``, there's no
    data-absence condition that keeps this naturally silent, since every
    ``KingdomState`` always has a concrete, often-nonzero-chance
    ``Alignment``) -- but **Phase 744 wires ``apply_fanaticism=True`` at
    every real production battle call site** (``turn/turn_processor.py``'s
    own forced-rebattle and multi-attacker-LMOVE dispatch, ``turn/
    move_execution.py execute_move()``, ``turn/pursue_execution.py
    execute_pursue()``), so real Fanaticism now applies in every turn
    this engine actually processes. Only *direct*, unit-level callers of
    this function (or ``fight_multi_attacker_battle()``/``_build_battle_
    units()``) -- i.e. tests exercising this function in isolation, not
    through the real dispatch path -- still get the quiet ``False``
    default, unaffected. Measured empirically at Phase 744: flipping the
    4 production call sites broke exactly 6 of 6335 existing tests (5
    needed 2 new leading scripted-RNG values per single-army-per-side
    fixture; 1 needed a reseeded ``random.Random`` since both kingdoms
    in that fixture are ``Alignment.GOOD`` and the roll is now a real,
    live coin-flip there) -- a materially smaller blast radius than this
    note originally feared.

    **Title-based fanaticism** (Phase 390, same ``apply_fanaticism`` opt-in,
    now also real in production as of Phase 744):
    AKGEN's own confirmed ``battle_engine.special_events`` rows for
    "Savior of Humankind"/"First Elder of Elvenkind"/"King Under the
    Mountain"/"Khan of the Orcish Hordes" (20%/35%/40%/45%) and the
    seven racial-monster titles Dragon/Eagle/Whale/Merman/Ent/Troll/
    Werebeast (50%, one shared row) -- a *directly led* army (``army.
    commanded_by`` not ``None``) whose own race (``kingdom.race``, the
    same "army's own race" this docstring's own Druidic-ability section
    already uses) matches a title its commander *currently holds*
    (``turn/office_holder.py resolve_office_holder``, resolved once per
    relevant office and cached for this call, not re-derived per unit)
    gets an independent, additive chance to be fanatical via
    ``turn/strength.py roll_title_fanaticism``. Only rolled when the
    alignment-based check above didn't already succeed (both fold into
    the same ``is_fanatical`` -- one real strength bonus, two independent
    ways to earn it) and only when a real title-race match exists, so a
    caller with no matching King/Lord anywhere doesn't pay a new
    ``rng.random()`` draw for this either. **Deliberately NOT modeled
    this phase**: the "supreme alignment title" and "Captain of the
    Imperial Musketeers" rows are unit *selection* ("one eligible random
    front-line unit"), not a per-unit percentage roll -- this function
    runs before battle-line assignment even exists, so there's no
    "front line" yet to select from; a real follow-up needs to run after
    ``assign_battle_lines`` instead, in ``turn/battle_resolution.py``,
    not here. **Phase 471 closes the "Captain of the Imperial
    Musketeers" (Duellist) half of this gap** -- see this function's own
    Phase 471 addendum below and ``turn/battle_resolution.py``'s own for
    the real front-line selection. The "supreme alignment title" row
    stays unmodeled: it's sourced from a different catalog
    (``battle_engine.special_events``, not ``AKGEN_reverse_engineering_
    report (2).md``, the report this project is currently working
    through) and names a title this project hasn't otherwise identified
    yet -- a separate, still-open follow-up.

    **``race_fanatic_units`` (Phase 895)**: an optional caller-supplied
    list, appended to (never read) each time the title-based roll above
    actually *succeeds* -- ``(army.army_id, kingdom.race, army.
    commanded_by)``. ``fight_battle()`` uses this to populate
    ``BattleReport.attacker_race_fanatic_units``/``defender_race_
    fanatic_units`` so ``report/turn_report.py``'s own ``RACE_
    FANATICISM_TITLE`` (``models/race.py``, real ``RACE.X2`` text sourced
    since Phase 100, never called from anywhere until now) can finally
    narrate it. ``None`` (the default, every pre-Phase-895 caller) simply
    skips the append -- no behavior change to the roll itself.

    **Druidic ability** (Phase 41, rulebook [4.32]): a *led* army
    (``commanded_by`` is not ``None``) whose commander leads a race
    other than his own (both derived the same documented way as
    everywhere else in this project -- via each leader's own
    ``kingdom_id`` -> ``KingdomState.race``, since no per-character race
    is tracked) suffers a quality shortfall per ``turn/strength.py
    compute_druidic_shortfall``/``DRUID_TABLE`` if the commander's
    Druidic skill (``LeaderState.skills``, 0 if unrecorded) falls short
    of what the Druid Table requires for that race. Fully deterministic,
    no ``rng`` involved -- and structurally a no-op for same-kingdom
    commanding (the overwhelmingly common case), since a leader's own
    race always equals his own army's race unless the two came from
    *different* kingdoms (only reachable via Pick_Up attaching a
    co-located army regardless of ownership, or an army's owning
    kingdom changing after Leave/Disband).

    **Unled armies (under the garrison commander)** (Phase 42, same
    rulebook section): *"If a unit is under the garrison commander of a
    province, and is of a different race than the King, then the King's
    druidic ability is used"* -- ``king_druidic_shortfall_for`` resolves
    *which* King via ``province_coord``'s own ``ProvinceState.
    owner_kingdom_id`` (not necessarily the unled army's own
    ``kingdom_id`` -- an allied army defending alongside the owner's
    garrison is still judged against the *owning* kingdom's King, per
    the rulebook's literal wording), then finds that kingdom's King
    among ``state.leaders`` via the same ``is_king`` flag Phase 40 added
    for exactly this. No owning kingdom, or no King identified for it
    (an edge case this project's data can't always resolve, e.g. a
    captured province with no surviving King), falls back to 0 -- no
    penalty, not a guessed one. This closes the "held back" gap; unlike
    Phase 34's Duel garrison-commander fallback (which really has no
    ability data to draw on), an unled army's Druidic exposure runs
    through its province's King, not the garrison commander itself.

    **Illusory Fog** (Phase 207 addendum, wired Phase 249): looked up
    once per side via ``state.provinces.get(province_coord).
    illusory_fog_active`` (``False`` if the province is unknown), then
    combined per-army with ``turn/cast_execution.py is_illusory_fog_
    affected_air_unit(army.army_type, mystic_winds_active)`` --
    ``mystic_winds_active`` resolved by ``mystic_winds_active_for()``,
    the same "derive from the commanding leader, ``False`` for an unled
    army" pattern ``_phantasmal_armies_level_for()`` already
    established. Fully deterministic, no ``rng`` involved. Made public
    (Phase 651, dropped its own leading underscore) once ``turn/move_
    execution.py`` needed the identical derivation for the movement-
    surcharge half of the same spell.

    **Osteopathic Germ Warfare / Observation Balloons** (Discovery.txt,
    Phase 270): two anti-spell ward Discoveries whose own effect only
    applies *in battle, against the opposing side* -- not at Cast time,
    unlike every other anti-spell Discovery this project models (see
    ``turn/cast_execution.py``'s own Phase 270 addendum). ``opponent_
    kingdom_ids`` (the *other* side's own distinct ``kingdom_id`` set,
    resolved once by ``fight_battle()`` from its own ``attacker_armies``/
    ``defender_armies``) lets this function check, per army: Osteopathic
    Germ Warfare reduces a Skeletal Army unit (``ArmyState.is_skeletal``)
    by one quality level (``turn/cast_execution.py quality_one_level_
    down()``) before strength is computed, if any opposing Kingdom owns
    it; Observation Balloons reduces Phantasmal Armies' own strength
    bonus from 15% to 5% per level (``turn/strength.py
    phantasmal_armies_multiplier``'s own ``bonus_per_level`` override),
    same opposing-Kingdom check. Both default to inert (empty
    ``opponent_kingdom_ids``) for every pre-Phase-270 caller.

    **Crystal of True Seeing** (``AKGEN_reverse_engineering_report
    (4).md`` SS8 point 3, Phase 532): a third, item-driven (not
    Discovery-driven) halving of Phantasmal Armies' own strength bonus,
    checked per-leader rather than per-Kingdom -- any leader on the
    opposing side holding ``Treasure.AMULET_ANTI_ILLUSION`` halves
    whichever ``phantasmal_armies_bonus_per_level`` rate the Balloons
    check above already selected. Stacks with Balloons multiplicatively
    (15% -> 5% -> 2.5%).

    **Phase 897 (real gap closed) -- Detect Illusions Talent's own
    identical second clause.** ``models/advanced_ability.py ADVANCED_
    ABILITY_DESCRIPTION[DETECT_ILLUSIONS_TALENT]``: "...Also, the
    Phantasmal Armies spell has only half its normal effect when the
    Illusionist is present at a battle on the opposite side." -- the
    exact same real-world halving as the Crystal's own clause above,
    word-for-word ("...has only half its normal effect when [holder] is
    present at a battle on the opposite side"), for a fourth-magic-
    college Advanced Ability instead of a Treasure. Checked the same
    "any leader of the opposing Kingdom" way as ``opponent_owns_
    crystal_of_true_seeing`` (not literal per-battle presence -- the
    Crystal's own clause uses the identical "present at a battle"
    wording and already gets this same simplified, kingdom-wide
    treatment, so applying it here too is consistency with an existing
    precedent, not a new one). Stacks multiplicatively with both
    Balloons and the Crystal, same "no sourced combined formula, halve
    whichever rate is currently active" convention Phase 532/807 already
    established and confirmed for the other two.

    **Phase 807 addendum -- closes backlog item #15 as a confirmed
    project decision, not a guess.** No source ever states a combined
    formula for Balloons ("army strength is increased by only 5% per
    level... instead of the base 15%") and the Crystal ("the Illusory
    Armies spell has only half its normal effect") applying together --
    "normal" is genuinely ambiguous once Balloons has already redefined
    the active rate. Asked the user directly (same "no source, ask
    directly" convention as ``feedback_ask_user_for_unconfirmed_wire_
    formats``): **confirmed to keep the sequential-application reading
    above** (whichever rate is currently active gets halved by the
    Crystal, regardless of whether Balloons already changed it from the
    15% baseline) over the alternative (the Crystal always halves the
    true 15% baseline independently, with only the more severe of the
    two reductions applying, non-stacking). No code change needed --
    this addendum records the decision so the item isn't revisited as
    "still unresolved."

    **Island provinces** (Phase 282, ``is_island``): resolved once by
    ``fight_battle()`` from ``ProvinceState.is_island`` and passed
    straight through to ``turn/strength.py compute_effective_strength()``
    for every unit on this side -- see that function's own docstring for
    the land/Sea blend it runs. Defaults to ``False``, unaffected, for
    every pre-Phase-282 caller.

    **Illusory Terrain** (Phase 724, ``illusory_terrain``): resolved
    once by ``fight_battle()`` from ``ProvinceState.illusory_terrain``
    the same way, right alongside ``is_island``, and passed straight
    through to ``compute_effective_strength()``'s own parameter of the
    same name -- see that function's docstring for the real/illusory
    blend it runs. Defaults to ``None``, unaffected, for every pre-
    Phase-724 caller.

    **Crystal of True Seeing's own Illusory Terrain immunity** (Phase
    773, ``models/treasure.py TREASURE_DESCRIPTION[AMULET_ANTI_
    ILLUSION]``): "The possessor of the Crystal is unaffected by the
    spells of ... Illusory Terrain" -- the mirror-image scope of
    ``opponent_owns_crystal_of_true_seeing`` just below (that one asks
    whether the *opponent* holds it, for Illusory Armies' own halving;
    this one asks whether *this side* holds it, since the text protects
    the holder's own side from being fooled by the illusion, not the
    opponent's). Resolved once per side-build-call, the same "any
    leader whose kingdom_id matches, present or not, mirroring the
    already-shipped Illusory-Armies precedent's own scope" convention
    -- see ``own_side_owns_crystal_of_true_seeing`` below. When a match
    is found, ``illusory_terrain`` is overridden to ``None`` for every
    unit on this side, so they fight at the real terrain's own strength
    only, with no illusory blend at all. Deliberately scoped no wider
    than the sibling Illusory-Armies clause already is: `_apply_
    pursuit()`'s own retreating-army strength and `turn/army_quality.py`'s
    peacetime "Modified Quality" display are both untouched, matching
    that clause's own existing boundary rather than widening past it.

    **Duellist / "Captain of the Musketeers"** (Phase 471, AKGEN_reverse_
    engineering_report (2).md SS17.7, ``duellist_side``): "Quando il
    titolare è comandante supremo in battaglia, una sua unità casuale
    della prima linea riceve l'assistenza degli Imperial Musketeers e
    combatte come fanatica" -- ``fight_battle()`` resolves once, before
    calling this function for either side, whether that side's own
    ``Commander.leader_id`` (already selected, per this function's own
    docstring intro) currently holds ``Office.DUELLIST`` (``turn/
    office_holder.py resolve_office_holder``), and passes the result as
    ``duellist_side``. When ``True``, every unit built for this side gets
    its own ``BattleUnit.duellist_bonus_if_selected`` set to the exact
    strength delta it would gain from being fanatic -- computed by
    calling ``compute_effective_strength()`` a second time with
    ``is_fanatical`` forced ``True`` and diffing against the value
    already computed above (naturally ``0.0``, not double-counted, for a
    unit that was already fanatical via the alignment/title rolls above
    -- forcing ``True`` on an already-``True`` value changes nothing,
    which is exactly SS17.7's own "non si accumulano più incrementi di
    qualità sulla stessa concessione" rule, for free). ``False`` (the
    default) leaves every unit's own field at ``None`` -- see that
    field's own docstring in ``turn/battle_line.py`` for why the real
    random *front-line* selection has to happen in ``turn/battle_
    resolution.py`` instead, not here (this function runs before ``assign_
    battle_lines``, so there's no front line yet to draw from -- the same
    structural gap this function's own Phase 390 addendum already flagged
    for exactly this follow-up).

    **The 7 alignment-King titles' own shared fanatic-front-line-unit
    bonus** (Phase 661, ``alignment_king_office``): Divine/Good/Druid/
    Neutral/Pagan/Evil/Undead King (`models/office.py OFFICE_TITLE_
    DESCRIPTION`) all share DUELLIST's own exact real mechanic --
    "when [holder] is the supreme commander at a battle, one [random]
    unit in the front line... become[s] fanatical" -- just naming a
    different in-world group (Thunderbird, Knights Hospitaller, the
    Druids, berserking freedom fighters, the Pagan Clerics, the Black
    Knights, the Circle of Wraiths) per title. ``fight_battle()``
    resolves once, before calling this function for either side, which
    (if any) of these 7 offices that side's own Supreme Commander
    currently holds -- these titles are mutually exclusive per leader
    (``turn/merit_points.py _alignment_king_merit_points()``'s own
    alignment gate means a leader can only ever qualify for the one
    office matching their own Kingdom's Alignment), so a single
    ``Office | None`` is enough, unlike a boolean. When given, every
    unit built for this side gets its own ``BattleUnit.alignment_king_
    bonus_if_selected`` set the same way ``duellist_bonus_if_selected``
    is. **Phase 896 (real bug fix)**: a Supreme Commander holding
    *both* Duellist and an alignment-King title does NOT get two
    independent bonuses -- ``models/office.py OFFICE_TITLE_DESCRIPTION
    [Office.DUELLIST]``'s own real text says plainly "(Note: if < holds
    another Title giving a similar fanatical assist, the Musketeers
    will instead retire to a tavern instead, as they are loathe to
    share the limelight)". ``fight_battle()`` forces ``duellist_side``
    to ``False`` whenever ``alignment_king_office`` resolves for the
    same side, before either is ever passed in here -- so this function
    itself never has to reconcile the two, it just never sees both true
    at once. None of the 7 alignment-King titles' own texts carry a
    matching caveat, so the suppression is one-directional: only
    Duellist ever yields. **Undead King's own real
    "non-skeletal unit" restriction**: a skeletal army never gets this
    bonus even on an eligible Undead King side (stays ``None``) -- the
    *other* 6 titles have no such restriction, so this is checked here
    per-``office``, not baked into the shared computation. ``None``
    (the default) leaves every unit's own field at ``None``, same as
    ``duellist_side=False``.

    **Race-matching legendary leadership item** (Phase 279 originally
    report-only, wired into real combat Phase 285): a *led* army
    (``commanded_by`` is not ``None``) whose commander holds the item
    from ``models/treasure.py RACE_LEADERSHIP_TREASURE`` matching this
    side's own ``kingdom.race`` (Excalibur for Human, etc.) gets a +1
    quality bonus via ``turn/strength.py compute_effective_strength()``'s
    own ``race_item_bonus`` parameter -- the same table and the same
    "commander only, no King-substitution carve-out for an unled army"
    rule ``turn/army_quality.py compute_army_modified_quality()`` already
    established for the ARMIES report's own peacetime display column
    (the user's own rulebook text names only the army's own commanding
    Hero or King). Checked once per unit via ``state.items_held_by()``,
    fully deterministic, no ``rng`` involved.

    **Adapt Tactics to Terrain** (Advanced Ability, Phase 513): quoted
    directly from ``models/advanced_ability.py ADVANCED_ABILITY_
    DESCRIPTION[ADAPT_TACTICS_TO_TERRAIN]``: "When a character directly
    leads a unit at a battle, the effect of adverse terrain is reduced.
    The unit is reduced to 75% of normal strength, instead of 50%." --
    a *per-unit* check (unlike ``combat_ability_mastery_bonus``'s own
    side-wide Supreme-Commander-only resolution above): each army's own
    ``commanded_by`` leader, if any, is checked directly, since the
    rulebook says "a character directly leads a unit," not "the side's
    Supreme Commander." Passed straight through to ``turn/strength.py
    compute_effective_strength()``'s own parameter of the same name.
    """

    desert_without_camels = (
        terrain is Terrain.DESERT
        and not explorer_find_water
        and not any(
            army.army_type is ArmyType.CAMEL_CORPS
            for army in (camel_corps_armies if camel_corps_armies is not None else armies)
        )
    )
    province = state.provinces.get(province_coord)
    illusory_fog_active = province is not None and province.illusory_fog_active

    opponent_owns_osteopathic = any(
        Discovery.OSTEOPATHIC_GERM_WARFARE in state.kingdoms[kid].discoveries for kid in opponent_kingdom_ids
    )
    opponent_owns_balloons = any(
        Discovery.OBSERVATION_BALLOONS in state.kingdoms[kid].discoveries for kid in opponent_kingdom_ids
    )
    # Phase 532: AKGEN_reverse_engineering_report (4).md SS8 point 3 -- a
    # Crystal of True Seeing holder on the opposing side halves the
    # caster's own Phantasmal Armies strength bonus, independent of and
    # stacking with Observation Balloons' own reduction above (no sourced
    # combined formula, so this halves whichever rate already applies --
    # same "no sourced stacking order, pick the plain reading" convention
    # this project already uses elsewhere).
    opponent_owns_crystal_of_true_seeing = any(
        leader.kingdom_id in opponent_kingdom_ids
        and any(item.treasure is Treasure.AMULET_ANTI_ILLUSION for item in state.items_held_by(leader.leader_id))
        for leader in state.leaders.values()
    )
    # Phase 897: Detect Illusions Talent's own identical "half normal
    # effect when present at a battle on the opposite side" clause -- see
    # this function's own Phase 897 docstring addendum.
    opponent_owns_detect_illusions = any(
        leader.kingdom_id in opponent_kingdom_ids and AdvancedAbility.DETECT_ILLUSIONS_TALENT in leader.advanced_abilities
        for leader in state.leaders.values()
    )
    # Phase 773: the mirror-image scope of the check above -- "unaffected
    # by the spells of ... Illusory Terrain" protects the Crystal-
    # holder's own side, not the opponent's. See this function's own
    # Phase 773 docstring addendum.
    own_kingdom_ids = frozenset(army.kingdom_id for army in armies if army.kingdom_id is not None)
    own_side_owns_crystal_of_true_seeing = any(
        leader.kingdom_id in own_kingdom_ids
        and any(item.treasure is Treasure.AMULET_ANTI_ILLUSION for item in state.items_held_by(leader.leader_id))
        for leader in state.leaders.values()
    )
    effective_illusory_terrain = None if own_side_owns_crystal_of_true_seeing else illusory_terrain

    # Phase 390: memoized per office actually queried this call, since
    # resolve_office_holder() re-derives merit points across every
    # leader -- avoids repeating that work for every unit of a large
    # army sharing the same race/title.
    _title_office_holder_cache: dict[Office, int | None] = {}

    def _title_holder_leader_id(office: Office) -> int | None:
        if office not in _title_office_holder_cache:
            holder = resolve_office_holder(state, office)
            _title_office_holder_cache[office] = holder.leader_id if holder is not None else None
        return _title_office_holder_cache[office]

    # Efficiency: every unled army of the same race in this one battle
    # gets the identical King-Druidic-shortfall result (see
    # king_druidic_shortfall_for()'s own docstring) -- shared across
    # this call's own loop instead of re-resolving the King per army.
    king_shortfall_cache: dict[tuple[Race, HexCoord], int] = {}

    units = []
    for army in armies:
        # Bug fix (crash): an unowned mercenary (`army.kingdom_id is
        # None`, picked up and commanded into battle by any leader --
        # `plan_dispatch.py`'s ordinary Pick Up mechanic) has no owning
        # Kingdom to read a race/alignment/home-province from at all --
        # `state.kingdoms[army.kingdom_id]` used to raise `KeyError:
        # None` here unconditionally, the instant such an army ever
        # attacked or defended. Every Kingdom-sourced value below falls
        # back to the same "no data, no bonus/penalty" default this
        # project already uses for an analogous gap (turn/trail_
        # execution.py's own Phase 165 addendum: "an independent Hero
        # genuinely has no kingdom to infer a race from"), rather than
        # guessing: no home province, no national alignment to roll
        # fanaticism from. `army_race` is still knowable when this army's
        # own type has a fixed, intrinsic race regardless of ownership
        # (`MONSTROUS_ARMY_RACE`, the same lookup turn/army_quality.py
        # army_peacetime_strength() already uses for this exact purpose)
        # -- `None` (no race-based bonus at all, never a guessed one;
        # every real use below is a dict `.get()`/`in` check that's
        # already safe with `None`) only for an unowned, non-monstrous
        # army type, where no source says what race it should fight as.
        kingdom = state.kingdoms.get(army.kingdom_id) if army.kingdom_id is not None else None
        army_race = derive_army_race(state, army)
        is_home = kingdom is not None and province_coord == kingdom.home_province
        if army.army_type is ArmyType.ELEPHANTS:
            override = roll_elephants_strength(rng)
        elif army.army_type is ArmyType.DINOSAURS:
            override = roll_dinosaurs_strength(rng)
        else:
            override = None
        # Short-circuited: roll_fanaticism (and its rng.random() call) never
        # runs at all when apply_fanaticism is False -- see docstring.
        # Rulebook (Skeletal Army): "Skeletal Armies controlled by an Undead King are 100% fanatical" (and
        # strength.py: "A Skeletal army fighting under an Undead character will always be fanatical"). Read as: a
        # skeletal army of an Undead-aligned Kingdom led by an Undead-aligned character (both). No dice are rolled for
        # it; the report tells it with the `_BFun` line, not with the alignment hymn (`fanatic_alignment` stays None).
        skeletal_always_fanatical = (
            (apply_fanaticism or skeletal_fervour)
            and army.is_skeletal
            and _skeletal_army_under_undead(state, army, kingdom)
        )
        if skeletal_always_fanatical:
            is_fanatical = roll_fanaticism(Alignment.UNDEAD, rng, always_fanatical=True)
            fanatic_alignment = None
        else:
            is_fanatical = apply_fanaticism and kingdom is not None and roll_fanaticism(kingdom.alignment, rng)
            fanatic_alignment = kingdom.alignment if is_fanatical and kingdom is not None else None
        if apply_fanaticism and not is_fanatical and army.commanded_by is not None:
            # See this function's own Phase 390 addendum: an independent,
            # additive second chance, only rolled (consuming rng) when a
            # real title-race match exists.
            title_office = RACE_TITLE_OFFICE.get(army_race)
            if title_office is not None and _title_holder_leader_id(title_office) == army.commanded_by:
                is_fanatical = roll_title_fanaticism(title_office, rng)
                if is_fanatical and race_fanatic_units is not None:
                    race_fanatic_units.append((army.army_id, army_race, army.commanded_by))
        druidic_shortfall = druidic_shortfall_for(
            army, state, army_race, province_coord, king_shortfall_cache=king_shortfall_cache
        )
        phantasmal_armies_level = _phantasmal_armies_level_for(army, state)
        mystic_winds_active = mystic_winds_active_for(army, state)
        illusory_fog_affected = illusory_fog_active and is_illusory_fog_affected_air_unit(
            army.army_type, mystic_winds_active
        )
        battle_quality = army.quality
        if army.is_skeletal and opponent_owns_osteopathic:
            battle_quality = quality_one_level_down(battle_quality)
        race_item_bonus = race_item_bonus_for(state, army_race, army.commanded_by)
        phantasmal_armies_bonus_per_level = (
            OBSERVATION_BALLOONS_PHANTASMAL_ARMIES_BONUS_PER_LEVEL
            if phantasmal_armies_level > 0 and opponent_owns_balloons
            else PHANTASMAL_ARMIES_BONUS_PER_LEVEL
        )
        if phantasmal_armies_level > 0 and opponent_owns_crystal_of_true_seeing:
            phantasmal_armies_bonus_per_level /= 2
        if phantasmal_armies_level > 0 and opponent_owns_detect_illusions:
            phantasmal_armies_bonus_per_level /= 2
        adapt_tactics_to_terrain = False
        if army.commanded_by is not None:
            commanding_leader = state.leaders.get(army.commanded_by)
            adapt_tactics_to_terrain = (
                commanding_leader is not None
                and AdvancedAbility.ADAPT_TACTICS_TO_TERRAIN in commanding_leader.advanced_abilities
            )
        # Phase 696: AdvancedAbility.DRUIDIC_HORSE_CONTROL -- "cavalry
        # units directly led by the Druid" -- scoped to Light/Heavy
        # Cavalry, mirroring adapt_tactics_to_terrain's own "commanding
        # leader holds this Advanced Ability" resolution just above.
        has_druidic_horse_control = False
        if army.army_type in (ArmyType.LT_CAVALRY, ArmyType.HVY_CAVALRY) and army.commanded_by is not None:
            commanding_leader = state.leaders.get(army.commanded_by)
            has_druidic_horse_control = (
                commanding_leader is not None
                and AdvancedAbility.DRUIDIC_HORSE_CONTROL in commanding_leader.advanced_abilities
            )
        army_explored_percent = (
            _summoned_wild_explored_percent(own_explored_percent, explored_by_kingdom)
            if summoned_wild
            else _army_explored_percent(army, own_explored_percent, explored_by_kingdom)
        )

        def _strength_as(fanatical: bool) -> float:
            return compute_effective_strength(
                army.army_type,
                army_race,
                battle_quality,
                terrain,
                is_defender=is_defender,
                is_home_province=is_home,
                is_fanatical=fanatical,
                desert_without_camels=desert_without_camels,
                druidic_shortfall=druidic_shortfall,
                race_item_bonus=race_item_bonus,
                base_strength_override=override,
                combat_ability_level=combat_ability_level,
                combat_ability_mastery_bonus=combat_ability_mastery_bonus,
                phantasmal_armies_level=phantasmal_armies_level,
                phantasmal_armies_bonus_per_level=phantasmal_armies_bonus_per_level,
                own_explored_percent=army_explored_percent,
                illusory_fog_affected=illusory_fog_affected,
                is_island=is_island,
                illusory_terrain=effective_illusory_terrain,
                illusory_terrain_enhanced=illusory_terrain_enhanced,
                adapt_tactics_to_terrain=adapt_tactics_to_terrain,
            )
        strength = _strength_as(is_fanatical)
        # AK.OVR 0x9F19: an Elephants army's strength is compressed by 16 / (2 * roll + 8) in battle.
        compression = elephants_battle_compression(override) if army.army_type is ArmyType.ELEPHANTS else 1.0
        strength *= compression
        # The fanaticism roll comes AFTER the battle lines are drawn up: the units are first placed by what they are
        # worth without it (the user's ruling), so a fanatic army isn't pushed to the front *because* it rolled
        # fanatical. ``fanatic_strength_bonus`` is what only that random roll added (alignment or title race; a
        # Skeletal army under an Undead king is always fanatical, known up front, so it isn't counted here).
        fanatic_strength_bonus = (
            strength - _strength_as(False) * compression
            if is_fanatical and not skeletal_always_fanatical
            else 0.0
        )
        duellist_bonus_if_selected = None
        alignment_king_bonus_if_selected = None
        alignment_king_eligible = alignment_king_office is not None and not (
            alignment_king_office is Office.UNDEAD_KING and army.is_skeletal
        )
        if duellist_side or alignment_king_eligible:
            fanatic_strength = compute_effective_strength(
                army.army_type,
                army_race,
                battle_quality,
                terrain,
                is_defender=is_defender,
                is_home_province=is_home,
                is_fanatical=True,
                desert_without_camels=desert_without_camels,
                druidic_shortfall=druidic_shortfall,
                race_item_bonus=race_item_bonus,
                base_strength_override=override,
                combat_ability_level=combat_ability_level,
                combat_ability_mastery_bonus=combat_ability_mastery_bonus,
                phantasmal_armies_level=phantasmal_armies_level,
                phantasmal_armies_bonus_per_level=phantasmal_armies_bonus_per_level,
                own_explored_percent=army_explored_percent,
                illusory_fog_affected=illusory_fog_affected,
                is_island=is_island,
                illusory_terrain=effective_illusory_terrain,
                illusory_terrain_enhanced=illusory_terrain_enhanced,
                adapt_tactics_to_terrain=adapt_tactics_to_terrain,
            )
            bonus = fanatic_strength * compression - strength
            if duellist_side:
                duellist_bonus_if_selected = bonus
            if alignment_king_eligible:
                alignment_king_bonus_if_selected = bonus
        rear_targeting_blocked = is_overflight_unit(army.army_type) and druidic_shortfall > 0
        units.append(
            BattleUnit(
                army.army_type,
                strength,
                source_id=army.army_id,
                druidic_rear_targeting_blocked=rear_targeting_blocked,
                druidic_shortfall=druidic_shortfall,
                army_race=army_race,
                commander_leader_id=army.commanded_by,
                is_humanoid_race=army_race in HUMANOID_RACES,
                duellist_bonus_if_selected=duellist_bonus_if_selected,
                alignment_king_bonus_if_selected=alignment_king_bonus_if_selected,
                has_druidic_horse_control=has_druidic_horse_control,
                quality=army.quality,
                is_skeletal=army.is_skeletal,
                fanatic_alignment=fanatic_alignment,
                fanatic_strength_bonus=fanatic_strength_bonus,
                is_fanatical=bool(is_fanatical),
                skeletal_fanatic=bool(skeletal_always_fanatical),
                desert_thirst=desert_without_camels,
                elephant_roll=(
                    override if army.army_type is ArmyType.ELEPHANTS
                    else override - 4 if army.army_type is ArmyType.DINOSAURS and override is not None else None
                ),
                phantasmal_armies=phantasmal_armies_level > 0,
                phantasmal_balloons_detected=phantasmal_armies_level > 0 and opponent_owns_balloons,
                phantasmal_halvings=(
                    int(opponent_owns_crystal_of_true_seeing) + int(opponent_owns_detect_illusions)
                    if phantasmal_armies_level > 0
                    else 0
                ),
                osteopathic_reduced=battle_quality != army.quality,
                oratory_jammed=army.oratory_jammed,
                oratory_boosted=army.oratory_boost_levels > 0,
                rallied_by_item=(
                    (RACE_LEADERSHIP_TREASURE[army_race], army_race)
                    if race_item_bonus > 0 and army_race in RACE_LEADERSHIP_TREASURE
                    else None
                ),
                kingdom_id=army.kingdom_id,
                commanded_by=army.commanded_by,
            )
        )
    return units


def druidic_shortfall_for(
    army: ArmyState,
    state: GameState,
    army_race: Race,
    province_coord: HexCoord,
    *,
    king_shortfall_cache: dict[tuple[Race, HexCoord], int] | None = None,
) -> int:
    """Rulebook [4.32] Druid Table -- see ``_build_battle_units``'s docstring for scope.

    Public (Phase 279, dropped its leading underscore): the ARMIES
    report's own "Modified Quality" column (``turn/army_quality.py``)
    reuses this exact resolution outside of an active battle -- a
    peacetime army still has a real commander (or lacks one) the same
    way, so no logic changed, only visibility.

    ``king_shortfall_cache`` -- see ``king_druidic_shortfall_for()``'s
    own docstring; only reached (and so only matters) for an unled army.
    """

    if army.commanded_by is not None:
        leader = state.leaders.get(army.commanded_by)
        if leader is None or leader.kingdom_id is None:
            return 0
        # The commander's own race, when recorded (a King's companion of another
        # race, a Valhalla visitor, a hero changed by a magic feature), else the
        # race of the kingdom served.
        leader_race = leader.race if leader.race is not None else state.kingdoms[leader.kingdom_id].race
        leader_druidic_skill = effective_skill_level(state, leader, Ability.DRUID)
        return compute_druidic_shortfall(leader_race, army_race, leader_druidic_skill)

    return king_druidic_shortfall_for(state, army_race, province_coord, cache=king_shortfall_cache)


def king_druidic_shortfall_for(
    state: GameState,
    army_race: Race,
    province_coord: HexCoord,
    *,
    cache: dict[tuple[Race, HexCoord], int] | None = None,
) -> int:
    """Phase 42, rulebook [4.32]: "If a unit is under the garrison commander of a
    province, and is of a different race than the King, then the King's
    druidic ability is used" -- the province's *owning* kingdom's King
    (``ProvinceState.owner_kingdom_id`` + ``LeaderState.is_king``, Phase
    40), not necessarily the unled army's own kingdom. No owning kingdom,
    or no King identified for it, falls back to 0 -- insufficient data,
    not a guessed penalty. Public since Phase 279 -- see
    ``druidic_shortfall_for``'s own note.

    ``cache`` (Phase 1193 efficiency): this function's own result
    depends only on ``(army_race, province_coord)``, never on which
    specific unled army is asking -- every unled army of the same race
    fighting in the same battle province gets the identical shortfall.
    An optional ``{(army_race, province_coord): shortfall}`` dict the
    caller may reuse across every unled army in one single battle's own
    unit-building pass. Safe only within one such read-only pass
    (nothing mutates `state.leaders`/kingdoms mid-pass); ``None``
    (every pre-existing caller) preserves the original always-recompute
    behavior exactly.
    """

    key = (army_race, province_coord)
    if cache is not None and key in cache:
        return cache[key]

    province = state.provinces.get(province_coord)
    if province is None or province.owner_kingdom_id is None:
        if cache is not None:
            cache[key] = 0
        return 0
    king = find_king_of_kingdom(state, province.owner_kingdom_id)
    if king is None or king.kingdom_id is None:
        if cache is not None:
            cache[key] = 0
        return 0
    king_race = king.race if king.race is not None else state.kingdoms[king.kingdom_id].race
    king_druidic_skill = effective_skill_level(state, king, Ability.DRUID)
    shortfall = compute_druidic_shortfall(king_race, army_race, king_druidic_skill)
    if cache is not None:
        cache[key] = shortfall
    return shortfall


def race_item_bonus_for(state: GameState, army_race: Race | None, commanded_by: int | None) -> int:
    """The user's own rules 3-6 race-matching legendary leadership item,
    +1 (Excalibur for Human, Bow of the Elven Kings for Elf, Axe of the
    Dwarven Lords for Dwarf, Scimitar of Orc Mastery for Orc) -- 0 for an
    unled army (``commanded_by is None``), matching the rulebook text's
    own "the army's own commanding Hero or King" scope, no King-
    substitution carve-out unlike Druidic ability.

    Shared verbatim by this module's own two real-combat call sites
    (``_build_battle_units``, ``_qual_modfr_score_by_army_id``) and
    ``turn/army_quality.py compute_army_modified_quality()``'s peacetime
    report column -- previously three separate, byte-identical copies.
    """

    if commanded_by is None:
        return 0
    needed_treasure = RACE_LEADERSHIP_TREASURE.get(army_race)
    if needed_treasure is not None and any(
        item.treasure == needed_treasure for item in state.items_held_by(commanded_by)
    ):
        return 1
    return 0


def _phantasmal_armies_level_for(army: ArmyState, state: GameState) -> int:
    """Phase 59, Phantasmal Armies (Regolamento AK.txt [4.23.2]): an unled army has no
    commander to carry the buff, so it's simply 0 -- unlike Druidic
    ability, the rulebook gives no garrison-commander substitute for this
    spell.
    """

    if army.commanded_by is None:
        return 0
    commander = state.leaders.get(army.commanded_by)
    if commander is None:
        return 0
    return commander.phantasmal_armies_level


def mystic_winds_active_for(army: ArmyState, state: GameState) -> bool:
    """Phase 249, Illusory Fog's "and those affected by 'Mystic Winds'" clause:
    an unled army has no commander to carry the flag, so it's simply
    ``False`` -- the same "no commander, no buff" shape ``_phantasmal_
    armies_level_for()`` already established, since ``LeaderState.
    mystic_winds_active`` (Phase 204) is only ever set on the leader a
    Mystic Winds cast targets.
    """

    if army.commanded_by is None:
        return False
    commander = state.leaders.get(army.commanded_by)
    if commander is None:
        return False
    return commander.mystic_winds_active


def _clear_mystic_winds_before_battle(armies: list[ArmyState], state: GameState) -> None:
    """Phase 250: clears ``LeaderState.mystic_winds_active`` for every commander
    of an army entering this battle -- "the spell ends just before the
    leader gets involved in any military battle between armies," rulebook
    text quoted in full in ``turn/cast_execution.py``'s own Phase 204
    addendum. Called from ``fight_battle()`` itself, both sides, before
    ``_build_battle_units()`` reads ``mystic_winds_active_for()`` -- so a
    leader whose own army is *in* this battle never gets Illusory Fog's
    Mystic-Winds-affected treatment for it, even though the flag was true
    a moment ago.

    The spell's own "movement set at 5 while the spell lasts" ends with it:
    every army the commander leads goes back to the movement it would
    normally have (``turn/cast_execution.py end_mystic_winds_movement()``);
    it used to keep the spell's points for the rest of the turn.
    """

    seen_leader_ids: set[int] = set()
    for army in armies:
        if army.commanded_by is None or army.commanded_by in seen_leader_ids:
            continue
        seen_leader_ids.add(army.commanded_by)
        commander = state.leaders.get(army.commanded_by)
        if commander is not None:
            if commander.mystic_winds_active:
                end_mystic_winds_movement(state.armies_commanded_by(army.commanded_by))
            commander.mystic_winds_active = False


def _roll_army_quality(army: ArmyState, report: BattleReport, rng: random.Random, **kwargs) -> None:
    """The post-battle quality roll of ``army``, made on the rank it really has: the rank Oratory adds for the turn
    (``ArmyState.oratory_boost_levels``) counts in the fight but not in the chance to improve or decline, and is
    still on top of the result when the turn ends and takes it back. ``report.quality_changes`` records the real ranks."""

    old_real = real_quality(army)
    new_real = roll_quality_change(old_real, rng, **kwargs)
    set_real_quality(army, new_real)
    report.quality_changes[army.army_id] = QualityChange(old=old_real, new=new_real)


# The share of an independent province's beaten, unable-to-retreat armies that is paroled into the population (the rest
# become mercenary bands) -- see ``_retreat_or_disband``.
INDEPENDENT_PAROLE_CHANCE = 0.5


def _retreat_or_disband(
    army: ArmyState,
    state: GameState,
    report: BattleReport,
    rng: random.Random,
    *,
    destination: HexCoord | None,
    avoid_elimination: bool = False,
    formation_divisor: int = FORMATION_DIVISOR["front"],
    beached_defender: bool = False,
) -> None:
    """``beached_defender`` (user ruling 2026-12-28): a defending Fleet beaten on land. With no sea to retreat to
    it is lost whatever its quality -- only the Fleet of an independent province turns mercenary.

    ``avoid_elimination`` (Phase 38): the caller's way of saying this army must not be
    removed from ``state`` even if it would otherwise disband -- see
    ``_fleet_avoids_elimination``. Only changes the GREEN/DEPLETED
    "no retreat destination" branch, since that's the only branch here
    that actually removes the army; the mercenary branch already leaves
    it in ``state.armies``.

    ``formation_divisor`` (Phase 372): the real quality-change formula's
    own real input, forwarded straight through.
    """

    if destination is not None:
        army.location = destination
        if army.transported_by is not None:
            # A land army that retreated by sea aboard a Fleet is landed once the Fleet reaches land;
            # at sea it stays aboard (units "left at sea" hold the province).
            destination_province = state.provinces.get(destination)
            if destination_province is None or destination_province.effective_terrain() is not Terrain.SEA:
                disembark_army(state, army.army_id)
        _roll_army_quality(
            army, report, rng, rising=False,
            formation_divisor=formation_divisor,
        )
        report.retreated_army_ids.append(army.army_id)
        report.retreat_destination_coord[army.army_id] = destination
        return

    if beached_defender and army.kingdom_id is not None:
        report.disbanded_army_ids.append(army.army_id)
        state.remove_army(army.army_id)
        return

    # User ruling 2026-12-17: of the beaten armies of an independent province that could not retreat and were not
    # destroyed, half are paroled into the population and half become mercenary bands (until then all of them became
    # mercenaries). Green and Depleted ones are paroled in any case, as for every other side.
    independent_paroled = (
        not beached_defender
        and army.kingdom_id is None
        and not army.is_mercenary
        and not army.is_skeletal
        and army.quality not in (Quality.GREEN, Quality.DEPLETED)
        and rng.random() < INDEPENDENT_PAROLE_CHANCE
    )
    if (army.quality in (Quality.GREEN, Quality.DEPLETED) and not beached_defender) or independent_paroled:
        if avoid_elimination:
            old_quality = army.quality
            army.quality = Quality.DEPLETED
            report.quality_changes[army.army_id] = QualityChange(old=old_quality, new=army.quality)
            return
        report.disbanded_army_ids.append(army.army_id)
        # [4.21.3] "Armies 'Paroled into population' in a battle are not eligible to become
        # skeletons": a routed Green/Depleted army that disperses leaves no body in the graveyard.
        state.remove_army(army.army_id)
    else:
        if army.is_skeletal:
            # Skeletons do not wander as a mercenary band: with nowhere to retreat to they dig their own grave
            # ([4.2.5]; ``GameState.bury_orphaned_skeletal_armies``, told in the report by ``_ADig``).
            army.commanded_by = None
            state.skeletal_orphans[army.army_id] = army.kingdom_id
            return
        freeze_army_race(state, army)  # the band keeps the race it was raised as
        army.kingdom_id = None
        army.commanded_by = None
        # The real flag "an ownerless, hireable mercenary band" (ARMIES report, Recruit, wandering): without it
        # the army just vanished from every list although it was still in the province.
        army.is_mercenary = True
        army.unhireable_this_turn = True
        report.mercenary_army_ids.append(army.army_id)


def _destroy_army_in_battle(
    army: ArmyState, state: GameState, report: BattleReport, coord: HexCoord
) -> None:
    """The one place a battle destroys an army. A Troll army that is not already a mercenary band nor skeletal and is above
    Green does not really die ("Trolls: se muoiono in battaglia possono rigenerarsi... Vengono però ridotti di un rango e
    ... si trasformano in mercenari", AK.EXE 0x41B89): it is kept aside and put back as an ownerless band one rank lower
    when the battle is over (``_restore_regenerated_trolls``), with no body in the graveyard."""

    if (
        army.army_type is ArmyType.TROLLS
        and not army.is_mercenary
        and not army.is_skeletal
        and army.quality > Quality.GREEN
    ):
        army.quality = Quality(army.quality - 1)
        army.kingdom_id = None
        army.commanded_by = None
        army.is_mercenary = True
        army.unhireable_this_turn = True
        report.regenerated_troll_armies.append(army)
        state.remove_army(army.army_id)
        return
    state.record_battle_death(
        coord, army.army_type, army.quality, army.kingdom_id,
        was_skeletal=army.is_skeletal, army_id=army.army_id, army_race=army.race,
    )
    state.remove_army(army.army_id)


def _restore_regenerated_trolls(state: GameState, report: BattleReport) -> None:
    for army in report.regenerated_troll_armies:
        state.armies[army.army_id] = army


def _combat_ability_for_terrain(terrain: Terrain) -> Ability:
    """Rulebook [6.3]: "Tactical Ability... (or Naval ability in Sea provinces)"."""

    return Ability.NAVAL if terrain is Terrain.SEA else Ability.TACTICAL


# Phase 512: Tactical Mastery / Naval Mastery (Advanced Ability). Quoted
# from `models/advanced_ability.py ADVANCED_ABILITY_DESCRIPTION`:
# "The armies commanded by a character at a battle are increased in
# strength by 10%/15%/20%. Note: this bonus cancels [the lower tier(s)]."
# -- originally read as "the three tiers of one category never stack (a
# leader can only ever be granted one Mastery ability from the same pool
# anyway)", so only the highest tier held was made to apply via `max()`.
#
# **Phase 787: this assumption was false, at least for Naval -- now modeled (2026-11-26).**
# `AKGEN_reverse_engineering_report (3).md` SS104 confirms the real engine's
# `SA_Num`/`SA_Mod` counts *every* spabord slot up to the leader's own current
# skill level that holds a matching id and *sums* `15 * count` for Naval Mastery --
# so a leader who unlocks all 3 of the real per-game Naval template's own
# `NAVAL_MASTERY_GREAT_15` slots (see `worldgen/naval_ability_level_schedule.py`)
# gets a real +45% bonus. `LeaderState.advanced_abilities` is an
# `AdvancedAbilities` that counts the slots (`advanced_ability_count()`), and
# `_mastery_bonus_for()` below sums `bonus * count` for the best tier held
# (a higher tier "cancels" the lower ones). See `turn/strength.py
# TACTICAL_BONUS_LEVEL_CAP`'s own docstring for why this bonus exists at
# all (the automatic +20%/level scaling this project already modeled
# stops at level 4).
_MASTERY_BONUS_BY_ABILITY: dict[Ability, dict[AdvancedAbility, float]] = {
    Ability.TACTICAL: {
        AdvancedAbility.TACTICAL_MASTERY_20: 0.20,
        AdvancedAbility.TACTICAL_MASTERY_15: 0.15,
        AdvancedAbility.TACTICAL_MASTERY_10: 0.10,
    },
    Ability.NAVAL: {
        AdvancedAbility.NAVAL_MASTERY_EXALTED_20: 0.20,
        AdvancedAbility.NAVAL_MASTERY_GREAT_15: 0.15,
        AdvancedAbility.NAVAL_MASTERY_10: 0.10,
    },
}


def _mastery_bonus_for(leader: LeaderState | None, ability: Ability) -> float:
    """The flat strength bonus from the highest Tactical/Naval Mastery
    tier ``leader`` actually holds for ``ability`` (0.0 if none, or if
    ``leader`` is ``None`` -- an unled side, or a Supreme Commander with
    no ``LeaderState`` on record, same "no data, no bonus" convention as
    every other per-leader lookup in this module).
    """

    if leader is None:
        return 0.0
    tiers = _MASTERY_BONUS_BY_ABILITY.get(ability)
    if tiers is None:
        return 0.0
    # SA_Num/SA_Mod: every slot holding the Mastery adds its percentage (the 15% one three times over is +45%); a
    # higher tier "cancels" the lower ones ("This bonus cancels Tactical Mastery: 10%"), so only the best tier
    # held counts, once for each slot that holds it.
    held = [(bonus, advanced_ability_count(leader.advanced_abilities, grant)) for grant, bonus in tiers.items()]
    return max((bonus * count for bonus, count in held if count > 0 and bonus == max(b for b, c in held if c > 0)), default=0.0)


# Phase 514: Naval Combined Arms is the exact sea-terrain twin of Phase
# 513's Tactical Combined Arms ("A character can use Naval Combined Arms
# when in supreme command at a sea battle..." vs "...at a land battle").
# `_combat_ability_for_terrain()` already answers "Tactical or Naval" from
# the terrain alone, so gating on this dict's own key naturally encodes
# "land battle" (Ability.TACTICAL) / "sea battle" (Ability.NAVAL) without
# a separate terrain check.
_COMBINED_ARMS_ABILITY_BY_CATEGORY: dict[Ability, AdvancedAbility] = {
    Ability.TACTICAL: AdvancedAbility.TACTICAL_COMBINED_ARMS,
    Ability.NAVAL: AdvancedAbility.NAVAL_COMBINED_ARMS,
}


def _combined_arms_for(leader: LeaderState | None, ability: Ability) -> bool:
    """Does ``leader`` hold the Combined Arms Advanced Ability matching
    ``ability`` (Tactical on land, Naval at sea)? Same "no data, no
    bonus" convention as ``_mastery_bonus_for``.
    """

    if leader is None:
        return False
    combined_arms_ability = _COMBINED_ARMS_ABILITY_BY_CATEGORY.get(ability)
    return combined_arms_ability is not None and combined_arms_ability in leader.advanced_abilities


def _whale_forced_retreat_applies(army: ArmyState, battle_terrain: Terrain) -> bool:
    """Rulebook: "Whales... if they lose a battle in [a terrain other than Sea], they
    can retreat into a Sea hex automatically without fear of being destroyed."

    Only about the battle's own terrain, not the Whale army's own location
    otherwise -- a losing Whale army in a Sea-terrain battle follows the
    ordinary retreat/disband rules, same as anyone else.
    """

    return army.army_type is ArmyType.WHALES and battle_terrain is not Terrain.SEA


def _whale_sea_retreat_destination(army: ArmyState, state: GameState, bounds: MapBounds) -> HexCoord | None:
    """Nearest adjacent Sea-terrain province, regardless of ownership.

    Reuses ``find_retreat_destination``'s "first neighbor in this set"
    logic with a set of Sea provinces instead of friendly ones -- the
    rulebook says "into a Sea hex," not "into a *friendly* Sea hex."
    Returns ``None`` if no adjacent province is Sea terrain at all (not
    addressed by the rulebook; ``_retreat_or_disband`` falls back to its
    ordinary quality-based disband/mercenary rule in that case -- a
    documented limitation of this project's map data, not a guess).
    """

    sea_provinces = {coord for coord, p in state.provinces.items() if p.terrain is Terrain.SEA}
    return find_retreat_destination(army.location, bounds, sea_provinces)


def _fleet_avoids_elimination(army: ArmyState, battle_terrain: Terrain) -> bool:
    """Rulebook [7.2]: "Fleets fighting on land provinces would generally be
    reduced to Depleted status instead of being eliminated."

    A different, separate special case from Whales' own (Phase 37):
    Fleets don't get a forced retreat, just quality-forced-to-DEPLETED
    survival in place -- so this only ever needs to intercept the
    branch that removes a non-retreating army from ``state`` (the outright
    "clean-swept, not retreating" destroy). **User ruling 2026-11-24**: a
    Fleet that *is* forced to retreat but has no legal destination (it
    can only retreat into the sea) now disbands instead of surviving
    Depleted in place -- the retreat branches no longer pass this
    function's result as ``avoid_elimination``. A successful
    ordinary retreat already avoids elimination on its own (no special
    casing needed), and becoming a mercenary already isn't elimination
    either. Like Whales, this is **not** extended to Pursuit ([7.3]) --
    a separate mechanic from the battle-resolution elimination decision
    this rule is actually about; a retreating Fleet can still be caught
    and destroyed by ``_apply_pursuit``.
    """

    return army.army_type is ArmyType.FLEET and battle_terrain is not Terrain.SEA


def _retreat_hop_is_legal(state: GameState, army: ArmyState, battlefield: HexCoord, candidate: HexCoord) -> bool:
    """Whether ``army`` could move on its own from the battlefield to ``candidate`` -- the same
    legality ``turn/move_execution.py find_transport_illegality()`` applies to an ordinary Move:
    a land unit cannot enter the sea (nor an Ent), a Fleet/Whale cannot go from land to land, and
    so on. Rulebook [7.4]: a retreat is a movement, so it obeys the same terrain rules. (An
    attacker's army still stands in its province of origin while the battle is resolved, so the
    hop is measured from the battlefield, not from ``army.location``.)"""

    from ak_engine.turn.move_execution import find_transport_illegality

    origin = state.provinces.get(battlefield)
    target = state.provinces.get(candidate)
    if target is None:
        return False
    return find_transport_illegality([army], [army.army_id], origin, target) is None


@dataclass(slots=True)
class _RetreatPlan:
    """Where every army of one losing side retreats to, and who goes with it.

    ``destinations``: army id -> destination (``None``: no legal destination, the army disbands or
    turns mercenary). ``leader_destinations``: the commanders who retreat with their armies.
    ``commander_after``: army id -> the commander an army has once it has retreated (a substitute
    leader, or ``None`` = it joins the Garrison Commander of the province it retreats to)."""

    destinations: dict[int, HexCoord | None] = field(default_factory=dict)
    leader_destinations: dict[int, HexCoord] = field(default_factory=dict)
    commander_after: dict[int, int | None] = field(default_factory=dict)
    leaders_alone: set[int] = field(default_factory=set)  # retreated without any army of theirs


def _substitute_commander(state: GameState, army: ArmyState, commanders: set[int]) -> int | None:
    """The leader an army whose commander is dead retreats with (user ruling 2026-11-24): another
    Hero or the King of the same Kingdom standing with it -- preferably one who already leads a
    retreating contingent, else the King, else the lowest id. ``None`` if there is none."""

    candidates = [
        leader for leader in state.leaders.values()
        if leader.kingdom_id == army.kingdom_id and leader.location == army.location
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda leader: (leader.leader_id not in commanders, not leader.is_king, leader.leader_id))
    return candidates[0].leader_id


def _is_land(state: GameState, coord: HexCoord) -> bool:
    province = state.provinces.get(coord)
    return province is not None and province.effective_terrain() not in (Terrain.SEA, Terrain.NO_TERRAIN)


def _plan_retreat_destinations(
    armies: list[ArmyState],
    state: GameState,
    bounds: MapBounds,
    province_coord: HexCoord,
    *,
    attacker_origin: HexCoord | None,
) -> _RetreatPlan:
    """The retreat of one losing side, honouring [7.4] and the user's rulings of 2026-11-24.

    "Le ritirate vengono condotte separatamente per ciascun personaggio che comanda un contingente":
    every commander retreats *with* his armies -- one destination for the whole contingent, the
    first (in the order of [7.4]: for an attacker the province it invaded from, then its
    neighbours, then the battlefield's neighbours) that every army of the contingent can reach, or
    else the one the most of them can. An army that cannot follow (terrain) goes its own way
    without a commander; a land army with no way over land is taken aboard a retreating Fleet of
    its commander when the Fleet has room (``can_board``).

    A commander none of whose armies can retreat flees alone to an adjacent friendly land province
    rather than stay on the lost battlefield. An army whose commander is dead -- or an unled
    garrison -- retreats with another Hero or the King of its Kingdom standing with it; with none, it retreats alone into an adjacent friendly province, joining that
    province's Garrison Commander; with no legal province at all, the caller disbands it (Green /
    Depleted) or turns it mercenary. Terrain rulings: infantry cannot "retreat" into the sea, a
    Fleet defeated on land retreats only into the sea."""

    plan = _RetreatPlan()
    friendly_cache: dict[int | None, set[HexCoord]] = {}

    def friendly(kingdom_id: int | None) -> set[HexCoord]:
        if kingdom_id not in friendly_cache:
            friendly_cache[kingdom_id] = state.friendly_provinces_for(kingdom_id)
        return friendly_cache[kingdom_id]

    battles = current_phase_battles()

    def open_water(army: ArmyState, candidate: HexCoord) -> bool:
        """[7.4]: a beaten attacker goes back to "the same province they invaded from, or a province adjacent to" it.
        For his ships that is very often a sea which belongs to nobody, and so is in no list of friendly provinces."""

        origin = invaded_from(army)
        if origin is None or army.army_type not in SEA_ARMY_TYPES:
            return False
        target = state.provinces.get(candidate)
        if target is None or target.owner_kingdom_id is not None or target.effective_terrain() is not Terrain.SEA:
            return False
        if candidate not in attacker_retreat_candidates(origin, bounds):
            return False
        strangers = [
            other for other in state.armies_at(candidate)
            if other.kingdom_id != army.kingdom_id
            and not (other.kingdom_id is not None and state.is_allied(other.kingdom_id, army.kingdom_id))
        ]
        if candidate == origin:  # he sailed out from among the creatures that live there
            strangers = [other for other in strangers if other.kingdom_id is not None]
        return not strangers

    def invaded_from(army: ArmyState) -> HexCoord | None:
        # An attacker's army still stands in its own province of origin during the battle; at the end of a phase
        # (turn/phase_battles.py) it is already on the battlefield and its origin is the one noted when it moved.
        if army.location != province_coord:
            return None if attacker_origin is None else army.location
        if attacker_origin is not None and battles is not None and army.army_id in battles.origin_of:
            return battles.origin_of[army.army_id]
        return attacker_origin

    def reaches(army: ArmyState, candidate: HexCoord) -> bool:
        return (
            (candidate in friendly(army.kingdom_id) or open_water(army, candidate))
            and _retreat_hop_is_legal(state, army, province_coord, candidate)
        )

    contingents: dict[int, list[ArmyState]] = {}
    alone: list[ArmyState] = []
    orphans: list[ArmyState] = []
    for army in armies:
        if army.commanded_by is not None and army.commanded_by in state.leaders:
            contingents.setdefault(army.commanded_by, []).append(army)
        elif army.kingdom_id is not None:
            orphans.append(army)  # the commander is dead, or it is an unled garrison
        else:
            alone.append(army)
    for army in orphans:
        substitute = _substitute_commander(state, army, set(contingents))
        if substitute is None:
            alone.append(army)
            plan.commander_after[army.army_id] = None
        else:
            contingents.setdefault(substitute, []).append(army)
            plan.commander_after[army.army_id] = substitute

    def followers_at(members: list[ArmyState], candidate: HexCoord) -> tuple[list[ArmyState], dict[int, int]]:
        carriers = [
            army for army in members
            if army.army_type in (ArmyType.FLEET, ArmyType.WHALES) and reaches(army, candidate)
        ]
        carrier_ids = {carrier.army_id for carrier in carriers}
        cargo = {carrier.army_id: [a.army_type for a in cargo_aboard(state, carrier.army_id)] for carrier in carriers}
        followers = list(carriers)
        riders: dict[int, int] = {}
        for army in members:
            if army.army_id in carrier_ids:
                continue
            if army.transported_by in carrier_ids or reaches(army, candidate):
                followers.append(army)
                continue
            if army.transported_by is not None:
                continue
            for carrier in carriers:
                if carrier.location == army.location and can_board(
                    state, carrier, army.army_type, current_cargo_types=cargo[carrier.army_id]
                ):
                    cargo[carrier.army_id].append(army.army_type)
                    riders[army.army_id] = carrier.army_id
                    followers.append(army)
                    break
        return followers, riders

    for leader_id, members in contingents.items():
        leader = state.leaders[leader_id]
        if leader.kingdom_id is None:
            # A defeated free Hero (no Kingdom) does not run off during the battle: he stays in the
            # province until the turn is over and only then may decide to wander elsewhere (user ruling
            # 2026-11-27: he can still be Charmed, challenged or met later in the same turn). His
            # armies, if any, retreat without him.
            for army in members:
                alone.append(army)
                plan.commander_after[army.army_id] = None
            continue
        leader_friendly = friendly(leader.kingdom_id) if leader.kingdom_id is not None else None
        best: tuple[int, HexCoord, list[ArmyState], dict[int, int]] | None = None
        for candidate in retreat_candidates(province_coord, bounds, invaded_from(members[0])):
            if (
                leader_friendly is not None
                and candidate not in leader_friendly
                and not any(open_water(army, candidate) for army in members)
            ):
                continue
            followers, riders = followers_at(members, candidate)
            target = state.provinces.get(candidate)
            at_sea = target is not None and target.effective_terrain() is Terrain.SEA
            if not followers or (at_sea and not any(f.army_type in (ArmyType.FLEET, ArmyType.WHALES) for f in followers)):
                continue  # a leader cannot walk into the sea without a ship
            if best is None or len(followers) > best[0]:
                best = (len(followers), candidate, followers, riders)
            if len(followers) == len(members):
                break
        if best is None:
            alone.extend(members)
            for army in members:
                plan.commander_after[army.army_id] = None
            refuge = next(
                (
                    c for c in retreat_candidates(province_coord, bounds, invaded_from(members[0]))
                    if (leader_friendly is None or c in leader_friendly) and _is_land(state, c)
                ),
                None,
            )
            if refuge is not None:  # he flees alone rather than staying on the lost battlefield
                plan.leader_destinations[leader_id] = refuge
                plan.leaders_alone.add(leader_id)
            continue
        _, destination, followers, riders = best
        for rider_id, carrier_id in riders.items():
            board_army(state, rider_id, carrier_id)
        follower_ids = {army.army_id for army in followers}
        for army in members:
            if army.army_id in follower_ids:
                plan.destinations[army.army_id] = destination
                if army.commanded_by != leader_id:
                    plan.commander_after[army.army_id] = leader_id
            else:
                alone.append(army)
                plan.commander_after[army.army_id] = None
        plan.leader_destinations[leader_id] = destination

    for army in sorted(alone, key=lambda a: a.transported_by is not None):  # the ships first, then who is aboard
        plan.commander_after.setdefault(army.army_id, None)
        destination = plan.destinations.get(army.transported_by) if army.transported_by is not None else None
        if destination is None:
            destination = next(
                (c for c in retreat_candidates(province_coord, bounds, invaded_from(army)) if reaches(army, c)), None
            )
        plan.destinations[army.army_id] = destination
    return plan


def _settle_retreated_command(army: ArmyState, destination: HexCoord | None, plan: _RetreatPlan) -> None:
    """After an army has retreated: it keeps its commander, takes the substitute that led it away,
    or -- its commander being dead or unable to follow -- is left to the Garrison Commander of the
    province it reached."""

    if destination is not None and army.army_id in plan.commander_after:
        army.commanded_by = plan.commander_after[army.army_id]


def _move_retreating_commanders(state: GameState, plan: _RetreatPlan, report: BattleReport) -> None:
    """The commanders retreat together with the armies they lead ([7.4])."""

    for leader_id, destination in plan.leader_destinations.items():
        leader = state.leaders.get(leader_id)
        if leader is not None:
            leader.location = destination
            report.leader_retreat_destination_coord[leader_id] = destination
            if leader_id in plan.leaders_alone:
                report.leaders_retreated_alone.append(leader_id)


def record_sent_back(state: GameState, report: BattleReport, leader_id: int, origin: HexCoord) -> None:
    """A beaten attacker for whom the battle planned no retreat (typically: nothing left of his armies) goes back where he
    came from. Put on the report like any retreat, so that it says where he went (user report, 2027-01-02)."""

    report.leader_retreat_destination_coord[leader_id] = origin
    if not any(army.commanded_by == leader_id and army.location == origin for army in state.armies.values()):
        report.leaders_retreated_alone.append(leader_id)


def _select_side_commander(
    armies: list[ArmyState], state: GameState, ability: Ability, *, allow_garrison_fallback: bool
) -> Commander | None:
    """Group one side's armies by ``commanded_by`` and pick the Supreme Commander (rulebook [7.1]).

    Operates on ``armies`` alone (no ``BattleUnit``s needed) so this can
    run *before* ``_build_battle_units``, letting the winner's real
    ability level (Phase 30: read from ``LeaderState.skills``, 0 if that
    leader has none recorded) feed the strength formula, not just the
    duel. Unled armies are dropped unless ``allow_garrison_fallback`` --
    only the rulebook-specified defender fallback -- in which case they
    compete as a single "provincial garrison commander" candidate
    ("has no abilities", i.e. always level 0).
    """

    by_leader: dict[int | None, list[ArmyState]] = {}
    for army in armies:
        by_leader.setdefault(army.commanded_by, []).append(army)

    unled_armies = by_leader.pop(None, [])

    candidates = []
    for leader_id, led_armies in by_leader.items():
        level = 0
        leader = state.leaders.get(leader_id)
        if leader is not None:
            level = effective_skill_level(state, leader, ability)
        candidates.append(Commander(leader_id=leader_id, contingent_size=len(led_armies), tactical_ability=level))
    if unled_armies and allow_garrison_fallback:
        candidates.append(provincial_garrison_commander(len(unled_armies)))

    return select_supreme_commander(candidates)


def _units_led_by(armies: list[ArmyState], units: list[BattleUnit], leader_id: int | None) -> list[BattleUnit]:
    """``armies``/``units`` must be the same length and order (as ``_build_battle_units`` produces)."""

    return [unit for army, unit in zip(armies, units) if army.commanded_by == leader_id]


@dataclass(slots=True)
class _DuelOutcome:
    attacker_commander_leader_id: int | None
    defender_commander_leader_id: int | None
    loser_side: str | None  # "attacker" / "defender" / None if no duel occurred
    # Phase 739: True only for the Maneuver.FLEE-first branch below --
    # the loser's own Special Encounter Plan led with Flee, a real,
    # structurally distinct outcome from an ordinary lost duel (the
    # probability-estimate roll, or a real-combat defeat). See
    # BattleReport.duel_loser_fled's own docstring for how this picks
    # between _ADishK/_ADishF's two narrations.
    loser_fled: bool = False
    # [5.10]: "Altrimenti il duello finisce con la morte di uno dei due comandanti" -- True when the
    # loser was slain (not when he fled). ``fight_battle()`` then removes him and hands his armies on.
    loser_died: bool = False
    # The Cowardly commander who refused by temper: "succeeded" = his excuse ("warhorse is sick", ...)
    # saved his troops' strength (BLUFF.X); "failed" = "couldn't think of a good excuse" (_BNoEx).
    # None for every other outcome.
    bluff: str | None = None
    # Who volunteered the challenge ("attacker" / "defender"); None when no personal duel was triggered
    # (or the duel was only estimated, with no real challenge behind it).
    challenger_side: str | None = None
    # The personal combat as fought -- set only when it was really resolved (``use_real_duel_combat``) --
    # so the report can tell it (``report/turn_report.py describe_battle()``).
    combat: ChallengeCombatOutcome | None = None
    # The skill/aptitude rises the two fighters earned in it: (leader id, ability, "skill" | "aptitude").
    experience: list[tuple[int, Ability, str]] = field(default_factory=list)
    # The items the winner took from the slain loser (filled by ``_resolve_duel_death``).
    looted_item_ids: list[int] = field(default_factory=list)


def _commander_combatant(
    commander: Commander, state: GameState, *, office_cache: dict[Office, int | None] | None = None
) -> Combatant:
    """Build an ``encounter.Combatant`` for a Supreme Commander (Phase 49, opt-in real duel combat).

    ``leader_id=None`` (the provincial garrison commander, rulebook
    [7.1]: "has no abilities") gets Melee skill 0 and no Neutral-Kingdom
    bonus -- there's no real character to look either one up for.
    """

    if commander.leader_id is None:
        return Combatant(name="garrison commander", hit_points=CHARACTER_HIT_POINTS)

    leader = state.leaders.get(commander.leader_id)
    melee_skill = 0
    archery_skill = 0
    temper = None
    if leader is not None:
        melee_skill = effective_skill_level(state, leader, Ability.MELEE)
        archery_skill = effective_skill_level(state, leader, Ability.ARCHERY)
        temper = leader.temper

    neutral_bonus = False
    if leader is not None and leader.kingdom_id is not None:
        kingdom = state.kingdoms.get(leader.kingdom_id)
        neutral_bonus = kingdom is not None and kingdom.alignment is Alignment.NEUTRAL

    damage_reduction = 0
    always_acts_first = False
    regenerates_hp = 0
    regenerates_hp_interval = 1
    has_melee_hit_points_ability = False
    offensive_hit_multiplier = 1.0
    melee_damage_dealt_bonus = 0
    archery_hit_bonus = 0.0
    missile_damage_dealt_bonus = 0
    is_humanoid = False
    has_duellists_medal_ability = False
    has_control_temper_ability = False
    defensive_hit_multiplier = 1.0
    is_invisible = False
    equipped_weapon = None
    hit_points_bonus = 0
    if leader is not None:
        hit_points_bonus = arcane_valor_hit_points_bonus(state, leader)
        defender_leader_id = cached_office_holder_leader_id(state, Office.DEFENDER, office_cache)
        if defender_leader_id == leader.leader_id:
            damage_reduction = 1
        illus_mage_leader_id = cached_office_holder_leader_id(state, Office.ILLUS_MAGE, office_cache)
        always_acts_first = illus_mage_leader_id == leader.leader_id
        necro_mage_leader_id = cached_office_holder_leader_id(state, Office.NECRO_MAGE, office_cache)
        if necro_mage_leader_id == leader.leader_id:
            regenerates_hp = 1
            regenerates_hp_interval = 2
        has_melee_hit_points_ability = AdvancedAbility.MELEE_HIT_POINTS in leader.advanced_abilities
        weapon = equipped_combat_weapon(state, leader.leader_id)
        holds_bow = holds_bow_of_elven_kings(state, leader.leader_id)
        defensive_hit_multiplier = weapon_defensive_hit_multiplier(weapon)
        is_invisible = weapon_grants_auto_invisibility(weapon)
        equipped_weapon = weapon
        offensive_hit_multiplier = combine_melee_hit_multipliers(
            melee_mastery_offensive_hit_multiplier(leader.advanced_abilities), weapon_offensive_hit_multiplier(weapon)
        )
        melee_damage_dealt_bonus = melee_mastery_damage_bonus(leader.advanced_abilities) + weapon_melee_damage_bonus(
            weapon
        )
        archery_hit_bonus = bow_of_elven_kings_archery_hit_bonus(holds_bow)
        missile_damage_dealt_bonus = bow_of_elven_kings_archery_damage_bonus(holds_bow)
        effective_race = leader.race
        if effective_race is None and leader.kingdom_id is not None:
            leader_kingdom = state.kingdoms.get(leader.kingdom_id)
            effective_race = leader_kingdom.race if leader_kingdom is not None else None
        is_humanoid = effective_race in HUMANOID_RACES
        has_duellists_medal_ability = AdvancedAbility.MELEE_DUELLISTS_MEDAL in leader.advanced_abilities
        has_control_temper_ability = AdvancedAbility.MELEE_CONTROL_TEMPER in leader.advanced_abilities
        archery_bonus = archery_free_attack_bonus(leader.advanced_abilities)
        is_undead_or_anti_holy = leader.alignment in (Alignment.UNDEAD, Alignment.ANTI_HOLY)
    else:
        archery_bonus = 0
        is_undead_or_anti_holy = False

    return Combatant(
        name=leader.name if leader is not None else f"leader {commander.leader_id}",
        hit_points=CHARACTER_HIT_POINTS + hit_points_bonus,
        melee_skill=melee_skill,
        archery_skill=archery_skill,
        neutral_duelist_bonus=neutral_bonus,
        temper=temper,
        damage_reduction=damage_reduction,
        has_melee_hit_points_ability=has_melee_hit_points_ability,
        offensive_hit_multiplier=offensive_hit_multiplier,
        melee_damage_dealt_bonus=melee_damage_dealt_bonus,
        archery_hit_bonus=archery_hit_bonus,
        missile_damage_dealt_bonus=missile_damage_dealt_bonus,
        is_humanoid=is_humanoid,
        has_duellists_medal_ability=has_duellists_medal_ability,
        has_control_temper_ability=has_control_temper_ability,
        archery_free_attack_bonus=archery_bonus,
        defensive_hit_multiplier=defensive_hit_multiplier,
        is_invisible=is_invisible,
        equipped_weapon=equipped_weapon,
        always_acts_first=always_acts_first,
        regenerates_hp=regenerates_hp,
        regenerates_hp_interval=regenerates_hp_interval,
        is_undead_or_anti_holy=is_undead_or_anti_holy,
    )


def _commander_governs_neutral_province(state: GameState, commander: Commander) -> LeaderState | None:
    """Rulebook [5.10]: "gli Eroi che sono al comando delle province
    neutrali non sfidano mai a duello e lo accettano sempre a meno che
    non siano di Temperamento Codardo" -- Phase 669, user-confirmed
    directly: a real Hero/King (never the garrison ``Commander(leader_
    id=None)`` fallback -- that one's own "has no abilities" text is a
    separate [7.1] concept) currently stationed in a province nobody
    owns. Returns that real ``LeaderState`` when the exception's own
    precondition holds; ``None`` otherwise (garrison commander,
    unresolvable leader, or a real owner on the province), meaning the
    ordinary SEP-based formula governs instead.
    """

    if commander.leader_id is None:
        return None
    leader = state.leaders.get(commander.leader_id)
    if leader is None:
        return None
    province = state.provinces.get(leader.location)
    if province is None or province.owner_kingdom_id is not None:
        return None
    return leader


def _side_special_encounter_plan(state: GameState, commander: Commander) -> list[SearchTactic]:
    """This side's own real, standing Special Encounter Plan (Phase 669,
    ``LeaderState.special_encounter_plan``) -- ``[]`` for the garrison
    fallback or an unresolvable leader, the same "no data recorded"
    empty-plan default ``turn/turn_processor.py run_turn()`` leaves for
    any leader it never populated this turn. An empty plan never
    challenges (``sep_is_aggressive()``) but accepts a challenge
    (``sep_accepts_challenge()``).
    """

    if commander.leader_id is None:
        return []
    leader = state.leaders.get(commander.leader_id)
    if leader is None:
        return []
    return list(leader.special_encounter_plan)


def _commander_challenges(state: GameState, commander: Commander, sep: list[SearchTactic]) -> bool:
    """Whether this commander volunteers a duel ([5.10]): "Se uno dei due ha un Piano Speciale
    d'Incontro che contiene un'azione aggressiva e nessun ordine Fuggire, allora quel comandante
    sfiderà l'altro a duello." A commander with no written plan never challenges; the anonymous
    garrison commander never does either, nor does a
    Hero governing a neutral province ("non sfidano mai a duello")."""

    if commander.leader_id is None:
        return False
    if _commander_governs_neutral_province(state, commander) is not None:
        return False
    return sep_is_aggressive(sep, state)


def _challenged_commander_flees(
    state: GameState, commander: Commander, sep: list[SearchTactic], rng: random.Random
) -> tuple[bool, bool]:
    """How a challenged commander answers. Returns ``(flees, may_bluff)``:

    * a Hero governing a neutral province always accepts unless he is Cowardly ([5.10]) (the garrison
      commander is never challenged at all, see ``_maybe_fight_duel()``);
    * a Flee as the FIRST tactic of the plan refuses the challenge ("per evitare di essere sfidati a
      duello ... mettere la tattica Fuggire al primo posto"); Flee anywhere later means he fights
      it out first;
    * otherwise a non-King Cautious/Cowardly temper may refuse ([2.4] Temper Table, "Refusal"); a
      refusing Coward can then "bluff" and keep his troops' strength ([4.2] "I Codardi possono
      evitare la penalità del 25% quando si rifiuta il duello", 2/3 of the time).
    """

    if commander.leader_id is None:
        return False, False
    leader = state.leaders.get(commander.leader_id)
    if leader is None:
        return False, False
    governs_neutral_province = _commander_governs_neutral_province(state, commander) is not None
    # A free Hero ruling an independent province always accepts (his plan's Flee does not get him out of
    # it), but a Cautious or Cowardly one flees by itself during the clash (user ruling 2026-11-25).
    if not governs_neutral_province and not sep_accepts_challenge(sep, state):
        return True, False
    if resolve_refusal_to_meet(leader.temper, is_king=leader.is_king, opponent_leads_army=True, rng=rng):
        return True, leader.temper is Temper.COWARDLY
    return False, False


# `coward_bluff` (Phase 389's own AKGEN paraphrase, closed Phase 898):
# "entering the duel and temper refusing combat, chance 2/3 to avoid the
# demoralization penalty." See `_maybe_fight_duel()`'s own Phase 898
# addendum for the full derivation.
COWARD_BLUFF_AVOID_DEMORALIZATION_CHANCE = 2 / 3


def _award_duel_experience(
    attacker_leader: LeaderState | None,
    defender_leader: LeaderState | None,
    combat_result: ChallengeCombatOutcome,
    rng: random.Random,
) -> None:
    """Phase 686: AKGEN_reverse_engineering_report (2).md SS3.3's own Melee/Archery rows -- "evento di
    mischia/duello qualificante"/"evento di tiro riuscito" -- Melee: a landed hit; Archery: an attempted
    shot, a miss counts too (rulebook [3.13] "per tattica tentata", user decision 2026-11-23, Archery
    only), credited once per encounter per side, independent of who wins. The garrison-commander
    fallback (``None`` leader) has no LeaderState to credit and is skipped."""

    for side, leader in (("a", attacker_leader), ("b", defender_leader)):
        if leader is None:
            continue
        if any(swing.hit for swing in combat_result.melee_swings if swing.attacker == side):
            add_experience(leader, Ability.MELEE, 10, rng)
        if any(shot.shooter == side for shot in combat_result.fire_arrow_shots):
            add_experience(leader, Ability.ARCHERY, 10, rng)


def _maybe_fight_duel(
    attacker_commander: Commander | None,
    defender_commander: Commander | None,
    attacker_armies: list[ArmyState],
    defender_armies: list[ArmyState],
    attacker_units: list[BattleUnit],
    defender_units: list[BattleUnit],
    rng: random.Random,
    *,
    state: GameState | None = None,
    use_real_duel_combat: bool = False,
    duel_maneuvers: list[Maneuver | SearchTactic] | None = None,
) -> _DuelOutcome:
    """Rulebook [7.1]: mutates ``attacker_units``/``defender_units`` in place if a duel loser is decided.

    Takes the already-selected Supreme Commanders (``fight_battle`` picks
    them early now, for the strength bonus too -- see the module
    docstring) rather than re-deriving them, so there's one single source
    of truth for "who commands this side." No-op (and no rng consumed)
    unless both sides are led by a character: nobody duels when no
    attacking army is led, and the defenders' garrison commander cannot
    be challenged (see the check below).

    **``use_real_duel_combat`` (Phase 49, default ``False``)**: the
    duel's own outcome is still approximated via
    ``estimate_win_probability`` by default -- an opt-in flag, the same
    pattern Phase 35 used for fanaticism, to avoid perturbing every
    existing scripted-``rng`` test sequence in this project with a
    variable-length combat resolution. When ``True`` (and ``state`` is
    given), resolves a real ``turn/encounter.py`` duel between the two
    commanders instead. **Critically, the losing commander is never
    killed even though the encounter resolver tracks hit points reaching
    0** -- rulebook [7.1] only says "the armies which were led by the
    loser of the duel will become demoralized," never that the duel
    loser himself dies; character death is the *generic* Encounter
    combat rule ([5.0]), not this specific one, so this function reads
    only ``result.winner`` and otherwise ignores the resolved hit-point
    state. If the encounter resolver's own defensive round cap is
    somehow exhausted with neither combatant "dead" (astronomically
    unlikely at 10 hit points each), that's treated as no duel occurring
    at all (``loser_side=None``) -- an explicit, documented fallback, not
    a guess.

    **``duel_maneuvers`` (Phase 273)**: previously this always resolved
    Melee, since no Encounter Plan data exists anywhere in this project
    to know which tactic a Supreme Commander would actually choose --
    "Melee needs no skill prerequisite... making it the one defensible
    default" was this function's own prior reasoning. Rulebook [5.10]
    confirms a Duel *is* governed by "the Special Encounter Plans of the
    two supreme commanders" -- the same Fire-Arrow-then-Melee tactic
    list Challenge/Pursue already read from a real decoded order
    (``turn/challenge_execution.py``'s own Phase 273 note) -- but this
    project has no parser/decoder anywhere for a standing Special
    Encounter Plan tied to a leader (distinct from the one-off tactics a
    CHALLENGE/PURSUE order itself carries), the same "no real order-file
    shape ever seen" category already established for Treat/Break
    Treaty/Call-For-Vote. Rather than invent that data, ``duel_maneuvers``
    is an optional, caller-supplied tactic list -- ``None`` (the default,
    every existing caller) reproduces the exact prior always-Melee
    behavior and RNG consumption unchanged; a caller who does have real
    plan data for this Duel can supply it once a real source exists.

    **Personal-Combat spells (Phase 291)**: ``duel_maneuvers`` entries
    may now be either a bare ``Maneuver`` (Melee/Fire Arrow, unchanged
    from Phase 273) or a full ``turn/search_decode.py SearchTactic``
    (``CAST`` with its own spell id) -- normalized to ``SearchTactic``
    internally, then walked via ``turn/challenge_execution.py resolve_
    challenge_combat()``, the same Personal-Combat spell dispatch
    Challenge/Pursue already reuse (that module's own Phase 290/291
    addenda). ``_commander_combatant``'s own ``leader_id=None`` case
    (the garrison commander, "has no abilities") has no real
    ``LeaderState`` -- ``resolve_challenge_combat()`` accepts ``None``
    for either side and treats it exactly like Search/Challenge already
    treat missing skill/alignment data: a leaderless caster's ``CAST``
    tactic is a silent no-op, and a leaderless target is read as an
    ordinary, alignment-unrecorded opponent.

    **A successful Charm (or Augur Combat cast first and shirking) is
    read as no duel occurring at all** (``loser_side=None``, the exact
    same fallback the docstring above already uses for an exhausted
    round cap) -- [7.1] describes no "commander flees the duel" outcome,
    so this is a documented interpretation of an outcome the rulebook
    doesn't address here, not a guess at a new demoralization rule.
    Augur Combat's own "cast later -> acts as Flee" branch stays the
    same confirmed, unmodeled gap it already is for Challenge/Pursue (no
    Flee tactic/chance table exists for a Duel either).

    **Phase 389 addendum -- ``Maneuver.FLEE`` as the attacker's own first
    tactic, real and now wired.** AKGEN's own `battle_engine.
    preliminary_commander_duel` confirms the rest of the "escape"/
    "consequence" rules this docstring above already partially covers:
    "Flee as the first tactic refuses immediately" (no combat is
    resolved at all) and "Flee always succeeds at a battle duel...
    units led by the fleeing... commander fight at strength 0.75" -- the
    exact same ``apply_duel_demoralization`` penalty an ordinary duel
    loss already applies. When ``duel_maneuvers``' own first entry is
    ``Maneuver.FLEE``, this function now applies that penalty to the
    attacker's own side directly and returns immediately, no rng
    consumed (a guaranteed escape, not a roll) and no combat resolved.

    **Phase 669 -- the duel's own real trigger is now wired**, closing
    what this docstring previously named as the top blocker of this
    cluster. Rulebook [5.10] (``Regolamento AK.txt:1818-1832``): "Se
    uno dei due ha un Piano Speciale d'Incontro che contiene un'azione
    aggressiva e nessun ordine Fuggire, allora quel comandante sfiderà
    l'altro a duello... il vostro leader accetterà sempre un'eventuale
    sfida prima di darsi alla fuga" -- **genuinely bidirectional**,
    either side's own aggression can trigger a challenge the other side
    must then accept, not attacker-challenges/defender-accepts fixed
    roles. When ``state`` is given, ``_commander_challenges()`` is
    called once per direction (OR'd together) against each side's own
    real, per-turn ``LeaderState.special_encounter_plan`` (Phase 669,
    populated by ``turn/turn_processor.py run_turn()`` before phase 0
    from the leader's own real ``SP:`` block, decoded via ``turn/
    sep_decode.py decode_special_encounter_plan()``, Phase 659) --
    no challenge from either side means **no duel occurs at all**,
    the same ``_DuelOutcome(None, None, None)`` shape this function
    already returns for an unled side. An unset SEP (``()``, a
    character with no written plan) never challenges and accepts a
    challenge; with ``state`` omitted no plan is looked at and the duel
    is always fought.
    Also folds in [5.10]'s own further exception, user-confirmed
    directly: a real Hero/King (not the garrison fallback) currently
    commanding a province nobody owns never challenges, and always
    accepts unless Cowardly (``_commander_governs_neutral_province()``).

    **Phase 675 -- ``duel_maneuvers``-threading, the SEP roadmap's own
    last open item, now closed.** The *trigger* check above already
    resolves ``attacker_sep``/``defender_sep`` (each side's own real,
    per-turn ``special_encounter_plan``) purely to decide whether a
    duel happens at all; this data is now reused for the resolution
    too, instead of being thrown away. When the caller doesn't supply
    ``duel_maneuvers`` explicitly (``None``, still overridable), it
    defaults to the attacker's own ``attacker_sep`` -- and, when ``use_
    real_duel_combat`` is on, the defender's own ``defender_sep`` is
    threaded into ``resolve_challenge_combat()`` as ``target_tactics``,
    giving the defender the same genuine bidirectional Cast-timing
    agency Phase 674 already built for Challenge/Pursue (previously
    the defender was purely passive in a real-combat Duel regardless
    of its own plan). The Phase 389 Flee-first-tactic branch just above
    can never newly fire via this default for an *ordinary* defender:
    Phase 669's own trigger predicates (``sep_is_aggressive``/``sep_
    accepts_challenge``) already exclude a Flee-first SEP from ever
    reaching a triggered duel that way.

    **Phase 1043 bug fix -- this claim was incomplete.**
    ``_commander_challenges()``'s own neutral-province carve-out
    (a non-Cowardly Hero/King governing a province nobody owns is
    forced to accept *any* encounter unconditionally, bypassing ``sep_
    accepts_challenge`` entirely -- see that function's own docstring)
    *can* put a real Flee-first defender into a genuinely triggered
    duel. Before this fix, such a defender had no guaranteed-escape
    shortcut of its own at all -- only ``duel_maneuvers`` (the
    attacker's own plan, by default) was ever consulted here, so this
    defender was pulled into a real fight instead of the escape the
    identical attacker-side scenario gets. A second, symmetric check
    below now reads ``defender_sep`` directly (it has no caller-
    supplied-override parameter the way the attacker's ``duel_
    maneuvers`` does, since no real caller has ever needed one).
    ~~**Still genuinely out of scope**: ``use_real_duel_combat`` itself
    still defaults ``False`` for every production caller in this
    project (confirmed by grep) -- this is what keeps all of the above
    dormant in real games today, a separate, larger, already-repeatedly-
    deferred decision (``apply_fanaticism`` was once in this same bucket
    too, but Phase 744 resolved it -- see this module's own Phase 35/390
    addenda above), not flipped here.~~ -- **flipped in Phase 930**, the
    same way Phase 744 flipped ``apply_fanaticism``: user-confirmed
    directly that a duel has no separate formula and is ordinary
    Special-Encounter-Plan combat (see ``turn/duel.py``'s own Phase 930
    addendum for the full citation), so every real production
    ``fight_battle()``/``fight_multi_attacker_battle()`` call site
    (``turn/move_execution.py execute_move()``, ``turn/pursue_
    execution.py execute_pursue()``, ``turn/turn_processor.py``'s own
    forced-rebattle call and multi-attacker-LMOVE dispatch) now passes
    ``use_real_duel_combat=True``. This function's own default parameter
    stays ``False`` (matching ``apply_fanaticism``'s own "opt-in only at
    the real production call site" convention) -- every direct/unit-level
    test calling this function on its own is unaffected. A
    later-than-first Flee's own "attempts combat first" refusal ordering
    during a triggered duel's own resolution remains the same
    still-unaddressed limitation it always was.

    **``coward_bluff``, closed as of Phase 898** ("entering the duel and
    temper refusing combat, chance 2/3 to avoid the demoralization
    penalty") -- this used to be blocked on the Temper Table's own
    flee-probability/refusal-to-Meet mechanic; ``turn/encounter.py
    resolve_refusal_to_meet()`` is that mechanic now. Only ``state``-
    aware calls apply it (a Temper lookup needs a real ``LeaderState``,
    which the ``state is None`` shortcut path never has): once the loser
    is known, if that side has a real, non-garrison commander, ``resolve_
    refusal_to_meet(loser_leader.temper, is_king=loser_leader.is_king,
    opponent_leads_army=True, rng=rng)`` decides whether "temper refuses
    combat" fires at all (``opponent_leads_army=True`` unconditionally --
    both sides of an active battle duel are real commanders/garrisons by
    construction, never an unarmed bystander [3.12]'s own "doesn't lead
    an army" carve-out was written for), and a second, independent
    ``COWARD_BLUFF_AVOID_DEMORALIZATION_CHANCE = 2/3`` roll (the one
    number this cluster's own AKGEN source states outright) decides
    whether demoralization is actually skipped. **One documented
    interpretation, not a second confirmed fact**: AKGEN's own paraphrase
    names no separate formula for exactly *when* "temper refuses combat"
    triggers inside an already-resolved duel -- reusing [5.6]'s own
    refusal-to-Meet table for the *losing* commander's Temper (rather
    than, say, gating on the duel's own margin) is this phase's own
    reading of "temper refusing combat," revisit if a fuller AKGEN quote
    ever surfaces. Still dormant in every real game today for the same
    reason every sibling feature in this cluster is (``use_real_duel_
    combat`` defaults ``False`` everywhere) -- **not true here**: this
    check runs on the ``estimate_win_probability`` fallback path too,
    since it only needs the *loser*, not real combat resolution, so it is
    live for every ``state``-aware caller today (``turn/turn_processor.py``
    already passes ``state`` to every real Duel).

    **Deliberately still not modeled, one further real, AKGEN-confirmed,
    but genuinely blocked piece of this same cluster:**
    A related, pre-existing (not new) ambiguity: **Charm's own "target
      flees" and Augur Combat's own "caster flees" branches both collapse
      into the same bare ``combat_result.fled`` boolean**, with no
      direction recorded -- applying AKGEN's now-confirmed "Charm escape
      has the same consequence" rule correctly would require knowing
      *which* side fled, and ``_resolve_personal_combat_cast`` doesn't
      carry that today. Safely disambiguating it needs a shared-code
      change touching Challenge/Pursue too, not a narrow Duel-only fix --
      left as its own explicit, documented follow-up rather than guessing
      a direction that would misattribute the penalty half the time.
    """

    if attacker_commander is None or defender_commander is None:
        return _DuelOutcome(None, None, None)
    # The anonymous garrison (or acting) commander cannot be challenged to a duel, in any province (user ruling
    # 2026-12-28, which widens the one of 2026-11-25 about independent provinces): no challenge, no fight and nobody
    # loses the 25%. The attacker's own id is kept for the Marshal/Admiral merit.
    if defender_commander.leader_id is None:
        return _DuelOutcome(attacker_commander.leader_id, None, None)

    attacker_sep: list[SearchTactic] = []
    defender_sep: list[SearchTactic] = []
    challenger_side: str | None = None
    attacker_commander_units = _units_led_by(attacker_armies, attacker_units, attacker_commander.leader_id)
    defender_commander_units = _units_led_by(defender_armies, defender_units, defender_commander.leader_id)

    def _flee_demoralization(side: str) -> _DuelOutcome:
        units_led, units = (
            (attacker_commander_units, attacker_units) if side == "attacker" else (defender_commander_units, defender_units)
        )
        demoralized_by_id = {u.source_id: u for u in apply_duel_demoralization(units_led)}
        for index, unit in enumerate(units):
            if unit.source_id in demoralized_by_id:
                units[index] = demoralized_by_id[unit.source_id]
        return _DuelOutcome(attacker_commander.leader_id, defender_commander.leader_id, side, loser_fled=True)

    if state is not None:
        attacker_sep = _side_special_encounter_plan(state, attacker_commander)
        defender_sep = _side_special_encounter_plan(state, defender_commander)
        # Phase 675: the attacker's own real Special Encounter Plan is the default `duel_maneuvers`
        # whenever the caller doesn't supply one explicitly (a caller-supplied plan overrides it here too).
        if duel_maneuvers is None:
            duel_maneuvers = attacker_sep
        attacker_plan = [t if isinstance(t, SearchTactic) else SearchTactic(t) for t in duel_maneuvers]
        attacker_challenges = _commander_challenges(state, attacker_commander, attacker_plan)
        defender_challenges = _commander_challenges(state, defender_commander, defender_sep)
        challenger_side = "attacker" if attacker_challenges else "defender"
        if not (attacker_challenges or defender_challenges):
            # Phase 1043: both commanders are real, so keep their ids (Marshal/Admiral merit reads them)
            # even though no *personal duel* was triggered.
            return _DuelOutcome(attacker_commander.leader_id, defender_commander.leader_id, None)
        # Each side that is being challenged answers: accept, refuse with a first-tactic Flee, or refuse
        # because of its temper. A commander who explicitly wrote an aggressive plan of his own (and so
        # challenges himself) simply fights. Flee "always works" in a battle, but the troops are disgusted
        # by their commander's cowardice and lose 25% ([5.10]).
        for responder_side in ("defender", "attacker"):
            challenged = attacker_challenges if responder_side == "defender" else defender_challenges
            responder, responder_plan = (
                (defender_commander, defender_sep) if responder_side == "defender" else (attacker_commander, attacker_plan)
            )
            responder_challenges = defender_challenges if responder_side == "defender" else attacker_challenges
            if not challenged or responder_challenges:
                continue
            flees, may_bluff = _challenged_commander_flees(state, responder, responder_plan, rng)
            if flees:
                if may_bluff and rng.random() < COWARD_BLUFF_AVOID_DEMORALIZATION_CHANCE:
                    return _DuelOutcome(
                        attacker_commander.leader_id,
                        defender_commander.leader_id,
                        responder_side,
                        loser_fled=True,
                        bluff="succeeded",
                        challenger_side=challenger_side,
                    )
                outcome = _flee_demoralization(responder_side)
                outcome.bluff = "failed" if may_bluff else None
                outcome.challenger_side = challenger_side
                return outcome
    elif duel_maneuvers:
        first_tactic = duel_maneuvers[0]
        first_maneuver = first_tactic if isinstance(first_tactic, Maneuver) else first_tactic.maneuver
        if first_maneuver is Maneuver.FLEE:
            return _flee_demoralization("attacker")

    combat_result: ChallengeCombatOutcome | None = None
    experience_log: list[tuple[int, Ability, str]] = []
    if use_real_duel_combat and state is not None:
        # Efficiency (Phase 1193): one shared office-holder cache for
        # both sibling Combatants built in this one call -- see
        # cached_office_holder_leader_id()'s own docstring.
        office_cache: dict[Office, int | None] = {}
        attacker_combatant = _commander_combatant(attacker_commander, state, office_cache=office_cache)
        defender_combatant = _commander_combatant(defender_commander, state, office_cache=office_cache)
        attacker_leader = (
            state.leaders.get(attacker_commander.leader_id) if attacker_commander.leader_id is not None else None
        )
        defender_leader = (
            state.leaders.get(defender_commander.leader_id) if defender_commander.leader_id is not None else None
        )
        tactics = [tactic if isinstance(tactic, SearchTactic) else SearchTactic(tactic) for tactic in (duel_maneuvers or [])]
        # Phase 675: the defender's own real Special Encounter Plan is
        # threaded in as `target_tactics`, giving it the same genuine
        # bidirectional Cast-timing agency Phase 674 already built for
        # Challenge/Pursue -- previously the defender was purely
        # passive in a real-combat Duel, regardless of its own plan.
        # Every skill/aptitude rise the two fighters earn below (casts, Melee, Archery) is collected so the
        # report can tell it ("Fusky's experience raised his skill in Melee.").
        with record_experience() as experience_log:
            combat_result = resolve_challenge_combat(
                tactics, attacker_leader, attacker_combatant, defender_leader, defender_combatant, state, rng,
                target_tactics=defender_sep,
                flight_always=True,  # [5.10]: "Fuggire riesce sempre in un duello tra comandanti"
            )
            _award_duel_experience(attacker_leader, defender_leader, combat_result, rng)
            award_combat_cast_experience(state, combat_result.cast_successes, rng)
        # `combat_result.winner is None` also covers a successful Charm/
        # Augur-Combat flee (`combat_result.fled`) -- see this function's
        # own Phase 291 addendum for why that's read as "no duel
        # occurred" rather than a new demoralization outcome.
        # A commander who fled the fight, or was let go after begging (AK.OVR 0xCEA2 marks the two the same way),
        # disgusts his troops ([5.10]).
        got_away = next((marker[1] for marker in combat_result.round_markers if marker[0] == "fled"), None) or next(
            (swing.attacker for swing in combat_result.melee_swings if swing.plea == "mercy"), None
        )
        if got_away is not None:
            outcome = _flee_demoralization("attacker" if got_away == "a" else "defender")
            outcome.combat, outcome.experience, outcome.challenger_side = combat_result, list(experience_log), challenger_side
            return outcome
        if combat_result.winner is None:
            return _DuelOutcome(
                attacker_commander.leader_id, defender_commander.leader_id, None,
                challenger_side=challenger_side, combat=combat_result, experience=list(experience_log),
            )
        attacker_wins_duel = combat_result.winner == "a"
    else:
        attacker_strength = sum(u.effective_strength for u in attacker_commander_units)
        defender_strength = sum(u.effective_strength for u in defender_commander_units)
        attacker_wins_duel = rng.random() < estimate_win_probability(attacker_strength, defender_strength)

    if attacker_wins_duel:
        loser_side = "defender"
        loser_units, target_list, loser_commander = defender_commander_units, defender_units, defender_commander
    else:
        loser_side = "attacker"
        loser_units, target_list, loser_commander = attacker_commander_units, attacker_units, attacker_commander

    # The duel ends with the death of the loser ([5.10]) and his troops, demoralized, lose 25%.
    demoralized_by_id = {u.source_id: u for u in apply_duel_demoralization(loser_units)}
    for index, unit in enumerate(target_list):
        if unit.source_id in demoralized_by_id:
            target_list[index] = demoralized_by_id[unit.source_id]

    return _DuelOutcome(
        attacker_commander.leader_id, defender_commander.leader_id, loser_side, loser_died=True,
        challenger_side=challenger_side, combat=combat_result, experience=list(experience_log),
    )


def _resolve_duel_death(
    state: GameState,
    duel: _DuelOutcome,
    attacker_armies: list[ArmyState],
    defender_armies: list[ArmyState],
    attacker_present_leader_ids: list[int],
    defender_present_leader_ids: list[int],
) -> None:
    """[5.10]: "il duello finisce con la morte di uno dei due comandanti" -- removes the slain
    commander (a King leaves his Heir), gives his magic items to the winner and hands his armies on:
    "a un altro Eroe (se presente) o a un comandante anonimo e privo di Talenti che rientrerà
    nell'ombra appena terminata la battaglia" -- i.e. to the best Tactician among the leaders of his
    side who stand in the province without commanding anything, else they stay unled for the rest of
    the battle. The garrison commander (no ``LeaderState``) has nobody to remove."""

    if duel.loser_side is None:
        return
    if not duel.loser_died:
        if duel.loser_fled:
            # A free Hero ruling an independent province who flees leaves his army to the garrison
            # commander (user ruling 2026-11-25).
            fled_id = (
                duel.attacker_commander_leader_id if duel.loser_side == "attacker" else duel.defender_commander_leader_id
            )
            fled_leader = state.leaders.get(fled_id) if fled_id is not None else None
            fled_province = state.provinces.get(fled_leader.location) if fled_leader is not None else None
            if fled_province is not None and fled_province.owner_kingdom_id is None:
                for army in attacker_armies if duel.loser_side == "attacker" else defender_armies:
                    if army.commanded_by == fled_id:
                        army.commanded_by = None
                        if army.is_skeletal:
                            state.skeletal_orphans[army.army_id] = army.kingdom_id
        return
    attacker_lost = duel.loser_side == "attacker"
    loser_id = duel.attacker_commander_leader_id if attacker_lost else duel.defender_commander_leader_id
    winner_id = duel.defender_commander_leader_id if attacker_lost else duel.attacker_commander_leader_id
    if loser_id is None or loser_id not in state.leaders:
        return
    losing_armies = attacker_armies if attacker_lost else defender_armies
    present_ids = attacker_present_leader_ids if attacker_lost else defender_present_leader_ids
    led_army_ids = [army.army_id for army in losing_armies if army.commanded_by == loser_id]

    state.remove_leader(loser_id)
    if winner_id is not None and winner_id in state.leaders:
        duel.looted_item_ids = [item.item_id for item in loot_defeated_leader(state, winner_id=winner_id, loser_id=loser_id)]

    replacements = [
        state.leaders[leader_id]
        for leader_id in present_ids
        if leader_id in state.leaders and not state.armies_commanded_by(leader_id)
    ]
    if replacements:
        successor = max(
            replacements, key=lambda leader: (effective_skill_level(state, leader, Ability.TACTICAL), -leader.leader_id)
        )
        successor_kingdom = state.kingdoms.get(successor.kingdom_id) if successor.kingdom_id is not None else None
        successor_is_undead = successor.alignment is Alignment.UNDEAD or (
            successor.is_king and successor_kingdom is not None and successor_kingdom.alignment is Alignment.UNDEAD
        )
        for army_id in led_army_ids:
            if army_id in state.armies:
                if state.armies[army_id].is_skeletal and not successor_is_undead:
                    # Skeletons only follow an Undead leader: otherwise they dig their own grave ([4.2.5]).
                    state.skeletal_orphans[army_id] = state.armies[army_id].kingdom_id
                    continue
                state.armies[army_id].commanded_by = successor.leader_id


@dataclass(slots=True, frozen=True)
class _PursuitSide:
    """What one side's strength is worked out from when its armies are chased, or give chase ([7.3])."""

    armies: list[ArmyState]
    combat_ability_level: int = 0
    combat_ability_mastery_bonus: float = 0.0
    own_explored_percent: int = 0
    explored_by_kingdom: Mapping[int, int] | None = None
    opponent_kingdom_ids: frozenset[int] = frozenset()
    explorer_find_water: bool = False


def _apply_pursuit(
    losing_armies: list[ArmyState],
    winner_columns: list[Column],
    state: GameState,
    terrain: Terrain,
    report: BattleReport,
    rng: random.Random,
    *,
    province_coord: HexCoord,
    loser_side: _PursuitSide,
    winner_side: _PursuitSide,
    is_island: bool = False,
    illusory_terrain: Terrain | None = None,
    illusory_terrain_enhanced: bool = False,
    skeletal_fervour: bool = False,
) -> set[int]:
    """[7.3]: the winners chase the retreating armies (``turn/pursuit.py resolve_pursuit()``). As in the original
    (``Army_Str`` called again for each catch, AK.OVR 0x692F-0x6B61; user ruling 2026-12-26) both strengths are the
    ones of a battle: the fleeing army as a defender one quality level down, the pursuer not as a defender, each with
    terrain, home province, exploration and its side commander's Tactics. Fanaticism, luck, the column's formation
    and the Elephants' compression do not enter; the Nemesis is the other army of the pair (``resolve_pursuit()``).
    Returns the ids of the armies destroyed."""

    def unit_of(army: ArmyState, side: _PursuitSide, *, is_defender: bool) -> BattleUnit:
        unit = _build_battle_units(
            [army], state, is_defender=is_defender, terrain=terrain, province_coord=province_coord, rng=rng,
            combat_ability_level=side.combat_ability_level,
            combat_ability_mastery_bonus=side.combat_ability_mastery_bonus,
            own_explored_percent=side.own_explored_percent, explored_by_kingdom=side.explored_by_kingdom,
            opponent_kingdom_ids=side.opponent_kingdom_ids, is_island=is_island,
            illusory_terrain=illusory_terrain, illusory_terrain_enhanced=illusory_terrain_enhanced,
            explorer_find_water=side.explorer_find_water, camel_corps_armies=side.armies or [army],
            skeletal_fervour=skeletal_fervour,
            # A wild army that is not one of the side's own was called in by a summoning item.
            summoned_wild=army.kingdom_id is None and army.army_id not in {own.army_id for own in side.armies},
        )[0]
        if army.army_type is ArmyType.ELEPHANTS and unit.elephant_roll is not None:
            unit = replace(
                unit, effective_strength=unit.effective_strength / elephants_battle_compression(unit.elephant_roll)
            )
        return unit

    retreating_units = [
        unit_of(
            replace(army, quality=Quality(max(int(Quality.DEPLETED), int(army.quality) - 1))), loser_side,
            is_defender=True,
        )
        for army in losing_armies
    ]

    chasing: dict[int, float] = {}

    def pursuer_strength(unit: BattleUnit) -> float:
        army = state.armies.get(unit.source_id) if unit.source_id is not None else None
        if army is None:
            return unit.effective_strength
        if unit.source_id not in chasing:
            chasing[unit.source_id] = unit_of(army, winner_side, is_defender=False).effective_strength
        return chasing[unit.source_id]

    outcomes = resolve_pursuit(winner_columns, retreating_units, terrain, rng, pursuer_strength)

    destroyed_ids = {o.target.source_id for o in outcomes if o.target_destroyed}
    for outcome in outcomes:
        if outcome.pursuer.source_id is not None and outcome.target.source_id is not None:
            report.pursuit_outcomes.append((outcome.pursuer.source_id, outcome.target.source_id, outcome.target_destroyed))
    for army_id in destroyed_ids:
        report.pursuit_destroyed_army_ids.append(army_id)
        destroyed_army = state.armies[army_id]
        _destroy_army_in_battle(destroyed_army, state, report, destroyed_army.location)
    return destroyed_ids


def _record_race_title_merit(
    state: GameState, commander_leader_id: int | None, armies: list[ArmyState], *, won: bool
) -> None:
    """The 11 race titles' own ``Tit_Pts`` (``turn/race_titles.py``): for every army of a titled race on a side,
    its supreme commander gets +1 if the side won, and 2 points to subtract if it lost (the score is ``won - 2 *
    lost``, doubled for a commander of that same race). The commander of the side takes them all (user ruling
    2026-11-26); an unled side credits nobody. A unit's race is the one it fights as."""

    if commander_leader_id is None:
        return
    commander = state.leaders.get(commander_leader_id)
    if commander is None:
        return
    for army in armies:
        race = derive_army_race(state, army)
        if race not in RACE_TITLE_OFFICE:
            continue
        tally = commander.race_title_tally.setdefault(race, RaceTitleTally())
        if won:
            tally.front_line_battles_won_points += 1
        else:
            tally.front_line_battles_lost_points += 1


def _record_battle_merit(
    state: GameState,
    terrain: Terrain,
    battle_result: BattleResult,
    attacker_commander_leader_id: int | None,
    defender_commander_leader_id: int | None,
    attacker_armies: list[ArmyState],
    defender_armies: list[ArmyState],
) -> None:
    """Phase 254: rulebook page 51's Marshal/Admiral formula
    (``turn/merit_points.py``'s own module docstring, "TABELLA DELLE
    CARICHE IMPERIALI") -- credits the winning side's own commander,
    debits the losing side's, for a battle *commanded* by each. Closes
    the gap that formula's own docstring flagged: "no battle-outcome
    call site in this project attributes a fought battle to a specific
    commanding leader's cumulative Merit Point history yet."

    Only a side's own Supreme Commander (Phase 30/49's real duel-commander
    selection -- ``None`` for an unled side, e.g. the defender's own
    garrison-commander fallback, rulebook [7.1]: "has no abilities") has a
    ``LeaderState.merit_tally`` to credit or debit; an unled side's
    outcome simply isn't a "battaglia comandata" (a battle *commanded*)
    for anyone, so nothing is recorded for it -- not a guess, the
    rulebook phrase itself supplies the condition.

    A ``"tie"`` result (``BattleResult.winner``, ``turn/battle_resolution.py``)
    records nothing for either side: the rulebook's own "vinta"/"persa"
    wording doesn't address a tie, so this stays a documented no-op
    rather than a guessed reading -- the same category of gap
    ``merit_point_tiebreak_key()``'s own kingdom-less-Hero ``(0, 0)``
    fallback already documents.

    **Phase 308**: the flat "+1 per enemy unit if won, -1 per own unit
    if lost" rule quoted above is superseded by a real, sourced quality
    table (``turn/merit_points.py MARSHAL_QUALITY_POINTS``/
    ``battle_quality_points()``, Regolamento AK.txt's own "NUOVE REGOLE"
    appendix) -- this function now sums that table over the *entire*
    losing side's own committed ``ArmyState`` list, not just casualties:
    the rulebook text credits the quality of the army *fought*, and
    double-counting against the battle's own separate quality-change/
    elimination outcome would misread "la qualità delle unità sconfitte"
    as "casualties inflicted," a different, unstated claim -- the same
    "count everything fielded" reading this function's own pre-Phase-308
    version already established. The losing side's own armies (used for
    the winner's credit) and the same armies again (for the loser's own
    debit) are the same list by construction (one side's army *is* the
    other's enemy) -- a single ``points`` total serves both below.
    ``battle_quality_points()``'s own ``is_attacker`` flag reads whether
    the *losing* side was the attacker (needed for the Garrison
    modifier), independent of who won.
    """

    if battle_result.winner == "tie":
        return

    is_naval = terrain is Terrain.SEA
    if battle_result.winner == "attacker":
        winner_leader_id = attacker_commander_leader_id
        loser_leader_id = defender_commander_leader_id
        losing_armies, losing_side_is_attacker = defender_armies, False
    else:
        winner_leader_id = defender_commander_leader_id
        loser_leader_id = attacker_commander_leader_id
        losing_armies, losing_side_is_attacker = attacker_armies, True

    points = sum(
        battle_quality_points(army.army_type, army.quality, is_attacker=losing_side_is_attacker)
        for army in losing_armies
    )

    winning_armies = attacker_armies if battle_result.winner == "attacker" else defender_armies
    _record_race_title_merit(state, winner_leader_id, winning_armies, won=True)
    _record_race_title_merit(state, loser_leader_id, losing_armies, won=False)

    if winner_leader_id is not None:
        winner_leader = state.leaders.get(winner_leader_id)
        if winner_leader is not None:
            if is_naval:
                winner_leader.merit_tally.naval_battles_won_points += points
            else:
                winner_leader.merit_tally.land_battles_won_points += points

    if loser_leader_id is not None:
        loser_leader = state.leaders.get(loser_leader_id)
        if loser_leader is not None:
            if is_naval:
                loser_leader.merit_tally.naval_battles_lost_points += points
            else:
                loser_leader.merit_tally.land_battles_lost_points += points


def _direct_destruction_probabilities(battle_result: BattleResult) -> dict[int, float]:
    """Phase 371: for each column with a real winner, the real,
    confirmed probability (``turn/combat.py direct_destruction_
    probability``, Phase 347/348) that its losing side's own front-line
    unit -- "the alive, first-line loser of its column" the source's own
    eligibility rule names -- is destroyed outright in the direct
    contest, keyed by that unit's own ``army_id``.

    A per-column tie (``bres == 0``) has no loser and contributes
    nothing. Only each column's own front unit (index 0, the same unit
    ``turn/battle_line.py column_strength`` already treats as "first
    line") is eligible -- a second-line unit was never in contention for
    this column's own contest.
    """

    probabilities: dict[int, float] = {}
    for column in battle_result.columns:
        if column.bres == 0:
            continue
        attacker_front = column.attacker_units[0]
        defender_front = column.defender_units[0]
        attacker_speed = army_speed(attacker_front.army_type)
        defender_speed = army_speed(defender_front.army_type)
        if column.bres > 0:
            loser_unit, winner_speed, loser_speed = defender_front, attacker_speed, defender_speed
        else:
            loser_unit, winner_speed, loser_speed = attacker_front, defender_speed, attacker_speed
        if loser_unit.source_id is None:
            continue
        probabilities[loser_unit.source_id] = direct_destruction_probability(column.bres, winner_speed, loser_speed)
    return probabilities


def _apply_wingman_merit(state: GameState, battle_result: BattleResult) -> None:
    """Phase 444: Air Force Commander (Office.WINGMAN, id 48) merit --
    ``AKGEN_reverse_engineering_report (2).md`` SS19. Per unit-vs-unit
    column contest resolved in battle (the same granularity ``_direct_
    destruction_probabilities`` already reads): ``+1`` to the leader
    commanding a winning Dragons/Eagles unit, ``-1`` to the leader
    commanding a losing one. ``OVERFLIGHT_AIR`` (Dragons + Eagles only,
    Vampires excluded) is an exact match for the real ``Air_Unit(army,
    false)`` predicate's own literal ``false`` flag -- no new constant
    needed. Independent per column; the opposing unit need not itself be
    an air unit, and neither side needs multipliers of any kind. A unit
    with no commanding leader (``ArmyState.commanded_by is None``, or no
    matching army/leader record at all) credits nobody, matching the
    real ``aleader = 255`` no-op.
    """

    for column in battle_result.columns:
        if column.bres == 0:
            continue
        attacker_front = column.attacker_units[0]
        defender_front = column.defender_units[0]
        if column.bres > 0:
            winner_unit, loser_unit = attacker_front, defender_front
        else:
            winner_unit, loser_unit = defender_front, attacker_front

        for unit, delta in ((winner_unit, 1), (loser_unit, -1)):
            if unit.army_type not in OVERFLIGHT_AIR or unit.source_id is None:
                continue
            army = state.armies.get(unit.source_id)
            if army is None or army.commanded_by is None:
                continue
            leader = state.leaders.get(army.commanded_by)
            if leader is None:
                continue
            leader.merit_tally.air_combat_merit += delta


def _column_formation_divisors(own: Column, other: Column, *, combined_arms: bool) -> list[int]:
    """The line divisor of each army of one column, front to back, for the post-battle quality roll, placed the way the
    original places them (``AK.OVR 0x9607``-``0xA208``): 1 for the front line, doubling with every line behind it.

    Some armies count as front line (divisor 1) although they stand behind, and take no line of their own, so whoever
    follows moves up:

    - a flying army (Dragons, Eagles) with an enemy army facing it, or a sea one (Whales, Mermen) facing another;
    - an army that goes round the enemy on a flank (``BattleUnit.outflanking``);
    - the army attacked from above, the one facing an enemy flying army.

    The second line also counts as front line when its side fights with combined arms and it is of another type than
    the army ahead of it. A flying or sea army with nobody to face queues behind the others of its kind (1, 2, 4...).
    One held back by its commander's Druidism (``druidic_rear_targeting_blocked``) is an ordinary army."""

    divisors: list[int] = []
    lines = 0  # the lines already taken
    queued = {"air": 0, "sea": 0}
    for index, unit in enumerate(own):
        facing = other[index] if index < len(other) else None
        facing_group = None if facing is None else overflight_group(facing.army_type)
        group = None if unit.druidic_rear_targeting_blocked else overflight_group(unit.army_type)
        if group is not None:
            meets_an_enemy = facing is not None if group == "air" else facing_group == "sea"
            if meets_an_enemy:
                divisors.append(1)
            else:
                divisors.append(1 << min(6, queued[group]))
                queued[group] += 1
        elif (facing_group == "air" and not facing.druidic_rear_targeting_blocked) or unit.outflanking:
            divisors.append(1)
        elif combined_arms and lines == 1 and index > 0 and unit.army_type != own[index - 1].army_type:
            divisors.append(1)
            lines += 1
        else:
            divisors.append(1 << min(6, lines))
            lines += 1
    return divisors


def _formation_divisors(
    battle_result: BattleResult, *, attacker_combined_arms: bool = False, defender_combined_arms: bool = False
) -> dict[int, int]:
    """Each army's line divisor (``_column_formation_divisors``), keyed by ``army_id``."""

    divisors: dict[int, int] = {}
    for column in battle_result.columns:
        for own, other, combined_arms in (
            (column.attacker_units, column.defender_units, attacker_combined_arms),
            (column.defender_units, column.attacker_units, defender_combined_arms),
        ):
            for unit, divisor in zip(own, _column_formation_divisors(own, other, combined_arms=combined_arms)):
                if unit.source_id is not None:
                    divisors[unit.source_id] = divisor
    return divisors


def _column_results(battle_result: BattleResult) -> dict[int, int]:
    """The result of each army's own column as its side sees it (``BRES``: positive won, zero even, negative lost)."""

    results: dict[int, int] = {}
    for column in battle_result.columns:
        for sign, units in ((1, column.attacker_units), (-1, column.defender_units)):
            for unit in units:
                if unit.source_id is not None:
                    results[unit.source_id] = sign * column.bres
    return results


def _roll_quality_of_side_that_held(
    army: ArmyState,
    report: BattleReport,
    rng: random.Random,
    *,
    column_result: int,
    lost_the_battle: bool,
    formation_divisor: int,
    score: int,
) -> None:
    """The quality roll when the beaten side holds its ground: each army answers for its own column. Won or even, it
    may rise, whichever side it is on; lost, it may fall if its side lost the battle, and nothing happens otherwise."""

    if column_result >= 0 or lost_the_battle:
        _roll_army_quality(
            army, report, rng, rising=column_result >= 0, formation_divisor=formation_divisor, score=score
        )
        return
    quality = real_quality(army)
    report.quality_changes[army.army_id] = QualityChange(old=quality, new=quality)


def _qual_modfr_score_by_army_id(
    armies: list[ArmyState],
    state: GameState,
    *,
    terrain: Terrain,
    province_coord: HexCoord,
    explorer_find_water: bool,
) -> dict[int, int]:
    """Phase 932: each army's own real `Qual_Modfr` score, keyed by
    `army_id`, for `turn/aftermath.py roll_quality_change`'s own `score`
    parameter (rulebook [7.5]'s post-battle quality-*gain* multiplier).

    **Supersedes Phase 423's `_column_bres_by_army_id` outright --
    that function's own "BRES assumed to be P" guess is now disproven,
    not just superseded.** A user-supplied reverse-engineering document
    (`BRESOK.md`, disassembling `AK.EXE`/`AK.OVR` at the byte level --
    contradicting Phase 922's own "no raw binary available, ever" claim,
    which this addendum retracts) traces the gain multiplier's real
    input through two separate far calls: `AK.OVR` address `0x59AF`-
    `0x59C3` computes `threshold = 100 + 40*P` and compares it against a
    *fresh* `Random(100)` draw (`JGE` at `0x59C3`) -- exactly reproducing
    this project's own pre-existing `MERIT_MULTIPLIER`/
    `quality_gain_merit_multiplier` shape (`100+40*0=100%`,
    `100+40*(-1)=60%`, `100+40*(-2)=20%`, clamped `0%` below that) with
    no change needed there. `P` itself is computed by a *different* far
    call, `AK.OVR 0x212D` -> `AK.EXE 35EB:2C42` (raw `0x43192`-
    `0x431FD`), a function `BRESOK.md` traces back to `RUMORS.PAS`'s own
    real call `Qual_Modfr(an,ldr,kng,oppkng,((pt = Desert) and (not
    campres)))` -- fully deterministic, no RNG inside its own body, and
    definitively *not* `column_bres` (a different far call entirely,
    `0x1135`, computed from the battle's own random luck draws). Its
    body (`0x43192`-`0x431FD`) is `P = A - B - thirsty` when leader-id
    `>= 254` (no leader/garrison), else `P = A - B + C - thirsty`, where
    `A = helper_430CC(context)` (0 or 1), `B = helper_42E82(unit,
    leader)` (a penalty), `C = helper_43036(unit,leader)` (0 or 1
    bonus) -- `BRESOK.md` disassembles these three helpers' raw bytes
    but does not itself name what each one means semantically.

    This project already has an independent, semantically-named
    reconstruction of that exact same modifier list: `turn/army_quality.py
    compute_army_modified_quality()` (Phase 279, built by cross-referencing
    the ARMIES report's own real "Modified Quality" column against real
    report data, not by disassembling `Qual_Modfr` itself) uses
    `desert_without_camels` (-1), `is_home_province` (+1), a Druidic
    shortfall penalty, and a race-item bonus (+1, but *only* when
    `army.commanded_by is not None`) -- the last condition matches
    `BRESOK.md`'s own "`C` skipped when leader `>= 254`" clause exactly,
    which is why this function reuses `turn/strength.py
    quality_modifier_delta()` (itself split out of `modified_quality()`
    for this exact reuse) rather than re-deriving the mapping from
    scratch: `A` = home-province, `B` = Druidic shortfall, `C` =
    race-item bonus, `thirsty` = desert-without-camels. Not 100%
    name-confirmed against the raw helper bytes themselves, but strongly
    evidenced by the structural match, and reuses code this project
    already trusted for an unrelated report column.

    `desert_without_camels`/`is_home_province`/`druidic_shortfall`/
    `race_item_bonus` are each computed exactly as `_build_battle_units`
    already computes them for the same army (province_coord-based home
    check, same camel-corps/Find-Water carve-out, same
    `druidic_shortfall_for`, same `RACE_LEADERSHIP_TREASURE` check) --
    deliberately duplicated rather than threaded through as extra
    `BattleUnit` fields, since `_build_battle_units` builds *combat*
    units (no `army_id` back-reference needed beyond `source_id`) while
    this function needs a plain `army_id`-keyed dict computed once,
    orthogonally to unit-building. `is_fanatical` is deliberately
    excluded -- `Qual_Modfr`'s own real signature has no fanatical-flag
    argument, see `quality_modifier_delta()`'s own docstring.
    """

    scores: dict[int, int] = {}
    # Efficiency: shared by every army on this side (doesn't depend on
    # the loop variable at all), so this is hoisted above the loop
    # instead of rescanning `armies` once per army -- was O(armies^2).
    camel_corps_present = any(a.army_type is ArmyType.CAMEL_CORPS for a in armies)
    # Efficiency: see _build_battle_units()'s own identical note --
    # king_druidic_shortfall_for()'s result only depends on (army_race,
    # province_coord), shared across every unled army of the same race.
    king_shortfall_cache: dict[tuple[Race, HexCoord], int] = {}
    for army in armies:
        # Bug fix (crash): same root cause as _build_battle_units()'s own
        # fix -- an unowned mercenary (`army.kingdom_id is None`) has no
        # Kingdom to read a race/home-province from. Same fallbacks: no
        # home province, and MONSTROUS_ARMY_RACE for an army type with a
        # fixed, intrinsic race else `None` (no sourced race -- not a
        # guess).
        kingdom = state.kingdoms.get(army.kingdom_id) if army.kingdom_id is not None else None
        army_race = derive_army_race(state, army)
        is_home = kingdom is not None and province_coord == kingdom.home_province
        desert_without_camels = terrain is Terrain.DESERT and not explorer_find_water and not camel_corps_present
        druidic_shortfall = druidic_shortfall_for(
            army, state, army_race, province_coord, king_shortfall_cache=king_shortfall_cache
        )
        race_item_bonus = race_item_bonus_for(state, army_race, army.commanded_by)
        scores[army.army_id] = quality_modifier_delta(
            desert_without_camels=desert_without_camels,
            is_home_province=is_home,
            druidic_shortfall=druidic_shortfall,
            race_item_bonus=race_item_bonus,
        )
    return scores


def _apply_werebeast_bites(
    battle_result: BattleResult, state: GameState, rng: random.Random, bite_log: list[tuple[int, int]] | None = None
) -> None:
    """The Werebeast bite, after the original's post-battle position loop (``AK.OVR`` 0x66B1-0x6747, SAY.PAS
    ``_BBite``): for the front-line unit of the side that LOST a column (not a tie), facing the front-line unit of the
    winning side -- **user ruling 2026-12-12: only the units that fight directly bite and are bitten** (the original
    walks every formation position; the meaning of the per-position state flag it compares with 1 is not decoded, and
    the contact reading was chosen). If the loser is not a Fleet and is of a humanoid race, ``Random(6) < |bres|`` (the
    margin of the column, 1..5) makes the roll; when the winner is Werebeasts the loser is bitten and its army queued
    in ``GameState.werebeast_bitten_army_ids`` for the transformation at the end of the turn
    (``_apply_werebeast_transformations``). The rulebook's "circa 40%" is this margin/6 chance on average.
    ``bite_log`` collects (biter army id, bitten army id) for the report.

    The original only reaches this check for units that survived the contest (a destroyed army is never bitten):
    ``fight_battle`` drops the bites of armies the battle removed. A pair whose winner is not Werebeasts makes no roll
    here (the original rolls first, then looks at the pursuer: the same odds, without wasting random numbers).
    """

    for column in battle_result.columns:
        if column.bres == 0:
            continue
        winners = column.attacker_units if column.bres > 0 else column.defender_units
        losers = column.defender_units if column.bres > 0 else column.attacker_units
        if not winners or not losers:
            continue
        biter, unit = winners[0], losers[0]
        if not unit.is_humanoid_race or unit.army_type is ArmyType.FLEET or unit.source_id is None:
            continue
        if biter.army_type is not ArmyType.WEREBEASTS:
            continue
        if int(rng.random() * 6) < abs(column.bres):
            state.werebeast_bitten_army_ids.add(unit.source_id)
            if biter.source_id is not None and bite_log is not None:
                bite_log.append((biter.source_id, unit.source_id))


MONSTER_SUMMONING_INVASION_DEFECTION_CHANCE = 0.33
MONSTER_SUMMONING_PLAYER_LED_DEFECTION_CHANCE = 0.165


def side_has_present_leader_with_ability(
    state: GameState, province_coord: HexCoord, kingdom_ids: frozenset[int], ability: AdvancedAbility
) -> bool:
    """Find Water (Phase 511): "If the Explorer is present at a battle" --
    read literally as *any* leader physically located (``LeaderState.
    location``) in the battle province who belongs to one of this side's
    kingdoms and already holds ``ability``, not specifically the side's
    own Supreme Commander (the rulebook says "present," not
    "commanding," unlike ``combat_ability_level``/``duellist_side`` above).

    Made public (dropped the leading underscore) so ``turn/army_quality.py
    compute_army_modified_quality()`` can reuse it verbatim for the same
    Find Water carve-out on its peacetime desert-without-camels check,
    the same "reuse instead of re-deriving" convention this module's own
    ``druidic_shortfall_for()``/``king_druidic_shortfall_for()`` already
    established.
    """

    return any(
        leader.kingdom_id in kingdom_ids and leader.location == province_coord and ability in leader.advanced_abilities
        for leader in state.leaders.values()
    )


def _apply_monster_summoning_aid(
    units: list[BattleUnit],
    commander: Commander | None,
    state: GameState,
    province_coord: HexCoord,
    bounds: MapBounds,
    *,
    is_defender: bool,
    terrain: Terrain,
    combat_ability_level: int,
    combat_ability_mastery_bonus: float = 0.0,
    apply_fanaticism: bool,
    own_explored_percent: int,
    explored_by_kingdom: Mapping[int, int] | None = None,
    opponent_kingdom_ids: frozenset[int],
    is_island: bool,
    illusory_terrain: Terrain | None = None,
    illusory_terrain_enhanced: bool = False,
    rng: random.Random,
    explorer_find_water: bool = False,
    side_armies: list[ArmyState] | None = None,
    duellist_side: bool = False,
    alignment_king_office: Office | None = None,
    race_fanatic_units: list[tuple[int, Race, int]] | None = None,
    defections: list[tuple[str, int, bool]] | None = None,
) -> None:
    """AKGEN's own confirmed `battle_engine.special_events` "Dragon/Eagle/
    Whale summoning item" row: "adjacent unled matching units aid the
    bearer" -- a side's Supreme Commander holding one of `models/
    treasure.py MONSTER_SUMMONING_TREASURE`'s three race-matching items
    (the same "commander only, no King-substitution carve-out" convention
    `RACE_LEADERSHIP_TREASURE`/`turn/army_quality.py` already established
    for this codebase) draws aid from every *unled* (`ArmyState.
    commanded_by is None`) army of the matching monstrous race
    (`models/army_type.py MONSTROUS_ARMY_RACE`) sitting in a province
    directly adjacent (`turn/movement.py neighbors`) to the battle
    province.

    Each eligible adjacent army rolls independently: AKGEN's own
    confirmed 33% chance during an "invasion" -- read here as
    `ArmyState.kingdom_id is None`, this project's own Phase 97 mercenary
    /unclaimed-army convention for a population with no strategic owner
    at all, since AKGEN never defines "invasion" any more precisely than
    that -- or half that, 16.5%, if the army is player-led (`kingdom_id
    is not None`: it belongs to a kingdom even though it currently has no
    personal field commander).

    A successful roll contributes that army's battle strength to this
    side for this battle only, then appends the resulting unit directly
    to `units`. A player-led aiding army is built via the same
    `_build_battle_units` machinery as every other unit on the side (it
    has a real owning `KingdomState` to derive terrain/ability/
    exploration/fanaticism/home-province context from, same as any other
    army of that kingdom). A truly wild (`kingdom_id is None`) aiding
    army has no `KingdomState` to derive any of that from, so it gets a
    bare `compute_effective_strength` call instead -- quality and terrain
    only, plus the same side-wide `combat_ability_level`/exploration
    figures already uniformly applied to every unit on the side, with no
    kingdom-derived bonuses (home province, race item, fanaticism,
    Druidic shortfall) since none of those have any meaning for a
    population that was never anyone's army.

    Either way, the aiding `ArmyState` is deliberately never added to
    `attacker_armies`/`defender_armies` (the lists `fight_battle` uses
    for post-battle quality-change/retreat/destruction) -- matching
    AKGEN's own "aid the bearer" wording, not "join the bearer's army":
    the aiding army experiences none of a real participant's post-battle
    consequences.

    **Phase 1043 bug fix -- `side_armies`/`duellist_side`/
    `alignment_king_office`/`race_fanatic_units`**: a player-led aiding
    army's own nested `_build_battle_units()` call used to build it in
    total isolation (`[army]` alone), unlike every other unit on the
    side. Without `side_armies` (passed through as `camel_corps_armies`),
    the desert-without-camels check saw only this one non-Camel-Corps
    unit, wrongly penalizing it even when the side's own real armies
    include a Camel Corps. Without the other three, an eligible
    Duellist-/alignment-King-commanded side could never have this aid
    unit selected for that bonus, and a successful title-fanaticism roll
    for it was never recorded for `report/turn_report.py`'s own
    `RACE_FANATICISM_TITLE` narration. All four default to the prior
    (buggy) behavior only when omitted -- every real caller (`fight_
    battle`) now passes its own real values.
    """

    if commander is None or commander.leader_id is None:
        return
    held_treasures = {item.treasure for item in state.items_held_by(commander.leader_id)}
    matching_race = next(
        (race for race, treasure in MONSTER_SUMMONING_TREASURE.items() if treasure in held_treasures),
        None,
    )
    if matching_race is None:
        return
    matching_army_type = next(
        (army_type for army_type, race in MONSTROUS_ARMY_RACE.items() if race is matching_race),
        None,
    )
    if matching_army_type is None:
        return

    for neighbor_coord in neighbors(province_coord, bounds):
        for army in state.armies_at(neighbor_coord):
            if army.army_type is not matching_army_type or army.commanded_by is not None:
                continue
            if army.kingdom_id is None:
                defection_chance = MONSTER_SUMMONING_INVASION_DEFECTION_CHANCE
            else:
                defection_chance = MONSTER_SUMMONING_PLAYER_LED_DEFECTION_CHANCE
            defected = rng.random() < defection_chance
            if defections is not None:
                defections.append(("defender" if is_defender else "attacker", army.army_id, defected))
            if not defected:
                continue
            if army.kingdom_id is None:
                strength = compute_effective_strength(
                    matching_army_type, matching_race, army.quality, terrain,
                    is_defender=is_defender, combat_ability_level=combat_ability_level,
                    combat_ability_mastery_bonus=combat_ability_mastery_bonus,
                    own_explored_percent=_summoned_wild_explored_percent(own_explored_percent, explored_by_kingdom),
                    is_island=is_island,
                    illusory_terrain=illusory_terrain,
                    illusory_terrain_enhanced=illusory_terrain_enhanced,
                )
                units.append(
                    BattleUnit(
                        matching_army_type,
                        strength,
                        source_id=army.army_id,
                        quality=army.quality,
                        is_skeletal=army.is_skeletal,
                        kingdom_id=None,
                        commanded_by=None,
                    )
                )
            else:
                units.extend(
                    # Phase 1043 bug fix -- this nested call used to build
                    # the aid unit in total isolation: `armies=[army]`
                    # alone made the desert-without-camels check (see
                    # _build_battle_units()'s own docstring, "checked once
                    # per side... if this side's armies include no Camel
                    # Corps") see only this one non-Camel-Corps unit,
                    # wrongly penalizing it even when the side's own real
                    # armies (now passed separately as camel_corps_armies)
                    # include a Camel Corps. Omitting duellist_side/
                    # alignment_king_office/race_fanatic_units also meant
                    # an eligible Duellist- or alignment-King-commanded
                    # side could never have this aid unit selected for
                    # that bonus, and a successful title-fanaticism roll
                    # for it was never recorded for report/turn_report.py's
                    # own RACE_FANATICISM_TITLE narration -- unlike every
                    # unit the main per-side _build_battle_units() call
                    # builds (see fight_battle()'s own call sites).
                    _build_battle_units(
                        [army], state, is_defender=is_defender, terrain=terrain, province_coord=province_coord,
                        rng=rng, combat_ability_level=combat_ability_level,
                        combat_ability_mastery_bonus=combat_ability_mastery_bonus,
                        apply_fanaticism=apply_fanaticism,
                        own_explored_percent=own_explored_percent,
                        explored_by_kingdom=explored_by_kingdom,
                        opponent_kingdom_ids=opponent_kingdom_ids, is_island=is_island,
                        illusory_terrain=illusory_terrain,
                        illusory_terrain_enhanced=illusory_terrain_enhanced,
                        explorer_find_water=explorer_find_water,
                        camel_corps_armies=side_armies,
                        duellist_side=duellist_side,
                        alignment_king_office=alignment_king_office,
                        race_fanatic_units=race_fanatic_units,
                    )
                )


# Phase 661: the 7 alignment-King titles' own "supreme commander ->
# fanatic front-line unit" bonus (see _build_battle_units()'s own Phase
# 661 addendum). `turn/merit_points.py _alignment_king_merit_points()`
# gates each office to exactly one real Alignment, matching this table.
_ALIGNMENT_KING_OFFICE: dict[Alignment, Office] = {
    Alignment.DIVINE: Office.DIVINE_KING,
    Alignment.GOOD: Office.GOOD_KING,
    Alignment.DRUID: Office.DRUID_KING,
    Alignment.NEUTRAL: Office.NEUTRAL_KING,
    Alignment.PAGAN: Office.PAGAN_KING,
    Alignment.EVIL: Office.EVIL_KING,
    Alignment.UNDEAD: Office.UNDEAD_KING,
}


def _skeletal_army_under_undead(state: GameState, army: ArmyState, kingdom: "KingdomState | None") -> bool:
    """A skeletal army "under an Undead King" (user ruling 2026-12-10): its Kingdom is Undead-aligned AND its
    commander is an Undead character too. An Evil (or other non-Undead) commander of an Undead Kingdom, or an
    uncommanded army, gets no automatic fanaticism."""

    if kingdom is None or kingdom.alignment is not Alignment.UNDEAD or army.commanded_by is None:
        return False
    commander = state.leaders.get(army.commanded_by)
    return commander is not None and commander.alignment is Alignment.UNDEAD


def _alignment_king_office_for(state: GameState, commander_leader: LeaderState | None) -> Office | None:
    """Which of the 7 alignment-King offices (if any) ``commander_leader``
    currently holds -- ``None`` for a garrison commander (``leader_id=
    None``, no ``LeaderState``), a kingdomless leader, or a leader whose
    own Kingdom's Alignment isn't one of the 7 (e.g. Mechanical/Special)
    or who simply isn't the current title-holder. One real
    ``resolve_office_holder()`` call, not a 7-office scan -- since the
    offices are mutually exclusive per leader (see the module-level
    ``_ALIGNMENT_KING_OFFICE`` comment), the commander's own Kingdom
    Alignment already narrows it to at most one office to check.
    """

    if commander_leader is None or commander_leader.kingdom_id is None:
        return None
    kingdom = state.kingdoms.get(commander_leader.kingdom_id)
    if kingdom is None:
        return None
    office = _ALIGNMENT_KING_OFFICE.get(kingdom.alignment)
    if office is None:
        return None
    holder = resolve_office_holder(state, office)
    return office if holder is not None and holder.leader_id == commander_leader.leader_id else None


def _supreme_commander_exploration_override(
    state: GameState, commander_leader: LeaderState | None, terrain: Terrain
) -> int | None:
    """Phase 662: Admiral/Druid King's own shared "always 100% exploration
    for this side" bonus -- ``models/office.py OFFICE_TITLE_DESCRIPTION``:
    Admiral -- "in any sea battle where < is the supreme commander,
    provincial exploration will always be treated as being 100%";
    Druid King -- the identical clause for "any land battle." Same real
    land/sea split `_combat_ability_for_terrain()` already uses (Naval vs
    Tactical) -- Admiral's own text was outside the Phase 660 audit's own
    scope (it only checked the 39 non-core titles), found while wiring
    Druid King's half of this exact shared mechanic; shipping both
    together rather than leaving Admiral's own identical, equally-real
    clause unwired.

    Returns ``100`` (the real, sourced value -- confirmed against
    ``turn/strength.py exploration_advantage_multiplier()``'s own real
    formula, where `100` gives exactly the rulebook's own stated +25%
    maximum, not a guessed round number) when eligible, else ``None`` (no
    override -- the caller keeps this side's own real accumulated
    percentage).
    """

    if commander_leader is None:
        return None
    office = Office.ADMIRAL if terrain is Terrain.SEA else Office.DRUID_KING
    holder = resolve_office_holder(state, office)
    return 100 if holder is not None and holder.leader_id == commander_leader.leader_id else None


def snapshot_army_types(state: GameState) -> dict[int, ArmyType]:
    """Phase 736: a ``{army_id: army_type}`` snapshot of every army
    currently in ``state``, taken *before* ``fight_battle()`` removes
    any of them -- ``turn/sea_transport.py apply_battle_carrier_
    destruction()`` needs a sunk carrier's own type to record a real
    sinking event, but the carrier is already gone from ``state.armies``
    by the time that function runs.

    Previously this exact one-line dict comprehension was written out
    identically at all 4 real call sites (this module's own
    ``fight_multi_attacker_battle()``, ``turn/move_execution.py
    execute_move()``, ``turn/pursue_execution.py execute_pursue()``,
    ``turn/turn_processor.py``'s forced-rebattle continuation), each
    one's own comment cross-referencing the others as "the same Phase
    736 note." Extracted here, next to ``fight_battle()`` itself (every
    call site already imports from this module for ``fight_battle``/
    ``BattleReport``, so this needs no new import path anywhere).

    Snapshots every army in the game, not just this battle's own
    participants -- deliberately unchanged from the original inline
    version: narrowing it to "only this battle's own attacker/defender
    army ids" would mean re-deriving the defender side's own army list
    a second time outside of ``fight_battle()``'s own resolution of it,
    risking drift if that resolution logic ever changes. The redundant
    work this does is bounded by the total army count, not battle size,
    and this project has no indication that count is ever large enough
    to matter in practice.
    """

    return {army.army_id: army.army_type for army in state.armies.values()}


def _attacker_has_one_point_left(
    state: GameState,
    province: ProvinceState,
    attacker_kingdom_id: int,
    attacker_armies: list[ArmyState],
    commander_leader_id: int | None,
) -> bool:
    """``AK.OVR`` 0x3441-0x35A9 (the byte ``D51``): while it gathers the armies of a province the original program takes,
    for every invading army whose leader is there, its movement points *as they stand after the step into the province*
    plus the commander's flat March/Naval bonus (function ``AK.EXE`` 2e5a:0x794), and raises ``D51`` when that is exactly
    ``1``. Read straight from the code, so: not "out of movement" (an army that has none left, ``0`` or below, is
    classified apart and does not raise it), and not counting the point a battle costs, which is paid afterwards.
    Checked against the real reports: Kahn (turn 8, Bronzeleaf) has Legion and Bowmen of speed 2 and an effective March
    of 2 (the two Sages' discoveries, Pony Express and Macadam Roads) -- 2 + 1 - 1 = 2 left, ``D51`` off, and he did
    stay and force the second battle; with the battle's point already paid he would have had 1 and could not have.

    A contested province's invaders (a forced rebattle) carry the ``-50`` marker the original gives the armies that
    stayed (``AK.OVR`` 0x726C), which puts them in another class, so ``D51`` is never raised for them."""

    from ak_engine.turn.conquest import BASE_MOVE_COST
    from ak_engine.turn.move_execution import _unclaimed_flat_movement_bonus

    if province.contested_by_kingdom_id == attacker_kingdom_id:
        return False
    commander = state.leaders.get(commander_leader_id) if commander_leader_id is not None else None
    for army in attacker_armies:
        # the bonus is the one of the leader the army itself belongs to (``AK.OVR`` passes the army's own leader to
        # 2e5a:0x794), the battle's commander only for an army with no leader of its own
        leader = state.leaders.get(army.commanded_by) if army.commanded_by is not None else None
        leader = leader if leader is not None else commander
        march = effective_skill_level(state, leader, Ability.MARCH) if leader is not None else 0
        naval = effective_skill_level(state, leader, Ability.NAVAL) if leader is not None else 0
        if army.movement_points + _unclaimed_flat_movement_bonus(army, march, naval) - BASE_MOVE_COST == 1:
            return True
    return False


def _destroy_armies_of_lost_columns(
    armies: list[ArmyState],
    probabilities: dict[int, float],
    terrain: Terrain,
    state: GameState,
    report: BattleReport,
    province_coord: HexCoord,
    rng: random.Random,
) -> set[int]:
    """The loser's armies its lost columns destroy outright (the RE report's ``P_diretta``), rolled before the pursuit
    and before the loser decides: they are dead, and no longer count in the strength it has left. A fleet beached on land
    and a whale out of the sea keep their own special fate (see ``_fleet_avoids_elimination`` and
    ``_whale_forced_retreat_applies``). Returns the destroyed army ids."""

    destroyed: set[int] = set()
    for army in armies:
        if _whale_forced_retreat_applies(army, terrain) or _fleet_avoids_elimination(army, terrain):
            continue
        if rng.random() < probabilities.get(army.army_id, 0.0):
            destroyed.add(army.army_id)
            report.destroyed_army_ids.append(army.army_id)
            _destroy_army_in_battle(army, state, report, province_coord)
    return destroyed


def _attackers_have_a_leader(
    state: GameState, attacker_armies: list[ArmyState], commander_leader_id: int | None, province_coord: HexCoord
) -> bool:
    """Is there still a leader at the head of the attackers once the duel is over? (``AK.OVR`` 0x7CC9: when a side's
    commander dies the next best leader of the side takes over, else the side's leader variable goes back to "none".)
    The commander the battle chose, a living leader of one of the attacking armies, or any other living leader of the
    attackers' Kingdoms who stands in the province."""

    if commander_leader_id is not None and commander_leader_id in state.leaders:
        return True
    if any(
        army.commanded_by is not None and army.commanded_by in state.leaders
        for army in attacker_armies
        if army.army_id in state.armies
    ):
        return True
    kingdoms = {army.kingdom_id for army in attacker_armies if army.kingdom_id is not None}
    return any(leader.kingdom_id in kingdoms and leader.location == province_coord for leader in state.leaders.values())


def _loser_stays_to_fight(
    state: GameState,
    province: ProvinceState,
    province_coord: HexCoord,
    *,
    loser_is_attacker: bool,
    winner_units: list[BattleUnit],
    loser_units: list[BattleUnit],
    loser_destroyed: set[int],
    loser_armies: list[ArmyState],
    terrain: Terrain,
    attacker_kingdom_id: int,
    defender_kingdom_id: int | None,
    attacker_armies: list[ArmyState],
    attacker_commander_leader_id: int | None,
    attacker_has_leader: bool,
    defender_retreat_plan: _RetreatPlan,
    report: BattleReport,
) -> bool:
    """Does the loser regroup and contest the province instead of retreating? The original program's rule, read from
    ``AK.OVR`` -- see ``turn/stay_decision.py``. The strength a side has left is the sum of its units' strengths, the
    loser's without the armies already destroyed (outright by a lost column, or caught by the pursuit).

    A retreat path exists when some surviving army of the loser has a legal destination (the original routine at
    ``AK.OVR`` 0x5C03 looks at the six neighbours -- friendly, passable -- and keeps the best; the retreat plan applies
    the same tests plus the rulebook's [7.4]); a whale out of the sea always has one, the sea."""

    loser_kingdom_id = attacker_kingdom_id if loser_is_attacker else defender_kingdom_id
    loser_kingdom = state.kingdoms.get(loser_kingdom_id) if loser_kingdom_id is not None else None
    winner_strength = sum(unit.effective_strength for unit in winner_units)
    loser_remaining = sum(unit.effective_strength for unit in loser_units if unit.source_id not in loser_destroyed)
    has_retreat_path = any(
        destination is not None for destination in defender_retreat_plan.destinations.values()
    ) or any(_whale_forced_retreat_applies(army, terrain) for army in loser_armies if army.army_id not in loser_destroyed)
    inputs = StayInputs(
        loser_is_attacker=loser_is_attacker,
        winner_strength=winner_strength,
        loser_remaining_strength=loser_remaining,
        tax=province.tax or 0,
        loser_is_kingdom=loser_kingdom is not None,
        loser_at_home=loser_kingdom is not None and loser_kingdom.home_province == province_coord,
        loser_has_retreat_path=has_retreat_path,
        attacker_one_point_left=_attacker_has_one_point_left(
            state, province, attacker_kingdom_id, attacker_armies, attacker_commander_leader_id
        ),
        attacker_has_leader=attacker_has_leader,
    )
    # A stream of its own, so the battle's dice sequence is untouched (the same way the initiative ties are drawn).
    stay_rng = random.Random(
        f"stay:{state.turn_number}:{province_coord.x},{province_coord.y}:{round(winner_strength, 3)}:{round(loser_remaining, 3)}"
    )
    stays = loser_stays(inputs, stay_rng)
    # The same stream again, so the note shows the very threshold the decision used.
    note_rng = random.Random(
        f"stay:{state.turn_number}:{province_coord.x},{province_coord.y}:{round(winner_strength, 3)}:{round(loser_remaining, 3)}"
    )
    side = "attacker" if loser_is_attacker else "defender"
    if loser_remaining <= 0:
        report.stay_decision_note = f"the {side} has nothing left: no stay"
    elif loser_is_attacker and not attacker_has_leader:
        report.stay_decision_note = "the attackers have no leader: no stay"
    else:
        threshold = stay_threshold(inputs, note_rng)
        report.stay_decision_note = (
            f"the beaten {side} stays if winners' strength {winner_strength:.2f} / its remaining {loser_remaining:.2f} "
            f"= {winner_strength / loser_remaining:.2f} is under {threshold:.2f}: {'stays' if stays else 'retreats'}"
        )
    return stays


def fight_battle(
    state: GameState,
    attacker_kingdom_id: int,
    province_coord: HexCoord,
    attacker_army_ids: list[int],
    *,
    loser_retreats: bool = True,
    attacker_origin: HexCoord | None = None,
    apply_fanaticism: bool = False,
    use_real_duel_combat: bool = False,
    duel_maneuvers: list[Maneuver | SearchTactic] | None = None,
    rng: random.Random | None = None,
) -> BattleReport:
    """Resolve one battle at ``province_coord`` and apply its consequences to ``state``.

    ``apply_fanaticism`` (Phase 35, default off) opts into real per-army
    fanaticism rolls -- see ``_build_battle_units``'s docstring for why
    this isn't on by default. ``use_real_duel_combat`` (Phase 49, default
    off at this function's own level -- Phase 930: every real production
    call site now passes ``True``) opts into a real duel between the two
    Supreme Commanders instead of the strength-ratio approximation -- see
    ``_maybe_fight_duel``'s own Phase 930 addendum for the full
    citation. ``duel_maneuvers``
    (Phase 273, default ``None``) optionally supplies the Special
    Encounter Plan tactic order for that real duel, so it can resolve
    Fire Arrow before Melee when the caller has real plan data -- see
    ``_maybe_fight_duel``'s own Phase 273 note. Leaving it ``None``
    (every real caller today) now defaults to the attacker's own real,
    per-turn ``special_encounter_plan`` when ``state`` has one (Phase
    675) rather than always resolving Melee-only -- an explicit value
    still overrides it.
    """

    rng = rng if rng is not None else random.Random()
    province = state.provinces[province_coord]

    attacker_armies = [state.armies[army_id] for army_id in attacker_army_ids]
    out_of_battle = armies_out_of_battle()
    # 2026-11-19 bug fix, user-confirmed -- see turn/move_execution.py's
    # own matching 2026-11-19 addendum: `army.kingdom_id is not None` is
    # not the right proxy for "a real combatant" (an independent Hero's
    # own personally-led army has `kingdom_id=None` too, same as a
    # passive mercenary band, but is a real defender). Excludes actual
    # recruitable mercenaries (`ArmyState.is_mercenary`) instead, and
    # lets `is_attackable_at()` take a `None` defender_kingdom_id
    # directly.
    defender_armies = [
        army
        for army in state.armies_at(province_coord)
        if army.army_id not in attacker_army_ids
        and army.army_id not in out_of_battle
        and not army.is_mercenary
        and is_attackable_at(state, army.kingdom_id, attacker_kingdom_id, province)
    ]
    if not attacker_armies:
        raise ValueError("no attacking armies given")
    if not defender_armies:
        raise ValueError("no defending armies at this province to fight")

    # Phase 649: SAY.PAS `_BLeaders`/`_BLList` (BATLDR.X's own real
    # trigger, `SAY.PAS:1028-1048`) -- for each side, every distinct
    # leader who commands at least one army in `attacker_armies`/
    # `defender_armies`. Computed here (not inside `_select_side_
    # commander()`, which discards every candidate but the winning
    # Supreme Commander) since both army lists are already resolved.
    # A united multi-attacker battle (`fight_multi_attacker_battle()`
    # calls this function once per merged group, its own `combined_
    # army_ids` already spanning every party) naturally recovers every
    # commanding leader across the whole side, not just one party's --
    # no separate wiring needed there.
    attacker_commander_ids = {army.commanded_by for army in attacker_armies if army.commanded_by is not None}
    defender_commander_ids = {army.commanded_by for army in defender_armies if army.commanded_by is not None}
    attacker_commanding_leader_ids = sorted(attacker_commander_ids)
    defender_commanding_leader_ids = sorted(defender_commander_ids)

    # Phase 852: SAY.PAS `_BHome`'s own real trigger -- see BattleReport's
    # own docstring addendum for why this is computed from the raw
    # pre-battle army lists here, not re-derived from `state.armies` at
    # report time.
    attacker_home_province_leader_ids = sorted(
        {
            army.commanded_by
            for army in attacker_armies
            if army.commanded_by is not None
            and army.kingdom_id is not None
            and state.kingdoms[army.kingdom_id].home_province == province_coord
        }
    )
    defender_home_province_leader_ids = sorted(
        {
            army.commanded_by
            for army in defender_armies
            if army.commanded_by is not None
            and army.kingdom_id is not None
            and state.kingdoms[army.kingdom_id].home_province == province_coord
        }
    )

    # Phase 658: the real `_BLList`'s other half -- a leader present at
    # the battle but commanding no armies (`tentdex[fn] > cdrdex[fn]`,
    # `"< was there, leading no armies."`). The Phase 649 comment this
    # replaces called this unrepresentable ("no way to know a leader
    # was physically present without also commanding at least one of
    # the armies actually fighting") -- reconsidered: `LeaderState.
    # location` already tracks a leader's real position independently
    # of army command, so "present" is answerable directly: any leader
    # loyal to one of this side's own real Kingdoms (every distinct
    # `kingdom_id` actually represented in `attacker_armies`/`defender_
    # armies` -- the same multi-Kingdom-per-side shape `attacker_
    # commanding_leader_ids` above already tolerates for an allied
    # attack) whose own `location` is this exact battle province, and
    # who isn't already one of this side's own commanders. `ldrtent[fn]`'s
    # own real population logic doesn't survive (same "missing main
    # program" class of gap as the commanding roster's own tent order),
    # so which Kingdom(s) count as "this side" is this project's own
    # reasonable reading, not a literal citation.
    attacker_side_kingdom_ids = {army.kingdom_id for army in attacker_armies if army.kingdom_id is not None}
    defender_side_kingdom_ids = {army.kingdom_id for army in defender_armies if army.kingdom_id is not None}
    attacker_present_leader_ids = sorted(
        leader.leader_id
        for leader in state.leaders.values()
        if leader.location == province_coord
        and leader.kingdom_id in attacker_side_kingdom_ids
        and leader.leader_id not in attacker_commander_ids
    )
    defender_present_leader_ids = sorted(
        leader.leader_id
        for leader in state.leaders.values()
        if leader.location == province_coord
        and leader.kingdom_id in defender_side_kingdom_ids
        and leader.leader_id not in defender_commander_ids
    )

    # Phase 250, Mystic Winds' own Phase 204 addendum: "The spell ends just
    # before the leader gets involved in any military battle between
    # armies." Every real army-vs-army battle in this project funnels
    # through this one function -- move_execution.py, pursue_execution.py,
    # turn_processor.py's forced-rebattle path, and fight_multi_attacker_
    # battle() (which itself calls this function once per group) all call
    # fight_battle() directly, so clearing here covers every entry point
    # named in that addendum without needing to touch any of them.
    _clear_mystic_winds_before_battle(attacker_armies, state)
    _clear_mystic_winds_before_battle(defender_armies, state)

    # Phase 168: the province's real current terrain, honoring Part
    # Sea/Flood's own terrain_override if set -- see ProvinceState.
    # effective_terrain()'s own docstring for why every mechanics call
    # site in this function uses this instead of the raw .terrain.
    terrain = province.effective_terrain()
    # Island provinces (Phase 282) -- see turn/strength.py compute_
    # effective_strength()'s own docstring for the land/Sea blend this
    # feeds. Project-original, user-confirmed (2026-07-29) optional
    # Super AK variant rule; False (no effect) for every ordinary game.
    is_island = province.is_island
    # Illusory Terrain (Phase 724) -- see turn/strength.py compute_
    # effective_strength()'s own docstring for the real/illusory blend
    # this feeds. Rulebook [4.23.1]; None (no effect) unless a real spell
    # cast set it. illusory_terrain_enhanced (Phase 757) widens that same
    # blend from 50/50 to 33/67 when the caster held AdvancedAbility.
    # ENHANCED_ILLUSORY_TERRAIN -- meaningless (never read) when
    # illusory_terrain is None.
    illusory_terrain = province.illusory_terrain
    illusory_terrain_enhanced = province.illusory_terrain_enhanced

    ability = _combat_ability_for_terrain(terrain)
    attacker_commander = _select_side_commander(attacker_armies, state, ability, allow_garrison_fallback=False)
    defender_commander = _select_side_commander(defender_armies, state, ability, allow_garrison_fallback=True)
    attacker_ability_level = attacker_commander.tactical_ability if attacker_commander is not None else 0
    defender_ability_level = defender_commander.tactical_ability if defender_commander is not None else 0

    # Tactical/Naval Mastery (Phase 512): the same Supreme Commanders'
    # own flat Mastery bonus, resolved once per side -- see
    # _mastery_bonus_for's own docstring.
    attacker_commander_leader = (
        state.leaders.get(attacker_commander.leader_id)
        if attacker_commander is not None and attacker_commander.leader_id is not None
        else None
    )
    defender_commander_leader = (
        state.leaders.get(defender_commander.leader_id)
        if defender_commander is not None and defender_commander.leader_id is not None
        else None
    )
    attacker_mastery_bonus = _mastery_bonus_for(attacker_commander_leader, ability)
    defender_mastery_bonus = _mastery_bonus_for(defender_commander_leader, ability)

    # Tactical/Naval Combined Arms (Phase 513/514): "when in supreme
    # command at a land/sea battle" -- see _combined_arms_for's own Phase
    # 514 docstring for why gating on `ability` alone already encodes the
    # terrain condition, no separate check needed.
    attacker_combined_arms = _combined_arms_for(attacker_commander_leader, ability)
    defender_combined_arms = _combined_arms_for(defender_commander_leader, ability)

    # Duellist / "Captain of the Musketeers" (Phase 471, SS17.7): "Quando
    # il titolare è comandante supremo in battaglia" -- resolved once,
    # here, before _build_battle_units builds either side's own units
    # (both Supreme Commanders are already known -- see that function's
    # own Phase 471 addendum for why this can't be deferred to inside it).
    duellist_holder_id = resolve_office_holder(state, Office.DUELLIST)
    duellist_holder_id = duellist_holder_id.leader_id if duellist_holder_id is not None else None
    attacker_is_duellist_side = (
        duellist_holder_id is not None
        and attacker_commander is not None
        and attacker_commander.leader_id == duellist_holder_id
    )
    defender_is_duellist_side = (
        duellist_holder_id is not None
        and defender_commander is not None
        and defender_commander.leader_id == duellist_holder_id
    )

    # The 7 alignment-King titles' own shared fanatic-front-line-unit
    # bonus (Phase 661) -- resolved the same way and at the same point
    # as Duellist just above, reusing attacker_commander_leader/
    # defender_commander_leader (already resolved for the Mastery bonus).
    attacker_alignment_king_office = _alignment_king_office_for(state, attacker_commander_leader)
    defender_alignment_king_office = _alignment_king_office_for(state, defender_commander_leader)

    # Phase 896 (real bug fix): models/office.py OFFICE_TITLE_DESCRIPTION
    # [Office.DUELLIST]'s own real text -- "(Note: if < holds another
    # Title giving a similar fanatical assist, the Musketeers will
    # instead retire to a tavern instead, as they are loathe to share
    # the limelight)" -- confirms the two bonuses do NOT stack, directly
    # contradicting Phase 661's own "no source treats them as mutually
    # exclusive" note. None of the 7 alignment-King titles' own texts
    # carry a matching caveat, so the suppression is one-directional:
    # Duellist's own grant withdraws when a commander also holds an
    # alignment-King title; the alignment-King grant itself is
    # unaffected either way.
    if attacker_alignment_king_office is not None:
        attacker_is_duellist_side = False
    if defender_alignment_king_office is not None:
        defender_is_duellist_side = False

    # Exploration advantage (Phase 69, rulebook [6.3]): each side's own
    # exploration reads province.explored_percent_by_kingdom for its own
    # kingdom_id (the attacker's, and the defending *province's owner*'s
    # -- an allied co-defender not the owner isn't separately tracked,
    # see models/game_state.py's own docstring). Missing entries default
    # to 0, a neutral "no advantage" default, not a guess.
    defender_kingdom_id = province.owner_kingdom_id
    attacker_explored = province.explored_percent_by_kingdom.get(attacker_kingdom_id, 0)
    defender_explored = (
        province.explored_percent_by_kingdom.get(defender_kingdom_id, 0) if defender_kingdom_id is not None else 0
    )
    # Every army of a Kingdom reads that Kingdom's own percentage (an ally, or a defender outside its own land); an army
    # of no Kingdom counts as 100 (``_army_explored_percent()``).
    attacker_explored_by_kingdom = defender_explored_by_kingdom = province.explored_percent_by_kingdom
    # Admiral/Druid King (Phase 662) -- see _supreme_commander_
    # exploration_override()'s own docstring. Overrides this side's own
    # real accumulated percentage outright (not additive), matching the
    # real text's own unconditional "will always be treated as being 100%".
    attacker_exploration_override = _supreme_commander_exploration_override(state, attacker_commander_leader, terrain)
    if attacker_exploration_override is not None:
        attacker_explored, attacker_explored_by_kingdom = attacker_exploration_override, None
    defender_exploration_override = _supreme_commander_exploration_override(state, defender_commander_leader, terrain)
    if defender_exploration_override is not None:
        defender_explored, defender_explored_by_kingdom = defender_exploration_override, None

    attacker_kingdom_ids = frozenset(army.kingdom_id for army in attacker_armies if army.kingdom_id is not None)
    defender_kingdom_ids = frozenset(army.kingdom_id for army in defender_armies if army.kingdom_id is not None)

    # Find Water (Phase 511, Advanced Ability) -- see _side_has_present_
    # leader_with_ability's own docstring: any leader physically present
    # at this province who belongs to the side and already holds the
    # ability, not necessarily the side's own Supreme Commander.
    attacker_find_water = side_has_present_leader_with_ability(
        state, province_coord, attacker_kingdom_ids, AdvancedAbility.EXPLORER_FIND_WATER
    )
    defender_find_water = side_has_present_leader_with_ability(
        state, province_coord, defender_kingdom_ids, AdvancedAbility.EXPLORER_FIND_WATER
    )

    # Phase 895: populated only when the title-fanaticism roll below
    # actually succeeds for a given army -- see _build_battle_units()'s
    # own docstring addendum.
    attacker_race_fanatic_units: list[tuple[int, Race, int]] = []
    monster_defections: list[tuple[str, int, bool]] = []
    defender_race_fanatic_units: list[tuple[int, Race, int]] = []
    attacker_units = _build_battle_units(
        attacker_armies, state, is_defender=False, terrain=terrain, province_coord=province_coord, rng=rng,
        combat_ability_level=attacker_ability_level, combat_ability_mastery_bonus=attacker_mastery_bonus,
        apply_fanaticism=apply_fanaticism,
        own_explored_percent=attacker_explored,
        explored_by_kingdom=attacker_explored_by_kingdom,
        opponent_kingdom_ids=defender_kingdom_ids, is_island=is_island,
        illusory_terrain=illusory_terrain,
        illusory_terrain_enhanced=illusory_terrain_enhanced,
        duellist_side=attacker_is_duellist_side,
        alignment_king_office=attacker_alignment_king_office,
        explorer_find_water=attacker_find_water,
        race_fanatic_units=attacker_race_fanatic_units,
    )
    defender_units = _build_battle_units(
        defender_armies, state, is_defender=True, terrain=terrain, province_coord=province_coord, rng=rng,
        combat_ability_level=defender_ability_level, combat_ability_mastery_bonus=defender_mastery_bonus,
        apply_fanaticism=apply_fanaticism,
        own_explored_percent=defender_explored,
        explored_by_kingdom=defender_explored_by_kingdom,
        opponent_kingdom_ids=attacker_kingdom_ids, is_island=is_island,
        illusory_terrain=illusory_terrain,
        illusory_terrain_enhanced=illusory_terrain_enhanced,
        duellist_side=defender_is_duellist_side,
        alignment_king_office=defender_alignment_king_office,
        explorer_find_water=defender_find_water,
        race_fanatic_units=defender_race_fanatic_units,
    )
    if terrain is not Terrain.SEA:
        for unit in (*attacker_units, *defender_units):
            unit.is_marines = unit.army_type is ArmyType.FLEET

    # Phase 393: Dragon/Eagle/Whale summoning-item aid, checked for both
    # sides right after their own real units are built (so the aiding
    # units get the same terrain/ability/exploration treatment) and
    # before resolve_battle() runs -- see _apply_monster_summoning_aid's
    # own docstring.
    monster_summoning_bounds = MapBounds(state.board_width, state.board_height)
    _apply_monster_summoning_aid(
        attacker_units, attacker_commander, state, province_coord, monster_summoning_bounds,
        is_defender=False, terrain=terrain, combat_ability_level=attacker_ability_level,
        combat_ability_mastery_bonus=attacker_mastery_bonus,
        apply_fanaticism=apply_fanaticism, own_explored_percent=attacker_explored,
        explored_by_kingdom=attacker_explored_by_kingdom,
        opponent_kingdom_ids=defender_kingdom_ids,
        is_island=is_island, illusory_terrain=illusory_terrain,
        illusory_terrain_enhanced=illusory_terrain_enhanced, rng=rng,
        explorer_find_water=attacker_find_water,
        # Phase 1043 bug fix -- see _apply_monster_summoning_aid()'s own
        # addendum: a player-led aiding army's own nested unit-building
        # call needs this side's real context, not just the aid army alone.
        side_armies=attacker_armies,
        duellist_side=attacker_is_duellist_side,
        alignment_king_office=attacker_alignment_king_office,
        race_fanatic_units=attacker_race_fanatic_units,
        defections=monster_defections,
    )
    _apply_monster_summoning_aid(
        defender_units, defender_commander, state, province_coord, monster_summoning_bounds,
        is_defender=True, terrain=terrain, combat_ability_level=defender_ability_level,
        combat_ability_mastery_bonus=defender_mastery_bonus,
        apply_fanaticism=apply_fanaticism, own_explored_percent=defender_explored,
        explored_by_kingdom=defender_explored_by_kingdom,
        opponent_kingdom_ids=attacker_kingdom_ids,
        is_island=is_island, illusory_terrain=illusory_terrain,
        illusory_terrain_enhanced=illusory_terrain_enhanced, rng=rng,
        explorer_find_water=defender_find_water,
        side_armies=defender_armies,
        duellist_side=defender_is_duellist_side,
        alignment_king_office=defender_alignment_king_office,
        race_fanatic_units=defender_race_fanatic_units,
        defections=monster_defections,
    )

    duel = _maybe_fight_duel(
        attacker_commander, defender_commander, attacker_armies, defender_armies, attacker_units, defender_units, rng,
        state=state, use_real_duel_combat=use_real_duel_combat, duel_maneuvers=duel_maneuvers,
    )
    _resolve_duel_death(
        state, duel, attacker_armies, defender_armies, attacker_present_leader_ids, defender_present_leader_ids
    )

    # Phase 296: rulebook [1.6]'s own Terrain Table line-length shortening
    # -- turn/battle_line.py roll_terrain_line_length_cap()'s own docstring
    # -- was implemented (Phase 6) but never actually rolled by this, the
    # sole production caller of resolve_battle(), so it (and the Phase 64
    # numeric-superiority outflanking bonus that depends on it) silently
    # never applied in any real battle. Rolled here, once, against the
    # same real terrain already resolved above.
    terrain_line_length_cap = roll_terrain_line_length_cap(terrain, rng)

    # Druidic monster battle assistance (Phase 453, AKGEN_reverse_
    # engineering_report (2).md SS5) -- whichever side is Druidic-aligned
    # may get help from a Feature's own guardian monster at this
    # province. See turn/druidic_monster_aid.py's own module docstring
    # for the full formula; a Druidic side fighting another Druidic side
    # is a natural no-op via monster_join_probability's own d_D >= d_E
    # rule, so no special case is needed beyond computing it for
    # whichever side(s) actually qualify. The attacker's own Alignment is
    # always known (a real acting Kingdom); the defender's is the
    # province's owning Kingdom's own Alignment -- unclaimed/wilderness
    # provinces (no owner) simply can't supply an enemy_alignment for the
    # attacker's own assistance roll, matching how Exploration advantage
    # above already treats a None owner as "nothing to compare against".
    attacker_column_bonus: dict[int, int] | None = None
    defender_column_bonus: dict[int, int] | None = None
    # Phase 657: the rich per-column assistance (monster/feature_id, not
    # just the strength number) survives onto BattleReport below so the
    # report layer can narrate MCOME.X/MFIGHT.X with a real name -- see
    # turn/druidic_monster_aid.py's own Phase 657 docstring addendum.
    attacker_monster_assistance: dict[int, DruidicMonsterAssistance] = {}
    defender_monster_assistance: dict[int, DruidicMonsterAssistance] = {}
    attacker_alignment = state.kingdoms[attacker_kingdom_id].alignment
    defender_alignment = state.kingdoms[defender_kingdom_id].alignment if defender_kingdom_id is not None else None
    if Alignment.DRUID in (attacker_alignment, defender_alignment):
        line_length = line_length_for_battle(
            len(attacker_units), len(defender_units), terrain_line_length_cap=terrain_line_length_cap
        )
        if attacker_alignment is Alignment.DRUID and defender_alignment is not None:
            attacker_monster_assistance = find_druidic_monster_assistance(
                state, province_coord, defender_alignment, line_length, rng
            )
            attacker_column_bonus = {
                column: assistance.strength_bonus for column, assistance in attacker_monster_assistance.items()
            }
        if defender_alignment is Alignment.DRUID:
            defender_monster_assistance = find_druidic_monster_assistance(
                state, province_coord, attacker_alignment, line_length, rng
            )
            defender_column_bonus = {
                column: assistance.strength_bonus for column, assistance in defender_monster_assistance.items()
            }

    battle_result = resolve_battle(
        attacker_units,
        defender_units,
        terrain_line_length_cap=terrain_line_length_cap,
        attacker_tactical_ability=attacker_ability_level,
        defender_tactical_ability=defender_ability_level,
        is_first_turn=state.turn_number <= 1,
        attacker_column_bonus=attacker_column_bonus,
        defender_column_bonus=defender_column_bonus,
        attacker_combined_arms=attacker_combined_arms,
        defender_combined_arms=defender_combined_arms,
        rng=rng,
    )
    # The title-race fanaticism of an army that did not stand in the front line was void: the report must not tell it.
    for fanatic_list, units in ((attacker_race_fanatic_units, attacker_units), (defender_race_fanatic_units, defender_units)):
        still_fanatic = {u.source_id for u in units if u.is_fanatical}
        fanatic_list[:] = [entry for entry in fanatic_list if entry[0] in still_fanatic]

    werebeast_bites: list[tuple[int, int]] = []
    _apply_werebeast_bites(battle_result, state, rng, werebeast_bites)

    defender_clean_swept = battle_result.winner == "attacker" and battle_result.defender_columns_won == 0
    attacker_clean_swept = battle_result.winner == "defender" and battle_result.attacker_columns_won == 0

    report = BattleReport(
        battle_result=battle_result,
        conquered=defender_clean_swept,
        attacker_commander_leader_id=duel.attacker_commander_leader_id,
        defender_commander_leader_id=duel.defender_commander_leader_id,
        attacker_commanding_leader_ids=attacker_commanding_leader_ids,
        defender_commanding_leader_ids=defender_commanding_leader_ids,
        attacker_home_province_leader_ids=attacker_home_province_leader_ids,
        defender_home_province_leader_ids=defender_home_province_leader_ids,
        duel_loser_side=duel.loser_side,
        duel_loser_fled=duel.loser_fled,
        duel_bluff=duel.bluff,
        duel_challenger_side=duel.challenger_side,
        duel_combat=duel.combat,
        duel_experience=duel.experience,
        duel_looted_item_ids=duel.looted_item_ids,
        province_coord=province_coord,
        attacker_kingdom_id=attacker_kingdom_id,
        defender_kingdom_id=defender_kingdom_id,
        attacker_kingdom_ids=tuple(sorted(attacker_side_kingdom_ids)),
        defender_kingdom_ids=tuple(sorted(defender_side_kingdom_ids)),
        attacker_tactical_ability=attacker_ability_level,
        defender_tactical_ability=defender_ability_level,
        attacker_monster_assistance=attacker_monster_assistance,
        defender_monster_assistance=defender_monster_assistance,
        attacker_present_leader_ids=attacker_present_leader_ids,
        defender_present_leader_ids=defender_present_leader_ids,
        attacker_race_fanatic_units=tuple(attacker_race_fanatic_units),
        defender_race_fanatic_units=tuple(defender_race_fanatic_units),
        monster_defections=monster_defections,
        werebeast_bites=werebeast_bites,
    )

    award_battle_command_experience(
        state,
        terrain,
        province_key=f"{province_coord.x},{province_coord.y}",
        supreme_commander_ids=(duel.attacker_commander_leader_id, duel.defender_commander_leader_id),
        commanding_leader_ids=(attacker_commanding_leader_ids, defender_commanding_leader_ids),
    )

    _record_battle_merit(
        state, terrain, battle_result,
        duel.attacker_commander_leader_id, duel.defender_commander_leader_id,
        attacker_armies, defender_armies,
    )

    _apply_wingman_merit(state, battle_result)

    # Phase 770: `wargames_mastery_by_army_id` (Phase 513) removed from
    # here -- AdvancedAbility.TACTICAL_WARGAMES_MASTERY was mis-wired to
    # this post-battle quality-change roll; the ability's own real text
    # ("when Practicing Tactics (or Naval)") belongs to `turn/practice_
    # execution.py`'s own quality-training mechanic instead. See `turn/
    # aftermath.py roll_quality_change()`'s own Phase 770 addendum.

    # Phase 371: real, confirmed per-column direct destruction (turn/
    # combat.py direct_destruction_probability, Phase 347/348) -- see
    # _direct_destruction_probabilities' own docstring. Only consulted
    # below for an army whose own side neither swept the battle nor won
    # it outright: a clean-swept side already has its own fully-modeled
    # fate (retreat, pursuit, Whale/Fleet special cases, or outright
    # elimination), and an overall-winning side's own per-army branch is
    # a quality-improve roll, not a loss -- reconciling a single column's
    # own bad result against either of those established paths is a
    # separate, larger design question, deliberately left for a future
    # phase (see ak_engine/README.md).
    direct_destruction_probability_by_army_id = _direct_destruction_probabilities(battle_result)

    # Phase 372: real, confirmed post-battle quality-change formula
    # (turn/aftermath.py roll_quality_change, base_quality_change_percent)
    # -- see _formation_divisors' own docstring for why this needed no
    # new state, just reading data this project already had.
    formation_divisor_by_army_id = _formation_divisors(
        battle_result, attacker_combined_arms=attacker_combined_arms, defender_combined_arms=defender_combined_arms
    )
    column_result_by_army_id = _column_results(battle_result)

    # Phase 932: score= for roll_quality_change's own gain-side merit
    # multiplier -- see _qual_modfr_score_by_army_id's own docstring for
    # the real Qual_Modfr mechanism this replaces Phase 423's BRES guess
    # with.
    score_by_army_id = {
        **_qual_modfr_score_by_army_id(
            attacker_armies, state, terrain=terrain, province_coord=province_coord,
            explorer_find_water=attacker_find_water,
        ),
        **_qual_modfr_score_by_army_id(
            defender_armies, state, terrain=terrain, province_coord=province_coord,
            explorer_find_water=defender_find_water,
        ),
    }

    # [7.4]/[7.5]: the loser of every decided battle is chased (SAY.PAS shows the pursuit before "regrouped") and
    # then decides whether to retreat or to stay and fight for the province (turn/stay_decision.py) -- not only
    # when it lost every column. ``attacker_clean_swept``/``defender_clean_swept`` now mean "that side leaves".
    attacker_loses = battle_result.winner == "defender"
    defender_loses = battle_result.winner == "attacker"
    loser_decided = loser_retreats and (attacker_loses or defender_loses)
    # The armies a lost column destroys outright die first (RE report: ``P_diretta``), then the pursuit catches
    # some of the rest, then the survivors decide. A fleet on land and a whale out of the sea have their own fate.
    attacker_direct_destroyed: set[int] = set()
    defender_direct_destroyed: set[int] = set()
    if loser_decided:
        loser_armies = attacker_armies if attacker_loses else defender_armies
        direct_destroyed = _destroy_armies_of_lost_columns(
            loser_armies, direct_destruction_probability_by_army_id, terrain, state, report, province_coord, rng
        )
        if attacker_loses:
            attacker_direct_destroyed = direct_destroyed
        else:
            defender_direct_destroyed = direct_destroyed
    attacker_survivors = [a for a in attacker_armies if a.army_id not in attacker_direct_destroyed]
    defender_survivors = [a for a in defender_armies if a.army_id not in defender_direct_destroyed]
    attacker_pursuit_side = _PursuitSide(
        attacker_armies, attacker_ability_level, attacker_mastery_bonus, attacker_explored, attacker_explored_by_kingdom,
        defender_kingdom_ids, attacker_find_water,
    )
    defender_pursuit_side = _PursuitSide(
        defender_armies, defender_ability_level, defender_mastery_bonus, defender_explored, defender_explored_by_kingdom,
        attacker_kingdom_ids, defender_find_water,
    )
    attacker_pursuit_destroyed: set[int] = set()
    if loser_retreats and attacker_loses:
        attacker_pursuit_destroyed = _apply_pursuit(
            attacker_survivors, [c.defender_units for c in battle_result.columns], state, terrain, report, rng,
            is_island=is_island, illusory_terrain=illusory_terrain,
            illusory_terrain_enhanced=illusory_terrain_enhanced,
            province_coord=province_coord, loser_side=attacker_pursuit_side, winner_side=defender_pursuit_side,
            skeletal_fervour=apply_fanaticism,
        )
    defender_pursuit_destroyed: set[int] = set()
    if loser_retreats and defender_loses:
        defender_pursuit_destroyed = _apply_pursuit(
            defender_survivors, [c.attacker_units for c in battle_result.columns], state, terrain, report, rng,
            is_island=is_island, illusory_terrain=illusory_terrain,
            illusory_terrain_enhanced=illusory_terrain_enhanced,
            province_coord=province_coord, loser_side=defender_pursuit_side, winner_side=attacker_pursuit_side,
            skeletal_fervour=apply_fanaticism,
        )

    retreat_bounds = MapBounds(state.board_width, state.board_height)
    attacker_retreat_plan = _RetreatPlan()
    if loser_retreats and attacker_loses:
        attacker_retreat_plan = _plan_retreat_destinations(
            [
                a for a in attacker_survivors
                if a.army_id not in attacker_pursuit_destroyed and not _whale_forced_retreat_applies(a, terrain)
            ],
            state, retreat_bounds, province_coord, attacker_origin=attacker_origin,
        )
    defender_retreat_plan = _RetreatPlan()
    if loser_retreats and defender_loses:
        defender_retreat_plan = _plan_retreat_destinations(
            [
                a for a in defender_survivors
                if a.army_id not in defender_pursuit_destroyed and not _whale_forced_retreat_applies(a, terrain)
            ],
            state, retreat_bounds, province_coord, attacker_origin=None,
        )

    attacker_turned_back = False
    leaderless_conquerors = False
    attacker_has_leader = _attackers_have_a_leader(
        state, attacker_armies, duel.attacker_commander_leader_id, province_coord
    )
    if loser_retreats and (attacker_loses or defender_loses):
        loser_is_attacker = attacker_loses
        loser_stays_in_province = _loser_stays_to_fight(
            state, province, province_coord,
            loser_is_attacker=loser_is_attacker,
            winner_units=defender_units if loser_is_attacker else attacker_units,
            loser_units=attacker_units if loser_is_attacker else defender_units,
            loser_destroyed=(
                attacker_pursuit_destroyed | attacker_direct_destroyed if loser_is_attacker
                else defender_pursuit_destroyed | defender_direct_destroyed
            ),
            loser_armies=attacker_survivors if loser_is_attacker else defender_survivors,
            terrain=terrain,
            attacker_kingdom_id=attacker_kingdom_id,
            defender_kingdom_id=defender_kingdom_id,
            attacker_armies=attacker_armies,
            attacker_commander_leader_id=duel.attacker_commander_leader_id,
            attacker_has_leader=attacker_has_leader,
            defender_retreat_plan=defender_retreat_plan,
            report=report,
        )
        if loser_stays_in_province and not loser_is_attacker and not attacker_has_leader:
            # ``AK.OVR`` 0x7338 (``_LNLRet``): the defenders would stay, but nobody leads the attackers -- it is the
            # attackers, victorious as they are, who turn back; the defenders keep the province and nothing is contested.
            turn_back_plan = _plan_retreat_destinations(
                [a for a in attacker_survivors if not _whale_forced_retreat_applies(a, terrain)],
                state, retreat_bounds, province_coord, attacker_origin=attacker_origin,
            )
            loser_stays_in_province = False
            if any(destination is None for destination in turn_back_plan.destinations.values()):
                # User ruling 2026-12-04: leaderless attackers with no friendly province to turn back to do not
                # linger beside the defenders -- as the victors they take the province (the defenders go, as in any
                # clean sweep) and are left to a Hero of their Kingdom there, or else to the Garrison Commander.
                leaderless_conquerors = True
            else:
                report.leaderless_attackers_turned_back = True
                attacker_turned_back = True
                attacker_retreat_plan = turn_back_plan
                defender_retreat_plan = _RetreatPlan()
        attacker_clean_swept = attacker_loses and not loser_stays_in_province
        defender_clean_swept = defender_loses and not loser_stays_in_province and not attacker_turned_back
        if loser_stays_in_province:
            report.stayed_side = "attacker" if loser_is_attacker else "defender"
            # The loser stays: nobody retreats (a plan made above is void); the pursuit casualties stay dead.
            attacker_retreat_plan = _RetreatPlan()
            defender_retreat_plan = _RetreatPlan()
        report.conquered = defender_clean_swept

    # Nobody was driven off: the quality rolls go by the columns (decided before attackers with no leader are turned
    # back, as in the original, where that comes after the rolls).
    both_sides_held = not (attacker_clean_swept or defender_clean_swept)

    for army in attacker_armies:
        if army.army_id in attacker_pursuit_destroyed or army.army_id in attacker_direct_destroyed:
            continue
        formation_divisor = formation_divisor_by_army_id.get(army.army_id, FORMATION_DIVISOR["front"])
        score = score_by_army_id.get(army.army_id, 0)
        if battle_result.winner == "attacker":
            if both_sides_held:
                _roll_quality_of_side_that_held(
                    army, report, rng, column_result=column_result_by_army_id.get(army.army_id, 0),
                    lost_the_battle=False, formation_divisor=formation_divisor, score=score,
                )
            else:
                _roll_army_quality(
                    army, report, rng, rising=True, formation_divisor=formation_divisor, score=score
                )
            if attacker_turned_back:
                destination = attacker_retreat_plan.destinations.get(army.army_id)
                if destination is not None:
                    army.location = destination
                    report.retreated_army_ids.append(army.army_id)
                    report.retreat_destination_coord[army.army_id] = destination
                    _settle_retreated_command(army, destination, attacker_retreat_plan)
        elif attacker_clean_swept and _whale_forced_retreat_applies(army, terrain):
            bounds = MapBounds(state.board_width, state.board_height)
            destination = _whale_sea_retreat_destination(army, state, bounds)
            _retreat_or_disband(
                army, state, report, rng, destination=destination,
                formation_divisor=formation_divisor,
            )
        elif attacker_clean_swept and loser_retreats:
            # Bug fix: this used attacker_kingdom_id (the coalition's
            # own "claiming" kingdom for a united Multiple-Contingents
            # battle, turn/multiple_contingents.py) instead of this
            # specific army's own kingdom_id -- the mirrored defender-
            # side branch below already uses army.kingdom_id correctly.
            # A non-claiming coalition member's own retreat destination
            # must be filtered by its own alliances, not the claiming
            # kingdom's (which can include a kingdom this army has no
            # alliance with at all).
            destination = attacker_retreat_plan.destinations.get(army.army_id)
            _retreat_or_disband(
                army, state, report, rng, destination=destination,
                formation_divisor=formation_divisor,
            )
            _settle_retreated_command(army, destination, attacker_retreat_plan)
        elif attacker_clean_swept and _fleet_avoids_elimination(army, terrain):
            old_quality = army.quality
            army.quality = Quality.DEPLETED
            report.quality_changes[army.army_id] = QualityChange(old=old_quality, new=army.quality)
        elif attacker_clean_swept:
            report.destroyed_army_ids.append(army.army_id)
            _destroy_army_in_battle(army, state, report, province_coord)
        elif not loser_decided and rng.random() < direct_destruction_probability_by_army_id.get(army.army_id, 0.0):
            report.destroyed_army_ids.append(army.army_id)
            _destroy_army_in_battle(army, state, report, province_coord)
        else:
            _roll_quality_of_side_that_held(
                army, report, rng, column_result=column_result_by_army_id.get(army.army_id, 0),
                lost_the_battle=True, formation_divisor=formation_divisor, score=score,
            )

    for army in defender_armies:
        if army.army_id in defender_pursuit_destroyed or army.army_id in defender_direct_destroyed:
            continue
        formation_divisor = formation_divisor_by_army_id.get(army.army_id, FORMATION_DIVISOR["front"])
        score = score_by_army_id.get(army.army_id, 0)
        if battle_result.winner == "defender":
            if both_sides_held:
                _roll_quality_of_side_that_held(
                    army, report, rng, column_result=column_result_by_army_id.get(army.army_id, 0),
                    lost_the_battle=False, formation_divisor=formation_divisor, score=score,
                )
            else:
                _roll_army_quality(
                    army, report, rng, rising=True, formation_divisor=formation_divisor, score=score
                )
        elif defender_clean_swept and _whale_forced_retreat_applies(army, terrain):
            bounds = MapBounds(state.board_width, state.board_height)
            destination = _whale_sea_retreat_destination(army, state, bounds)
            _retreat_or_disband(
                army, state, report, rng, destination=destination,
                formation_divisor=formation_divisor,
            )
        elif defender_clean_swept and loser_retreats:
            destination = defender_retreat_plan.destinations.get(army.army_id)
            _retreat_or_disband(
                army, state, report, rng, destination=destination,
                formation_divisor=formation_divisor,
                beached_defender=_fleet_avoids_elimination(army, terrain),
            )
            _settle_retreated_command(army, destination, defender_retreat_plan)
        elif defender_clean_swept and _fleet_avoids_elimination(army, terrain):
            old_quality = army.quality
            army.quality = Quality.DEPLETED
            report.quality_changes[army.army_id] = QualityChange(old=old_quality, new=army.quality)
        elif defender_clean_swept:
            report.destroyed_army_ids.append(army.army_id)
            _destroy_army_in_battle(army, state, report, province_coord)
        elif not loser_decided and rng.random() < direct_destruction_probability_by_army_id.get(army.army_id, 0.0):
            report.destroyed_army_ids.append(army.army_id)
            _destroy_army_in_battle(army, state, report, province_coord)
        else:
            _roll_quality_of_side_that_held(
                army, report, rng, column_result=column_result_by_army_id.get(army.army_id, 0),
                lost_the_battle=True, formation_divisor=formation_divisor, score=score,
            )

    _move_retreating_commanders(state, attacker_retreat_plan, report)
    _move_retreating_commanders(state, defender_retreat_plan, report)

    if leaderless_conquerors:
        _leave_leaderless_conquerors_to_a_hero(state, attacker_armies, province_coord)

    if defender_clean_swept:
        province.owner_kingdom_id = attacker_kingdom_id
        province.contested_by_kingdom_id = None
        province.contested_from_coord = None
    elif attacker_clean_swept or attacker_turned_back:
        # Invasion cleanly repelled (or the leaderless attackers turned back) -- defender keeps the province outright,
        # no ongoing contest.
        province.contested_by_kingdom_id = None
        province.contested_from_coord = None
    else:
        # Mixed result (including a tie): attacker failed to take the
        # province outright, but wasn't destroyed either -- contested [7.6].
        province.contested_by_kingdom_id = attacker_kingdom_id
        # Phase 409: persist attacker_origin (when known) so a later
        # forced-rebattle can still honor the real attacker-retreat rule --
        # see ProvinceState.contested_from_coord's own docstring.
        province.contested_from_coord = attacker_origin

    # An army the battle destroyed is never bitten (the original only checks the survivors of the contest).
    report.werebeast_bites = [(biter, bitten) for biter, bitten in report.werebeast_bites if bitten in state.armies]
    state.werebeast_bitten_army_ids &= set(state.armies) | {a.army_id for a in report.regenerated_troll_armies}
    _restore_regenerated_trolls(state, report)
    battles = current_phase_battles()
    if battles is not None:
        battles.retreated.update(report.retreated_army_ids)
    return report


def _leave_leaderless_conquerors_to_a_hero(state: GameState, armies: list[ArmyState], province_coord: HexCoord) -> None:
    """Victorious attackers with nobody to lead them (user ruling 2026-12-04): once the province is theirs they are
    left to a Hero of their own Kingdom standing in it -- the King first, else the lowest id -- or, with none, to the
    Garrison Commander (``commanded_by = None``)."""

    for army in armies:
        if army.army_id not in state.armies or army.kingdom_id is None:
            continue
        if army.commanded_by is not None and army.commanded_by in state.leaders:
            continue
        heroes = [
            leader for leader in state.leaders.values()
            if leader.kingdom_id == army.kingdom_id and leader.location == province_coord
        ]
        heroes.sort(key=lambda leader: (not leader.is_king, leader.leader_id))
        army.commanded_by = heroes[0].leader_id if heroes else None


@dataclass(slots=True)
class MultiAttackerParty:
    leader_id: int
    kingdom_id: int
    army_ids: list[int]
    origin_province: HexCoord


@dataclass(slots=True)
class MultiAttackerBattle:
    """One resulting battle from ``fight_multi_attacker_battle``'s grouping.

    ``leader_ids`` (Phase 45) is every party's ``leader_id`` that ended up
    united into this specific battle -- added so a caller driving several
    leaders at once (``turn/turn_processor.py``) can look up which
    ``BattleReport`` its own post-battle bookkeeping (movement cost, army
    relocation) should read for a given leader, without re-deriving
    ``group_attackers_into_battles``' own rng-consuming grouping itself
    (which would desync the shared ``rng`` stream).
    """

    leader_ids: list[int]
    report: BattleReport
    # True when the group took the province and ``fight_multi_attacker_battle`` already moved its armies and leaders
    # in (so that a later, hostile group had them to fight): they may since have been driven out again, and the caller
    # must not carry them back in.
    stationed: bool = False
    fought: bool = True
    # The group found the province already held by its own side (an earlier group took it) and walked in.
    walked_in: bool = False
    # [8.1]: an earlier group of a Kingdom at Neutral relations took the province, so this one stays where it was.
    blocked_owner_kingdom_id: int | None = None


def fight_multi_attacker_battle(
    state: GameState,
    province_coord: HexCoord,
    parties: list[MultiAttackerParty],
    *,
    loser_retreats: bool = True,
    apply_fanaticism: bool = False,
    use_real_duel_combat: bool = False,
    rng: random.Random | None = None,
) -> list[MultiAttackerBattle]:
    """Rulebook [7.8] Multiple Contingents: partition several leaders' simultaneous
    attacks on ``province_coord`` into one or more battles, then fight each.

    See the module docstring for how ``turn/turn_processor.py`` now
    reaches this from real multi-leader play (Phase 45).

    ``use_real_duel_combat`` (Phase 930, default ``False``, matching
    ``fight_battle()``'s own default) is threaded straight through to
    every per-group ``fight_battle()`` call below -- this function
    previously had no way to opt into real duel combat at all, only
    ``apply_fanaticism``.

    **Which kingdom claims a jointly-won province**: [8.1] itself answers
    this directly -- "una provincia conquistata da una forza mista viene
    data al Re che controlla il maggior numero di unità dopo la
    battaglia" (2026-11-02 correction: previously documented here as
    unspecified by the rulebook, which was stale -- it is specified,
    just not for [7.8]'s own coalition case by name). ``contingent_
    sizes`` below is computed from each kingdom's own pre-battle
    ``army_ids``, not a post-battle recount, but this is not a gap in
    practice: ``claiming_kingdom_id`` is only ever read for a group that
    goes on to win outright (``defender_clean_swept``, i.e.
    ``battle_result.winner == "attacker"``), and the attacker-loop below
    never destroys a winning side's own armies (only a quality change) --
    so every kingdom's own unit count in the group is identical before
    and after such a battle, and "largest pre-battle contingent" and
    "largest post-battle contingent" always agree for exactly the cases
    this value is used for. [7.1]'s own "largest contingent" Supreme
    Commander-selection principle independently matches the same reading.
    That kingdom's own party also supplies ``attacker_origin`` for
    ``fight_battle()``'s forced-retreat-destination rule -- a
    simplification for a coalition that may not share one origin.

    **Also simplified**: ``fight_battle()`` itself only takes one
    ``attacker_kingdom_id`` to decide who a defender is allied with;
    for a united multi-kingdom group, that check runs only against the
    claiming kingdom's own alliances, not every coalition member's --
    generalizing it properly would need a broader change to
    ``fight_battle()``'s own signature, not attempted here.

    **Separate (non-united) groups sequentially claiming an already-
    cleared province (Phase 73)**: groups are fought one at a time
    against the same ``province_coord``, each mutating ``state`` before
    the next group's own turn. If an earlier group already cleanly
    swept -- or, for a non-allied later group, if the earlier group's
    own surviving forces are the only occupants left and happen to be
    allied with this later group -- there are no non-allied defenders
    left for this group to fight at all. ``fight_battle()`` itself
    would raise ``ValueError`` for an empty defender list (it has no
    other way to signal "nothing to fight"); here that's checked for
    up front and treated as an uncontested claim instead, the same
    "no defenders present -> uncontested" reading ``turn/
    move_execution.py execute_move()`` already gives a lone attacker
    walking into an empty enemy-owned province. The rulebook's own
    [7.8] text doesn't say how several simultaneous, unrelated
    invasions of the same province are meant to interact once one of
    them has already resolved -- a documented, unsourced-but-reasonable
    design choice (unlike ``multiple_contingents.py``'s own union-chance
    formula, which is real, sourced MARCH TABLE data as of Phase 307).

    **Phase 311 addendum -- ordering the groups for a neutral province**:
    [7.6]/[7.7] itself, for a "provincia neutrale" invaded by more than
    one separate (non-allied, non-united) force in the same turn, gives
    the fighting priority to "l'esercito guidato da chi ha piu
    iniziativa" (the army led by whoever has more Initiative), with
    unit count as the tiebreak when Initiative is equal -- both per the
    project owner's own clarification. That's implemented here as a
    pre-loop sort of ``groups`` (stable, so a full tie keeps the
    original arbitrary order from above) keyed on each group's own
    highest ``turn/initiative.py character_initiative()`` member, then
    that group's own total unit count, both descending -- but *only*
    when ``province_coord`` currently belongs to no kingdom at all
    (``ProvinceState.owner_kingdom_id is None``): the rulebook's own
    wording is scoped to a genuinely neutral province, so a multi-group
    invasion of an *enemy*-owned province still falls through to the
    unsourced arbitrary order documented in the paragraph above,
    unchanged.
    """

    rng = rng if rng is not None else random.Random()
    if not parties:
        raise ValueError("no attacking parties given")

    # Phase 307: each party's own real March skill drives its own chance
    # of uniting with another group (`multiple_contingents.py`'s own
    # MARCH TABLE) -- 0 (the table's own floor) for a party whose leader
    # isn't recorded in `state.leaders`, the same permissive-missing-data
    # convention used throughout this project.
    #
    # Phase 647: a party whose entire army composition is Eagle Wing/
    # Dragon Wing gets 0 too -- "not affected by March ability" at all,
    # not just excluded from the movement-bonus half (Phase 523) --
    # `is_march_immune_party()`'s own docstring for the full sourcing.
    #
    # Phase 754: `Desktop/MOVE.md` sections 5.3/6.4 (see `multiple_
    # contingents.py`'s own Phase 754 addendum for the full account)
    # supply the missing Naval half at ALTA confidence -- when the
    # invasion crosses water (either endpoint's own `effective_terrain()`
    # is Sea), the party's own Naval skill level drives the same MARCH
    # TABLE lookup instead of March. Mirrors this exact file's own
    # `_combat_ability_for_terrain()` -- terrain decides which ability
    # applies, same shape, different ability pair ([6.3] Tactical/Naval
    # there, [4.12]/[4.13] March/Naval here).
    def _party_effective_unite_level(party: MultiAttackerParty) -> int:
        army_types = [state.armies[aid].army_type for aid in party.army_ids if aid in state.armies]
        if is_march_immune_party(army_types):
            return 0
        if party.leader_id not in state.leaders:
            return 0
        origin = state.provinces.get(party.origin_province)
        target = state.provinces.get(province_coord)
        is_sea_move = (origin is not None and origin.effective_terrain() is Terrain.SEA) or (
            target is not None and target.effective_terrain() is Terrain.SEA
        )
        ability = Ability.NAVAL if is_sea_move else Ability.MARCH
        return effective_skill_level(state, state.leaders[party.leader_id], ability)

    attackers = [
        Attacker(
            leader_id=p.leader_id,
            kingdom_id=p.kingdom_id,
            origin_province=p.origin_province,
            march_level=_party_effective_unite_level(p),
        )
        for p in parties
    ]
    groups = group_attackers_into_battles(attackers, state.allied_kingdoms, rng, state.board_width)
    parties_by_leader = {p.leader_id: p for p in parties}

    # Phase 311: a truly neutral province (owner_kingdom_id is None --
    # [7.6]'s own "provincia neutrale") reorders the separate groups by
    # priority before any of them fight, instead of leaving them in
    # whatever order the caller happened to supply -- see this
    # function's own Phase 311 addendum.
    target_province = state.provinces.get(province_coord)
    if target_province is not None and target_province.owner_kingdom_id is None and len(groups) > 1:

        def _group_priority_key(group: list[Attacker]) -> tuple[int, int]:
            max_initiative = max(
                character_initiative(state, state.leaders[member.leader_id]) if member.leader_id in state.leaders else 0
                for member in group
            )
            total_units = sum(len(parties_by_leader[member.leader_id].army_ids) for member in group)
            return (-max_initiative, -total_units)

        groups = sorted(groups, key=_group_priority_key)

    reports = []
    battles = current_phase_battles()
    for position, group in enumerate(groups):
        if battles is not None:  # the groups still to fight are already in the province
            battles.waiting = {
                army_id
                for later in groups[position + 1 :]
                for member in later
                for army_id in parties_by_leader[member.leader_id].army_ids
            }
        combined_army_ids = [
            army_id for member in group for army_id in parties_by_leader[member.leader_id].army_ids
        ]

        contingent_sizes: dict[int, int] = {}
        for member in group:
            contingent_sizes[member.kingdom_id] = contingent_sizes.get(member.kingdom_id, 0) + len(
                parties_by_leader[member.leader_id].army_ids
            )
        claiming_kingdom_id = max(contingent_sizes, key=contingent_sizes.get)
        attacker_origin = next(
            parties_by_leader[member.leader_id].origin_province
            for member in group
            if member.kingdom_id == claiming_kingdom_id
        )

        # 2026-11-19 bug fix, user-confirmed -- see turn/move_execution.py's
        # own matching 2026-11-19 addendum: excludes actual recruitable
        # mercenaries (`ArmyState.is_mercenary`), not every `kingdom_id
        # is None` army (an independent Hero's own personally-led army
        # is a real defender too). `is_attackable_at()`/`is_allied()`
        # both already handle a `None` defender_kingdom_id correctly.
        owner = target_province.owner_kingdom_id if target_province is not None else None
        if (
            owner is not None
            and owner != claiming_kingdom_id
            and state.diplomatic_relations.get(frozenset({owner, claiming_kingdom_id})) is DiplomaticRelation.NEUTRAL
        ):
            reports.append(
                MultiAttackerBattle(
                    leader_ids=[member.leader_id for member in group],
                    report=BattleReport(battle_result=BattleResult(winner="attacker"), conquered=False),
                    fought=False,
                    blocked_owner_kingdom_id=owner,
                )
            )
            continue

        defenders_present = any(
            army.army_id not in combined_army_ids
            and army.army_id not in armies_out_of_battle()
            and not army.is_mercenary
            and (
                is_attackable_at(state, army.kingdom_id, claiming_kingdom_id, target_province)
                if target_province is not None
                else not state.is_allied(army.kingdom_id, claiming_kingdom_id)
            )
            for army in state.armies_at(province_coord)
        )
        if defenders_present:
            army_types_before_battle = snapshot_army_types(state)
            report = fight_battle(
                state,
                claiming_kingdom_id,
                province_coord,
                combined_army_ids,
                loser_retreats=loser_retreats,
                attacker_origin=attacker_origin,
                apply_fanaticism=apply_fanaticism,
                use_real_duel_combat=use_real_duel_combat,
                rng=rng,
            )
            # Phase 716: the cargo sinks with the carrier.
            apply_battle_carrier_destruction(
                state,
                report.destroyed_army_ids,
                report.disbanded_army_ids,
                report.pursuit_destroyed_army_ids,
                coord=province_coord,
                army_types_before_battle=army_types_before_battle,
            )
        else:
            # An earlier group already cleared/claimed the province this
            # same call -- see module docstring's "Phase 73" note.
            # Phase 1043 bug fix -- this branch reported conquered=True
            # but never actually transferred ProvinceState.owner_kingdom_id,
            # unlike move_execution.py execute_move()'s own identical
            # uncontested-conquest case (its own Phase 410 addendum,
            # "entering an enemy or unowned province, uncontested...
            # still conquers it"), which this branch's own docstring
            # claims to mirror. turn_processor.py's own caller
            # (dispatch_multi_attacker_moves) relocates every mover's
            # armies/leader into the province off this exact `conquered`
            # flag, but nothing else here ever touched ownership --
            # leaving the armies physically inside a province the game
            # state still showed as unowned/owned by someone else.
            # `needs_conquest` mirrors move_execution.py's own identical
            # check so an already-friendly province's contest flags
            # aren't needlessly cleared a second time.
            #
            # Phase 1044 bug fix -- `conquered` itself used to be
            # hardcoded True here regardless of `needs_conquest`, unlike
            # move_execution.py's own sibling branch (`conquered = True`
            # only inside `if armies and needs_conquest`). turn_
            # processor.py's own caller reads this same flag straight
            # into its movement-cost calculation
            # (`movement_cost_for_move(battle_occurred=True, conquered=...)`) and into
            # world-event/report narration, so a second, friendly group
            # arriving at a province an earlier group in this same call
            # already conquered -- needs_conquest correctly False, no
            # ownership change -- was still charged the conquest
            # movement cost and could be narrated as freshly conquering
            # a province it merely walked into peacefully.
            needs_conquest = False
            if target_province is not None:
                needs_conquest = target_province.owner_kingdom_id is None or (
                    target_province.owner_kingdom_id != claiming_kingdom_id
                    and not state.is_allied(target_province.owner_kingdom_id, claiming_kingdom_id)
                )
                if needs_conquest:
                    target_province.owner_kingdom_id = claiming_kingdom_id
                    target_province.contested_by_kingdom_id = None
                    target_province.contested_from_coord = None
            report = BattleReport(battle_result=BattleResult(winner="attacker"), conquered=needs_conquest)
        walked_in = not defenders_present and not report.conquered and target_province is not None
        stationed = report.conquered or walked_in
        if stationed:
            # The group now holds the province: from here on a later, hostile group meets it as a defender
            # (``turn_processor._dispatch_multi_attacker_lmove`` still finds them moved and skips them).
            _station_group_in_province(state, [parties_by_leader[member.leader_id] for member in group], province_coord)
        reports.append(
            MultiAttackerBattle(
                leader_ids=[member.leader_id for member in group], report=report, stationed=stationed,
                fought=defenders_present, walked_in=walked_in,
            )
        )

    if battles is not None:
        battles.waiting = set()
    return reports


def _station_group_in_province(state: GameState, parties: list[MultiAttackerParty], province_coord: HexCoord) -> None:
    """Move the armies and leaders of a group that has just conquered ``province_coord`` into it, ahead of the
    caller's own relocation: a second, non-allied group invading the same province in the same phase must find
    them there and fight them (rulebook [7.6]: whoever fights first "se vince conquista la provincia"), not claim the
    province over their heads and end up standing in it beside them."""

    for party in parties:
        for army_id in party.army_ids:
            army = state.armies.get(army_id)
            if army is not None and army.location == party.origin_province:
                army.location = province_coord
        leader = state.leaders.get(party.leader_id)
        if leader is not None and leader.location == party.origin_province:
            leader.location = province_coord
