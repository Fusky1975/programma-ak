"""Dinosaurs: "For full quality, Druid level 5 is required" -- the requirement falls on whoever leads them in the
field, like the rest of the Druid Table (AK.EXE 0x42E82: race Saurian, 5 minus the commander's Druid level). Their
nemesis is the Phalanx."""

from ak_engine.models.army_type import ArmyType, is_nemesis_of
from ak_engine.models.race import Race
from ak_engine.turn.strength import compute_druidic_shortfall


def test_the_dinosaurs_nemesis_is_the_phalanx():
    assert is_nemesis_of(ArmyType.DINOSAURS, ArmyType.PHALANX)
    assert not is_nemesis_of(ArmyType.PHALANX, ArmyType.DINOSAURS)


def test_dinosaurs_need_druid_level_5_from_their_commander():
    assert [compute_druidic_shortfall(Race.ELVEN, Race.SAURIAN, level) for level in (0, 2, 4, 5, 7)] == [5, 3, 1, 0, 0]
