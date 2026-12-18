from app.scoring import percentile_ranks


def test_zero_minimum_gets_zero() -> None:
    assert percentile_ranks([0.0, 1.0, 2.0])[0] == 0.0


def test_max_is_below_100() -> None:
    ranks = percentile_ranks([0.5, 3.0, 1.0, 2.0])
    assert max(ranks) == 75.0  # 3 of 4 values are below the max
    assert max(ranks) < 100


def test_ties_share_rank() -> None:
    # 0,0,0 -> nothing below -> 0; both 5s have three values below -> 60
    assert percentile_ranks([0.0, 0.0, 0.0, 5.0, 5.0]) == [0.0, 0.0, 0.0, 60.0, 60.0]


def test_single_value() -> None:
    assert percentile_ranks([7.0]) == [0.0]
