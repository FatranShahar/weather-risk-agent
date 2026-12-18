"""Pure scoring functions, no I/O."""

from bisect import bisect_left


def percentile_ranks(values: list[float]) -> list[float]:
    """pctl(x) = 100 * count(v < x) / N over `values` (the non-missing population).

    The minimum gets 0, the maximum stays < 100, and ties share one rank.
    """
    ordered = sorted(values)
    n = len(ordered)
    return [100.0 * bisect_left(ordered, x) / n for x in values]
