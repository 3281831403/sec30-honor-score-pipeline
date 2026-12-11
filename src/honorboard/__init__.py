"""荣誉分赛季入账.

Stages pass plain dicts.  These shapes are the frozen contract:

    Record = {"id": int, "day": int, "season": str, "player": str, "bracket": int, "kills": int, "assists": int, "honor": int}
    Hit    = the same keys as Record
    Spec   = {'season': str, 'min_honor': int, "want": int}

honor is what a season bucket is ranked by, and a question names one
season, a floor on that number and a take.

Every stage charges abstract units for the items it touches.  A caller may hand
in a :class:`Budget`; without one the stage charges a throw-away Budget, so
accounting never survives a call and two runs of the same batch read the same.
"""

from __future__ import annotations

__all__ = ["Budget", "__version__"]

__version__ = "1"


class Budget:
    """Accumulates abstract work units for the stages that touch items."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def spend(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def clear(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Budget(units=%d)" % self.units
