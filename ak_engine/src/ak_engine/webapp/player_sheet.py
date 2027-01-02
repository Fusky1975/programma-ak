"""ATHAR basic (Adventurer-kings Turn Help Assistance Realization), the player's move sheet (user request, 2027-01-02): a single HTML file the Game Moderator sends to a player together
with the map (MA) and the report (SE). Opened in any browser, with nothing to install, it is the "Compose Moves" page cut
down to one Kingdom; it saves an ``AK(game)T(turn).K(king)`` file that "Upload Move File" turns into a real move file with
the very code the compose page uses. A stand-in until Winsaga is rebuilt.

Nothing reaches the sheet that its player may not know: the page is rendered from :func:`player_view`, a copy of the game
holding only what that Kingdom knows, so a list of choices cannot name anything else. Whatever is not listed (a stranger
met in a province, a place heard of) is typed as a number, as on paper.
"""

from __future__ import annotations

import copy
import json

from ak_engine.models.game_state import GameState
from ak_engine.turn.exploration import feature_hidden_from
from ak_engine.webapp.moves_compose import nested_hero_option_bundle

# The first line of a file saved by the sheet; what follows is the JSON of the fields the player filled in.
PLAYER_FILE_MARKER = "Adventurer-Kings player moves"

# An id no character has, for the "somebody just hired" whose own lists are asked for before the GM knows who he is.
_NEWCOMER_ID = -1


class InvalidPlayerFileError(ValueError):
    """A file that starts like a player's move file but cannot be read as one."""


def player_view(state: GameState, kingdom_id: int) -> GameState:
    """A copy of ``state`` holding only what ``kingdom_id`` knows: its own characters (and allies standing with them), the
    armies it commands or stands beside, their items, the provinces it knows and the places it has found."""

    view = copy.deepcopy(state)

    def friendly(other: int | None) -> bool:
        return other is not None and view.is_allied(other, kingdom_id)

    own = {one.leader_id for one in view.leaders.values() if one.kingdom_id == kingdom_id}
    standing = {view.leaders[leader_id].location for leader_id in own}
    view.leaders = {
        leader_id: one
        for leader_id, one in view.leaders.items()
        if leader_id in own or (one.location in standing and friendly(one.kingdom_id))
    }
    view.dead_leaders = {key: one for key, one in view.dead_leaders.items() if one.kingdom_id == kingdom_id}
    view.armies = {
        key: army
        for key, army in view.armies.items()
        if army.kingdom_id == kingdom_id or (army.location in standing and (army.is_mercenary or friendly(army.kingdom_id)))
    }
    view.items = {key: item for key, item in view.items.items() if item.owner_leader_id in own}
    features = {}
    for key, feature in view.features.items():
        if feature.discovery_level(kingdom_id) <= 0 or feature_hidden_from(state, feature, kingdom_id):
            continue
        feature.guardian_monster = None
        if feature.pending_deal_leader_id not in own:
            feature.pending_deal_leader_id = None
        features[key] = feature
    view.features = features
    view.provinces = {
        coord: province
        for coord, province in view.provinces.items()
        if coord in standing or province.known_to_kingdom(kingdom_id) or province.owner_kingdom_id == kingdom_id
    }
    return view


def hero_bundles(view: GameState, kingdom_id: int, roster) -> tuple[dict, dict]:
    """The lists a nested editor (the orders of a hired, charmed or resurrected character) fills itself with, which the GM
    page asks the server for: ``(by hero id, for a newcomer by the id of who brings him in)``."""

    known = {one.leader_id for one in roster} | set(view.dead_leaders)
    by_hero = {str(hero_id): nested_hero_option_bundle(view, hero_id) for hero_id in sorted(known)}
    newcomer = {}
    for leader in roster:
        stranger = copy.copy(leader)
        stranger.leader_id = _NEWCOMER_ID
        stranger.kingdom_id = kingdom_id
        stranger.is_king = False
        view.leaders[_NEWCOMER_ID] = stranger
        try:
            newcomer[str(leader.leader_id)] = nested_hero_option_bundle(view, _NEWCOMER_ID)
        finally:
            del view.leaders[_NEWCOMER_ID]
    return by_hero, newcomer


def read_player_file(content: bytes) -> dict | None:
    """The ``{"game", "turn", "kingdom", "form"}`` of a file saved by the sheet, or ``None`` for any other file (a move
    file in the usual format)."""

    text = content.decode("utf-8-sig", errors="replace").lstrip()
    if not text.startswith(PLAYER_FILE_MARKER):
        return None
    try:
        data = json.loads(text[len(PLAYER_FILE_MARKER):])
        form = data["form"]
        sheet = {"game": str(data["game"]), "turn": int(data["turn"]), "kingdom": int(data["kingdom"])}
        sheet["form"] = {str(name): str(value) for name, value in form.items()}
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        raise InvalidPlayerFileError("the player's move file is damaged: ask the player to save it again") from exc
    return sheet
