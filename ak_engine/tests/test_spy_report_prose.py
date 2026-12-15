"""The Spy report as the real reports tell it (SE3__T8.K3, SE3__T10.K3, SE3__T11.K7): owner and surroundings, the
"wasn't in" opening, the stolen invention and its benefits, each part on the line the real report puts it."""

from __future__ import annotations

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.discovery import Discovery, discovery_benefits_text
from ak_engine.models.enums import Ability, ActionCode
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.report.layout import NEW_PARAGRAPH, flow_sentences
from ak_engine.report.turn_report import _to_first_person, describe_turn_results
from ak_engine.turn.aspy_defend_decode import SpyProvinceRequest
from ak_engine.turn.aspy_execution import execute_aspy
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.turn_processor import PhaseDispatchResult

from _helpers import ScriptedRandom

TARGET = HexCoord(5, 4)
OTHER = HexCoord(6, 4)
FAR = HexCoord(25, 12)


def _skills(spy: int, sage: int = 0) -> SkillTable:
    raw = [0] * 31
    raw[Ability.SPY.value * 2] = spy
    raw[Ability.SPY.value * 2 + 1] = 9
    raw[Ability.SAGE.value * 2] = sage
    raw[Ability.SAGE.value * 2 + 1] = 9
    return SkillTable(raw)


def _state() -> GameState:
    state = GameState()
    state.board_width = 30
    state.board_height = 15
    owner = KingdomState(1, "Owneria", Race.HUMAN, Alignment.GOOD, TARGET)
    owner.king_title_prefix = "Shaman"
    owner.king_title_suffix = "Stuffy doll"
    state.add_kingdom(owner)
    state.add_kingdom(KingdomState(4, "Spyland", Race.HUMAN, Alignment.GOOD, FAR))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Hotspot", tax=2))
    state.add_province(ProvinceState(OTHER, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Quiet"))
    state.add_province(ProvinceState(FAR, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=4))
    state.add_leader(LeaderState(1, kingdom_id=1, name="Uga-Buga", location=TARGET, is_king=True))
    state.add_leader(LeaderState(40, 4, "Agent", TARGET, skills=_skills(3, 3)))
    return state


def _story(state: GameState, report) -> list[str]:
    entries = [
        PhaseDispatchResult(leader_id=40, segment_index=0, phase_label="P0", action=ActionCode.ASPY, result=report, error=None)
    ]
    return describe_turn_results(entries, state, random.Random(5), board_width=30)


def test_the_spy_order_remembers_where_it_was_given_when_the_spy_has_moved_on():
    state = _state()
    report = execute_aspy(state, 40, SpyProvinceRequest(encode_hex_number(OTHER, 30), 0), board_width=30)
    assert report.province == TARGET
    assert report.ordered_province == OTHER


def test_no_ordered_province_when_the_spy_is_where_the_order_says():
    state = _state()
    here = execute_aspy(state, 40, SpyProvinceRequest(encode_hex_number(TARGET, 30), 0), board_width=30)
    assert here.ordered_province is None
    unknown = execute_aspy(state, 40, SpyProvinceRequest(0, 0), board_width=30)
    assert unknown.ordered_province is None


def test_the_report_names_the_owner_with_title_and_epithet_and_the_surroundings_with_their_short_names():
    state = _state()
    report = execute_aspy(state, 40, SpyProvinceRequest(0, 0), board_width=30)

    text = " ".join(line.removeprefix(NEW_PARAGRAPH) for line in _story(state, report))

    assert "belongs to Shaman Uga-Buga Stuffy doll." in text or "owes allegiance to Shaman Uga-Buga Stuffy doll." in text
    assert "Quiet- Uga-Buga" in text
    assert "Approximate Taxation:" in text
    assert "Province Army Type" not in text


def test_a_spy_who_is_no_longer_where_the_order_was_given_says_so():
    state = _state()
    report = execute_aspy(state, 40, SpyProvinceRequest(encode_hex_number(OTHER, 30), 0), board_width=30)

    first = _story(state, report)[0]

    assert first.startswith("Agent wasn't in Quiet so he ")
    assert "Hotspot" in first


def test_wasnt_in_reads_in_the_first_person_in_the_spys_own_letter():
    sentence = "Agent wasn't in Quiet so he covertly spied on Hotspot and gathered the following intelligence."
    assert _to_first_person(sentence, "Agent") == "I wasn't in Quiet so I covertly spied on Hotspot and gathered the following intelligence."
    sentence = "Agent wasn't in Quiet so she used her covert skills to secretly observe happenings in Hotspot."
    assert _to_first_person(sentence, "Agent") == "I wasn't in Quiet so I used my covert skills to secretly observe happenings in Hotspot."


def test_a_stolen_invention_is_told_and_granted(monkeypatch):
    state = _state()
    state.kingdoms[1].discoveries.add(Discovery.SCREW)
    monkeypatch.setattr("ak_engine.turn.aspy_execution._discovery_spread_success", lambda *args: True)

    report = execute_aspy(state, 40, SpyProvinceRequest(0, 0), board_width=30)

    assert report.discoveries_obtained == (Discovery.SCREW,)
    assert Discovery.SCREW in state.kingdoms[4].discoveries
    assert state.leaders[40].merit_tally.discoveries_via_espionage == 1
    story = _story(state, report)
    text = " ".join(line.removeprefix(NEW_PARAGRAPH) for line in story)
    assert "heard about the Screw" in text or "found out about the Screw" in text
    assert "Uga-Buga (#1)'s Kingdom" in text
    assert "Now, we can use it too!" in text
    assert "The following benefits are conferred by the Screw:" in story[-4].removeprefix(NEW_PARAGRAPH)
    assert story[-3] == NEW_PARAGRAPH + discovery_benefits_text(Discovery.SCREW)
    assert story[-1].removeprefix(NEW_PARAGRAPH).startswith("Agent also kept tabs on the characters in Hotspot")


def test_nothing_is_stolen_from_an_invention_the_spys_kingdom_already_has(monkeypatch):
    state = _state()
    state.kingdoms[1].discoveries.add(Discovery.SCREW)
    state.kingdoms[4].discoveries.add(Discovery.SCREW)
    monkeypatch.setattr("ak_engine.turn.aspy_execution._discovery_spread_success", lambda *args: True)

    report = execute_aspy(state, 40, SpyProvinceRequest(0, 0), board_width=30)

    assert report.discoveries_obtained == ()
    assert "Screw" not in " ".join(_story(state, report))


def test_a_new_paragraph_mark_starts_a_new_indented_line():
    lines = flow_sentences(["I spied on Chirfa.", NEW_PARAGRAPH + "Approximate Taxation: 2", NEW_PARAGRAPH + "There were none."])
    assert lines == ["  I spied on Chirfa.", "  Approximate Taxation: 2", "  There were none."]


def test_a_bare_paragraph_mark_makes_the_next_sentence_start_a_new_paragraph():
    lines = flow_sentences(["I spied on Chirfa.", NEW_PARAGRAPH, "I rode on."])
    assert lines == ["  I spied on Chirfa.", "  I rode on."]


def test_a_missed_invention_is_explained_by_its_category(monkeypatch):
    # SEXTANT is Prof (category 3): _DCSpy/_NProf, _LDConf, _CProf, _LDCFin; nothing is granted.
    state = _state()
    state.kingdoms[1].discoveries.add(Discovery.SEXTANT)
    monkeypatch.setattr("ak_engine.turn.aspy_execution._discovery_spread_success", lambda *args: False)

    report = execute_aspy(state, 40, SpyProvinceRequest(0, 0), board_width=30)

    assert report.discoveries_obtained == ()
    assert report.discovery_missed == Discovery.SEXTANT
    assert Discovery.SEXTANT not in state.kingdoms[4].discoveries
    text = " ".join(line.removeprefix(NEW_PARAGRAPH) for line in _story(state, report))
    assert "about the Sextant" in text
    assert "Uga-Buga (#1)'s leaders." in text
    assert "Agent could not " in text
    assert "mysteries" in text or "inner workings" in text
    assert "But with each Spy action, there would be some chance for us to " in text
    assert "the benefits of the Sextant for our " in text
    assert "Now, we can use it too!" not in text


def test_a_missed_invention_chance_sentence_follows_the_category(monkeypatch):
    monkeypatch.setattr("ak_engine.turn.aspy_execution._discovery_spread_success", lambda *args: False)
    for discovery, sentence in (
        (Discovery.GREEK_FIRE, "Spying would give us a slight chance of discovering the formula and to "),
        (Discovery.GIANT_FAN, "More battles would be needed to study it and "),
    ):
        state = _state()
        state.kingdoms[1].discoveries.add(discovery)
        report = execute_aspy(state, 40, SpyProvinceRequest(0, 0), board_width=30)
        assert report.discovery_missed == discovery
        assert sentence in " ".join(line.removeprefix(NEW_PARAGRAPH) for line in _story(state, report))


def test_a_missed_communication_invention_is_not_told(monkeypatch):
    # _CComm is commented out in the original: no explanation exists for the Comm category.
    state = _state()
    state.kingdoms[1].discoveries.add(Discovery.SCREW)
    monkeypatch.setattr("ak_engine.turn.aspy_execution._discovery_spread_success", lambda *args: False)

    report = execute_aspy(state, 40, SpyProvinceRequest(0, 0), board_width=30)

    assert report.discovery_missed is None
    assert "Screw" not in " ".join(_story(state, report))
