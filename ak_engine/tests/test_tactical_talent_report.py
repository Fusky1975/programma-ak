"""The Tactics talent's battle sentence (TACTICS.X2, SAY.PAS ``_BTac``) and its connector with the luck sentence
(user request, 2026-12-17: "Controlla il talento Tattico e il suo report")."""

from __future__ import annotations

import random

import pytest

from ak_engine.report.turn_report import render_tactical_comparison


def _sentence(attacker_level: int, defender_level: int, luck: int | None, seed: int = 1) -> str:
    return render_tactical_comparison("Aldric", "Borin", attacker_level, defender_level, random.Random(seed), luck_index=luck)


@pytest.mark.parametrize("seed", range(1, 8))
def test_tactics_for_the_attacker_after_luck_for_the_defender_opens_with_but_or_on_the_other_hand(seed):
    text = _sentence(8, 0, 3, seed)  # battac 9 (attacker), batluck 3 (defender lucky)
    assert text.startswith(("but ", "on the other hand ")), text


@pytest.mark.parametrize("seed", range(1, 8))
def test_tactics_for_the_defender_after_luck_for_the_attacker_opens_with_but_or_on_the_other_hand(seed):
    text = _sentence(0, 8, 15, seed)  # battac 1 (defender), batluck 15 (attacker lucky)
    assert text.startswith(("but ", "on the other hand ")), text


@pytest.mark.parametrize("seed", range(1, 8))
def test_tactics_and_luck_for_the_same_side_open_with_also_or_further(seed):
    assert _sentence(8, 0, 15, seed).startswith(("also, ", "further, "))  # both for the attacker
    assert _sentence(0, 8, 3, seed).startswith(("also, ", "further, "))  # both for the defender


def test_even_luck_or_even_tactics_take_no_connector():
    assert not _sentence(8, 0, 9).startswith(("but ", "on the other hand ", "also", "further"))
    assert not _sentence(4, 4, 15).startswith(("but ", "on the other hand ", "also", "further"))


def test_without_a_luck_index_the_sentence_has_no_connector_as_before():
    assert not _sentence(8, 0, None).startswith(("but ", "on the other hand ", "also", "further"))
