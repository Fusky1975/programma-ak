"""Turn processing cycle (Phase 7, the plan's final phase): the GM
uploads each Kingdom's real move-submission file for the current turn --
preserving its own filename, since ``Kingdom.kingdom_id`` (``models/
kingdom.py``) is parsed from that file's own trailing ``.K<N>`` suffix,
not its content -- then a single command runs ``orchestrator.
process_turn()`` against every upload at once, producing the next turn's
own real letter reports and advancing ``state.turn_number``. The same
upload/process cycle then repeats for the following turn, reusing this
same screen, until the game ends.
"""

from __future__ import annotations

import json
import shutil
import struct
import warnings
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Collection

from werkzeug.utils import secure_filename

from ak_engine.models.enums import ActionCode
from ak_engine.models.game_state import GameState
from ak_engine.orchestrator import TurnOutcome, process_turn
from ak_engine.parser.errors import K1ParseError
from ak_engine.parser.k1_moves import parse_k1_moves_file
from ak_engine.parser.xk_world_writer import write_xk_world
from ak_engine.persistence import load_game_state, save_game_state
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.webapp.games import game_name, save_game, xk_filename
from ak_engine.webapp.moves_compose import as_numbered_on_the_page
from ak_engine.webapp.xk_reports import XKExportError, build_xk_worlds_for_all_kingdoms

MOVES_DIRNAME = "moves"
REPORTS_DIRNAME = "reports"
PROCESSING_LOG_FILENAME = "processing_log.txt"
COMPOSED_FORMS_DIRNAME = "composed_forms"


class InvalidMoveFileError(Exception):
    """Raised when an uploaded file doesn't parse as a real move file at
    all, or its own filename doesn't end in a valid ``.K<N>`` suffix."""


def turn_moves_dir(one_game_dir: Path, turn_number: int) -> Path:
    return one_game_dir / MOVES_DIRNAME / f"turn_{turn_number}"


def uploaded_move_files(
    one_game_dir: Path, turn_number: int, valid_kingdom_ids: Collection[int]
) -> dict[int, Path]:
    """``kingdom_id`` -> the uploaded move file for this turn, for every
    upload currently on disk that still parses *and* names a real Kingdom
    of this game (``valid_kingdom_ids``, normally ``state.kingdoms.keys()``).
    A replaced/stale upload that no longer parses, or a file whose own
    ``.K<N>`` suffix doesn't match any Kingdom in this game -- e.g. hand-
    edited or dropped into the folder outside the upload form -- simply
    doesn't appear, the same "never surface a bad file" guarantee
    ``save_uploaded_move_file()`` already gives the normal upload path.
    Without this check, ``process_turn()``'s own ``sync_leaders_from_
    kingdom()`` would trust the stray file's ``.K<N>`` number as a real
    Kingdom id and reassign a real leader's ``kingdom_id`` to it --
    confirmed directly: a copy of a real sample renamed to a nonexistent
    ``.K99`` parses cleanly and would silently move that leader out of
    their real Kingdom.
    """

    directory = turn_moves_dir(one_game_dir, turn_number)
    if not directory.is_dir():
        return {}
    files: dict[int, Path] = {}
    for path in sorted(directory.iterdir()):
        if not path.is_file():
            continue
        try:
            kingdom = parse_k1_moves_file(path)
            kingdom_id = kingdom.kingdom_id
        except (K1ParseError, ValueError, IndexError):
            continue
        if kingdom_id not in valid_kingdom_ids:
            continue
        files[kingdom_id] = path
    return files


def save_uploaded_move_file(
    one_game_dir: Path, turn_number: int, filename: str, content: bytes, valid_kingdom_ids: Collection[int]
) -> int:
    """Saves one uploaded move file under its own real filename (required
    -- ``Kingdom.kingdom_id`` is parsed from it, not from content) and
    returns the Kingdom id it parsed to. Raises ``InvalidMoveFileError``,
    removing the bad file again, if it doesn't parse as a real move file
    with a valid ``.K<N>`` suffix, or if that ``.K<N>`` doesn't name any
    real Kingdom in this game (``valid_kingdom_ids``) -- see
    ``uploaded_move_files()``'s own docstring for exactly what silently
    trusting an unchecked Kingdom id would do downstream.
    """

    # Bug fix: `filename` is the client-supplied multipart upload name,
    # verbatim -- unsanitized, a crafted name like "../../etc/evil.K1"
    # joins right past `directory` (confirmed directly: `path.write_
    # bytes()` below then writes outside the uploads folder entirely).
    # secure_filename() strips path separators and ".." components; a
    # name that sanitizes away to nothing is rejected outright rather
    # than silently writing to `directory` itself.
    safe_filename = secure_filename(filename)
    if not safe_filename:
        raise InvalidMoveFileError(f"{filename!r} is not a usable filename")
    directory = turn_moves_dir(one_game_dir, turn_number)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / safe_filename
    path.write_bytes(content)
    try:
        kingdom = parse_k1_moves_file(path)
        kingdom_id = kingdom.kingdom_id
    except (K1ParseError, ValueError, IndexError) as exc:
        path.unlink(missing_ok=True)
        raise InvalidMoveFileError(str(exc)) from exc
    if kingdom_id not in valid_kingdom_ids:
        path.unlink(missing_ok=True)
        raise InvalidMoveFileError(
            f"this file's own .K{kingdom_id} suffix doesn't match any Kingdom in this game"
        )
    # Bug fix: a GM resubmitting a corrected move file under a different
    # filename than their first upload (the filename comes from the
    # player's own exported file, not something the GM controls) used
    # to leave the earlier file on disk too -- uploaded_move_files()'s
    # own docstring assumes at most one upload per kingdom_id, but its
    # sorted-iterdir dict build would then pick whichever filename sorts
    # alphabetically last, not the most recent upload, and remove_
    # uploaded_move_file() would only ever delete that one survivor,
    # leaving the other to resurface as "the" upload on the next call.
    # Any other on-disk file that still parses to this same kingdom_id
    # is now superseded by this fresh upload and removed.
    for other_path in directory.iterdir():
        if other_path == path or not other_path.is_file():
            continue
        try:
            other_kingdom_id = parse_k1_moves_file(other_path).kingdom_id
        except (K1ParseError, ValueError, IndexError):
            continue
        if other_kingdom_id == kingdom_id:
            other_path.unlink(missing_ok=True)
    # Whatever the compose page last kept for this Kingdom no longer describes the file now on disk.
    remove_composed_form(one_game_dir, turn_number, kingdom_id)
    return kingdom_id


def composed_form_path(one_game_dir: Path, turn_number: int, kingdom_id: int) -> Path:
    return one_game_dir / COMPOSED_FORMS_DIRNAME / f"turn_{turn_number}" / f"{kingdom_id}.json"


def save_composed_form(one_game_dir: Path, turn_number: int, kingdom_id: int, form: dict[str, str]) -> None:
    """Keeps, next to the move file the GM's compose page saved, the very fields the GM filled in -- what the page's own
    "Modify" button puts back, so a saved set of moves can be changed in part instead of typed again from zero."""

    path = composed_form_path(one_game_dir, turn_number, kingdom_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(form), encoding="utf-8")


def load_composed_form(one_game_dir: Path, turn_number: int, kingdom_id: int) -> dict[str, str] | None:
    """The fields kept by ``save_composed_form()``, or ``None`` when this Kingdom's moves were not saved from the compose
    page (an uploaded file has no such fields) or are unreadable."""

    path = composed_form_path(one_game_dir, turn_number, kingdom_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return {str(key): str(value) for key, value in data.items()}


def remove_composed_form(one_game_dir: Path, turn_number: int, kingdom_id: int) -> None:
    composed_form_path(one_game_dir, turn_number, kingdom_id).unlink(missing_ok=True)


def remove_uploaded_move_file(
    one_game_dir: Path, turn_number: int, kingdom_id: int, valid_kingdom_ids: Collection[int]
) -> None:
    for kingdom_id_on_disk, path in uploaded_move_files(one_game_dir, turn_number, valid_kingdom_ids).items():
        if kingdom_id_on_disk == kingdom_id:
            path.unlink(missing_ok=True)
            remove_composed_form(one_game_dir, turn_number, kingdom_id)
            return


def turn_reports_dir(one_game_dir: Path, turn_number: int) -> Path:
    return one_game_dir / REPORTS_DIRNAME / f"turn_{turn_number}"


def save_turn_reports(one_game_dir: Path, turn_number: int, letter_reports: dict[int, list[str]]) -> None:
    directory = turn_reports_dir(one_game_dir, turn_number)
    directory.mkdir(parents=True, exist_ok=True)
    for kingdom_id, lines in letter_reports.items():
        (directory / f"{kingdom_id}.txt").write_text("\n".join(lines), encoding="utf-8")


def load_turn_report(one_game_dir: Path, turn_number: int, kingdom_id: int) -> list[str] | None:
    """``None`` if this turn was never processed, or had no saved report
    for this Kingdom (shouldn't happen for a real processed turn, but a
    caller showing a "report not found" message is safer than a crash).
    """

    path = turn_reports_dir(one_game_dir, turn_number) / f"{kingdom_id}.txt"
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8").splitlines()


def _processing_log_leader_label(state: GameState, leader_id: int) -> tuple[str, str]:
    """``(kingdom_label, leader_label)`` for one ``PhaseDispatchResult.
    leader_id`` -- looked up against ``state`` *after* this same turn's
    own ``run_turn()`` call already ran, so a leader who died in an
    earlier phase this same turn (e.g. lost a Challenge) is looked up in
    ``state.dead_leaders`` instead (``GameState.remove_leader()``'s own
    graveyard), the same fallback this project's other post-turn
    composers already use rather than showing a bare, unexplained id.
    """

    leader = state.leaders.get(leader_id) or state.dead_leaders.get(leader_id)
    if leader is None:
        return "?", f"Leader #{leader_id}"
    kingdom = state.kingdoms.get(leader.kingdom_id)
    kingdom_label = kingdom.name if kingdom is not None else f"Kingdom #{leader.kingdom_id}"
    return kingdom_label, f"{leader.name} (#{leader_id})"


@dataclass(frozen=True)
class MoveFileSummary:
    """What the turns hub shows about one saved move file: when it was saved and, for each character, the phases (numbered
    1 to 5, the way the players count them) the file leaves without any order -- so an old or incomplete file is seen before
    the turn is processed. ``readable`` is False for a file that could not be read at all."""

    saved_at: datetime | None
    readable: bool = True
    gaps: tuple[tuple[int, str, tuple[int, ...]], ...] = ()  # (leader id, name, phases without an order)
    characters: int = 0


def summarize_move_file(path: Path) -> MoveFileSummary:
    """A phase counts as without an order when the file has none for it or has "No Action" (``ActionCode.NO_ACTION``, what
    the Compose page puts in every row nobody touched); a deliberate Wait or Defend is an order."""

    try:
        saved_at = datetime.fromtimestamp(path.stat().st_mtime)
    except OSError:
        saved_at = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            kingdom = parse_k1_moves_file(path)
    except Exception:  # noqa: BLE001 -- a file the hub cannot read must not break the hub
        return MoveFileSummary(saved_at=saved_at, readable=False)
    gaps: list[tuple[int, str, tuple[int, ...]]] = []
    for leader in kingdom.leaders:
        ordered: set[int] = set()
        if leader.plan is not None:
            for segment in leader.plan.segments:
                for label, phase in segment.phases.items():
                    if phase.action is not ActionCode.NO_ACTION and label[1:].isdigit():
                        ordered.add(int(label[1:]))
        missing = tuple(n + 1 for n in range(5) if n not in ordered)
        if missing:
            gaps.append((leader.leader_id, leader.name, missing))
    return MoveFileSummary(saved_at=saved_at, gaps=tuple(gaps), characters=len(kingdom.leaders))


def _order_outcome_note(result: object) -> str:
    """For the GM's log: a Cast says what it was, on whom and, when it came to a roll, the chance and the dice -- so a
    failure is seen to be bad luck ("spell failed prob. 60% rolled 78"); one that did nothing says why."""

    steal_notes = getattr(result, "steal_notes", ())
    if steal_notes:  # a Search with a Steal: the chances and the dice, so a failure is seen to be bad luck
        return " (" + "; ".join(steal_notes) + ")"
    applied = getattr(result, "applied", None)
    if applied is None:
        return ""
    request = getattr(result, "request", None)
    spell = getattr(request, "spell", None)
    target = getattr(request, "target", None)
    what = getattr(spell, "name", None)
    detail = f"{what}" if what else ""
    if what and target is not None:
        detail += f" on #{target}"
    roll = getattr(result, "cast_roll", None)
    dice = f" {roll.describe()}" if roll is not None else ""
    changed = getattr(result, "alignment_changed", None)
    if changed is not None:
        # An Undead King's Charm bent the Hero's alignment: the GM sees from where and to where.
        dice += f"; alignment {changed[0].value} -> {changed[1].value}"
    if applied is True:
        return f" ({detail}:{dice})" if detail and dice else ""
    reason = getattr(result, "reason", None)
    body = f"{reason}{dice}" if reason else dice.strip()
    prefix = f" -- {detail}" if detail else ""
    return f" (had no effect{prefix}: {body})" if body else f" (had no effect{prefix})"


def _experience_event_text(event: tuple) -> str:
    """``Melee +12 (experience (base 10)) -> 64 [skill rose to 3]``: the ability, the points earned, what earned them, the
    accumulator afterwards (the 100 of a level is already taken off) and any rise."""

    _leader_id, _phase, ability, source, points, credit_after, result = event
    name = ability.name.replace("_", " ").title()
    if points is None:  # a note with no gain (a discovery roll)
        return f"{name} {source}: {result}"
    text = f"{name} +{points} ({source}) -> {credit_after}"
    return f"{text} [{result}]" if result else text


def _own_leaders(state: GameState) -> list[tuple[str, str, int]]:
    """(kingdom label, leader label, leader id) of every leader of a Kingdom, in Kingdom then leader order."""

    rows = []
    for leader_id, leader in sorted(state.leaders.items()):
        if leader.kingdom_id is None:
            continue
        kingdom_label, leader_label = _processing_log_leader_label(state, leader_id)
        rows.append((kingdom_label, leader_label, leader_id))
    return sorted(rows, key=lambda row: (row[0], row[2]))


def _experience_start_lines(state: GameState) -> list[str]:
    """The accumulator each Kingdom leader started the turn with (a level is earned at 100)."""

    if not state.experience_start_credit:
        return []
    lines = ["Experience at the start of the turn (accumulator 0-99; at 100 a level is tried):"]
    for kingdom_label, leader_label, leader_id in _own_leaders(state):
        if leader_id in state.experience_start_credit:
            lines.append(f"  {kingdom_label} / {leader_label}: {state.experience_start_credit[leader_id]}")
    lines.append("")
    return lines


def _experience_end_lines(state: GameState) -> list[str]:
    if not state.experience_start_credit:
        return []
    lines = ["", "Experience at the end of the turn (accumulator, change from the start):"]
    for kingdom_label, leader_label, leader_id in _own_leaders(state):
        leader = state.leaders[leader_id]
        start = state.experience_start_credit.get(leader_id)
        if start is None:
            continue
        lines.append(f"  {kingdom_label} / {leader_label}: {leader.experience_credit} (from {start})")
    return lines


def _battle_log_notes(result: object) -> list[str]:
    """For the GM's log: under the order that started a battle, who won and how the loser's "stay or retreat" came out, so
    a battle that was or was not contested can be checked against the numbers."""

    from ak_engine.report.turn_report import _battle_report_of

    report = _battle_report_of(result)
    if report is None or report.province_coord is None or report.battle_result is None:
        return []
    where = f"({report.province_coord.x * 100 + report.province_coord.y:04d})"
    note = f"    battle at {where}: {report.battle_result.winner} won"
    if report.stay_decision_note:
        note += f"; {report.stay_decision_note}"
    if report.stayed_side:
        note += f" -> the {report.stayed_side} stayed: province contested"
    notes = [note]
    result_columns = report.battle_result.columns
    if result_columns:
        columns = "; ".join(
            f"{c.attacker_strength:.1f} vs {c.defender_strength:.1f} -> BRES {c.bres:+d}" for c in result_columns
        )
        notes.append(
            f"    columns (attacker vs defender strength, BRES > 0 attacker): {columns}; "
            f"total BRES {report.battle_result.total_bres:+d}; whole-battle luck index {report.battle_result.bluck_index} "
            "(1-8 favors the defender, 9 even, 10-17 the attacker)"
        )
    if report.duel_challenger_side is not None:
        duel = f"    duel: challenged by the {report.duel_challenger_side}"
        if report.duel_bluff == "succeeded":
            duel += "; the Coward refused but his excuse worked (no 25% loss)"
        elif report.duel_bluff == "failed":
            duel += "; the Coward refused and found no excuse (his troops lose 25%)"
        elif report.duel_combat is not None:
            duel += "; accepted and fought"
        elif report.duel_loser_fled:
            duel += "; refused or fled (his troops lose 25%)"
        notes.append(duel)
    return notes


def format_turn_processing_log(results: list[PhaseDispatchResult], state: GameState) -> list[str]:
    """2026-11-18 (user-requested): one line per real ``run_turn()``
    dispatch attempt (every ``PhaseDispatchResult``, in the exact order
    ``run_turn()`` itself produced them -- phase by phase across every
    leader, not grouped), naming the Kingdom, leader, phase, and real
    ``ActionCode`` ordered -- "OK" when it resolved cleanly, or the real
    exception message otherwise.

    This is the one place a GM can now see *every* order's own real
    success/failure, including the ones a processed turn's own letter
    report never narrates at all -- an order whose own dispatch raised
    (caught only by ``plan_dispatch.py run_leader_plan()``'s own
    intentionally-broad per-phase handler, recorded as ``error`` and
    otherwise discarded) used to vanish completely, with nothing
    anywhere to show it was even attempted (the exact gap the user's
    own "MOVE doesn't work, and nothing is reported" complaint traced
    back to). Bare ``ActionCode.name`` here, not this interface's own
    curated, order-sheet-style ``ACTION_NAME`` (``webapp/app.py``) --
    this is an internal diagnostic log for the GM, not player-facing
    report prose, and importing ``ACTION_NAME`` here would pull this
    module into a circular dependency on ``app.py``, which already
    imports *this* module's own save/load functions.
    """

    lines = [
        "This is a diagnostic log, for the GM only -- it is not part of any Kingdom's own letter report.",
        "One line per order this turn actually tried to dispatch, in the order it was dispatched.",
        "",
    ]
    if not results:
        lines.append("No orders were dispatched this turn (no Kingdom had a real move file, or no leader had any).")
        return lines
    # Leader id 199 is shared by every Valhalla visitor: the log names the one who acted this turn (the GM's log of playtest 0__ T3
    # told Quintilian's orders as "Fusky / Kitralus", the next visitor, who had taken the id by then).
    from ak_engine.orchestrator import _serving_visitor_in_place

    with _serving_visitor_in_place(state):
        lines.extend(_format_turn_processing_log_body(results, state))
    # Phases "P1".."P5" for the GM, as on the compose page (user, 2026-12-30).
    return [as_numbered_on_the_page(line) for line in lines]


def _format_turn_processing_log_body(results: list[PhaseDispatchResult], state: GameState) -> list[str]:
    lines: list[str] = []
    lines.extend(_experience_start_lines(state))
    ledger = list(state.experience_ledger)
    for entry in results:
        kingdom_label, leader_label = _processing_log_leader_label(state, entry.leader_id)
        action_label = entry.action.name if isinstance(entry.action, ActionCode) else "(none)"
        status = "OK" if entry.error is None else f"ERROR: {entry.error}"
        if entry.error is None:
            status += _order_outcome_note(entry.result)
        # The experience the leader earned in this phase (battles, spells, Practice ...), told on the order's own line.
        is_practice = entry.action is ActionCode.PRACTICE
        mine = [
            event for event in ledger
            if event[0] == entry.leader_id and event[1] == entry.phase_label and (event[3] == "practice") == is_practice
        ]
        for event in mine:
            ledger.remove(event)
        if mine:
            status += " | experience: " + "; ".join(_experience_event_text(event) for event in mine)
        lines.append(f"{kingdom_label} / {leader_label} / {entry.phase_label} / {action_label}: {status}")
        lines.extend(_battle_log_notes(entry.result))
    if ledger:
        lines.append("")
        lines.append("Experience earned by leaders outside their own order of the phase (battles they were in, a teacher's Practice ...):")
        for event in ledger:
            _kingdom_label, leader_label = _processing_log_leader_label(state, event[0])
            lines.append(f"  {event[1] or '-'} / {leader_label}: {_experience_event_text(event)}")
    lines.extend(_experience_end_lines(state))
    return lines


def save_turn_processing_log(one_game_dir: Path, turn_number: int, results: list[PhaseDispatchResult], state: GameState) -> None:
    directory = turn_reports_dir(one_game_dir, turn_number)
    directory.mkdir(parents=True, exist_ok=True)
    lines = format_turn_processing_log(results, state)
    (directory / PROCESSING_LOG_FILENAME).write_text("\n".join(lines), encoding="utf-8")


def load_turn_processing_log(one_game_dir: Path, turn_number: int) -> list[str] | None:
    """``None`` if this turn was never processed (or was processed before
    this feature existed -- an older saved turn simply has no log file
    on disk)."""

    path = turn_reports_dir(one_game_dir, turn_number) / PROCESSING_LOG_FILENAME
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8").splitlines()


def save_turn_xk_files(one_game_dir: Path, turn_number: int, state: GameState) -> None:
    """Phase 1026 -- the real binary counterpart to ``save_turn_reports()``
    above, saved the same way and for the same reason: a processed turn's
    own ``GameState`` isn't kept around once a *later* turn has been
    processed (``state.pkl`` holds only the current/live snapshot), so an
    older turn's own XK file can't be rebuilt on demand -- it has to be
    written now, while ``state`` still reflects this exact turn. Builds
    every Kingdom together (``build_xk_worlds_for_all_kingdoms()``) so
    each one's own shared/turn-level byte blocks can copy a sibling
    Kingdom's instead of zero-filling. A Kingdom whose own data can't be
    encoded (``XKExportError``) is simply skipped here -- the text letter
    (already saved) still exists for the GM either way.
    """

    directory = turn_reports_dir(one_game_dir, turn_number)
    directory.mkdir(parents=True, exist_ok=True)
    name = game_name(one_game_dir)
    try:
        worlds = build_xk_worlds_for_all_kingdoms(state)
    except XKExportError:
        return
    for kingdom_id, world in worlds.items():
        try:
            data = write_xk_world(world)
        except (ValueError, struct.error):
            # A GM-set value (e.g. KingdomState.account_number/treasury,
            # edited with no range check in the web editor) outside what
            # a real field's own byte width can hold raises struct.error
            # from the underlying struct.pack() call, not ValueError --
            # caught here too so this Kingdom is skipped the same honest
            # way an XKExportError already is above, instead of crashing
            # process_and_save_current_turn() before save_game() runs
            # and leaving state.pkl stale against the turn reports (and
            # any sibling Kingdoms' own .xk files) already written for
            # this same turn.
            continue
        (directory / xk_filename(name, turn_number + 1, kingdom_id)).write_bytes(data)


def load_turn_xk_file(one_game_dir: Path, turn_number: int, kingdom_id: int) -> bytes | None:
    """``None`` if this turn's own XK file was never saved for this
    Kingdom (never processed, or ``save_turn_xk_files()`` skipped it --
    see that function's own docstring)."""

    directory = turn_reports_dir(one_game_dir, turn_number)
    # Any game name, so a renamed game still finds its files; "<kingdom>.xk" is what earlier turns were saved as.
    for path in [*sorted(directory.glob(f"XK*T{turn_number + 1}.K{kingdom_id}")), directory / f"{kingdom_id}.xk"]:
        if path.is_file():
            return path.read_bytes()
    return None


def processed_turn_numbers(one_game_dir: Path) -> list[int]:
    """Every turn number with at least one saved report, oldest first."""

    directory = one_game_dir / REPORTS_DIRNAME
    if not directory.is_dir():
        return []
    numbers: list[int] = []
    for entry in directory.iterdir():
        if entry.is_dir() and entry.name.startswith("turn_"):
            try:
                numbers.append(int(entry.name.removeprefix("turn_")))
            except ValueError:
                continue
    return sorted(numbers)


def process_and_save_current_turn(root: Path, slug: str, state: GameState, one_game_dir: Path) -> TurnOutcome:
    """Runs ``process_turn()`` against every move file uploaded for
    ``state.turn_number``, then persists the resulting letter reports
    AND each Kingdom's own real XK file (Phase 1026, ``save_turn_xk_
    files()``) under this same turn's own number -- ``TurnOutcome.
    letter_reports`` describes the turn that was *just* processed, not
    the incremented ``state.turn_number`` ``process_turn()`` leaves
    behind) and the updated ``state`` itself. Unlike ``webapp/reports.py
    turn_zero_report()``, a processed turn's own report can't be safely
    regenerated later on demand -- it reflects one real, RNG-driven
    ``run_turn()`` dispatch that already happened and mutated ``state``
    permanently -- so it's saved to disk immediately, right here, rather
    than left for a later "view"/"download" request to recompute.

    A Kingdom with no uploaded file this turn is not an error:
    ``process_turn()`` already gives it the real rulebook-mandated
    missed-deadline Defend/Wait auto-fill, so the GM can process a turn
    with only some Kingdoms having submitted, matching real GM discretion
    over deadlines.

    **2026-11-18 (user-requested)**: also saves ``format_turn_processing_
    log()``'s own real per-order success/failure diagnostic, the same
    way and for the same reason as the letter reports/XK files above --
    ``state`` is only ever this exact post-turn snapshot right here, so
    a later "view" request can't recompute it from scratch.
    """

    processed_turn_number = state.turn_number
    order_file_paths = list(
        uploaded_move_files(one_game_dir, processed_turn_number, state.kingdoms.keys()).values()
    )
    save_turn_start_snapshot(one_game_dir, processed_turn_number, state)  # so the GM can replay this turn
    outcome = process_turn(state, order_file_paths)
    save_turn_reports(one_game_dir, processed_turn_number, outcome.letter_reports)
    save_turn_xk_files(one_game_dir, processed_turn_number, state)
    save_turn_processing_log(one_game_dir, processed_turn_number, outcome.results, state)
    save_game(root, slug, state)
    return outcome


# -- Replaying the last processed turn -----------------------------------------------------------------------------------------
#
# ``state.pkl`` holds only the live state, so a processed turn could not be played again (user report 2026-12-19: the fixes made
# after reading the turn-3 reports could not be tried on that turn). The state as it was when a turn was *about to be
# processed* is therefore saved under ``turn_start/turn_<N>.pkl``; the GM can put the game back to it (the moves of the turn are
# still on disk, and can be changed first) and process the turn again.

TURN_START_DIRNAME = "turn_start"


def turn_start_snapshot_path(one_game_dir: Path, turn_number: int) -> Path:
    return one_game_dir / TURN_START_DIRNAME / f"turn_{turn_number}.pkl"


def save_turn_start_snapshot(one_game_dir: Path, turn_number: int, state: GameState) -> None:
    path = turn_start_snapshot_path(one_game_dir, turn_number)
    path.parent.mkdir(parents=True, exist_ok=True)
    save_game_state(state, path)


def replayable_turn_number(one_game_dir: Path, state: GameState) -> int | None:
    """The turn the GM can play again: the one processed last, provided its starting state was saved (a turn processed before
    this feature existed has none). Only the last one: a turn before it would leave later turns standing on a changed past."""

    last = state.turn_number - 1
    if last < 1 or not turn_start_snapshot_path(one_game_dir, last).is_file():
        return None
    return last


def replay_last_processed_turn(root: Path, slug: str, state: GameState, one_game_dir: Path) -> int:
    """Puts the game back to the state it had before the last processed turn, and removes that turn's reports, XK files and
    processing log. The turn's moves (uploaded or composed) stay as they were. Returns the turn number to process again.
    Raises ``ValueError`` when there is nothing to replay."""

    turn_number = replayable_turn_number(one_game_dir, state)
    if turn_number is None:
        raise ValueError("no processed turn can be replayed (its starting state was not saved)")
    restored = load_game_state(turn_start_snapshot_path(one_game_dir, turn_number))
    shutil.rmtree(turn_reports_dir(one_game_dir, turn_number), ignore_errors=True)
    save_game(root, slug, restored)
    return turn_number
