import math
import random

import pytest

from mitra_eval import elo


def simulate(true: dict, n_items: int, seed: int, tie: float = 0.0) -> list[tuple]:
    rng = random.Random(seed)
    names = sorted(true)
    games = []
    for k in range(n_items):
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if rng.random() < tie:
                    res = 0.5
                else:
                    res = 1.0 if rng.random() < elo.win_prob(true[a], true[b]) else 0.0
                games.append((f"it{k:04d}", a, b, res))
    return games


def test_win_prob():
    assert elo.win_prob(1600, 1500) == pytest.approx(0.64, abs=0.005)
    assert elo.win_prob(1500, 1500) == 0.5
    assert elo.win_prob(1900, 1500) == pytest.approx(10 / 11)
    assert elo.win_prob(1500, 1620) + elo.win_prob(1620, 1500) == pytest.approx(1.0)


def test_stronger_system_rated_higher():
    games = [("i%d" % k, "A", "B", 1.0) for k in range(7)] + [("j%d" % k, "A", "B", 0.0) for k in range(3)]
    r = elo.fit(games)
    assert r["A"] > r["B"]


def test_argument_order_does_not_matter():
    g1 = [("i1", "A", "B", 1.0), ("i2", "A", "B", 1.0), ("i3", "A", "B", 0.0)]
    g2 = [(i, b, a, 1 - res) for i, a, b, res in g1]
    r1, r2 = elo.fit(g1), elo.fit(g2)
    assert r1["A"] == pytest.approx(r2["A"]) and r1["B"] == pytest.approx(r2["B"])


def test_field_mean_is_1500():
    games = simulate({"A": 1650, "B": 1500, "C": 1400, "D": 1300}, 40, seed=1)
    r = elo.fit(games)
    assert sum(r.values()) / len(r) == pytest.approx(1500)
    assert set(r) == {"A", "B", "C", "D"}


def test_undefeated_and_winless_stay_finite():
    games = [(f"i{k}", "A", "B", 1.0) for k in range(20)]
    r = elo.fit(games)
    assert all(math.isfinite(v) for v in r.values())
    assert r["A"] > r["B"]
    assert r["A"] - 1500 == pytest.approx(1500 - r["B"])
    assert r["A"] - r["B"] < 2000


def test_prior_shrinks_toward_field():
    games = [(f"i{k}", "A", "B", 1.0) for k in range(5)]
    weak, strong = elo.fit(games, prior=0.5), elo.fit(games, prior=5.0)
    assert weak["A"] - weak["B"] > strong["A"] - strong["B"] > 0


def test_all_ties_symmetric():
    r = elo.fit([(f"i{k}", "A", "B", 0.5) for k in range(10)])
    assert r["A"] == pytest.approx(1500) and r["B"] == pytest.approx(1500)


def test_tie_equals_half_win_each():
    ties = elo.fit([("i1", "A", "B", 0.5), ("i2", "A", "B", 0.5)])
    split = elo.fit([("i1", "A", "B", 1.0), ("i2", "A", "B", 0.0)])
    assert ties["A"] == pytest.approx(split["A"]) == pytest.approx(1500)


def test_system_without_games_sits_at_anchor_strength():
    r = elo.fit([("i1", "A", "B", 1.0), ("i2", "A", "B", 0.0)], ["A", "B", "C"])
    assert r["C"] == pytest.approx(1500) and r["A"] == pytest.approx(1500)


def test_recovers_known_gap_two_systems():
    games = simulate({"A": 1600, "B": 1400}, 3000, seed=42)
    r = elo.fit(games)
    assert r["A"] - r["B"] == pytest.approx(200, abs=30)


def test_recovers_known_ratings_four_systems():
    true = {"A": 1700, "B": 1550, "C": 1450, "D": 1300}
    r = elo.fit(simulate(true, 800, seed=7))
    for s in true:
        assert r[s] == pytest.approx(true[s], abs=35)
    assert sorted(r, key=r.get, reverse=True) == ["A", "B", "C", "D"]


def test_bootstrap_ci_contains_point_estimate():
    true = {"A": 1600, "B": 1500, "C": 1400}
    games = simulate(true, 60, seed=3, tie=0.1)
    point = elo.fit(games, sorted(true))
    ci = elo.bootstrap(games, sorted(true), n=100)
    assert set(ci) == set(true)
    for s in true:
        lo, hi = ci[s]
        assert lo <= point[s] <= hi
        assert 0 < hi - lo < 400


def test_bootstrap_deterministic_for_seed():
    games = simulate({"A": 1600, "B": 1500, "C": 1400}, 30, seed=5)
    names = ["A", "B", "C"]
    assert elo.bootstrap(games, names, n=30, seed=11) == elo.bootstrap(games, names, n=30, seed=11)
    assert elo.bootstrap(games, names, n=30, seed=11) != elo.bootstrap(games, names, n=30, seed=12)


def test_bootstrap_resamples_items_not_games():
    # one item only: every resample is the full set, so the CI collapses onto the point estimate
    games = [("only", "A", "B", 1.0), ("only", "A", "B", 1.0), ("only", "A", "B", 0.0)]
    point = elo.fit(games, ["A", "B"])
    lo, hi = elo.bootstrap(games, ["A", "B"], n=10)["A"]
    assert lo == pytest.approx(point["A"]) == pytest.approx(hi)


def test_table_ranks_ordered_and_fields():
    true = {"A": 1650, "B": 1500, "C": 1350}
    games = simulate(true, 50, seed=9)
    rows = elo.table(games, sorted(true), boots=40)
    assert [r["rank"] for r in rows] == [1, 2, 3]
    assert [r["system"] for r in rows] == ["A", "B", "C"]
    assert [r["elo"] for r in rows] == sorted((r["elo"] for r in rows), reverse=True)
    for r in rows:
        assert r["ci_lo"] <= r["elo"] <= r["ci_hi"]
        assert r["games"] == 100 and 0 <= r["winrate"] <= 1
    assert rows == elo.table(games, sorted(true), boots=40)  # deterministic


def test_table_winrate_and_no_boots():
    games = [("i1", "A", "B", 1.0), ("i2", "A", "B", 0.5), ("i3", "A", "B", 1.0), ("i4", "A", "B", 0.0)]
    rows = elo.table(games, ["A", "B", "C"], boots=0)
    by = {r["system"]: r for r in rows}
    assert by["A"]["winrate"] == 0.625 and by["B"]["winrate"] == 0.375
    assert by["A"]["games"] == by["B"]["games"] == 4
    assert by["C"]["games"] == 0 and by["C"]["winrate"] is None
    assert all(r["ci_lo"] is None and r["ci_hi"] is None for r in rows)
    assert by["A"]["rank"] == 1 and by["B"]["rank"] == 3
