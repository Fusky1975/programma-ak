"""Changing weapon with the Use Item tactic (rulebook [5.1]: "Se un personaggio ha due armi magici, può, con
l'ordine Use Magic Item, specificare quale delle due intende adoperare. Questo non implica il consumo di un
round."; AK.OVR 0xD41A takes the weapon up and goes straight on to the next tactic).

Orders at the head of a plan choose the weapon the fight begins with (without one it is the lowest numbered,
``equipped_combat_weapon()``); later ones change it at that point of the plan, any number of times."""

from __future__ import annotations

from collections.abc import Sequence

from ak_engine.models.enums import Maneuver
from ak_engine.models.game_state import GameState
from ak_engine.models.treasure import TREASURE_WAND_SPELL, WIELDABLE_WEAPONS, Treasure
from ak_engine.turn.encounter import combat_spell_ability
from ak_engine.turn.search_decode import SearchTactic

# TREASAB.X2: every wand casts "at skill-2" (the same figure ``turn/search_execution.py`` uses in a Search).
WAND_CAST_SKILL_LEVEL = 2


def wand_cast_tactic(state: GameState, leader_id: int | None, tactic: SearchTactic) -> SearchTactic:
    """A Use Item tactic naming a wand of a combat spell, read as the Cast of that spell (rulebook [5.1]: "Gli effetti
    sono simili agli incantesimi veri e propri, solo che riescono automaticamente e non hanno limite"); any other
    tactic as it is. The charge is checked when the plan reaches it, not here."""

    if leader_id is None or tactic.maneuver is not Maneuver.USE_MI:
        return tactic
    item = state.items.get(tactic.sub_object)
    if item is None or item.owner_leader_id != leader_id:
        return tactic
    spell = TREASURE_WAND_SPELL.get(item.treasure)
    if spell is None or combat_spell_ability(spell) is None:
        return tactic
    return SearchTactic(maneuver=Maneuver.CAST, sub_object=spell.value, wand_item_id=item.item_id)


def wand_is_charged(state: GameState, leader_id: int | None, tactic: SearchTactic) -> bool:
    """Whether the wand of a ``wand_cast_tactic()`` can still be used (held by this character, with a charge)."""

    item = state.items.get(tactic.wand_item_id)
    return item is not None and item.owner_leader_id == leader_id and item.charges > 0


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
