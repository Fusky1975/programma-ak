"""The Armies list of the GM editor shows each army's order number and its commander."""

from __future__ import annotations

from test_webapp_app import _client, _game_with_world

from ak_engine.webapp.games import open_game, save_game


def test_the_armies_list_shows_the_order_number_and_the_commander(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    led = next(army for army in state.armies.values() if army.commanded_by is not None and army.commanded_by in state.leaders)
    leader = state.leaders[led.commanded_by]
    unled = next(army for army in state.armies.values() if army is not led)
    unled.commanded_by = None
    orphan = next(army for army in state.armies.values() if army is not led and army is not unled)
    orphan.commanded_by = 9999
    save_game(tmp_path, meta.slug, state)

    page = client.get(f"/games/{meta.slug}/armies").data.decode()

    assert "<th>#</th>" in page and "<th>Commander</th>" in page
    assert f"<td>{led.army_id}</td>" in page
    assert f"{leader.name} (#{leader.leader_id})" in page
    assert "Garrison commander" in page
    assert "leader #9999 (not in the game)" in page
