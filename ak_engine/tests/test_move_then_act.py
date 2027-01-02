"""March somewhere, then act on someone there (user ruling 2027-01-02): the composer takes a character who is not with the
acting one when the turn starts, and turn processing decides -- telling it in the report when they are still apart."""

from __future__ import annotations

import html
import io
import json
import re

import pytest

from ak_engine.models.enums import ActionCode, Maneuver
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.webapp.games import game_dir, open_game, save_game
from ak_engine.webapp.player_sheet import PLAYER_FILE_MARKER
from ak_engine.webapp.turn_processing import process_and_save_current_turn
from test_compose_browser import _game


def _play(tmp_path, *, march: bool) -> str:
    """The King (Move, Encounter, Give) and the other King waiting in the next province; the first King's report."""

    app, slug, codes = _game(tmp_path)
    _, state = open_game(tmp_path, slug)
    king = codes["leader"]
    other = next(one.leader_id for one in state.leaders.values() if one.is_king and one.kingdom_id == 2)
    here = state.leaders[king].location
    there = next(
        spot for spot in (HexCoord(here.x + dx, here.y + dy) for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)))
        if spot in state.provinces and state.provinces[spot].terrain is not Terrain.SEA
    )
    state.leaders[other].location = there
    save_game(tmp_path, slug, state)
    wait = str(int(ActionCode.WAIT))
    form = {f"action_{one.leader_id}_{n}": wait for one in state.leaders.values() if one.kingdom_id == 1 for n in range(5)}
    form |= {
        f"action_{king}_0": str(int(ActionCode.LMOVE if march else ActionCode.EXPLORE)),
        f"move_target_{king}_0": f"{there.x},{there.y}" if march else "",
        f"action_{king}_1": str(int(ActionCode.CHALLENGE)),
        f"challenge_target_number_{king}_1": str(other),
        f"challenge_tactic_{king}_1_0": str(int(Maneuver.TALK)),
        f"action_{king}_2": str(int(ActionCode.TRADE)),
        f"trade_recipient_number_{king}_2": str(other),
        f"trade_gift_{king}_2": "gold",
        f"trade_gold_{king}_2": "5",
    }
    sheet = {"game": "Browser", "turn": 1, "kingdom": 1, "form": form}
    client = app.test_client()
    data = {"move_file": (io.BytesIO(f"{PLAYER_FILE_MARKER}\n{json.dumps(sheet)}".encode()), "AKBrowserT1.K1")}
    response = client.post(f"/games/{slug}/turns/upload", data=data)
    assert "error=" not in response.headers["Location"]
    _, state = open_game(tmp_path, slug)
    outcome = process_and_save_current_turn(tmp_path, slug, state, game_dir(tmp_path, slug))
    entries = [e for e in outcome.results if e.leader_id == king]
    assert [e.error for e in entries if e.error] == []
    report = client.get(f"/games/{slug}/turns/1/report/1")
    assert report.status_code == 200
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", report.get_data(as_text=True))).split())


@pytest.mark.parametrize("march", [True, False])
def test_an_order_on_a_character_of_another_province_is_carried_out_once_there(tmp_path, march):
    report = _play(tmp_path, march=march)

    assert ("could not find" in report) is not march
    assert ("because they are in different provinces" in report) is not march
    assert ("encountered Elara" in report) is march
    assert ("to Elara 5 gold" in report) is march  # "gave" or "donated", as the report likes
