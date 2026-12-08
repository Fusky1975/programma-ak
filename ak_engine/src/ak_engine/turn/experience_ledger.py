"""The GM's log of experience: every point a leader earns while a turn is processed (``turn/experience.py
add_experience()``, Practice's persistent credit and immediate rises), so the processing log can show what each order
earned and where each leader's accumulator started.

While ``turn/turn_processor.py run_turn()`` is working, ``XP_LEDGER`` is the list the events are appended to
(``GameState.experience_ledger``) and ``XP_PHASE`` the label of the phase being carried out; outside it the notes are
dropped. Each event is ``(leader id, phase label, ability, source, points, credit after, result)``.
"""

from __future__ import annotations

from contextvars import ContextVar

from ak_engine.models.enums import Ability
from ak_engine.models.game_state import LeaderState

XP_LEDGER: ContextVar[list | None] = ContextVar("xp_ledger", default=None)
XP_PHASE: ContextVar[str | None] = ContextVar("xp_phase", default=None)
# The dice of the checks made on the way to an experience event (the aptitude gate, the attempt to raise the aptitude):
# collected by ``note_check()`` and attached to the next event by ``note_experience()``.
XP_CHECKS: ContextVar[list[str] | None] = ContextVar("xp_checks", default=None)


def note_check(text: str) -> None:
    """Remembers one check (``aptitude gate 50% rolled 31: failed``) for the next experience event; a no-op outside
    ``run_turn()``."""

    if XP_LEDGER.get() is None:
        return
    checks = XP_CHECKS.get()
    if checks is None:
        checks = []
        XP_CHECKS.set(checks)
    checks.append(text)


def note_experience(leader: LeaderState, ability: Ability, source: str, points: int | None, result: str = "") -> None:
    """Appends one experience event to the turn's ledger (a no-op outside ``run_turn()``). ``points`` ``None`` is a note
    with no gain (a Sage's discovery roll). The checks noted since the last event are told after the result."""

    ledger = XP_LEDGER.get()
    checks = XP_CHECKS.get()
    if checks:
        result = "; ".join(filter(None, [result, *checks]))
        checks.clear()
    if ledger is not None:
        ledger.append((leader.leader_id, XP_PHASE.get() or "", ability, source, points, leader.experience_credit, result))


def note_practice_result(leader: LeaderState, ability: Ability, outcome, credit_before: int) -> None:
    """What one Practice attempt earned: a rise taught at once (no credit), credit (the 100 crossed or not), an aptitude
    rise, or nothing because the aptitude gate failed. Call it after the outcome has been applied to ``leader``."""

    credit_after = outcome.new_credit if outcome.new_credit is not None else credit_before
    points = credit_after - credit_before
    if points < 0:  # the threshold was crossed: the 100 was taken off
        points += 100
    if outcome.skill_rose:
        result = f"skill rose to {outcome.new_skill}" + (" (taught)" if outcome.new_credit is None else " (credit reached 100)")
    elif outcome.aptitude_rose:
        result = f"aptitude rose to {outcome.new_aptitude}"
    elif outcome.new_credit is not None:
        result = ""
    else:
        result = "no gain (aptitude gate failed)"
    note_experience(leader, ability, "practice", points, result)
