"""Plays whole turns with random orders, the way the GM plays them: a game made through the web interface, the
"Compose Moves" page of every Kingdom filled in at random, the turn processed. Looks for what a check of one action at
a time cannot find: orders that crash, orders that leave no line, unrendered template marks, broken bookkeeping.

``python tests/random_play.py [games] [turns] [first_seed]`` plays more than the test suite does."""

from __future__ import annotations

import random
import re
import sys
import tempfile
import traceback
from collections import Counter
from contextlib import contextmanager
from html import unescape
from pathlib import Path

from ak_engine.models.enums import ABILITY_NAME, ActionCode, Maneuver
from ak_engine.models.game_state import ArmyState, ArmyType, Quality
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import describe_turn_results
from ak_engine.turn.valhalla_execution import VALHALLA_VISITOR_LEADER_ID
from ak_engine.webapp.app import create_app
from ak_engine.webapp.games import create_game, game_dir, open_game, save_game
from ak_engine.webapp.turn_processing import process_and_save_current_turn

# Errors that are game refusals (the report tells them), not faults of the program.
GAME_REFUSALS = ("AlreadyThereMoveError", "MovementExhaustedError", "IllegalMoveFromContestedError", "TransportIllegalMoveError")
# Marks of the report templates that must never reach a letter (``#`` is a number sign, legitimately).
UNRENDERED = re.compile(r"[<^\\$\[\]{}~|@]|(?<!  )(?<! is )\bNone\b(?! at present)|\(\)|\bnan\b")
SILENT_ACTIONS = (ActionCode.WAIT, ActionCode.NO_ACTION, ActionCode.MOVE_ABORT)


# The page runs to tens of megabytes: read with regular expressions, several times faster than ``html.parser``.
_FIELD = re.compile(r"<(select|/select|option|input|textarea)\b([^>]*)>")
_ATTRIBUTE = re.compile(r'([\w-]+)(?:="([^"]*)")?')


_PLACEHOLDER = re.compile(r'data-load="shown" data-prefix="(\w+)" data-leader-id="(\d+)" data-path="(\d+)" data-start="(\d+)"')


class _Form:
    """The fields of a page: ``selects[name] = [values]``, ``inputs[name] = (type, value)``."""

    def __init__(self, page: str) -> None:
        self.selects: dict[str, list[str]] = {}
        self.inputs: dict[str, tuple[str, str]] = {}
        options: list[str] | None = None
        for tag, text in _FIELD.findall(page):
            if tag == "/select":
                options = None
                continue
            if tag == "option":
                if options is not None:
                    value = text.partition('value="')[2].partition('"')[0]
                    options.append(unescape(value))
                continue
            attributes = {key: unescape(value) for key, value in _ATTRIBUTE.findall(text)}
            name = attributes.get("name")
            if not name:
                continue
            if tag == "select":
                options = self.selects[name] = []
            else:
                self.inputs[name] = (attributes.get("type") or "text", attributes.get("value", ""))


def _random_plan(form: dict[str, str], prefix: str, slots: dict[int, list[str]], rng: random.Random) -> None:
    """An Encounter Plan the composer accepts: no gaps, Flee and Fire Arrow at most once, Steal only first."""

    length = rng.choice((0, 1, 1, 2, 2, 3))
    used: set[str] = set()
    once = {str(int(Maneuver.FLEE)), str(int(Maneuver.SHOOT))}
    for position, slot in enumerate(sorted(slots)):
        value = slots[slot][0]
        if position < length:
            choices = [
                v for v in slots[slot]
                if v != "" and not (v in once and v in used) and not (v == str(int(Maneuver.STEAL)) and position)
            ]
            if choices:
                value = rng.choice(choices)
                used.add(value)
        form[f"{prefix}_{slot}"] = value


def _random_form(html: str, rng: random.Random) -> dict[str, str]:
    page = _Form(html)
    form: dict[str, str] = {}
    plans: dict[str, dict[int, list[str]]] = {}
    for name, values in page.selects.items():
        if not values:
            continue
        slot = re.fullmatch(r"((?:\w+_)?tactic_\d+(?:_\d+)?|sp_tactic_\d+)_(\d+)", name)
        if slot and not re.search(r"_(spell|item|say|gift)_", name):
            plans.setdefault(slot.group(1), {})[int(slot.group(2))] = values
            continue
        filled = [value for value in values if value != ""]
        if "vote" in name or name.startswith("election"):
            form[name] = values[0]
        else:
            form[name] = rng.choice(filled) if filled else ""
    for prefix, slots in plans.items():
        _random_plan(form, prefix, slots, rng)
    for name, (kind, value) in page.inputs.items():
        if kind == "hidden":
            form[name] = value
        elif kind in ("checkbox", "radio"):
            if rng.random() < 0.3:
                form[name] = value or "on"
        elif "say" in name:
            form[name] = rng.choice(["hello", "3", "1", "who goes there"])
        elif kind == "number":
            form[name] = str(rng.randint(0, 6))
        else:
            form[name] = rng.choice(["", "1", "2", "5", "40"])
    return form


def _filled_page(client, url: str, html: str, rng: random.Random) -> dict[str, str]:
    """The page filled at random, with the orders of the hired and charmed characters: as the browser does, their fields
    are asked for when the command that opens them is chosen."""

    form = _random_form(html, rng)
    commands = {"hire_nested": ActionCode.HIRE, "cast_nested": ActionCode.CAST, "use_mi_nested": ActionCode.USE_MI}
    for prefix, leader, path, start in _PLACEHOLDER.findall(html):
        if form.get(f"action_{leader}_{path}") == str(int(commands[prefix])):
            query = f"?prefix={prefix}&leader_id={leader}&path={path}&start={start}"
            form.update(_random_form(client.get(f"{url}/nested_editor{query}").get_data(as_text=True), rng))
    return form


def _enrich(state, rng: random.Random) -> None:
    """Gold, heroes, talents, magic items, armies and neighbours, so that many more kinds of order can be given."""

    for kingdom in state.kingdoms.values():
        kingdom.treasury = 300
    kings = {leader.kingdom_id: leader for leader in state.leaders.values() if leader.is_king}
    free = [leader for leader in state.leaders.values() if leader.kingdom_id is None]
    rng.shuffle(free)
    meeting = kings[min(kings)].location  # one hero of every Kingdom starts here: meetings, thefts, fights
    for kingdom_id, king in kings.items():
        for place in (king.location, king.location, meeting):
            if free:
                hero = free.pop()
                hero.kingdom_id, hero.location = kingdom_id, place
                for army in state.armies_commanded_by(hero.leader_id):
                    army.kingdom_id, army.location = kingdom_id, place
    for leader in state.leaders.values():
        feature = next((f for f in state.features.values() if f.coord == leader.location), None)
        if leader.kingdom_id is not None and feature is not None:
            feature.discovered_by_kingdom[leader.kingdom_id] = 3
    spare = [f for f in state.features.values()]
    rng.shuffle(spare)
    for leader in [leader for leader in state.leaders.values() if leader.kingdom_id is not None]:
        if spare and rng.random() < 0.8:  # a place to Search under his feet
            feature = spare.pop()
            feature.coord = leader.location
            feature.discovered_by_kingdom[leader.kingdom_id] = 3
    army_id = max(state.armies, default=0) + 1
    for leader in list(state.leaders.values()):
        if leader.kingdom_id is None:
            continue
        raw = [0] * 31
        for index in range(15):
            raw[index * 2] = rng.choice([0, 0, 1, 2, 3, 4, 6])
            raw[index * 2 + 1] = 4
        leader.skills = SkillTable(raw)
        for treasure in rng.sample([t for t in Treasure if 1 <= t.value <= 66], 4):
            state.add_item(treasure, leader.leader_id, charges=rng.randint(1, 3) if 15 <= treasure.value <= 34 else 0)
        if rng.random() < 0.6:
            for _ in range(rng.randint(1, 2)):
                state.armies[army_id] = ArmyState(
                    army_id, leader.kingdom_id, rng.choice(list(ArmyType)[:6]), Quality.AVERAGE, leader.location,
                    commanded_by=leader.leader_id,
                )
                army_id += 1


def _told_elsewhere(state, entry) -> bool:
    """Nothing is told for the order of a character who died (a King's Heir takes his number at the end of the turn) or
    went back to Valhalla, and a march that ends in a battle is told by the battle."""

    leader = state.leaders.get(entry.leader_id)
    if entry.leader_id == VALHALLA_VISITOR_LEADER_ID and (
        "not found" in str(getattr(entry.result, "reason", "")) or getattr(entry.result, "location", 0) is None
    ):
        return True  # a visitor's order for a phase after he has gone (his number is the next visitor's too)
    if getattr(entry.result, "mutual_initiator_id", None) not in (None, entry.leader_id):
        return True  # the meeting two characters share is told once
    if leader is None or leader.is_royal_heir or type(entry.result).__name__ == "NoOpResult":
        return True
    return getattr(entry.result, "battle_report", None) is not None


def _bookkeeping(state) -> list[str]:
    problems = []
    for kingdom_id, kingdom in state.kingdoms.items():
        if kingdom.treasury < 0:
            problems.append(f"kingdom {kingdom_id} treasury {kingdom.treasury}")
    for item in state.items.values():
        if item.charges < 0:
            problems.append(f"item {item.treasure.name} charges {item.charges}")
        owner = item.owner_leader_id
        if owner is not None and owner not in state.leaders and owner not in state.dead_leaders:
            problems.append(f"item {item.treasure.name} held by the missing #{owner}")
    for army in state.armies.values():
        if army.commanded_by is not None and army.commanded_by not in state.leaders:
            problems.append(f"army {army.army_id} commanded by the missing #{army.commanded_by}")
        elif army.commanded_by is not None and army.location != state.leaders[army.commanded_by].location:
            problems.append(f"army {army.army_id} is not where its commander #{army.commanded_by} is")
    return problems


@contextmanager
def _repeatable(seed: int):
    """The same seed plays the same game: the module's generator is seeded, and so is every ``random.Random()`` the
    program creates without a seed of its own."""

    original = random.Random
    master = original(seed)

    class Seeded(original):
        def __init__(self, x=None):
            super().__init__(master.getrandbits(64) if x is None else x)

    state = random.getstate()
    random.Random = Seeded
    random.seed(seed)
    try:
        yield
    finally:
        random.Random = original
        random.setstate(state)


def play(
    root: Path, seed: int, turns: int, actions: Counter | None = None, refused: Counter | None = None, inspect=None
) -> list[str]:
    """One game of ``turns`` turns; the problems found (an empty list: none). ``inspect(where, entry, state)`` is called
    for every order that crashed or left no line, to look into it."""

    with _repeatable(seed):
        return _play(root, seed, turns, actions, refused, inspect)


def _play(root: Path, seed: int, turns: int, actions, refused, inspect) -> list[str]:
    rng = random.Random(seed)
    app = create_app(games_root=root)
    app.testing = True
    client = app.test_client()
    meta = create_game(root, f"Random play {seed}")
    for name, race, alignment in (("Aldric", "HUMAN", "GOOD"), ("Elara", "ELVEN", "NEUTRAL"), ("Grom", "ORCISH", "EVIL")):
        data = {"name": name, "race": race, "alignment": alignment, "temper": "BRAVE", "talent_MELEE": "2", "talent_SAGE": "2"}
        client.post(f"/games/{meta.slug}/players", data=data)
    client.post(f"/games/{meta.slug}/world", data={"seed": str(seed)})
    _, state = open_game(root, meta.slug)
    if len(state.kingdoms) < 2:
        return [f"seed {seed}: the world was not created"]
    _enrich(state, rng)
    save_game(root, meta.slug, state)

    problems: list[str] = []
    for turn in range(1, turns + 1):
        where = f"seed {seed} turn {turn}"
        _, state = open_game(root, meta.slug)
        for kingdom_id, kingdom in state.kingdoms.items():
            if kingdom.out_of_game:
                continue
            page = client.get(f"/games/{meta.slug}/turns/{kingdom_id}/compose")
            if page.status_code != 200:
                if page.status_code >= 500:
                    problems.append(f"{where}: compose page of kingdom {kingdom_id}: {page.status_code}")
                continue
            try:
                saved = client.post(
                    f"/games/{meta.slug}/turns/{kingdom_id}/compose",
                    data=_filled_page(client, f"/games/{meta.slug}/turns/{kingdom_id}/compose", page.get_data(as_text=True), rng),
                    headers={"X-Requested-With": "fetch"},
                )
            except Exception as exc:  # noqa: BLE001 -- any crash is a finding
                problems.append(f"{where}: saving kingdom {kingdom_id}: {_where(exc)}")
                continue
            if saved.status_code != 200:  # the composer saves anything, listing what looks wrong: a refusal is a fault
                reason = (saved.get_json(silent=True) or {}).get("error")
                problems.append(f"{where}: saving kingdom {kingdom_id}: {saved.status_code} {reason}")
            elif refused is not None and saved.is_json:
                for warning in (saved.get_json() or {}).get("warnings", []):
                    refused[re.sub(r"\d+|^.*?\(#\d+\) ", "", warning)[:110]] += 1
        _, state = open_game(root, meta.slug)
        try:
            outcome = process_and_save_current_turn(root, meta.slug, state, game_dir(root, meta.slug))
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{where}: processing the turn: {_where(exc)}")
            break
        for entry in outcome.results:
            action = entry.action.name if isinstance(entry.action, ActionCode) else str(entry.phase_label)
            if entry.error is not None:
                if type(entry.error).__name__ not in GAME_REFUSALS:
                    problems.append(f"{where}: {action}: {type(entry.error).__name__}: {entry.error}")
                    if inspect is not None:
                        inspect(where, entry, state)
                    continue
            if entry.action is None or entry.action in SILENT_ACTIONS:
                continue
            if actions is not None:
                actions[action] += 1
            try:
                lines = describe_turn_results(
                    [entry], state, random.Random(seed), board_width=state.board_width, ability_names=ABILITY_NAME
                )
            except Exception as exc:  # noqa: BLE001
                problems.append(f"{where}: telling {action}: {_where(exc)}")
                continue
            if not lines and not _told_elsewhere(state, entry):
                reason = getattr(entry.result, "reason", None)
                if getattr(entry.result, "blocked_by_neutral_relations", False):
                    reason = "blocked by neutral"
                applied = getattr(entry.result, "applied", getattr(entry.result, "accepted", None))
                problems.append(f"{where}: {action} left no line ({type(entry.result).__name__}, {applied}, {reason})")
                if inspect is not None:
                    inspect(where, entry, state)
        for kingdom_id, letter in outcome.letter_reports.items():
            for line in letter:
                # prose only: the drawn maps and tables ("no race") are not sentences; a Say quotes the player's own words
                if UNRENDERED.search(line) and re.search(r"[a-z]+ [a-z]+ [a-z]+", line) and "Sayeth" not in line and "no race" not in line:
                    problems.append(f"{where}: letter {kingdom_id}: {line.strip()[:160]!r}")
        problems.extend(f"{where}: {text}" for text in _bookkeeping(state))
    return problems


def _where(exc: BaseException) -> str:
    frame = traceback.extract_tb(exc.__traceback__)[-1]
    return f"{type(exc).__name__}: {exc} ({Path(frame.filename).name}:{frame.lineno})"


def main() -> None:
    games, turns, first = (int(value) for value in (sys.argv[1:4] + ["5", "4", "1"][len(sys.argv[1:4]):]))
    actions: Counter = Counter()
    refused: Counter = Counter()
    found: list[str] = []
    for seed in range(first, first + games):
        with tempfile.TemporaryDirectory() as root:
            found.extend(play(Path(root), seed, turns, actions, refused))
    for line in found:
        print(line)
    print(f"--- {games} games of {turns} turns, {sum(actions.values())} orders, {len(found)} problems")
    print(dict(actions.most_common()))
    print("refused by the composer (saved as no order):")
    for text, count in refused.most_common(25):
        print(f"  {count:4} {text}")


if __name__ == "__main__":
    main()
