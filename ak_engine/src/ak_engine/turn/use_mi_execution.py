"""Executing a Use Magic Item order end-to-end (rulebook [3.11]) -- Phase 141.

``turn/use_mi_decode.py`` (Phase 24) could only decode ``UseMIRequest.
item_instance_id`` as an opaque global item-instance id, with no way to
resolve it to a real item: "this project has no way to build an
item-instance registry... there's no Pascal source describing how
instances come into existence." Phase 140's ``GameState.items``
registry (``models/item.py ItemInstance``) closes exactly that gap for
population; this module is the consumer that was blocked on it.

**Resolving the item, and rejecting a Use_MI on one the caster doesn't
hold**: ``request.item_instance_id`` is looked up in ``state.items``
directly (the same registry Trade/Give's own item path already reads,
Phase 140). A missing id, or one whose ``owner_leader_id`` isn't the
acting leader, fails outright -- the rulebook's own [3.11] wording
("specifying the ID number of the magic item") only makes sense for an
item the caster actually has.

**Only 35 of the 113 ``Treasure`` ordinals are legitimate Use_MI
targets** ([5.9], already established in ``turn/use_mi_decode.py``'s
own docstring and ``models/treasure.py USE_MI_TARGET_CATEGORIES``):

- **The 20 spell-casting wands** (``TreasureCategory.SPELL_WAND``)
  dispatch into ``turn/cast_execution.py execute_cast()`` for the
  matching ``Spell`` (``TREASURE_WAND_SPELL``). Two real mechanical
  differences from an ordinary Cast order, both sourced:

  - Rulebook [3.11]: "A spell cast from a magic item is automatically
    successful" -- no 15%+15%/level roll at all.
  - ``TREASAB.X2``'s own label for every one of the 20 wands reads
    ``"Cast '<Spell>' at skill-2"`` (``models/treasure.py
    TREASURE_LABEL``, transcribed verbatim in Phase 77) -- every
    level-dependent magnitude (Tornado's/Plague's per-unit destroy
    chance, Illus_Armies' strength bonus, Bless's graveyard-cleanup
    chance, Skeletal_Army's raised-army count) uses a fixed skill level
    of 2, regardless of what (if anything) the caster's own
    ``LeaderState.skills`` records.

  Both are implemented as ``execute_cast()``'s new ``wand_skill_level``
  parameter (Phase 141, see that module's own docstring) rather than
  duplicating any of Cast's 13 real spell-effect implementations here.

  **Charge consumption (Phase 172).** ``TREASURE.X2``'s own description,
  identical across all 20 wands (e.g. the Wand of Fire's own entry):
  "There is a certain number of charges in this item, and each time you
  cast the spell you use up a charge. When all charges are used up, the
  item becomes useless." Two rules follow directly:

  - An item at ``charges <= 0`` is rejected outright, *before* attempting
    the cast at all ("becomes useless") -- ``reason="item has no charges
    remaining"``.
  - A charge is spent only when the cast genuinely happens
    (``cast_result.applied is True``) -- not on a validation failure
    ("target not found", out of range, etc.), since those never reach
    the spell's own automatic-success rule in the first place and
    nothing was actually "cast." ``ItemInstance.charges`` (``trcharges``,
    Phase 140) is decremented by exactly 1 in that case.

- **The 15 one-shot skill books** (``TreasureCategory.SKILL_BOOK``):
  "a one-shot, self-consuming +1 to one Ability when read"
  (``models/treasure.py``'s own docstring, [5.9]). Applied directly to
  the reader's own ``LeaderState.skills`` (creating a fresh all-zero
  ``SkillTable`` first if none was recorded -- the same ``_get_or_create_
  skills`` convention ``turn/practice_execution.py`` already established
  for exactly this "no ability data at all" case), clamped to
  ``skillrange``'s own real ceiling of 9 (``CTBOTH.PAS``). The book
  itself is then removed from ``GameState.items`` entirely
  (``GameState.remove_item()``) -- "self-consuming" read literally, not
  left behind as a depleted-but-still-owned instance.

- **Every other category "operates automatically"** per [5.9] (passive
  ability items, combat weapons, leadership weapons, anti-magic
  amulets, monster-command items, gold hoards, quest items, the
  sentinel, named uniques, unused extension slots) -- never a Use_MI
  target at all. Attempting one fails with a clear, honest reason
  rather than silently doing nothing.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import GameState
from ak_engine.turn.practice_execution import grant_advanced_ability_for_level
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.treasure import (
    TREASURE_BOOK_ABILITY,
    TREASURE_CATEGORY,
    TREASURE_WAND_SPELL,
    Treasure,
    TreasureCategory,
)
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import CastExecutionResult, execute_cast
from ak_engine.turn.use_mi_decode import UseMIRequest

# TREASAB.X2: every one of the 20 wands' own label reads "Cast '<Spell>' at skill-2".
USE_MI_WAND_SKILL_LEVEL = 2

# CTBOTH.PAS: skillrange = 0..9.
MAX_SKILL_LEVEL = 9

# Phase 542: AKGEN_reverse_engineering_report (4).md SS6.2, RUMORS.PAS:839-857
# -- every charged item marks the caster's intent Melee EXCEPT these two.
USE_MI_NON_AGGRESSIVE_WANDS = frozenset({Treasure.WAND_CHARM, Treasure.WAND_INVISIBILITY})


@dataclass(slots=True)
class UseMIExecutionResult:
    applied: bool
    reason: str | None = None
    cast_result: CastExecutionResult | None = None  # set when a wand triggered a spell cast
    battle_report: object | None = None  # the battle a wand-raised Skeletal Army forced, if any
    ability_boosted: Ability | None = None  # set when a book was read
    # Phase 833 bug fix: the book's own real Treasure identity, set
    # alongside `ability_boosted` -- needed because `state.remove_item()`
    # (a few lines below in the real SKILL_BOOK branch) removes the book
    # from `GameState.items` before this result is ever seen by the
    # report layer, so `report/turn_report.py describe_turn_results()`
    # has no way to resolve which book was read from `state` alone by
    # the time it runs (the same "post-mutation, state no longer has the
    # fact" class of gap the dead-actor-narration pattern already
    # documents for leaders, here for an item instead). Without this
    # field, `render_skill_book_read()` (Phase 148, project-original, on
    # the user's own explicit request) had no real caller anywhere --
    # confirmed by grep, a skill-book Use_MI produced zero turn-report
    # narration despite the mechanic itself applying correctly.
    book_treasure: Treasure | None = None
    # The wand a successful cast was made with (SAY.PAS `_LUse`: "invoked the \"), and whether that cast used its last
    # charge and the item crumbled to dust (`_TrDust`) -- the item is gone from ``GameState.items`` by the time the report
    # reads it, as with a book.
    wand_treasure: Treasure | None = None
    wand_exhausted: bool = False
    # Phase 542: sourced from the dossier's own intent-classification rule
    # (see USE_MI_NON_AGGRESSIVE_WANDS above), but this project has no
    # simulated monster/AI reaction system for ANY action type to consume
    # it with yet -- wandering encounters are pure report narrative
    # (models/local_encounter.py LocalEncounterEvent), never a decision
    # branch. Exposed anyway, the same "structure/primitive is sourced
    # even though automatic consumption isn't" split this project already
    # accepted for ItemInstance/GameState.add_item() (Phase 140).
    marks_aggressive_intent: bool = False
    # Stamped by ``plan_dispatch._dispatch_use_mi()``: the order as decoded, so the report can name the item number of a refused order.
    request: UseMIRequest | None = None


def execute_use_mi(
    state: GameState,
    kingdom_id: int,
    leader_id: int,
    request: UseMIRequest,
    rng: random.Random | None = None,
    *,
    board_width: int | None = None,
) -> UseMIExecutionResult:
    """Apply a decoded Use_MI request to ``state``. See the module docstring for exactly
    which of the 113 ``Treasure`` ordinals this can resolve, and why the
    other 78 (all "operating automatically" per [5.9]) fail with a clear
    reason instead.

    ``board_width`` (Phase 780, default ``None``) falls back to ``state.
    board_width``.

    **Phase 826 bug fix**: the acting leader (the one issuing this
    Use_MI order) was never checked for liveness at all -- a leader who
    died earlier in the same turn can still have a later-phase Use_MI
    order dispatched for them, since ``turn/plan_dispatch.py``'s own
    per-phase loop has no leader-liveness gate of its own (the same
    "dead leader with a stale later-phase order" gap already fixed for
    Leave/Pick_Up (Phase 821), Practice (822), Hire (823), ASpy (824),
    and Recruit (825)). ``GameState.remove_leader()`` never clears an
    ordinary dead Hero's own ``ItemInstance.owner_leader_id`` entries
    (only a King's own throne gets a live successor under the same id),
    so the existing ``item.owner_leader_id != leader_id`` check right
    below does *not* filter this out -- a skill-book Use_MI reaches the
    ``TreasureCategory.SKILL_BOOK`` branch's own bare ``state.leaders[
    leader_id]`` lookup and raises an unhandled ``KeyError`` (caught
    upstream by ``run_leader_plan()``'s own top-level ``try``/``except``,
    so it never crashed the whole turn, but an opaque exception instead
    of a clean refusal). A spell-wand Use_MI reaching ``turn/cast_
    execution.py execute_cast()``'s own per-spell handlers has the
    identical, already-documented, deliberately-not-fixed bare-index
    exposure there (a separate, lower-priority style observation from
    this same review, unaffected by this fix's own narrower scope).
    Resolved by refusing outright, before any item lookup, whenever the
    acting leader no longer exists.
    """

    if leader_id not in state.leaders:
        return UseMIExecutionResult(applied=False, reason="acting leader not found")

    board_width = board_width if board_width is not None else state.board_width
    item = state.items.get(request.item_instance_id)
    if item is None:
        return UseMIExecutionResult(applied=False, reason="item not found")
    if item.owner_leader_id != leader_id:
        return UseMIExecutionResult(applied=False, reason="leader does not possess this item")

    category = TREASURE_CATEGORY.get(item.treasure)

    if category is TreasureCategory.SPELL_WAND:
        if item.charges <= 0:
            return UseMIExecutionResult(applied=False, reason="item has no charges remaining")

        spell = TREASURE_WAND_SPELL[item.treasure]
        hidden_feature_id = None
        terrain = request.terrain
        if spell is Spell.HIDE_FEATURE and terrain is not None:
            # the second slot of a Hide Feature wand order is the chosen feature, not a terrain
            hidden_feature_id = int(getattr(terrain, "value", terrain))
            terrain = None
        cast_request = CastRequest(spell=spell, target=request.target, terrain=terrain, feature_id=hidden_feature_id)
        cast_result = execute_cast(
            state,
            kingdom_id,
            leader_id,
            cast_request,
            rng,
            board_width=board_width,
            wand_skill_level=USE_MI_WAND_SKILL_LEVEL,
        )
        exhausted = False
        if cast_result.applied:
            item.charges -= 1
            if item.charges <= 0:
                # [5.9] "Quando la loro carica e' esaurita si disintegrano" (SAY.PAS `_TrDust`).
                state.remove_item(item.item_id)
                exhausted = True
        marks_aggressive_intent = cast_result.applied and item.treasure not in USE_MI_NON_AGGRESSIVE_WANDS
        return UseMIExecutionResult(
            applied=cast_result.applied,
            reason=cast_result.reason,
            cast_result=cast_result,
            marks_aggressive_intent=marks_aggressive_intent,
            wand_treasure=item.treasure,
            wand_exhausted=exhausted,
        )

    if category is TreasureCategory.SKILL_BOOK:
        ability = TREASURE_BOOK_ABILITY[item.treasure]
        leader = state.leaders[leader_id]
        if leader.skills is None:
            leader.skills = SkillTable([0] * 30)

        skill, aptitude = leader.skills.pair_for_ability(ability)
        if skill >= MAX_SKILL_LEVEL:
            # Nothing to gain at the top of the range: the book is not wasted (and the report does not claim a rise).
            return UseMIExecutionResult(applied=False, reason="skill already at its maximum level")
        leader.skills.set_pair_for_ability(ability, min(skill + 1, MAX_SKILL_LEVEL), aptitude)
        if skill + 1 >= 5 and skill + 1 <= MAX_SKILL_LEVEL:
            grant_advanced_ability_for_level(state, leader, ability, skill + 1)  # a high level grants its ability
        book_treasure = item.treasure
        state.remove_item(item.item_id)
        return UseMIExecutionResult(applied=True, ability_boosted=ability, book_treasure=book_treasure)

    return UseMIExecutionResult(applied=False, reason="not a Use_MI target -- operates automatically")
