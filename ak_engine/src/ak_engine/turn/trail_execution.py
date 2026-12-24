"""Executing a Trail (rulebook [3.17]) order -- Phase 52, extended with a
standalone multi-phase chase-step primitive in Phase 68 (``advance_trail``,
auto-wired across phases since Phase 70 -- see that section below), and
Actions backfilled from ``turn/turn_processor.py`` in Phase 252.

**Phase 652 correction, kept for the record**: an earlier version of
this note called ``advance_trail`` "not auto-wired anywhere yet" --
stale even when written: ``turn/turn_processor.py``'s own "PERSISTENT
PURSUE/TRAIL CHASE" mechanism (Phase 70) has called it across phases
via ``active_pursuits`` since that same phase.

**[3.17] Trail, quoted in full** (also quoted in ``turn/trail_decode.py``'s
own docstring):

    The character follows and spies on a character, gaining information
    on the character's Actions, race, temper, alignment, treasures
    owned and armies led. If the character is a King, some information
    may be gained concerning the finances, alliances, enemies and
    controlled provinces of the Kingdom. Like the Pursue order, the
    Trail order ends when the character finds and has spied on the
    character for one phase. Further Trail orders would be needed to
    maintain the spying. A character leading an army may not be ordered
    to Trail.

Trail's own catch-up mechanic is [4.33]'s Spy Table, the same shared
"Chance to Pursue **or** Trail" column ``turn/pursue_execution.py``
(Phase 51) already wired up -- ``execute_trail`` reuses ``turn/
spy_table.py``'s ``pursue_catch_up_chance`` and ``turn/movement.py``'s
``hex_distance`` directly, no new formula needed.

**"A character leading an army may not be ordered to Trail" is treated
the same way as Pursue's own army-leading-mismatch rule ([3.16],
Phase 51)**: the order is ignored (``TrailExecutionResult(spied_on=
False, reason=...)``, not an exception -- consistent with this
project's existing convention that an invalid-per-rulebook order
reports itself rather than crashing.

**Phase 159 -- corrects a stale claim in this docstring and closes part
of the intelligence-payload gap.** This module previously claimed
``LeaderState`` had no ``race``, ``temper``, ``alignment``, or
per-leader treasure/magic-item ownership field, and that ``Temper``
itself had no model in this project at all -- both wrong as of this
phase: ``Temper`` has had a real model since Phase 82
(``models/temper.py``), ``LeaderState.temper`` has stored real
per-leader values since Phase 139, and the leader-held item-ownership
registry (``GameState.items_held_by()``) has existed since Phase 140.
Left uncorrected, a future reader would have trusted a doc comment
over the actual code -- the same self-correction policy Phase 55/153
already established elsewhere in this project.

``TrailExecutionResult`` now carries three of [3.17]'s six named
fields on a successful spy: ``temper`` (``target.temper``, ``None`` if
never recorded for that leader -- the same "no data" convention the
field itself already uses), ``treasures_owned``
(``GameState.items_held_by(target.leader_id)``), and ``armies_led``
(``GameState.armies_commanded_by(target.leader_id)``, already computed
once for the catch-up-chance roll and reused here rather than queried
twice).

**Phase 164 closes the alignment field too.** ``LeaderState.alignment``
(Phase 162, added for ``turn/hire_pay.py``'s required-pay formula) is
now a real, stored per-leader value -- not the kingdom-level-only
``KingdomState.alignment``, and not Phase 136's own ``Align_Est``
*estimate* formula (a Trail spy learns the target's true alignment,
not a fuzzy guess; ``turn/intelligence_estimate.py``'s imperfect-
information model is a different, ASpy-only mechanic, not reused
here). ``TrailExecutionResult.alignment`` mirrors ``temper``'s own
"``None`` if never recorded" convention exactly.

**Phase 165 closes the race field too, per direct user instruction
("continua con la razza in Trail").** `LeaderState` still has no
per-leader race field, and none is added here -- there is no source
distinguishing an individual character's race from their Kingdom's own
(the rulebook's own [3.5] Hire text even treats a Hero's race as
something that can coincidentally match or differ from the hiring
King's, but never as separately recorded data this project's Pascal
archive tracks per-character). ``TrailExecutionResult.race`` is instead
sourced the same way `report/turn_report.py
describe_armies_report()`'s own Phase 158 note already established for
`MONSTROUS_ARMY_RACE`-less army types: `KingdomState.race`, looked up
via the target's own `kingdom_id`. An **independent Hero
(`kingdom_id is None`) genuinely has no kingdom to infer a race
from** -- reported as `None`, the same "no data" convention every
other field here already uses, rather than guessing. This does leave
exactly the case [3.17] itself calls out most ("if the character is a
King...") with real data, and the case this project can't source
(an independent Hero) honestly reporting nothing, instead of a
half-correct payload for one target type only.

**Phase 252 closes the sixth and last named field, Actions -- the
target's own ``ActionCode`` for this same phase.** Rather than thread
visibility into every leader's own same-phase dispatch result all the
way down through `plan_dispatch.py dispatch_phase()`/`run_leader_plan()`
(both heavily-used, central functions many other callers depend on),
this is wired as a narrower post-dispatch backfill entirely inside
`turn/turn_processor.py run_turn()` -- the one place that already
assembles every leader's own `PlanPhase` for the current phase label
(`_collect_phase_entries()`) before dispatching any of them. `run_turn()`
builds a `leader_id -> ActionCode` map from that list once per phase,
then -- immediately after dispatching a Trail order and again after
`advance_trail()`'s own persistent-chase continuation -- looks up the
target's own entry in that map and stamps it onto the fresh
`TrailExecutionResult.actions`. `execute_trail()`/`advance_trail()`
themselves are untouched: `actions`, like `request` before it, is a
caller-populated field, not something either function can derive with
the state and arguments it's given today. `None` whenever the target
had no order this phase at all -- idle, or itself mid-chase and
therefore excluded from this phase's own entries -- the same "no data"
convention every other field here already uses, not a guess.

**Phase 166 closes the King-target aggregate case** ("If the character
is a King, some information may be gained concerning the finances,
alliances, enemies and controlled provinces of the Kingdom"). Unlike
Actions above, this data all genuinely exists on `GameState` already
-- `KingdomState.treasury`, `GameState.is_allied()`, and
`ProvinceState.owner_kingdom_id` -- so assembling it needed no new
data model, only a new result type to carry it.
``TrailExecutionResult.king_intelligence`` is a ``KingIntelligence``
(``treasury``, ``allied_kingdom_ids``, ``enemy_kingdom_ids``,
``controlled_provinces``), populated only when ``target.is_king`` is ``True`` and ``None``
otherwise (a Hero's Trail result never carries one -- matches the
rulebook's own "if the character is a King" conditional exactly).
``allied_kingdom_ids`` is computed by checking every other registered
kingdom against `GameState.is_allied()` -- no bulk "all allies of X"
helper existed to reuse, so this walks `state.kingdoms` directly, the
same shape `friendly_provinces_for()` already uses for provinces.

**"Enemies" (2026-11-04) -- the gap this paragraph used to describe is
closed.** This used to say the project had no positive enemy/hostile-
diplomacy registry anywhere, only `GameState.allied_kingdoms` (a
registry of friendly pairs), so treating "not allied" as "enemy" would
have misclassified every merely-unknown or neutral kingdom as hostile
-- worse than reporting nothing. That blocker is gone: `turn/
diplomacy.py`'s own RULES.AK [8] state machine now tracks a real third
state (`GameState.diplomatic_relation()`, `DiplomaticRelation.ENEMY`),
written by a real Break Treat order (`apply_treat_orders()`/`advance_
pending_diplomacy()`) or bridged from a real mid-game save file
(`parser/gw_world_bridge.py`). `KingIntelligence.enemy_kingdom_ids`
(`_build_king_intelligence()` below) now reads that real relation
directly, the exact same shape `allied_kingdom_ids` already uses for
`is_allied()` -- a Neutral kingdom still correctly reports as neither
allied nor enemy, not guessed into either list.

**2026-12-23 -- movement and report brought in line with Pursue.** The trailer now goes to the target's province when
the Trail succeeds and takes one step toward it in a phase that fails (the first one too), and the intelligence is told
in the original's own sentences (``SAY.PAS``: ``_LChEst``, ``_LHasT``, ``_LSLeads``, ``_LOwns``, ``_LSTBase``,
``_LKEn``, ``_LKAll``). Older paragraphs below that describe project-original sentences or a trailer who stays where he
is are kept only as history.

**Phase 68 -- the same scoped multi-phase chase step Phase 66 added for
Pursue.** [3.17] itself draws the parallel explicitly: "Like the Pursue
order, the Trail order ends when the character finds and has spied on
the character for one phase." ``advance_trail`` mirrors ``turn/
pursue_execution.py advance_pursuit`` exactly, reusing that module's
``step_toward_target`` primitive rather than duplicating hex-stepping
logic -- one greedy hex step toward the target's current location, then
a fresh ``execute_trail`` catch-up attempt at the new, shorter distance.
Simpler than Pursue's own version in exactly one respect: a Trail order
never has armies to move alongside the leader ("a character leading an
army may not be ordered to Trail" is already enforced by
``execute_trail`` itself). Same scope boundary as Phase 66, confirmed
with the user for Pursue and carried over unchanged here: not
auto-wired into ``turn/turn_processor.py``'s phase loop, no
movement-point cost, a standalone explicitly-invoked primitive.

**Phase 461 -- wires ``turn/experience.py add_experience()`` into
Trail's own real "informational event" moment.**
``AKGEN_reverse_engineering_report (2).md`` SS3.3's own Spy row (base
10) and SS3.4's own explicit trigger set -- "Spy, Trail, Pursue e
attivita' informative pertinenti" -- name Trail as one of three real
qualifying-event sources for ``Ability.SPY``; Phase 458 wired ASpy
(the first) and deliberately left Trail and Pursue for a later phase,
since each is its own action executor with its own real "qualifying"
moment to identify first. Trail's own moment is exactly the successful
catch-up roll immediately above -- ``spied_on=True`` -- so
``add_experience(trailer, Ability.SPY, 10, rng)`` now fires there,
right before the intelligence payload is assembled, credited to the
trailer (the leader performing the spying), not the target. A failed
catch-up (``spied_on=False``) never reaches this call. ``advance_trail``
needs no separate wiring -- it always resolves through this same
``execute_trail`` call at its own tail, so every multi-phase chase step
gets credit through the identical single choke point.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, ActionCode
from ak_engine.models.game_state import ArmyState, ArmyType, BlackmailClaim, GameState, LeaderState
from ak_engine.models.item import ItemInstance
from ak_engine.models.map import HexCoord
from ak_engine.models.office import Office
from ak_engine.models.race import Race
from ak_engine.models.temper import Temper
from ak_engine.parser.gw_world import DiplomaticRelation
from ak_engine.turn.move_execution import PassingExploration, explore_in_passing
from ak_engine.turn.aspy_execution import _estimate_forces
from ak_engine.turn.blackmail import maybe_detect_blackmail
from ak_engine.turn.discovery_effects import effective_skill_level
from ak_engine.turn.sensed_traits import SPY_EXACT_CHANCE_PER_LEVEL, sensed_traits, spy_exact_roll
from ak_engine.turn.experience import add_experience
from ak_engine.turn.movement import MapBounds, hex_distance
from ak_engine.turn.office_holder import resolve_all_office_holders
from ak_engine.turn.pursue_execution import step_toward_target
from ak_engine.turn.spy_table import estimate_reported_value, pursue_catch_up_chance
from ak_engine.turn.tax_base import compute_tax_base
from ak_engine.turn.trail_decode import TrailRequest


# User ruling 2026-12-23: a successful Trail has a 10% chance for each Spy level of bringing exact information
# (unit names, tax base, treasury, skill levels); otherwise the armies, tax base and skills are estimates.
TRAIL_EXACT_CHANCE_PER_SPY_LEVEL = SPY_EXACT_CHANCE_PER_LEVEL


def _spy_skill_of(state: GameState, leader: LeaderState) -> int:
    return effective_skill_level(state, leader, Ability.SPY)


@dataclass(slots=True, frozen=True)
class KingIntelligence:
    """[3.17]'s King-target aggregate case -- Phase 166, Enemies closed
    2026-11-04. See module docstring for the full "enemies" sourcing.

    The "finances" are the Kingdom's tax base, the only figure the original tells (``_LSTBase``: "[''s Kingdom has a
    total tax base of approximately # gold."), with the trailer's Spy Table margin of error -- or the true figure
    when the Trail is exact, which also learns the treasury (``None`` otherwise).
    """

    tax_base: int
    allied_kingdom_ids: tuple[int, ...]
    enemy_kingdom_ids: tuple[int, ...]
    controlled_provinces: tuple[HexCoord, ...]
    treasury: int | None = None


@dataclass(slots=True)
class TrailExecutionResult:
    spied_on: bool
    reason: str | None = None
    # Phase 159 (temper/treasures_owned/armies_led) + Phase 164
    # (alignment) + Phase 165 (race): five of [3.17]'s six named
    # intelligence fields, only populated when spied_on is True. See
    # module docstring for why the remaining one (Actions) still isn't.
    temper: Temper | None = None
    alignment: Alignment | None = None
    # Phase 165: sourced from the target's own KingdomState.race (there
    # is no per-leader race field) -- None for an independent Hero,
    # who has no kingdom to infer a race from. See module docstring.
    race: Race | None = None
    treasures_owned: tuple[ItemInstance, ...] = ()
    armies_led: tuple[ArmyState, ...] = ()
    # Phase 166: [3.17]'s King-target aggregate case -- only set when
    # the target is a King, None otherwise. See module docstring.
    king_intelligence: KingIntelligence | None = None
    # Phase 213: the originating request, so a caller (report/turn_report.py
    # describe_turn_results()) can resolve the target's own display name.
    # Set by plan_dispatch.py's own dispatcher, not by execute_trail()/
    # advance_trail() themselves -- same convention/reasoning as
    # PursueExecutionResult.request's own Phase 213 note.
    request: TrailRequest | None = None
    # Phase 252: [3.17]'s sixth and last named field -- the target's own
    # ActionCode for this same phase. Set by turn/turn_processor.py's
    # own run_turn(), the only place with visibility into every leader's
    # own phase entry for the current label -- see module docstring.
    # None whenever the target had no order this phase (e.g. mid-chase
    # themselves, or simply idle), the same "no data" convention every
    # other field here already uses.
    actions: ActionCode | None = None
    # Phase 695: `AdvancedAbility.SPY_SUPER_SLEUTH`'s own real text --
    # see `execute_trail()`'s own Phase 695 addendum. Same shape as
    # `turn/pursue_execution.py PursueExecutionResult.guessed_distance`.
    guessed_distance: int | None = None
    # Phase 705: `AdvancedAbility.SPY_EXPANDED_SPYING`'s own "estimates
    # are gained for... offices held" -- see `execute_trail()`'s own
    # Phase 705 addendum. Every real (leader-scoped) Office the target
    # currently holds; empty for a caster who doesn't hold the ability,
    # or for a target who holds none.
    offices_held: tuple[Office, ...] = ()
    # `AdvancedAbility.SPY_EXPANDED_SPYING`'s "estimates are gained for skills": the target's (modified) skill levels
    # for every ability he has, each perturbed by the trailer's own Spy Table margin of error (``turn/spy_table.py
    # estimate_reported_value()``), as (ability, estimated level) pairs. Empty without the ability. Project-original.
    skill_estimates: tuple[tuple[Ability, int], ...] = ()
    # Phase 713: `AdvancedAbility.SPY_BLACKMAIL` -- the real demand just
    # delivered this phase, if the trailer holds the ability, caught up
    # with a foreign King this phase, and the detection roll (`turn/
    # blackmail.py maybe_detect_blackmail()`) succeeded. `None` on every
    # other phase (no roll attempted, a failed roll, or an already-
    # outstanding claim against that Kingdom). See `execute_trail()`'s
    # own Phase 713 addendum.
    blackmail_claim: BlackmailClaim | None = None
    # The armies the target leads as the report tells them: how many of each type, estimated by the trailer
    # (``_LSLeads``: "[ leads approximately ^L^V.", the same estimate a Spy report makes). Empty when ``exact``.
    army_estimate: tuple[tuple[ArmyType, int], ...] = ()
    # Where the trailer stood when the phase began, and where he stands at the end of it (the report's journey).
    trailer_start_location: HexCoord | None = None
    trailer_location: HexCoord | None = None
    # What the trailer explored on arriving (``None`` when he did not travel).
    passing: PassingExploration | None = None
    # The roll of ``TRAIL_EXACT_CHANCE_PER_SPY_LEVEL``: exact information instead of estimates.
    exact: bool = False


def execute_trail(
    state: GameState,
    trailer_leader_id: int,
    request: TrailRequest,
    rng: random.Random | None = None,
    *,
    has_spy_super_sleuth: bool = False,
    caster_has_spy_expanded_spying: bool = False,
    caster_has_spy_blackmail: bool = False,
    step_when_not_caught: bool = True,
    explore_from: HexCoord | None = None,
) -> TrailExecutionResult:
    """One phase of a Trail order (see ``_execute_trail``), plus the trailer's movement, the same as a Pursue's
    (``turn/pursue_execution.py execute_pursue()``; [3.17] "simile al Pursue"): a successful Trail takes him to the
    target's province ("il personaggio raggiunge il suo bersaglio e lo spia"), a chase that did not find the target
    moves him one province toward it. ``advance_trail()``, which has already taken its own step, asks for
    ``step_when_not_caught=False``."""

    trailer = state.leaders.get(trailer_leader_id)
    start_location = trailer.location if trailer is not None else None
    result = _execute_trail(
        state,
        trailer_leader_id,
        request,
        rng,
        has_spy_super_sleuth=has_spy_super_sleuth,
        caster_has_spy_expanded_spying=caster_has_spy_expanded_spying,
        caster_has_spy_blackmail=caster_has_spy_blackmail,
    )
    result.trailer_start_location = start_location
    target = state.leaders.get(request.target_character_id)
    if trailer is not None and target is not None:
        if result.spied_on:
            trailer.location = target.location
        elif step_when_not_caught and result.reason == "did not find the target this phase":
            bounds = MapBounds(state.board_width, state.board_height)
            trailer.location = step_toward_target(trailer.location, target.location, bounds)
    if trailer is not None:
        result.trailer_location = trailer.location
        result.passing = explore_in_passing(state, trailer, explore_from or start_location, trailer.location, rng)
    return result


def _execute_trail(
    state: GameState,
    trailer_leader_id: int,
    request: TrailRequest,
    rng: random.Random | None = None,
    *,
    has_spy_super_sleuth: bool = False,
    caster_has_spy_expanded_spying: bool = False,
    caster_has_spy_blackmail: bool = False,
) -> TrailExecutionResult:
    """Resolve one phase of a Trail order: [3.17]'s no-army restriction, then a Spy
    Table catch-up roll. On success, populates the ``temper``/
    ``alignment``/``race``/``treasures_owned``/``armies_led``/
    ``king_intelligence`` slice of [3.17]'s intelligence payload this
    function can source directly. ``actions`` is left ``None`` here --
    see module docstring's Phase 252 note for why only
    ``turn/turn_processor.py run_turn()`` can populate it.

    **Phase 695 -- `AdvancedAbility.SPY_SUPER_SLEUTH`**: identical
    mechanic and reasoning as `turn/pursue_execution.py execute_pursue()`'s
    own Phase 695 addendum -- automatic success, plus a guessed distance
    perturbed by a uniformly random -1/0/+1 offset, floored at 0.
    **Phase 832**: `guessed_distance` is finally rendered into report
    text, via `report/turn_report.py describe_trail_intelligence()`'s
    own project-original `render_guessed_distance()` -- computed here
    since Phase 695, but never reaching the player before this phase.

    **Phase 705 -- `AdvancedAbility.SPY_EXPANDED_SPYING`**: "with the
    Trail action, estimates are gained for skills, and for offices
    held." Only the offices-held half is modeled -- ``offices_held``,
    every real (leader-scoped) ``Office`` the target currently holds,
    resolved fresh via ``resolve_all_office_holders()`` rather than
    perturbed like a real Spy Table estimate (office-holding is a
    binary GameState fact, not a magnitude with a margin of error).
    The skill-estimate half (2026-12-15, user-requested): no ``Skill_Est``
    routine survives in the source, so it is project-original -- each skill
    level of the target is perturbed with the trailer's Spy Table margin
    of error (``skill_estimates``).
    **Phase 832**: `offices_held` is likewise finally rendered, via
    `describe_trail_intelligence()`'s own project-original `render_
    trail_offices_held()` -- computed here since Phase 705, but never
    reaching the player before this phase (confirmed by grep: zero
    references anywhere in `report/turn_report.py` before it).

    **Phase 713 -- `AdvancedAbility.SPY_BLACKMAIL`**: "ends any phase in
    the same province" is exactly this function's own ``spied_on``
    (the catch-up roll succeeding means the trailer is, this phase,
    co-located with the target) -- see ``turn/blackmail.py``'s own
    module docstring for the full mechanic. ``maybe_detect_blackmail()``
    is a no-op unless the target is a foreign King with no already-
    outstanding claim; it never consumes ``rng`` when it can't apply.
    """

    rng = rng if rng is not None else random.Random()

    trailer = state.leaders.get(trailer_leader_id)
    target = state.leaders.get(request.target_character_id)
    if trailer is None or target is None:
        return TrailExecutionResult(spied_on=False, reason="trailer or target not found")

    if state.armies_commanded_by(trailer.leader_id):
        return TrailExecutionResult(
            spied_on=False, reason="a character leading an army may not be ordered to Trail"
        )

    target_armies = state.armies_commanded_by(target.leader_id)
    same_kingdom = trailer.kingdom_id is not None and trailer.kingdom_id == target.kingdom_id
    distance = hex_distance(trailer.location, target.location, state.board_width)
    chance = pursue_catch_up_chance(
        _spy_skill_of(state, trailer),
        target_leads_army=bool(target_armies),
        distance_provinces=distance,
        same_kingdom=same_kingdom,
    )
    if not has_spy_super_sleuth and rng.random() >= chance:
        return TrailExecutionResult(spied_on=False, reason="did not find the target this phase")

    guessed_distance = max(0, distance + rng.choice((-1, 0, 1))) if has_spy_super_sleuth else None

    add_experience(trailer, Ability.SPY, 10, rng)

    # Phase 1041 bug fix -- `.get()` instead of a bare subscript, same
    # guarded pattern every sibling `_leader_combatant()` builder already
    # uses for this identical "leader.kingdom_id -> KingdomState" lookup
    # (pursue_execution.py/patrol_execution.py/random_encounter_
    # execution.py). `turn/kingdom_bridge.py`'s own sync_leaders_from_
    # kingdom()/sync_leaders_from_gw_world() write a leader's own
    # `kingdom_id` from an unchecked external source (a move file's
    # `.K<N>` filename suffix, or a world-file "Liege" field) with no
    # check that the id actually exists in `state.kingdoms` -- the only
    # validation for that lives one layer up, in the webapp's own
    # upload-time filtering, not in this core engine function.
    target_kingdom = state.kingdoms.get(target.kingdom_id) if target.kingdom_id is not None else None
    # The character's own race first (an Elf Hero serving a Human King is an Elf), the Kingdom's only as a fallback.
    race = target.race if target.race is not None else (target_kingdom.race if target_kingdom is not None else None)
    exact = spy_exact_roll(state, trailer, rng)
    alignment_seen, temper_seen = sensed_traits(state, trailer, target, spy_exact=exact)
    king_intelligence = (
        _build_king_intelligence(state, target.kingdom_id, trailer, exact=exact)
        if target.is_king and target.kingdom_id is not None
        else None
    )
    army_estimate = () if exact else _estimate_forces(
        list(target_armies), _spy_skill_of(state, trailer), state, trailer, f"trail-{target.leader_id}"
    )
    offices_held = (
        tuple(
            office
            for office, holder in resolve_all_office_holders(state).items()
            if holder is not None and holder.leader_id == target.leader_id
        )
        if caster_has_spy_expanded_spying
        else ()
    )
    skill_estimates: tuple[tuple[Ability, int], ...] = ()
    if caster_has_spy_expanded_spying:
        trailer_spy_skill = _spy_skill_of(state, trailer)
        estimates = []
        for ability in Ability:
            level = effective_skill_level(state, target, ability)
            if level > 0:
                estimates.append(
                    (ability, level if exact else estimate_reported_value(level, trailer_spy_skill, rng))
                )
        skill_estimates = tuple(estimates)
    blackmail_claim = maybe_detect_blackmail(state, trailer, target, rng) if caster_has_spy_blackmail else None

    return TrailExecutionResult(
        spied_on=True,
        temper=temper_seen,
        alignment=alignment_seen,
        race=race,
        treasures_owned=tuple(state.items_held_by(target.leader_id)),
        armies_led=tuple(target_armies),
        army_estimate=army_estimate,
        exact=exact,
        king_intelligence=king_intelligence,
        guessed_distance=guessed_distance,
        offices_held=offices_held,
        skill_estimates=skill_estimates,
        blackmail_claim=blackmail_claim,
    )


def _build_king_intelligence(
    state: GameState, kingdom_id: int, trailer: LeaderState, *, exact: bool
) -> KingIntelligence:
    allied_kingdom_ids = tuple(
        other_id for other_id in state.kingdoms if other_id != kingdom_id and state.is_allied(kingdom_id, other_id)
    )
    enemy_kingdom_ids = tuple(
        other_id
        for other_id in state.kingdoms
        if other_id != kingdom_id and state.diplomatic_relation(kingdom_id, other_id) is DiplomaticRelation.ENEMY
    )
    controlled_provinces = tuple(
        province.coord for province in state.provinces.values() if province.owner_kingdom_id == kingdom_id
    )
    # Phase 1041 bug fix -- same `.get()` guard as the `race` lookup above, for a dangling `kingdom_id`.
    kingdom = state.kingdoms.get(kingdom_id)
    # Its own derived stream, so the estimate never shifts any other roll (as ``_estimate_forces()``).
    stream = random.Random(f"trail-tax:{state.game_number}:{state.turn_number}:{trailer.leader_id}:{kingdom_id}")
    tax_base = compute_tax_base(state, kingdom_id)
    return KingIntelligence(
        tax_base=tax_base if exact else estimate_reported_value(tax_base, _spy_skill_of(state, trailer), stream),
        treasury=kingdom.treasury if exact and kingdom is not None else None,
        allied_kingdom_ids=allied_kingdom_ids,
        enemy_kingdom_ids=enemy_kingdom_ids,
        controlled_provinces=controlled_provinces,
    )


def advance_trail(
    state: GameState,
    trailer_leader_id: int,
    request: TrailRequest,
    rng: random.Random | None = None,
    *,
    has_spy_super_sleuth: bool = False,
    caster_has_spy_expanded_spying: bool = False,
    caster_has_spy_blackmail: bool = False,
    board_width: int | None = None,
    board_height: int | None = None,
) -> TrailExecutionResult:
    """Resolve a further phase of an *already-ongoing* Trail: one
    ``turn/pursue_execution.py step_toward_target`` hex-step for the trailer
    (never any armies -- [3.17]'s no-army restriction), then a fresh
    ``execute_trail`` catch-up attempt at the new, shorter distance. See
    module docstring for what's not wired around this (mirrors
    ``advance_pursuit``'s own documented scope exactly).

    ``board_width``/``board_height`` (Phase 780, default ``None``) fall
    back to ``state.board_width``/``.board_height``.
    """

    rng = rng if rng is not None else random.Random()
    board_width = board_width if board_width is not None else state.board_width
    board_height = board_height if board_height is not None else state.board_height

    trailer = state.leaders.get(trailer_leader_id)
    target = state.leaders.get(request.target_character_id)
    if trailer is None or target is None:
        return TrailExecutionResult(spied_on=False, reason="trailer or target not found")

    start_location = trailer.location
    if not state.armies_commanded_by(trailer_leader_id):  # an army leader may not Trail: he goes nowhere
        bounds = MapBounds(board_width, board_height)
        trailer.location = step_toward_target(trailer.location, target.location, bounds)

    result = execute_trail(
        state,
        trailer_leader_id,
        request,
        rng,
        has_spy_super_sleuth=has_spy_super_sleuth,
        caster_has_spy_expanded_spying=caster_has_spy_expanded_spying,
        caster_has_spy_blackmail=caster_has_spy_blackmail,
        step_when_not_caught=False,
        explore_from=start_location,
    )
    result.trailer_start_location = start_location
    return result
