from __future__ import annotations

from ak_engine.turn.contested_province import (
    IllegalMoveFromContestedError,
    attacker_can_force_rebattle,
    is_illegal_move_from_contested,
)


def test_attacker_can_force_rebattle_when_all_armies_have_a_point():
    assert attacker_can_force_rebattle({1: 1, 2: 2}) is True


def test_attacker_cannot_force_rebattle_if_any_army_is_out_of_points():
    assert attacker_can_force_rebattle({1: 1, 2: 0}) is False


def test_attacker_cannot_force_rebattle_with_no_armies():
    assert attacker_can_force_rebattle({}) is False


def test_illegal_move_only_when_origin_contested_and_target_enemy():
    assert is_illegal_move_from_contested(origin_is_contested=True, target_owner_is_enemy=True) is True
    assert is_illegal_move_from_contested(origin_is_contested=True, target_owner_is_enemy=False) is False
    assert is_illegal_move_from_contested(origin_is_contested=False, target_owner_is_enemy=True) is False


def test_illegal_move_from_contested_error_is_a_value_error_subclass():
    # Phase 718: a dedicated subclass, not a bare ValueError -- so
    # report/turn_report.py can narrate this one specific scenario
    # without narrating an unrelated ValueError (e.g. "no province
    # data") the same real raise sites also use.
    assert issubclass(IllegalMoveFromContestedError, ValueError)


def test_the_error_carries_where_the_mover_was_and_where_he_was_told_to_go():
    error = IllegalMoveFromContestedError("x", origin_coord=(1, 0), destination_coord=(2, 0))

    assert error.origin_coord == (1, 0) and error.destination_coord == (2, 0)
    assert IllegalMoveFromContestedError("x").origin_coord is None
