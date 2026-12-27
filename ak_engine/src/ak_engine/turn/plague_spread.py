"""Plague's own spread-to-adjacent-provinces mechanic -- rulebook
[4.25.3] (quoted in full, ``RULES.AK`` ~line 968): "The caster names a
province to be afflicted... If successful, each army in the province
has a 10% chance of being destroyed, plus 10% per level of the
spellcaster. If a unit survives a plague, it's immunized from dying in
future plagues (it may instead drop a level in quality.) Only the four
humanoid races are affected. Be careful! The next phase, there is a
15% chance per adjacent province that the plague will spread, and it
can spread further each phase after that. Casting more than one Plague
spell does not have a cumulative effect."

Phase 233 -- the last unmodeled piece of this rule. The initial cast
(``turn/cast_execution.py _execute_plague()``) and the army-exposure/
immunity rules it shares with this module (``apply_plague_exposure()``)
were already real and sourced; only the propagation itself -- and the
persistent ``ProvinceState.plague_active`` flag it needs -- was
confirmed absent until now (that function's own Phase 232-era docstring
said so explicitly: "The 15%/phase spread to an adjacent province stays
unmodeled... a natural follow-up, not attempted this phase").

**"The next phase... it can spread further each phase after that"**:
read as one hop per call, not a same-call cascade -- ``resolve_plague_
spread()`` snapshots every currently-`plague_active` province *before*
rolling any spread, so a province infected during this same call never
also spreads within it; a second, newly-infected wave only becomes a
source the *next* time this function runs. That's a direct reading of
"the next phase" (propagation is gradual, phase by phase), not a
guessed rate-limit.

**Spread exposure carries the level of the cast** (revised 2026-12-11 from the original's compiled code, replacing an earlier
"base 10%, no caster level" design choice): the plague keeps a level (``ProvinceState.plague_level``) and a province reached by the
spread is exposed with 10% + 10% per level, as the cast was. A province also spreads only once (``plague_spent``).

**Meant to be called once per phase boundary from ``turn/
turn_processor.py``**, the same "runs before every phase after the
first" convention `_dispatch_contested_rebattles` already established
(Phase 55) -- reusing that exact call site keeps "the next phase" as
literal as this project's own phase-by-phase turn loop allows.
"""

from __future__ import annotations

import random

from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import GameState
from ak_engine.models.map import HexCoord
from ak_engine.turn.cast_execution import (
    PLAGUE_BASE_DESTROY_CHANCE,
    PLAGUE_DESTROY_CHANCE_PER_LEVEL,
    apply_plague_exposure,
    kingdom_has_discovery,
)
from ak_engine.turn.discovery_effects import province_halves_spell_chance
from ak_engine.turn.movement import MapBounds, neighbors

# [4.25.3]: "il 15% di probabilita' per ogni provincia adiacente che la
# pestilenza si propaghi."
PLAGUE_SPREAD_CHANCE = 0.15


def _spread_chance(state: GameState, coord: HexCoord) -> float:
    """The chance of the Plague reaching the province at ``coord`` (``AK.OVR`` 0xD012-0xD096:
    ``0.15 * (1 - Penicillin(owner)) / (1 + Protected(owner, Necromancy))``)."""

    if kingdom_has_discovery(state, state.provinces[coord].owner_kingdom_id, Discovery.PENICILLIN):
        return 0.0
    if province_halves_spell_chance(state, coord, Ability.NECROMANCY):
        return PLAGUE_SPREAD_CHANCE / 2
    return PLAGUE_SPREAD_CHANCE


def resolve_plague_spread(state: GameState, rng: random.Random, bounds: MapBounds) -> list[HexCoord]:
    """Rolls one spread attempt per (afflicted province that has not spread yet, unafflicted neighbor) pair -- see module
    docstring for the "one hop per call" choice. Returns the coordinates newly infected this call (possibly empty), for a
    caller to narrate -- this function itself doesn't render anything (the same "compute, don't narrate" separation
    ``turn/battle_orchestrator.py fight_battle()`` already established for `report/turn_report.py`'s own recorders).

    **Read from the original's compiled code (``AK.OVR`` 0xCEB0, 2026-12-11)**: a province spreads *once* -- after its one
    round of attempts on the neighbours it is spent (``Plague_Val`` 12) and never tries again that turn (``plague_spent``) --
    and it hands its own level on: a province reached by the spread is hit with the chance of the original cast, 10% + 10% per
    level (``plague_level``), not the bare 10%. Each neighbour gets its own 15% roll (the Random call is inside the
    loop over the six directions), changed by the neighbour's *owner Kingdom*: no spread into the lands of a Kingdom with
    Penicillin, half the chance where its amulet against Necromancy protects them (:func:`_spread_chance`).
    """

    source_coords = [
        coord for coord, province in state.provinces.items() if province.plague_active and not province.plague_spent
    ]
    newly_infected: list[HexCoord] = []
    for coord in source_coords:
        source = state.provinces[coord]
        chance = PLAGUE_BASE_DESTROY_CHANCE + PLAGUE_DESTROY_CHANCE_PER_LEVEL * source.plague_level
        for neighbor_coord in neighbors(coord, bounds):
            neighbor = state.provinces.get(neighbor_coord)
            if neighbor is None or neighbor.plague_active:
                continue
            if rng.random() < _spread_chance(state, neighbor_coord):
                neighbor.plague_active = True
                neighbor.plague_level = source.plague_level
                state.plague_spread_owners[neighbor_coord] = neighbor.owner_kingdom_id
                state.plague_spread_effects[neighbor_coord] = apply_plague_exposure(state, neighbor_coord, chance, rng)
                newly_infected.append(neighbor_coord)
        source.plague_spent = True
    return newly_infected
