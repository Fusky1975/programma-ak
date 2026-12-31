"""Every Treat / Break Treat combination of two Kings, every starting relation, every pair of alignments, run through a
real ``run_turn()`` and the real report (user request, 2026-12-16), checked against an independent oracle written from
the rulebook ([8.2] Treat, [8.3] Break Treat) -- plus a multi-turn, five-King random game."""

from __future__ import annotations

import itertools
import random

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.parser.gw_world import DiplomaticRelation as R
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.diplomacy import set_relation
from ak_engine.turn.turn_processor import run_turn

ALIGNMENTS = [Alignment.GOOD, Alignment.EVIL, Alignment.UNDEAD, Alignment.DRUID, Alignment.NEUTRAL]
RANK = {R.ENEMY: 0, R.NEUTRAL: 1, R.ALLIED: 2}
BY_RANK = {0: R.ENEMY, 1: R.NEUTRAL, 2: R.ALLIED}


def _evil(a: Alignment) -> bool:
    return a in (Alignment.EVIL, Alignment.UNDEAD)


def _oracle(al_a, al_b, rel, order_a, order_b):
    """(new relation, told at the top of the report?) from the rulebook alone."""

    a_break, b_break, a_treat, b_treat = order_a == "B", order_b == "B", order_a == "T", order_b == "T"
    druid = al_a is Alignment.DRUID or al_b is Alignment.DRUID
    new = rel
    if a_break and b_break and rel is R.ALLIED:
        new = R.ENEMY
    elif a_break or b_break:
        new = BY_RANK[max(RANK[rel] - 1, 0)]
    elif a_treat and b_treat:
        new = R.ALLIED if (rel is R.ENEMY and druid) else BY_RANK[min(RANK[rel] + 1, 2)]
    elif rel is R.NEUTRAL and ((a_treat and al_a is Alignment.DRUID) or (b_treat and al_b is Alignment.DRUID)):
        new = R.ALLIED
    top = False
    if new is not rel:
        if a_break or b_break:
            top = (a_break and _evil(al_a)) or (b_break and _evil(al_b))
        elif a_treat and b_treat and druid:
            top = True
    return new, top


def _kings(alignments: list[Alignment]) -> GameState:
    state = GameState()
    for k, alignment in enumerate(alignments, start=1):
        state.add_kingdom(KingdomState(k, f"Land{k}", Race.HUMAN, alignment, HexCoord(k, 0)))
        state.add_province(ProvinceState(HexCoord(k, 0), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=k))
        state.add_leader(LeaderState(k * 10, k, f"King{k}", HexCoord(k, 0), is_king=True))
    for a, b in itertools.combinations(range(1, len(alignments) + 1), 2):
        state.kingdoms_met.add(frozenset({a, b}))
        state.kingdoms_met_since[frozenset({a, b})] = 0
    return state


def _split(report: list[str]) -> tuple[str, str]:
    """(the news before "Thus endeth", the news after it up to the letters)."""

    action = next(i for i, line in enumerate(report) if line.startswith("ACTION REPORT"))
    thus = next(i for i, line in enumerate(report) if "Thus endeth" in line)
    end = next(
        (i for i, line in enumerate(report) if line.startswith(("LETTER REPORTS", "STATE OF THE NATION"))), len(report)
    )
    return " ".join(report[action + 1 : thus]), " ".join(report[thus:end])


def _listed_as(report: list[str], name: str) -> R | None:
    start = next(i for i, line in enumerate(report) if line.startswith("DIPLOMACY"))
    current = None
    for line in report[start:]:
        if line.startswith("FINANCES"):
            break
        if "wisely allied" in line:
            current = R.ALLIED
        elif "foolishly at war" in line:
            current = R.ENEMY
        elif "cautiously neutral" in line:
            current = R.NEUTRAL
        elif line.lstrip().startswith(name):
            return current
    return None


CASES = [
    case
    for case in itertools.product(ALIGNMENTS, ALIGNMENTS, [R.ENEMY, R.NEUTRAL, R.ALLIED], "-TB", "-TB")
    if case[3] != "-" or case[4] != "-"
]


@pytest.mark.parametrize("al_a,al_b,rel,order_a,order_b", CASES)
def test_two_kings_every_treat_and_break_treat_combination(al_a, al_b, rel, order_a, order_b):
    state = _kings([al_a, al_b])
    set_relation(state, 1, 2, rel)
    if order_a == "T":
        state.treat_permissions.add((1, 2))
    if order_b == "T":
        state.treat_permissions.add((2, 1))
    if order_a == "B":
        state.break_treat_orders.add((1, 2))
    if order_b == "B":
        state.break_treat_orders.add((2, 1))

    run_turn([], state, board_width=10, rng=random.Random(5))
    if state.diplomacy_fury_notices:  # a Diplomatic Furor of two far-apart Allies is a random extra, not under test here
        return
    expected, expected_top = _oracle(al_a, al_b, rel, order_a, order_b)
    assert state.diplomatic_relation(1, 2) is expected
    assert state.is_allied(1, 2) == (expected is R.ALLIED)

    reports = {k: compose_letter_report([], state, k, random.Random(1), pascal_layout=True) for k in (1, 2)}
    # The DIPLOMACY section of this very report shows the new relation, for both Kings.
    assert _listed_as(reports[1], "King2") is expected
    assert _listed_as(reports[2], "King1") is expected
    # A Treat toward an Evil/Undead King who breaks: the break is told at the top, the refused Treat at the end.
    split_news = expected_top and "B" in (order_a, order_b) and "T" in (order_a, order_b)
    for k, other in ((1, "King2"), (2, "King1")):
        before_thus, after_thus = _split(reports[k])
        if split_news:
            assert other in before_thus and other in after_thus
            continue
        if expected is rel and "T" in (order_a, order_b) and ((order_a == "B" and _evil(al_a)) or (order_b == "B" and _evil(al_b))):
            # Already at war: "no effect" is the Evil breaker's own news, at the top of his report only.
            assert (other in before_thus) == ({1: order_a, 2: order_b}[k] == "B")
            assert other in after_thus
            continue
        assert not (other in before_thus and other in after_thus)
        if expected is not rel:
            assert other in before_thus or other in after_thus  # a change is always told to both Kings
            assert (other in before_thus) == expected_top  # at the start-of-turn spot, or after "Thus endeth"
    # Whoever gave a Treat reads what became of it (accepted, refused or "treated with his ally"); whoever gave a Break
    # Treat against a King already at war reads that it changed nothing -- the order never looks ignored.
    for issuer, order, other in ((1, order_a, "King2"), (2, order_b, "King1")):
        if order == "T" or (order == "B" and rel is R.ENEMY):
            before_thus, after_thus = _split(reports[issuer])
            assert other in before_thus + after_thus


@pytest.mark.parametrize("seed", range(1, 13))
def test_five_kings_twenty_turns_of_random_treats_and_breaks_keep_every_report_coherent(seed):
    rnd = random.Random(seed)
    alignments = [rnd.choice(ALIGNMENTS) for _ in range(5)]
    state = _kings(alignments)
    pairs = list(itertools.combinations(range(1, 6), 2))
    for turn in range(20):
        before = {pair: state.diplomatic_relation(*pair) for pair in pairs}
        treat, brk = set(), set()
        for a, b in itertools.permutations(range(1, 6), 2):
            roll = rnd.random()
            if roll < 0.22:
                treat.add((a, b))
            elif roll < 0.34:
                brk.add((a, b))
        state.treat_permissions, state.break_treat_orders = set(treat), set(brk)
        run_turn([], state, board_width=20, rng=random.Random(seed * 100 + turn))
        furors = {frozenset(f[:2]) for f in state.diplomacy_fury_notices}
        reports = {k: compose_letter_report([], state, k, random.Random(1), pascal_layout=True) for k in range(1, 6)}
        for a, b in pairs:
            got = state.diplomatic_relation(a, b)
            assert state.is_allied(a, b) == (got is R.ALLIED)
            for k, other in ((a, b), (b, a)):
                assert _listed_as(reports[k], f"King{other}") is got
            if frozenset({a, b}) in furors:
                continue
            order_a = "B" if (a, b) in brk else "T" if (a, b) in treat else "-"
            order_b = "B" if (b, a) in brk else "T" if (b, a) in treat else "-"
            if order_a == "-" and order_b == "-":
                assert got is before[(a, b)]
            else:
                assert got is _oracle(alignments[a - 1], alignments[b - 1], before[(a, b)], order_a, order_b)[0]
