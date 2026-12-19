"""A unit becomes fanatical once only: by its Kingdom's alignment roll, or by the race title of its commander (Savior of Humankind,
...), or by the supreme commander's alignment-King title (Divine Archangel's Thunderbird, Knights Hospitaller, ...) or the
Duellist's Musketeers -- never by two of them (user ruling 2026-12-19)."""

from __future__ import annotations

import random
from types import SimpleNamespace

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.office import Office
from ak_engine.models.race import Race
from ak_engine.turn import battle_orchestrator
from ak_engine.turn.battle_orchestrator import fight_battle
from ak_engine.turn.combat import Quality

FIELD = HexCoord(5, 5)
DEFENDER_HOME = HexCoord(8, 8)


def _battle(alignment: Alignment, offices: set[Office], seed: int, monkeypatch):
    state = GameState()
    state.turn_number = 6
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, alignment, HexCoord(0, 0)))
    state.add_kingdom(KingdomState(2, "Defendia", Race.HUMAN, Alignment.NEUTRAL, DEFENDER_HOME))
    state.add_province(ProvinceState(FIELD, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_province(ProvinceState(DEFENDER_HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    state.add_leader(LeaderState(501, 1, "King", FIELD, race=Race.HUMAN, is_king=True))
    army_ids = []
    for index in range(6):
        state.add_army(ArmyState(100 + index, 1, ArmyType.LEGION, Quality.AVERAGE, FIELD, commanded_by=501))
        army_ids.append(100 + index)
    state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, FIELD))
    holder = SimpleNamespace(leader_id=501)
    monkeypatch.setattr(battle_orchestrator, "resolve_office_holder", lambda _state, office: holder if office in offices else None)
    return fight_battle(
        state, attacker_kingdom_id=1, province_coord=FIELD, attacker_army_ids=army_ids, apply_fanaticism=True, rng=random.Random(seed)
    )


@pytest.mark.parametrize(
    "alignment, offices",
    [
        (Alignment.DIVINE, {Office.HUMAN_KING, Office.DIVINE_KING}),
        (Alignment.GOOD, {Office.HUMAN_KING, Office.GOOD_KING}),
        (Alignment.EVIL, {Office.HUMAN_KING, Office.EVIL_KING, Office.DUELLIST}),
    ],
    ids=["divine-savior-archangel", "good-savior-hospitallers", "evil-savior-black-knights-duellist"],
)
def test_no_unit_is_made_fanatical_by_two_sources(alignment, offices, monkeypatch):
    sources_seen: set[tuple[bool, bool, bool]] = set()
    for seed in range(150):
        report = _battle(alignment, offices, seed, monkeypatch)
        race_fanatic_ids = {army_id for army_id, _race, _leader in report.attacker_race_fanatic_units}
        for column in report.battle_result.columns:
            for unit in column.attacker_units:
                sources = (bool(unit.fanatic_alignment), unit.source_id in race_fanatic_ids, unit.alignment_king_selected)
                sources_seen.add(sources)
                assert sum(sources) <= 1, f"unit {unit.source_id} fanatical through {sources} (seed {seed})"
    # the three sources do happen, each on its own
    assert (True, False, False) in sources_seen and (False, True, False) in sources_seen and (False, False, True) in sources_seen
