"""The Compose Moves page in a real browser: the fields made on demand (a hired hero's own orders, the later rows of a
plan) are saved, and "Modify" followed by Save writes the very same moves. Skipped where Node or Playwright is missing."""

from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import threading
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from ak_engine.models.enums import ActionCode, Maneuver
from ak_engine.webapp.app import create_app
from ak_engine.webapp.games import create_game, game_dir, open_game, save_game
from ak_engine.webapp.turn_processing import load_composed_form, uploaded_move_files

SCRIPT = Path(__file__).parent / "browser" / "compose_moves.js"


def _node_environment() -> dict[str, str] | None:
    if shutil.which("node") is None or shutil.which("npm") is None:
        return None
    root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
    environment = {**os.environ, "NODE_PATH": os.pathsep.join(filter(None, (os.environ.get("NODE_PATH"), root)))}
    found = subprocess.run(["node", "-e", "require('playwright')"], env=environment, capture_output=True).returncode == 0
    return environment if found else None


def _game(tmp_path):
    app = create_app(games_root=tmp_path)
    app.testing = True
    client = app.test_client()
    meta = create_game(tmp_path, "Browser")
    for name, race, alignment in (("Aldric", "HUMAN", "GOOD"), ("Elara", "ELVEN", "NEUTRAL")):
        data = {"name": name, "race": race, "alignment": alignment, "temper": "BRAVE", "talent_MELEE": "2", "talent_SAGE": "2"}
        client.post(f"/games/{meta.slug}/players", data=data)
    client.post(f"/games/{meta.slug}/world", data={"seed": "1"})
    _, state = open_game(tmp_path, meta.slug)
    state.kingdoms[1].treasury = 100
    king = next(leader for leader in state.leaders.values() if leader.is_king and leader.kingdom_id == 1)
    free = sorted((leader for leader in state.leaders.values() if leader.kingdom_id is None), key=lambda l: l.leader_id)
    hero, other = random.Random(1).sample(free, 2)
    hero.location = other.location = king.location
    save_game(tmp_path, meta.slug, state)
    codes = {
        "leader": king.leader_id,
        "hero": hero.leader_id,
        "other": other.leader_id,
        "hire": int(ActionCode.HIRE),
        "move": int(ActionCode.LMOVE),
        "explore": int(ActionCode.EXPLORE),
        "challenge": int(ActionCode.CHALLENGE),
        "melee": int(Maneuver.MELEE),
    }
    return app, meta.slug, codes


def test_modify_and_save_writes_the_same_moves(tmp_path):
    environment = _node_environment()
    if environment is None:
        pytest.skip("Node with Playwright is not installed")
    app, slug, codes = _game(tmp_path)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/games/{slug}/turns/1/compose"

    def drive(mode: str, page_url: str) -> dict:
        done = subprocess.run(
            ["node", str(SCRIPT), mode, page_url, json.dumps(codes)], env=environment, capture_output=True, text=True, timeout=240
        )
        if done.returncode == 3:
            pytest.skip(f"the browser does not start here: {done.stderr[:200]}")
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout.splitlines()[-1])

    def moves() -> tuple[bytes, dict]:
        _, state = open_game(tmp_path, slug)
        path = uploaded_move_files(game_dir(tmp_path, slug), state.turn_number, state.kingdoms.keys())[1]
        form = load_composed_form(game_dir(tmp_path, slug), state.turn_number, 1)
        return Path(path).read_bytes(), {name: value for name, value in form.items() if value not in ("", "0")}

    try:
        composed = drive("compose", url)
        first_file, first_values = moves()
        modified = drive("modify", url + "?modify=1")
        second_file, second_values = moves()
    finally:
        server.shutdown()

    assert composed["errors"] == [] and modified["errors"] == []
    assert composed["editorsAtLoad"] == 0
    assert composed["ok"] and composed["warnings"] == []
    leader = codes["leader"]
    assert first_values[f"hire_nested_hire_nested_action_{leader}_0_2_3"] == str(codes["explore"])
    assert first_values[f"challenge_tactic_{leader}_1_8"] == str(codes["melee"])
    assert modified["saveOffAtFirst"] is True
    assert modified["missing"] == 0, modified["banner"]
    assert second_file == first_file
    assert second_values == first_values
