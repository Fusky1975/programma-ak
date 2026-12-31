"""Tests for webapp/turn_processing.py -- the upload/process turn cycle
(Phase 7 of the GM interface)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import ActionCode
from ak_engine.models.game_state import GameState, KingdomState, LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.models.race import Race
from ak_engine.parser.xk_world import parse_xk_world
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.webapp.turn_processing import (
    InvalidMoveFileError,
    format_turn_processing_log,
    load_turn_processing_log,
    load_turn_report,
    load_turn_xk_file,
    process_and_save_current_turn,
    processed_turn_numbers,
    remove_uploaded_move_file,
    save_turn_processing_log,
    save_uploaded_move_file,
    uploaded_move_files,
)
from ak_engine.worldgen.generate_new_game import KingSetup, generate_new_game
from ak_engine.worldgen.pascal_random import PascalRandom

# The repo's own real player move-submission sample (same fixture
# test_k1_moves_parser.py's own ALL_MOVE_FILES uses), read as bytes here
# to stand in for an "uploaded" file -- real, sourced content rather
# than a hand-built guess at the grammar.
_REAL_MOVE_FILE = (Path(__file__).resolve().parents[2] / "AK3__T1.K1").read_bytes()


def _generated_state():
    state = GameState()
    for kingdom_id, race in ((1, Race.HUMAN), (2, Race.ELVEN)):
        state.add_kingdom(KingdomState(kingdom_id, f"K{kingdom_id}", race, Alignment.NEUTRAL, HexCoord(0, 0)))
        state.add_leader(
            LeaderState(kingdom_id, kingdom_id=kingdom_id, name=f"K{kingdom_id}", location=HexCoord(0, 0), is_king=True, race=race)
        )
    kings = [KingSetup(leader_id=1, race=Race.HUMAN, home_coord=None), KingSetup(leader_id=2, race=Race.ELVEN, home_coord=None)]
    generate_new_game(PascalRandom(1), state, kings, width=18, height=9)
    return state


def test_uploaded_move_files_on_a_fresh_dir_is_empty(tmp_path):
    assert uploaded_move_files(tmp_path, 1, {1}) == {}


def test_save_uploaded_move_file_makes_it_listable_by_its_real_kingdom_id(tmp_path):
    kingdom_id = save_uploaded_move_file(tmp_path, 1, "AK3__T1.K1", _REAL_MOVE_FILE, {1})

    assert kingdom_id == 1
    files = uploaded_move_files(tmp_path, 1, {1})
    assert list(files.keys()) == [1]
    assert files[1].name == "AK3__T1.K1"


def test_save_uploaded_move_file_with_garbage_content_raises_and_cleans_up(tmp_path):
    with pytest.raises(InvalidMoveFileError):
        save_uploaded_move_file(tmp_path, 1, "AK3__T1.K1", b"not a real move file at all", {1})

    assert uploaded_move_files(tmp_path, 1, {1}) == {}


def test_save_uploaded_move_file_with_no_k_suffix_raises(tmp_path):
    with pytest.raises(InvalidMoveFileError):
        save_uploaded_move_file(tmp_path, 1, "not_a_move_file.txt", _REAL_MOVE_FILE, {1})


def test_save_uploaded_move_file_for_a_kingdom_not_in_this_game_raises_and_cleans_up(tmp_path):
    # A copy of a real sample renamed to an unrelated .K99 suffix parses
    # cleanly on its own -- only the valid_kingdom_ids check catches it.
    # Without this, process_turn()'s own sync_leaders_from_kingdom() would
    # trust the stray number and reassign a real leader's kingdom_id to
    # a Kingdom that doesn't exist in this game.
    with pytest.raises(InvalidMoveFileError):
        save_uploaded_move_file(tmp_path, 1, "AK3__T1.K99", _REAL_MOVE_FILE, {1, 2})


def test_save_uploaded_move_file_rejects_a_path_traversal_filename(tmp_path):
    # Bug fix: `filename` is the raw, client-supplied multipart upload
    # name -- unsanitized, this used to write straight through pathlib's
    # `/` join, landing outside the uploads directory entirely whenever
    # the name contained ".." components. secure_filename() strips the
    # traversal, so the upload still succeeds (its own content is a
    # real move file), but lands safely inside the real uploads
    # directory -- never at the escaped, outside path.
    outside = tmp_path / "outside.K1"

    kingdom_id = save_uploaded_move_file(tmp_path, 1, "../outside.K1", _REAL_MOVE_FILE, {1})

    assert kingdom_id == 1
    assert not outside.exists()
    files = uploaded_move_files(tmp_path, 1, {1})
    assert files[1].parent == tmp_path / "moves" / "turn_1"


def test_save_uploaded_move_file_rejects_a_filename_that_sanitizes_to_nothing(tmp_path):
    with pytest.raises(InvalidMoveFileError):
        save_uploaded_move_file(tmp_path, 1, "..", _REAL_MOVE_FILE, {1})

    assert uploaded_move_files(tmp_path, 1, {1, 2, 99}) == {}


def test_save_uploaded_move_file_removes_a_stale_upload_under_a_different_filename(tmp_path):
    # Bug fix: a GM resubmitting a corrected move file keeps the
    # filename their player exported -- not something the GM controls
    # -- so a resubmission can easily land under a different filename
    # than the first upload. This used to leave BOTH files on disk for
    # the same kingdom_id, and uploaded_move_files()'s own sorted-
    # iterdir dict build would then pick whichever name sorts
    # alphabetically last, not the actually-most-recent upload.
    save_uploaded_move_file(tmp_path, 1, "AK3__T1.K1", _REAL_MOVE_FILE, {1})

    save_uploaded_move_file(tmp_path, 1, "ZZZ_resubmit.K1", _REAL_MOVE_FILE, {1})

    directory = tmp_path / "moves" / "turn_1"
    assert [p.name for p in directory.iterdir()] == ["ZZZ_resubmit.K1"]
    files = uploaded_move_files(tmp_path, 1, {1})
    assert files[1].name == "ZZZ_resubmit.K1"


def test_remove_uploaded_move_file_removes_it(tmp_path):
    save_uploaded_move_file(tmp_path, 1, "AK3__T1.K1", _REAL_MOVE_FILE, {1})

    remove_uploaded_move_file(tmp_path, 1, 1, {1})

    assert uploaded_move_files(tmp_path, 1, {1}) == {}


def test_uploaded_move_files_are_scoped_per_turn_number(tmp_path):
    save_uploaded_move_file(tmp_path, 1, "AK3__T1.K1", _REAL_MOVE_FILE, {1})

    assert uploaded_move_files(tmp_path, 2, {1}) == {}


def test_uploaded_move_files_filters_out_a_kingdom_not_in_this_game(tmp_path):
    # Simulates a file that reached disk some other way (e.g. a GM editing
    # the folder directly) rather than through save_uploaded_move_file()'s
    # own guard -- the listing itself must still never surface it.
    moves_dir = tmp_path / "moves" / "turn_1"
    moves_dir.mkdir(parents=True)
    (moves_dir / "AK3__T1.K99").write_bytes(_REAL_MOVE_FILE)

    assert uploaded_move_files(tmp_path, 1, {1, 2}) == {}


def test_process_and_save_current_turn_advances_turn_number_and_saves_reports(tmp_path):
    from ak_engine.webapp.games import create_game, game_dir, open_game

    meta = create_game(tmp_path, "Third Campaign")
    _, state = open_game(tmp_path, meta.slug)
    generated = _generated_state()
    state.kingdoms = generated.kingdoms
    state.leaders = generated.leaders
    state.provinces = generated.provinces
    state.armies = generated.armies
    state.features = generated.features
    state.board_width = generated.board_width
    state.board_height = generated.board_height

    outcome = process_and_save_current_turn(tmp_path, meta.slug, state, game_dir(tmp_path, meta.slug))

    assert state.turn_number == 2
    assert 1 in processed_turn_numbers(game_dir(tmp_path, meta.slug))
    report = load_turn_report(game_dir(tmp_path, meta.slug), 1, 1)
    assert report == outcome.letter_reports[1]

    _, reloaded = open_game(tmp_path, meta.slug)
    assert reloaded.turn_number == 2


def test_process_and_save_current_turn_also_saves_real_xk_files(tmp_path):
    # Phase 1026: the real binary counterpart to the text letter, saved
    # the same way and at the same point, since an older turn's own
    # GameState isn't kept around once a later turn has been processed.
    from ak_engine.webapp.games import create_game, game_dir, open_game

    meta = create_game(tmp_path, "XK Campaign")
    _, state = open_game(tmp_path, meta.slug)
    generated = _generated_state()
    state.kingdoms = generated.kingdoms
    state.leaders = generated.leaders
    state.provinces = generated.provinces
    state.armies = generated.armies
    state.features = generated.features
    state.board_width = generated.board_width
    state.board_height = generated.board_height

    process_and_save_current_turn(tmp_path, meta.slug, state, game_dir(tmp_path, meta.slug))

    # Saved as XK<game>T<turn to give orders for>.K<kingdom>.
    reports = game_dir(tmp_path, meta.slug) / "reports" / "turn_1"
    assert (reports / "XKXK_CampaignT2.K1").is_file()
    data = load_turn_xk_file(game_dir(tmp_path, meta.slug), 1, 1)
    assert data == (reports / "XKXK_CampaignT2.K1").read_bytes()
    import pathlib
    import tempfile

    path = pathlib.Path(tempfile.mktemp())
    try:
        path.write_bytes(data)
        world = parse_xk_world(path)
    finally:
        path.unlink(missing_ok=True)
    assert world.header.kingdom_id == 1


def test_process_and_save_current_turn_survives_an_out_of_range_account_number(tmp_path):
    # Bug fix: KingdomState.account_number has no range check in the GM
    # web editor (kingdom_status_save, app.py), but write_xk_world()
    # writes it with struct.pack("<h", ...) -- out of -32768..32767
    # raises struct.error, not ValueError, which save_turn_xk_files()
    # used to let through uncaught, crashing process_and_save_current_
    # turn() *before* save_game() ran and leaving state.pkl stale
    # against the turn reports already written for this same turn.
    from ak_engine.webapp.games import create_game, game_dir, open_game

    meta = create_game(tmp_path, "Out Of Range Campaign")
    _, state = open_game(tmp_path, meta.slug)
    generated = _generated_state()
    state.kingdoms = generated.kingdoms
    state.leaders = generated.leaders
    state.provinces = generated.provinces
    state.armies = generated.armies
    state.features = generated.features
    state.board_width = generated.board_width
    state.board_height = generated.board_height
    state.kingdoms[1].account_number = 999999  # past a signed 16-bit field's own range

    process_and_save_current_turn(tmp_path, meta.slug, state, game_dir(tmp_path, meta.slug))

    # Kingdom 1's own .xk file is skipped (the same honest "can't encode
    # this Kingdom" convention XKExportError already used), but the turn
    # still advances and the state still saves -- no uncaught crash, no
    # stale state.pkl.
    assert load_turn_xk_file(game_dir(tmp_path, meta.slug), 1, 1) is None
    _, reloaded = open_game(tmp_path, meta.slug)
    assert reloaded.turn_number == 2


def test_load_turn_xk_file_missing_returns_none(tmp_path):
    assert load_turn_xk_file(tmp_path, 1, 1) is None


def test_load_turn_xk_file_still_reads_the_old_name(tmp_path):
    (tmp_path / "reports" / "turn_1").mkdir(parents=True)
    (tmp_path / "reports" / "turn_1" / "1.xk").write_bytes(b"old")
    assert load_turn_xk_file(tmp_path, 1, 1) == b"old"


def test_load_turn_report_missing_returns_none(tmp_path):
    assert load_turn_report(tmp_path, 1, 1) is None


def test_processed_turn_numbers_on_a_fresh_dir_is_empty(tmp_path):
    assert processed_turn_numbers(tmp_path) == []


def test_format_turn_processing_log_with_no_results_says_so():
    state = _generated_state()
    lines = format_turn_processing_log([], state)
    assert any("No orders were dispatched" in line for line in lines)


def test_format_turn_processing_log_reports_ok_and_error_lines():
    state = _generated_state()
    leader_id = next(iter(state.leaders))
    results = [
        PhaseDispatchResult(
            leader_id=leader_id, segment_index=0, phase_label="P0", action=ActionCode.LMOVE, result=None, error=None
        ),
        PhaseDispatchResult(
            leader_id=leader_id,
            segment_index=1,
            phase_label="P1",
            action=ActionCode.CHALLENGE,
            result=None,
            error=ValueError("no target"),
        ),
    ]

    lines = format_turn_processing_log(results, state)

    ok_line = next(line for line in lines if "/ P1 / Move" in line)
    assert ok_line.endswith(": OK")
    error_line = next(line for line in lines if "/ P2 / Challenge" in line)
    assert error_line.endswith("ERROR -- no target")


def test_format_turn_processing_log_falls_back_to_dead_leaders():
    state = _generated_state()
    leader_id = next(iter(state.leaders))
    leader = state.leaders[leader_id]
    state.remove_leader(leader_id)
    assert leader_id in state.dead_leaders

    results = [
        PhaseDispatchResult(leader_id=leader_id, segment_index=0, phase_label="P0", action=ActionCode.LMOVE, result=None, error=None)
    ]

    lines = format_turn_processing_log(results, state)

    assert any(leader.name in line for line in lines)


def test_save_and_load_turn_processing_log_round_trips(tmp_path):
    state = _generated_state()
    leader_id = next(iter(state.leaders))
    results = [
        PhaseDispatchResult(leader_id=leader_id, segment_index=0, phase_label="P0", action=ActionCode.LMOVE, result=None, error=None)
    ]

    save_turn_processing_log(tmp_path, 1, results, state)
    lines = load_turn_processing_log(tmp_path, 1)

    assert lines is not None
    assert any("/ P1 / Move: OK" in line for line in lines)


def test_load_turn_processing_log_missing_returns_none(tmp_path):
    assert load_turn_processing_log(tmp_path, 1) is None


def test_process_and_save_current_turn_also_saves_a_processing_log(tmp_path):
    from ak_engine.webapp.games import create_game, game_dir, open_game

    meta = create_game(tmp_path, "Processing Log Campaign")
    _, state = open_game(tmp_path, meta.slug)
    generated = _generated_state()
    state.kingdoms = generated.kingdoms
    state.leaders = generated.leaders
    state.provinces = generated.provinces
    state.armies = generated.armies
    state.features = generated.features
    state.board_width = generated.board_width
    state.board_height = generated.board_height

    process_and_save_current_turn(tmp_path, meta.slug, state, game_dir(tmp_path, meta.slug))

    lines = load_turn_processing_log(game_dir(tmp_path, meta.slug), 1)
    assert lines is not None


def test_the_processing_log_says_why_a_cast_had_no_effect():
    from ak_engine.models.enums import Spell
    from ak_engine.turn.cast_decode import CastRequest
    from ak_engine.turn.cast_execution import CastExecutionResult

    state = _generated_state()
    leader_id = next(iter(state.leaders))
    request = CastRequest(spell=Spell.CHARM, target=59)
    results = [
        PhaseDispatchResult(leader_id, 0, "P2", ActionCode.CAST, CastExecutionResult(request, applied=True), None),
        PhaseDispatchResult(
            leader_id, 0, "P3", ActionCode.CAST, CastExecutionResult(request, applied=False, reason="not co-located"), None
        ),
        PhaseDispatchResult(
            leader_id, 0, "P4", ActionCode.CAST, CastExecutionResult(request, applied=False, reason="spell failed"), None
        ),
    ]

    lines = format_turn_processing_log(results, state)

    applied = next(line for line in lines if "/ P3 /" in line)
    not_there = next(line for line in lines if "/ P4 /" in line)
    fizzled = next(line for line in lines if "/ P5 /" in line)
    assert applied.endswith("Cast: OK")
    assert not_there.endswith("Cast: NO EFFECT -- CHARM on #59: not co-located")
    assert fizzled.endswith("Cast: NO EFFECT -- CHARM on #59: spell failed")


def test_the_processing_log_shows_the_chance_and_the_dice_of_a_cast():
    from ak_engine.models.enums import Spell
    from ak_engine.turn.cast_decode import CastRequest
    from ak_engine.turn.cast_execution import CastExecutionResult, CastRoll

    state = _generated_state()
    leader_id = next(iter(state.leaders))
    request = CastRequest(spell=Spell.CHARM, target=59)
    results = [
        PhaseDispatchResult(
            leader_id, 0, "P2", ActionCode.CAST,
            CastExecutionResult(request, applied=False, reason="spell failed", cast_roll=CastRoll(0.6, 0.78)), None,
        ),
        PhaseDispatchResult(
            leader_id, 0, "P3", ActionCode.CAST,
            CastExecutionResult(request, applied=True, cast_roll=CastRoll(0.6, 0.41)), None,
        ),
    ]

    lines = format_turn_processing_log(results, state)

    failed = next(line for line in lines if "/ P3 /" in line)
    worked = next(line for line in lines if "/ P4 /" in line)
    assert failed.endswith("Cast: NO EFFECT -- CHARM on #59: spell failed prob. 60% rolled 78")
    assert worked.endswith("Cast: OK -- CHARM on #59: prob. 60% rolled 41")


def test_the_gm_log_shows_the_alignment_an_undead_kings_charm_bent():
    from ak_engine.models.alignment import Alignment
    from ak_engine.models.enums import Spell
    from ak_engine.turn.cast_decode import CastRequest
    from ak_engine.turn.cast_execution import CastExecutionResult, CastRoll
    from ak_engine.webapp.turn_processing import _order_outcome_note

    result = CastExecutionResult(
        CastRequest(spell=Spell.CHARM, target=61), applied=True, cast_roll=CastRoll(0.6, 0.08),
        alignment_changed=(Alignment.EVIL, Alignment.UNDEAD),
    )

    assert _order_outcome_note(result) == " (CHARM on #61: prob. 60% rolled 8; alignment Evil -> Undead)"


def test_processing_log_shows_the_starting_experience_and_what_each_order_earned():
    from ak_engine.models.alignment import Alignment
    from ak_engine.models.enums import Ability
    from ak_engine.models.game_state import KingdomState, LeaderState
    from ak_engine.models.map import HexCoord
    from ak_engine.models.race import Race
    from ak_engine.turn.plan_dispatch import PhaseDispatchResult
    from ak_engine.webapp.turn_processing import format_turn_processing_log

    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.GOOD, HexCoord(0, 0)))
    state.add_leader(LeaderState(1, 1, "Arthur", HexCoord(0, 0), is_king=True))
    state.add_leader(LeaderState(2, 1, "Merlin", HexCoord(0, 0)))
    state.leaders[1].experience_credit, state.leaders[2].experience_credit = 64, 17
    state.experience_start_credit = {1: 52, 2: 17}
    state.experience_ledger = [
        (1, "P1", Ability.MELEE, "experience (base 10)", 12, 64, "skill rose to 3"),
        (2, "P1", Ability.TACTICAL, "experience (base 10)", 0, 17, ""),
    ]
    results = [PhaseDispatchResult(leader_id=1, segment_index=0, phase_label="P1", action=ActionCode.LMOVE, result=None, error=None)]

    lines = format_turn_processing_log(results, state)

    order = next(i for i, line in enumerate(lines) if "/ P2 / Move: OK" in line)
    assert lines[order + 1] == "    experience: Melee +12 (experience (base 10)) -> 64 [skill rose to 3]"
    text = "\n".join(lines)
    assert "  P2 / Merlin (#2): Tactical +0" in text  # earned outside his own order: listed apart
    assert "Testia / Arthur (#1): 52 -> 64" in text and "Testia / Merlin (#2): 17 -> 17" in text


def test_the_gm_log_lists_the_columns_the_luck_and_the_duel_of_a_battle():
    from ak_engine.turn.battle_orchestrator import BattleReport
    from ak_engine.turn.battle_resolution import BattleColumnResult, BattleResult
    from ak_engine.webapp.turn_processing import _battle_log_notes

    column = BattleColumnResult(attacker_strength=26.3, defender_strength=17.5, bres=-1, attacker_won=False, cluck_index=20)
    report = BattleReport(
        battle_result=BattleResult(columns=[column], bluck_index=3, total_bres=-1, winner="defender"),
        conquered=False,
        province_coord=HexCoord(17, 1),
        duel_challenger_side="attacker",
        duel_bluff="succeeded",
    )

    notes = _battle_log_notes(report)

    assert "defender won" in notes[0]
    assert "column 1: strength 26.3 (attacker) vs 17.5 (defender) -> BRES -1" in notes[1]
    assert "total BRES -1; luck index 3" in notes[2]
    assert "his excuse worked" in notes[3]


def _log_state():
    from ak_engine.models.alignment import Alignment
    from ak_engine.models.game_state import ArmyState, KingdomState, LeaderState, ProvinceState
    from ak_engine.models.army_type import ArmyType
    from ak_engine.models.map import Terrain
    from ak_engine.turn.combat import Quality
    from ak_engine.models.race import Race

    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.GOOD, HexCoord(4, 5), treasury=50))
    state.add_kingdom(KingdomState(2, "Otheria", Race.HUMAN, Alignment.EVIL, HexCoord(4, 6)))
    state.add_leader(LeaderState(1, 1, "Arthur", HexCoord(4, 5), is_king=True))
    state.provinces[HexCoord(4, 5)] = ProvinceState(HexCoord(4, 5), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1)
    state.add_army(ArmyState(52, 1, ArmyType.LEGION, Quality.AVERAGE, HexCoord(4, 5)))
    return state


def test_the_gm_log_opens_with_a_legend_and_the_orders_that_did_not_work():
    state = _log_state()
    state.skipped_orders.append((1, "P2", "PRACTICE", "chasing"))
    results = [PhaseDispatchResult(1, 0, "P0", ActionCode.LMOVE, None, ValueError("naval_land_hop"))]

    lines = format_turn_processing_log(results, state, not_found={2: [99]}, automatic_kingdoms=[2])
    text = "\n".join(lines)

    assert "HOW TO READ THIS LOG" in text and "P1 ... P5" in text and "BRES" in text
    head = lines[next(i for i, line in enumerate(lines) if line.startswith("LOOK HERE FIRST")) :]
    head = head[: next(i for i, line in enumerate(head) if line.startswith("PHASE"))]
    assert any("Otheria: no move file" in line for line in head)
    assert any("Leader #99: NOT CARRIED OUT -- in the move file" in line for line in head)
    assert any("/ P1 / Move: ERROR -- a fleet cannot sail" in line for line in head)
    assert any("/ P3 / Practice: NOT CARRIED OUT -- still busy with a chase" in line for line in head)
    assert any(line.startswith("PHASE P3 -- Late Summer") for line in lines)  # a phase with only a skipped order


def test_the_gm_log_names_a_wandering_army_as_an_army():
    from ak_engine.turn.wandering_units import WanderRelocation

    state = _log_state()
    relocation = WanderRelocation("army", 52, HexCoord(4, 5), HexCoord(4, 6))
    results = [PhaseDispatchResult(52, -1, "army-wander", None, relocation, None)]

    text = "\n".join(format_turn_processing_log(results, state))

    assert "Wandering army 52nd Legion (#52) [Testia]: 0405 -> 0406" in text
    assert "Leader #52" not in text


def test_the_gm_log_ends_with_what_changed_in_the_world():
    from ak_engine.models.monster import Monster
    from ak_engine.turn.combat import Quality
    from ak_engine.models.feature import RaidEvent
    from ak_engine.models.game_state import MaintenanceResult
    from ak_engine.webapp.processing_log import snapshot_world

    state = _log_state()
    before = snapshot_world(state)
    state.kingdoms[1].treasury = 40
    state.turn_revenue_credited = {1: 20}
    state.turn_maintenance_by_kingdom = {1: MaintenanceResult(debited=25, army_debited=10, unpaid_army_ids=[52])}
    state.turn_raid_events = [RaidEvent("raid", HexCoord(4, 5), 3, Monster.GI_WORM, 4)]
    state.provinces[HexCoord(4, 5)].owner_kingdom_id = 2
    state.armies[52].quality = Quality.VETERAN
    state.remove_leader(1)

    text = "\n".join(format_turn_processing_log([], state, before=before))

    assert "Testia: 50 -> 40 gold; taxes +20; upkeep -25 (armies 10, characters 15)" in text
    assert "other (recruiting, hiring, gifts, loot ...) -5" in text
    assert "armies left unpaid: 52nd Legion (#52)" in text
    assert "0405 was plundered by a Gi Worm: 4 gold less in taxes" in text
    assert "0405: Testia -> Otheria" in text
    assert "52nd Legion (#52) [Testia]: Average -> Veteran" in text
    assert "Arthur (#1) [Testia]: died" in text


def test_the_gm_log_names_a_character_of_the_move_file_who_left_the_kingdom():
    lines = format_turn_processing_log([], _log_state(), not_of_kingdom={2: [1]})
    assert any("Arthur" in line and "no longer of this Kingdom" in line for line in lines)
