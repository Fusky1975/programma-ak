"""The race of an army: a fact of the army, not of whoever owns it.

Rulebook [3.4]: a unit levied from the people "sarà della stessa razza della popolazione che vive nella provincia";
the real ARMIES reports show it per army (SE3__T10.K1: "24th Garrison Elf" and "18th Garrison Human" in the same
Kingdom, "22nd Garrison Elf" beside "18th Garrison Human" in Amberleaf). It follows the army through a Disband, a
desertion, a defeat that turns it into a mercenary band, and a hire. ``ArmyState.race`` keeps it; ``None`` means "not
recorded" (an older save, a hand-built test army) and is derived as before.
"""

from __future__ import annotations

from ak_engine.models.army_type import MONSTROUS_ARMY_RACE
from ak_engine.models.game_state import ArmyState, GameState
from ak_engine.models.race import HUMANOID_RACES, Race


def derive_army_race(state: GameState, army: ArmyState) -> Race | None:
    """The race the army fights as: the recorded one, else its type's own (a Dragon is a Dragon), else its Kingdom's, else --
    an army no Kingdom owns, such as the native garrison of an independent province -- the humanoid race of the province
    it stands in. ``None`` when nothing says (no race-based bonus at all)."""

    if army.race is not None:
        return army.race
    monstrous = MONSTROUS_ARMY_RACE.get(army.army_type)
    if monstrous is not None:
        return monstrous
    kingdom = state.kingdoms.get(army.kingdom_id) if army.kingdom_id is not None else None
    if kingdom is not None:
        return kingdom.race
    province = state.provinces.get(army.location)
    if province is not None and province.race in HUMANOID_RACES:
        return province.race
    return None


def freeze_army_race(state: GameState, army: ArmyState) -> None:
    """Records the army's race on the army itself (before it changes hands), so that it no longer depends on its owner."""

    if army.race is None and army.army_type not in MONSTROUS_ARMY_RACE:
        army.race = derive_army_race(state, army)


def levied_army_race(army_type, province_race: Race | None) -> Race | None:
    """The race of a unit levied from the people of a province: the population's, for the humanoid races; ``None`` for the
    army types that have a race of their own and for a province without a humanoid population."""

    if army_type in MONSTROUS_ARMY_RACE or province_race not in HUMANOID_RACES:
        return None
    return province_race


def record_native_army_races(state: GameState) -> None:
    """Records, before anything moves, the race of every native garrison that has none (a game generated before the race
    became a fact of the army): such an army still stands in the province whose people it was raised from, so its race is
    that province's -- and it keeps it when a battle turns it into a wandering mercenary band."""

    for army in state.armies.values():
        if army.race is None and army.kingdom_id is None and not army.is_mercenary:
            freeze_army_race(state, army)
