"""Tests for webapp/map_image.py -- the MA file, a Kingdom's colour hex map (2026-12-31)."""

from __future__ import annotations

import io
import math
import zipfile

import pytest
from PIL import Image

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.turn.combat import Quality
from ak_engine.turn.movement import MapBounds, neighbors
from ak_engine.webapp import map_image
from ak_engine.webapp.games import ma_filename
from ak_engine.webapp.map_image import build_map, first_column, hex_centre, kingdom_map_jpeg, outer_sides

HOME = HexCoord(4, 4)
THEIRS = HexCoord(5, 4)
UNSEEN = HexCoord(3, 4)


def _state() -> GameState:
    state = GameState(board_width=10, board_height=9)
    for kingdom_id in (1, 2):
        state.add_kingdom(KingdomState(kingdom_id, f"K{kingdom_id}", Race.HUMAN, Alignment.NEUTRAL, HOME))
    state.add_leader(LeaderState(1, 1, "Arthur", HOME, is_king=True))
    state.add_leader(LeaderState(2, 2, "Mordred", THEIRS, is_king=True))
    for coord, owner, known in ((HOME, 1, 100), (THEIRS, 2, 20), (UNSEEN, 2, 0)):
        province = ProvinceState(coord, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=owner, tax=5, name=f"P{coord.x}")
        province.recruit_type_1 = ArmyType.LEGION
        if known:
            province.explored_percent_by_kingdom = {1: known}
        state.add_province(province)
    state.add_army(ArmyState(1, 1, ArmyType.LEGION, Quality.AVERAGE, HOME, commanded_by=1))
    state.add_army(ArmyState(2, 1, ArmyType.LEGION, Quality.AVERAGE, HOME))
    state.add_army(ArmyState(3, 2, ArmyType.BOWMEN, Quality.AVERAGE, THEIRS, commanded_by=2))
    return state


def _cell(data, coord):
    return next(cell for cell in data.provinces if cell.coord == coord)


def test_the_map_shows_the_known_provinces_and_only_outlines_the_others():
    data = build_map(_state(), 1)

    assert [cell.coord for cell in data.provinces] == [HOME, THEIRS]
    assert UNSEEN in data.unknown


def test_a_province_reads_like_the_report_map():
    data = build_map(_state(), 1)

    home, theirs = _cell(data, HOME), _cell(data, THEIRS)
    assert (home.code, home.ruler, home.race, home.recruits, home.status, home.explored, home.is_home) == (
        "0404", "Arthur(1)", "Humans", "Le", "Tax: 5", 100, True,
    )
    # Somebody else's tax is only a word.
    assert (theirs.ruler, theirs.status, theirs.explored, theirs.is_home) == ("Mordred(2)", "Prosperous", 20, False)
    assert data.kings == [(1, "Arthur"), (2, "Mordred")]
    assert data.troops == [("Le", "Legion")]  # the key to the codes written on the map


def test_an_independent_province_shows_its_race_troops_and_the_hero_commanding_it():
    state = _state()
    free = HexCoord(4, 5)
    province = ProvinceState(free, Terrain.DESERT, Race.HUMAN, owner_kingdom_id=None, tax=1, name="Erg")
    province.recruit_type_1 = ArmyType.BOWMEN
    province.explored_percent_by_kingdom = {1: 1}
    state.add_province(province)
    state.add_leader(LeaderState(67, None, "York", free))
    state.add_army(ArmyState(9, None, ArmyType.BOWMEN, Quality.AVERAGE, free, commanded_by=67))

    cell = _cell(build_map(state, 1), free)

    assert (cell.ruler, cell.race, cell.recruits, cell.status) == ("York(67)", "Humans", "Bo", "Poor")


@pytest.mark.parametrize("enhanced", [False, True])
def test_an_illusory_terrain_fools_the_others_but_not_its_caster_or_the_owner(enhanced):
    state = _state()
    state.add_kingdom(KingdomState(3, "K3", Race.HUMAN, Alignment.NEUTRAL, HOME))
    province = state.provinces[THEIRS]  # owned by Kingdom 2; Kingdom 3 cast the illusion, Kingdom 1 is fooled
    province.explored_percent_by_kingdom = {1: 20, 3: 20}
    province.illusory_terrain = Terrain.SEA
    province.illusory_terrain_enhanced = enhanced
    province.illusory_terrain_by_kingdom_id = 3

    fooled = _cell(build_map(state, 1), THEIRS)
    people = ("no races", "") if enhanced else ("Humans", "Le")

    assert (fooled.terrain, fooled.race, fooled.recruits) == (Terrain.SEA, *people)
    for undeceived in (2, 3):
        cell = _cell(build_map(state, undeceived), THEIRS)
        assert (cell.terrain, cell.race, cell.recruits) == (Terrain.PLAINS, "Humans", "Le")


def test_only_ones_own_heroes_and_armies_are_placed():
    data = build_map(_state(), 1)

    home, theirs = _cell(data, HOME), _cell(data, THEIRS)
    assert home.heroes == [("Arthur (1)", True)]
    assert home.units == "2 Le"
    assert home.armies == [("Arthur", ["1 Legion"]), ("Garrison", ["1 Legion"])]
    assert (theirs.heroes, theirs.armies, theirs.units) == ([], [], "")


def test_a_special_place_shows_once_found():
    state = _state()
    state.add_feature(Feature(7, THEIRS, FeatureType.DUNGEON, discovered_by_kingdom={1: 1}))
    state.add_feature(Feature(8, THEIRS, FeatureType.DUNGEON, discovered_by_kingdom={2: 3}))

    assert [number for number, _kind in _cell(build_map(state, 1), THEIRS).places] == [7]


@pytest.mark.parametrize("coord", [HexCoord(4, 4), HexCoord(4, 5), HexCoord(0, 4), HexCoord(9, 5)])
def test_every_neighbour_of_the_engine_is_drawn_touching(coord):
    # The world wraps east to west: a map that starts in the middle of it still keeps neighbours together.
    width = 10
    near = neighbors(coord, MapBounds(width, 9))
    start = first_column({coord.x, *(one.x for one in near)}, width)
    x, y = hex_centre(coord, start, 0, width)

    for one in near:
        other_x, other_y = hex_centre(one, start, 0, width)
        assert math.hypot(other_x - x, other_y - y) == pytest.approx(math.sqrt(3) * map_image.HEX_RADIUS)


@pytest.mark.parametrize("y", [4, 5])  # the two kinds of row
def test_a_realm_is_bordered_only_on_the_outside(y):
    here = HexCoord(4, y)
    around = neighbors(here, MapBounds(10, 9))
    ally, stranger = around[0], around[1]
    owners = {coord: None for coord in around}
    owners |= {here: 1, ally: 1, stranger: 2}
    centres = {coord: hex_centre(coord, 0, 0, 10) for coord in owners}

    sides = outer_sides(owners, centres)

    assert sides[here].count(False) == 1  # only the side shared with its own Kingdom
    assert sides[ally].count(False) == 1
    open_side = sides[here].index(False)
    assert sides[ally].index(False) == (open_side + 3) % 6  # the same side, seen from the other province
    assert sides[stranger] == [True] * 6
    assert set(sides) == {here, ally, stranger}


def test_the_map_starts_after_the_widest_empty_stretch():
    assert first_column({28, 29, 0, 1}, 30) == 28
    assert first_column({3, 4, 9}, 30) == 3


def test_the_file_is_a_jpeg():
    state = _state()
    state.add_feature(Feature(7, HOME, FeatureType.DUNGEON, discovered_by_kingdom={1: 1}))

    picture = Image.open(io.BytesIO(kingdom_map_jpeg(state, 1, "Campaign", 3)))

    assert picture.format == "JPEG"
    assert picture.width >= 1500


def test_a_kingdom_that_knows_nothing_still_gets_a_file():
    state = GameState()
    state.add_kingdom(KingdomState(1, "K1", Race.HUMAN, Alignment.NEUTRAL, HOME))

    assert Image.open(io.BytesIO(kingdom_map_jpeg(state, 1, "Campaign", 0))).format == "JPEG"


def test_ma_filename():
    assert ma_filename("Third Campaign", 7, 2) == "MAThird_CampaignT7.K2.jpg"


def test_download_the_map_after_a_turn_and_keep_it_out_of_the_debug_bundle(tmp_path):
    from test_webapp_app import _client, _game_with_world, _upload_move_file

    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    turn_zero = client.get(f"/games/{meta.slug}/turn0/1/download/map")
    assert turn_zero.mimetype == "image/jpeg"
    assert 'filename="MAThird_CampaignT0.K1.jpg"' in turn_zero.headers["Content-Disposition"]

    _upload_move_file(client, meta.slug, "AK3__T1.K1")
    client.post(f"/games/{meta.slug}/turns/process")
    saved = list(tmp_path.glob("*/reports/turn_1/MAThird_CampaignT1.K1.jpg"))
    assert len(saved) == 1

    response = client.get(f"/games/{meta.slug}/turns/1/report/1/download/map")
    assert response.data == saved[0].read_bytes()
    assert 'filename="MAThird_CampaignT1.K1.jpg"' in response.headers["Content-Disposition"]

    # A turn processed before maps existed: the last one is drawn on request.
    saved[0].unlink()
    again = client.get(f"/games/{meta.slug}/turns/1/report/1/download/map")
    assert again.mimetype == "image/jpeg"

    names = zipfile.ZipFile(io.BytesIO(client.get(f"/games/{meta.slug}/export").data)).namelist()
    assert not [name for name in names if name.endswith(".jpg")]
    assert any("T2.K1" in name for name in names)  # the XK files are still there
