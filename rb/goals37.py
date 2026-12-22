"""Local calibration for the full financial fixture only."""
from typing import NamedTuple
import hashlib


class Profile(NamedTuple):
    name: str
    mean: float
    worst: int
    size: int
    digest: str

    def validate(self, image):
        if len(image) != self.size or hashlib.sha256(image).hexdigest() != self.digest:
            raise ValueError("goal37 is calibrated only for compare/full.root")


PROFILES = (
    Profile("standard",108.62217,646,7192,"988e61bfd3c92ecb0af1fa1288d2f10d6a841f4d2930cdf8319d3b390abc5d2a"),
    Profile("suffix",109.46573642857143,647,6976,"d992def5c1b7c101614d4221d0ec871b68b111b06b0fa55768241fd6eb0a6f0e"),
    Profile("shared",109.43159285714286,647,6888,"43017c197a4ca205a63432ef5d3d195db213d551af4ff89a5a07a97014a836f0"),
)


def choose(goal, size=None, worst=None):
    feasible = [p for p in PROFILES if (size is None or p.size <= size)
                and (worst is None or p.worst <= worst)]
    if not feasible:
        raise ValueError("no measured profile meets both budgets")
    metrics = ("mean", "worst", "size")
    best = {m:min(getattr(p,m) for p in feasible) for m in metrics}

    def key(p):
        score = (max(getattr(p,m)/best[m] for m in metrics)
                 if goal == "balanced" else getattr(p,goal))
        return score, p.mean, p.worst, p.size
    return min(feasible,key=key)
