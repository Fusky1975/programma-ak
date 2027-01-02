"""ATHAR basic, the player's move sheet (user request 2027-01-02): what it may show, and the file it sends back."""

from __future__ import annotations

import html
import io
import json
import re
import subprocess
from pathlib import Path

import pytest

from ak_engine.models.enums import ActionCode
from ak_engine.webapp.games import game_dir, open_game
from ak_engine.webapp.player_sheet import PLAYER_FILE_MARKER, InvalidPlayerFileError, player_view, read_player_file
from ak_engine.webapp.turn_processing import load_composed_form, uploaded_move_files
from test_compose_browser import _game, _node_environment

SCRIPT = Path(__file__).parent / "browser" / "player_sheet.js"


def _sheet(app, slug: str, kingdom_id: int = 1) -> str:
    response = app.test_client().get(f"/games/{slug}/turns/{kingdom_id}/player_sheet")
    assert response.status_code == 200
    assert response.headers["Content-Disposition"] == f"attachment; filename=ATHAR-basic-Browser-T1-K{kingdom_id}.html"
    return response.get_data(as_text=True)


def _named(page: str, names) -> list[str]:
    return sorted(n for n in names if re.search(r"(?<!\w)" + re.escape(html.escape(n)) + r"(?!\w)", page))


def _upload(app, slug: str, content: str):
    client = app.test_client()
    data = {"move_file": (io.BytesIO(content.encode("utf-8")), "AKBrowserT1.K1")}
    response = client.post(f"/games/{slug}/turns/upload", data=data)
    return html.unescape(client.get(response.headers["Location"]).get_data(as_text=True))


def _file(**changes) -> str:
    sheet = {"game": "Browser", "turn": 1, "kingdom": 1, "form": {}, **changes}
    return f"{PLAYER_FILE_MARKER}\n{json.dumps(sheet)}"


def test_the_sheet_names_only_what_its_kingdom_knows(tmp_path):
    app, slug, _ = _game(tmp_path)
    _, state = open_game(tmp_path, slug)
    view = player_view(state, 1)
    page = _sheet(app, slug)

    others = {one.name for one in state.leaders.values()} - {one.name for one in view.leaders.values()}
    unknown = {p.name for p in state.provinces.values() if p.name} - {p.name for p in view.provinces.values()}
    assert "Aldric" in page and "Elara" in others and unknown
    assert _named(page, others) == [] and _named(page, unknown) == []
    assert set(view.features) <= {key for key, f in state.features.items() if f.discovery_level(1) > 0}
    assert all(feature.guardian_monster is None for feature in view.features.values())
    assert "GM Interface" not in page
    # the game itself is untouched by making the sheet
    _, after = open_game(tmp_path, slug)
    assert (len(after.leaders), len(after.provinces), len(after.features)) == (
        len(state.leaders), len(state.provinces), len(state.features))


def test_the_players_file_becomes_a_move_file_the_gm_can_modify(tmp_path):
    app, slug, codes = _game(tmp_path)
    king = codes["leader"]
    form = {f"action_{king}_0": str(int(ActionCode.EXPLORE))}

    page = _upload(app, slug, _file(form=form))

    assert "the player's moves are loaded" in page
    directory = game_dir(tmp_path, slug)
    _, state = open_game(tmp_path, slug)
    saved = uploaded_move_files(directory, state.turn_number, state.kingdoms.keys())[1]
    assert f"P0 : {int(ActionCode.EXPLORE)} " in saved.read_text(encoding="utf-8")
    assert load_composed_form(directory, state.turn_number, 1) == form


@pytest.mark.parametrize("content, why", [
    (_file(turn=7), "these are the moves of turn 7"),
    (_file(game="Another"), "belong to another game"),
    (_file(kingdom=9), "belong to another game"),
    (f"{PLAYER_FILE_MARKER}\n{{broken", "is damaged"),
    (_file(form=[1]), "is damaged"),
])
def test_a_file_that_does_not_fit_the_turn_is_refused(tmp_path, content, why):
    app, slug, _ = _game(tmp_path)

    assert why in _upload(app, slug, content)
    _, state = open_game(tmp_path, slug)
    assert uploaded_move_files(game_dir(tmp_path, slug), state.turn_number, state.kingdoms.keys()) == {}


def test_an_ordinary_move_file_is_not_taken_for_a_players_file():
    assert read_player_file(b"    This moves file contains the moves of your King\n") is None
    with pytest.raises(InvalidPlayerFileError):
        read_player_file(f"{PLAYER_FILE_MARKER}\n[]".encode())


def test_the_sheet_in_a_browser_saves_and_reopens_its_file(tmp_path):
    environment = _node_environment()
    if environment is None:
        pytest.skip("Node with Playwright is not installed")
    app, slug, codes = _game(tmp_path)
    _, state = open_game(tmp_path, slug)
    here = state.leaders[codes["leader"]].location
    column = here.x + 1 if here.x + 1 < state.board_width else here.x - 1
    codes["province"] = f"{column * 100 + here.y:04d}"
    page = tmp_path / "sheet.html"
    page.write_text(_sheet(app, slug), encoding="utf-8")
    saved = tmp_path / "moves.ak"

    done = subprocess.run(
        ["node", str(SCRIPT), page.as_uri(), str(saved), json.dumps(codes)],
        env=environment, capture_output=True, text=True, timeout=240,
    )
    if done.returncode == 3:
        pytest.skip(f"the browser does not start here: {done.stderr[:200]}")
    assert done.returncode == 0, done.stderr
    seen = json.loads(done.stdout.splitlines()[-1])

    assert seen == {"file": "AKBrowserT1.K1", "differ": [], "missing": "0", "errors": []}
    assert "moves are loaded" in _upload(app, slug, saved.read_text(encoding="utf-8"))
    king, hero = codes["leader"], codes["hero"]
    moves = uploaded_move_files(game_dir(tmp_path, slug), 1, state.kingdoms.keys())[1].read_text(encoding="utf-8")
    # Move to the typed province, then the Hire with the newcomer's own Move, then the typed Challenge
    assert f"P0 : {codes['move']} " in moves and f"P1 : {codes['hire']} {hero} 2 AP: " in moves
    assert f"P2 : {codes['challenge']} {codes['other']} " in moves
