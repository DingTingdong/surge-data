"""Reusable candidate orders for a single scored monthly universe."""

import numpy as np


class MonthlyCandidates:
    """Share rankings across simulations that use the same read-only score frame."""

    def __init__(self, frame, *, reuse=True):
        self.frame = frame
        self.groups = dict(tuple(frame[["date", "code", "cs", "vol20"]].groupby("date")))
        self.reuse = reuse
        self.ranks = {}
        self.orders = {}

    def for_period(self, date, top_k):
        prepared = self.ranks.get(date)
        if prepared is None:
            ranked = self.groups[date].sort_values("cs", ascending=False)
            rank = {code: index for index, code in enumerate(ranked.code, start=1)}
            if self.reuse:
                self.ranks[date] = ranked, rank
        else:
            ranked, rank = prepared
        key = (date, top_k)
        if key in self.orders:
            return rank, self.orders[key]
        order = ranked.head(top_k).assign(v=lambda frame: frame.vol20.fillna(np.inf))
        first = order.sort_values(["v", "cs"], ascending=[True, False]).code
        candidates = tuple(first) + tuple(ranked.code.iloc[top_k:])
        if self.reuse:
            self.orders[key] = candidates
        return rank, candidates


def candidate_book(frame, prepared):
    if prepared is None:
        return MonthlyCandidates(frame, reuse=False)
    if prepared.frame is not frame:
        raise ValueError("Monthly candidates were prepared for a different score frame")
    return prepared
