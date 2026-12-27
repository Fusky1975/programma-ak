"""What a Kingdom examining a province from next door is shown when an Illusory Terrain ([4.23.1]) is on it.

The original tells a province seen from outside in one routine (AK.EXE 0x2081B): terrain (0x3907A), provincial race
(0x3B1D5) and army types (0x3B392), each asked "as this Kingdom sees it". The terrain is the one the caster chose. With
Enhanced Illusory Terrain the race and the army type are invented too."""

from dataclasses import dataclass

from ak_engine.models.army_type import ArmyType
from ak_engine.models.game_state import GameState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.turn.discovery_effects import kingdom_sees_through_illusory_terrain

# AK.EXE 0x3B30E: (first letter of the province name + (x AND 3) + 1) MOD 5 picks among the first five races.
_FALSE_RACES = (Race.HUMAN, Race.ELVEN, Race.DWARVEN, Race.ORCISH, Race.DRAGONS)
# The army type that goes with the invented race (CTBOTH.PAS `best_atype`); there is never a second one (0x3B44A).
_FALSE_ARMY_TYPES = {
    Race.HUMAN: ArmyType.LEGION,
    Race.ELVEN: ArmyType.BOWMEN,
    Race.DWARVEN: ArmyType.AXEMEN,
    Race.ORCISH: ArmyType.PHALANX,
    Race.DRAGONS: ArmyType.DRAGON_WING,
}


@dataclass(frozen=True)
class ProvinceIllusion:
    """One Kingdom's view of a province under an Illusory Terrain, taken at the moment it looks (the illusion may be
    gone by the time the reports are written)."""

    terrain: Terrain  # the false terrain
    race: Race | None = None  # Enhanced only: the invented race (NO_RACE for a false sea); None = the real people show
    army_type: ArmyType | None = None  # Enhanced only, with ``race``
    seen_through: bool = False  # Crystal of True Seeing / Ultraviolet Lenses: the truth shows, and the report says so
    by_lenses: bool = False  # which of the two, for that sentence


def false_people(province: ProvinceState) -> tuple[Race, ArmyType | None]:
    """The race and army type an Enhanced Illusory Terrain invents. A false sea has neither."""

    if province.illusory_terrain is Terrain.SEA:
        return Race.NO_RACE, None
    initial = ord(province.name[0]) if province.name else 0
    race = _FALSE_RACES[(initial + (province.coord.x & 3) + 1) % 5]
    return race, _FALSE_ARMY_TYPES[race]


def is_undeceived(state: GameState, province: ProvinceState, kingdom_id: int) -> bool:
    """The province's owner, the Kingdom that cast the illusion, and a Kingdom with a leader or an army inside
    ("chi vi entra scoprirà l'inganno") know better."""

    if kingdom_id in (province.owner_kingdom_id, province.illusory_terrain_by_kingdom_id):
        return True
    return any(army.kingdom_id == kingdom_id for army in state.armies_at(province.coord)) or any(
        leader.kingdom_id == kingdom_id for leader in state.leaders_at(province.coord)
    )


def illusion_seen_by(state: GameState, province: ProvinceState, kingdom_id: int) -> ProvinceIllusion | None:
    """``None`` when ``kingdom_id`` is simply told the truth."""

    if province.illusory_terrain is None or is_undeceived(state, province, kingdom_id):
        return None
    if kingdom_sees_through_illusory_terrain(state, kingdom_id):
        from ak_engine.models.discovery import Discovery

        kingdom = state.kingdoms.get(kingdom_id)
        by_lenses = kingdom is not None and Discovery.ULTRAVIOLET_LENSES in kingdom.discoveries
        return ProvinceIllusion(province.illusory_terrain, seen_through=True, by_lenses=by_lenses)
    if not province.illusory_terrain_enhanced:
        return ProvinceIllusion(province.illusory_terrain)
    race, army_type = false_people(province)
    return ProvinceIllusion(province.illusory_terrain, race, army_type)


def illusions_seen(state: GameState, kingdom_id: int, coords) -> dict[HexCoord, ProvinceIllusion]:
    """The illusions among ``coords`` as ``kingdom_id`` meets them."""

    seen: dict[HexCoord, ProvinceIllusion] = {}
    for coord in coords:
        province = state.provinces.get(coord)
        illusion = illusion_seen_by(state, province, kingdom_id) if province is not None else None
        if illusion is not None:
            seen[coord] = illusion
    return seen
