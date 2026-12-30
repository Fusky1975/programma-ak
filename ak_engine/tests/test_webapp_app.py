"""Tests for webapp/app.py -- the Flask routes (Phase 1: game registry
screen only; later phases add their own route tests)."""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ARMY_TYPE_NAME, ArmyType
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Ability, ActionCode, Maneuver, Spell
from ak_engine.models.game_state import BlackmailClaim
from ak_engine.models.game_type import GameType
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster, MonsterEngagementState
from ak_engine.models.office import Office
from ak_engine.models.race import Race
from ak_engine.models.sex import Sex
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import Treasure
from ak_engine.turn.combat import Quality
from ak_engine.turn.encounter import MonsterTalkReply
from ak_engine.webapp.app import MERIT_TALLY_FIELDS, create_app, display_name
from ak_engine.webapp.games import create_game, game_dir, list_games, open_game, save_game
from ak_engine.turn.succession import new_player_alignments
from ak_engine.webapp.moves_compose import kingdom_leaders_for_compose
from secret_spells import learn_secret_spells


def _client(tmp_path):
    app = create_app(games_root=tmp_path)
    app.testing = True
    return app.test_client()


def test_games_list_empty_state(tmp_path):
    client = _client(tmp_path)

    response = client.get("/")

    assert response.status_code == 200
    assert b"No games created yet" in response.data


def test_games_list_shows_created_games(tmp_path):
    create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get("/")

    assert b"Third Campaign" in response.data


def test_create_game_via_form_persists_it(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games", data={"name": "New Game"}, follow_redirects=True)

    assert response.status_code == 200
    assert [g.name for g in list_games(tmp_path)] == ["New Game"]
    assert b"New Game" in response.data


def test_super_ak_is_chosen_when_the_game_is_created_and_can_be_corrected_in_the_world_header(tmp_path):
    client = _client(tmp_path)
    client.post("/games", data={"name": "Big One", "super_ak": "on"})
    client.post("/games", data={"name": "Small One"})
    slugs = {game.name: game.slug for game in list_games(tmp_path)}

    assert open_game(tmp_path, slugs["Big One"])[1].super_ak is True
    assert open_game(tmp_path, slugs["Small One"])[1].super_ak is False
    assert b'name="super_ak"' in client.get("/").data

    client.post(f"/games/{slugs['Big One']}/world/header", data={"game_number": "1"})
    assert open_game(tmp_path, slugs["Big One"])[1].super_ak is False
    client.post(f"/games/{slugs['Big One']}/world/header", data={"game_number": "1", "super_ak": "on"})
    assert open_game(tmp_path, slugs["Big One"])[1].super_ak is True


def test_a_super_ak_game_takes_up_to_32_kings_on_the_30x15_map(tmp_path):
    from ak_engine.webapp.players import RosterFullError, add_player
    from ak_engine.webapp.world_creation import create_world

    client = _client(tmp_path)
    client.post("/games", data={"name": "Big One", "super_ak": "on"})
    slug = list_games(tmp_path)[0].slug
    directory = game_dir(tmp_path, slug)
    for number in range(1, 29):
        add_player(directory, f"King{number}", Race.HUMAN, Alignment.GOOD, limit=32)
    with pytest.raises(RosterFullError):
        add_player(directory, "Thirteenth", Race.HUMAN, Alignment.GOOD)  # the ordinary limit stays 12

    assert b"28 of 2-32 Kings added" in client.get(f"/games/{slug}/players").data
    assert client.post(f"/games/{slug}/world", data={"seed": "1"}).status_code == 302
    _, state = open_game(tmp_path, slug)
    assert len(state.kingdoms) == 28
    assert (state.board_width, state.board_height) == (30, 15)


def test_create_game_with_blank_name_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games", data={"name": "   "}, follow_redirects=True)

    assert response.status_code == 200
    assert list_games(tmp_path) == []
    assert b"Please enter a game name" in response.data


def test_create_game_duplicate_name_shows_an_error(tmp_path):
    create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post("/games", data={"name": "Third Campaign"}, follow_redirects=True)

    assert response.status_code == 200
    assert len(list_games(tmp_path)) == 1
    assert b"already exists" in response.data


def test_delete_game_via_form_removes_it(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post(f"/games/{meta.slug}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert list_games(tmp_path) == []


def test_delete_unknown_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_rename_game_via_form_persists_it(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post(
        f"/games/{meta.slug}/rename", data={"name": "The Four Kingdoms War"}, follow_redirects=True
    )

    assert response.status_code == 200
    (saved,) = list_games(tmp_path)
    assert saved.name == "The Four Kingdoms War"
    assert saved.slug == meta.slug  # the slug/directory stays fixed
    assert b"The Four Kingdoms War" in response.data


def test_rename_game_with_blank_name_shows_an_error_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post(f"/games/{meta.slug}/rename", data={"name": "   "}, follow_redirects=True)

    assert response.status_code == 200
    assert b"enter a game name" in response.data
    (saved,) = list_games(tmp_path)
    assert saved.name == "Third Campaign"


def test_rename_unknown_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/rename", data={"name": "New Name"}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_font_size_base_is_at_least_18px_in_the_stylesheet(tmp_path):
    # The interface's own stated requirement -- guard it with a real test
    # rather than trusting the CSS was never edited down.
    client = _client(tmp_path)

    response = client.get("/static/style.css")

    assert response.status_code == 200
    css = response.data.decode("utf-8")
    assert "--font-size-base: 18px" in css


def test_interface_is_declared_english(tmp_path):
    # The game and its reports are English throughout (SAY.PAS/.X2-sourced
    # prose) -- the GM interface must not be the one Italian screen in
    # front of it.
    client = _client(tmp_path)

    response = client.get("/")

    assert b'lang="en"' in response.data


def test_games_list_open_link_leads_to_player_setup(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get("/")

    assert f"/games/{meta.slug}/players".encode() in response.data


def test_player_setup_shows_below_minimum_warning_on_a_fresh_game(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/players")

    assert response.status_code == 200
    assert b"0 of 2-12 Kings added" in response.data


def test_player_setup_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/players", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def _king_form_data(name: str, race: str = "HUMAN", alignment: str = "GOOD", temper: str = "BRAVE") -> dict[str, str]:
    """A complete, valid "Add a King" POST payload -- rulebook [2.1]'s own
    exactly-4-points/max-2-per-Ability talent allocation, split across two
    Abilities here (MELEE, SAGE) so neither test fixture nor assertion
    needs to care which ones specifically."""

    return {
        "name": name,
        "race": race,
        "alignment": alignment,
        "temper": temper,
        "talent_MELEE": "2",
        "talent_SAGE": "2",
    }


def test_add_king_via_form_persists_it(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post(
        f"/games/{meta.slug}/players",
        data=_king_form_data("Bram Ironhand"),
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Bram Ironhand" in response.data
    assert b"1 of 2-12 Kings added" in response.data


def test_add_king_keeps_the_players_name_email_and_phone_through_world_creation(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)
    for king, player in (("Bram Ironhand", "Mario Rossi"), ("Aldric", "Luigi Verdi")):
        data = _king_form_data(king)
        data.update(
            {
                "player_name": f"  {player}  ",
                "player_email": f"{player.split()[0].lower()}@example.it",
                "player_phone": "333 1234567",
            }
        )
        assert client.post(f"/games/{meta.slug}/players", data=data).status_code == 302

    from ak_engine.webapp.world_creation import create_world

    _, state = create_world(tmp_path, meta.slug, seed=3)

    first = state.kingdoms[1]
    assert (first.player_name, first.player_email, first.player_phone) == ("Mario Rossi", "mario@example.it", "333 1234567")
    assert state.kingdoms[2].player_email == "luigi@example.it"


def test_add_king_with_an_invalid_player_email_shows_an_error(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)
    data = _king_form_data("Bram Ironhand")
    data["player_email"] = "not-an-email"

    response = client.post(f"/games/{meta.slug}/players", data=data, follow_redirects=True)

    assert b"e-mail address does not look valid" in response.data
    assert b"0 of 2-12 Kings added" in response.data


def test_add_king_with_blank_name_shows_an_error_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post(
        f"/games/{meta.slug}/players",
        data={"name": "   ", "race": "HUMAN", "alignment": "GOOD"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Please enter a King" in response.data


def test_add_king_with_a_non_playable_race_shows_an_error(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post(
        f"/games/{meta.slug}/players",
        data={"name": "Smaug", "race": "DRAGONS", "alignment": "EVIL"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Human, Elven, Dwarven, or Orcish" in response.data
    assert b"Smaug" not in response.data


def test_add_king_with_a_non_playable_alignment_shows_an_error(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post(
        f"/games/{meta.slug}/players",
        data={"name": "Smaug", "race": "HUMAN", "alignment": "ANTI_HOLY"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Divine, Good, Druidic, Neutral, Pagan, Evil, or Undead" in response.data
    assert b"Smaug" not in response.data


def test_player_setup_does_not_offer_monster_only_alignments(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/players")

    assert response.status_code == 200
    assert b'value="ANTI_HOLY"' not in response.data
    assert b'value="MECHANICAL"' not in response.data
    assert b'value="SPECIAL"' not in response.data
    assert b'value="UNDEAD"' in response.data


def test_add_king_with_wrong_total_talent_points_shows_an_error(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    data = _king_form_data("Smaug")
    data["talent_SAGE"] = "1"  # now totals 3, not the required 4

    response = client.post(f"/games/{meta.slug}/players", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"exactly 4 starting talent points" in response.data
    assert b"Smaug" not in response.data


def test_add_king_with_too_many_points_on_one_ability_shows_an_error(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    data = _king_form_data("Smaug")
    data["talent_MELEE"] = "3"
    data["talent_SAGE"] = "1"

    response = client.post(f"/games/{meta.slug}/players", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"at most 2 starting talent points" in response.data
    assert b"Smaug" not in response.data


def test_add_king_with_invalid_temper_shows_an_error(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    data = _king_form_data("Smaug")
    data["temper"] = "NOT_A_TEMPER"

    response = client.post(f"/games/{meta.slug}/players", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"valid Temper" in response.data
    assert b"Smaug" not in response.data


def test_player_setup_shows_the_talent_allocation_grid(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/players")

    assert response.status_code == 200
    assert b'name="talent_MELEE"' in response.data
    assert b'name="talent_SAGE"' in response.data
    assert b'name="temper"' in response.data


def test_remove_king_via_form_removes_it(tmp_path):
    # A name that doesn't overlap the Add-King form's own placeholder text
    # ("e.g. Aldric the Bold"), so this only matches the roster listing.
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)
    client.post(f"/games/{meta.slug}/players", data=_king_form_data("Bram Ironhand"))

    response = client.post(f"/games/{meta.slug}/players/0/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Bram Ironhand" not in response.data
    assert b"0 of 2-12 Kings added" in response.data


def test_remove_unknown_king_shows_an_error_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post(f"/games/{meta.slug}/players/99/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"King not found" in response.data


def test_player_setup_shows_ok_status_within_bounds(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)
    client.post(f"/games/{meta.slug}/players", data=_king_form_data("Aldric"))
    client.post(f"/games/{meta.slug}/players", data=_king_form_data("Elara", "ELVEN", "NEUTRAL"))

    response = client.get(f"/games/{meta.slug}/players")

    assert b"2 of 2-12 Kings added" in response.data
    assert f'/games/{meta.slug}/titles'.encode() in response.data


def test_titles_setup_shows_mandatory_offices_and_all_optional_checked_by_default(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/titles")

    assert response.status_code == 200
    assert b"World Emperor" in response.data
    assert b"Arch-Mage Palatine" in response.data
    assert b"King of Pain" in response.data
    # Nothing has been saved yet (enabled_optional_offices is still None),
    # so every optional title's checkbox starts checked.
    assert b'name="office" value="EVIL_KING" checked' in response.data


def test_titles_setup_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/titles", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_save_titles_persists_the_chosen_subset(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post(
        f"/games/{meta.slug}/titles",
        data={"office": ["EVIL_KING", "THIEF_PRINCE"]},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.enabled_optional_offices == {Office.EVIL_KING, Office.THIEF_PRINCE}


def test_save_titles_with_none_checked_disables_every_optional_title(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    client.post(f"/games/{meta.slug}/titles", data={})

    _, state = open_game(tmp_path, meta.slug)
    assert state.enabled_optional_offices == set()


def test_titles_setup_reflects_a_previously_saved_selection(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)
    client.post(f"/games/{meta.slug}/titles", data={"office": ["EVIL_KING"]})

    response = client.get(f"/games/{meta.slug}/titles")

    assert b'name="office" value="EVIL_KING" checked' in response.data
    assert b'name="office" value="THIEF_PRINCE" >' in response.data


def test_save_titles_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/titles", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def _add_king(client, slug, name, race="HUMAN", alignment="GOOD"):
    client.post(f"/games/{slug}/players", data=_king_form_data(name, race, alignment))


def test_world_setup_below_min_players_shows_a_warning_not_a_form(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)
    _add_king(client, meta.slug, "Aldric")

    response = client.get(f"/games/{meta.slug}/world")

    assert response.status_code == 200
    assert b"need 2-12" in response.data
    assert b'name="seed"' not in response.data


def test_world_setup_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/world", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_create_world_via_form_populates_and_shows_a_summary(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)
    _add_king(client, meta.slug, "Aldric", "HUMAN", "GOOD")
    _add_king(client, meta.slug, "Elara", "ELVEN", "NEUTRAL")

    response = client.post(f"/games/{meta.slug}/world", data={"seed": "1"}, follow_redirects=True)

    assert response.status_code == 200
    assert b"World Created" in response.data
    assert b"Aldric" in response.data
    assert b"Elara" in response.data
    assert b"2 Kingdoms" in response.data


def test_create_world_twice_shows_an_error_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)
    _add_king(client, meta.slug, "Aldric", "HUMAN", "GOOD")
    _add_king(client, meta.slug, "Elara", "ELVEN", "NEUTRAL")
    client.post(f"/games/{meta.slug}/world", data={"seed": "1"})

    response = client.post(f"/games/{meta.slug}/world", data={"seed": "2"}, follow_redirects=True)

    assert response.status_code == 200
    assert b"already been created" in response.data
    # Still shows the original (seed=1) world, not a fresh regeneration.
    assert b"World Created" in response.data


def test_create_world_rejects_a_width_or_height_above_the_real_maximum(tmp_path):
    # Bug fix (security: unbounded resource-exhaustion DoS): width/
    # height used to have no upper bound at all here -- a crafted,
    # huge value reached generate_new_game() directly, which allocates
    # and iterates a province/feature/army grid sized off them. Capped
    # at the real game's own documented maximum (NORMAL_MAP_BOUNDS,
    # 30x15, Regolamento AK.txt [12.1]'s "Super-AK" variant).
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)
    _add_king(client, meta.slug, "Aldric", "HUMAN", "GOOD")
    _add_king(client, meta.slug, "Elara", "ELVEN", "NEUTRAL")

    response = client.post(
        f"/games/{meta.slug}/world", data={"width": "1000000000", "height": "9", "seed": "1"}, follow_redirects=True
    )

    assert response.status_code == 200
    assert b"maximum map size" in response.data
    # The world was never actually created -- still on the setup screen.
    assert b"World Created" not in response.data


def test_create_world_with_non_numeric_seed_shows_an_error_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)
    _add_king(client, meta.slug, "Aldric", "HUMAN", "GOOD")
    _add_king(client, meta.slug, "Elara", "ELVEN", "NEUTRAL")

    response = client.post(f"/games/{meta.slug}/world", data={"seed": "not-a-number"}, follow_redirects=True)

    assert response.status_code == 200
    assert b"whole numbers" in response.data


def _game_with_world(tmp_path, client):
    meta = create_game(tmp_path, "Third Campaign")
    _add_king(client, meta.slug, "Aldric", "HUMAN", "GOOD")
    _add_king(client, meta.slug, "Elara", "ELVEN", "NEUTRAL")
    client.post(f"/games/{meta.slug}/world", data={"seed": "1"})
    return meta


def test_kingdom_create_adds_a_new_kingdom_and_king(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)
    before_kingdom_ids = set(state.kingdoms)

    data = _king_form_data("Sir Newling", race="DWARVEN", alignment="EVIL", temper="CAUTIOUS")
    data["home_x"] = str(coord.x)
    data["home_y"] = str(coord.y)
    response = client.post(f"/games/{meta.slug}/kingdoms/new", data=data, follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    new_ids = set(state.kingdoms) - before_kingdom_ids
    assert len(new_ids) == 1
    kingdom_id = next(iter(new_ids))
    kingdom = state.kingdoms[kingdom_id]
    assert kingdom.name == "Sir Newling"
    assert kingdom.race == Race.DWARVEN
    assert kingdom.alignment == Alignment.EVIL
    assert kingdom.home_province == coord
    assert kingdom.treasury == 10

    # A King's own leader_id always equals his kingdom_id.
    king = state.leaders[kingdom_id]
    assert king.is_king is True
    assert king.kingdom_id == kingdom_id
    assert king.name == "Sir Newling"
    assert king.temper == Temper.CAUTIOUS
    assert king.location == coord
    # Automatic +1 Melee/Archery/Sage on top of the 4 distributed points.
    assert king.skills.pair_for_ability(Ability.MELEE)[0] == 3

    # Home-seating effects, matching worldgen's own King Home convention.
    province = state.provinces[coord]
    assert province.owner_kingdom_id == kingdom_id
    assert province.tax == 10
    assert province.race == Race.DWARVEN
    assert province.explored_percent == 100
    assert province.explored_percent_by_kingdom[kingdom_id] == 100


def test_kingdom_create_rejects_a_coordinate_with_no_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.kingdoms)

    data = _king_form_data("Nobody")
    data["home_x"] = "999"
    data["home_y"] = "999"
    response = client.post(f"/games/{meta.slug}/kingdoms/new", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"has no province" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.kingdoms) == before_ids


def test_kingdom_create_rejects_an_already_owned_home(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    taken = state.kingdoms[1].home_province
    before_ids = set(state.kingdoms)

    data = _king_form_data("Usurper")
    data["home_x"] = str(taken.x)
    data["home_y"] = str(taken.y)
    response = client.post(f"/games/{meta.slug}/kingdoms/new", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"already" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.kingdoms) == before_ids


def test_kingdom_create_with_invalid_race_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)

    data = _king_form_data("Someone", race="NOT_A_RACE")
    data["home_x"] = str(coord.x)
    data["home_y"] = str(coord.y)
    response = client.post(f"/games/{meta.slug}/kingdoms/new", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"valid race" in response.data


def test_kingdom_create_with_a_monster_only_alignment_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)

    data = _king_form_data("Someone", alignment="MECHANICAL")
    data["home_x"] = str(coord.x)
    data["home_y"] = str(coord.y)
    response = client.post(f"/games/{meta.slug}/kingdoms/new", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"Divine, Good, Druidic" in response.data


def test_kingdom_create_with_wrong_talent_total_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)

    data = _king_form_data("Someone")
    data["talent_MELEE"] = "1"
    data["talent_SAGE"] = "1"
    data["home_x"] = str(coord.x)
    data["home_y"] = str(coord.y)
    response = client.post(f"/games/{meta.slug}/kingdoms/new", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"distribute exactly" in response.data


def test_kingdom_create_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    data = _king_form_data("Someone")
    data["home_x"] = "0"
    data["home_y"] = "0"
    response = client.post("/games/does-not-exist/kingdoms/new", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_kingdom_delete_removes_it_and_everything_in_its_service(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[2].home_province

    response = client.post(f"/games/{meta.slug}/kingdoms/2/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert 2 not in state.kingdoms
    assert 2 not in state.leaders  # its King
    assert all(leader.kingdom_id != 2 for leader in state.leaders.values())
    assert all(army.kingdom_id != 2 for army in state.armies.values())
    assert state.provinces[home].owner_kingdom_id is None
    # The other Kingdom is completely untouched.
    assert 1 in state.kingdoms
    assert 1 in state.leaders


def test_kingdom_delete_refuses_the_crowned_emperor(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    state.emperor_kingdom_id = 1
    save_game(tmp_path, meta.slug, state)

    response = client.post(f"/games/{meta.slug}/kingdoms/1/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"crowned Emperor" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert 1 in state.kingdoms


def test_kingdom_delete_missing_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/kingdoms/999/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Kingdom not found" in response.data


def test_kingdom_delete_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/kingdoms/1/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_kingdom_edit_shows_the_current_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/kingdoms/1")

    assert response.status_code == 200
    assert b'<select id="race" name="race">' in response.data
    assert b"Aldric" in response.data


def test_kingdom_edit_delete_confirm_escapes_a_malicious_kingdom_name(tmp_path):
    # Bug fix (security, XSS): the "Delete Kingdom" confirmation used to
    # interpolate kingdom.name straight into an inline onsubmit="return
    # confirm('...')" JS string literal. Jinja2's default autoescaping
    # HTML-encodes a literal "'" as "&#39;", but a browser HTML-entity-
    # decodes an attribute's value *before* using it as the JS source
    # for an inline event handler -- so an attacker-controlled "'"
    # survived as a real string-literal terminator once the JS engine
    # parsed it, letting a crafted name run arbitrary JS via the comma
    # operator (e.g. "x'),(window.x=1),('y"). Fixed by moving the
    # confirmation text to a plain data-confirm attribute, read via
    # getAttribute() and never parsed as JS -- ordinary HTML-escaping
    # is the right (and now sufficient) protection for that context.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    payload = "x'),(window.__XSS_FIRED=true),('y"

    client.post(
        f"/games/{meta.slug}/kingdoms/1",
        data={
            "name": payload,
            "race": "HUMAN",
            "alignment": "GOOD",
            "treasury": "0",
            "account_number": "0",
        },
    )
    response = client.get(f"/games/{meta.slug}/kingdoms/1")

    assert response.status_code == 200
    # No inline onsubmit="return confirm(...)" survives anywhere on the
    # page -- the whole class of JS-string-breakout is gone, not just
    # this one occurrence.
    assert b"onsubmit=" not in response.data
    # The name is now inside a plain, HTML-escaped data-confirm
    # attribute -- never parsed as JS, so the raw "'" from the payload
    # must NOT appear unescaped in the rendered page.
    assert b"data-confirm=\"Permanently delete the Kingdom of x&#39;),(window.__XSS_FIRED=true),(&#39;y?" in response.data
    assert b"x'),(window.__XSS_FIRED=true),('y" not in response.data


def test_kingdom_edit_missing_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/kingdoms/999", follow_redirects=True)

    assert response.status_code == 200
    assert b"Kingdom not found" in response.data


def test_kingdom_edit_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/kingdoms/1", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_kingdom_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1",
        data={
            "name": "New Aldria",
            "race": "DWARVEN",
            "alignment": "EVIL",
            "treasury": "42",
            "account_number": "7",
            "king_title_prefix": "Lord",
            "king_title_suffix": "of the Eastern Reach",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    kingdom = state.kingdoms[1]
    assert kingdom.name == "New Aldria"
    assert kingdom.race.name == "DWARVEN"
    assert kingdom.alignment.name == "EVIL"
    assert kingdom.treasury == 42
    assert kingdom.account_number == 7
    assert kingdom.king_title_prefix == "Lord"
    assert kingdom.king_title_suffix == "of the Eastern Reach"


def test_kingdom_save_with_empty_name_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1",
        data={"name": "", "race": "HUMAN", "alignment": "GOOD", "treasury": "0", "account_number": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"enter a Kingdom name" in response.data


def test_kingdom_save_with_invalid_race_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1",
        data={"name": "Aldric", "race": "NOT_A_RACE", "alignment": "GOOD", "treasury": "0", "account_number": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid race" in response.data


def test_kingdom_save_with_a_monster_only_race_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1",
        data={"name": "Aldric", "race": "TROLLISH", "alignment": "GOOD", "treasury": "0", "account_number": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Human, Elven, Dwarven, or Orcish" in response.data


def test_kingdom_save_with_invalid_alignment_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1",
        data={"name": "Aldric", "race": "HUMAN", "alignment": "NOT_AN_ALIGNMENT", "treasury": "0", "account_number": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid alignment" in response.data


def test_kingdom_save_with_non_numeric_treasury_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1",
        data={"name": "Aldric", "race": "HUMAN", "alignment": "GOOD", "treasury": "lots", "account_number": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Treasury must be a whole number" in response.data


def test_kingdom_save_with_non_numeric_account_number_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1",
        data={"name": "Aldric", "race": "HUMAN", "alignment": "GOOD", "treasury": "0", "account_number": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Account number must be a whole number" in response.data


def test_kingdom_save_missing_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/999",
        data={"name": "Aldric", "race": "HUMAN", "alignment": "GOOD", "treasury": "0", "account_number": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Kingdom not found" in response.data


def test_kingdom_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/kingdoms/1",
        data={"name": "Aldric", "race": "HUMAN", "alignment": "GOOD", "treasury": "0", "account_number": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_kingdom_status_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    other_kingdom_id = next(kid for kid in state.kingdoms if kid != 1)
    spy_leader_id = next(iter(state.leaders))

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/status",
        data={
            "treasury_raid_attempts_this_turn": "2",
            "valhalla_visit_count": "5",
            "pending_spy_leader_id": str(spy_leader_id),
            "pending_spy_kingdom_id": str(other_kingdom_id),
            "pending_amount": "15",
            "active_spy_leader_id": str(spy_leader_id),
            "active_spy_kingdom_id": str(other_kingdom_id),
            "active_amount": "30",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    kingdom = state.kingdoms[1]
    assert kingdom.treasury_raid_attempts_this_turn == 2
    assert kingdom.valhalla_visit_count == 5
    assert kingdom.pending_blackmail == BlackmailClaim(
        spy_leader_id=spy_leader_id, spy_kingdom_id=other_kingdom_id, amount=15
    )
    assert kingdom.active_blackmail == BlackmailClaim(
        spy_leader_id=spy_leader_id, spy_kingdom_id=other_kingdom_id, amount=30
    )


def test_kingdom_status_save_can_clear_back_to_defaults(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    other_kingdom_id = next(kid for kid in state.kingdoms if kid != 1)
    spy_leader_id = next(iter(state.leaders))
    client.post(
        f"/games/{meta.slug}/kingdoms/1/status",
        data={
            "treasury_raid_attempts_this_turn": "2",
            "valhalla_visit_count": "5",
            "pending_spy_leader_id": str(spy_leader_id),
            "pending_spy_kingdom_id": str(other_kingdom_id),
            "pending_amount": "15",
        },
    )

    client.post(f"/games/{meta.slug}/kingdoms/1/status", data={})

    _, state = open_game(tmp_path, meta.slug)
    kingdom = state.kingdoms[1]
    assert kingdom.treasury_raid_attempts_this_turn == 0
    assert kingdom.valhalla_visit_count == 0
    assert kingdom.pending_blackmail is None
    assert kingdom.active_blackmail is None


def test_kingdom_status_save_rejects_a_partially_filled_blackmail_claim(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/status",
        data={"pending_amount": "15"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"all set" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.kingdoms[1].pending_blackmail is None


def test_kingdom_status_save_rejects_a_negative_blackmail_amount(tmp_path):
    # Bug fix: amount was parsed with no sign check at all, unlike the
    # already-invalid-spy/incomplete-claim cases this same form already
    # rejects.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    other_kingdom_id = next(kid for kid in state.kingdoms if kid != 1)
    spy_leader_id = next(iter(state.leaders))

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/status",
        data={
            "pending_spy_leader_id": str(spy_leader_id),
            "pending_spy_kingdom_id": str(other_kingdom_id),
            "pending_amount": "-500",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"non-negative" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.kingdoms[1].pending_blackmail is None


def test_kingdom_status_save_rejects_an_invalid_blackmail_spy(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    other_kingdom_id = next(kid for kid in state.kingdoms if kid != 1)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/status",
        data={
            "pending_spy_leader_id": "999999",
            "pending_spy_kingdom_id": str(other_kingdom_id),
            "pending_amount": "15",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Spy" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.kingdoms[1].pending_blackmail is None


def test_kingdom_status_save_rejects_a_non_numeric_value(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/status",
        data={"treasury_raid_attempts_this_turn": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be whole numbers" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.kingdoms[1].treasury_raid_attempts_this_turn == 0


def test_kingdom_status_save_rejects_a_negative_treasury_raid_attempts(tmp_path):
    # Bug fix: a negative count here used to save fine and only surface
    # later as a ZeroDivisionError the first time a Thief attempted a
    # Treasury Raid against this Kingdom's own King (turn/encounter.py
    # steal_success_chance()'s own divisor can hit exactly 0).
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/status",
        data={"treasury_raid_attempts_this_turn": "-2"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must not be negative" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.kingdoms[1].treasury_raid_attempts_this_turn == 0


def test_kingdom_status_save_rejects_a_negative_valhalla_visit_count(tmp_path):
    # Bug fix: a negative count breaks turn/valhalla_execution.py select_
    # ordinary_valhalla_recipient()'s own documented "fewer visits always
    # outscores more" invariant (score = roll - 1024*count inflates
    # instead of penalizing).
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/status",
        data={"valhalla_visit_count": "-1"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must not be negative" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.kingdoms[1].valhalla_visit_count == 0


def test_kingdom_status_save_missing_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/kingdoms/999/status", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Kingdom not found" in response.data


def test_kingdom_status_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/kingdoms/1/status", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_kingdom_edit_shows_the_status_effects_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/kingdoms/1")

    assert response.status_code == 200
    assert b"Status Effects" in response.data


def test_world_setup_shows_an_edit_link_for_each_kingdom(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/world")

    assert response.status_code == 200
    assert f'/kingdoms/1"'.encode() in response.data


def test_world_emperor_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/emperor",
        data={"emperor_kingdom_id": "1", "last_emperor_vote_turn": "3"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.emperor_kingdom_id == 1
    assert state.last_emperor_vote_turn == 3


def test_world_emperor_save_can_clear_back_to_no_emperor(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/world/emperor",
        data={"emperor_kingdom_id": "1", "last_emperor_vote_turn": "3"},
    )

    client.post(f"/games/{meta.slug}/world/emperor", data={})

    _, state = open_game(tmp_path, meta.slug)
    assert state.emperor_kingdom_id is None
    assert state.last_emperor_vote_turn is None


def test_world_emperor_save_rejects_an_invalid_emperor(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/emperor",
        data={"emperor_kingdom_id": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid World Emperor" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.emperor_kingdom_id is None


def test_world_emperor_save_rejects_a_non_numeric_vote_turn(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/emperor",
        data={"last_emperor_vote_turn": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Last Emperor Vote Turn must be a whole number" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.last_emperor_vote_turn is None


def test_world_emperor_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/world/emperor", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_world_setup_shows_the_world_emperor_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/world")

    assert response.status_code == 200
    assert b"World Emperor" in response.data


def test_world_header_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/header",
        data={"game_number": "7", "game_type": "ARCANES", "miscwrit": "6", "gdday": "15"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.game_number == 7
    assert state.game_type == GameType.ARCANES
    assert state.miscwrit == 6
    assert state.gdday == 15


def test_world_header_save_can_clear_back_to_defaults(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/world/header",
        data={"game_number": "7", "game_type": "ARCANES", "miscwrit": "6", "gdday": "15"},
    )

    client.post(f"/games/{meta.slug}/world/header", data={})

    _, state = open_game(tmp_path, meta.slug)
    assert state.game_number == 1
    assert state.game_type is None
    assert state.miscwrit == 2
    assert state.gdday == 1


def test_world_header_save_rejects_an_invalid_game_type(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/header",
        data={"game_type": "NOT_A_TYPE"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Game Type" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.game_type is None


def test_world_header_save_rejects_a_non_numeric_value(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/header",
        data={"game_number": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Game Number must be a whole number" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.game_number == 1


def test_world_header_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/world/header", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_world_setup_shows_the_world_header_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/world")

    assert response.status_code == 200
    assert b"World Header" in response.data


def test_world_events_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    kingdom_id = next(iter(state.kingdoms))
    leader_id = next(iter(state.leaders))

    response = client.post(
        f"/games/{meta.slug}/world/events",
        data={
            "last_gate_angel_turn": "3",
            "last_gate_angel_kingdom": str(kingdom_id),
            "last_valhalla_visited_kingdom_id": str(kingdom_id),
            "gate_angel_due_alignment": "EVIL",
            "gate_angel_due_alignment_turn": "3",
            "gate_angel_candidates_this_turn": "2",
            "gate_angel_cycle_visited": ["GOOD", "DRUID"],
            "election_pending_turn": "5",
            "election_pending_alignment_trigger": "NEUTRAL",
            "pending_guild_target": str(leader_id),
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.last_gate_angel_turn == 3
    assert state.last_gate_angel_kingdom == kingdom_id
    assert state.last_valhalla_visited_kingdom_id == kingdom_id
    assert state.gate_angel_due_alignment == Alignment.EVIL
    assert state.gate_angel_due_alignment_turn == 3
    assert state.gate_angel_candidates_this_turn == 2
    assert state.gate_angel_cycle_visited == {Alignment.GOOD, Alignment.DRUID}
    assert state.election_pending_turn == 5
    assert state.election_pending_alignment_trigger == Alignment.NEUTRAL
    assert state.pending_guild_target == leader_id


def test_world_events_save_can_clear_back_to_defaults(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    kingdom_id = next(iter(state.kingdoms))
    leader_id = next(iter(state.leaders))
    client.post(
        f"/games/{meta.slug}/world/events",
        data={
            "last_gate_angel_turn": "3",
            "last_gate_angel_kingdom": str(kingdom_id),
            "last_valhalla_visited_kingdom_id": str(kingdom_id),
            "gate_angel_due_alignment": "EVIL",
            "gate_angel_due_alignment_turn": "3",
            "gate_angel_candidates_this_turn": "2",
            "gate_angel_cycle_visited": ["GOOD", "DRUID"],
            "election_pending_turn": "5",
            "election_pending_alignment_trigger": "NEUTRAL",
            "pending_guild_target": str(leader_id),
        },
    )

    client.post(f"/games/{meta.slug}/world/events", data={})

    _, state = open_game(tmp_path, meta.slug)
    assert state.last_gate_angel_turn is None
    assert state.last_gate_angel_kingdom is None
    assert state.last_valhalla_visited_kingdom_id is None
    assert state.gate_angel_due_alignment is None
    assert state.gate_angel_due_alignment_turn is None
    assert state.gate_angel_candidates_this_turn == 0
    assert state.gate_angel_cycle_visited == set()
    assert state.election_pending_turn is None
    assert state.election_pending_alignment_trigger is None
    assert state.pending_guild_target is None


def test_world_events_save_rejects_an_invalid_kingdom(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/events",
        data={"last_gate_angel_kingdom": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Last Gate Angel Kingdom" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.last_gate_angel_kingdom is None


def test_world_events_save_rejects_an_invalid_guild_target(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/events",
        data={"pending_guild_target": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Pending Guild Target" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.pending_guild_target is None


def test_world_events_save_rejects_a_non_numeric_turn(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/events",
        data={"last_gate_angel_turn": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Turn numbers must be whole numbers" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.last_gate_angel_turn is None


def test_world_events_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/world/events", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_world_discoveries_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    kingdom_ids = list(state.kingdoms)

    response = client.post(
        f"/games/{meta.slug}/world/discoveries",
        data={
            "first_found_by_LAND_SHIP": str(kingdom_ids[0]),
            "first_found_by_SCYTHED_CHARIOTS": str(kingdom_ids[1]),
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.discoveries_first_found_by[Discovery.LAND_SHIP] == kingdom_ids[0]
    assert state.discoveries_first_found_by[Discovery.SCYTHED_CHARIOTS] == kingdom_ids[1]
    assert Discovery.PONY_EXPRESS not in state.discoveries_first_found_by


def test_world_discoveries_save_can_clear_back_to_unset(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    kingdom_id = next(iter(state.kingdoms))
    client.post(
        f"/games/{meta.slug}/world/discoveries",
        data={"first_found_by_LAND_SHIP": str(kingdom_id)},
    )

    client.post(f"/games/{meta.slug}/world/discoveries", data={})

    _, state = open_game(tmp_path, meta.slug)
    assert state.discoveries_first_found_by == {}


def test_world_discoveries_save_rejects_an_invalid_kingdom(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/discoveries",
        data={"first_found_by_LAND_SHIP": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"please choose a valid Kingdom" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert Discovery.LAND_SHIP not in state.discoveries_first_found_by


def test_world_discoveries_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/world/discoveries", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_world_setup_shows_the_discoveries_first_found_by_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/world")

    assert response.status_code == 200
    assert b"First Found By" in response.data
    assert b"Not found yet" in response.data


def test_world_setup_shows_the_office_holders_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/world")

    assert response.status_code == 200
    assert b"Office Holders" in response.data
    assert b"Royal Treasurer" in response.data or b"Imperial Treasurer" in response.data
    assert b"No qualifying Hero/King" in response.data


def test_world_office_holders_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    leader_ids = list(state.leaders)

    response = client.post(
        f"/games/{meta.slug}/world/office-holders",
        data={
            "office_holder_MARSHAL": str(leader_ids[0]),
            "office_holder_ADMIRAL": str(leader_ids[1]),
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.office_holders[Office.MARSHAL] == leader_ids[0]
    assert state.office_holders[Office.ADMIRAL] == leader_ids[1]
    assert Office.DEFENDER not in state.office_holders


def test_world_office_holders_save_can_clear_back_to_unset(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    leader_id = next(iter(state.leaders))
    client.post(
        f"/games/{meta.slug}/world/office-holders",
        data={"office_holder_MARSHAL": str(leader_id)},
    )

    client.post(f"/games/{meta.slug}/world/office-holders", data={})

    _, state = open_game(tmp_path, meta.slug)
    assert state.office_holders == {}


def test_world_office_holders_save_rejects_an_invalid_leader(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/office-holders",
        data={"office_holder_MARSHAL": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"please choose a valid Hero/King" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert Office.MARSHAL not in state.office_holders


def test_world_office_holders_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/world/office-holders", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_world_setup_shows_the_world_events_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/world")

    assert response.status_code == 200
    assert b"World Events" in response.data


def test_kingdom_edit_shows_no_discoveries_for_a_new_kingdom(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/kingdoms/1")

    assert response.status_code == 200
    assert b"No Discoveries known yet" in response.data


def test_kingdom_discovery_create_adds_it(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/discoveries/new",
        data={"discovery": "GREEK_FIRE"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert Discovery.GREEK_FIRE in state.kingdoms[1].discoveries
    assert b"Greek Fire" in response.data


def test_kingdom_discovery_create_with_invalid_discovery_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/discoveries/new",
        data={"discovery": "NOT_A_DISCOVERY"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Discovery" in response.data


def test_kingdom_discovery_create_missing_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/999999/discoveries/new",
        data={"discovery": "GREEK_FIRE"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Kingdom not found" in response.data


def test_kingdom_discovery_delete_removes_it(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(f"/games/{meta.slug}/kingdoms/1/discoveries/new", data={"discovery": "GREEK_FIRE"})

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/discoveries/GREEK_FIRE/delete", follow_redirects=True
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert Discovery.GREEK_FIRE not in state.kingdoms[1].discoveries


def test_kingdom_discovery_delete_missing_discovery_is_a_no_op(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/1/discoveries/NOT_A_DISCOVERY/delete", follow_redirects=True
    )

    assert response.status_code == 200


def test_kingdom_discovery_delete_missing_kingdom_is_a_no_op(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/kingdoms/999999/discoveries/GREEK_FIRE/delete", follow_redirects=True
    )

    assert response.status_code == 200


def test_kingdom_edit_does_not_offer_an_already_known_discovery_again(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(f"/games/{meta.slug}/kingdoms/1/discoveries/new", data={"discovery": "GREEK_FIRE"})

    response = client.get(f"/games/{meta.slug}/kingdoms/1")

    assert response.status_code == 200
    assert b'value="GREEK_FIRE"' not in response.data


def test_province_kingdom_new_shows_the_form_for_an_eligible_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)

    response = client.get(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/kingdoms/new")

    assert response.status_code == 200
    assert b"New Kingdom at" in response.data


def test_province_kingdom_new_redirects_when_already_owned(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province

    response = client.get(f"/games/{meta.slug}/provinces/{home.x}/{home.y}/kingdoms/new", follow_redirects=True)

    assert response.status_code == 200
    assert b"already owned by" in response.data


def test_province_kingdom_new_missing_province_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces/999/999/kingdoms/new", follow_redirects=True)

    assert response.status_code == 200
    assert b"Province not found" in response.data


def test_province_kingdom_create_adds_a_kingdom_at_that_coordinate(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)
    before_ids = set(state.kingdoms)

    data = _king_form_data("Sir Newling", race="DWARVEN", alignment="EVIL", temper="CAUTIOUS")
    response = client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/kingdoms/new", data=data, follow_redirects=True
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    new_ids = set(state.kingdoms) - before_ids
    assert len(new_ids) == 1
    kingdom = state.kingdoms[next(iter(new_ids))]
    assert kingdom.name == "Sir Newling"
    assert kingdom.home_province == coord
    assert state.provinces[coord].owner_kingdom_id == kingdom.kingdom_id


def test_province_kingdom_create_rejects_an_already_owned_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    before_ids = set(state.kingdoms)

    data = _king_form_data("Usurper")
    response = client.post(
        f"/games/{meta.slug}/provinces/{home.x}/{home.y}/kingdoms/new", data=data, follow_redirects=True
    )

    assert response.status_code == 200
    assert b"already owned by" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.kingdoms) == before_ids


def test_province_kingdom_create_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    data = _king_form_data("Someone")
    response = client.post("/games/does-not-exist/provinces/0/0/kingdoms/new", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_provinces_list_shows_create_kingdom_link_only_for_eligible_provinces(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert f'/provinces/{coord.x}/{coord.y}/kingdoms/new'.encode() in response.data
    home = state.kingdoms[1].home_province
    assert f'/provinces/{home.x}/{home.y}/kingdoms/new'.encode() not in response.data


def test_provinces_list_before_world_creation_shows_a_message_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert b"no world yet" in response.data


def test_provinces_list_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/provinces", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_provinces_list_shows_every_generated_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert b"(0, 0)" in response.data


def test_provinces_list_shows_a_hex_map_svg(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert b"<svg" in response.data
    assert b"<polygon" in response.data
    assert b"Home of" in response.data  # tooltip text for at least one King's Home


def test_provinces_list_before_world_creation_has_no_hex_map(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert b"<svg" not in response.data


def test_province_edit_shows_the_current_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces/0/0")

    assert response.status_code == 200
    assert b'<select id="terrain" name="terrain">' in response.data


def test_province_edit_missing_province_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces/999/999", follow_redirects=True)

    assert response.status_code == 200
    assert b"Province not found" in response.data


def test_save_province_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0",
        data={
            "name": "Anglia",
            "terrain": "JUNGLE",
            "race": "TROLLISH",
            "owner_kingdom_id": "1",
            "tax": "7",
            "recruit_type_1": "PHALANX",
            "recruit_type_2": "",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    province = state.provinces[HexCoord(0, 0)]
    assert province.name == "Anglia"
    assert province.terrain.name == "JUNGLE"
    assert province.race.name == "TROLLISH"
    assert province.owner_kingdom_id == 1
    assert province.tax == 7
    assert province.recruit_type_1.name == "PHALANX"
    assert province.recruit_type_2 is None


def test_save_province_can_clear_the_name(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/provinces/0/0",
        data={"terrain": "PLAINS", "race": "HUMAN", "name": "Anglia"},
    )

    client.post(f"/games/{meta.slug}/provinces/0/0", data={"terrain": "PLAINS", "race": "HUMAN"})

    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[HexCoord(0, 0)].name is None


def test_province_edit_shows_the_current_name(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/provinces/0/0",
        data={"terrain": "PLAINS", "race": "HUMAN", "name": "Anglia"},
    )

    response = client.get(f"/games/{meta.slug}/provinces/0/0")

    assert response.status_code == 200
    assert b'value="Anglia"' in response.data


def test_save_province_can_clear_the_owner_back_to_unowned(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/provinces/0/0",
        data={"terrain": "PLAINS", "race": "HUMAN", "owner_kingdom_id": "1"},
    )

    client.post(f"/games/{meta.slug}/provinces/0/0", data={"terrain": "PLAINS", "race": "HUMAN"})

    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[HexCoord(0, 0)].owner_kingdom_id is None


def test_save_province_with_invalid_owner_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0",
        data={"terrain": "PLAINS", "race": "HUMAN", "owner_kingdom_id": "999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Owner" in response.data


def test_save_province_with_invalid_terrain_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0",
        data={"terrain": "NOT_A_TERRAIN", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid terrain" in response.data


def test_save_province_with_non_numeric_tax_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0",
        data={"terrain": "PLAINS", "race": "HUMAN", "tax": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"whole number" in response.data


def test_save_province_rejects_a_tax_outside_the_real_byte_range(tmp_path):
    # Bug fix: an owned province's tax is written as a single unsigned
    # byte (parser/xk_world_writer.py w.u8(province.tax)), valid only
    # 0-255 -- out of range used to save fine here and only fail later,
    # as an unhandled struct.error, when exporting/downloading this
    # Kingdom's own XK file.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state_before = open_game(tmp_path, meta.slug)
    tax_before = state_before.provinces[HexCoord(0, 0)].tax

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0",
        data={"terrain": "PLAINS", "race": "HUMAN", "tax": "-1"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"between 0 and 255" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[HexCoord(0, 0)].tax == tax_before


def test_save_province_missing_province_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/999/999",
        data={"terrain": "PLAINS", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Province not found" in response.data


def test_set_home_province_moves_a_kings_home(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    some_other_coord = next(coord for coord in state.provinces if coord != state.kingdoms[1].home_province)

    response = client.post(
        f"/games/{meta.slug}/provinces/{some_other_coord.x}/{some_other_coord.y}/set-home",
        data={"kingdom_id": "1"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, reloaded = open_game(tmp_path, meta.slug)
    assert reloaded.kingdoms[1].home_province == some_other_coord


def test_set_home_province_does_not_touch_the_provinces_own_owner_or_tax(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    some_other_coord = next(coord for coord in state.provinces if coord != state.kingdoms[1].home_province)
    original_owner = state.provinces[some_other_coord].owner_kingdom_id
    original_tax = state.provinces[some_other_coord].tax

    client.post(f"/games/{meta.slug}/provinces/{some_other_coord.x}/{some_other_coord.y}/set-home", data={"kingdom_id": "1"})

    _, reloaded = open_game(tmp_path, meta.slug)
    assert reloaded.provinces[some_other_coord].owner_kingdom_id == original_owner
    assert reloaded.provinces[some_other_coord].tax == original_tax


def test_set_home_province_with_invalid_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0/set-home",
        data={"kingdom_id": "999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Kingdom" in response.data


def test_set_home_province_missing_province_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/999/999/set-home",
        data={"kingdom_id": "1"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Province not found" in response.data


def test_province_edit_shows_which_kingdom_it_is_home_to(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province

    response = client.get(f"/games/{meta.slug}/provinces/{home.x}/{home.y}")

    assert response.status_code == 200
    assert b"Home of" in response.data
    assert state.kingdoms[1].name.encode() in response.data


def test_province_edit_shows_leaders_here_with_a_delete_button(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    king = state.leaders[1]

    response = client.get(f"/games/{meta.slug}/provinces/{home.x}/{home.y}")

    assert response.status_code == 200
    assert king.name.encode() in response.data
    assert b"Delete" in response.data
    assert b"No Leaders here" not in response.data


def test_province_edit_shows_no_leaders_here_for_an_empty_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    empty_coords = [c for c in state.provinces if not state.leaders_at(c)]
    coord = empty_coords[0]

    response = client.get(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}")

    assert response.status_code == 200
    assert b"No Leaders here" in response.data


def test_deleting_a_leader_from_a_province_returns_to_that_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province

    response = client.post(
        f"/games/{meta.slug}/leaders/1/delete?return_x={home.x}&return_y={home.y}", follow_redirects=True
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert 1 not in state.leaders
    # Back on the province page (Province's own heading), not the Kings &
    # Heroes list -- confirmed by the still-present "Leaders Here" panel
    # heading and the now-absent deleted King.
    assert b"Leaders Here" in response.data


def test_deleting_a_leader_without_return_params_still_goes_to_leaders_list(tmp_path):
    # Backward compatibility: leader_edit.html's own delete form (Phase
    # 1026) passes no return_x/return_y and must keep its own original
    # redirect target.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/leaders/1/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Kings &amp; Heroes" in response.data


def test_provinces_list_shows_leaders_here_and_links_to_the_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    king = state.leaders[1]

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert king.name.encode() in response.data
    assert f'/provinces/{home.x}/{home.y}'.encode() in response.data


def test_provinces_list_shows_a_delete_button_for_each_leader_here(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert b"/leaders/1/delete" in response.data


def test_deleting_a_leader_from_the_provinces_list_returns_to_the_provinces_list(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    hero = next(leader for leader in state.leaders.values() if not leader.is_king)

    response = client.post(
        f"/games/{meta.slug}/leaders/{hero.leader_id}/delete?return_to=provinces",
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert hero.leader_id not in state.leaders
    assert f"{meta.name} &mdash; Provinces".encode() in response.data


def test_province_edit_shows_armies_here_with_a_delete_button(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    armies_here = state.armies_at(home)
    assert armies_here, "expected worldgen to seed at least one Army at a King's own Home"

    response = client.get(f"/games/{meta.slug}/provinces/{home.x}/{home.y}")

    assert response.status_code == 200
    assert b"No Armies here" not in response.data
    assert b"Armies Here" in response.data


def test_province_edit_shows_no_armies_here_for_an_empty_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    empty_coords = [c for c in state.provinces if not state.armies_at(c)]
    coord = empty_coords[0]

    response = client.get(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}")

    assert response.status_code == 200
    assert b"No Armies here" in response.data


def test_deleting_an_army_from_a_province_returns_to_that_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}/delete?return_x={home.x}&return_y={home.y}", follow_redirects=True
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert army.army_id not in state.armies
    # Back on the province page, not the Armies list.
    assert b"Armies Here" in response.data


def test_deleting_an_army_without_return_params_still_goes_to_armies_list(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army_id = next(iter(state.armies))

    response = client.post(f"/games/{meta.slug}/armies/{army_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Add Army" in response.data  # only on world_armies.html, not province_edit.html


def test_provinces_list_shows_armies_here_and_links_to_the_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert ARMY_TYPE_NAME[army.army_type].encode() in response.data
    assert f'/provinces/{home.x}/{home.y}'.encode() in response.data


def test_provinces_list_shows_a_delete_button_for_each_army_here(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert f"/armies/{army.army_id}/delete".encode() in response.data


def test_deleting_an_army_from_the_provinces_list_returns_to_the_provinces_list(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}/delete?return_to=provinces",
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert army.army_id not in state.armies
    assert f"{meta.name} &mdash; Provinces".encode() in response.data


def test_province_edit_shows_features_here_with_a_delete_button(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    feature_id = next(iter(state.features))
    coord = state.features[feature_id].coord

    response = client.get(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}")

    assert response.status_code == 200
    assert b"No special features here yet" not in response.data
    assert b"Special Features" in response.data


def test_province_edit_shows_no_special_features_for_an_empty_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    empty_coords = [c for c in state.provinces if not state.features_at(c)]
    coord = empty_coords[0]

    response = client.get(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}")

    assert response.status_code == 200
    assert b"No special features here yet" in response.data


def test_deleting_a_feature_from_a_province_returns_to_that_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    feature_id = next(iter(state.features))
    coord = state.features[feature_id].coord

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}/delete?return_x={coord.x}&return_y={coord.y}",
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert feature_id not in state.features
    # Back on the province page, not the global Features list.
    assert b"Special Features" in response.data


def test_deleting_a_feature_without_return_params_still_goes_to_features_list(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    feature_id = next(iter(state.features))

    response = client.post(f"/games/{meta.slug}/features/{feature_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert f"{meta.name} &mdash; Special Features".encode() in response.data


def test_provinces_list_shows_features_here_and_links_to_the_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    feature_id = next(iter(state.features))
    feature = state.features[feature_id]

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert f'/provinces/{feature.coord.x}/{feature.coord.y}'.encode() in response.data


def test_provinces_list_shows_a_delete_button_for_each_feature_here(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    feature_id = next(iter(state.features))

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert f"/features/{feature_id}/delete".encode() in response.data


def test_deleting_a_feature_from_the_provinces_list_returns_to_the_provinces_list(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    feature_id = next(iter(state.features))

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}/delete?return_to=provinces",
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert feature_id not in state.features
    # Back on the Provinces list, not the global Features list.
    assert f"{meta.name} &mdash; Provinces".encode() in response.data


def _safe_province_coords(state, count):
    """``count`` distinct province coordinates with no Kingdom Home, no
    Army, no Leader, and no Feature on them -- safe to delete without
    tripping any of province_delete()'s own real preconditions."""

    homes = {kingdom.home_province for kingdom in state.kingdoms.values()}
    found = []
    for coord in state.provinces:
        if coord in homes:
            continue
        if state.armies_at(coord) or state.leaders_at(coord) or state.features_at(coord):
            continue
        found.append(coord)
        if len(found) == count:
            return found
    raise AssertionError(f"could not find {count} safe province coordinates to delete")


def test_province_delete_removes_it(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)

    response = client.post(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert coord not in state.provinces


def test_province_delete_also_removes_its_own_features(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)
    client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/features/new",
        data={"kind": "TEMPLE"},
    )
    _, state = open_game(tmp_path, meta.slug)
    assert state.features_at(coord)

    response = client.post(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert coord not in state.provinces
    assert state.features_at(coord) == []


def test_province_delete_blocked_for_a_kingdoms_home_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province

    response = client.post(f"/games/{meta.slug}/provinces/{home.x}/{home.y}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Home province" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert home in state.provinces


def test_province_delete_blocked_when_an_army_is_present(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)
    army = next(iter(state.armies.values()))
    army.location = coord
    save_game(tmp_path, meta.slug, state)

    response = client.post(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Armies present" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert coord in state.provinces


def test_province_delete_blocked_when_a_leader_is_present(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)
    leader = next(leader for leader in state.leaders.values() if not leader.is_king)
    leader.location = coord
    save_game(tmp_path, meta.slug, state)

    response = client.post(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Leaders present" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert coord in state.provinces


def test_province_delete_missing_province_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/provinces/999/999/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Province not found" in response.data


def test_province_delete_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/provinces/0/0/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_province_create_fills_a_deleted_coordinate(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)
    client.post(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/delete")
    _, state = open_game(tmp_path, meta.slug)
    assert coord not in state.provinces

    response = client.post(
        f"/games/{meta.slug}/provinces/new",
        data={"x": str(coord.x), "y": str(coord.y), "terrain": "MTNS", "race": "DWARVEN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    province = state.provinces[coord]
    assert province.terrain == Terrain.MTNS
    assert province.race == Race.DWARVEN
    assert province.owner_kingdom_id is None
    assert province.tax is None


def test_province_create_rejects_an_already_occupied_coordinate(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    existing = next(iter(state.provinces.values()))

    response = client.post(
        f"/games/{meta.slug}/provinces/new",
        data={"x": str(existing.coord.x), "y": str(existing.coord.y), "terrain": "PLAINS", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"already has a province" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[existing.coord].terrain == existing.terrain


def test_province_create_rejects_an_out_of_bounds_coordinate(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/new",
        data={"x": "99999", "y": "0", "terrain": "PLAINS", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"outside this map" in response.data


def test_province_create_with_invalid_terrain_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)
    client.post(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/delete")

    response = client.post(
        f"/games/{meta.slug}/provinces/new",
        data={"x": str(coord.x), "y": str(coord.y), "terrain": "NOT_A_TERRAIN", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid terrain" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert coord not in state.provinces


def test_province_create_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/provinces/new",
        data={"x": "0", "y": "0", "terrain": "PLAINS", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_world_resize_grows_the_board_and_fills_new_provinces(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    old_width, old_height = state.board_width, state.board_height
    old_coord = HexCoord(0, 0)
    before = state.provinces[old_coord]
    before_terrain, before_race = before.terrain, before.race

    response = client.post(
        f"/games/{meta.slug}/world/resize",
        data={
            "new_width": str(old_width + 2),
            "new_height": str(old_height + 3),
            "terrain": "MTNS",
            "race": "DWARVEN",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.board_width == old_width + 2
    assert state.board_height == old_height + 3
    # Every cell in the newly exposed strip is filled...
    new_coord = HexCoord(old_width, 0)
    assert state.provinces[new_coord].terrain == Terrain.MTNS
    assert state.provinces[new_coord].race == Race.DWARVEN
    new_corner = HexCoord(old_width + 1, old_height + 2)
    assert new_corner in state.provinces
    # ...but nothing within the old bounds was touched.
    assert state.provinces[old_coord].terrain == before_terrain
    assert state.provinces[old_coord].race == before_race


def test_world_resize_does_not_refill_a_hole_inside_the_old_bounds(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    old_width, old_height = state.board_width, state.board_height
    (coord,) = _safe_province_coords(state, 1)
    client.post(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/delete")
    _, state = open_game(tmp_path, meta.slug)
    assert coord not in state.provinces

    client.post(
        f"/games/{meta.slug}/world/resize",
        data={
            "new_width": str(old_width + 1),
            "new_height": str(old_height),
            "terrain": "MTNS",
            "race": "DWARVEN",
        },
    )

    _, state = open_game(tmp_path, meta.slug)
    assert coord not in state.provinces


def test_world_resize_rejects_shrinking(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    old_width, old_height = state.board_width, state.board_height

    response = client.post(
        f"/games/{meta.slug}/world/resize",
        data={
            "new_width": str(old_width - 1),
            "new_height": str(old_height),
            "terrain": "PLAINS",
            "race": "HUMAN",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Can&#39;t shrink the map" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.board_width == old_width
    assert state.board_height == old_height


def test_world_resize_rejects_growing_past_the_real_maximum(tmp_path):
    # Bug fix (security: unbounded resource-exhaustion DoS): new_width/
    # new_height used to have no upper bound at all here -- a crafted,
    # huge value reaches the real `for y in range(new_height): for x
    # in range(new_width):` double loop directly. Capped at the real
    # game's own documented maximum (NORMAL_MAP_BOUNDS, 30x15).
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    old_width, old_height = state.board_width, state.board_height

    response = client.post(
        f"/games/{meta.slug}/world/resize",
        data={"new_width": "1000000000", "new_height": str(old_height), "terrain": "PLAINS", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"maximum size" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.board_width == old_width
    assert state.board_height == old_height


def test_world_resize_with_non_numeric_dimensions_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/world/resize",
        data={"new_width": "lots", "new_height": "10", "terrain": "PLAINS", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be whole numbers" in response.data


def test_world_resize_with_invalid_terrain_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    old_width = state.board_width

    response = client.post(
        f"/games/{meta.slug}/world/resize",
        data={
            "new_width": str(old_width + 1),
            "new_height": str(state.board_height),
            "terrain": "NOT_A_TERRAIN",
            "race": "HUMAN",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid terrain" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.board_width == old_width


def test_world_resize_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/world/resize",
        data={"new_width": "10", "new_height": "10", "terrain": "PLAINS", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_provinces_list_shows_the_resize_form(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces")

    assert response.status_code == 200
    assert b"Resize Map" in response.data


def test_province_effects_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0/effects",
        data={
            "terrain_override": "SEA",
            "tax_modifier_percent": "-100",
            "illusory_terrain": "MTNS",
            "illusory_terrain_enhanced": "on",
            "scar_terrain_gold_reduction": "4",
            "earthquake_flat_reduction": "3",
            "illusory_fog_active": "on",
            "plague_active": "on",
            "is_island": "on",
            "mine_gold_bonus": "6",
            "mine_find_attempts": "2",
            "contested_by_kingdom_id": "2",
            "contested_from_x": "3",
            "contested_from_y": "4",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    province = state.provinces[HexCoord(0, 0)]
    assert province.terrain_override.name == "SEA"
    assert province.tax_modifier_percent == -100
    assert province.illusory_terrain.name == "MTNS"
    assert province.illusory_terrain_enhanced is True
    assert province.scar_terrain_gold_reduction == 4
    assert province.earthquake_flat_reduction == 3
    assert province.illusory_fog_active is True
    assert province.plague_active is True
    assert province.is_island is True
    assert province.mine_gold_bonus == 6
    assert province.mine_find_attempts == 2
    assert province.contested_by_kingdom_id == 2
    assert province.contested_from_coord == HexCoord(3, 4)


def test_province_effects_save_can_clear_optional_terrains_and_checkboxes(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/provinces/0/0/effects",
        data={
            "terrain_override": "SEA",
            "illusory_terrain": "MTNS",
            "illusory_terrain_enhanced": "on",
            "illusory_fog_active": "on",
            "plague_active": "on",
            "is_island": "on",
            "contested_by_kingdom_id": "2",
            "contested_from_x": "3",
            "contested_from_y": "4",
        },
    )

    client.post(f"/games/{meta.slug}/provinces/0/0/effects", data={})

    _, state = open_game(tmp_path, meta.slug)
    province = state.provinces[HexCoord(0, 0)]
    assert province.terrain_override is None
    assert province.illusory_terrain is None
    assert province.illusory_terrain_enhanced is False
    assert province.illusory_fog_active is False
    assert province.plague_active is False
    assert province.is_island is False
    assert province.tax_modifier_percent == 0
    assert province.scar_terrain_gold_reduction == 0
    assert province.earthquake_flat_reduction == 0
    assert province.mine_gold_bonus == 0
    assert province.mine_find_attempts == 0
    assert province.contested_by_kingdom_id is None
    assert province.contested_from_coord is None


def test_province_effects_save_rejects_a_mine_gold_bonus_past_the_real_cap(tmp_path):
    # Bug fix: models/game_state.py documents mine_gold_bonus as
    # "cumulative... capped at 10" (rulebook's own "maximum of 10
    # gold"), but nothing downstream (turn/tax_base.py) re-clamps it --
    # an uncapped value here used to permanently inflate this
    # province's own tax yield every turn with no way to recover.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0/effects",
        data={"mine_gold_bonus": "500"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"between 0 and 10" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[HexCoord(0, 0)].mine_gold_bonus == 0


def test_province_effects_save_rejects_a_negative_mine_find_attempts(tmp_path):
    # Bug fix: turn/exploration.py resolve_find_mines()'s own halving
    # formula (base_chance / 2**attempts_so_far) inflates past 100%
    # instead of halving when attempts_so_far is negative.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0/effects",
        data={"mine_find_attempts": "-1"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must not be negative" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[HexCoord(0, 0)].mine_find_attempts == 0


def test_province_effects_save_with_invalid_contested_by_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0/effects",
        data={"contested_by_kingdom_id": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Contested-By Kingdom" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[HexCoord(0, 0)].contested_by_kingdom_id is None


def test_province_effects_save_rejects_a_half_filled_contested_from_coordinate(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0/effects",
        data={"contested_from_x": "3"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"both x and y" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[HexCoord(0, 0)].contested_from_coord is None


def test_province_effects_save_with_invalid_terrain_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0/effects",
        data={"terrain_override": "NOT_A_TERRAIN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid terrain" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[HexCoord(0, 0)].terrain_override is None


def test_province_effects_save_with_non_numeric_value_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0/effects",
        data={"tax_modifier_percent": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be whole numbers" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[HexCoord(0, 0)].tax_modifier_percent == 0


def test_province_effects_save_missing_province_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/provinces/999/999/effects", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Province not found" in response.data


def test_province_effects_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/provinces/0/0/effects",
        data={},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_province_edit_shows_the_magic_and_terrain_effects_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces/0/0")

    assert response.status_code == 200
    assert b"Magic &amp; Terrain Effects" in response.data


def test_province_exploration_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    (coord,) = _safe_province_coords(open_game(tmp_path, meta.slug)[1], 1)

    response = client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/exploration",
        data={"explored_1": "40", "explored_2": "100"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    province = state.provinces[coord]
    assert province.explored_percent_by_kingdom.get(1) == 40
    assert province.explored_percent_by_kingdom.get(2) == 100


def test_province_exploration_save_can_clear_back_to_unexplored(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    (coord,) = _safe_province_coords(open_game(tmp_path, meta.slug)[1], 1)
    client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/exploration",
        data={"explored_1": "40"},
    )

    client.post(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/exploration", data={})

    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[coord].explored_percent_by_kingdom == {}


def test_province_exploration_save_rejects_an_out_of_range_percent(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    (coord,) = _safe_province_coords(open_game(tmp_path, meta.slug)[1], 1)
    _, state = open_game(tmp_path, meta.slug)
    before = dict(state.provinces[coord].explored_percent_by_kingdom)

    response = client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/exploration",
        data={"explored_1": "150"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be 0-100" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[coord].explored_percent_by_kingdom == before


def test_province_exploration_save_rejects_a_non_numeric_percent(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    (coord,) = _safe_province_coords(open_game(tmp_path, meta.slug)[1], 1)
    _, state = open_game(tmp_path, meta.slug)
    before = dict(state.provinces[coord].explored_percent_by_kingdom)

    response = client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/exploration",
        data={"explored_1": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be whole numbers" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[coord].explored_percent_by_kingdom == before


def test_province_exploration_save_missing_province_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/999/999/exploration", data={}, follow_redirects=True
    )

    assert response.status_code == 200
    assert b"Province not found" in response.data


def test_province_exploration_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/provinces/0/0/exploration", data={}, follow_redirects=True
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_province_edit_shows_the_exploration_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces/0/0")

    assert response.status_code == 200
    assert b"Exploration" in response.data


def test_province_recruitment_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    (coord,) = _safe_province_coords(open_game(tmp_path, meta.slug)[1], 1)

    response = client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/recruitment",
        data={"recruited_BOWMEN": "1", "recruited_LEGION": "2", "recruit_locked_this_turn": "on"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    province = state.provinces[coord]
    assert province.recruited_this_turn.get(ArmyType.BOWMEN) == 1
    assert province.recruited_this_turn.get(ArmyType.LEGION) == 2
    assert province.recruit_locked_this_turn is True


def test_province_recruitment_save_can_clear_back_to_defaults(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    (coord,) = _safe_province_coords(open_game(tmp_path, meta.slug)[1], 1)
    client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/recruitment",
        data={"recruited_BOWMEN": "1", "recruit_locked_this_turn": "on"},
    )

    client.post(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/recruitment", data={})

    _, state = open_game(tmp_path, meta.slug)
    province = state.provinces[coord]
    assert province.recruited_this_turn == {}
    assert province.recruit_locked_this_turn is False


def test_province_recruitment_save_rejects_a_negative_count(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    (coord,) = _safe_province_coords(open_game(tmp_path, meta.slug)[1], 1)

    response = client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/recruitment",
        data={"recruited_BOWMEN": "-1"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"can&#39;t be negative" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[coord].recruited_this_turn == {}


def test_province_recruitment_save_rejects_a_non_numeric_count(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    (coord,) = _safe_province_coords(open_game(tmp_path, meta.slug)[1], 1)

    response = client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/recruitment",
        data={"recruited_BOWMEN": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be whole numbers" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.provinces[coord].recruited_this_turn == {}


def test_province_recruitment_save_missing_province_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/999/999/recruitment", data={}, follow_redirects=True
    )

    assert response.status_code == 200
    assert b"Province not found" in response.data


def test_province_recruitment_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/provinces/0/0/recruitment", data={}, follow_redirects=True
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_province_edit_shows_the_recruitment_this_turn_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces/0/0")

    assert response.status_code == 200
    assert b"Recruitment This Turn" in response.data


def test_leaders_list_before_world_creation_shows_a_message_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/leaders")

    assert response.status_code == 200
    assert b"no world yet" in response.data


def test_leaders_list_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/leaders", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_leaders_list_shows_every_kings_own_name(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders")

    assert response.status_code == 200
    assert b"Aldric" in response.data
    assert b"Elara" in response.data
    assert b"(King)" in response.data


def test_leader_edit_shows_the_current_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b'value="Aldric"' in response.data


def test_leader_edit_missing_leader_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/999", follow_redirects=True)

    assert response.status_code == 200
    assert b"Hero not found" in response.data


def test_save_leader_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1",
        data={
            "name": "Aldric the Wise",
            "race": "HUMAN",
            "alignment": "EVIL",
            "temper": "BERSERK",
            "sex": "MALE",
            "location_x": "3",
            "location_y": "4",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    leader = state.leaders[1]
    assert leader.name == "Aldric the Wise"
    assert leader.alignment.name == "EVIL"
    assert leader.temper.name == "BERSERK"
    assert leader.sex.name == "MALE"
    assert leader.location == HexCoord(3, 4)


def test_save_leader_can_clear_optional_fields_back_to_unset(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/leaders/1",
        data={
            "name": "Aldric",
            "race": "HUMAN",
            "alignment": "EVIL",
            "temper": "BERSERK",
            "sex": "MALE",
            "location_x": "0",
            "location_y": "0",
        },
    )

    client.post(
        f"/games/{meta.slug}/leaders/1",
        data={"name": "Aldric", "race": "HUMAN", "location_x": "0", "location_y": "0"},
    )

    _, state = open_game(tmp_path, meta.slug)
    leader = state.leaders[1]
    assert leader.alignment is None
    assert leader.temper is None
    assert leader.sex is None


def test_save_leader_with_blank_name_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1",
        data={"name": "   ", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Please enter a name" in response.data


def test_save_leader_with_invalid_race_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1",
        data={"name": "Aldric", "race": "NOT_A_RACE"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid race" in response.data


def test_save_leader_with_a_monster_only_alignment_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1",
        data={"name": "Aldric", "race": "HUMAN", "alignment": "MECHANICAL"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Please choose valid values" in response.data


def test_leader_edit_does_not_offer_monster_only_alignments(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b'value="ANTI_HOLY"' not in response.data
    assert b'value="MECHANICAL"' not in response.data
    assert b'value="SPECIAL"' not in response.data
    assert b'value="UNDEAD"' in response.data


def test_save_leader_missing_leader_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/999",
        data={"name": "Nobody", "race": "HUMAN"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Hero not found" in response.data


def test_save_leader_can_relocate_and_reassign_a_hero_to_a_different_kingdom(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    hero = next(leader for leader in state.leaders.values() if not leader.is_king)

    response = client.post(
        f"/games/{meta.slug}/leaders/{hero.leader_id}",
        data={"name": hero.name, "race": hero.race.name, "kingdom_id": "2", "location_x": "5", "location_y": "3"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    saved = state.leaders[hero.leader_id]
    assert saved.kingdom_id == 2
    assert saved.location == HexCoord(5, 3)


def test_save_leader_can_make_a_hero_independent(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    hero = next(leader for leader in state.leaders.values() if not leader.is_king)

    response = client.post(
        f"/games/{meta.slug}/leaders/{hero.leader_id}",
        data={"name": hero.name, "race": hero.race.name, "kingdom_id": "", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[hero.leader_id].kingdom_id is None


def test_save_leader_with_invalid_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    hero = next(leader for leader in state.leaders.values() if not leader.is_king)

    response = client.post(
        f"/games/{meta.slug}/leaders/{hero.leader_id}",
        data={"name": hero.name, "race": hero.race.name, "kingdom_id": "999", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Kingdom" in response.data


def test_save_leader_with_non_numeric_location_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1",
        data={"name": "Aldric", "race": "HUMAN", "location_x": "nope", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Location must be whole numbers" in response.data


def test_save_leader_rejects_a_location_with_no_real_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state_before = open_game(tmp_path, meta.slug)
    location_before = state_before.leaders[1].location

    response = client.post(
        f"/games/{meta.slug}/leaders/1",
        data={"name": "Aldric", "race": "HUMAN", "location_x": "9999", "location_y": "9999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"real province" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].location == location_before


def test_save_leader_cannot_move_a_king_out_of_his_own_kingdoms_service(tmp_path):
    # A King's own kingdom_id is locked to his own leader_id project-wide
    # -- leader_edit.html never offers the Kingdom field for a King, but
    # a direct POST (bypassing the form) must still be guarded server-side.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1",
        data={"name": "Aldric", "race": "HUMAN", "kingdom_id": "2", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].kingdom_id == 1


def test_king_leader_edit_does_not_offer_a_kingdom_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b'name="kingdom_id"' not in response.data
    assert b"locked to his own Kingdom" in response.data


def test_non_king_leader_edit_offers_a_kingdom_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    hero = next(leader for leader in state.leaders.values() if not leader.is_king)

    response = client.get(f"/games/{meta.slug}/leaders/{hero.leader_id}")

    assert response.status_code == 200
    assert b'name="kingdom_id"' in response.data


def test_leader_edit_shows_no_items_for_a_hero_with_none(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b"No items held" in response.data


def test_leader_item_create_adds_a_new_item(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/items/new",
        data={"treasure": "GOLD_HOARD_HUGE", "charges": "3"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    items = state.items_held_by(1)
    assert len(items) == 1
    assert items[0].treasure.name == "GOLD_HOARD_HUGE"
    assert items[0].charges == 3
    assert b"Huge Hoard of Gold" in response.data


def test_leader_item_create_defaults_charges_to_zero(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    client.post(f"/games/{meta.slug}/leaders/1/items/new", data={"treasure": "GOLD_HOARD_HUGE"})

    _, state = open_game(tmp_path, meta.slug)
    assert state.items_held_by(1)[0].charges == 0


def test_leader_item_create_with_invalid_treasure_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/items/new",
        data={"treasure": "NOT_A_TREASURE"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Treasure" in response.data


def test_leader_item_create_with_non_numeric_charges_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/items/new",
        data={"treasure": "GOLD_HOARD_HUGE", "charges": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Charges must be a whole number" in response.data


def test_leader_item_create_missing_leader_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/999999/items/new",
        data={"treasure": "GOLD_HOARD_HUGE"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Hero not found" in response.data


def test_leader_item_delete_removes_it(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(f"/games/{meta.slug}/leaders/1/items/new", data={"treasure": "GOLD_HOARD_HUGE"})
    _, state = open_game(tmp_path, meta.slug)
    item_id = state.items_held_by(1)[0].item_id

    response = client.post(
        f"/games/{meta.slug}/leaders/1/items/{item_id}/delete", follow_redirects=True
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert item_id not in state.items


def test_leader_item_delete_missing_item_is_a_no_op(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/leaders/1/items/999999/delete", follow_redirects=True)

    assert response.status_code == 200


def test_leader_item_delete_refuses_an_item_owned_by_a_different_leader(tmp_path):
    # Bug fix: remove_item() had no ownership check of its own -- a
    # request naming a real item_id but the wrong leader_id in the URL
    # must not silently delete that other leader's own item.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(f"/games/{meta.slug}/leaders/1/items/new", data={"treasure": "GOLD_HOARD_HUGE"})
    _, state = open_game(tmp_path, meta.slug)
    item_id = state.items_held_by(1)[0].item_id

    response = client.post(f"/games/{meta.slug}/leaders/2/items/{item_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert item_id in state.items


def test_leader_edit_shows_no_advanced_abilities_for_a_new_hero(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b"No Advanced Abilities held" in response.data


def test_leader_advanced_ability_create_adds_it(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/advanced-abilities/new",
        data={"advanced_ability": "TACTICAL_WARGAMES_MASTERY"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert AdvancedAbility.TACTICAL_WARGAMES_MASTERY in state.leaders[1].advanced_abilities
    assert b"Tactical Wargames Mastery" in response.data


def test_leader_advanced_ability_create_with_invalid_ability_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/advanced-abilities/new",
        data={"advanced_ability": "NOT_AN_ABILITY"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Advanced Ability" in response.data


def test_leader_advanced_ability_create_missing_leader_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/999999/advanced-abilities/new",
        data={"advanced_ability": "TACTICAL_WARGAMES_MASTERY"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Hero not found" in response.data


def test_leader_advanced_ability_delete_removes_it(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/leaders/1/advanced-abilities/new",
        data={"advanced_ability": "TACTICAL_WARGAMES_MASTERY"},
    )

    response = client.post(
        f"/games/{meta.slug}/leaders/1/advanced-abilities/TACTICAL_WARGAMES_MASTERY/delete",
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert AdvancedAbility.TACTICAL_WARGAMES_MASTERY not in state.leaders[1].advanced_abilities


def test_leader_advanced_ability_delete_missing_ability_is_a_no_op(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/advanced-abilities/NOT_AN_ABILITY/delete", follow_redirects=True
    )

    assert response.status_code == 200


def test_leader_advanced_ability_delete_missing_leader_is_a_no_op(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/999999/advanced-abilities/TACTICAL_WARGAMES_MASTERY/delete",
        follow_redirects=True,
    )

    assert response.status_code == 200


def test_leader_edit_does_not_offer_an_already_held_advanced_ability_again(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/leaders/1/advanced-abilities/new",
        data={"advanced_ability": "TACTICAL_WARGAMES_MASTERY"},
    )

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b'value="TACTICAL_WARGAMES_MASTERY"' not in response.data


def _skills_form_data(overrides=None, trailing_value=0, experience_credit=0):
    from ak_engine.models.enums import Ability

    data = {"trailing_value": str(trailing_value), "experience_credit": str(experience_credit)}
    overrides = overrides or {}
    for ability in Ability:
        skill, aptitude = overrides.get(ability, (0, 0))
        data[f"skill_{ability.name}"] = str(skill)
        data[f"aptitude_{ability.name}"] = str(aptitude)
    return data


def test_leader_edit_shows_the_current_skill_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b"No skill data recorded" not in response.data
    assert b"Tactics" in response.data
    assert b"Experience Credit" in response.data


def test_leader_edit_shows_the_current_experience_credit_value(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    state.leaders[1].experience_credit = 73
    save_game(tmp_path, meta.slug, state)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b'value="73"' in response.data


def test_leader_edit_shows_no_skill_data_message_for_a_fresh_hero(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/leaders/new",
        data={"name": "New Hero", "race": "HUMAN", "location_x": "0", "location_y": "0"},
    )
    _, state = open_game(tmp_path, meta.slug)
    fresh = max(state.leaders)
    assert state.leaders[fresh].skills is None

    response = client.get(f"/games/{meta.slug}/leaders/{fresh}")

    assert response.status_code == 200
    assert b"No skill data recorded" in response.data


def test_leader_skills_save_persists_the_new_values(tmp_path):
    from ak_engine.models.enums import Ability

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/skills",
        data=_skills_form_data({Ability.TACTICAL: (5, 7)}, trailing_value=9, experience_credit=42),
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    skills = state.leaders[1].skills
    assert skills.pair_for_ability(Ability.TACTICAL) == (5, 7)
    assert skills.raw_values[30] == 9
    assert state.leaders[1].experience_credit == 42


def test_leader_skills_save_initializes_skills_when_none(tmp_path):
    from ak_engine.models.enums import Ability

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/leaders/new",
        data={"name": "New Hero", "race": "HUMAN", "location_x": "0", "location_y": "0"},
    )
    _, state = open_game(tmp_path, meta.slug)
    fresh = max(state.leaders)
    assert state.leaders[fresh].skills is None

    response = client.post(
        f"/games/{meta.slug}/leaders/{fresh}/skills",
        data=_skills_form_data({Ability.SAGE: (3, 4)}),
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[fresh].skills is not None
    assert state.leaders[fresh].skills.pair_for_ability(Ability.SAGE) == (3, 4)


def test_leader_skills_save_rejects_an_out_of_range_value(tmp_path):
    from ak_engine.models.enums import Ability

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/skills",
        data=_skills_form_data({Ability.TACTICAL: (10, 0)}),
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be 0-9" in response.data


def test_leader_skills_save_rejects_a_non_numeric_value(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    data = _skills_form_data()
    data["skill_TACTICAL"] = "lots"

    response = client.post(f"/games/{meta.slug}/leaders/1/skills", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"must be whole numbers" in response.data


def test_leader_skills_save_rejects_a_non_numeric_experience_credit(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    data = _skills_form_data()
    data["experience_credit"] = "lots"

    response = client.post(f"/games/{meta.slug}/leaders/1/skills", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"Experience Credit must be a whole number" in response.data


def test_leader_skills_save_rejects_a_negative_experience_credit(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    data = _skills_form_data()
    data["experience_credit"] = "-1"

    response = client.post(f"/games/{meta.slug}/leaders/1/skills", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"Experience Credit must be 0 or more" in response.data


def test_leader_skills_save_missing_leader_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/999999/skills", data=_skills_form_data(), follow_redirects=True
    )

    assert response.status_code == 200
    assert b"Hero not found" in response.data


def _merit_tally_form_data(overrides=None):
    overrides = overrides or {}
    data = {}
    for field_name, _label, is_float in MERIT_TALLY_FIELDS:
        data[field_name] = str(overrides.get(field_name, 0.0 if is_float else 0))
    return data


def test_leader_edit_shows_the_merit_tally_panel_and_office_points(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b"Merit Tally" in response.data
    assert b"Land Battles Won (points)" in response.data
    assert b"Current Merit Points by Office" in response.data


def test_leader_merit_tally_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/merit-tally",
        data=_merit_tally_form_data({"monster_hp_defeated": 17, "diplomatic_merit_points": 2.5}),
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    tally = state.leaders[1].merit_tally
    assert tally.monster_hp_defeated == 17
    assert tally.diplomatic_merit_points == 2.5


def test_leader_merit_tally_save_allows_negative_net_counters(tmp_path):
    # duel_merit_net/air_combat_merit/courage_encounter_merit are real
    # signed running totals (see MeritTally's own docstring) -- a GM
    # must be able to set a negative value.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/merit-tally",
        data=_merit_tally_form_data({"duel_merit_net": -3}),
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].merit_tally.duel_merit_net == -3


def test_leader_merit_tally_save_rejects_a_non_numeric_value(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    data = _merit_tally_form_data()
    data["monster_hp_defeated"] = "lots"

    response = client.post(f"/games/{meta.slug}/leaders/1/merit-tally", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"Monster HP Defeated must be a number" in response.data


def test_leader_merit_tally_save_missing_leader_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/999999/merit-tally", data=_merit_tally_form_data(), follow_redirects=True
    )

    assert response.status_code == 200
    assert b"Hero not found" in response.data


def test_leader_edit_shows_emperor_points_only_for_a_king(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king_id = next(leader_id for leader_id, leader in state.leaders.items() if leader.is_king)
    hero_id = next(leader_id for leader_id, leader in state.leaders.items() if not leader.is_king)

    king_response = client.get(f"/games/{meta.slug}/leaders/{king_id}")
    hero_response = client.get(f"/games/{meta.slug}/leaders/{hero_id}")

    assert b"Emperor" in king_response.data
    assert king_response.data.count(b"Emperor") > hero_response.data.count(b"Emperor")


def _race_title_tally_form_data(overrides=None):
    from ak_engine.turn.race_titles import RACE_TITLE_OFFICE

    overrides = overrides or {}
    data = {}
    for race in RACE_TITLE_OFFICE:
        won, lost = overrides.get(race, (0, 0))
        data[f"race_title_won_{race.name}"] = str(won)
        data[f"race_title_lost_{race.name}"] = str(lost)
    return data


def test_leader_edit_shows_the_race_title_tally_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b"Race Title Tally" in response.data
    assert b"Front-Line Battles Won" in response.data
    assert b"Dragon Lord" in response.data


def test_leader_race_title_tally_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/race-title-tally",
        data=_race_title_tally_form_data({Race.DRAGONS: (5, 2)}),
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    tally = state.leaders[1].race_title_tally[Race.DRAGONS]
    assert tally.front_line_battles_won_points == 5
    assert tally.front_line_battles_lost_points == 2


def test_leader_race_title_tally_save_rejects_a_non_numeric_value(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    data = _race_title_tally_form_data()
    data["race_title_won_DRAGONS"] = "lots"

    response = client.post(f"/games/{meta.slug}/leaders/1/race-title-tally", data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"must be whole numbers" in response.data


def test_leader_race_title_tally_save_missing_leader_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/999999/race-title-tally",
        data=_race_title_tally_form_data(),
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Hero not found" in response.data


def test_leader_effects_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    other_leader_id = next(leader_id for leader_id in state.leaders if leader_id != 1)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/effects",
        data={
            "phantasmal_armies_level": "3",
            "oratory_boosted_this_turn": "on",
            "mystic_winds_active": "on",
            "clairvoyance_cast_target": str(other_leader_id),
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    leader = state.leaders[1]
    assert leader.phantasmal_armies_level == 3
    assert leader.oratory_boosted_this_turn is True
    assert leader.mystic_winds_active is True
    assert leader.clairvoyance_cast_target == other_leader_id


def test_leader_effects_save_can_clear_back_to_defaults(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    other_leader_id = next(leader_id for leader_id in state.leaders if leader_id != 1)
    client.post(
        f"/games/{meta.slug}/leaders/1/effects",
        data={
            "phantasmal_armies_level": "3",
            "oratory_boosted_this_turn": "on",
            "mystic_winds_active": "on",
            "clairvoyance_cast_target": str(other_leader_id),
        },
    )

    client.post(f"/games/{meta.slug}/leaders/1/effects", data={})

    _, state = open_game(tmp_path, meta.slug)
    leader = state.leaders[1]
    assert leader.phantasmal_armies_level == 0
    assert leader.oratory_boosted_this_turn is False
    assert leader.mystic_winds_active is False
    assert leader.clairvoyance_cast_target is None


def test_leader_effects_save_with_invalid_clairvoyance_target_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/effects",
        data={"clairvoyance_cast_target": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Clairvoyance Target" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].clairvoyance_cast_target is None


def test_leader_effects_save_rejects_a_non_numeric_value(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/effects",
        data={"phantasmal_armies_level": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be a whole number" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].phantasmal_armies_level == 0


def test_leader_effects_save_missing_leader_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/leaders/999999/effects", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Hero not found" in response.data


def test_leader_effects_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/leaders/1/effects", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_leader_edit_shows_the_spell_effects_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b"Spell Effects" in response.data


def test_leader_history_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/history",
        data={"birth_x": "3", "birth_y": "4", "is_starting_companion": "on", "hire_turn": "2"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    leader = state.leaders[1]
    assert leader.birth_x == 3
    assert leader.birth_y == 4
    assert leader.is_starting_companion is True
    assert leader.hire_turn == 2


def test_leader_history_save_can_clear_back_to_defaults(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/leaders/1/history",
        data={"birth_x": "3", "birth_y": "4", "is_starting_companion": "on", "hire_turn": "2"},
    )

    client.post(f"/games/{meta.slug}/leaders/1/history", data={})

    _, state = open_game(tmp_path, meta.slug)
    leader = state.leaders[1]
    assert leader.birth_x is None
    assert leader.birth_y is None
    assert leader.is_starting_companion is False
    assert leader.hire_turn == 0


def test_leader_history_save_rejects_a_half_filled_birth_coordinate(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_birth_x = state.leaders[1].birth_x

    response = client.post(
        f"/games/{meta.slug}/leaders/1/history",
        data={"birth_x": "3"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"both x and y" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].birth_x == before_birth_x


def test_leader_history_save_rejects_a_non_numeric_hire_turn(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/history",
        data={"hire_turn": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Hire Turn must be a whole number" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].hire_turn == 0


def test_leader_history_save_missing_leader_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/leaders/999999/history", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Hero not found" in response.data


def test_leader_history_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/leaders/1/history", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_leader_edit_shows_the_origin_and_hire_history_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b"Hire History" in response.data


def test_leader_status_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    other_kingdom_id = next(kid for kid in state.kingdoms if kid != 1)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/status",
        data={
            "is_comatose": "on",
            "is_royal_heir": "on",
            "assassination_guild_attempts": "3",
            "unpaid_blackmail_penalty_exponent": "2",
            "double_agent_hired_by_kingdom_id": str(other_kingdom_id),
            "clairvoyance_watchers": [str(other_kingdom_id)],
            "valhalla_active_turn": "5",
            "valhalla_allowed_phase_count": "2",
            "valhalla_fixed_item_id": "7",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    leader = state.leaders[1]
    assert leader.is_comatose is True
    assert leader.is_royal_heir is True
    assert leader.assassination_guild_attempts == 3
    assert leader.unpaid_blackmail_penalty_exponent == 2
    assert leader.double_agent_hired_by_kingdom_id == other_kingdom_id
    assert leader.clairvoyance_watchers == {other_kingdom_id}
    assert leader.valhalla_active_turn == 5
    assert leader.valhalla_allowed_phase_count == 2
    assert leader.valhalla_fixed_item_id == 7


def test_leader_status_save_can_clear_back_to_defaults(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    other_kingdom_id = next(kid for kid in state.kingdoms if kid != 1)
    client.post(
        f"/games/{meta.slug}/leaders/1/status",
        data={
            "is_comatose": "on",
            "is_royal_heir": "on",
            "assassination_guild_attempts": "3",
            "unpaid_blackmail_penalty_exponent": "2",
            "double_agent_hired_by_kingdom_id": str(other_kingdom_id),
            "clairvoyance_watchers": [str(other_kingdom_id)],
            "valhalla_active_turn": "5",
            "valhalla_allowed_phase_count": "2",
            "valhalla_fixed_item_id": "7",
        },
    )

    client.post(f"/games/{meta.slug}/leaders/1/status", data={})

    _, state = open_game(tmp_path, meta.slug)
    leader = state.leaders[1]
    assert leader.is_comatose is False
    assert leader.is_royal_heir is False
    assert leader.assassination_guild_attempts == 0
    assert leader.unpaid_blackmail_penalty_exponent == 0
    assert leader.double_agent_hired_by_kingdom_id is None
    assert leader.clairvoyance_watchers == set()
    assert leader.valhalla_active_turn is None
    assert leader.valhalla_allowed_phase_count is None
    assert leader.valhalla_fixed_item_id is None


def test_leader_status_save_with_invalid_double_agent_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/status",
        data={"double_agent_hired_by_kingdom_id": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Double Agent Hirer" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].double_agent_hired_by_kingdom_id is None


def test_leader_status_save_with_invalid_clairvoyance_watcher_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/status",
        data={"clairvoyance_watchers": ["999999"]},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Clairvoyance Watchers" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].clairvoyance_watchers == set()


def test_leader_status_save_rejects_a_non_numeric_value(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/status",
        data={"assassination_guild_attempts": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be a whole number" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].assassination_guild_attempts == 0


def test_leader_status_save_rejects_a_negative_assassination_guild_attempts(tmp_path):
    # Bug fix: a negative value here used to save successfully -- but
    # turn/assassin_guild.py resolve_grandfather_of_assassins_attempt()
    # computes `base_percent >> target.assassination_guild_attempts`,
    # and Python raises ValueError("negative shift count") for a
    # negative right-shift, crashing the whole run_turn() pipeline the
    # next time this leader is targeted. Same shape as kingdom_status_
    # save's own treasury_raid_attempts_this_turn/valhalla_visit_count
    # guard.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/status",
        data={"assassination_guild_attempts": "-1"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must not be negative" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].assassination_guild_attempts == 0


def test_leader_status_save_rejects_a_non_numeric_valhalla_field(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/1/status",
        data={"valhalla_active_turn": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Valhalla Active Turn must be a whole number" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].valhalla_active_turn is None


def test_leader_status_save_missing_leader_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/leaders/999999/status", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Hero not found" in response.data


def test_leader_status_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/leaders/1/status", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_leader_edit_shows_the_status_and_guild_effects_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")

    assert response.status_code == 200
    assert b"Status &amp; Guild Effects" in response.data


def test_leader_edit_shows_the_finalize_royal_heir_panel_only_for_a_royal_heir(tmp_path):
    # Phase 1193: the real call site turn/succession.py create_king()
    # previously had none of.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/leaders/1")
    assert response.status_code == 200
    assert b"Finalize Royal Heir Into New King" not in response.data

    client.post(f"/games/{meta.slug}/leaders/1/status", data={"is_royal_heir": "on"})
    response = client.get(f"/games/{meta.slug}/leaders/1")
    assert response.status_code == 200
    assert b"Finalize Royal Heir Into New King" in response.data


def test_leader_finalize_royal_heir_creates_a_new_king(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(f"/games/{meta.slug}/leaders/1/status", data={"is_royal_heir": "on"})

    response = client.post(
        f"/games/{meta.slug}/leaders/1/finalize-heir",
        data={
            "name": "Aldric II",
            "temper": "BERSERK",
            "sex": "MALE",
            "heir_talent_MELEE": "2",
            "heir_talent_ARCHERY": "2",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    king = state.leaders[1]
    assert king.is_royal_heir is False
    assert king.name == "Aldric II"
    assert king.temper == Temper.BERSERK
    assert king.sex == Sex.MALE
    assert king.skills is not None
    # Royal training bonus (+1) on top of the 2 player-chosen points.
    assert king.skills.pair_for_ability(Ability.MELEE)[0] == 3
    assert king.skills.pair_for_ability(Ability.ARCHERY)[0] == 3


def test_leader_finalize_royal_heir_rejects_a_bad_point_total(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(f"/games/{meta.slug}/leaders/1/status", data={"is_royal_heir": "on"})

    response = client.post(
        f"/games/{meta.slug}/leaders/1/finalize-heir",
        data={
            "name": "Aldric II",
            "temper": "BERSERK",
            "sex": "MALE",
            "heir_talent_MELEE": "1",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must assign exactly" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].is_royal_heir is True  # untouched


def test_leader_finalize_royal_heir_requires_an_actual_royal_heir(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)  # leader 1's own is_royal_heir is False

    response = client.post(
        f"/games/{meta.slug}/leaders/1/finalize-heir",
        data={
            "name": "Aldric II",
            "temper": "BERSERK",
            "sex": "MALE",
            "heir_talent_MELEE": "2",
            "heir_talent_ARCHERY": "2",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"isn&#39;t an unfinalized Royal Heir" in response.data or b"isn't an unfinalized Royal Heir" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].name != "Aldric II"


def test_leader_delete_removes_a_hero(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    hero = next(leader for leader in state.leaders.values() if not leader.is_king)

    response = client.post(f"/games/{meta.slug}/leaders/{hero.leader_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert hero.leader_id not in state.leaders


def test_leader_delete_of_a_king_leaves_the_kingdom_without_a_king(tmp_path):
    # Unlike GameState.remove_leader() (the real in-game death mechanic),
    # the editor's own delete must NOT archive into dead_leaders, apply
    # the merit death penalty, or install a Royal Heir -- it's a mistake-
    # correction tool, not a simulated death.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.is_king)

    response = client.post(f"/games/{meta.slug}/leaders/{king.leader_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert king.leader_id not in state.leaders
    assert king.leader_id not in state.dead_leaders


def test_leader_delete_missing_leader_is_a_no_op(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.leaders)

    response = client.post(f"/games/{meta.slug}/leaders/999999/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.leaders) == before_ids


def test_leader_delete_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/leaders/1/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_leaders_create_adds_a_new_hero(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    kingdom_id = next(iter(state.kingdoms))
    before_ids = set(state.leaders)

    response = client.post(
        f"/games/{meta.slug}/leaders/new",
        data={
            "name": "Brand New Hero",
            "race": "DWARVEN",
            "alignment": "GOOD",
            "temper": "BRAVE",
            "sex": "FEMALE",
            "kingdom_id": str(kingdom_id),
            "location_x": "3",
            "location_y": "2",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    new_ids = set(state.leaders) - before_ids
    assert len(new_ids) == 1
    hero = state.leaders[next(iter(new_ids))]
    assert hero.name == "Brand New Hero"
    assert hero.race == Race.DWARVEN
    assert hero.alignment == Alignment.GOOD
    assert hero.temper == Temper.BRAVE
    assert hero.sex == Sex.FEMALE
    assert hero.kingdom_id == kingdom_id
    assert hero.location == HexCoord(3, 2)
    assert hero.is_king is False


def test_leaders_create_as_independent_hero_with_minimal_fields(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.leaders)

    response = client.post(
        f"/games/{meta.slug}/leaders/new",
        data={"name": "Loner", "race": "HUMAN", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    new_ids = set(state.leaders) - before_ids
    assert len(new_ids) == 1
    hero = state.leaders[next(iter(new_ids))]
    assert hero.kingdom_id is None
    assert hero.alignment is None
    assert hero.temper is None
    assert hero.sex is None


def test_leaders_create_does_not_reuse_an_archived_dead_leader_id(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    hero_to_kill = next(leader for leader in state.leaders.values() if not leader.is_king)
    state.remove_leader(hero_to_kill.leader_id)
    save_game(tmp_path, meta.slug, state)
    before_ids = set(state.leaders) | set(state.dead_leaders)

    response = client.post(
        f"/games/{meta.slug}/leaders/new",
        data={"name": "Newcomer", "race": "HUMAN", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    new_leader = next(leader for leader in state.leaders.values() if leader.name == "Newcomer")
    assert new_leader.leader_id not in before_ids


def test_leaders_create_with_blank_name_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.leaders)

    response = client.post(
        f"/games/{meta.slug}/leaders/new",
        data={"name": "   ", "race": "HUMAN", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"enter a name" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.leaders) == before_ids


def test_leaders_create_with_invalid_race_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/new",
        data={"name": "Someone", "race": "NOT_A_RACE", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid race" in response.data


def test_leaders_create_with_a_monster_only_alignment_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/new",
        data={"name": "Someone", "race": "HUMAN", "alignment": "MECHANICAL", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid values" in response.data


def test_leaders_create_rejects_a_location_with_no_real_province(tmp_path):
    # Bug fix: an out-of-map/unprovinced location used to save fine and
    # only crash later, as a bare KeyError, the first time this leader
    # was given an EXPLORE order (turn/plan_dispatch.py indexes state.
    # provinces[leader.location] directly, with no .get()/default).
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.leaders)

    response = client.post(
        f"/games/{meta.slug}/leaders/new",
        data={"name": "Lost Hero", "race": "HUMAN", "location_x": "9999", "location_y": "9999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"real province" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.leaders) == before_ids


def test_leaders_create_with_invalid_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/leaders/new",
        data={"name": "Someone", "race": "HUMAN", "kingdom_id": "999", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Kingdom" in response.data


def test_leaders_create_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/leaders/new",
        data={"name": "Someone", "race": "HUMAN", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_armies_list_before_world_creation_shows_a_message_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/armies")

    assert response.status_code == 200
    assert b"no world yet" in response.data


def test_armies_list_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/armies", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_armies_list_shows_every_generated_army(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/armies")

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert len(state.armies) > 0
    assert b"Edit" in response.data


def test_armies_list_shows_the_army_scoped_royal_titles_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/armies")

    assert response.status_code == 200
    assert b"Army-Scoped Royal Titles" in response.data
    assert b"Royal Air Force" in response.data
    assert b"Praetorian Guard" in response.data
    assert b"Imperial Flag Squadron" in response.data


def test_army_office_holders_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army_ids = list(state.armies)

    response = client.post(
        f"/games/{meta.slug}/armies/office-holders",
        data={
            "army_office_holder_AIR_FORCE": str(army_ids[0]),
            "army_office_holder_PRAETOR": str(army_ids[1]),
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.army_office_holders[Office.AIR_FORCE] == army_ids[0]
    assert state.army_office_holders[Office.PRAETOR] == army_ids[1]
    assert Office.FLAGSHIP not in state.army_office_holders


def test_army_office_holders_save_can_clear_back_to_unset(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army_id = next(iter(state.armies))
    client.post(
        f"/games/{meta.slug}/armies/office-holders",
        data={"army_office_holder_AIR_FORCE": str(army_id)},
    )

    client.post(f"/games/{meta.slug}/armies/office-holders", data={})

    _, state = open_game(tmp_path, meta.slug)
    assert state.army_office_holders == {}


def test_army_office_holders_save_rejects_an_invalid_army(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/armies/office-holders",
        data={"army_office_holder_AIR_FORCE": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"please choose a valid Army" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert Office.AIR_FORCE not in state.army_office_holders


def test_army_office_holders_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/armies/office-holders", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_army_edit_shows_the_current_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))

    response = client.get(f"/games/{meta.slug}/armies/{army.army_id}")

    assert response.status_code == 200
    assert f'value="{army.location.x}"'.encode() in response.data
    assert f'value="{army.location.y}"'.encode() in response.data


def test_army_edit_missing_army_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/armies/999999", follow_redirects=True)

    assert response.status_code == 200
    assert b"Army not found" in response.data


def test_save_army_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={
            "army_type": "HVY_CAVALRY",
            "quality": "ELITE",
            "kingdom_id": "",
            "location_x": "5",
            "location_y": "3",
            "commanded_by": "",
            "is_skeletal": "on",
            "plague_immune": "on",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    saved = state.armies[army.army_id]
    assert saved.army_type == ArmyType.HVY_CAVALRY
    assert saved.quality == Quality.ELITE
    assert saved.kingdom_id is None
    assert saved.location == HexCoord(5, 3)
    assert saved.commanded_by is None
    assert saved.is_skeletal is True
    assert saved.plague_immune is True


def test_save_army_can_clear_is_skeletal_and_plague_immune(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))
    base_data = {
        "army_type": army.army_type.name,
        "quality": army.quality.name,
        "kingdom_id": str(army.kingdom_id) if army.kingdom_id is not None else "",
        "location_x": str(army.location.x),
        "location_y": str(army.location.y),
        "commanded_by": "",
    }
    client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={**base_data, "is_skeletal": "on", "plague_immune": "on"},
    )

    client.post(f"/games/{meta.slug}/armies/{army.army_id}", data=base_data)

    _, state = open_game(tmp_path, meta.slug)
    saved = state.armies[army.army_id]
    assert saved.is_skeletal is False
    assert saved.plague_immune is False


def test_army_edit_shows_is_skeletal_and_plague_immune_as_checked(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))
    client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={
            "army_type": army.army_type.name,
            "quality": army.quality.name,
            "kingdom_id": str(army.kingdom_id) if army.kingdom_id is not None else "",
            "location_x": str(army.location.x),
            "location_y": str(army.location.y),
            "commanded_by": "",
            "is_skeletal": "on",
        },
    )

    response = client.get(f"/games/{meta.slug}/armies/{army.army_id}")

    assert response.status_code == 200
    assert b'name="is_skeletal" checked' in response.data
    assert b'name="plague_immune" checked' not in response.data


def _add_army(state, army_type, location, kingdom_id=None):
    from ak_engine.models.game_state import ArmyState

    army = ArmyState(
        army_id=state.new_army_id(),
        kingdom_id=kingdom_id,
        army_type=army_type,
        quality=Quality.AVERAGE,
        location=location,
    )
    state.add_army(army)
    return army


def test_army_edit_shows_not_boarded_for_a_fresh_army(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))

    response = client.get(f"/games/{meta.slug}/armies/{army.army_id}")

    assert response.status_code == 200
    assert b"Not boarded on anything" in response.data


def test_army_board_boards_onto_a_legal_carrier(tmp_path):
    from ak_engine.models.army_type import ArmyType

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    coord = next(iter(state.provinces))
    carrier = _add_army(state, ArmyType.FLEET, coord)
    cargo = _add_army(state, ArmyType.LEGION, coord)
    save_game(tmp_path, meta.slug, state)

    response = client.post(
        f"/games/{meta.slug}/armies/{cargo.army_id}/board",
        data={"carrier_id": str(carrier.army_id)},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[cargo.army_id].transported_by == carrier.army_id
    assert b"Boarded on" in response.data


def test_army_board_rejects_an_illegal_carrier(tmp_path):
    from ak_engine.models.army_type import ArmyType

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    coord = next(iter(state.provinces))
    not_a_carrier = _add_army(state, ArmyType.LEGION, coord)
    cargo = _add_army(state, ArmyType.LEGION, coord)
    save_game(tmp_path, meta.slug, state)

    response = client.post(
        f"/games/{meta.slug}/armies/{cargo.army_id}/board",
        data={"carrier_id": str(not_a_carrier.army_id)},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Can&#39;t board there" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[cargo.army_id].transported_by is None


def test_army_board_rejects_a_non_co_located_carrier(tmp_path):
    from ak_engine.models.army_type import ArmyType

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    coords = iter(state.provinces)
    coord_a, coord_b = next(coords), next(coords)
    carrier = _add_army(state, ArmyType.FLEET, coord_a)
    cargo = _add_army(state, ArmyType.LEGION, coord_b)
    save_game(tmp_path, meta.slug, state)

    response = client.post(
        f"/games/{meta.slug}/armies/{cargo.army_id}/board",
        data={"carrier_id": str(carrier.army_id)},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Can&#39;t board there" in response.data


def test_army_board_with_invalid_carrier_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army_id = next(iter(state.armies))

    response = client.post(
        f"/games/{meta.slug}/armies/{army_id}/board",
        data={"carrier_id": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Carrier" in response.data


def test_army_board_missing_army_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army_id = next(iter(state.armies))

    response = client.post(
        f"/games/{meta.slug}/armies/999999/board",
        data={"carrier_id": str(army_id)},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Army not found" in response.data


def test_army_disembark_removes_the_boarding(tmp_path):
    from ak_engine.models.army_type import ArmyType

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    coord = next(iter(state.provinces))
    carrier = _add_army(state, ArmyType.FLEET, coord)
    cargo = _add_army(state, ArmyType.LEGION, coord)
    cargo.transported_by = carrier.army_id
    save_game(tmp_path, meta.slug, state)

    response = client.post(f"/games/{meta.slug}/armies/{cargo.army_id}/disembark", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[cargo.army_id].transported_by is None
    assert b"Not boarded on anything" in response.data


def test_army_disembark_an_unboarded_army_is_a_no_op(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army_id = next(iter(state.armies))

    response = client.post(f"/games/{meta.slug}/armies/{army_id}/disembark", follow_redirects=True)

    assert response.status_code == 200


def test_army_edit_offers_only_leaders_at_the_armys_own_location(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]
    # Excludes Kings specifically: a King's own name can coincidentally
    # match his Kingdom's own name (e.g. this fixture's "Elara"), which
    # would also appear in this same page's unrelated Kingdom dropdown.
    elsewhere_leader = next(
        leader for leader in state.leaders.values() if leader.location != home and not leader.is_king
    )

    response = client.get(f"/games/{meta.slug}/armies/{army.army_id}")

    assert response.status_code == 200
    assert "Aldric".encode() in response.data
    assert elsewhere_leader.name.encode() not in response.data


def test_save_army_can_assign_a_co_located_leader_as_commander(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]
    leader = state.leaders_at(home)[0]

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={
            "army_type": army.army_type.name,
            "quality": army.quality.name,
            "kingdom_id": str(army.kingdom_id) if army.kingdom_id is not None else "",
            "location_x": str(home.x),
            "location_y": str(home.y),
            "commanded_by": str(leader.leader_id),
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[army.army_id].commanded_by == leader.leader_id


def test_save_army_rejects_a_commander_not_at_the_armys_own_location(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]
    elsewhere_leader = next(leader for leader in state.leaders.values() if leader.location != home)

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={
            "army_type": army.army_type.name,
            "quality": army.quality.name,
            "kingdom_id": str(army.kingdom_id) if army.kingdom_id is not None else "",
            "location_x": str(home.x),
            "location_y": str(home.y),
            "commanded_by": str(elsewhere_leader.leader_id),
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must already be at this Army" in response.data


def test_save_army_can_clear_the_commander(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]
    leader = state.leaders_at(home)[0]
    client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={
            "army_type": army.army_type.name,
            "quality": army.quality.name,
            "kingdom_id": str(army.kingdom_id) if army.kingdom_id is not None else "",
            "location_x": str(home.x),
            "location_y": str(home.y),
            "commanded_by": str(leader.leader_id),
        },
    )

    client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={
            "army_type": army.army_type.name,
            "quality": army.quality.name,
            "kingdom_id": str(army.kingdom_id) if army.kingdom_id is not None else "",
            "location_x": str(home.x),
            "location_y": str(home.y),
            "commanded_by": "",
        },
    )

    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[army.army_id].commanded_by is None


def test_save_army_with_invalid_commander_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={
            "army_type": army.army_type.name,
            "quality": army.quality.name,
            "kingdom_id": str(army.kingdom_id) if army.kingdom_id is not None else "",
            "location_x": str(home.x),
            "location_y": str(home.y),
            "commanded_by": "999999",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Commander" in response.data


def test_save_army_leaves_a_stale_commander_untouched_by_an_unrelated_edit(tmp_path):
    # If the Army's own current commander has since moved away, saving
    # this form for an unrelated change (e.g. Quality) must not silently
    # clear that still-recorded assignment -- only *assigning a new*
    # Commander enforces co-location (army_save()'s own docstring note).
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]
    leader = state.leaders_at(home)[0]
    client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={
            "army_type": army.army_type.name,
            "quality": army.quality.name,
            "kingdom_id": str(army.kingdom_id) if army.kingdom_id is not None else "",
            "location_x": str(home.x),
            "location_y": str(home.y),
            "commanded_by": str(leader.leader_id),
        },
    )
    _, state = open_game(tmp_path, meta.slug)
    # Move the commander away without touching the Army at all.
    state.leaders[leader.leader_id].location = HexCoord(home.x + 1, home.y)
    save_game(tmp_path, meta.slug, state)

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={
            "army_type": army.army_type.name,
            "quality": "ELITE",
            "kingdom_id": str(army.kingdom_id) if army.kingdom_id is not None else "",
            "location_x": str(home.x),
            "location_y": str(home.y),
            "commanded_by": str(leader.leader_id),
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    saved = state.armies[army.army_id]
    assert saved.quality == Quality.ELITE
    assert saved.commanded_by == leader.leader_id


def test_save_army_with_invalid_army_type_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={"army_type": "NOT_A_TYPE", "quality": "ELITE", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid army type" in response.data


def test_save_army_with_invalid_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={
            "army_type": "LEGION",
            "quality": "AVERAGE",
            "kingdom_id": "999",
            "location_x": "0",
            "location_y": "0",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Kingdom" in response.data


def test_save_army_rejects_a_location_with_no_real_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))
    location_before = army.location

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}",
        data={"army_type": "LEGION", "quality": "AVERAGE", "location_x": "9999", "location_y": "9999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"real province" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[army.army_id].location == location_before


def test_save_army_missing_army_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/armies/999999",
        data={"army_type": "LEGION", "quality": "AVERAGE", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Army not found" in response.data


def test_army_effects_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}/effects",
        data={
            "movement_points": "3",
            "unhireable_this_turn": "on",
            "march_bonus_applied_this_turn": "on",
            "naval_bonus_applied_this_turn": "on",
            "march_table_bonus_applied_this_turn": "on",
            "flood_dams_exempt_at_x": "4",
            "flood_dams_exempt_at_y": "5",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    saved = state.armies[army.army_id]
    assert saved.movement_points == 3
    assert saved.unhireable_this_turn is True
    assert saved.march_bonus_applied_this_turn is True
    assert saved.naval_bonus_applied_this_turn is True
    assert saved.march_table_bonus_applied_this_turn is True
    assert saved.flood_dams_exempt_at == HexCoord(4, 5)


def test_army_effects_save_can_clear_back_to_defaults(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))
    client.post(
        f"/games/{meta.slug}/armies/{army.army_id}/effects",
        data={
            "movement_points": "3",
            "unhireable_this_turn": "on",
            "march_bonus_applied_this_turn": "on",
            "naval_bonus_applied_this_turn": "on",
            "march_table_bonus_applied_this_turn": "on",
            "flood_dams_exempt_at_x": "4",
            "flood_dams_exempt_at_y": "5",
        },
    )

    client.post(f"/games/{meta.slug}/armies/{army.army_id}/effects", data={})

    _, state = open_game(tmp_path, meta.slug)
    saved = state.armies[army.army_id]
    assert saved.movement_points == 0
    assert saved.unhireable_this_turn is False
    assert saved.march_bonus_applied_this_turn is False
    assert saved.naval_bonus_applied_this_turn is False
    assert saved.march_table_bonus_applied_this_turn is False
    assert saved.flood_dams_exempt_at is None


def test_army_effects_save_rejects_a_non_numeric_movement_points(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))
    before_movement_points = army.movement_points

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}/effects",
        data={"movement_points": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Movement Points must be a whole number" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[army.army_id].movement_points == before_movement_points


def test_army_effects_save_rejects_a_half_filled_flood_coordinate(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}/effects",
        data={"flood_dams_exempt_at_x": "4"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"both coordinates" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[army.army_id].flood_dams_exempt_at is None


def test_army_effects_save_missing_army_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/armies/999999/effects", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Army not found" in response.data


def test_army_effects_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/armies/1/effects", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_army_edit_shows_the_turn_effects_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army = next(iter(state.armies.values()))

    response = client.get(f"/games/{meta.slug}/armies/{army.army_id}")

    assert response.status_code == 200
    assert b"Turn Effects" in response.data


def test_armies_create_adds_a_new_army_with_real_movement_points(tmp_path):
    # Before this route existed, the GM world editors could edit an
    # existing Army but had no way to add a brand-new one at all.
    from ak_engine.models.army_type import ARMY_TABLE

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    kingdom_id = next(iter(state.kingdoms))
    before_ids = set(state.armies)

    response = client.post(
        f"/games/{meta.slug}/armies/new",
        data={
            "army_type": "LEGION",
            "quality": "ELITE",
            "kingdom_id": str(kingdom_id),
            "location_x": "3",
            "location_y": "2",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    new_ids = set(state.armies) - before_ids
    assert len(new_ids) == 1
    army = state.armies[next(iter(new_ids))]
    assert army.army_type == ArmyType.LEGION
    assert army.quality == Quality.ELITE
    assert army.kingdom_id == kingdom_id
    assert army.location == HexCoord(3, 2)
    # Matches how a freshly-generated army is seeded (worldgen/generate_
    # new_game.py) -- not the dataclass's own 0 default, which would
    # leave the army unable to move until the next turn's replenishment.
    assert army.movement_points == ARMY_TABLE[ArmyType.LEGION].speed


def test_armies_create_accepts_a_type_the_rulebook_table_does_not_list(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.armies)

    response = client.post(
        f"/games/{meta.slug}/armies/new",
        data={"army_type": "VAMPIRES", "quality": "AVERAGE", "kingdom_id": "", "location_x": "3", "location_y": "2"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    new_ids = set(state.armies) - before_ids
    assert len(new_ids) == 1
    assert state.armies[next(iter(new_ids))].movement_points == 4


def test_armies_create_as_unowned_mercenary(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.armies)

    response = client.post(
        f"/games/{meta.slug}/armies/new",
        data={"army_type": "LEGION", "quality": "AVERAGE", "kingdom_id": "", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    new_ids = set(state.armies) - before_ids
    assert len(new_ids) == 1
    assert state.armies[next(iter(new_ids))].kingdom_id is None


def test_armies_create_with_invalid_army_type_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.armies)

    response = client.post(
        f"/games/{meta.slug}/armies/new",
        data={"army_type": "NOT_A_TYPE", "quality": "ELITE", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid army type" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.armies) == before_ids


def test_armies_create_with_invalid_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.armies)

    response = client.post(
        f"/games/{meta.slug}/armies/new",
        data={
            "army_type": "LEGION",
            "quality": "AVERAGE",
            "kingdom_id": "999",
            "location_x": "0",
            "location_y": "0",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Kingdom" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.armies) == before_ids


def test_armies_create_rejects_a_location_with_no_real_province(tmp_path):
    # Bug fix: an out-of-map location used to save fine and only surface
    # later, as an unhandled struct.error, when a GM tried to export/
    # download this army's own Kingdom's XK file (parser/xk_world_
    # writer.py writes an army's own coordinate as a single unsigned
    # byte each, valid only 0-255).
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.armies)

    response = client.post(
        f"/games/{meta.slug}/armies/new",
        data={"army_type": "LEGION", "quality": "AVERAGE", "location_x": "9999", "location_y": "9999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"real province" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.armies) == before_ids


def test_armies_create_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/armies/new",
        data={"army_type": "LEGION", "quality": "AVERAGE", "location_x": "0", "location_y": "0"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_army_delete_removes_it(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    army_id = next(iter(state.armies))

    response = client.post(f"/games/{meta.slug}/armies/{army_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert army_id not in state.armies


def test_army_delete_missing_army_is_a_no_op(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.armies)

    response = client.post(f"/games/{meta.slug}/armies/999999/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.armies) == before_ids


def test_army_delete_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/armies/1/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_features_list_before_world_creation_shows_a_message_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/features")

    assert response.status_code == 200
    assert b"no world yet" in response.data


def test_features_list_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/features", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_features_list_shows_generated_features(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/features")

    assert response.status_code == 200
    assert b"<table" in response.data


def test_features_list_shows_a_hex_map_svg(tmp_path):
    # Phase 985: the Features page gets the same colored world map the
    # Provinces page already has, with its own gold marker on every
    # province that carries a Special Feature.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/features")

    assert response.status_code == 200
    assert b"svg" in response.data
    assert b"class=\"hex-map\"" in response.data
    assert b"Special Feature" in response.data


def test_features_list_before_world_creation_has_no_hex_map(tmp_path):
    meta = create_game(tmp_path, "No World Yet")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/features")

    assert response.status_code == 200
    assert b"class=\"hex-map\"" not in response.data


def _first_feature_id(tmp_path, slug):
    _, state = open_game(tmp_path, slug)
    return next(iter(state.features))


def test_feature_edit_shows_the_current_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)

    response = client.get(f"/games/{meta.slug}/features/{feature_id}")

    assert response.status_code == 200
    assert b'<select id="kind" name="kind">' in response.data


def test_feature_edit_missing_feature_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/features/999999", follow_redirects=True)

    assert response.status_code == 200
    assert b"Feature not found" in response.data


def test_feature_delete_removes_it(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)

    response = client.post(f"/games/{meta.slug}/features/{feature_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert feature_id not in state.features


def test_feature_delete_missing_feature_is_a_no_op(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    before_ids = set(state.features)

    response = client.post(f"/games/{meta.slug}/features/999999/delete", follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert set(state.features) == before_ids


def test_feature_delete_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/features/1/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_save_feature_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}",
        data={
            "kind": "DUNGEON",
            "guardian_monster": "GR_DRAGON",
            "guardian_alignment": "EVIL",
            "treasure": "GOLD_HOARD_HUGE",
            "magic_location": "",
            "magic_power": "",
            "looted": "on",
            "magically_hidden": "on",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    feature = state.features[feature_id]
    assert feature.kind.name == "DUNGEON"
    assert feature.guardian_monster.name == "GR_DRAGON"
    assert feature.guardian_alignment.name == "EVIL"
    assert feature.treasure.name == "GOLD_HOARD_HUGE"
    assert feature.magic_location is None
    assert feature.magic_power is None
    assert feature.looted is True
    assert feature.magically_hidden is True


def test_save_feature_can_clear_looted_and_magically_hidden(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)
    client.post(
        f"/games/{meta.slug}/features/{feature_id}",
        data={"kind": "DUNGEON", "looted": "on", "magically_hidden": "on"},
    )

    client.post(f"/games/{meta.slug}/features/{feature_id}", data={"kind": "DUNGEON"})

    _, state = open_game(tmp_path, meta.slug)
    feature = state.features[feature_id]
    assert feature.looted is False
    assert feature.magically_hidden is False


def test_feature_edit_shows_looted_and_magically_hidden_as_checked(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)
    client.post(
        f"/games/{meta.slug}/features/{feature_id}",
        data={"kind": "DUNGEON", "looted": "on"},
    )

    response = client.get(f"/games/{meta.slug}/features/{feature_id}")

    assert response.status_code == 200
    assert b'name="looted" checked' in response.data
    assert b'name="magically_hidden" checked' not in response.data


def test_save_feature_with_invalid_kind_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}",
        data={"kind": "NOT_A_KIND"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid feature type" in response.data


def test_save_feature_missing_feature_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/features/999999",
        data={"kind": "DUNGEON"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Feature not found" in response.data


def test_feature_status_save_persists_the_new_values(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)
    _, state = open_game(tmp_path, meta.slug)
    leader_id = next(iter(state.leaders))

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}/status",
        data={
            "pending_deal_leader_id": str(leader_id),
            "discovered_1": "2",
            "discovered_2": "3",
            "guardian_talk_reply_id": "R_RIDDLE",
            "guardian_state": "BOLD",
            "power_used_turn": "5",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    feature = state.features[feature_id]
    assert feature.pending_deal_leader_id == leader_id
    assert feature.discovered_by_kingdom.get(1) == 2
    assert feature.discovered_by_kingdom.get(2) == 3
    assert feature.guardian_talk_reply_id == MonsterTalkReply.R_RIDDLE.value
    assert feature.guardian_state == MonsterEngagementState.BOLD
    assert feature.power_used_turn == 5


def test_feature_status_save_can_clear_back_to_defaults(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)
    _, state = open_game(tmp_path, meta.slug)
    leader_id = next(iter(state.leaders))
    client.post(
        f"/games/{meta.slug}/features/{feature_id}/status",
        data={
            "pending_deal_leader_id": str(leader_id),
            "discovered_1": "2",
            "guardian_talk_reply_id": "R_RIDDLE",
            "guardian_state": "BOLD",
            "power_used_turn": "5",
        },
    )

    client.post(f"/games/{meta.slug}/features/{feature_id}/status", data={})

    _, state = open_game(tmp_path, meta.slug)
    feature = state.features[feature_id]
    assert feature.pending_deal_leader_id is None
    assert feature.discovered_by_kingdom == {}
    assert feature.guardian_talk_reply_id is None
    assert feature.guardian_state == MonsterEngagementState.MERCENARY
    assert feature.power_used_turn is None


def test_feature_status_save_rejects_an_invalid_guardian_talk_reply(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}/status",
        data={"guardian_talk_reply_id": "NOT_A_REPLY"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Guardian Talk Reply" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.features[feature_id].guardian_talk_reply_id is None


def test_feature_status_save_gives_a_wish_to_a_genie_only(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)

    def _with_guardian(monster):
        _, state = open_game(tmp_path, meta.slug)
        state.features[feature_id].guardian_monster = monster
        save_game(tmp_path, meta.slug, state)
        response = client.post(
            f"/games/{meta.slug}/features/{feature_id}/status",
            data={"guardian_talk_reply_id": "R_WISH"},
            follow_redirects=True,
        )
        return response, open_game(tmp_path, meta.slug)[1].features[feature_id]

    response, feature = _with_guardian(Monster.TROLL)
    assert b"Only a Genie can grant a wish" in response.data and feature.guardian_talk_reply_id is None

    previous = open_game(tmp_path, meta.slug)[1].wish_genie_feature_id
    response, feature = _with_guardian(Monster.GENIE)
    assert feature.guardian_talk_reply_id == MonsterTalkReply.R_WISH.value

    _, state = open_game(tmp_path, meta.slug)  # one wish Genie per game: it passed to this one
    assert state.wish_genie_feature_id == feature_id
    assert previous == feature_id or state.features[previous].guardian_talk_reply_id is None


def test_feature_status_save_rejects_an_invalid_pending_deal_leader(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}/status",
        data={"pending_deal_leader_id": "999999"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Pending Deal Leader" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.features[feature_id].pending_deal_leader_id is None


def test_feature_status_save_rejects_an_out_of_range_discovery_level(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)
    _, state = open_game(tmp_path, meta.slug)
    before = dict(state.features[feature_id].discovered_by_kingdom)

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}/status",
        data={"discovered_1": "9"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be 0-3" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.features[feature_id].discovered_by_kingdom == before


def test_feature_status_save_rejects_a_non_numeric_discovery_level(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)
    _, state = open_game(tmp_path, meta.slug)
    before = dict(state.features[feature_id].discovered_by_kingdom)

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}/status",
        data={"discovered_1": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"must be whole numbers" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.features[feature_id].discovered_by_kingdom == before


def test_feature_status_save_rejects_an_invalid_guardian_state(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}/status",
        data={"guardian_state": "NOT_A_STATE"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Guardian State" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.features[feature_id].guardian_state == MonsterEngagementState.MERCENARY


def test_feature_status_save_rejects_a_non_numeric_power_used_turn(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)

    response = client.post(
        f"/games/{meta.slug}/features/{feature_id}/status",
        data={"power_used_turn": "lots"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Power Used Turn must be a whole number" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.features[feature_id].power_used_turn is None


def test_feature_status_save_missing_feature_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/features/999999/status", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Feature not found" in response.data


def test_feature_status_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/features/1/status", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_feature_edit_shows_the_discovery_and_deal_status_panel(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    feature_id = _first_feature_id(tmp_path, meta.slug)

    response = client.get(f"/games/{meta.slug}/features/{feature_id}")

    assert response.status_code == 200
    assert b"Discovery" in response.data and b"Deal Status" in response.data
    assert b"Guardian Talk Reply" in response.data


def test_turn_zero_list_before_world_creation_shows_a_message_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/turn0")

    assert response.status_code == 200
    assert b"no world yet" in response.data


def test_turn_zero_list_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/turn0", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_turn_zero_list_shows_every_kingdom(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turn0")

    assert response.status_code == 200
    assert b"Aldric" in response.data
    assert b"Elara" in response.data


def test_the_turn_zero_button_is_gone_once_a_turn_has_been_processed(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    assert b"View Turn 0 Reports" in client.get(f"/games/{meta.slug}/world").data  # a game still at turn 0 has it

    _meta, state = open_game(tmp_path, meta.slug)
    state.turn_number = 5  # four turns processed
    save_game(tmp_path, meta.slug, state)

    assert b"View Turn 0 Reports" not in client.get(f"/games/{meta.slug}/world").data


def test_the_turn_zero_pages_are_closed_once_a_turn_has_been_processed(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _meta, state = open_game(tmp_path, meta.slug)
    state.turn_number = 5
    save_game(tmp_path, meta.slug, state)

    for path in ("turn0", "turn0/1", "turn0/1/download", "turn0/1/download/xk"):
        response = client.get(f"/games/{meta.slug}/{path}", follow_redirects=True)
        assert response.status_code == 200
        assert b"Turn 0 reports exist only before the first turn is processed" in response.data, path


def test_turn_zero_view_shows_the_report_and_no_action_report_section(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turn0/1")

    assert response.status_code == 200
    assert b"PROVINCES" in response.data
    assert b"ACTION REPORT" not in response.data


def test_turn_zero_view_unknown_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turn0/999", follow_redirects=True)

    assert response.status_code == 200
    assert b"Kingdom not found" in response.data


def test_turn_zero_view_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/turn0/1", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_turn_zero_download_serves_a_text_attachment(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turn0/1/download")

    assert response.status_code == 200
    assert response.mimetype == "text/plain"
    assert "attachment" in response.headers["Content-Disposition"]
    # Same Game/Turn/Kingdom naming convention as the sibling XK
    # download -- "T0" literally here, since this *is* the turn-0
    # report itself.
    assert 'filename="SEThird_CampaignT0.K1"' in response.headers["Content-Disposition"]
    assert b"PROVINCES" in response.data


def test_turn_zero_download_unknown_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turn0/999/download", follow_redirects=True)

    assert response.status_code == 200
    assert b"Kingdom not found" in response.data


def test_turn_zero_download_xk_serves_a_real_xk_file(tmp_path):
    from ak_engine.parser.xk_world import parse_xk_world
    import pathlib
    import tempfile

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turn0/1/download/xk")

    assert response.status_code == 200
    assert response.mimetype == "application/octet-stream"
    assert "attachment" in response.headers["Content-Disposition"]
    # Game/turn/Kingdom's own naming convention: XK<game>T<turn to
    # process>.K<kingdom id> -- turn-zero's own file is what this
    # Kingdom needs to plan turn 1, so it's labelled T1, not T0.
    assert 'filename="XKThird_CampaignT1.K1"' in response.headers["Content-Disposition"]
    path = pathlib.Path(tempfile.mktemp())
    try:
        path.write_bytes(response.data)
        world = parse_xk_world(path)
    finally:
        path.unlink(missing_ok=True)
    assert world.header.kingdom_id == 1


def test_turn_zero_download_xk_unknown_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turn0/999/download/xk", follow_redirects=True)

    assert response.status_code == 200
    assert b"Kingdom not found" in response.data


def test_turn_zero_reports_do_not_advance_the_turn_number(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    client.get(f"/games/{meta.slug}/turn0/1")
    client.get(f"/games/{meta.slug}/turn0/1/download")

    _, state = open_game(tmp_path, meta.slug)
    assert state.turn_number == 1


_REAL_MOVE_FILE = (Path(__file__).resolve().parents[2] / "AK3__T1.K1").read_bytes()


def _upload_move_file(client, slug, filename, content=_REAL_MOVE_FILE):
    return client.post(
        f"/games/{slug}/turns/upload",
        data={"move_file": (BytesIO(content), filename)},
        content_type="multipart/form-data",
        follow_redirects=True,
    )


def test_turns_hub_before_world_creation_shows_a_message_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/turns")

    assert response.status_code == 200
    assert b"no world yet" in response.data


def test_turns_hub_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/turns", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_turns_hub_shows_not_uploaded_for_every_kingdom(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns")

    assert response.status_code == 200
    assert b"Turn 1" in response.data
    assert b"Not uploaded" in response.data


def test_turns_hub_shows_no_emperor_banner_before_any_election(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns")

    assert response.status_code == 200
    assert b"has been crowned" not in response.data


def test_turns_hub_shows_the_emperor_banner_once_one_is_crowned(tmp_path):
    # 2026-11-18 bug fix, user-confirmed: no more automatic coronation
    # from tax-base dominance alone (the real mechanism is a two-turn
    # request-then-vote cycle this project's own move-file parser can't
    # compose yet -- see turn/emperor_election.py's own Phase 466 note).
    # This test only cares that the banner itself renders once state.
    # emperor_kingdom_id is set, however that happens -- set directly.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    state.emperor_kingdom_id = 1
    save_game(tmp_path, meta.slug, state)

    response = client.get(f"/games/{meta.slug}/turns")

    assert response.status_code == 200
    assert b"has been crowned" in response.data
    assert b"Aldric" in response.data


def test_turns_hub_shows_a_view_link_for_an_uploaded_kingdom(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")

    response = client.get(f"/games/{meta.slug}/turns")

    assert response.status_code == 200
    assert f"/games/{meta.slug}/turns/1/view".encode() in response.data


def test_turns_view_upload_shows_the_saved_move_file_content(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")

    response = client.get(f"/games/{meta.slug}/turns/1/view")

    assert response.status_code == 200
    assert b"AK3__T1.K1" in response.data
    assert b"Uga-Buga Makumb" in response.data
    # Phases shown 1 to 5, the file on disk left as it is.
    assert b"P5 :" in response.data and b"P0 :" not in response.data
    saved = next((tmp_path / meta.slug).rglob("*.K1")).read_text(encoding="utf-8", errors="replace")
    assert "P0 :" in saved and "P5 :" not in saved


def test_turns_view_upload_with_no_saved_file_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/view", follow_redirects=True)

    assert response.status_code == 200
    assert b"No saved move file" in response.data


def test_turns_view_upload_unknown_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/999/view", follow_redirects=True)

    assert response.status_code == 200
    assert b"Kingdom not found" in response.data


def test_turns_view_upload_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/turns/1/view", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def _compose_form(leader_ids, *, action=ActionCode.DEFEND, obj=0, extra=""):
    # 5 phases (P0..P4), the base editor's own fixed PHASE_COUNT, every
    # one Defend by default -- see webapp/moves_compose.py's own
    # docstring for why the base offers no smarter per-action default.
    form = {}
    for leader_id in leader_ids:
        for n in range(5):
            form[f"action_{leader_id}_{n}"] = str(int(action))
            form[f"obj_{leader_id}_{n}"] = str(obj)
            form[f"extra_{leader_id}_{n}"] = extra
            # Defend now has its own dedicated, validated target
            # dropdown (_parse_defend_target()) -- any numeric "x,y"
            # parses fine regardless of whether this particular test's
            # own state registered that exact province (no existence
            # check, same as Move's own _parse_move_target()).
            if action is ActionCode.DEFEND:
                form[f"defend_target_{leader_id}_{n}"] = "1,1"
    return form


def test_turns_compose_shows_the_kings_own_roster(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"Aldric" in response.data
    assert b"King" in response.data


def test_turns_compose_election_section_offers_vote_for_only_when_an_election_was_called(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    page = client.get(f"/games/{meta.slug}/turns/1/compose").get_data(as_text=True)
    assert "Call for vote" in page and "Vote for" in page
    assert "Not available: no election was called last turn." in page  # Vote for locked

    _, state = open_game(tmp_path, meta.slug)
    state.election_pending_turn = state.turn_number + 1
    save_game(tmp_path, meta.slug, state)
    page = client.get(f"/games/{meta.slug}/turns/1/compose").get_data(as_text=True)
    assert "An election was called last turn and is held this turn" in page
    assert "no election was called last turn" not in page


def test_turns_compose_save_rejects_a_ballot_when_no_election_was_called(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    form = _compose_form(roster_ids)
    form["election_vote_for"] = "1"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert b"no election was called last turn" in response.data

def test_turns_compose_action_dropdown_excludes_succ_trail(tmp_path):
    # 2026-11-07 bug fix: ActionCode.SUCC_TRAIL (ordinal 20) is the one
    # ActionCode turn/plan_dispatch.py's own SUPPORTED_ACTIONS frozenset
    # deliberately excludes "by design" -- the compose page used to
    # offer it anyway (`actions=list(ActionCode)`, unfiltered), letting
    # a GM compose and save an order that could then never actually
    # execute.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"Succ Trail" not in response.data


def test_turns_compose_unknown_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/999/compose", follow_redirects=True)

    assert response.status_code == 200
    assert b"Kingdom not found" in response.data


def test_turns_compose_save_produces_a_real_move_file(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    response = client.post(
        f"/games/{meta.slug}/turns/1/compose", data=_compose_form(roster_ids), follow_redirects=True
    )

    assert response.status_code == 200
    # Same Game+Turn+Kingdom naming convention as the XK/SE downloads.
    assert b"AKThird_CampaignT1.K1" in response.data
    assert b"Not uploaded" in response.data  # still true for K2

    saved = (
        game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    )
    assert saved.exists()
    # It really is a valid, real move file -- the parser accepts it.
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    kingdom = parse_k1_moves_file(saved)
    assert kingdom.king_name == "Aldric"
    assert len(kingdom.leaders) == len(kingdom_leaders_for_compose(state, 1))


def test_turns_compose_shows_a_move_destination_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"move_target_" in response.data
    assert b"-- choose a province --" in response.data


def test_turns_compose_save_move_order_encodes_the_real_destination(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file
    from ak_engine.turn.hex_numbering import decode_hex_number

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    target = next(coord for coord in state.provinces if coord != king.location)

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.LMOVE))
    form[f"move_target_{king.leader_id}_0"] = f"{target.x},{target.y}"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    move_phase = king_block.plan.segments[0].phases["P0"]
    assert move_phase.action is ActionCode.LMOVE
    assert decode_hex_number(move_phase.obj, state.board_width) == target
    assert move_phase.extra == []


def test_turns_compose_save_move_order_without_a_destination_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.LMOVE))
    # move_target_<king>_0 deliberately left unset -- "-- choose a province --".

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Move destination" in response.data


def test_turns_compose_shows_a_defend_target_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"defend_target_" in response.data
    assert b"-- choose a province to Defend --" in response.data


def test_turns_compose_save_defend_order_encodes_the_real_target(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file
    from ak_engine.turn.hex_numbering import decode_hex_number

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    target = next(coord for coord in state.provinces if coord != king.location)

    form = _compose_form(roster_ids)
    form[f"defend_target_{king.leader_id}_0"] = f"{target.x},{target.y}"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    defend_phase = king_block.plan.segments[0].phases["P0"]
    assert defend_phase.action is ActionCode.DEFEND
    assert decode_hex_number(defend_phase.obj, state.board_width) == target
    assert defend_phase.extra == [0]


def test_turns_compose_save_defend_order_without_a_target_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"defend_target_{king.leader_id}_0"] = ""  # "-- choose a province to Defend --"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a province to Defend" in response.data


def test_turns_compose_shows_an_explore_no_input_note(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"No input needed" in response.data


def test_turns_compose_save_explore_order_ignores_stray_object_and_extra(tmp_path):
    # Sourced directly from the user (2026-10-26): Explore always
    # targets the leader's own current province, so nothing typed into
    # the generic Object/Extra fields should end up in the real file.
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.EXPLORE))
    form[f"obj_{king.leader_id}_0"] = "999"
    form[f"extra_{king.leader_id}_0"] = "1 2 3"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    explore_phase = king_block.plan.segments[0].phases["P0"]
    assert explore_phase.action is ActionCode.EXPLORE
    assert explore_phase.obj == 0
    assert explore_phase.extra == []


def test_turns_compose_shows_an_aspy_no_input_note(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"spies on whatever province this leader currently occupies" in response.data


def test_turns_compose_save_aspy_order_always_encodes_the_leaders_own_current_province(tmp_path):
    # Sourced directly from the user (2026-11-02): "Sintassi: SP #(numero
    # della provincia in cui si trova eroe o re)" -- unlike Defend/Move,
    # there is no target to choose at all; the real wire obj must still
    # encode this leader's own current province, not 0, and stray
    # generic-field input must be ignored the same way Explore's own is.
    from ak_engine.parser.k1_moves import parse_k1_moves_file
    from ak_engine.turn.hex_numbering import decode_hex_number

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.ASPY))
    form[f"obj_{king.leader_id}_0"] = "999"
    form[f"extra_{king.leader_id}_0"] = "1 2 3"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    aspy_phase = king_block.plan.segments[0].phases["P0"]
    assert aspy_phase.action is ActionCode.ASPY
    assert decode_hex_number(aspy_phase.obj, state.board_width) == king.location
    assert aspy_phase.extra == [0]


def test_turns_compose_shows_a_search_feature_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"search_feature_" in response.data
    assert b"-- choose a feature --" in response.data
    assert b"Encounter Plan" in response.data


def test_turns_compose_shows_a_pending_quest_flag_for_this_leader(tmp_path):
    # Sourced directly from the user (2026-10-27, designing Fulfill):
    # the Search feature dropdown flags a feature this leader already
    # holds a pending deal on (set by a prior turn's successful Talk),
    # since that's the one feature a Fulfill tactic would actually do
    # something on this turn.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    feature_id = next(iter(state.features))
    state.features[feature_id].pending_deal_leader_id = king.leader_id
    save_game(tmp_path, meta.slug, state)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"pending quest for this leader" in response.data


def test_turns_compose_save_search_order_encodes_the_feature_and_ignores_extra(tmp_path):
    # Sourced directly from the user (2026-10-26, their own explicit
    # "telaio"/skeleton request): only the target feature number is
    # composable so far -- the Encounter Plan tactic list isn't yet, so
    # anything typed into the generic Extra field must be ignored.
    from ak_engine.parser.k1_moves import parse_k1_moves_file
    from ak_engine.webapp.moves_compose import EMPTY_SEARCH_EXTRA

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"obj_{king.leader_id}_0"] = "999"
    form[f"extra_{king.leader_id}_0"] = "7 8 9"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    search_phase = king_block.plan.segments[0].phases["P0"]
    assert search_phase.action is ActionCode.SEARCH
    assert search_phase.obj == feature_id
    assert search_phase.extra == EMPTY_SEARCH_EXTRA


def test_turns_compose_save_search_order_without_a_chosen_feature_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    # search_feature_<king>_0 deliberately left unset -- "-- choose a feature --".

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Feature to Search" in response.data


def test_turns_compose_shows_a_recruit_target_and_type_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"recruit_target_" in response.data
    assert b"recruit_target_number_" in response.data  # the hero number box next to the dropdown
    assert b"Garrison (unled)" in response.data
    assert b"recruit_type_" in response.data
    assert b"-- no type --" in response.data


def test_turns_compose_save_recruit_order_encodes_target_and_types(tmp_path):
    from ak_engine.models.army_type import ARMY_TYPE_BY_ORDINAL, ArmyType
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    ordinal_by_type = {army_type: ordinal for ordinal, army_type in ARMY_TYPE_BY_ORDINAL.items()}
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.RECRUIT))
    form[f"recruit_target_{king.leader_id}_0"] = "self"
    form[f"recruit_type_{king.leader_id}_0_0"] = str(ordinal_by_type[ArmyType.BOWMEN])

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    recruit_phase = king_block.plan.segments[0].phases["P0"]
    assert recruit_phase.action is ActionCode.RECRUIT
    assert recruit_phase.obj == king.leader_id
    assert recruit_phase.extra == [0, ordinal_by_type[ArmyType.BOWMEN], -1]


def test_turns_compose_save_recruit_order_with_no_type_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.RECRUIT))
    form[f"recruit_target_{king.leader_id}_0"] = "self"
    # recruit_type_<king>_0_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose at least one army type" in response.data


def test_turns_compose_shows_a_disband_target_dropdown_and_all_option(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"disband_target_" in response.data
    assert b">ALL</option>" in response.data


def test_turns_compose_save_disband_order_encodes_the_target_army(tmp_path):
    from ak_engine.models.game_state import ArmyState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    army_id = state.new_army_id()
    state.add_army(ArmyState(army_id, 1, ArmyType.BOWMEN, Quality.AVERAGE, king.location, commanded_by=king.leader_id))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.DISBAND))
    form[f"disband_target_{king.leader_id}_0_0"] = str(army_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    disband_phase = king_block.plan.segments[0].phases["P0"]
    assert disband_phase.action is ActionCode.DISBAND
    assert disband_phase.obj == 0
    assert disband_phase.extra == [0, army_id, -1]


def test_turns_compose_save_disband_all_encodes_the_sentinel(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file
    from ak_engine.turn.army_list_decode import ALL_ARMIES_SENTINEL
    from ak_engine.webapp.moves_compose import DISBAND_ALL_VALUE

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.DISBAND))
    form[f"disband_target_{king.leader_id}_0_0"] = DISBAND_ALL_VALUE

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    disband_phase = king_block.plan.segments[0].phases["P0"]
    assert disband_phase.extra == [0, ALL_ARMIES_SENTINEL, -1]


def test_turns_compose_save_disband_order_with_no_target_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.DISBAND))
    # disband_target_<king>_0_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose at least one army to Disband" in response.data


def test_turns_compose_shows_a_leave_target_dropdown_and_all_option(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"leave_target_" in response.data
    assert b"Garrison Commander" in response.data
    assert b">ALL</option>" in response.data


def test_turns_compose_save_leave_order_encodes_target_and_army(tmp_path):
    from ak_engine.models.game_state import ArmyState, LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_id = max(state.leaders) + 1
    state.add_leader(LeaderState(other_id, 1, "Other Hero", king.location))
    army_id = state.new_army_id()
    state.add_army(ArmyState(army_id, 1, ArmyType.BOWMEN, Quality.AVERAGE, king.location, commanded_by=king.leader_id))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.LEAVE))
    form[f"leave_target_{king.leader_id}_0"] = str(other_id)
    form[f"leave_army_{king.leader_id}_0_0"] = str(army_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    leave_phase = king_block.plan.segments[0].phases["P0"]
    assert leave_phase.action is ActionCode.LEAVE
    assert leave_phase.obj == 0
    assert leave_phase.extra == [other_id, army_id, -1]


def test_turns_compose_save_leave_all_to_garrison_encodes_the_sentinels(tmp_path):
    from ak_engine.models.army_type import NO_LEADER_SENTINEL
    from ak_engine.parser.k1_moves import parse_k1_moves_file
    from ak_engine.turn.army_list_decode import ALL_ARMIES_SENTINEL
    from ak_engine.webapp.moves_compose import LEAVE_ALL_VALUE, LEAVE_GARRISON_VALUE

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.LEAVE))
    form[f"leave_target_{king.leader_id}_0"] = LEAVE_GARRISON_VALUE
    form[f"leave_army_{king.leader_id}_0_0"] = LEAVE_ALL_VALUE

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    leave_phase = king_block.plan.segments[0].phases["P0"]
    assert leave_phase.extra == [NO_LEADER_SENTINEL, ALL_ARMIES_SENTINEL, -1]


def test_turns_compose_save_leave_order_with_no_target_chosen_shows_an_error(tmp_path):
    from ak_engine.webapp.moves_compose import LEAVE_GARRISON_VALUE

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.LEAVE))
    form[f"leave_target_{king.leader_id}_0"] = LEAVE_GARRISON_VALUE
    # leave_army_<king>_0_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose at least one army to Leave" in response.data


def test_turns_compose_shows_a_pick_up_target_dropdown_and_all_option(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"pick_up_target_" in response.data
    assert b">ALL</option>" in response.data


def test_turns_compose_save_pick_up_order_encodes_the_target_army(tmp_path):
    from ak_engine.models.game_state import ArmyState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    army_id = state.new_army_id()
    state.add_army(ArmyState(army_id, 1, ArmyType.BOWMEN, Quality.AVERAGE, king.location, commanded_by=None))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.PICK_UP))
    form[f"pick_up_target_{king.leader_id}_0_0"] = str(army_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    pick_up_phase = king_block.plan.segments[0].phases["P0"]
    assert pick_up_phase.action is ActionCode.PICK_UP
    assert pick_up_phase.obj == 0
    assert pick_up_phase.extra == [0, army_id, -1]


def test_turns_compose_save_pick_up_all_encodes_the_sentinel(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file
    from ak_engine.turn.army_list_decode import ALL_ARMIES_SENTINEL
    from ak_engine.webapp.moves_compose import PICK_UP_ALL_VALUE

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.PICK_UP))
    form[f"pick_up_target_{king.leader_id}_0_0"] = PICK_UP_ALL_VALUE

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    pick_up_phase = king_block.plan.segments[0].phases["P0"]
    assert pick_up_phase.extra == [0, ALL_ARMIES_SENTINEL, -1]


def test_turns_compose_save_pick_up_order_with_no_target_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.PICK_UP))
    # pick_up_target_<king>_0_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose at least one army to Pick Up" in response.data


def test_turns_compose_shows_a_give_recipient_and_gift_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"trade_recipient_" in response.data
    assert b"trade_gift_" in response.data
    assert b"Gold (type an amount)" in response.data
    assert b">Give (GI)<" in response.data  # the Action dropdown's own relabeling of Trade


def test_turns_compose_save_give_order_encodes_the_item_and_recipient(tmp_path):
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_id = max(state.leaders) + 1
    state.add_leader(LeaderState(other_id, 1, "Other Hero", king.location))
    item = state.add_item(Treasure.WAND_FIREBALL, king.leader_id, charges=3)
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.TRADE))
    form[f"trade_recipient_{king.leader_id}_0"] = str(other_id)
    form[f"trade_gift_{king.leader_id}_0"] = str(item.item_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    trade_phase = king_block.plan.segments[0].phases["P0"]
    assert trade_phase.action is ActionCode.TRADE
    assert trade_phase.obj == item.item_id
    assert trade_phase.extra == [0, other_id]


def test_turns_compose_save_give_gold_order_encodes_the_amount(tmp_path):
    from ak_engine.models.game_state import KingdomState, LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_kingdom_id = max(state.kingdoms) + 1
    other_id = max(state.leaders) + 1
    state.add_kingdom(KingdomState(other_kingdom_id, "Allia", Race.HUMAN, Alignment.GOOD, HexCoord(9, 9)))
    state.add_leader(LeaderState(other_id, other_kingdom_id, "Other King", king.location, is_king=True))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.TRADE))
    form[f"trade_recipient_{king.leader_id}_0"] = str(other_id)
    form[f"trade_gift_{king.leader_id}_0"] = "gold"
    form[f"trade_gold_{king.leader_id}_0"] = "3"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    trade_phase = king_block.plan.segments[0].phases["P0"]
    assert trade_phase.obj == 3
    assert trade_phase.extra == [0, other_id]


def test_turns_compose_save_give_order_with_no_recipient_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.TRADE))
    form[f"trade_gift_{king.leader_id}_0"] = "gold"
    form[f"trade_gold_{king.leader_id}_0"] = "3"
    # trade_recipient_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Give recipient" in response.data


def test_turns_compose_shows_a_practice_ability_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"practice_ability_" in response.data
    assert b"-- choose a Talent --" in response.data


def test_turns_compose_save_practice_order_encodes_the_ability(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.PRACTICE))
    form[f"practice_ability_{king.leader_id}_0"] = str(Ability.SAGE.value)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    practice_phase = king_block.plan.segments[0].phases["P0"]
    assert practice_phase.action is ActionCode.PRACTICE
    assert practice_phase.obj == Ability.SAGE.value
    assert practice_phase.extra == [0]


def test_turns_compose_save_practice_order_with_no_ability_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.PRACTICE))
    # practice_ability_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Talent to Practice" in response.data


def test_turns_compose_shows_a_trail_target_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"trail_target_" in response.data
    assert b"-- choose a Trail target --" in response.data


def test_turns_compose_save_trail_order_encodes_the_target(tmp_path):
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_id = max(state.leaders) + 1
    state.add_leader(LeaderState(other_id, 1, "Other Hero", king.location))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.TRAIL))
    form[f"trail_target_{king.leader_id}_0"] = str(other_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    trail_phase = king_block.plan.segments[0].phases["P0"]
    assert trail_phase.action is ActionCode.TRAIL
    assert trail_phase.obj == other_id
    assert trail_phase.extra == [0]


def test_turns_compose_save_trail_order_with_no_target_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.TRAIL))
    # trail_target_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Trail target" in response.data


def test_turns_compose_shows_a_challenge_target_dropdown_and_tactic_slots(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"challenge_target_" in response.data
    assert b"-- choose a Challenge target --" in response.data
    assert b"challenge_tactic_" in response.data


def test_turns_compose_save_challenge_order_encodes_the_target_and_tactics(tmp_path):
    from ak_engine.models.enums import Maneuver
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_id = max(state.leaders) + 1
    state.add_leader(LeaderState(other_id, 1, "Other Hero", king.location))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CHALLENGE))
    form[f"challenge_target_{king.leader_id}_0"] = str(other_id)
    form[f"challenge_tactic_{king.leader_id}_0_0"] = str(int(Maneuver.MELEE))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    challenge_phase = king_block.plan.segments[0].phases["P0"]
    assert challenge_phase.action is ActionCode.CHALLENGE
    assert challenge_phase.obj == other_id
    assert challenge_phase.extra == [0, int(Maneuver.MELEE), -1]


def test_turns_compose_save_challenge_order_with_no_target_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CHALLENGE))
    # challenge_target_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Challenge target" in response.data


def test_turns_compose_shows_a_pursue_target_dropdown_and_tactic_slots(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"pursue_target_" in response.data
    assert b"-- choose a Pursue target --" in response.data
    assert b"pursue_tactic_" in response.data


def test_turns_compose_save_pursue_order_encodes_the_target_and_tactics(tmp_path):
    from ak_engine.models.enums import Maneuver
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_id = max(state.leaders) + 1
    state.add_leader(LeaderState(other_id, 1, "Faraway Hero", HexCoord(9, 9)))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.PURSUE))
    form[f"pursue_target_{king.leader_id}_0"] = str(other_id)
    form[f"pursue_tactic_{king.leader_id}_0_0"] = str(int(Maneuver.MELEE))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    pursue_phase = king_block.plan.segments[0].phases["P0"]
    assert pursue_phase.action is ActionCode.PURSUE
    assert pursue_phase.obj == other_id
    assert pursue_phase.extra == [0, int(Maneuver.MELEE), -1]


def test_turns_compose_save_pursue_order_with_no_target_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.PURSUE))
    # pursue_target_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Pursue target" in response.data


def test_turns_compose_save_pursue_order_armyless_with_no_encounter_plan_shows_an_error(tmp_path):
    from ak_engine.models.game_state import LeaderState

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_id = max(state.leaders) + 1
    state.add_leader(LeaderState(other_id, 1, "Faraway Hero", HexCoord(9, 9)))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.PURSUE))
    form[f"pursue_target_{king.leader_id}_0"] = str(other_id)
    # No pursue_tactic_* fields at all -- the King here leads no army.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"an armyless Pursue needs an Encounter Plan" in response.data


def test_turns_compose_shows_a_patrol_self_option_in_the_pursue_target_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"Patrol (self)" in response.data


def test_turns_compose_save_patrol_order_encodes_a_self_targeting_pursue(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.PURSUE))
    form[f"pursue_target_{king.leader_id}_0"] = str(king.leader_id)
    form[f"pursue_tactic_{king.leader_id}_0_0"] = str(int(Maneuver.MELEE))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    patrol_phase = king_block.plan.segments[0].phases["P0"]
    assert patrol_phase.action is ActionCode.PURSUE
    assert patrol_phase.obj == king.leader_id


def test_turns_compose_save_patrol_order_is_rejected_when_leading_an_army(tmp_path):
    from ak_engine.models.army_type import ArmyType
    from ak_engine.models.game_state import ArmyState
    from ak_engine.turn.combat import Quality

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    state.add_army(ArmyState(max(state.armies, default=0) + 1, 1, ArmyType.BOWMEN, Quality.AVERAGE, king.location, commanded_by=king.leader_id))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.PURSUE))
    form[f"pursue_target_{king.leader_id}_0"] = str(king.leader_id)
    form[f"pursue_tactic_{king.leader_id}_0_0"] = str(int(Maneuver.MELEE))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"may not be ordered to Patrol" in response.data


_EDITOR_PLACE = re.compile(r'data-load="shown" data-prefix="(\w+)" data-leader-id="(\d+)" data-path="(\d+)" data-start="(\d+)"')


def _page_with_editors(client, slug: str, kingdom_id: int = 1):
    """The compose page together with the editors it asks for when a Hire, a Charm or a Resurrection is chosen."""

    url = f"/games/{slug}/turns/{kingdom_id}/compose"
    page = client.get(url)
    html = page.data.decode()
    parts = [html]
    for prefix, leader, path, start in _EDITOR_PLACE.findall(html):
        query = f"?prefix={prefix}&leader_id={leader}&path={path}&start={start}"
        parts.append(client.get(f"{url}/nested_editor{query}").data.decode())
    return SimpleNamespace(status_code=page.status_code, data="".join(parts).encode())


def test_turns_compose_shows_a_hire_target_dropdown_and_nested_plan_editor(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = _page_with_editors(client, meta.slug)

    assert response.status_code == 200
    assert b"hire_target_" in response.data
    assert b"-- choose a Hero to Hire --" in response.data
    assert b"hire_gold_" in response.data
    assert b"hire_nested_action_" in response.data


def test_turns_compose_save_hire_order_encodes_the_target_gold_and_nested_plan(tmp_path):
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    hero_id = max(state.leaders) + 1
    state.add_leader(LeaderState(hero_id, None, "Free Hero", king.location))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.HIRE))
    form[f"hire_target_{king.leader_id}_0"] = str(hero_id)
    form[f"hire_gold_{king.leader_id}_0"] = "3"
    form[f"hire_nested_action_{king.leader_id}_0_1"] = str(int(ActionCode.WAIT))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    hire_phase = king_block.plan.segments[0].phases["P0"]
    assert hire_phase.action is ActionCode.HIRE
    assert hire_phase.obj == hero_id
    assert hire_phase.extra == [3]
    assert hire_phase.nested_plan is not None
    assert hire_phase.nested_plan.leader_id == hero_id
    assert hire_phase.nested_plan.segments[0].phases["P1"].action is ActionCode.WAIT


def test_turns_compose_a_row_left_empty_between_two_orders_of_a_hired_hero_is_a_wait(tmp_path):
    # User report 2026-12-23: orders in two phases with an empty one between them refused the whole Kingdom's save
    # ("segment is missing phase 'P2'"), though the page says an empty row means no order. Same one level further down.
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    y_id = max(state.leaders) + 1
    z_id = y_id + 1
    state.add_leader(LeaderState(y_id, None, "Hero Y", king.location))
    state.add_leader(LeaderState(z_id, None, "Hero Z", king.location))
    save_game(tmp_path, meta.slug, state)

    k = king.leader_id
    form = _compose_form([leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)])
    form[f"action_{k}_0"] = str(int(ActionCode.HIRE))
    form[f"hire_target_{k}_0"] = str(y_id)
    form[f"hire_gold_{k}_0"] = "2"
    form[f"hire_nested_action_{k}_0_1"] = str(int(ActionCode.HIRE))
    form[f"hire_nested_hire_target_{k}_0_1"] = str(z_id)
    form[f"hire_nested_hire_gold_{k}_0_1"] = "3"
    form[f"hire_nested_hire_nested_action_{k}_0_1_2"] = str(int(ActionCode.EXPLORE))
    form[f"hire_nested_hire_nested_action_{k}_0_1_4"] = str(int(ActionCode.EXPLORE))
    form[f"hire_nested_action_{k}_0_3"] = str(int(ActionCode.EXPLORE))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, headers={"X-Requested-With": "fetch"})

    assert response.status_code == 200, response.get_json()
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    block = next(leader for leader in parse_k1_moves_file(saved).leaders if leader.leader_id == k)
    y_phases = block.plan.segments[0].phases["P0"].nested_plan.segments[0].phases
    assert {label: phase.action for label, phase in y_phases.items()} == {
        "P1": ActionCode.HIRE, "P2": ActionCode.WAIT, "P3": ActionCode.EXPLORE,
    }
    z_phases = y_phases["P1"].nested_plan.segments[0].phases
    assert {label: phase.action for label, phase in z_phases.items()} == {
        "P2": ActionCode.EXPLORE, "P3": ActionCode.WAIT, "P4": ActionCode.EXPLORE,
    }


def test_turns_compose_save_hire_order_with_no_target_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.HIRE))
    # hire_target_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Hero to Hire" in response.data


def test_turns_compose_shows_a_fire_target_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"fire_target_" in response.data
    assert b"-- choose a Hero to Fire --" in response.data


def test_turns_compose_save_fire_order_encodes_the_target(tmp_path):
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    hero_id = max(state.leaders) + 1
    state.add_leader(LeaderState(hero_id, 1, "Employed Hero", king.location))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.FIRE))
    form[f"fire_target_{king.leader_id}_0"] = str(hero_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    fire_phase = king_block.plan.segments[0].phases["P0"]
    assert fire_phase.action is ActionCode.FIRE
    assert fire_phase.obj == hero_id
    assert fire_phase.extra == []


def test_turns_compose_save_fire_order_with_no_target_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.FIRE))
    # fire_target_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Hero to Fire" in response.data


def test_turns_compose_shows_a_top_level_cast_spell_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = _page_with_editors(client, meta.slug)

    assert response.status_code == 200
    assert b"cast_spell_" in response.data
    assert b"-- choose a spell to Cast --" in response.data
    assert b"cast_resurrection_target_" in response.data
    assert b"cast_nested_action_" in response.data


def test_turns_compose_save_cast_resurrection_order_encodes_the_target_and_nested_plan(tmp_path):
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    dead_id = max(state.leaders) + 1
    state.dead_leaders[dead_id] = LeaderState(dead_id, 1, "Dead Hero", king.location)
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CAST))
    form[f"cast_spell_{king.leader_id}_0"] = str(int(Spell.RESURRECTION))
    form[f"cast_resurrection_target_{king.leader_id}_0"] = str(dead_id)
    form[f"cast_nested_action_{king.leader_id}_0_1"] = str(int(ActionCode.WAIT))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    cast_phase = king_block.plan.segments[0].phases["P0"]
    assert cast_phase.action is ActionCode.CAST
    assert cast_phase.obj == int(Spell.RESURRECTION)
    assert cast_phase.extra == [dead_id]
    assert cast_phase.nested_plan is not None
    assert cast_phase.nested_plan.leader_id == dead_id
    assert cast_phase.nested_plan.segments[0].phases["P1"].action is ActionCode.WAIT


def test_turns_compose_shows_a_rich_nested_plan_table_with_hero_scoped_fields_empty(tmp_path):
    # 2026-11-02: the nested-plan editor now reuses the same per-Action
    # special cells every top-level phase gets, not just the plain
    # generic Object/Extra fields -- leader-scoped dropdowns start
    # empty (populated client-side; see the compose/hero_options route)
    # while the Action dropdown and triggering target field are real.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)

    response = _page_with_editors(client, meta.slug)

    assert response.status_code == 200
    html = response.data.decode()
    assert f'class="compose-nested-trigger" name="hire_target_{king.leader_id}_0"' in html
    assert f'name="hire_nested_move_target_{king.leader_id}_0_1"' in html
    assert f'class="compose-nested-hero-field" data-hero-field="search_feature" name="hire_nested_search_feature_{king.leader_id}_0_1"' in html
    # The leader-scoped select itself must start with no real options
    # (only its own placeholder) -- the hero isn't known at render time.
    recruit_target_start = html.index(f'data-hero-field="recruit_target" name="hire_nested_recruit_target_{king.leader_id}_0_1"')
    recruit_target_html = html[recruit_target_start : html.index("</select>", recruit_target_start)]
    assert recruit_target_html.count("<option") == 1


def test_turns_compose_hero_options_route_feeds_the_nested_plans_own_dropdowns(tmp_path):
    from ak_engine.models.game_state import LeaderState
    from ak_engine.models.treasure import Treasure

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_id = max(state.leaders) + 1
    state.add_leader(LeaderState(other_id, 1, "Other Hero", king.location))
    item = state.add_item(Treasure.WAND_BLESS, other_id, charges=1)
    save_game(tmp_path, meta.slug, state)

    response = client.get(f"/games/{meta.slug}/turns/1/compose/hero_options?hero_id={other_id}")

    assert response.status_code == 200
    bundle = response.get_json()
    assert str(item.item_id) in {value for value, _label in bundle["use_mi_item"]}


def test_turns_compose_save_hire_nested_plan_with_a_full_move_order(tmp_path):
    # End-to-end: the GM picks a Hero to Hire, then (as the real page's
    # own JS would have populated after a fetch to compose/hero_options)
    # fills in that newly-hired Hero's own P1 as a real Move order,
    # through the rich nested field names the macro now emits.
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file
    from ak_engine.turn.hex_numbering import decode_hex_number

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    free_hero_id = max(state.leaders) + 1
    state.add_leader(LeaderState(free_hero_id, None, "Free Hero", king.location))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    target = next(coord for coord in state.provinces if coord != king.location)

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.HIRE))
    form[f"hire_target_{king.leader_id}_0"] = str(free_hero_id)
    form[f"hire_gold_{king.leader_id}_0"] = "2"
    form[f"hire_nested_action_{king.leader_id}_0_1"] = str(int(ActionCode.LMOVE))
    form[f"hire_nested_move_target_{king.leader_id}_0_1"] = f"{target.x},{target.y}"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    hire_phase = king_block.plan.segments[0].phases["P0"]
    nested_move_phase = hire_phase.nested_plan.segments[0].phases["P1"]
    assert nested_move_phase.action is ActionCode.LMOVE
    assert decode_hex_number(nested_move_phase.obj, state.board_width) == target


def test_turns_compose_save_cast_order_with_no_spell_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CAST))
    # cast_spell_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a spell to Cast" in response.data


def test_turns_compose_shows_a_charm_target_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"cast_charm_target_" in response.data


def test_turns_compose_save_cast_charm_order_can_poach_a_foreign_kingdoms_hero(tmp_path):
    from ak_engine.models.alignment import Alignment
    from ak_engine.models.game_state import KingdomState, LeaderState
    from ak_engine.models.map import HexCoord
    from ak_engine.models.race import Race
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_kingdom_id = max(state.kingdoms) + 1
    other_id = max(state.leaders) + 1
    state.add_kingdom(KingdomState(other_kingdom_id, "Allia", Race.HUMAN, Alignment.GOOD, HexCoord(9, 9)))
    state.add_leader(LeaderState(other_id, other_kingdom_id, "Foreign Hero", king.location))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CAST))
    form[f"cast_spell_{king.leader_id}_0"] = str(int(Spell.CHARM))
    form[f"cast_charm_target_{king.leader_id}_0"] = str(other_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    cast_phase = king_block.plan.segments[0].phases["P0"]
    assert cast_phase.action is ActionCode.CAST
    assert cast_phase.obj == int(Spell.CHARM)
    assert cast_phase.extra == [other_id]


def test_turns_compose_save_cast_charm_order_with_no_target_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CAST))
    form[f"cast_spell_{king.leader_id}_0"] = str(int(Spell.CHARM))
    # cast_charm_target_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Charm target" in response.data


def test_turns_compose_shows_a_kill_enemy_target_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"cast_kill_enemy_target_" in response.data


def test_turns_compose_save_cast_kill_enemy_order_can_target_a_foreign_kingdoms_hero(tmp_path):
    from ak_engine.models.alignment import Alignment
    from ak_engine.models.game_state import KingdomState, LeaderState
    from ak_engine.models.map import HexCoord
    from ak_engine.models.race import Race
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_kingdom_id = max(state.kingdoms) + 1
    other_id = max(state.leaders) + 1
    state.add_kingdom(KingdomState(other_kingdom_id, "Allia", Race.HUMAN, Alignment.GOOD, HexCoord(9, 9)))
    state.add_leader(LeaderState(other_id, other_kingdom_id, "Foreign Hero", king.location))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CAST))
    form[f"cast_spell_{king.leader_id}_0"] = str(int(Spell.KILL_ENEMY))
    form[f"cast_kill_enemy_target_{king.leader_id}_0"] = str(other_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    cast_phase = king_block.plan.segments[0].phases["P0"]
    assert cast_phase.action is ActionCode.CAST
    assert cast_phase.obj == int(Spell.KILL_ENEMY)
    assert cast_phase.extra == [other_id]


def test_turns_compose_save_cast_kill_enemy_order_with_no_target_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CAST))
    form[f"cast_spell_{king.leader_id}_0"] = str(int(Spell.KILL_ENEMY))
    # cast_kill_enemy_target_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Kill Enemy target" in response.data


def test_turns_compose_hero_options_returns_a_hero_scoped_bundle(tmp_path):
    from ak_engine.models.treasure import Treasure

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    item = state.add_item(Treasure.WAND_BLESS, king.leader_id, charges=2)
    save_game(tmp_path, meta.slug, state)

    response = client.get(f"/games/{meta.slug}/turns/1/compose/hero_options?hero_id={king.leader_id}")

    assert response.status_code == 200
    bundle = response.get_json()
    assert str(item.item_id) in {value for value, _label in bundle["use_mi_item"]}
    assert "search_feature" in bundle
    assert "is_undead_king" in bundle


def test_turns_compose_hero_options_requires_a_hero_id(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose/hero_options")

    assert response.status_code == 400


def test_turns_compose_shows_a_use_mi_item_dropdown(tmp_path):
    from ak_engine.models.treasure import Treasure

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    wand = state.add_item(Treasure.WAND_BLESS, king.leader_id, charges=2)
    book = state.add_item(Treasure.BOOK_MELEE, king.leader_id)
    save_game(tmp_path, meta.slug, state)

    response = _page_with_editors(client, meta.slug)

    assert response.status_code == 200
    assert f'name="use_mi_item_{king.leader_id}_0"'.encode() in response.data
    assert f'value="{wand.item_id}" data-spell="{int(Spell.BLESS)}"'.encode() in response.data
    assert f'value="{book.item_id}" data-spell=""'.encode() in response.data
    assert b"use_mi_province_target_" in response.data
    assert b"use_mi_nested_action_" in response.data


def test_turns_compose_save_use_mi_wand_order_encodes_the_province_target(tmp_path):
    from ak_engine.models.treasure import Treasure
    from ak_engine.parser.k1_moves import parse_k1_moves_file
    from ak_engine.turn.hex_numbering import decode_hex_number

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    wand = state.add_item(Treasure.WAND_BLESS, king.leader_id, charges=2)
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.USE_MI))
    form[f"use_mi_item_{king.leader_id}_0"] = str(wand.item_id)
    form[f"use_mi_province_target_{king.leader_id}_0"] = f"{king.location.x},{king.location.y}"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    use_mi_phase = king_block.plan.segments[0].phases["P0"]
    assert use_mi_phase.action is ActionCode.USE_MI
    assert use_mi_phase.obj == wand.item_id
    assert decode_hex_number(use_mi_phase.extra[0], state.board_width) == king.location


def test_turns_compose_save_use_mi_book_order_carries_no_target(tmp_path):
    from ak_engine.models.treasure import Treasure
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    book = state.add_item(Treasure.BOOK_MELEE, king.leader_id)
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.USE_MI))
    form[f"use_mi_item_{king.leader_id}_0"] = str(book.item_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    use_mi_phase = king_block.plan.segments[0].phases["P0"]
    assert use_mi_phase.action is ActionCode.USE_MI
    assert use_mi_phase.obj == book.item_id
    assert use_mi_phase.extra == []


def test_turns_compose_save_use_mi_order_with_no_item_chosen_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.USE_MI))
    # use_mi_item_<king>_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose a Magic Item to Use" in response.data


def test_turns_compose_shows_encounter_plan_tactic_slots(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"compose-tactic-slot" in response.data
    assert b"-- no tactic --" in response.data


def test_turns_compose_save_talk_as_the_first_tactic(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.TALK))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    search_phase = king_block.plan.segments[0].phases["P0"]
    assert search_phase.extra == [0, int(Maneuver.TALK), -1]


def test_turns_compose_save_talk_after_another_tactic_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.MELEE))
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.TALK))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"first tactic" in response.data


def test_turns_compose_save_talk_and_fulfill_together_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.TALK))
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.FULFILL))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"Talk and Fulfill" in response.data


def test_turns_compose_shows_a_say_text_field(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"compose-tactic-say-cell" in response.data
    assert b"tactic_say_" in response.data


def test_turns_compose_save_say_tactic_text_round_trips(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.SAY))
    form[f"tactic_say_{king.leader_id}_0_0"] = "Eccoti un bell'hot dog, muso gelato!"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    search_phase = king_block.plan.segments[0].phases["P0"]
    assert search_phase.extra == [0, int(Maneuver.SAY), "Eccoti un bell'hot dog, muso gelato!", -1]


def test_turns_compose_save_say_tactic_without_text_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.SAY))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"Say&#39;s own text" in response.data or b"Say's own text" in response.data


def test_turns_compose_save_say_tactic_over_160_characters_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.SAY))
    form[f"tactic_say_{king.leader_id}_0_0"] = "x" * 161

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"160 characters or fewer" in response.data


def test_turns_compose_save_say_then_another_tactic_then_full_turn_processes_cleanly(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.SAY))
    form[f"tactic_say_{king.leader_id}_0_0"] = "Take that!"
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.MELEE))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"error-banner" not in response.data
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    assert saved.exists()


def test_turns_compose_offers_give_in_the_search_tactic_dropdown(tmp_path):
    # 2026-11-14 correction (user-confirmed): Give used to be excluded
    # from Search's own tactic dropdown on the (stale) claim that it's
    # real only after Challenge/Pursue -- it's real after Search too,
    # same as Talk/Steal, just never in a leader's own standing Special
    # Encounter Plan (see tactic_options()'s own docstring).
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    html = response.data.decode()
    search_cell_start = html.index(f'data-action="{int(ActionCode.SEARCH)}"')
    recruit_cell_start = html.index(f'data-action="{int(ActionCode.RECRUIT)}"', search_cell_start)
    search_cell_html = html[search_cell_start:recruit_cell_start]
    # Maneuver.GIVE (5) happens to share its raw ordinal with
    # ActionCode.HIRE, which *does* legitimately appear in the Action
    # dropdown's own `value="5"` option -- matching the value *and*
    # label together is what actually pins this down to a tactic
    # dropdown's own Give option.
    assert f'value="{int(Maneuver.GIVE)}">Give<' in search_cell_html


def test_turns_compose_offers_give_in_the_challenge_tactic_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    html = response.data.decode()
    challenge_cell_start = html.index(f'data-action="{int(ActionCode.CHALLENGE)}"')
    object_cell_start = html.index('name="obj_', challenge_cell_start)
    challenge_cell_html = html[challenge_cell_start:object_cell_start]
    assert f'value="{int(Maneuver.GIVE)}">Give<' in challenge_cell_html


def test_turns_compose_save_give_tactic_in_search_succeeds(tmp_path):
    # 2026-11-14 correction (user-confirmed): this used to assert an
    # error here -- Give is real in a Search Encounter Plan now, same
    # as Talk/Steal (never in the passive Special Encounter Plan).
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    item = state.add_item(Treasure.ABILITY_MELEE, king.leader_id)
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.GIVE))
    form[f"tactic_give_item_{king.leader_id}_0_0"] = str(item.item_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"error-banner" not in response.data
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    search_phase = king_block.plan.segments[0].phases["P0"]
    assert search_phase.extra == [0, int(Maneuver.GIVE), item.item_id, -1]


def test_turns_compose_shows_a_give_item_dropdown_in_the_challenge_and_pursue_tables(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    item = state.add_item(Treasure.ABILITY_MELEE, king.leader_id)
    save_game(tmp_path, meta.slug, state)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"compose-tactic-give-cell" in response.data
    assert f'name="challenge_tactic_give_item_{king.leader_id}_0_0"'.encode() in response.data
    assert f'name="pursue_tactic_give_item_{king.leader_id}_0_0"'.encode() in response.data
    assert f'value="{item.item_id}"'.encode() in response.data


def test_turns_compose_save_challenge_order_giving_two_items_in_one_plan(tmp_path):
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_id = max(state.leaders) + 1
    state.add_leader(LeaderState(other_id, 1, "Other Hero", king.location))
    first_item = state.add_item(Treasure.ABILITY_MELEE, king.leader_id)
    second_item = state.add_item(Treasure.WAND_FIREBALL, king.leader_id, charges=1)
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CHALLENGE))
    form[f"challenge_target_{king.leader_id}_0"] = str(other_id)
    form[f"challenge_tactic_{king.leader_id}_0_0"] = str(int(Maneuver.GIVE))
    form[f"challenge_tactic_give_item_{king.leader_id}_0_0"] = str(first_item.item_id)
    form[f"challenge_tactic_{king.leader_id}_0_1"] = str(int(Maneuver.GIVE))
    form[f"challenge_tactic_give_item_{king.leader_id}_0_1"] = str(second_item.item_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    challenge_phase = king_block.plan.segments[0].phases["P0"]
    assert challenge_phase.extra == [
        0,
        int(Maneuver.GIVE),
        first_item.item_id,
        int(Maneuver.GIVE),
        second_item.item_id,
        -1,
    ]


def test_turns_compose_save_give_tactic_without_a_chosen_item_shows_an_error(tmp_path):
    from ak_engine.models.game_state import LeaderState

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_id = max(state.leaders) + 1
    state.add_leader(LeaderState(other_id, 1, "Other Hero", king.location))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CHALLENGE))
    form[f"challenge_target_{king.leader_id}_0"] = str(other_id)
    form[f"challenge_tactic_{king.leader_id}_0_0"] = str(int(Maneuver.GIVE))
    # challenge_tactic_give_item_<king>_0_0 deliberately left unset.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose an item to Give" in response.data


def test_turns_compose_does_not_offer_beg_in_the_tactic_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    # Maneuver.BEG (11) happens to share its raw ordinal with
    # ActionCode.CHALLENGE, which *does* legitimately appear in the
    # Action dropdown's own `value="11"` option -- matching the value
    # *and* label together pins this down to the tactic dropdown's own
    # (now-absent) Beg option.
    assert f'value="{int(Maneuver.BEG)}">Beg<'.encode() not in response.data


def test_turns_compose_save_beg_tactic_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.BEG))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"Beg isn&#39;t a real Encounter Plan tactic" in response.data


def test_turns_compose_save_steal_as_the_first_tactic(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.STEAL))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    search_phase = king_block.plan.segments[0].phases["P0"]
    assert search_phase.extra == [0, int(Maneuver.STEAL), -1]


def test_turns_compose_save_steal_after_cast_invisibility(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.CAST))
    form[f"tactic_spell_{king.leader_id}_0_0"] = str(int(Spell.INVISIBILITY))
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.STEAL))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    search_phase = king_block.plan.segments[0].phases["P0"]
    assert search_phase.extra == [0, int(Maneuver.CAST), int(Spell.INVISIBILITY), int(Maneuver.STEAL), -1]


def test_turns_compose_save_steal_without_invisibility_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.MELEE))
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.STEAL))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"Steal can only be the first tactic" in response.data


def test_turns_compose_save_steal_and_talk_together_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.TALK))
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.CAST))
    form[f"tactic_spell_{king.leader_id}_0_1"] = str(int(Spell.INVISIBILITY))
    form[f"tactic_{king.leader_id}_0_2"] = str(int(Maneuver.STEAL))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"Talk and Steal can&#39;t be used together" in response.data


def test_turns_compose_save_steal_then_aggressive_tactic_processes_cleanly(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.STEAL))
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.MELEE))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"error-banner" not in response.data
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    assert saved.exists()


def test_turns_compose_save_flee_once_processes_cleanly(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.MELEE))
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.FLEE))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    search_phase = king_block.plan.segments[0].phases["P0"]
    assert search_phase.extra == [0, int(Maneuver.MELEE), int(Maneuver.FLEE), -1]


def test_turns_compose_save_flee_twice_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.FLEE))
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.MELEE))
    form[f"tactic_{king.leader_id}_0_2"] = str(int(Maneuver.FLEE))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"Flee can only be used once in the same Encounter Plan" in response.data


def test_turns_compose_shows_fire_arrow_not_shoot_in_the_tactic_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert f'value="{int(Maneuver.SHOOT)}">Fire Arrow<'.encode() in response.data


def test_turns_compose_save_shoot_twice_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.SHOOT))
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.MELEE))
    form[f"tactic_{king.leader_id}_0_2"] = str(int(Maneuver.SHOOT))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"Fire Arrow can only be used once in the same Encounter Plan" in response.data


def test_turns_compose_save_double_scout_processes_cleanly(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.MELEE))
    form[f"tactic_{king.leader_id}_0_1"] = str(int(Maneuver.SCOUT))
    form[f"tactic_{king.leader_id}_0_2"] = str(int(Maneuver.SCOUT))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"error-banner" not in response.data
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    search_phase = king_block.plan.segments[0].phases["P0"]
    assert search_phase.extra == [0, int(Maneuver.MELEE), int(Maneuver.SCOUT), int(Maneuver.SCOUT), -1]


def test_turns_compose_shows_a_cast_spell_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"compose-tactic-cast-cell" in response.data
    assert b"tactic_spell_" in response.data
    assert b"Gate Angel" in response.data


def test_turns_compose_save_cast_an_encounter_plan_spell(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    # 2026-11-14: Gate Angel is one of the 6 skill-gated secret spells now --
    # known only to the holder of its special ability.
    king.skills.set_pair_for_ability(Ability.WHITE, 5, 5)
    learn_secret_spells(king)
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.CAST))
    form[f"tactic_spell_{king.leader_id}_0_0"] = str(int(Spell.GATE_ANGEL))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    search_phase = king_block.plan.segments[0].phases["P0"]
    assert search_phase.extra == [0, int(Maneuver.CAST), int(Spell.GATE_ANGEL), -1]


def test_turns_compose_save_cast_an_action_only_spell_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.CAST))
    form[f"tactic_spell_{king.leader_id}_0_0"] = str(int(Spell.RESURRECTION))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"can&#39;t be cast in an Encounter Plan" in response.data


def test_turns_compose_shows_a_use_item_dropdown(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    item = state.add_item(Treasure.WAND_FIREBALL, king.leader_id, charges=3)
    save_game(tmp_path, meta.slug, state)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"compose-tactic-use-mi-cell" in response.data
    assert f'value="{item.item_id}"'.encode() in response.data


def test_turns_compose_save_use_item_a_usable_wand(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    item = state.add_item(Treasure.WAND_FIREBALL, king.leader_id, charges=3)
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.USE_MI))
    form[f"tactic_item_{king.leader_id}_0_0"] = str(item.item_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    search_phase = king_block.plan.segments[0].phases["P0"]
    assert search_phase.extra == [0, int(Maneuver.USE_MI), item.item_id, -1]


def test_turns_compose_save_use_item_not_owned_by_this_leader_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    other_leader_id = next(leader_id for leader_id in state.leaders if leader_id != king.leader_id)
    item = state.add_item(Treasure.WAND_FIREBALL, other_leader_id, charges=3)
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    feature_id = next(iter(state.features))

    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.SEARCH))
    form[f"search_feature_{king.leader_id}_0"] = str(feature_id)
    form[f"tactic_{king.leader_id}_0_0"] = str(int(Maneuver.USE_MI))
    form[f"tactic_item_{king.leader_id}_0_0"] = str(item.item_id)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"choose an item to Use" in response.data


def test_turns_compose_table_headers_include_defend_and_pursue_columns(tmp_path):
    # Bug fix: Defend's and Pursue's own <td> cells were added to all 4
    # per-phase tables (the main one plus the three nested-plan ones)
    # without ever adding matching <th> headers, so every column from
    # Move Destination onward rendered shifted left of its real header.
    import re

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = _page_with_editors(client, meta.slug)

    assert response.status_code == 200
    html = response.data.decode()
    header_rows = [row for row in re.findall(r"<thead>.*?</thead>", html, re.DOTALL) if "Phase</th>" in row]
    assert len(header_rows) >= 4  # the main per-action table plus Hire's/Cast's/Use_MI's own nested ones, per leader
    for header_row in header_rows:
        assert "<th>Defend</th>" in header_row
        assert "<th>Pursue</th>" in header_row
        assert header_row.index("<th>Defend</th>") < header_row.index("<th>Move Destination</th>")
        assert header_row.index("<th>Challenge</th>") < header_row.index("<th>Pursue</th>") < header_row.index("<th>Hire</th>")


def test_turns_compose_shows_a_special_encounter_plan_table_for_each_leader(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)

    response = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert response.status_code == 200
    assert b"Special Encounter Plan" in response.data
    assert f'name="sep_tactic_{king.leader_id}_0_0"'.encode() in response.data
    assert b"sep_tactic_give_item_" in response.data


def test_turns_compose_save_without_touching_special_encounter_plan_writes_no_plan(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file
    from ak_engine.webapp.moves_compose import DEFAULT_SP

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    # No sep_tactic_* fields touched at all -- same shape a real browser
    # submits for a table nobody interacted with.

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    assert king_block.plan.segments[0].sp == DEFAULT_SP


def test_turns_compose_shows_the_standing_special_encounter_plan_but_not_over_modify(tmp_path):
    from ak_engine.turn.search_decode import SearchTactic

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    # Longer than the rows the table comes with: all of it is shown.
    king.special_encounter_plan = (SearchTactic(Maneuver.SAY, say_text="Yield!"),) + (SearchTactic(Maneuver.MELEE),) * 6
    save_game(tmp_path, meta.slug, state)
    melee = f'<option value="{int(Maneuver.MELEE)}" selected>'

    page = client.get(f"/games/{meta.slug}/turns/1/compose").data.decode()

    assert page.count(melee) == 6
    assert 'value="Yield!"' in page
    assert f'name="sep_tactic_{king.leader_id}_0_6"' in page

    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    client.post(f"/games/{meta.slug}/turns/1/compose", data=_compose_form(roster_ids), follow_redirects=True)
    modify = client.get(f"/games/{meta.slug}/turns/1/compose?modify=1").data.decode()

    assert melee not in modify  # the saved (empty) table is what "Modify" puts back


def test_turns_compose_save_a_composed_special_encounter_plan(tmp_path):
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    form = _compose_form(roster_ids)
    form[f"sep_tactic_{king.leader_id}_0_0"] = str(int(Maneuver.FLEE))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == king.leader_id)
    assert king_block.plan.segments[0].sp == (int(Maneuver.FLEE), -1)


def test_turns_compose_save_rejects_an_invalid_action(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = "999"  # not a real ActionCode ordinal

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"not a valid Action" in response.data


def test_turns_compose_save_rejects_a_non_numeric_object(tmp_path):
    # WAIT, not Defend -- Defend now has its own dedicated, validated
    # target field (_parse_defend_target()), no longer a generic
    # fallback reading the plain obj_<leader>_<n> field.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    form = _compose_form(roster_ids, action=ActionCode.WAIT)
    form[f"obj_{king.leader_id}_0"] = "not-a-number"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    assert b"whole number" in response.data


def test_turns_compose_save_then_full_turn_processes_cleanly(tmp_path):
    # The real end-to-end proof this base editor is meant to deliver:
    # a composed move file is indistinguishable from an uploaded one to
    # the rest of the pipeline -- composing moves for both Kingdoms and
    # processing the turn must work exactly like two real uploads would.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)

    for kingdom_id in (1, 2):
        roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, kingdom_id)]
        response = client.post(
            f"/games/{meta.slug}/turns/{kingdom_id}/compose",
            data=_compose_form(roster_ids),
            follow_redirects=True,
        )
        assert response.status_code == 200

    response = client.post(f"/games/{meta.slug}/turns/process", follow_redirects=True)

    assert response.status_code == 200
    assert b"Aldric" in response.data
    assert b"Elara" in response.data
    _, processed_state = open_game(tmp_path, meta.slug)
    assert processed_state.turn_number == 2

    report_response = client.get(f"/games/{meta.slug}/turns/1/report/1")
    assert b"PROVINCES" in report_response.data


def test_upload_move_file_shows_it_as_uploaded(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = _upload_move_file(client, meta.slug, "AK3__T1.K1")

    assert response.status_code == 200
    assert b"AK3__T1.K1" in response.data
    assert b"Not uploaded" in response.data  # still true for the other Kingdom (K2)


def test_upload_move_file_with_no_file_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/turns/upload", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Please choose a move file" in response.data


def test_upload_invalid_move_file_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = _upload_move_file(client, meta.slug, "garbage.K1", content=b"not a real move file")

    assert response.status_code == 200
    assert b"not a valid move file" in response.data


def test_upload_move_file_for_an_unknown_kingdom_shows_an_error_and_does_not_affect_real_kingdoms(tmp_path):
    # A copy of a real sample renamed to an unrelated .K99 parses cleanly
    # on its own (confirmed) -- without a Kingdom-membership check, it
    # would be accepted and, on processing, sync_leaders_from_kingdom()
    # would reassign a real leader's kingdom_id to the nonexistent #99.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)  # Kingdoms 1 (Aldric) and 2 (Elara) only

    response = _upload_move_file(client, meta.slug, "AK3__T1.K99")

    assert response.status_code == 200
    assert b"not a valid move file" in response.data
    # Neither real Kingdom shows an upload -- the bad file was rejected
    # outright, not silently attributed to one of them.
    assert response.data.count(b"Not uploaded") == 2


def test_remove_uploaded_move_file_removes_it(tmp_path):
    # The upload form's own instructional text also mentions "AK3__T1.K1"
    # as an example filename, so check the upload-status count instead of
    # the filename's bare absence.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")

    response = client.post(f"/games/{meta.slug}/turns/1/remove", follow_redirects=True)

    assert response.status_code == 200
    assert response.data.count(b"Not uploaded") == 2


def test_turns_upload_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = _upload_move_file(client, "does-not-exist", "AK3__T1.K1")

    assert response.status_code == 200
    assert b"Game not found" in response.data


_GW_WORLD_FIXTURE = Path(__file__).parent / "fixtures" / "world" / "G3" / "GW3__T1"


def test_turns_sync_world_leaders_updates_matched_leaders(tmp_path):
    # Phase 1193: the real call site turn/kingdom_bridge.py
    # sync_leaders_from_gw_world() previously had none of. "Bradipo I"
    # is a real King name in the GW3__T1 fixture (also used directly in
    # tests/test_kingdom_bridge.py) -- this project's own seeded test
    # world never produces that exact name, so a leader matching it has
    # to be added by hand to exercise a real, successful match here.
    from ak_engine.models.game_state import LeaderState

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    state.add_leader(LeaderState(100, kingdom_id=1, name="Bradipo I", location=state.leaders[1].location))
    save_game(tmp_path, meta.slug, state)

    response = client.post(
        f"/games/{meta.slug}/turns/sync-world-leaders",
        data={"world_file": (BytesIO(_GW_WORLD_FIXTURE.read_bytes()), "GW3__T1")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Synced" in response.data
    _, state = open_game(tmp_path, meta.slug)
    bradipo = state.leaders[100]
    assert bradipo.race is not None
    assert bradipo.alignment is not None
    assert bradipo.skills is not None


def test_turns_sync_world_leaders_with_no_file_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/turns/sync-world-leaders",
        data={},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Please choose a world file" in response.data


def test_turns_sync_world_leaders_with_unrecognizable_content_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/turns/sync-world-leaders",
        data={"world_file": (BytesIO(b"not a real world file at all"), "garbage.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"no recognizable King/Hero records" in response.data


def test_turns_sync_world_leaders_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/turns/sync-world-leaders",
        data={"world_file": (BytesIO(_GW_WORLD_FIXTURE.read_bytes()), "GW3__T1")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_process_turn_advances_state_and_redirects_to_the_report(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")

    response = client.post(f"/games/{meta.slug}/turns/process", follow_redirects=True)

    assert response.status_code == 200
    assert b"Turn 1 Reports" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.turn_number == 2


def test_turns_diplomacy_shows_the_default_neutral_relation(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)  # Kingdoms 1 (Aldric) and 2 (Elara)

    response = client.get(f"/games/{meta.slug}/turns/diplomacy")

    assert response.status_code == 200
    assert b"Aldric" in response.data
    assert b"Elara" in response.data
    assert b"Neutral" in response.data


def test_turns_diplomacy_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/turns/diplomacy", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_turns_diplomacy_save_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/turns/diplomacy", data={}, follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_turns_diplomacy_save_with_no_orders_is_a_no_op(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/turns/diplomacy", data={}, follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.treat_permissions == set()
    assert state.break_treat_orders == set()


def test_turns_diplomacy_mutual_treat_upgrades_relation_once_the_turn_is_processed(tmp_path):
    # Before Phase 1027, nothing in the GM web interface could ever
    # populate treat_permissions/break_treat_orders -- apply_treat_
    # orders() was real but entirely unreachable from a real game. This
    # is the end-to-end proof the gap is actually closed: both Kings
    # (1=Aldric, 2=Elara, Neutral to each other by default) issue a
    # mutual Treat here (Neutral -> Allied, rulebook [8.2]).
    #
    # 2026-11-05: an ordinary (non-Druidic) mutual Treat now resolves
    # "alla fine del turno," confirmed with the user -- not visible
    # until the *next* turn is processed, the same one-turn delay an
    # ordinary Break Treat already has.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    client.post(
        f"/games/{meta.slug}/turns/diplomacy",
        data={"treat_1_2": "on", "treat_2_1": "on"},
    )
    _, state = open_game(tmp_path, meta.slug)
    assert state.treat_permissions == {(1, 2), (2, 1)}

    client.post(f"/games/{meta.slug}/turns/process")

    _, state = open_game(tmp_path, meta.slug)
    # User ruling 2026-12-16: an ordinary mutual Treat is settled at the end of the very turn it is ordered in.
    assert state.is_allied(1, 2)
    # Turn-scoped fields are cleared again once the turn that consumed
    # them has been processed.
    assert state.treat_permissions == set()


def test_turns_diplomacy_set_relation_overrides_it_directly(tmp_path):
    # Scenario setup: start two Kingdoms already at War, without playing
    # out any Treat/Break Treat orders at all.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/turns/diplomacy/set-relation",
        data={"kingdom_a": "1", "kingdom_b": "2", "relation": "ENEMY"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.diplomatic_relation(1, 2).name == "ENEMY"


def test_turns_diplomacy_set_relation_to_allied_stamps_the_since_timestamp(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    client.post(
        f"/games/{meta.slug}/turns/diplomacy/set-relation",
        data={"kingdom_a": "1", "kingdom_b": "2", "relation": "ALLIED"},
    )

    _, state = open_game(tmp_path, meta.slug)
    assert state.is_allied(1, 2)
    assert state.diplomatic_relations_since[frozenset({1, 2})] == state.turn_number


def test_turns_diplomacy_set_relation_rejects_the_same_kingdom_twice(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/turns/diplomacy/set-relation",
        data={"kingdom_a": "1", "kingdom_b": "1", "relation": "ALLIED"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"can&#39;t have a relation with itself" in response.data


def test_turns_diplomacy_set_relation_with_invalid_kingdom_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/turns/diplomacy/set-relation",
        data={"kingdom_a": "1", "kingdom_b": "999", "relation": "ALLIED"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid Kingdoms" in response.data


def test_turns_diplomacy_set_relation_with_invalid_relation_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/turns/diplomacy/set-relation",
        data={"kingdom_a": "1", "kingdom_b": "2", "relation": "NOT_A_RELATION"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid relation" in response.data


def test_turns_diplomacy_set_relation_rejects_teamed(tmp_path):
    # TEAMED is deliberately never offered here (see the route's own
    # comment) -- a direct POST attempting it must still be rejected,
    # not silently accepted.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/turns/diplomacy/set-relation",
        data={"kingdom_a": "1", "kingdom_b": "2", "relation": "TEAMED"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid relation" in response.data


def test_turns_diplomacy_set_relation_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/turns/diplomacy/set-relation",
        data={"kingdom_a": "1", "kingdom_b": "2", "relation": "ALLIED"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_turns_diplomacy_shows_a_set_to_dropdown_for_each_pair(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/diplomacy")

    assert response.status_code == 200
    assert b"Set To" in response.data
    assert b'name="kingdom_a" value="1"' in response.data
    assert b'name="kingdom_b" value="2"' in response.data


def test_process_turn_without_a_world_shows_an_error_not_a_crash(tmp_path):
    meta = create_game(tmp_path, "Third Campaign")
    client = _client(tmp_path)

    response = client.post(f"/games/{meta.slug}/turns/process", follow_redirects=True)

    assert response.status_code == 200
    assert b"no world yet" in response.data


def test_process_turn_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post("/games/does-not-exist/turns/process", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_turn_report_list_for_unprocessed_turn_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/report", follow_redirects=True)

    assert response.status_code == 200
    assert b"hasn&#39;t been processed yet" in response.data or b"hasn't been processed yet" in response.data


def test_turn_report_list_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/turns/1/report", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_turn_report_view_and_download_after_processing(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")
    client.post(f"/games/{meta.slug}/turns/process")

    view = client.get(f"/games/{meta.slug}/turns/1/report/1")
    download = client.get(f"/games/{meta.slug}/turns/1/report/1/download")

    assert view.status_code == 200
    assert b"PROVINCES" in view.data
    assert download.status_code == 200
    assert download.mimetype == "text/plain"
    assert "attachment" in download.headers["Content-Disposition"]
    # Same Game/Turn/Kingdom naming convention as the sibling XK
    # download -- "T1" literally here, since this *is* the report for
    # turn 1 (unlike the XK file, labelled one turn ahead).
    assert 'filename="SEThird_CampaignT1.K1"' in download.headers["Content-Disposition"]


def test_turn_report_download_xk_after_processing_serves_a_real_xk_file(tmp_path):
    from ak_engine.parser.xk_world import parse_xk_world
    import pathlib
    import tempfile

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")
    client.post(f"/games/{meta.slug}/turns/process")

    response = client.get(f"/games/{meta.slug}/turns/1/report/1/download/xk")

    assert response.status_code == 200
    assert response.mimetype == "application/octet-stream"
    assert "attachment" in response.headers["Content-Disposition"]
    # This file (saved under turn 1, the turn that was just processed)
    # is what the Kingdom needs to plan turn 2 -- labelled T2, one past
    # the URL's own turn_number, matching turn_zero_download_xk()'s own
    # "turn about to be processed" convention.
    assert 'filename="XKThird_CampaignT2.K1"' in response.headers["Content-Disposition"]
    path = pathlib.Path(tempfile.mktemp())
    try:
        path.write_bytes(response.data)
        world = parse_xk_world(path)
    finally:
        path.unlink(missing_ok=True)
    assert world.header.kingdom_id == 1


def test_turn_report_download_xk_missing_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")
    client.post(f"/games/{meta.slug}/turns/process")

    response = client.get(f"/games/{meta.slug}/turns/1/report/999/download/xk", follow_redirects=True)

    assert response.status_code == 200
    assert b"XK file not found" in response.data


def test_turn_report_view_missing_report_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")
    client.post(f"/games/{meta.slug}/turns/process")

    response = client.get(f"/games/{meta.slug}/turns/1/report/999", follow_redirects=True)

    assert response.status_code == 200
    assert b"Report not found" in response.data


def test_turn_report_view_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/turns/1/report/1", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_turn_report_list_links_to_the_processing_log(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")
    client.post(f"/games/{meta.slug}/turns/process")

    response = client.get(f"/games/{meta.slug}/turns/1/report")

    assert response.status_code == 200
    assert f"/games/{meta.slug}/turns/1/processing-log".encode() in response.data


def test_turn_processing_log_view_after_processing_shows_dispatched_orders(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")
    client.post(f"/games/{meta.slug}/turns/process")

    response = client.get(f"/games/{meta.slug}/turns/1/processing-log")

    assert response.status_code == 200
    assert b"diagnostic log" in response.data


def test_turn_processing_log_view_for_unprocessed_turn_shows_an_error_not_a_crash(tmp_path):
    # Reaching this route for a turn that was never processed has no log
    # to show -- it redirects into turn_report_list(), which (since the
    # turn also isn't in processed_turn_numbers()) redirects again into
    # its own "hasn't been processed yet" message rather than this
    # route's own "No processing log found", same cascade turn_report_
    # view()'s "Report not found" redirect would hit for an unprocessed
    # turn.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/1/processing-log", follow_redirects=True)

    assert response.status_code == 200
    assert b"hasn&#39;t been processed yet" in response.data or b"hasn't been processed yet" in response.data


def test_turn_processing_log_view_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/turns/1/processing-log", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_processing_a_turn_with_a_missing_kingdom_still_succeeds(tmp_path):
    # Only Kingdom 1 uploads -- Kingdom 2 gets the real missed-deadline
    # Defend/Wait auto-fill (process_turn()'s own existing behavior), not
    # an error.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _upload_move_file(client, meta.slug, "AK3__T1.K1")

    response = client.post(f"/games/{meta.slug}/turns/process", follow_redirects=True)

    assert response.status_code == 200
    view = client.get(f"/games/{meta.slug}/turns/1/report/2")
    assert view.status_code == 200


def test_feature_new_shows_the_next_feature_id(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    expected_next_id = max(state.features.keys(), default=0) + 1

    response = client.get(f"/games/{meta.slug}/provinces/0/0/features/new")

    assert response.status_code == 200
    assert f"Feature <strong>#{expected_next_id}</strong>".encode() in response.data


def test_feature_new_missing_province_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces/999/999/features/new", follow_redirects=True)

    assert response.status_code == 200
    assert b"Province not found" in response.data


def test_feature_new_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.get("/games/does-not-exist/provinces/0/0/features/new", follow_redirects=True)

    assert response.status_code == 200
    assert b"Game not found" in response.data


def test_create_feature_persists_it_with_the_right_id_and_coord(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    expected_id = max(state.features.keys(), default=0) + 1

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0/features/new",
        data={
            "kind": "CAVE",
            "guardian_monster": "GO_DRAGON",
            "treasure": "GOLD_HOARD_LARGE",
            "guardian_alignment": "",
            "magic_location": "",
            "magic_power": "",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    feature = state.features[expected_id]
    assert feature.coord == HexCoord(0, 0)
    assert feature.kind.name == "CAVE"
    assert feature.guardian_monster.name == "GO_DRAGON"
    assert feature.treasure.name == "GOLD_HOARD_LARGE"
    assert feature.guardian_alignment is None
    # The new feature's own edit page is shown right after creation.
    assert b"Gold Dragon" in response.data


def test_create_feature_with_invalid_kind_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/0/0/features/new",
        data={"kind": "NOT_A_KIND"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"valid feature type" in response.data


def test_create_feature_missing_province_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/provinces/999/999/features/new",
        data={"kind": "CAVE"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Province not found" in response.data


def test_create_feature_missing_game_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/games/does-not-exist/provinces/0/0/features/new",
        data={"kind": "CAVE"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Game not found" in response.data


# -- display_name() -- the Jinja filter every editor screen renders enum
# members through -- real curated names, not a naive "underscore -> title
# case" guess at the enum identifier.


def test_display_name_uses_the_curated_name_when_one_exists():
    # Race.ELVEN's own curated RACE_NAME is "Elf" -- "Elven".title() would
    # have been a plausible-looking but wrong guess.
    assert display_name(Race.ELVEN) == "Elf"
    # ArmyType.LT_CAVALRY's own curated name spells out the abbreviation.
    assert display_name(ArmyType.LT_CAVALRY) == "Light Cavalry"
    # Monster.GO_DRAGON's own curated name is "Gold Dragon" -- the bare
    # identifier prettifies to the wrong "Go Dragon" ("Go" is the real
    # game's own abbreviation for "Gold", not a separate word).
    assert display_name(Monster.GO_DRAGON) == "Gold Dragon"


def test_display_name_prefers_the_real_adventure_report_gold_hoard_names():
    # models/treasure.py TREASURE_NAME alone gives the 3 gold-hoard tiers
    # only their bare "Hoard" (TREASURE.X2's own flavor-name extraction,
    # that module's own docstring says, "not what the report actually
    # prints") -- GOLD_HOARD_DISPLAY_NAME's own real ADVENTURE-report text
    # must win for exactly these 3 members.
    assert display_name(Treasure.GOLD_HOARD_LARGE) == "Large Hoard of Gold"
    assert display_name(Treasure.GOLD_HOARD_HUGE) == "Huge Hoard of Gold"
    assert display_name(Treasure.GOLD_HOARD_FABULOUS) == "Fabulous Hoard of Gold"


def test_display_name_uses_alignments_own_real_value_not_the_identifier():
    # Alignment.ANTI_HOLY.value is already "Anti-Holy" -- the bare
    # identifier's own naive prettification would give "Anti Holy" (no
    # hyphen) instead.
    assert display_name(Alignment.ANTI_HOLY) == "Anti-Holy"
    assert display_name(Alignment.DRUID) == "Druidic"


def test_display_name_falls_back_to_the_bare_identifier_when_uncurated():
    # Race.DROW has no entry in RACE_NAME (a documented gap in that dict
    # itself) -- falls back to a plain title-cased identifier rather than
    # raising.
    assert display_name(Race.DROW) == "Drow"


def test_display_name_handles_an_enum_with_no_curated_dict_at_all():
    # Sex has no curated *_NAME dict anywhere in this project -- the bare
    # identifier is already exactly right.
    assert display_name(Sex.MALE) == "Male"


def test_display_name_of_none_is_empty_string():
    assert display_name(None) == ""


def test_province_edit_shows_the_real_curated_recruit_type_names(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/provinces/0/0")

    assert b"Light Cavalry" in response.data
    assert b"Lt Cavalry" not in response.data


def test_leader_edit_shows_the_real_curated_race_name(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)  # leader 2 is Elara, Elven

    response = client.get(f"/games/{meta.slug}/leaders/2")

    # Scoped to the Race <select> specifically: a curated Treasure name
    # elsewhere on this same page ("Bow of the Elven Kings," the Items
    # Held panel's own Treasure dropdown) legitimately contains "Elven"
    # as part of its own real, curated name -- not the bug this test
    # guards against.
    race_select = response.data.split(b'<select id="race" name="race">')[1].split(b"</select>")[0]
    assert b">Elf<" in race_select
    assert b"Elven" not in race_select


def test_games_export_returns_a_zip_with_every_game_file_and_diagnostics(tmp_path):
    import io
    import zipfile

    from ak_engine.models.alignment import Alignment
    from ak_engine.models.race import Race
    from ak_engine.webapp.games import game_dir
    from ak_engine.webapp.players import add_player
    from ak_engine.webapp.world_creation import create_world

    meta = create_game(tmp_path, "Debug Me")
    directory = game_dir(tmp_path, meta.slug)
    add_player(directory, "Vitello", Race.HUMAN, Alignment.NEUTRAL)
    add_player(directory, "Fusky", Race.ELVEN, Alignment.NEUTRAL)
    create_world(tmp_path, meta.slug, seed=1)
    (directory / "moves").mkdir()
    (directory / "moves" / "K1.txt").write_text("hello")
    client = _client(tmp_path)

    response = client.get(f"/games/{meta.slug}/export")

    assert response.status_code == 200
    assert response.mimetype == "application/zip"
    assert f"{meta.slug}_debug_bundle.zip" in response.headers["Content-Disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.data))
    names = archive.namelist()
    assert "DIAGNOSTICS.txt" in names
    assert f"{meta.slug}/meta.json" in names
    assert f"{meta.slug}/moves/K1.txt" in names
    diagnostics = archive.read("DIAGNOSTICS.txt").decode()
    assert "Kingdoms: 2" in diagnostics
    assert "with no defending army" in diagnostics


def test_games_export_unknown_game_redirects_with_an_error(tmp_path):
    response = _client(tmp_path).get("/games/nope/export")

    assert response.status_code == 302
    assert "Game+not+found" in response.headers["Location"] or "Game%20not%20found" in response.headers["Location"]


def test_games_list_offers_an_export_link(tmp_path):
    create_game(tmp_path, "Debug Me")

    html = _client(tmp_path).get("/").get_data(as_text=True)

    assert "/games/debug-me/export" in html


# ---- Provinces table: inline "+ Add army" / "+ Add feature" ---------------------------------------------------------


def test_provinces_table_offers_add_army_and_add_feature_for_every_province(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)

    html = client.get(f"/games/{meta.slug}/provinces").get_data(as_text=True)

    assert html.count("+ Add army") == len(state.provinces)
    assert html.count("+ Add feature") == len(state.provinces)
    assert 'id="province-0-0"' in html
    assert f"/games/{meta.slug}/armies/new?return_to=provinces" in html
    assert f"/games/{meta.slug}/provinces/0/0/features/new?return_to=provinces" in html


def test_adding_an_army_from_the_provinces_table_returns_to_that_row(tmp_path):
    from ak_engine.models.army_type import ARMY_TABLE

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    kingdom_id = next(iter(state.kingdoms))
    before = set(state.armies)

    response = client.post(
        f"/games/{meta.slug}/armies/new?return_to=provinces",
        data={"army_type": "LEGION", "quality": "AVERAGE", "kingdom_id": str(kingdom_id), "location_x": "3", "location_y": "2"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/games/{meta.slug}/provinces#province-3-2")
    _, state = open_game(tmp_path, meta.slug)
    (new_id,) = set(state.armies) - before
    army = state.armies[new_id]
    assert (army.army_type, army.quality, army.kingdom_id, army.location) == (ArmyType.LEGION, Quality.AVERAGE, kingdom_id, HexCoord(3, 2))
    assert army.movement_points == ARMY_TABLE[ArmyType.LEGION].speed
    assert "Legion" in client.get(f"/games/{meta.slug}/provinces").get_data(as_text=True)


def test_an_invalid_army_from_the_provinces_table_shows_the_error_on_that_page(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(
        f"/games/{meta.slug}/armies/new?return_to=provinces",
        data={"army_type": "NOT_A_TYPE", "quality": "AVERAGE", "location_x": "3", "location_y": "2"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "Please choose a valid army type." in response.get_data(as_text=True)
    assert "+ Add army" in response.get_data(as_text=True)  # still the provinces page


def test_adding_a_feature_from_the_provinces_table_returns_to_that_row(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)
    before = set(state.features)

    response = client.post(
        f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/features/new?return_to=provinces", data={"kind": "TEMPLE"}
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/games/{meta.slug}/provinces#province-{coord.x}-{coord.y}")
    _, state = open_game(tmp_path, meta.slug)
    (new_id,) = set(state.features) - before
    assert state.features[new_id].coord == coord and state.features[new_id].kind.name == "TEMPLE"


def test_the_plain_add_forms_still_go_to_the_editors(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)

    feature = client.post(f"/games/{meta.slug}/provinces/{coord.x}/{coord.y}/features/new", data={"kind": "TEMPLE"})
    army = client.post(
        f"/games/{meta.slug}/armies/new",
        data={"army_type": "LEGION", "quality": "AVERAGE", "location_x": str(coord.x), "location_y": str(coord.y)},
    )

    assert "/features/" in feature.headers["Location"] and "/provinces" not in feature.headers["Location"]
    assert "/armies/" in army.headers["Location"]


def test_heroes_table_shows_each_leaders_number_next_to_the_name(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)

    html = client.get(f"/games/{meta.slug}/leaders").get_data(as_text=True)

    for leader in state.leaders.values():
        assert f'{leader.name} <span class="leader-number">(#{leader.leader_id})</span>' in html


# ---- Sex (M / F / N) at King creation ------------------------------------------------------------------------------


def test_the_king_forms_offer_male_female_and_non_binary(tmp_path):
    client = _client(tmp_path)
    meta = create_game(tmp_path, "Sexes")

    html = client.get(f"/games/{meta.slug}/players").get_data(as_text=True)

    assert '<select id="sex" name="sex" required>' in html
    assert 'value="MALE">M &mdash; Male' in html
    assert 'value="FEMALE">F &mdash; Female' in html
    assert 'value="NON_BINARY">N &mdash; Non-binary' in html


def test_a_kings_sex_chosen_at_signup_reaches_the_king_of_the_created_world(tmp_path):
    from ak_engine.models.sex import Sex

    client = _client(tmp_path)
    meta = create_game(tmp_path, "Sexes")
    for name, sex in (("Aldric", "MALE"), ("Elara", "FEMALE"), ("Sam", "NON_BINARY")):
        data = _king_form_data(name)
        data["sex"] = sex
        client.post(f"/games/{meta.slug}/players", data=data)
    client.post(f"/games/{meta.slug}/world", data={"seed": "1"})

    _, state = open_game(tmp_path, meta.slug)

    kings = {leader.name: leader.sex for leader in state.leaders.values() if leader.is_king}
    assert kings == {"Aldric": Sex.MALE, "Elara": Sex.FEMALE, "Sam": Sex.NON_BINARY}
    assert "M" in client.get(f"/games/{meta.slug}/players").get_data(as_text=True)


def test_an_invalid_sex_at_signup_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = create_game(tmp_path, "Sexes")
    data = _king_form_data("Aldric")
    data["sex"] = "ROBOT"

    response = client.post(f"/games/{meta.slug}/players", data=data, follow_redirects=True)

    assert "Please choose a valid Sex." in response.get_data(as_text=True)


def test_a_kingdom_created_later_takes_the_chosen_sex(tmp_path):
    from ak_engine.models.sex import Sex

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    (coord,) = _safe_province_coords(state, 1)
    data = _king_form_data("Sir Newling", race="DWARVEN", alignment="EVIL")
    data["home_x"], data["home_y"], data["sex"] = str(coord.x), str(coord.y), "NON_BINARY"

    client.post(f"/games/{meta.slug}/kingdoms/new", data=data)

    _, state = open_game(tmp_path, meta.slug)
    (king,) = [leader for leader in state.leaders.values() if leader.name == "Sir Newling"]
    assert king.sex is Sex.NON_BINARY


def test_generated_heroes_get_their_default_sex(tmp_path):
    from ak_engine.models.hero_roster import default_hero_sex

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)

    heroes = [leader for leader in state.leaders.values() if not leader.is_king]
    assert heroes and all(leader.sex is default_hero_sex(leader.leader_id) for leader in heroes)
    html = client.get(f"/games/{meta.slug}/leaders").get_data(as_text=True)
    import re

    sex_cells = re.findall(r"<td>([^<]*)</td>\s*<td><a class=\"button\"", html)
    assert {"Male", "Female"} <= set(sex_cells) <= {"Male", "Female", "--"}  # "--": the Kings of this fixture chose none


# ---- Compose Moves: a rejected save keeps every other order ---------------------------------------------------------


def _bad_charm_form(tmp_path, client, meta):
    _, state = open_game(tmp_path, meta.slug)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.CAST))
    form[f"cast_spell_{king.leader_id}_0"] = str(int(Spell.CHARM))  # no target at all
    return form, king


def test_a_doubtful_compose_save_over_fetch_is_saved_and_reports_a_warning_naming_the_hero(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    form, king = _bad_charm_form(tmp_path, client, meta)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, headers={"X-Requested-With": "fetch"})

    # Lenient: the moves are saved all the same (the doubtful order as "no order"), and the doubt is reported.
    assert response.status_code == 200
    body = response.get_json()
    assert body["ok"] is True
    assert body["warnings"] == [f"{king.name} (#{king.leader_id}) P1: choose a Charm target."]
    saved = list((tmp_path / meta.slug).rglob("*.K1"))
    assert saved, "the move file was written"


def test_a_good_compose_save_over_fetch_answers_json_with_the_hub_to_go_to(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    response = client.post(
        f"/games/{meta.slug}/turns/1/compose", data=_compose_form(roster_ids), headers={"X-Requested-With": "fetch"}
    )

    assert response.status_code == 200
    assert response.get_json() == {"ok": True, "redirect": f"/games/{meta.slug}/turns", "warnings": [], "notices": []}


def test_a_compose_save_with_a_far_move_destination_is_saved_as_typed_and_says_so(tmp_path):
    from ak_engine.turn.movement import hex_distance

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    far = next(c for c in state.provinces if hex_distance(king.location, c, state.board_width) >= 3)
    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_0"] = str(int(ActionCode.LMOVE))
    form[f"move_target_number_{king.leader_id}_0"] = f"{far.x * 100 + far.y:04d}"

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, headers={"X-Requested-With": "fetch"})

    body = response.get_json()
    assert body["ok"] is True and body["warnings"] == []
    assert len(body["notices"]) == 1 and "is not adjacent" in body["notices"][0]
    assert list((tmp_path / meta.slug).rglob("*.K1")), "saved all the same"


def test_a_plain_compose_post_with_a_doubtful_order_saves_and_redirects_with_the_warning(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    form, _ = _bad_charm_form(tmp_path, client, meta)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form)

    assert response.status_code == 302 and "Moves+saved" in response.headers["Location"]
    assert "choose+a+Charm+target" in response.headers["Location"]


def test_the_compose_page_saves_through_fetch_and_marks_each_heroes_heading(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)

    html = client.get(f"/games/{meta.slug}/turns/1/compose").get_data(as_text=True)

    assert 'id="compose-form"' in html and 'id="compose-error"' in html and '"X-Requested-With": "fetch"' in html
    for leader in kingdom_leaders_for_compose(state, 1):
        assert f'id="compose-leader-{leader.leader_id}"' in html


def test_a_hand_typed_charm_target_saves_even_for_a_hero_elsewhere(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    form, king = _bad_charm_form(tmp_path, client, meta)
    _, state = open_game(tmp_path, meta.slug)
    elsewhere = next(
        leader.leader_id for leader in state.leaders.values() if leader.location != king.location and not leader.is_king
    )
    form[f"cast_charm_target_number_{king.leader_id}_0"] = str(elsewhere)

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, headers={"X-Requested-With": "fetch"})

    assert response.status_code == 200 and response.get_json()["ok"] is True


# -- Edit Heroes: the cost per turn of a Hero ----------------------------------------------------------------------


def _hero_of_kingdom_one(tmp_path, client, meta):
    client.post(
        f"/games/{meta.slug}/leaders/new",
        data={"name": "Paid Hero", "race": "HUMAN", "kingdom_id": "1", "location_x": "0", "location_y": "0"},
    )
    _, state = open_game(tmp_path, meta.slug)
    return max(state.leaders)


def test_leader_edit_offers_the_cost_per_turn_of_a_hero_but_not_of_a_king(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    hero_id = _hero_of_kingdom_one(tmp_path, client, meta)

    hero_page = client.get(f"/games/{meta.slug}/leaders/{hero_id}")
    king_page = client.get(f"/games/{meta.slug}/leaders/1")

    assert b"Cost per turn" in hero_page.data and b"Set cost" in hero_page.data and b"Automatic cost." in hero_page.data
    assert b"Back to automatic" not in hero_page.data
    assert b"Set cost" not in king_page.data  # a King costs nothing


def test_the_cost_per_turn_can_be_set_by_hand_and_the_kingdom_pays_it(tmp_path):
    from ak_engine.turn.expenses import compute_leader_maintenance, leader_pay
    from ak_engine.turn.leader_queries import find_king_of_kingdom

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    hero_id = _hero_of_kingdom_one(tmp_path, client, meta)
    _, before = open_game(tmp_path, meta.slug)
    maintenance_before = compute_leader_maintenance(before, 1)
    automatic = leader_pay(before, before.leaders[hero_id], find_king_of_kingdom(before, 1))

    response = client.post(f"/games/{meta.slug}/leaders/{hero_id}/pay", data={"pay": "9"}, follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[hero_id].pay_override == 9
    assert leader_pay(state, state.leaders[hero_id], find_king_of_kingdom(state, 1)) == 9
    assert compute_leader_maintenance(state, 1) == maintenance_before - automatic + 9
    assert b"Fixed by hand" in response.data and b"Back to automatic" in response.data and b'value="9"' in response.data


def test_the_cost_per_turn_can_go_back_to_automatic(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    hero_id = _hero_of_kingdom_one(tmp_path, client, meta)
    client.post(f"/games/{meta.slug}/leaders/{hero_id}/pay", data={"pay": "9"})

    client.post(f"/games/{meta.slug}/leaders/{hero_id}/pay", data={"reset": "1", "pay": "9"})

    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[hero_id].pay_override is None


def test_a_cost_of_zero_is_a_real_cost_not_automatic(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    hero_id = _hero_of_kingdom_one(tmp_path, client, meta)

    client.post(f"/games/{meta.slug}/leaders/{hero_id}/pay", data={"pay": "0"})

    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[hero_id].pay_override == 0


def test_a_bad_cost_per_turn_is_refused_with_a_message_and_changes_nothing(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    hero_id = _hero_of_kingdom_one(tmp_path, client, meta)

    for bad in ("", "abc", "-1", "1000", "2.5"):
        response = client.post(f"/games/{meta.slug}/leaders/{hero_id}/pay", data={"pay": bad}, follow_redirects=True)
        assert response.status_code == 200 and b"cost per turn must be" in response.data, bad

    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[hero_id].pay_override is None


def test_the_cost_per_turn_of_a_missing_hero_shows_an_error_not_a_crash(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/leaders/999/pay", data={"pay": "3"}, follow_redirects=True)

    assert response.status_code == 200 and b"Hero not found" in response.data


def test_turns_hub_says_a_kingdom_is_out_of_the_game_instead_of_asking_for_its_moves(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    state.kingdoms[2].out_of_game = True
    save_game(tmp_path, meta.slug, state)

    response = client.get(f"/games/{meta.slug}/turns")

    assert response.status_code == 200
    assert response.data.count(b"Out of the game") == 1
    assert response.data.count(b"Not uploaded") == len(state.kingdoms) - 1
    assert b"Compose Manually" in response.data  # the other Kingdoms still offer it


# -- "Assegna un nuovo giocatore": a new player takes over a Kingdom that is out of the game ----------------------------


def _game_with_an_out_of_game_kingdom(tmp_path, client):
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    state.leaders[2].soul_sold = True
    state.remove_leader(2)  # the King of Kingdom 2 dies with his soul sold
    save_game(tmp_path, meta.slug, state)
    return meta


def _new_player_form(**overrides):
    data = {"name": "Newcomer", "alignment": "NEUTRAL", "sex": "FEMALE", "temper": "BRAVE", "talent_WHITE": "2", "talent_DRUID": "1", "talent_EXPLORER": "1"}
    data.update(overrides)
    return data


def test_turns_hub_offers_the_new_player_button_only_for_the_kingdom_out_of_the_game(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_an_out_of_game_kingdom(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns")

    assert response.status_code == 200
    assert response.data.count(b"Assegna un nuovo giocatore") == 1
    assert f"/turns/kingdoms/2/new-player".encode() in response.data


def test_the_new_player_page_lists_the_alignments_and_the_talent_fields(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_an_out_of_game_kingdom(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/kingdoms/2/new-player")

    assert response.status_code == 200
    assert b"Assegna un nuovo giocatore" in response.data
    assert b'name="talent_WHITE"' in response.data and b'name="alignment"' in response.data


def test_the_new_player_page_of_a_kingdom_in_the_game_redirects_to_the_hub(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_an_out_of_game_kingdom(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/kingdoms/1/new-player", follow_redirects=True)

    assert response.status_code == 200 and b"not out of the game" in response.data


def test_assigning_a_new_player_puts_the_kingdom_back_in_the_game(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_an_out_of_game_kingdom(tmp_path, client)
    _, before = open_game(tmp_path, meta.slug)
    offered = new_player_alignments(before, 2)
    alignment = "NEUTRAL" if Alignment.NEUTRAL in offered else offered[0].name

    response = client.post(
        f"/games/{meta.slug}/turns/kingdoms/2/new-player", data=_new_player_form(alignment=alignment), follow_redirects=True
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.kingdoms[2].out_of_game is False
    king = state.leaders[2]
    assert king.name == "Newcomer" and king.is_king and king.alignment.name == alignment
    assert b"Assegna un nuovo giocatore" not in response.data  # no button left: the Kingdom is in the game
    assert b"Not uploaded" in response.data  # and it is asked for its moves again


def test_a_bad_new_player_form_is_refused_with_a_message_and_changes_nothing(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_an_out_of_game_kingdom(tmp_path, client)

    for bad in (
        _new_player_form(name=""),
        _new_player_form(temper="NOPE"),
        _new_player_form(talent_WHITE="x"),
        _new_player_form(talent_WHITE="1"),  # 3 points, not 4
        _new_player_form(talent_WHITE="3", talent_DRUID="1", talent_EXPLORER="0"),
    ):
        response = client.post(f"/games/{meta.slug}/turns/kingdoms/2/new-player", data=bad, follow_redirects=True)
        assert response.status_code == 200 and b"error-banner" in response.data, bad

    _, state = open_game(tmp_path, meta.slug)
    assert state.kingdoms[2].out_of_game is True and 2 not in state.leaders


# -- "Crea il nuovo Re": the King died, his Royal Heir waits to become a new King -------------------------------------------


def _game_with_a_dead_king(tmp_path, client):
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    state.remove_leader(2)  # the King of Kingdom 2 dies; the turn boundary installs his Royal Heir
    state.install_pending_royal_heirs()
    save_game(tmp_path, meta.slug, state)
    return meta


def _new_king_form(**overrides):
    data = {"name": "Heiress", "sex": "FEMALE", "temper": "BRAVE", "heir_talent_MELEE": "2", "heir_talent_SAGE": "2"}
    data.update(overrides)
    return data


def test_turns_hub_offers_crea_il_nuovo_re_only_for_the_kingdom_whose_king_died(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_a_dead_king(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns")

    assert response.status_code == 200
    assert response.data.count(b"Crea il nuovo Re") == 1
    assert b"/turns/kingdoms/2/new-king" in response.data
    assert b"Compose Manually" in response.data  # the moves can still be put in


def test_the_compose_page_of_the_kingdom_whose_king_died_offers_the_button_too(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_a_dead_king(tmp_path, client)

    dead = client.get(f"/games/{meta.slug}/turns/2/compose")
    alive = client.get(f"/games/{meta.slug}/turns/1/compose")

    assert dead.status_code == 200 and b"Crea il nuovo Re" in dead.data
    assert alive.status_code == 200 and b"Crea il nuovo Re" not in alive.data


def test_the_new_king_page_lists_the_talent_fields_and_the_dead_kings_skills(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_a_dead_king(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/kingdoms/2/new-king")

    assert response.status_code == 200
    assert b'name="heir_talent_WHITE"' in response.data and b"Dead King" in response.data


def test_the_new_king_page_of_a_kingdom_with_a_living_king_redirects_to_the_hub(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_a_dead_king(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/kingdoms/1/new-king", follow_redirects=True)

    assert response.status_code == 200 and b"no Royal Heir" in response.data


def test_creating_the_new_king_finalizes_the_heir_and_removes_the_button(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_a_dead_king(tmp_path, client)

    response = client.post(f"/games/{meta.slug}/turns/kingdoms/2/new-king", data=_new_king_form(), follow_redirects=True)

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    king = state.leaders[2]
    assert king.name == "Heiress" and king.is_king and not king.is_royal_heir
    assert b"Crea il nuovo Re" not in response.data


def test_a_bad_new_king_form_is_refused_with_a_message_and_changes_nothing(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_a_dead_king(tmp_path, client)

    for bad in (
        _new_king_form(name=""),
        _new_king_form(temper="NOPE"),
        _new_king_form(heir_talent_MELEE="x"),
        _new_king_form(heir_talent_MELEE="1"),  # 3 points, not 4
    ):
        response = client.post(f"/games/{meta.slug}/turns/kingdoms/2/new-king", data=bad, follow_redirects=True)
        assert response.status_code == 200 and b"error-banner" in response.data or b"status-warning" in response.data, bad

    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[2].is_royal_heir


# -- Turns hub: when a move file was saved and which phases it leaves without an order --------------------------------


def _save_composed(client, meta, kingdom_id, form):
    return client.post(f"/games/{meta.slug}/turns/{kingdom_id}/compose", data=form, follow_redirects=True)


def test_turns_hub_shows_when_the_move_file_was_saved_and_that_it_is_complete(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    roster = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    _save_composed(client, meta, 1, _compose_form(roster, action=ActionCode.WAIT))

    response = client.get(f"/games/{meta.slug}/turns")

    assert response.status_code == 200
    assert b"saved 20" in response.data  # "saved 2026-..-.. HH:MM"
    assert b"every character has an order in every phase" in response.data
    assert b"Phases left without an order" not in response.data


def test_turns_hub_lists_the_phases_each_character_left_without_an_order(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    roster = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    king_id, hero_id = roster[0], roster[1]
    form = _compose_form(roster, action=ActionCode.WAIT)
    for n in (3, 4):  # the King's phases 4 and 5 left at "No Action"
        form[f"action_{king_id}_{n}"] = str(int(ActionCode.NO_ACTION))
    for n in range(5):  # a hero with no order at all
        form[f"action_{hero_id}_{n}"] = str(int(ActionCode.NO_ACTION))
    _save_composed(client, meta, 1, form)

    response = client.get(f"/games/{meta.slug}/turns")

    text = response.data.decode()
    assert "Phases left without an order" in text
    assert f"{state.leaders[king_id].name} (#{king_id}): phases 4, 5" in text
    assert f"{state.leaders[hero_id].name} (#{hero_id}): phases 1, 2, 3, 4, 5" in text and "no orders at all" in text
    assert "every character has an order in every phase" not in text


def test_a_deliberate_defend_is_an_order_too(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    roster = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    _save_composed(client, meta, 1, _compose_form(roster))  # Defend in every phase

    response = client.get(f"/games/{meta.slug}/turns")

    assert b"every character has an order in every phase" in response.data


def test_a_move_file_the_hub_cannot_read_is_flagged_not_a_crash(tmp_path):
    from ak_engine.webapp.turn_processing import summarize_move_file

    path = tmp_path / "AKx.K1"
    path.write_text("not a move file at all")

    summary = summarize_move_file(path)

    assert summary.readable is False and summary.saved_at is not None and summary.gaps == ()
    assert summarize_move_file(tmp_path / "missing.K1").readable is False



def test_the_whole_end_of_game_flow_call_for_vote_vote_coronation_and_final_standings(tmp_path):
    # Rulebook [10.2], end to end through the GM interface: a King holding most of the world's tax base calls for a vote in
    # turn 1; the report of that turn tells every Kingdom a vote will be held; in turn 2 the Kings vote; the ELECTION REPORT adds
    # up every ballot and the coronation follows; the final report ranks the Kingdoms with the points of their offices and
    # the reduction by alignment distance from the Emperor.
    from ak_engine.webapp.turn_processing import load_turn_report

    client = _client(tmp_path)
    meta = create_game(tmp_path, "Endgame")
    _add_king(client, meta.slug, "Aldric", "HUMAN", "GOOD")
    _add_king(client, meta.slug, "Elara", "ELVEN", "NEUTRAL")
    _add_king(client, meta.slug, "Borga", "DWARVEN", "EVIL")
    client.post(f"/games/{meta.slug}/world", data={"seed": "1"})
    _, state = open_game(tmp_path, meta.slug)
    next(p for p in state.provinces.values() if p.owner_kingdom_id == 1).tax = 60
    save_game(tmp_path, meta.slug, state)

    def compose(kingdom_id, **fields):
        _, current = open_game(tmp_path, meta.slug)
        ids = [leader.leader_id for leader in kingdom_leaders_for_compose(current, kingdom_id)]
        form = _compose_form(ids, action=ActionCode.NO_ACTION)
        form.update(fields)
        response = client.post(f"/games/{meta.slug}/turns/{kingdom_id}/compose", data=form, follow_redirects=True)
        assert response.status_code == 200

    def report(turn, kingdom_id):
        return "\n".join(load_turn_report(game_dir(tmp_path, meta.slug), turn, kingdom_id))

    # turn 1: Aldric calls for a vote
    compose(1, election_call="yes")
    compose(2)
    compose(3)
    client.post(f"/games/{meta.slug}/turns/process")
    _, state = open_game(tmp_path, meta.slug)
    assert state.election_pending_turn == state.turn_number + 1
    for kingdom_id in (1, 2, 3):
        text = report(1, kingdom_id)
        assert "called for an election." in text
        assert "Consquently, a vote for World Emperor will be held this turn." in text
        assert "ELECTION REPORT" not in text

    # turn 2: everyone may vote; all vote for Aldric
    page = client.get(f"/games/{meta.slug}/turns/2/compose").get_data(as_text=True)
    assert "An election was called last turn and is held this turn" in page
    for kingdom_id in (1, 2, 3):
        compose(kingdom_id, election_vote_for="1")
    client.post(f"/games/{meta.slug}/turns/process")
    _, state = open_game(tmp_path, meta.slug)
    assert state.emperor_kingdom_id == 1
    text = report(2, 2)
    assert "ELECTION REPORT" in text and "Consequently, a vote" not in text
    table = [line for line in text.splitlines() if " votes (" in line and "alignment" not in line]
    assert len(table) == 3
    assert "(100%)" in table[0]  # all three ballots counted for Aldric, not only the ones up to the winning one
    cast = [int(line.split()[1]) for line in table]
    assert int(table[0].split()[-3]) == sum(cast)  # "Votes Received" is what the "Votes Cast" column adds up to

    # turn 3: the final report
    for kingdom_id in (1, 2, 3):
        compose(kingdom_id)
    client.post(f"/games/{meta.slug}/turns/process")
    text = report(3, 2)
    assert "FINAL STANDINGS" in text and "ALIGNMENT REDUCTION" in text
    assert "Final Standings Game" in text and "Alignment   Race   Rank   Points   Tax Base  Treasury" in text
    assert "How the points were won" in text
    assert "(Good, no reduction): World Emperor 20" in text
    assert "(Evil, 48% less)" in text and "(Neutral, 40% less)" in text


def _endgame_game(tmp_path):
    client = _client(tmp_path)
    meta = create_game(tmp_path, "Endgame")
    _add_king(client, meta.slug, "Aldric", "HUMAN", "GOOD")
    _add_king(client, meta.slug, "Elara", "ELVEN", "NEUTRAL")
    _add_king(client, meta.slug, "Borga", "DWARVEN", "EVIL")
    client.post(f"/games/{meta.slug}/world", data={"seed": "1"})
    _, state = open_game(tmp_path, meta.slug)
    next(p for p in state.provinces.values() if p.owner_kingdom_id == 1).tax = 60
    save_game(tmp_path, meta.slug, state)

    def compose(kingdom_id, **fields):
        _, current = open_game(tmp_path, meta.slug)
        ids = [leader.leader_id for leader in kingdom_leaders_for_compose(current, kingdom_id)]
        form = _compose_form(ids, action=ActionCode.NO_ACTION)
        form.update(fields)
        response = client.post(f"/games/{meta.slug}/turns/{kingdom_id}/compose", data=form, follow_redirects=True)
        assert response.status_code == 200
        return response.get_data(as_text=True)

    def process():
        client.post(f"/games/{meta.slug}/turns/process")

    return client, meta, compose, process


def test_a_vote_nobody_wins_says_so_and_the_hub_announces_the_vote_turn(tmp_path):
    from ak_engine.webapp.turn_processing import load_turn_report

    client, meta, compose, process = _endgame_game(tmp_path)
    compose(1, election_call="yes")
    compose(2)
    compose(3)
    process()

    hub = client.get(f"/games/{meta.slug}/turns").get_data(as_text=True)
    assert "An election of the Emperor was called last turn" in hub

    # the caller does not vote: the other two vote for him, and what they weigh is far below half of the world's votes
    compose(1)
    compose(2, election_vote_for="1")
    compose(3, election_vote_for="1")
    process()

    _, state = open_game(tmp_path, meta.slug)
    assert state.emperor_kingdom_id is None and state.election_pending_turn is None
    text = "\n".join(load_turn_report(game_dir(tmp_path, meta.slug), 2, 2))
    assert "ELECTION REPORT" in text
    assert "No King won the votes needed to become Emperor" in text
    assert "An election of the Emperor was called last turn" not in client.get(f"/games/{meta.slug}/turns").get_data(as_text=True)
    # the vote is over and may be called again
    assert 'name="election_call"' in client.get(f"/games/{meta.slug}/turns/1/compose").get_data(as_text=True)
    assert "Not available: a vote" not in client.get(f"/games/{meta.slug}/turns/1/compose").get_data(as_text=True)


def test_once_an_emperor_reigns_the_compose_page_and_the_engine_refuse_another_call_for_a_vote(tmp_path):
    client, meta, compose, process = _endgame_game(tmp_path)
    compose(1, election_call="yes")
    compose(2)
    compose(3)
    process()
    for kingdom_id in (1, 2, 3):
        compose(kingdom_id, election_vote_for="1")
    process()
    _, state = open_game(tmp_path, meta.slug)
    assert state.emperor_kingdom_id == 1

    page = client.get(f"/games/{meta.slug}/turns/1/compose").get_data(as_text=True)
    assert "Not available: an Emperor already reigns." in page
    assert "an Emperor already reigns" in compose(1, election_call="yes")  # refused when saved, too

    # a move file that carries the call anyway (made elsewhere) changes nothing
    from ak_engine.models.kingdom import VOTE_TURN_SENTINEL
    from ak_engine.turn.emperor_election import process_election_turn
    from ak_engine.models.kingdom import KingdomMoveHeader

    header = KingdomMoveHeader(raw_fields=[27, 1, 0, 101, 1, VOTE_TURN_SENTINEL, 1])
    process_election_turn(state, {1: header}, state.turn_number + 1)
    assert state.election_pending_turn is None and state.emperor_kingdom_id == 1


def _army_form(army, home, **extra):
    data = {
        "army_type": army.army_type.name,
        "quality": army.quality.name,
        "kingdom_id": str(army.kingdom_id) if army.kingdom_id is not None else "",
        "location_x": str(home.x),
        "location_y": str(home.y),
    }
    data.update(extra)
    return data


def test_army_edit_page_offers_a_race_selector_with_the_current_race(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]

    html = client.get(f"/games/{meta.slug}/armies/{army.army_id}").get_data(as_text=True)

    assert 'name="race"' in html and "Automatic" in html and 'value="ELVEN"' in html


def test_save_army_sets_and_clears_the_race(tmp_path):
    from ak_engine.models.race import Race

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]
    url = f"/games/{meta.slug}/armies/{army.army_id}"

    client.post(url, data=_army_form(army, home, race="DWARVEN"))
    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[army.army_id].race is Race.DWARVEN

    client.post(url, data=_army_form(army, home))  # a form without the field leaves the race as it is
    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[army.army_id].race is Race.DWARVEN

    client.post(url, data=_army_form(army, home, race=""))  # "Automatic" clears it
    _, state = open_game(tmp_path, meta.slug)
    assert state.armies[army.army_id].race is None


def test_save_army_with_an_invalid_race_shows_an_error(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    army = state.armies_at(home)[0]

    response = client.post(
        f"/games/{meta.slug}/armies/{army.army_id}", data=_army_form(army, home, race="NOPE"), follow_redirects=True
    )

    assert b"valid race" in response.data


def test_add_army_form_has_a_race_selector_and_saves_the_chosen_race(tmp_path):
    from ak_engine.models.race import Race

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province

    html = client.get(f"/games/{meta.slug}/armies").get_data(as_text=True)
    assert 'name="race"' in html and "Automatic" in html

    before = set(state.armies)
    client.post(
        f"/games/{meta.slug}/armies/new",
        data={"army_type": "LEGION", "quality": "AVERAGE", "kingdom_id": "1", "location_x": str(home.x),
              "location_y": str(home.y), "race": "ORCISH"},
    )
    _, state = open_game(tmp_path, meta.slug)
    new_ids = set(state.armies) - before
    assert len(new_ids) == 1 and state.armies[new_ids.pop()].race is Race.ORCISH


def test_add_army_without_a_race_leaves_it_to_be_derived_and_rejects_a_bad_one(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    home = state.kingdoms[1].home_province
    before = set(state.armies)
    base = {"army_type": "LEGION", "quality": "AVERAGE", "kingdom_id": "1", "location_x": str(home.x),
            "location_y": str(home.y)}

    client.post(f"/games/{meta.slug}/armies/new", data=base)
    _, state = open_game(tmp_path, meta.slug)
    assert [state.armies[i].race for i in set(state.armies) - before] == [None]

    response = client.post(f"/games/{meta.slug}/armies/new", data={**base, "race": "NOPE"}, follow_redirects=True)
    assert b"valid race" in response.data


# -- Nested editors at any depth (X hires Y, Y hires Z, ...) ----------------------------------------------------------


def test_nested_editor_fragment_offers_only_the_phases_after_the_triggering_row(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    response = client.get(
        f"/games/{meta.slug}/turns/1/compose/nested_editor"
        "?prefix=hire_nested_hire_nested&leader_id=7&path=0_1&start=1"
    )

    assert response.status_code == 200
    html = response.data.decode()
    assert 'class="data-table compose-nested-plan"' in html
    # Field names of the third level: <prefix>_<field>_<leader>_<path>_<phase>.
    assert 'name="hire_nested_hire_nested_action_7_0_1_2"' in html
    assert 'name="hire_nested_hire_nested_action_7_0_1_4"' in html
    assert 'name="hire_nested_hire_nested_action_7_0_1_1"' not in html
    assert 'name="hire_nested_hire_nested_action_7_0_1_0"' not in html
    # ... and that editor itself can open the next one.
    assert 'data-prefix="hire_nested_hire_nested_hire_nested"' in html
    assert 'data-path="0_1_2"' in html


def test_nested_editor_fragment_has_no_further_editor_in_the_last_phase(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    html = client.get(
        f"/games/{meta.slug}/turns/1/compose/nested_editor"
        "?prefix=hire_nested_cast_nested&leader_id=7&path=2_3&start=3"
    ).data.decode()

    assert 'name="hire_nested_cast_nested_action_7_2_3_4"' in html
    assert "compose-nested-deeper" not in html.split('name="hire_nested_cast_nested_action_7_2_3_4"')[1].split("</tr>")[0]


@pytest.mark.parametrize(
    "query",
    [
        "prefix=hire_nested&leader_id=7&path=0_1&start=1",  # one level only: the page itself renders that one
        "prefix=hire_nested_evil&leader_id=7&path=0_1&start=1",
        "prefix=hire_nested_hire_nested&leader_id=7&path=0&start=1",
        "prefix=hire_nested_hire_nested&leader_id=7&path=0_1&start=4",
        "prefix=hire_nested_hire_nested&path=0_1&start=1",
        'prefix="><script>&leader_id=7&path=0_1&start=1',
    ],
)
def test_nested_editor_fragment_refuses_a_malformed_request(tmp_path, query):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    assert client.get(f"/games/{meta.slug}/turns/1/compose/nested_editor?{query}").status_code == 400


def test_the_compose_page_gives_each_nested_row_a_placeholder_for_the_next_editor(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)

    html = _page_with_editors(client, meta.slug).data.decode()

    assert (
        f'data-prefix="hire_nested_hire_nested" data-leader-id="{king.leader_id}" data-path="0_1" data-start="1"' in html
    )
    assert f'data-prefix="cast_nested_use_mi_nested" data-leader-id="{king.leader_id}" data-path="1_2" data-start="2"' in html
    # The nested row's own Hire target / Charm / Resurrection selects trigger the next editor.
    assert (
        f'class="compose-nested-hero-field compose-nested-trigger" data-hero-field="hire_target" '
        f'name="hire_nested_hire_target_{king.leader_id}_0_1"' in html
    )


def test_turns_compose_save_three_levels_x_hires_y_who_hires_z(tmp_path):
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    y_id = max(state.leaders) + 1
    z_id = y_id + 1
    state.add_leader(LeaderState(y_id, None, "Hero Y", king.location))
    state.add_leader(LeaderState(z_id, None, "Hero Z", king.location))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]

    k = king.leader_id
    form = _compose_form(roster_ids)
    form[f"action_{k}_0"] = str(int(ActionCode.HIRE))
    form[f"hire_target_{k}_0"] = str(y_id)
    form[f"hire_gold_{k}_0"] = "2"
    form[f"hire_nested_action_{k}_0_1"] = str(int(ActionCode.HIRE))
    form[f"hire_nested_hire_target_{k}_0_1"] = str(z_id)
    form[f"hire_nested_hire_gold_{k}_0_1"] = "3"
    form[f"hire_nested_hire_nested_action_{k}_0_1_2"] = str(int(ActionCode.WAIT))

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == k)
    y_plan = king_block.plan.segments[0].phases["P0"].nested_plan
    assert y_plan.leader_id == y_id
    y_hire = y_plan.segments[0].phases["P1"]
    assert (y_hire.action, y_hire.obj) == (ActionCode.HIRE, z_id)
    assert y_hire.nested_plan.leader_id == z_id
    assert y_hire.nested_plan.segments[0].phases["P2"].action is ActionCode.WAIT


def test_turns_compose_nested_recruit_accepts_a_hand_typed_hero_number(tmp_path):
    # User request (2026-12-16): the Recruit commander box also exists in the nested editor of a hired Hero, so the Hero hired
    # a moment ago can lead the units the new Hero recruits.
    from ak_engine.models.army_type import ARMY_TYPE_BY_ORDINAL
    from ak_engine.models.game_state import LeaderState
    from ak_engine.parser.k1_moves import parse_k1_moves_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    hero_id = max(state.leaders) + 1
    second_id = hero_id + 1
    state.add_leader(LeaderState(hero_id, None, "Free Hero", king.location))
    state.add_leader(LeaderState(second_id, None, "Other Free Hero", king.location))
    save_game(tmp_path, meta.slug, state)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    recruit_type = next(
        str(ordinal)
        for ordinal, army_type in ARMY_TYPE_BY_ORDINAL.items()
        if army_type is ArmyType.BOWMEN
    )

    form = _compose_form(roster_ids)
    k = king.leader_id
    form[f"action_{k}_0"] = str(int(ActionCode.HIRE))
    form[f"hire_target_{k}_0"] = str(hero_id)
    form[f"hire_gold_{k}_0"] = "3"
    form[f"hire_nested_action_{k}_0_1"] = str(int(ActionCode.RECRUIT))
    form[f"hire_nested_recruit_target_{k}_0_1"] = ""
    form[f"hire_nested_recruit_target_number_{k}_0_1"] = str(second_id)
    form[f"hire_nested_recruit_type_{k}_0_1_0"] = recruit_type

    response = client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    assert response.status_code == 200
    saved = game_dir(tmp_path, meta.slug) / "moves" / "turn_1" / "AKThird_CampaignT1.K1"
    kingdom = parse_k1_moves_file(saved)
    king_block = next(leader for leader in kingdom.leaders if leader.leader_id == k)
    hire_phase = king_block.plan.segments[0].phases["P0"]
    recruit_phase = hire_phase.nested_plan.segments[0].phases["P1"]
    assert recruit_phase.action is ActionCode.RECRUIT
    assert recruit_phase.obj == second_id


def test_turns_hub_modify_button_reopens_the_composer_with_the_saved_fields(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    king = next(leader for leader in state.leaders.values() if leader.kingdom_id == 1 and leader.is_king)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    form = _compose_form(roster_ids)
    form[f"action_{king.leader_id}_2"] = str(int(ActionCode.EXPLORE))

    hub_before = client.get(f"/games/{meta.slug}/turns")
    assert b">Modify<" not in hub_before.data  # nothing saved yet

    client.post(f"/games/{meta.slug}/turns/1/compose", data=form, follow_redirects=True)

    hub = client.get(f"/games/{meta.slug}/turns")
    assert b">View<" in hub.data and b">Remove<" in hub.data and b">Modify<" in hub.data
    assert f"/turns/1/compose?modify=1".encode() in hub.data

    page = client.get(f"/games/{meta.slug}/turns/1/compose?modify=1")
    assert page.status_code == 200
    assert b'id="compose-modify-form"' in page.data
    assert f'"action_{king.leader_id}_2": "{int(ActionCode.EXPLORE)}"'.encode() in page.data
    assert b"Modifying the moves already saved" in page.data
    # the plain page has no saved fields in it
    plain = client.get(f"/games/{meta.slug}/turns/1/compose")
    assert b'id="compose-modify-form"' not in plain.data


def test_turns_modify_without_saved_composer_fields_says_so(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    page = client.get(f"/games/{meta.slug}/turns/1/compose?modify=1")

    assert b"nothing to modify" in page.data
    assert b'id="compose-modify-form"' not in page.data


def test_removing_the_saved_moves_also_forgets_the_composer_fields(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    roster_ids = [leader.leader_id for leader in kingdom_leaders_for_compose(state, 1)]
    client.post(f"/games/{meta.slug}/turns/1/compose", data=_compose_form(roster_ids), follow_redirects=True)

    client.post(f"/games/{meta.slug}/turns/1/remove", follow_redirects=True)

    page = client.get(f"/games/{meta.slug}/turns/1/compose?modify=1")
    assert b"nothing to modify" in page.data


def test_leader_item_transfer_hands_the_same_item_to_another_character(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(f"/games/{meta.slug}/leaders/1/items/new", data={"treasure": "WAND_FIREBALL", "charges": "4"})
    _, state = open_game(tmp_path, meta.slug)
    item = state.items_held_by(1)[0]
    other_id = next(leader_id for leader_id in state.leaders if leader_id != 1)

    page = client.get(f"/games/{meta.slug}/leaders/1")
    assert b"Transfer" in page.data

    response = client.post(
        f"/games/{meta.slug}/leaders/1/items/{item.item_id}/transfer",
        data={"target_leader_id": str(other_id)},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    assert state.items[item.item_id].owner_leader_id == other_id
    assert state.items[item.item_id].charges == 4  # the same item, not a copy
    assert not state.items_held_by(1)


def test_leader_item_transfer_refuses_a_bad_target_or_somebody_elses_item(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(f"/games/{meta.slug}/leaders/1/items/new", data={"treasure": "GOLD_HOARD_HUGE"})
    _, state = open_game(tmp_path, meta.slug)
    item = state.items_held_by(1)[0]
    other_id = next(leader_id for leader_id in state.leaders if leader_id != 1)

    for target in ("", "abc", "1", "99999"):
        client.post(f"/games/{meta.slug}/leaders/1/items/{item.item_id}/transfer", data={"target_leader_id": target})
    # an item the character does not hold is not moved through his page
    client.post(f"/games/{meta.slug}/leaders/{other_id}/items/{item.item_id}/transfer", data={"target_leader_id": "1"})

    _, state = open_game(tmp_path, meta.slug)
    assert state.items[item.item_id].owner_leader_id == 1


def test_nested_editors_offer_the_special_encounter_plan_of_the_joining_character(tmp_path):
    # 2026-12-17: the plan of a hero hired / charmed / resurrected during the turn is composed on the same page, at
    # every depth (the first level has it inline, a deeper one in the fragment).
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    fragment = client.get(
        f"/games/{meta.slug}/turns/1/compose/nested_editor"
        "?prefix=hire_nested_hire_nested&leader_id=7&path=0_1&start=1"
    ).data.decode()
    assert 'name="hire_nested_hire_nested_nsep_tactic_7_0_1_0"' in fragment
    assert 'name="hire_nested_hire_nested_nsep_tactic_say_7_0_1_0"' in fragment
    assert 'name="hire_nested_hire_nested_nsep_tactic_give_item_7_0_1_0"' in fragment

    page = _page_with_editors(client, meta.slug).data.decode()
    leader_id = 1
    for prefix in ("hire_nested", "cast_nested", "use_mi_nested"):
        assert f'name="{prefix}_nsep_tactic_{leader_id}_0_0"' in page, prefix


# -- "Crea il nuovo Re" without Talents: the Heir stays an Heir, so the dead King can still be resurrected ([2.1]) -------------


def test_the_new_king_page_offers_the_no_talents_option(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_a_dead_king(tmp_path, client)

    response = client.get(f"/games/{meta.slug}/turns/kingdoms/2/new-king")

    assert b'name="no_talents"' in response.data


def test_creating_the_new_king_without_talents_keeps_the_heir_resurrectable(tmp_path):
    from ak_engine.turn.cast_execution import is_unfinalized_royal_heir

    client = _client(tmp_path)
    meta = _game_with_a_dead_king(tmp_path, client)
    _, before = open_game(tmp_path, meta.slug)
    skills_before = list(before.leaders[2].skills.raw_values)

    response = client.post(
        f"/games/{meta.slug}/turns/kingdoms/2/new-king",
        data={"no_talents": "on", "name": "", "sex": "FEMALE", "temper": "BRAVE", "heir_talent_MELEE": "2", "heir_talent_SAGE": "2"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    _, state = open_game(tmp_path, meta.slug)
    heir = state.leaders[2]
    assert heir.is_royal_heir and is_unfinalized_royal_heir(heir)  # still an Heir: Resurrection still works
    assert list(heir.skills.raw_values) == skills_before  # no Talent given, whatever the form said
    assert heir.sex == Sex.FEMALE and heir.temper == Temper.BRAVE
    assert 2 in state.dead_leaders
    assert b"Crea il nuovo Re" in response.data  # the King can still be created later


def test_the_heir_without_talents_can_be_finalized_later_or_resurrected(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_a_dead_king(tmp_path, client)
    client.post(
        f"/games/{meta.slug}/turns/kingdoms/2/new-king",
        data={"no_talents": "on", "name": "Little One", "sex": "MALE", "temper": "BRAVE"},
    )
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[2].name == "Little One" and state.leaders[2].is_royal_heir

    client.post(f"/games/{meta.slug}/turns/kingdoms/2/new-king", data=_new_king_form(name="Heiress"), follow_redirects=True)
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[2].name == "Heiress" and not state.leaders[2].is_royal_heir


def test_the_leader_edit_form_can_also_keep_the_heir_without_talents(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    client.post(f"/games/{meta.slug}/leaders/1/status", data={"is_royal_heir": "on"})
    _, before = open_game(tmp_path, meta.slug)
    skills_before = list(before.leaders[1].skills.raw_values)

    client.post(
        f"/games/{meta.slug}/leaders/1/finalize-heir",
        data={"no_talents": "on", "name": "", "temper": "BERSERK", "sex": "MALE", "heir_talent_MELEE": "2"},
        follow_redirects=True,
    )

    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].is_royal_heir and state.leaders[1].temper == Temper.BERSERK
    assert list(state.leaders[1].skills.raw_values) == skills_before


def test_the_compose_page_shows_the_order_number_next_to_each_character(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    html = client.get(f"/games/{meta.slug}/turns/1/compose").get_data(as_text=True)

    import re

    assert re.search(r'<h3 id="compose-leader-1">[^<]*\(#1\)[^<]*\(King\)</h3>', html)


def test_a_call_for_vote_without_the_share_needed_is_allowed_and_the_report_says_no_vote_follows(tmp_path):
    # User ruling 2026-12-20: calling is always allowed (the Kings count themselves); below the threshold nothing happens, and
    # the report says who called and that no vote will be held. A real report of a successful call reads: "Note: Kings owning
    # 86% of the world's tax base called for an election. Consquently, a vote for World Emperor will be held this turn."
    from ak_engine.webapp.turn_processing import load_turn_report

    client, meta, compose, process = _endgame_game(tmp_path)
    _, state = open_game(tmp_path, meta.slug)
    for province in state.provinces.values():
        if province.owner_kingdom_id == 1:
            province.tax = 1
    for province in state.provinces.values():
        if province.owner_kingdom_id == 2:
            province.tax = 60
    save_game(tmp_path, meta.slug, state)

    page = client.get(f"/games/{meta.slug}/turns/1/compose").get_data(as_text=True)
    assert "<select name=\"election_call\">" in page  # not disabled
    assert "A call is always allowed" in page

    compose(1, election_call="yes")
    compose(2)
    compose(3)
    process()

    _, state = open_game(tmp_path, meta.slug)
    assert state.election_pending_turn is None  # no vote scheduled
    for kingdom_id in (1, 2, 3):
        text = "\n".join(load_turn_report(game_dir(tmp_path, meta.slug), 1, kingdom_id))
        assert "ELECTION STATUS" in text
        assert re.search(r"Note: Kings owning \d+% of the world's tax base called for an election\.", text)
        assert "No vote for World Emperor will be held next turn." in text
        assert "a vote for World Emperor will be held this turn" not in text


def test_the_report_of_the_vote_turn_tells_the_election_the_coronation_and_ranks_every_king(tmp_path):
    # The turn the Emperor is elected: ELECTION REPORT (every ballot), IMPERIAL OFFICE REPORT ("The world has finally been united
    # under the rule of one Emperor"), the alignment reduction and the FINAL STANDINGS with the points of every King -- in the
    # report of every Kingdom, in that very turn (REPORTS.PAS prints the standings as soon as ``emp < No_King``).
    from ak_engine.webapp.turn_processing import load_turn_report

    client, meta, compose, process = _endgame_game(tmp_path)
    compose(1, election_call="yes")
    compose(2)
    compose(3)
    process()
    for kingdom_id in (1, 2, 3):
        compose(kingdom_id, election_vote_for="1")
    process()

    _, state = open_game(tmp_path, meta.slug)
    assert state.emperor_kingdom_id == 1
    for kingdom_id in (1, 2, 3):
        text = "\n".join(load_turn_report(game_dir(tmp_path, meta.slug), 2, kingdom_id))
        assert "ELECTION REPORT" in text and "A vote was held this turn" in text
        assert "The world has finally been united under the rule of one Emperor" in text and "owe their allegiance to Aldric" in text
        assert "FINAL STANDINGS" in text and "ALIGNMENT REDUCTION" in text
        standings = [line for line in text.splitlines() if re.match(r"(Aldric|Elara|Borga)\s+\w+\s+\w+\s+\d\s+[\d.]+\s+\d+\s+\d+", line)]
        assert len(standings) == 3  # one row for every King, with rank, points, tax base and treasury
        assert standings[0].startswith("Aldric") and standings[0].split()[3] == "1"


def test_the_compose_page_carries_no_editor_for_a_hired_character_until_one_is_asked_for(tmp_path):
    # User-requested 2026-12-23: they, the hidden rows of the plans and the indentation made the page of a new game 42 MB.
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    page = client.get(f"/games/{meta.slug}/turns/1/compose").data.decode()

    assert '<table class="data-table compose-nested-plan">' not in page
    assert len(_EDITOR_PLACE.findall(page)) == 12 * page.count('name="action_') // 5  # Hire, Cast, Use_MI in P0..P3
    assert "\n  " not in page
    assert len(page) < 6_000_000


@pytest.mark.parametrize("query", ("prefix=hire_nested&path=0_1", "prefix=hire_nested_hire_nested&path=0"))
def test_nested_editor_fragment_needs_one_trigger_phase_for_each_level(tmp_path, query):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)

    url = f"/games/{meta.slug}/turns/1/compose/nested_editor?{query}&leader_id=7&start=1"

    assert client.get(url).status_code == 400
