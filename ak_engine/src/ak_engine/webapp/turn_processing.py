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
import logging
import shutil
import struct
import warnings
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Collection, Mapping, Sequence

from werkzeug.utils import secure_filename

from ak_engine.models.enums import ActionCode
from ak_engine.models.game_state import GameState
from ak_engine.orchestrator import TurnOutcome, process_turn
from ak_engine.parser.errors import K1ParseError
from ak_engine.parser.k1_moves import parse_k1_moves_file
from ak_engine.parser.xk_world_writer import write_xk_world
from ak_engine.persistence import load_game_state, save_game_state
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.webapp.games import game_name, ma_filename, save_game, xk_filename
from ak_engine.webapp.map_image import kingdom_map_jpeg
from ak_engine.webapp.processing_log import WorldSnapshot, format_turn_processing_log, snapshot_world
from ak_engine.webapp.processing_log import battle_log_notes as _battle_log_notes  # noqa: F401
from ak_engine.webapp.processing_log import order_outcome_note as _order_outcome_note  # noqa: F401
from ak_engine.webapp.processing_log import _experience_event_text  # noqa: F401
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


def save_turn_processing_log(
    one_game_dir: Path,
    turn_number: int,
    results: list[PhaseDispatchResult],
    state: GameState,
    *,
    before: WorldSnapshot | None = None,
    not_found: Mapping[int, Sequence[int]] | None = None,
    not_of_kingdom: Mapping[int, Sequence[int]] | None = None,
    automatic_kingdoms: Sequence[int] = (),
) -> None:
    """Writes the GM's log of the turn (``webapp/processing_log.py``)."""

    directory = turn_reports_dir(one_game_dir, turn_number)
    directory.mkdir(parents=True, exist_ok=True)
    lines = format_turn_processing_log(
        results, state, before=before, not_found=not_found, not_of_kingdom=not_of_kingdom,
        automatic_kingdoms=automatic_kingdoms
    )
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


def save_turn_map_files(one_game_dir: Path, turn_number: int, state: GameState) -> None:
    """The colour map (MA file) of every Kingdom, drawn now for the same reason as the XK files: only now is ``state``
    as this turn left it. A map that can't be drawn never stops the turn; the server log says why."""

    directory = turn_reports_dir(one_game_dir, turn_number)
    directory.mkdir(parents=True, exist_ok=True)
    name = game_name(one_game_dir)
    for kingdom_id in state.kingdoms:
        try:
            data = kingdom_map_jpeg(state, kingdom_id, name, turn_number)
        except Exception:
            logging.getLogger(__name__).exception("no map for Kingdom %s at turn %s", kingdom_id, turn_number)
            continue
        (directory / ma_filename(name, turn_number, kingdom_id)).write_bytes(data)


def load_turn_map_file(one_game_dir: Path, turn_number: int, kingdom_id: int) -> bytes | None:
    """``None`` if no map was saved for this Kingdom at this turn (a turn processed before maps existed)."""

    for path in sorted(turn_reports_dir(one_game_dir, turn_number).glob(f"MA*T{turn_number}.K{kingdom_id}.jpg")):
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
    before = snapshot_world(state)  # to tell the GM what changed
    outcome = process_turn(state, order_file_paths)
    save_turn_reports(one_game_dir, processed_turn_number, outcome.letter_reports)
    save_turn_xk_files(one_game_dir, processed_turn_number, state)
    save_turn_map_files(one_game_dir, processed_turn_number, state)
    save_turn_processing_log(
        one_game_dir,
        processed_turn_number,
        outcome.results,
        state,
        before=before,
        not_found={k: r.not_found_leader_ids for k, r in outcome.bridge_reports.items() if r.not_found_leader_ids},
        not_of_kingdom={
            k: r.not_of_kingdom_leader_ids for k, r in outcome.bridge_reports.items() if r.not_of_kingdom_leader_ids
        },
        automatic_kingdoms=sorted(set(before.treasury) - set(outcome.bridge_reports)),
    )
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
