"""The GM's Processing Log of a turn: what every character did or could not do, and what changed in the world.

It is a diagnostic page for the GM only, never part of a Kingdom's letter report. In order of reading:

* a legend of the terms used;
* "Look here first": every order that failed, had no effect or was not carried out;
* the turn itself, phase by phase, in the order things happened;
* the end of turn: what changed in the world from the start of the turn, whatever the cause (taxes, upkeep,
  desertions, plague, diplomacy ...), found by comparing a ``snapshot_world()`` taken before the turn with the state after it;
* the experience accumulators.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Mapping, Sequence

from ak_engine.models.enums import ActionCode
from ak_engine.models.game_state import GameState
from ak_engine.models.map import HexCoord
from ak_engine.turn.army_naming import make_army_ordinal
from ak_engine.turn.plan_dispatch import PhaseDispatchResult
from ak_engine.webapp.moves_compose import as_numbered_on_the_page

LEGEND = """\
HOW TO READ THIS LOG
  P1 ... P5     the five phases of the turn (Spring, Early Summer, Late Summer, Fall, Early Winter).
  (#57)         the number of a character, army or place of power. Provinces are 4 digits, column then row (0405).

  Orders
    OK                the order was carried out. This does not mean it succeeded: read the words that follow.
    NO EFFECT         the order was tried but achieved nothing (the reason follows).
    ERROR             the order was refused as impossible (the reason follows).
    NOT CARRIED OUT   the order was never tried (the reason follows).
    prob. 60% rolled 78    the chance of success and the die: it succeeds when the die is below the chance.
    A march to a far province goes on by itself in the next phases and takes their place. If its next step is
    impossible the march ends there, the log says why, and the character carries out the order of that phase.

  Experience (a line under the order)
    Druid +5 ... -> 86     Talent, points earned, what the character now holds towards the next level.
                           At 100 a level is tried and the 100 is taken off.
    [...]                  detail: "gain round(10 x 1.17)" = base points times a random factor; "aptitude gate" = the
                           roll that lets a level through (easier the higher the Aptitude); "credit 19 + 12" = old + new.

  Battles
    A battle is fought in columns: one group of attackers against one group of defenders, side by side.
    strength      the fighting value of a column, attacker first.
    BRES          the result of one column: 0 even, above 0 the attacker wins it, below 0 the defender does,
                  from -5 to +5 (the further from 0, the more one side is destroyed). "total" adds the columns up.
    luck index    one die for the whole battle: 1-8 favours the defender, 9 is even, 10-17 favours the attacker.
    stays ... under X     whether the beaten side stays in the province (contested) or retreats: it stays when the
                          winner's strength divided by what the loser has left is under the number shown
                          (a number below 0, such as -1.00, means it can never stay).
    duel          the challenge between the two commanders before the battle.
""".splitlines()

ACTION_WORDS = {
    ActionCode.LMOVE: "Move",
    ActionCode.EXPLORE: "Explore",
    ActionCode.SEARCH: "Search",
    ActionCode.RECRUIT: "Recruit",
    ActionCode.DISBAND: "Disband",
    ActionCode.HIRE: "Hire",
    ActionCode.FIRE: "Fire",
    ActionCode.LEAVE: "Leave armies",
    ActionCode.PICK_UP: "Pick Up",
    ActionCode.CAST: "Cast",
    ActionCode.USE_MI: "Use item",
    ActionCode.CHALLENGE: "Challenge",
    ActionCode.PRACTICE: "Practice",
    ActionCode.ASPY: "Spy",
    ActionCode.TRADE: "Trade/Give",
    ActionCode.DEFEND: "Defend",
    ActionCode.PURSUE: "Pursue",
    ActionCode.TRAIL: "Trail",
    ActionCode.WAIT: "Wait",
    ActionCode.SUCC_TRAIL: "Trail",
    ActionCode.MOVE_ABORT: "Move cancelled",
}

SKIP_REASONS = {
    "dead": "the character had died earlier in the turn",
    "visitor_left": "the Valhalla visitor had already left",
    "visitor_allowance": "the Valhalla visitor had used up his actions: he waited",
    "sick": "the character was sick and practised instead",
    "chasing": "still busy with a chase begun earlier (Pursue, Trail or a march to a far province)",
    "patrol": "his Patrol found an intruder, which took the phase",
    "defend": "his Defend order sent him to an invaded province (or back home), which took the phase",
    "dismissed": "he was dismissed: his remaining orders are dropped",
    "changed_side": "he changed Kingdom (Charm or Resurrection): his old orders are dropped",
    "out_of_action": "he was killed or dismissed before his turn to act",
    "unknown": "no outcome was recorded (please report this)",
}

ERROR_WORDS = {
    "naval_land_hop": "a fleet cannot sail from one land province straight to another",
    "insufficient_water_transport": "not enough sea transport for the land armies",
    "flooding_transport": "not enough transport over the flooded province",
    "ent_shoreline": "Ents cannot cross this shore",
    "dinosaur_shoreline": "Dinosaurs cannot cross this shore",
    "mermen_air_transport": "Mermen cannot be carried there by air",
}

# Results that say with a flag whether the order achieved anything, and the flag's name.
_SUCCESS_FLAGS = ("applied", "hired", "fired", "accepted", "caught_up", "spied_on", "moved")

_ROW = "-" * 78


def province_code(coord: HexCoord | None) -> str:
    return "?" if coord is None else f"{coord.x * 100 + coord.y:04d}"


def _province(state: GameState, coord: HexCoord | None) -> str:
    province = state.provinces.get(coord) if coord is not None else None
    name = getattr(province, "name", None)
    return f"{name} ({province_code(coord)})" if name else province_code(coord)


def _words(value: object) -> str:
    name = getattr(value, "name", None) or str(value)
    return name.replace("_", " ").title()


def _kingdom(state: GameState, kingdom_id: int | None) -> str:
    if kingdom_id is None:
        return "Independent"
    kingdom = state.kingdoms.get(kingdom_id)
    return kingdom.name if kingdom is not None else f"Kingdom #{kingdom_id}"


def leader_labels(state: GameState, leader_id: int) -> tuple[str, str]:
    """``(kingdom, character)`` looked up in the state after the turn; the dead are still known."""

    leader = state.leaders.get(leader_id) or state.dead_leaders.get(leader_id)
    if leader is None:
        return "?", f"Leader #{leader_id}"
    return _kingdom(state, leader.kingdom_id), f"{leader.name} (#{leader_id})"


def _leader(state: GameState, leader_id: int) -> str:
    return leader_labels(state, leader_id)[1]


def _army(state: GameState, army_id: int) -> str:
    army = state.army_of_this_turn(army_id)
    if army is None:
        return f"army #{army_id}"
    skeletal = "Skeletal " if army.is_skeletal else ""
    return f"{make_army_ordinal(army_id)} {skeletal}{_words(army.army_type)} (#{army_id})"


# -- what an order did ------------------------------------------------------------------------------------------------------


def order_outcome_note(result: object) -> str:
    """What a Cast was, on whom and, when it came to a roll, the chance and the dice -- so a failure is seen to be bad
    luck ("spell failed prob. 60% rolled 78"); a Search with a Steal tells its chances and dice too."""

    steal_notes = getattr(result, "steal_notes", ())
    if steal_notes:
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
    parts = [part for part in (detail, body) if part]
    return f" ({': '.join(parts)})" if parts else ""


def _move_status(state: GameState, result: object) -> tuple[str, str]:
    where = _province(state, getattr(result, "new_location", None))
    if getattr(result, "blocked_by_neutral_relations", False):
        destination = _province(state, getattr(result, "blocked_destination", None))
        owner = _kingdom(state, getattr(result, "blocked_owner_kingdom_id", None))
        return "NO EFFECT", f"did not march into {destination}: relations with {owner} are Neutral"
    if not result.moved:
        if getattr(result, "battle_report", None) is not None:
            return "OK", "attacked and did not take the province"
        return "NO EFFECT", "did not move (no way towards the destination)"
    words = f"to {where}"
    if not getattr(result, "reached_target", True):
        words += " (on the way: the destination is further)"
    if getattr(result, "conquered", False):
        words += ", conquered it"
    return "OK", words


def _recruit_status(state: GameState, result: object) -> tuple[str, str]:
    blocked = (
        ("limit_blocked", "recruiting limit"),
        ("gold_blocked", "not enough gold"),
        ("incompatible", "not compatible"),
        ("treat_blocked", "no Treaty"),
        ("territory_blocked", "territory"),
        ("province_locked", "province already recruited from"),
        ("elven_slot_required", "needs an Elven unit's place"),
        ("non_native_type_not_owned", "type not native and not owned"),
    )
    parts = []
    if result.recruited:
        units = ", ".join(f"{_words(u.army_type)} (#{u.army_id}, {u.gold_paid} gold)" for u in result.recruited)
        parts.append(f"raised {units}")
    for name, why in blocked:
        counts = Counter(_words(t) for t in getattr(result, name, []))
        if counts:
            what = ", ".join(f"{n} x {t}" if n > 1 else t for t, n in counts.items())
            parts.append(f"refused {what}: {why}")
    return ("OK" if result.recruited else "NO EFFECT"), "; ".join(parts) or "nothing raised"


def _army_list_status(state: GameState, result: object) -> tuple[str, str]:
    parts = []
    if result.succeeded:
        parts.append("done for " + ", ".join(_army(state, a) for a in result.succeeded))
    if result.skipped:
        parts.append("skipped " + ", ".join(_army(state, a) for a in result.skipped))
    return ("OK" if result.succeeded else "NO EFFECT"), "; ".join(parts) or "no army to act on"


def _encounter_text(state: GameState, result: object) -> str:
    """A wandering monster check of a march."""

    if result.monster is None:
        return "wandering monsters: none met"
    text = f"wandering monster: a {_words(result.monster)} at {_province(state, result.coord)}"
    if result.evaded_via_diplomacy:
        return text + " -- talked past it"
    if result.evaded_via_sense_danger:
        return text + " -- sensed and avoided"
    if not result.combat_occurred:
        return text + " -- no fight"
    if result.leader_died:
        return text + " -- the character was KILLED"
    if result.hero_fled:
        return text + " -- the character fled"
    if result.monster_fled:
        return text + " -- the monster fled"
    winner = {"a": "the character won", "b": "the monster won"}.get(result.winner, "nothing decided")
    return text + f" -- {winner}" + (f", {result.gold_found} gold found" if result.gold_found else "")


def order_status(state: GameState, entry: PhaseDispatchResult) -> tuple[str, str]:
    """``(status, words)`` of one order: "OK", "NO EFFECT" or "ERROR", and what happened."""

    if entry.error is not None:
        text = str(entry.error)
        if text.endswith("the mover is already there"):
            return "ERROR", "already in that province"
        return "ERROR", ERROR_WORDS.get(text, text)
    result = entry.result
    kind = type(result).__name__
    if kind in ("MoveExecutionResult", "MultiAttackerMoveResult"):
        if kind == "MoveExecutionResult":
            return _move_status(state, result)
        return ("OK" if result.moved else "NO EFFECT"), f"joint march to {_province(state, result.new_location)}"
    if kind == "RecruitExecutionResult":
        return _recruit_status(state, result)
    if kind == "ArmyListExecutionResult":
        return _army_list_status(state, result)
    note = order_outcome_note(result).strip()
    if note.startswith("(") and note.endswith(")"):
        note = note[1:-1]
    reason = getattr(result, "reason", None)
    for flag in _SUCCESS_FLAGS:
        if getattr(result, flag, None) is False:
            return "NO EFFECT", note or reason or ""
    if kind == "PatrolExecutionResult":
        return "OK", f"met {_leader(state, result.target_leader_id)}" if result.intercepted else "on patrol, nobody met"
    if kind == "DefendRequest":
        return "OK", f"standing order to defend from {_province(state, result.location)}"
    return "OK", note


# -- events that are not an order of a character ------------------------------------------------------------------------------


def _event_line(state: GameState, entry: PhaseDispatchResult) -> str | None:
    """The one-line telling of an entry that is not an order, or None when it is an order."""

    result = entry.result
    kind = type(result).__name__
    if entry.phase_label == "hero-wander":
        return (
            f"Wandering hero {_leader(state, result.entity_id)}: {_province(state, result.origin)} -> "
            f"{_province(state, result.destination)}"
        )
    if entry.phase_label == "army-wander":  # the number is an ARMY's, not a character's
        army = state.army_of_this_turn(result.entity_id)
        owner = _kingdom(state, army.kingdom_id) if army is not None else "?"
        return (
            f"Wandering army {_army(state, result.entity_id)} [{owner}]: {_province(state, result.origin)} -> "
            f"{_province(state, result.destination)}"
        )
    if entry.phase_label == "mercenary-quality":
        if result.kind == "dissolved":
            outcome = "broke up"
        else:
            outcome = f"quality {'rose' if result.kind == 'up' else 'dropped'} to {_words(result.new_quality)}"
            outcome += " and broke up" if result.dissolved_too else ""
        return f"Mercenaries {_words(result.army_type)} (#{result.army_id}) at {_province(state, result.coord)}: {outcome}"
    if entry.phase_label in ("valhalla-visit", "gate-angel-visit"):
        source = "Valhalla" if entry.phase_label == "valhalla-visit" else "Gate Angel"
        return f"{source}: {_leader(state, entry.leader_id)} will serve {leader_labels(state, entry.leader_id)[0]}"
    if entry.phase_label == "guild-assassination":
        if result.already_dead:
            told = "the target was already dead"
        else:
            told = "succeeded" if result.attempt.succeeded else "failed"
        return f"Assassins' Guild against {_leader(state, entry.leader_id)}: {told}"
    if entry.phase_label == "plague-spread":
        return f"The plague spread to {_province(state, result)}"
    if entry.phase_label == "double-agent-report":
        error = f": ERROR: {entry.error}" if entry.error is not None else ""
        return f"Double agent report from {_leader(state, entry.leader_id)}{error}"
    return None


def _who(state: GameState, entry: PhaseDispatchResult) -> str:
    kingdom, leader = leader_labels(state, entry.leader_id)
    return f"{kingdom} / {leader}"


def _entry_line(state: GameState, entry: PhaseDispatchResult) -> str:
    result = entry.result
    kind = type(result).__name__
    label = entry.phase_label
    if entry.error is None and kind == "RandomEncounterResult":
        return f"{_who(state, entry)} / {label} / {_encounter_text(state, result)}"
    if entry.error is None and kind == "DefendReinforcement":
        return (
            f"{_who(state, entry)} / {label} / Defend: marches from {_province(state, result.origin)} to the invaded "
            f"{_province(state, result.target)}" + ("" if result.decision == "marched" else f" ({result.decision})")
        )
    if entry.error is None and kind == "DefendReturn":
        return (
            f"{_who(state, entry)} / {label} / Defend: goes back from {_province(state, result.from_province)} to "
            f"{_province(state, result.home)}"
        )
    if entry.leader_id == 0 and label == "forced-rebattle":
        return f"Battle that could not be resolved: ERROR: {entry.error}"
    action = entry.action
    word = ACTION_WORDS.get(action, "Battle" if label == "forced-rebattle" else kind)
    if label == "forced-rebattle":
        label, word = "end of phase", "Battle"
    status, words = order_status(state, entry)
    computer = " (given by the computer in place of an order that could not be carried out)" if entry.alternate else ""
    line = f"{_who(state, entry)} / {label} / {word}{computer}: {status}"
    return f"{line} -- {words}" if words else line


# -- experience -----------------------------------------------------------------------------------------------------------


def _experience_event_text(event: tuple) -> str:
    """``Melee +12 (experience (base 10)) -> 64 [skill rose to 3]``."""

    _leader_id, _phase, ability, source, points, credit_after, result = event
    name = ability.name.replace("_", " ").title()
    if points is None:  # a note with no gain (a discovery roll)
        return f"{name} {source}: {result}"
    text = f"{name} +{points} ({source}) -> {credit_after}"
    return f"{text} [{result}]" if result else text


def _experience_summary(state: GameState) -> list[str]:
    if not state.experience_start_credit:
        return []
    rows = []
    for leader_id, leader in state.leaders.items():
        start = state.experience_start_credit.get(leader_id)
        if leader.kingdom_id is not None and start is not None:
            kingdom, label = leader_labels(state, leader_id)
            rows.append((kingdom, leader_id, f"  {kingdom} / {label}: {start} -> {leader.experience_credit}"))
    return ["", _ROW, "EXPERIENCE HELD (start of the turn -> end; at 100 a level is tried)"] + [row[2] for row in sorted(rows)]


# -- battles --------------------------------------------------------------------------------------------------------------


def battle_log_notes(result: object, state: GameState | None = None) -> list[str]:
    """Under the order or entry that carries a battle: who won, the columns, the luck, the duel, and whether the beaten
    side stayed, so that a province contested or not can be checked against the numbers."""

    from ak_engine.report.turn_report import _battle_report_of

    report = _battle_report_of(result)
    if report is None or report.province_coord is None or report.battle_result is None:
        return []
    battle = report.battle_result
    where = province_code(report.province_coord) if state is None else _province(state, report.province_coord)
    heading = f"    BATTLE at {where}: the {battle.winner} won"
    commanders = [
        f"{side} commander {_leader(state, leader_id)} [{leader_labels(state, leader_id)[0]}]"
        for side, leader_id in (
            ("attacking", report.attacker_commander_leader_id), ("defending", report.defender_commander_leader_id),
        )
        if state is not None and leader_id is not None and leader_id >= 0
    ]
    notes = [heading, *(f"      {text}" for text in commanders)]
    for number, column in enumerate(battle.columns, start=1):
        notes.append(
            f"      column {number}: strength {column.attacker_strength:.1f} (attacker) vs "
            f"{column.defender_strength:.1f} (defender) -> BRES {column.bres:+d}"
        )
    if battle.columns:
        notes.append(
            f"      total BRES {battle.total_bres:+d}; luck index {battle.bluck_index} "
            "(1-8 favours the defender, 9 even, 10-17 the attacker)"
        )
    if report.duel_challenger_side is not None:
        duel = f"      duel: challenged by the {report.duel_challenger_side}"
        if report.duel_bluff == "succeeded":
            duel += "; the Coward refused but his excuse worked (no 25% loss)"
        elif report.duel_bluff == "failed":
            duel += "; the Coward refused and found no excuse (his troops lose 25%)"
        elif report.duel_combat is not None:
            duel += "; accepted and fought"
        elif report.duel_loser_fled:
            duel += "; refused or fled (his troops lose 25%)"
        notes.append(duel)
    if report.stay_decision_note:
        stay = f"      after: {report.stay_decision_note}"
        if report.stayed_side:
            stay += f" -> the {report.stayed_side} stayed: province contested"
        notes.append(stay)
    elif report.stayed_side:
        notes.append(f"      after: the {report.stayed_side} stayed: province contested")
    return notes


# -- what changed in the world ----------------------------------------------------------------------------------------------


@dataclass
class WorldSnapshot:
    """What the world looked like as the turn began, to tell at the end what changed."""

    treasury: dict[int, int] = field(default_factory=dict)
    discoveries: dict[int, frozenset] = field(default_factory=dict)
    owners: dict[HexCoord, int | None] = field(default_factory=dict)
    leaders: dict[int, tuple[str, int | None]] = field(default_factory=dict)  # id -> (name, kingdom)
    armies: dict[int, tuple[object, int | None, object, str]] = field(default_factory=dict)  # type, kingdom, quality, name
    relations: dict[frozenset, object] = field(default_factory=dict)


def snapshot_world(state: GameState) -> WorldSnapshot:
    return WorldSnapshot(
        treasury={k: kingdom.treasury for k, kingdom in state.kingdoms.items()},
        discoveries={k: frozenset(kingdom.discoveries) for k, kingdom in state.kingdoms.items()},
        owners={coord: province.owner_kingdom_id for coord, province in state.provinces.items()},
        leaders={i: (leader.name, leader.kingdom_id) for i, leader in state.leaders.items()},
        armies={i: (a.army_type, a.kingdom_id, a.quality, _army(state, i)) for i, a in state.armies.items()},
        relations=dict(state.diplomatic_relations),
    )


def _money_lines(state: GameState, before: WorldSnapshot) -> list[str]:
    lines = []
    for kingdom_id, kingdom in sorted(state.kingdoms.items()):
        was = before.treasury.get(kingdom_id)
        if was is None:
            continue
        parts = [f"  {kingdom.name}: {was} -> {kingdom.treasury} gold"]
        revenue = state.turn_revenue_credited.get(kingdom_id, 0)
        upkeep = state.turn_maintenance_by_kingdom.get(kingdom_id)
        paid = upkeep.debited if upkeep is not None else 0  # armies and characters together
        parts.append(f"taxes +{revenue}")
        if upkeep is not None:
            parts.append(f"upkeep -{paid} (armies {upkeep.army_debited}, characters {paid - upkeep.army_debited})")
        other = kingdom.treasury - was - revenue + paid
        if other:
            parts.append(f"other (recruiting, hiring, gifts, loot ...) {other:+d}")
        lines.append("; ".join(parts))
        if upkeep is None:
            continue
        for ids, what in (
            (upkeep.unpaid_army_ids, "left unpaid"),
            (upkeep.demoted_army_ids, "lost a rank for lack of pay"),
            (upkeep.deserted_army_ids, "deserted for lack of pay"),
            (upkeep.disbanded_army_ids, "disbanded for lack of pay"),
        ):
            if ids:
                lines.append(f"      armies {what}: " + ", ".join(_army(state, i) for i in ids))
        for ids, what in ((upkeep.deserted_leader_ids, "deserted"), (upkeep.standby_leader_ids, "stand by unpaid")):
            if ids:
                lines.append(f"      characters that {what}: " + ", ".join(_leader(state, i) for i in ids))
    for event in state.turn_raid_events:
        monster = _words(event.monster)
        where = _province(state, event.province_coord)
        if event.kind == "thunderbird":
            lines.append(f"  The Thunderbird stopped a {monster} raiding {where}")
        else:
            lines.append(f"  {where} was plundered by a {monster}: {event.damage} gold less in taxes")
    for penalty in state.turn_blackmail_penalties:
        lines.append(
            f"  Unpaid blackmail: {_kingdom(state, penalty.kingdom_id)} loses {penalty.amount} gold "
            f"({_kingdom(state, penalty.blackmailer_kingdom_id)})"
        )
    return lines


def _province_lines(state: GameState, before: WorldSnapshot) -> list[str]:
    return [
        f"  {_province(state, coord)}: {_kingdom(state, before.owners[coord])} -> {_kingdom(state, province.owner_kingdom_id)}"
        for coord, province in sorted(state.provinces.items(), key=lambda item: province_code(item[0]))
        if coord in before.owners and before.owners[coord] != province.owner_kingdom_id
    ]


def _character_lines(state: GameState, before: WorldSnapshot) -> list[str]:
    lines = []
    for leader_id, (name, kingdom_id) in sorted(before.leaders.items()):
        leader = state.leaders.get(leader_id)
        if leader is None or leader.name != name:  # (a Valhalla visitor leaves and another takes his number)
            fate = "died" if leader_id in state.dead_leaders and leader is None else "left the game"
            lines.append(f"  {name} (#{leader_id}) [{_kingdom(state, kingdom_id)}]: {fate}")
        elif leader.kingdom_id != kingdom_id:
            lines.append(f"  {name} (#{leader_id}): {_kingdom(state, kingdom_id)} -> {_kingdom(state, leader.kingdom_id)}")
    for leader_id, leader in sorted(state.leaders.items()):
        was = before.leaders.get(leader_id)
        if was is None or was[0] != leader.name:
            lines.append(f"  {leader.name} (#{leader_id}) [{_kingdom(state, leader.kingdom_id)}]: new in the game")
    return lines


def _army_lines(state: GameState, before: WorldSnapshot) -> list[str]:
    lines = []
    for army_id, (_type, kingdom_id, quality, name) in sorted(before.armies.items()):
        army = state.armies.get(army_id)
        if army is None:
            lines.append(f"  gone: {name} [{_kingdom(state, kingdom_id)}]")
            continue
        changes = []
        if army.kingdom_id != kingdom_id:
            changes.append(f"{_kingdom(state, kingdom_id)} -> {_kingdom(state, army.kingdom_id)}")
        if army.quality != quality:
            changes.append(f"{_words(quality)} -> {_words(army.quality)}")
        if changes:
            lines.append(f"  {name} [{_kingdom(state, army.kingdom_id)}]: " + "; ".join(changes))
    for army_id, army in sorted(state.armies.items()):
        if army_id not in before.armies:
            lines.append(
                f"  new: {_army(state, army_id)} {_words(army.quality)} [{_kingdom(state, army.kingdom_id)}] "
                f"at {_province(state, army.location)}"
            )
    return lines


def _diplomacy_lines(state: GameState, before: WorldSnapshot) -> list[str]:
    lines = []
    pairs = set(before.relations) | set(state.diplomatic_relations)
    for pair in sorted(pairs, key=sorted):
        was, now = before.relations.get(pair), state.diplomatic_relations.get(pair)
        if was == now or len(pair) != 2 or (was is None and _words(now) == "Neutral"):
            continue
        first, second = sorted(pair)
        lines.append(
            f"  {_kingdom(state, first)} and {_kingdom(state, second)}: "
            f"{_words(was) if was is not None else 'Neutral'} -> {_words(now) if now is not None else 'Neutral'}"
        )
    for kingdom_id, kingdom in sorted(state.kingdoms.items()):
        for discovery in sorted(set(kingdom.discoveries) - before.discoveries.get(kingdom_id, frozenset()), key=str):
            lines.append(f"  {kingdom.name} now has the discovery: {_words(discovery)}")
    return lines


def _change_sections(state: GameState, before: WorldSnapshot | None) -> list[str]:
    if before is None:
        return []
    lines = ["", _ROW, "END OF TURN -- what changed since the turn began, whatever the cause"]
    for title, rows in (
        ("Gold", _money_lines(state, before)),
        ("Provinces that changed ruler", _province_lines(state, before)),
        ("Characters", _character_lines(state, before)),
        ("Armies", _army_lines(state, before)),
        ("Diplomacy and discoveries", _diplomacy_lines(state, before)),
    ):
        lines.append("")
        lines.append(f"{title}:")
        lines.extend(rows or ["  nothing"])
    return lines


# -- the log ----------------------------------------------------------------------------------------------------------------

_PHASE_NAMES = {"P0": "Spring", "P1": "Early Summer", "P2": "Late Summer", "P3": "Fall", "P4": "Early Winter"}


def format_turn_processing_log(
    results: Sequence[PhaseDispatchResult],
    state: GameState,
    *,
    before: WorldSnapshot | None = None,
    not_found: Mapping[int, Sequence[int]] | None = None,
    not_of_kingdom: Mapping[int, Sequence[int]] | None = None,
    automatic_kingdoms: Sequence[int] = (),
) -> list[str]:
    """The whole log. ``results`` are the entries of ``run_turn()`` in the order they happened; ``before`` the
    ``snapshot_world()`` taken before the turn; ``not_found`` the characters of each Kingdom's move file that are not in
    the game; ``not_of_kingdom`` those in the file who are no longer that Kingdom's; ``automatic_kingdoms`` the Kingdoms
    that sent no move file."""

    lines = [
        "This is a diagnostic log, for the GM only -- it is not part of any Kingdom's own letter report.",
        "",
        *LEGEND,
    ]
    # Leader id 199 is shared by every Valhalla visitor: the log names the one who acted this turn.
    from ak_engine.orchestrator import _serving_visitor_in_place

    with _serving_visitor_in_place(state):
        body = _turn_lines(results, state, not_found or {}, not_of_kingdom or {}, automatic_kingdoms)
        changes = _change_sections(state, before)
        experience = _experience_summary(state)
    # Phases "P1".."P5" for the GM, as on the compose page (user, 2026-12-30).
    return lines + [as_numbered_on_the_page(line) for line in [*body, *changes, *experience]]  # not the legend


def _turn_lines(
    results: Sequence[PhaseDispatchResult],
    state: GameState,
    not_found: Mapping[int, Sequence[int]],
    not_of_kingdom: Mapping[int, Sequence[int]],
    automatic_kingdoms: Sequence[int],
) -> list[str]:
    body: list[str] = []
    problems: list[str] = []

    for kingdom_id in automatic_kingdoms:
        problems.append(f"{_kingdom(state, kingdom_id)}: no move file -- the automatic Defend/Wait orders were given")
    for kingdom_id, leader_ids in sorted(not_found.items()):
        for leader_id in leader_ids:
            problems.append(
                f"{_kingdom(state, kingdom_id)} / {_leader(state, leader_id)}: NOT CARRIED OUT -- in the move file but no "
                "longer in the game (dead or gone): all his orders were ignored"
            )
    for kingdom_id, leader_ids in sorted(not_of_kingdom.items()):
        for leader_id in leader_ids:
            problems.append(
                f"{_kingdom(state, kingdom_id)} / {_leader(state, leader_id)}: NOT CARRIED OUT -- in the move file but no "
                "longer of this Kingdom: the orders written there were ignored"
            )

    skipped: dict[str, list[tuple[int, str, str]]] = {}
    for leader_id, label, action_name, reason in state.skipped_orders:
        skipped.setdefault(label, []).append((leader_id, action_name, reason))

    ledger = list(state.experience_ledger)
    current_phase: str | None = None
    closed: set[str] = set()

    def close_phase(label: str | None) -> None:
        if label is None or label in closed:
            return
        closed.add(label)
        for leader_id, action_name, reason in skipped.get(label, []):
            kingdom, leader = leader_labels(state, leader_id)
            word = ACTION_WORDS.get(ActionCode[action_name], action_name)
            line = f"{kingdom} / {leader} / {label} / {word}: NOT CARRIED OUT -- {SKIP_REASONS.get(reason, reason)}"
            body.append(line)
            problems.append(line)

    def open_phase(label: str) -> None:
        nonlocal current_phase
        close_phase(current_phase)
        current_phase = label
        body.extend(["", _ROW, f"PHASE {label} -- {_PHASE_NAMES[label]}"])

    wanted = [label for label in _PHASE_NAMES if label in skipped or any(e.phase_label == label for e in results)]
    events_opened = False
    for entry in results:
        label = entry.phase_label
        if label in _PHASE_NAMES and label != current_phase:
            for earlier in wanted:  # a phase in which every order was skipped still gets its heading
                if earlier < label and earlier not in closed and earlier != current_phase:
                    open_phase(earlier)
            open_phase(label)
        event = _event_line(state, entry)
        if event is not None:
            if label not in _PHASE_NAMES and label != "plague-spread" and not events_opened:
                close_phase(current_phase)
                events_opened = True
                body.extend(["", _ROW, "AFTER THE FIVE PHASES"])
            body.append(event)
            continue
        line = _entry_line(state, entry)
        body.append(line)
        if any(f": {status}" in line for status in ("ERROR", "NO EFFECT")):
            problems.append(line)
        # The experience the character earned with this order (or, for a Practice, by practising).
        is_practice = entry.action is ActionCode.PRACTICE
        mine = [
            e for e in ledger
            if e[0] == entry.leader_id and e[1] == label and (e[3] == "practice") == is_practice
        ]
        for e in mine:
            ledger.remove(e)
            body.append(f"    experience: {_experience_event_text(e)}")
        body.extend(battle_log_notes(entry.result, state))
    for label in wanted:
        if label not in closed and label != current_phase:
            open_phase(label)
    close_phase(current_phase)

    if not results and not state.skipped_orders:
        body.append("No orders were dispatched this turn (no Kingdom had a real move file, or no leader had any).")
    if ledger:
        body.extend(["", _ROW, "OTHER EXPERIENCE (battles, a teacher's Practice, discovery rolls ...)"])
        for event in ledger:
            body.append(f"  {event[1] or '-'} / {_leader(state, event[0])}: {_experience_event_text(event)}")

    head = ["", _ROW, "LOOK HERE FIRST -- orders that failed, had no effect or were not carried out"]
    head.extend(f"  {line}" for line in problems) if problems else head.append("  none")
    return head + body
