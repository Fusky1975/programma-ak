"""The GM can play the last processed turn again (the state it started from is saved when a turn is processed)."""

from __future__ import annotations

import shutil

from test_webapp_app import _client, _game_with_world

from ak_engine.webapp.games import game_dir, open_game
from ak_engine.webapp.turn_processing import processed_turn_numbers, turn_start_snapshot_path


def _processed_game(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, before = open_game(tmp_path, meta.slug)
    treasuries_before = {k: kingdom.treasury for k, kingdom in before.kingdoms.items()}
    client.post(f"/games/{meta.slug}/turns/process")
    return client, meta, treasuries_before


def test_processing_a_turn_saves_the_state_it_started_from(tmp_path):
    _client_, meta, _ = _processed_game(tmp_path)

    assert turn_start_snapshot_path(game_dir(tmp_path, meta.slug), 1).is_file()


def test_the_hub_offers_the_replay_and_it_restores_the_turn(tmp_path):
    client, meta, treasuries_before = _processed_game(tmp_path)
    _, processed = open_game(tmp_path, meta.slug)
    assert processed.turn_number == 2
    assert processed_turn_numbers(game_dir(tmp_path, meta.slug)) == [1]

    hub = client.get(f"/games/{meta.slug}/turns")
    assert b"Replay Turn 1" in hub.data

    response = client.post(f"/games/{meta.slug}/turns/replay", follow_redirects=True)

    assert response.status_code == 200
    _, restored = open_game(tmp_path, meta.slug)
    assert restored.turn_number == 1
    assert {k: kingdom.treasury for k, kingdom in restored.kingdoms.items()} == treasuries_before
    assert processed_turn_numbers(game_dir(tmp_path, meta.slug)) == []  # the reports of the discarded run are gone
    assert b"Replay Turn" not in client.get(f"/games/{meta.slug}/turns").data  # nothing earlier to replay

    client.post(f"/games/{meta.slug}/turns/process")  # and the turn can be processed again
    _, again = open_game(tmp_path, meta.slug)
    assert again.turn_number == 2
    assert processed_turn_numbers(game_dir(tmp_path, meta.slug)) == [1]


def test_a_turn_processed_before_the_snapshot_existed_cannot_be_replayed(tmp_path):
    client, meta, _ = _processed_game(tmp_path)
    shutil.rmtree(game_dir(tmp_path, meta.slug) / "turn_start")

    assert b"Replay Turn" not in client.get(f"/games/{meta.slug}/turns").data
    response = client.post(f"/games/{meta.slug}/turns/replay", follow_redirects=True)

    assert b"Nothing to replay" in response.data
    _, state = open_game(tmp_path, meta.slug)
    assert state.turn_number == 2
