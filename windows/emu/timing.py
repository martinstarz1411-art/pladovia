"""Fractional fast-forward scheduling, independent of the game's base refresh.

Each display tick gets its share of emulated frames. Whole frames that do not
fit the CPU budget are dropped from the schedule, never from emulation itself.
"""
import math


class FastForwardClock:
    def __init__(self):
        self.reset()

    def reset(self):
        self.last = None
        self.mode = None
        self.fraction = 0.0
        self.debt = 0
        self.max_debt = 0

    def frames_due(self, now, fps, speed, period):
        mode = (fps, speed)
        if self.last is None or self.mode != mode:
            elapsed = period
            self.fraction = 0.0
            self.debt = 0
        else:
            # Never chase a long backlog after a stall, menu or focus change.
            elapsed = max(0.0, min(now - self.last, period * 2))
        self.last, self.mode = now, mode
        if speed <= 0:
            return 120  # CPU deadline, not this ceiling, normally ends the batch.
        self.max_debt = max(1, math.ceil(fps * speed * period))
        credit = self.fraction + elapsed * fps * speed
        due = math.floor(credit + 1e-9)
        self.fraction = max(0.0, credit - due)
        due += self.debt
        self.debt = 0
        return due

    def complete(self, requested, executed):
        # A small carry catches isolated expensive frames without permitting
        # the long catch-up bursts of an unbounded time accumulator.
        if self.mode and self.mode[1] > 0:
            self.debt = min(self.max_debt, max(0, requested - executed))
