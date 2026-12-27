""""Create World" (Phase 4 of the GM interface): turns a Phase 2 King
roster (``webapp/players.py``, name/race/alignment only, no real
``KingdomState``/``LeaderState`` yet) into a fully generated, populated
``GameState`` -- the same one-shot ``KingdomState``+``LeaderState``+
``KingSetup`` construction ``cli.py _cmd_new_game`` already does from a
JSON roster, run here from the webapp's own roster instead.

Every King's Home province is auto-placed (``KingSetup.home_coord=None``,
``worldgen/king_home_placement.py``'s own project-original rules) --
there is no map yet at roster-entry time (Phase 2) for the GM to have
pinned an explicit Home coordinate to, so this phase doesn't offer one.
"""

from __future__ import annotations

from pathlib import Path

from ak_engine.models.game_state import GameState, KingdomState, LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.webapp.games import GameMeta, game_dir, open_game, save_game
from ak_engine.webapp.players import MIN_PLAYERS, list_players, max_players
from ak_engine.worldgen.generate_new_game import KingSetup, generate_new_game
from ak_engine.worldgen.king_talent import build_king_skill_table
from ak_engine.worldgen.pascal_random import PascalRandom
from ak_engine.worldgen.place_map import DEFAULT_HEIGHT, DEFAULT_WIDTH


class WorldAlreadyCreatedError(Exception):
    """Raised when a game's world has already been generated (``state.kingdoms``
    is non-empty) -- creating it again would silently discard the real,
    already-in-progress game."""


class RosterOutOfBoundsError(Exception):
    """Raised when the roster's own player count isn't within [MIN_PLAYERS,
    the game's own maximum (``max_players()``) at the moment "Create World" is invoked."""

    def __init__(self, player_count: int, limit: int) -> None:
        super().__init__(f"roster has {player_count} players, need {MIN_PLAYERS}-{limit}")
        self.player_count = player_count
        self.limit = limit


def create_world(
    root: Path, slug: str, *, width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT, seed: int
) -> tuple[GameMeta, GameState]:
    """Builds the real ``KingdomState``/``LeaderState`` for every roster
    entry, then runs the full ``generate_new_game()`` pipeline against
    them, saving the result. Raises ``WorldAlreadyCreatedError``/
    ``RosterOutOfBoundsError`` rather than silently regenerating an
    existing world or a roster outside the rulebook's own 2-12 bound.
    """

    _, state = open_game(root, slug)
    if state.kingdoms:
        raise WorldAlreadyCreatedError(slug)

    players = list_players(game_dir(root, slug))
    limit = max_players(state.super_ak)
    if not (MIN_PLAYERS <= len(players) <= limit):
        raise RosterOutOfBoundsError(len(players), limit)

    king_setups: list[KingSetup] = []
    for kingdom_id, player in enumerate(players, start=1):
        placeholder_home = HexCoord(0, 0)  # generate_new_game() overwrites this with the real, auto-placed Home
        state.add_kingdom(
            KingdomState(
                kingdom_id,
                player.name,
                player.race_enum,
                player.alignment_enum,
                placeholder_home,
                player_name=player.player_name,
                player_email=player.player_email,
                player_phone=player.player_phone,
            )
        )
        state.add_leader(
            LeaderState(
                kingdom_id,
                kingdom_id=kingdom_id,
                name=player.name,
                location=placeholder_home,
                is_king=True,
                race=player.race_enum,
                alignment=player.alignment_enum,
                temper=player.temper_enum,
                sex=player.sex_enum,
                # Rulebook [2.1]'s own automatic +1 Melee/Archery/Sage and
                # Divine/Undead White<->Necromancy overrides apply
                # regardless of the player's own talent_allocation choice
                # (which may be empty, e.g. for a players.json predating
                # this field) -- build_king_skill_table() already bakes
                # both in on top of whatever points were actually chosen.
                skills=build_king_skill_table(player.talent_allocation_by_ability, player.alignment_enum),
            )
        )
        king_setups.append(KingSetup(leader_id=kingdom_id, race=player.race_enum, home_coord=None))

    rng = PascalRandom(seed)
    generate_new_game(rng, state, king_setups, width=width, height=height)

    meta = save_game(root, slug, state)
    return meta, state
