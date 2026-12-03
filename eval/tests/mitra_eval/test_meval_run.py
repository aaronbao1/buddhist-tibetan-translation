import pytest

from mitra_eval import prompts, run
from mitra_eval.data import read_jsonl

SPEC = "fake:judge"


# ------------------------------------------------------------------------------------------- plan

def test_plan_both_orders(small_run):
    _, systems = small_run
    tasks = run.plan(["i1", "i2", "i3"], systems, orders="both")
    assert len(tasks) == 3 * 2 + 3 * 2 + 1 * 2
    assert len(set(tasks)) == len(tasks)
    assert all(a < b and first in (a, b) for _, a, b, first in tasks)
    by = {}
    for iid, a, b, first in tasks:
        by.setdefault((iid, a, b), []).append(first)
    assert all(sorted(v) == [a, b] for (_, a, b), v in by.items())


def test_plan_random_one_per_pair_and_deterministic(small_run):
    _, systems = small_run
    ids = ["i1", "i2", "i3"]
    t1 = run.plan(ids, systems, orders="random", seed=5)
    assert len(t1) == 3 + 3 + 1
    assert len({(i, a, b) for i, a, b, _ in t1}) == len(t1)
    assert all(a < b and first in (a, b) for _, a, b, first in t1)
    assert t1 == run.plan(ids, systems, orders="random", seed=5)
    assert set(t1) <= set(run.plan(ids, systems, orders="both"))


def test_plan_random_seed_changes_order_and_uses_both_positions():
    systems = {s: {f"i{k}": "h" for k in range(40)} for s in ("A", "B")}
    ids = sorted(systems["A"])
    t1, t2 = run.plan(ids, systems, orders="random", seed=1), run.plan(ids, systems, orders="random", seed=2)
    assert t1 != t2
    assert {f for *_, f in t1} == {"A", "B"}


def test_plan_skips_missing_system(small_run):
    _, systems = small_run
    tasks = run.plan(["i3"], systems)
    assert {(a, b) for _, a, b, _ in tasks} == {("A", "B")}
    systems["B"]["i3"] = ""  # empty hypothesis counts as missing
    assert run.plan(["i3"], systems) == []
    assert run.plan(["nope"], systems) == []


# ------------------------------------------------------------------------------------------- arena

def test_arena_writes_rows_with_true_quality(small_run, quality_judge, tmp_path):
    items, systems = small_run
    out = tmp_path / "j" / "arena.jsonl"
    ok, bad = run.arena(items, systems, ["i1", "i2", "i3"], SPEC, out, complete=quality_judge)
    assert (ok, bad) == (14, 0) and len(quality_judge.calls) == 14
    rows = read_jsonl(out)
    assert len(rows) == 14
    for r in rows:
        want = {"A": 90.0, "B": 50.0, "C": 20.0}
        assert r["a"] < r["b"]
        assert (r["score_a"], r["score_b"]) == (want[r["a"]], want[r["b"]])  # un-swapped whatever the order
        assert r["result"] == 1.0
        assert r["judge"] == SPEC and r["prompt"] == prompts.version() and r["lang"] == "zh"
    assert {r["first"] for r in rows} == {"A", "B", "C"}


def test_arena_unswaps_when_b_is_first(small_run, fake, pair_hyps, tmp_path):
    """A purely position-biased judge: whoever is shown first gets 90, the other 10."""
    items, systems = small_run
    systems = {s: systems[s] for s in ("A", "B")}
    c = fake({"score_1": 90, "score_2": 10})
    out = tmp_path / "arena.jsonl"
    run.arena(items, systems, ["i1"], SPEC, out, complete=c)
    rows = {r["first"]: r for r in read_jsonl(out)}
    assert (rows["A"]["score_a"], rows["A"]["score_b"], rows["A"]["result"]) == (90.0, 10.0, 1.0)
    assert (rows["B"]["score_a"], rows["B"]["score_b"], rows["B"]["result"]) == (10.0, 90.0, 0.0)
    shown = {pair_hyps(x.user) for x in c.calls}
    assert shown == {(systems["A"]["i1"], systems["B"]["i1"]), (systems["B"]["i1"], systems["A"]["i1"])}
    lb = run.leaderboard(read_jsonl(out), boots=0)
    assert lb["first_position_winrate"] == 1.0 and lb["order_consistency"] == 0.0
    assert lb["board"][0]["elo"] == pytest.approx(1500)  # 'both' cancels pure position bias


def test_arena_ties(small_run, fake, tmp_path):
    items, systems = small_run
    out = tmp_path / "arena.jsonl"
    run.arena(items, systems, ["i1"], SPEC, out, complete=fake({"score_1": 70, "score_2": 70}))
    rows = read_jsonl(out)
    assert len(rows) == 6 and all(r["result"] == 0.5 and r["score_a"] == r["score_b"] == 70.0 for r in rows)


def test_arena_resume(small_run, quality_judge, tmp_path):
    items, systems = small_run
    out = tmp_path / "arena.jsonl"
    assert run.arena(items, systems, ["i1"], SPEC, out, complete=quality_judge) == (6, 0)
    assert run.arena(items, systems, ["i1"], SPEC, out, complete=quality_judge) == (0, 0)
    assert len(quality_judge.calls) == 6 and len(read_jsonl(out)) == 6
    # a new item and a new order of work only judge what is new
    assert run.arena(items, systems, ["i1", "i2"], SPEC, out, complete=quality_judge) == (6, 0)
    assert len(quality_judge.calls) == 12 and len(read_jsonl(out)) == 12


def test_arena_random_orders_resume(small_run, quality_judge, tmp_path):
    items, systems = small_run
    out = tmp_path / "arena.jsonl"
    assert run.arena(items, systems, ["i1", "i2"], SPEC, out, orders="random", complete=quality_judge) == (6, 0)
    assert run.arena(items, systems, ["i1", "i2"], SPEC, out, orders="random", complete=quality_judge) == (0, 0)
    assert run.arena(items, systems, ["i1", "i2"], SPEC, out, orders="both", complete=quality_judge) == (6, 0)


def test_arena_failures_counted_and_retried_next_run(small_run, fake, pair_hyps, tmp_path):
    items, systems = small_run
    state = {"broken": True}

    def fn(user, n):
        if state["broken"] and "src2" in user:
            return "I refuse to answer in JSON"
        return {"score_1": 60, "score_2": 40}

    c = fake(fn)
    out = tmp_path / "arena.jsonl"
    ok, bad = run.arena(items, systems, ["i1", "i2", "i3"], SPEC, out, complete=c)
    assert (ok, bad) == (8, 6)
    assert len(c.calls) == 8 + 6 * 3  # each failure used its three tries
    assert {r["item"] for r in read_jsonl(out)} == {"i1", "i3"}
    state["broken"] = False
    assert run.arena(items, systems, ["i1", "i2", "i3"], SPEC, out, complete=c) == (6, 0)
    assert len(read_jsonl(out)) == 14


def test_arena_backend_exception_does_not_kill_run(small_run, tmp_path):
    items, systems = small_run

    def boom(spec, system, user, *, sample=0):
        raise RuntimeError("backend down")

    out = tmp_path / "arena.jsonl"
    assert run.arena(items, systems, ["i1"], SPEC, out, complete=boom) == (0, 6)
    assert not out.exists()


# ------------------------------------------------------------------------------------------- score

def test_score_rows_and_resume(small_run, quality_judge, tmp_path):
    items, systems = small_run
    out = tmp_path / "j" / "scores.jsonl"
    assert run.score(items, systems, SPEC, out, complete=quality_judge) == (8, 0)
    rows = read_jsonl(out)
    assert len(rows) == 8
    assert {(r["item"], r["system"]) for r in rows} == {(i, s) for s in systems for i in systems[s]}
    assert all(r["score"] == {"A": 90.0, "B": 50.0, "C": 20.0}[r["system"]] for r in rows)
    assert all(r["mqm"] is False and r["judge"] == SPEC and r["prompt"] == prompts.version() for r in rows)
    assert run.score(items, systems, SPEC, out, complete=quality_judge) == (0, 0)
    assert len(quality_judge.calls) == 8 and len(read_jsonl(out)) == 8


def test_score_ids_subset_then_rest(small_run, quality_judge, tmp_path):
    items, systems = small_run
    out = tmp_path / "scores.jsonl"
    assert run.score(items, systems, SPEC, out, ids=["i3"], complete=quality_judge) == (2, 0)
    assert run.score(items, systems, SPEC, out, complete=quality_judge) == (6, 0)


def test_score_mqm_keyed_separately(small_run, fake, tmp_path):
    items, systems = small_run
    out = tmp_path / "scores.jsonl"
    c = fake({"errors": [{"category": "fluency", "severity": "major", "span": "alpha", "explanation": ""}],
              "score": 77})
    assert run.score(items, systems, SPEC, out, ids=["i1"], complete=c) == (3, 0)
    assert run.score(items, systems, SPEC, out, ids=["i1"], mqm=True, complete=c) == (3, 0)
    assert run.score(items, systems, SPEC, out, ids=["i1"], mqm=True, complete=c) == (0, 0)
    rows = read_jsonl(out)
    mq = [r for r in rows if r["mqm"]]
    assert len(mq) == 3 and all(r["mqm_penalty"] == 5 for r in mq)
    assert {r["system"]: r["errors"][0]["span_found"] for r in mq} == {"A": True, "B": False, "C": False}
    assert all("errors" not in r for r in rows if not r["mqm"])


def test_score_failures_counted(small_run, fake, tmp_path):
    items, systems = small_run
    c = fake(lambda user, n: "garbage" if "beta" in user else {"score": 80})
    out = tmp_path / "scores.jsonl"
    assert run.score(items, systems, SPEC, out, complete=c) == (5, 3)
    assert {r["system"] for r in read_jsonl(out)} == {"A", "C"}


def test_score_table_mean_and_ci():
    rows = [{"system": "A", "item": f"i{k}", "score": float(v)} for k, v in enumerate([60, 70, 80, 90, 100])]
    rows += [{"system": "B", "item": f"i{k}", "score": float(v)} for k, v in enumerate([10, 20, 30, 35])]
    rows += [{"system": "C", "item": "i0", "score": 55.0}]
    t = run.score_table(rows, boots=300)
    assert [r["system"] for r in t] == ["A", "C", "B"]
    by = {r["system"]: r for r in t}
    assert by["A"]["mean"] == 80.0 and by["A"]["n"] == 5
    assert by["B"]["mean"] == 23.75 and by["B"]["n"] == 4
    for r in t:
        assert r["ci_lo"] <= r["mean"] <= r["ci_hi"]
    assert 60 <= by["A"]["ci_lo"] < by["A"]["ci_hi"] <= 100
    assert by["C"]["ci_lo"] == by["C"]["ci_hi"] == 55.0
    assert t == run.score_table(rows, boots=300)
    assert run.score_table([]) == []


def test_score_then_table_end_to_end(small_run, quality_judge, tmp_path):
    items, systems = small_run
    out = tmp_path / "scores.jsonl"
    run.score(items, systems, SPEC, out, complete=quality_judge)
    t = run.score_table(read_jsonl(out), boots=50)
    assert [(r["system"], r["mean"], r["n"]) for r in t] == [("A", 90.0, 3), ("B", 50.0, 3), ("C", 20.0, 2)]


# ------------------------------------------------------------------------------------------- leaderboard

@pytest.fixture
def hand_rows(row):
    return [
        row("i1", "A", "B", "A", 80, 60),  # A wins, shown first   -> first won
        row("i1", "A", "B", "B", 80, 60),  # A wins, shown second  -> first lost
        row("i2", "A", "B", "A", 40, 70),  # B wins, shown second  -> first lost
        row("i2", "A", "B", "B", 40, 70),  # B wins, shown first   -> first won
        row("i3", "A", "B", "A", 90, 50),  # first won
        row("i3", "A", "B", "B", 50, 90),  # first won; disagrees with the other order
        row("i4", "A", "B", "A", 70, 70),  # tie
        row("i4", "A", "B", "B", 70, 70),  # tie
    ]


def test_leaderboard_position_stats(hand_rows):
    lb = run.leaderboard(hand_rows, boots=0)
    assert lb["comparisons"] == 8 and lb["items"] == 4
    assert lb["tie_rate"] == 0.25
    assert lb["first_position_winrate"] == pytest.approx(4 / 6, abs=1e-4)
    assert lb["order_consistency"] == 0.75
    assert lb["per_lang"] == {}


def test_leaderboard_board_fields(hand_rows):
    lb = run.leaderboard(hand_rows, boots=20)
    board = {r["system"]: r for r in lb["board"]}
    assert set(board) == {"A", "B"}
    assert board["A"]["pairwise_mean"] == pytest.approx((80 + 80 + 40 + 40 + 90 + 50 + 70 + 70) / 8)
    assert board["B"]["pairwise_mean"] == pytest.approx((60 + 60 + 70 + 70 + 50 + 90 + 70 + 70) / 8)
    assert board["A"]["games"] == 8 and board["A"]["winrate"] == 0.5
    assert sorted(r["rank"] for r in lb["board"]) == [1, 2]
    assert all(r["ci_lo"] <= r["elo"] <= r["ci_hi"] for r in lb["board"])


def test_leaderboard_all_ties_has_no_first_position_rate(row):
    lb = run.leaderboard([row("i1", "A", "B", "A", 5, 5), row("i1", "A", "B", "B", 5, 5)], boots=0)
    assert lb["tie_rate"] == 1.0 and lb["first_position_winrate"] is None and lb["order_consistency"] == 1.0


def test_order_consistency(row):
    assert run.order_consistency([row("i1", "A", "B", "A", 9, 1), row("i2", "A", "B", "B", 9, 1)]) is None
    assert run.order_consistency([]) is None
    rows = [row("i1", "A", "B", "A", 9, 1), row("i1", "A", "B", "B", 9, 1),
            row("i2", "A", "B", "A", 5, 5), row("i2", "A", "B", "B", 9, 1),  # tie vs win: disagree
            row("i3", "A", "B", "A", 1, 9)]                                  # single order: not counted
    assert run.order_consistency(rows) == 0.5


def test_leaderboard_per_lang_only_with_several_languages(row):
    zh = [row("z1", "A", "B", "A", 90, 10, "zh"), row("z1", "A", "B", "B", 90, 10, "zh"),
          row("z2", "A", "B", "A", 80, 20, "zh")]
    bo = [row("b1", "A", "B", "A", 10, 90, "bo"), row("b1", "A", "B", "B", 10, 90, "bo"),
          row("b2", "A", "B", "A", 20, 80, "bo")]
    assert run.leaderboard(zh, boots=5)["per_lang"] == {}
    lb = run.leaderboard(zh + bo, boots=5)
    assert set(lb["per_lang"]) == {"bo", "zh"}
    assert set(lb["per_lang"]["zh"]) == {"A", "B"}
    assert lb["per_lang"]["zh"]["A"]["elo"] > lb["per_lang"]["zh"]["B"]["elo"]
    assert lb["per_lang"]["bo"]["A"]["elo"] < lb["per_lang"]["bo"]["B"]["elo"]
    assert lb["per_lang"]["zh"]["A"]["games"] == 3


def test_leaderboard_systems_filter_restricts_board(row):
    rows = [row("i1", "A", "B", "A", 90, 10), row("i1", "A", "C", "A", 90, 10), row("i1", "B", "C", "B", 90, 10)]
    lb = run.leaderboard(rows, boots=0, systems={"A", "B"})
    assert [r["system"] for r in lb["board"]] == ["A", "B"]
    assert all(r["games"] == 1 for r in lb["board"])
    assert lb["board"][0]["pairwise_mean"] == 90.0






def test_games_filters(row):
    rows = [row("i1", "A", "B", "A", 9, 1, "zh"), row("i2", "A", "C", "A", 1, 9, "bo")]
    assert run.games(rows) == [("i1", "A", "B", 1.0), ("i2", "A", "C", 0.0)]
    assert run.games(rows, lang="bo") == [("i2", "A", "C", 0.0)]
    assert run.games(rows, systems={"A", "B"}) == [("i1", "A", "B", 1.0)]


# ------------------------------------------------------------------------------------------- agreement

def test_spearman():
    assert run.spearman([1, 2, 3], [10, 20, 30]) == 1.0
    assert run.spearman([1, 2, 3], [30, 20, 10]) == -1.0
    assert run.spearman([1, 2, 3, 4], [1, 2, 4, 3]) == 0.8
    assert run.spearman([1, 2], [1, 2]) is None
    assert run.spearman([1, 1, 1], [1, 2, 3]) is None  # no variance
    assert run.spearman([1, 2, 2, 3], [1, 2, 2, 3]) == 1.0  # ties get average ranks
    assert run._ranks([10, 30, 20, 20]) == [1.0, 4.0, 2.5, 2.5]


def _three(row, flip=False):
    q = {"A": 90, "B": 50, "C": 10}
    rows = []
    for k in range(3):
        for a, b in (("A", "B"), ("A", "C"), ("B", "C")):
            for first in (a, b):
                sa, sb = (q[b], q[a]) if flip else (q[a], q[b])
                rows.append(row(f"i{k}", a, b, first, sa, sb))
    return rows


def test_agreement_perfect(row):
    ag = run.agreement(_three(row), _three(row))
    assert ag["shared_comparisons"] == 18 and ag["systems"] == 3
    assert ag["verdict_agreement"] == 1.0 and ag["decided_agreement"] == 1.0
    assert ag["elo_spearman"] == 1.0
    assert list(ag["elo"]) == ["A", "B", "C"]
    assert all(v[0] == v[1] for v in ag["elo"].values())


def test_agreement_inverted(row):
    ag = run.agreement(_three(row), _three(row, flip=True))
    assert ag["verdict_agreement"] == 0.0 and ag["decided_agreement"] == 0.0
    assert ag["elo_spearman"] == -1.0
    assert ag["elo"]["A"][0] > 1500 > ag["elo"]["A"][1]


def test_agreement_two_systems_spearman_none(row):
    rows = [row("i1", "A", "B", "A", 9, 1), row("i1", "A", "B", "B", 9, 1)]
    ag = run.agreement(rows, rows)
    assert ag["elo_spearman"] is None and ag["verdict_agreement"] == 1.0 and ag["systems"] == 2


def test_agreement_uses_shared_comparisons_only_and_ties(row):
    r1 = [row("i1", "A", "B", "A", 9, 1), row("i1", "A", "B", "B", 9, 1), row("i2", "A", "B", "A", 9, 1),
          row("i9", "A", "B", "A", 9, 1)]
    r2 = [row("i1", "A", "B", "A", 9, 1), row("i1", "A", "B", "B", 5, 5), row("i2", "A", "B", "A", 1, 9),
          row("i8", "A", "B", "A", 9, 1)]
    ag = run.agreement(r1, r2)
    assert ag["shared_comparisons"] == 3
    assert ag["verdict_agreement"] == pytest.approx(1 / 3, abs=1e-4)
    assert ag["decided_agreement"] == 0.5  # the tie is left out




def test_agreement_from_two_fake_judges(small_run, quality_judge, fake, tmp_path):
    items, systems = small_run
    o1, o2 = tmp_path / "j1.jsonl", tmp_path / "j2.jsonl"
    run.arena(items, systems, ["i1", "i2"], "fake:one", o1, complete=quality_judge)
    run.arena(items, systems, ["i1", "i2"], "fake:two", o2, complete=quality_judge)
    ag = run.agreement(read_jsonl(o1), read_jsonl(o2))
    assert ag["shared_comparisons"] == 12 and ag["verdict_agreement"] == 1.0 and ag["elo_spearman"] == 1.0
