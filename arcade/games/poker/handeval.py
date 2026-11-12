"""Tiny deterministic hold'em evaluator + equity estimate, used only by the SCORER (metrics,
both arms identically). Cards use PokerTH's ints: rank = c % 13 (0=2 .. 12=A), suit = c // 13.
"""
from __future__ import annotations

import itertools, random

RANKS = "23456789TJQKA"
SUITS = "dhsc"  # PokerTH suit order (c // 13); see analysis/poker/probe.md for the check


def name(c: int) -> str:
    return RANKS[c % 13] + SUITS[c // 13]


def _rank5(cards) -> tuple:
    rs = sorted((c % 13 for c in cards), reverse=True)
    flush = len({c // 13 for c in cards}) == 1
    uniq = sorted(set(rs), reverse=True)
    straight_hi = None
    if len(uniq) == 5:
        if uniq[0] - uniq[4] == 4:
            straight_hi = uniq[0]
        elif uniq == [12, 3, 2, 1, 0]:
            straight_hi = 3
    counts = sorted(((rs.count(r), r) for r in uniq), reverse=True)
    shape = [n for n, _ in counts]
    tiebreak = [r for _, r in counts]
    if straight_hi is not None and flush:
        return (8, straight_hi)
    if shape == [4, 1]:
        return (7, *tiebreak)
    if shape == [3, 2]:
        return (6, *tiebreak)
    if flush:
        return (5, *rs)
    if straight_hi is not None:
        return (4, straight_hi)
    if shape == [3, 1, 1]:
        return (3, *tiebreak)
    if shape == [2, 2, 1]:
        return (2, *tiebreak)
    if shape == [2, 1, 1, 1]:
        return (1, *tiebreak)
    return (0, *rs)


def best7(cards) -> tuple:
    return max(_rank5(c) for c in itertools.combinations(cards, 5))


def equity_vs_random(hole, board, n=400, seed=0) -> float:
    """Win prob (+½ tie) of `hole` vs ONE uniformly random hand, board completed at random."""
    rng = random.Random(seed * 7919 + sum(hole) * 53 + sum(board))
    used = set(hole) | set(board)
    deck = [c for c in range(52) if c not in used]
    win = 0.0
    for _ in range(n):
        draw = rng.sample(deck, 2 + 5 - len(board))
        opp, rest = draw[:2], draw[2:]
        full = list(board) + rest
        a, b = best7(list(hole) + full), best7(opp + full)
        win += 1.0 if a > b else 0.5 if a == b else 0.0
    return win / n
