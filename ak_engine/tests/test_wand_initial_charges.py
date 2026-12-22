"""A wand never starts empty: 2 charges for the one a Valhalla visitor brings, 2d5 for one captured from a
feature, and a saved game holding an uncharged wand is repaired when loaded."""

from __future__ import annotations

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.treasure import VALHALLA_WAND_CHARGES, Treasure, initial_wand_charges
from ak_engine.models.valhalla import VALHALLA_ROSTER, VALHALLA_VISITOR_LEADER_ID
from ak_engine.persistence import load_game_state, save_game_state
from ak_engine.turn import valhalla_execution
from ak_engine.turn.search_execution import _grant_search_treasure

from _helpers import ScriptedRandom
from test_valhalla_execution import _state_with_winner


def _gvidon_visit(monkeypatch):
    gvidon = next(h for h in VALHALLA_ROSTER[Alignment.NEUTRAL] if h.name == "Gvidon")
    monkeypatch.setattr(valhalla_execution, "_select_visitor_template", lambda *args: gvidon)
    state = _state_with_winner()
    visitor = valhalla_execution.finalize_gate_angel_visit(state, ScriptedRandom([]))
    return state, visitor


def test_the_visitors_wand_arrives_with_two_charges(monkeypatch):
    state, visitor = _gvidon_visit(monkeypatch)

    (item,) = state.items_held_by(visitor.leader_id)
    assert item.treasure is Treasure.WAND_FLOOD
    assert item.charges == VALHALLA_WAND_CHARGES == 2


def test_a_captured_wand_has_2d5_charges_and_other_treasures_roll_nothing():
    rng = random.Random(1)
    rolls = {initial_wand_charges(Treasure.WAND_PLAGUE, rng) for _ in range(500)}

    assert rolls == set(range(2, 11))
    assert initial_wand_charges(Treasure.BOOK_SAGE, ScriptedRandom([])) == 0


def test_a_wand_captured_by_a_search_is_charged():
    state = _state_with_winner()
    leader_id = next(iter(state.leaders))

    _grant_search_treasure(state, leader_id, Treasure.WAND_PLAGUE, random.Random(3), [])

    (item,) = state.items_held_by(leader_id)
    assert 2 <= item.charges <= 10


def test_a_used_up_visitor_wand_frees_its_number(monkeypatch):
    state, visitor = _gvidon_visit(monkeypatch)
    state.remove_item(visitor.valhalla_fixed_item_id)

    assert state.leaders[VALHALLA_VISITOR_LEADER_ID].valhalla_fixed_item_id is None


def test_loading_a_saved_game_charges_the_empty_wands(monkeypatch, tmp_path):
    state, visitor = _gvidon_visit(monkeypatch)
    state.items[visitor.valhalla_fixed_item_id].charges = 0
    found = state.add_item(Treasure.WAND_PLAGUE, owner_leader_id=None)
    path = tmp_path / "state.pkl"
    save_game_state(state, path)

    first, second = load_game_state(path), load_game_state(path)

    assert first.items[visitor.valhalla_fixed_item_id].charges == 2
    assert 2 <= first.items[found.item_id].charges <= 10
    assert first.items[found.item_id].charges == second.items[found.item_id].charges
