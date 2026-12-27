"""[7]: "Le battaglie si svolgono alla fine della fase, dopo che tutti i personaggi hanno effettuato le proprie azioni."

While ``turn/turn_processor.py run_turn()`` plays a phase, an army that enters a province where it has to fight (or that
it has to conquer) only moves there; what follows is queued here as a ``PendingAttack`` and settled once every character
has acted (the original does the same: ``AK.EXE`` loops over the characters and only then calls the battle routine of
``AK.OVR``, one province at a time).

Outside ``run_turn()`` nothing is queued (``current_phase_battles()`` is ``None``) and each order resolves at once, so the
single orders (``execute_move()``, ``execute_pursue()``, ...) can still be used on their own.

This module only keeps the queue; the resolver is ``turn_processor._resolve_phase_battles()``. It imports nothing of the
engine at run time, so every module that starts or fights a battle can use it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ak_engine.models.game_state import HexCoord
    from ak_engine.turn.battle_orchestrator import MultiAttackerBattle, MultiAttackerParty


@dataclass(slots=True)
class PendingAttack:
    """One contingent that entered ``province`` to fight for it. ``settle`` receives the battle it ended up in, or
    ``None`` when none of its armies was still there at the end of the phase."""

    province: "HexCoord"
    party: "MultiAttackerParty"
    settle: Callable[["MultiAttackerBattle | None"], None]
    label: str | None = None
    loser_retreats: bool = True


@dataclass(slots=True)
class PhaseBattles:
    attacks: list[PendingAttack] = field(default_factory=list)
    # What depends on the outcome of the battles (a defending general beaten or pursuing), run after all of them.
    after: list[Callable[[], None]] = field(default_factory=list)
    # Where each attacking army came from this phase: its way of retreat ([7.4]).
    origin_of: dict[int, "HexCoord"] = field(default_factory=dict)
    # Armies that retreated from a battle of this phase: they take part in no other one ("unità sconfitta che si ritira in
    # una provincia, non può aiutare a difendere questa provincia nella stessa fase"; the original marks them the same).
    retreated: set[int] = field(default_factory=set)
    # Armies of the invaders still waiting for their turn in the province being fought: they are no side of this battle.
    waiting: set[int] = field(default_factory=set)

    def clear(self) -> None:
        """Start of a new phase."""

        self.attacks.clear()
        self.after.clear()
        self.origin_of.clear()
        self.retreated.clear()
        self.waiting.clear()


_CURRENT: ContextVar[PhaseBattles | None] = ContextVar("ak_phase_battles", default=None)


def current_phase_battles() -> PhaseBattles | None:
    """The queue of the phase being played, ``None`` outside ``run_turn()``."""

    return _CURRENT.get()


@contextmanager
def battles_at_phase_end() -> Iterator[PhaseBattles]:
    battles = PhaseBattles()
    token = _CURRENT.set(battles)
    try:
        yield battles
    finally:
        _CURRENT.reset(token)


def armies_out_of_battle() -> set[int]:
    """The armies standing in a province that take no part in the battle about to be fought there."""

    battles = _CURRENT.get()
    return set() if battles is None else battles.retreated | battles.waiting


def after_the_battles(action: Callable[[], None]) -> None:
    """Run ``action`` once the battles of the phase are fought (at once outside ``run_turn()``)."""

    battles = _CURRENT.get()
    if battles is None:
        action()
    else:
        battles.after.append(action)
