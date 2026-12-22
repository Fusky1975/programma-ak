"""Changing weapon with the Use Item tactic (rulebook [5.1]: "Se un personaggio ha due armi magici, può, con
l'ordine Use Magic Item, specificare quale delle due intende adoperare. Questo non implica il consumo di un
round."; AK.OVR 0xD41A takes the weapon up and goes straight on to the next tactic).

Orders at the head of a plan choose the weapon the fight begins with (without one it is the lowest numbered,
``equipped_combat_weapon()``); later ones change it at that point of the plan, any number of times."""

from __future__ import annotations

from collections.abc import Sequence

from ak_engine.models.enums import Maneuver
from ak_engine.models.game_state import GameState
from ak_engine.models.treasure import WIELDABLE_WEAPONS, Treasure
from ak_engine.turn.search_decode import SearchTactic


def weapon_of_tactic(state: GameState, leader_id: int | None, tactic: SearchTactic) -> Treasure | None:
    """The weapon a Use Item tactic takes up, or ``None`` if the tactic is anything else (a wand, an item not held)."""

    if leader_id is None or tactic.maneuver is not Maneuver.USE_MI:
        return None
    item = state.items.get(tactic.sub_object)
    if item is None or item.owner_leader_id != leader_id or item.treasure not in WIELDABLE_WEAPONS:
        return None
    return item.treasure


def split_opening_weapons(
    state: GameState, leader_id: int | None, tactics: Sequence[SearchTactic]
) -> tuple[Treasure | None, list[SearchTactic]]:
    """``(weapon chosen before anything else, the plan from its first other tactic)``. The second is what "the
    plan's first tactic" means to every other rule (an opening Talk stays an opening Talk)."""

    weapon: Treasure | None = None
    for position, tactic in enumerate(tactics):
        chosen = weapon_of_tactic(state, leader_id, tactic)
        if chosen is None:
            return weapon, list(tactics[position:])
        weapon = chosen
    return weapon, []
