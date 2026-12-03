#!/usr/bin/env python3
"""Multi-family evaluation runner for T02 (pointwise J1/J2/J4/bdrc + 3-family pairwise arena + ref metrics).

Runs resumable, atomic-write evaluations using `eval/src` (`mitra_eval` + `bdrc_eval`):
  - Pointwise methods: `strict-bdrc-v2`, `atomic-clause-mqm`, `evidence-armed-judge` (auto-wired to
    `data/processed/lexicon_bo/lexicon.sqlite`), and legacy `bdrc` (exact Forgues comparability to E23/E24).
  - Pairwise Arena: `pair-choice-noref` in BOTH orders (`first="a"` and `first="b"`) across 3 independent
    judge families (`opus`: Claude, `argon`: Gemini, `gpt54`: neutral OpenAI external anchor).
  - Reference metrics on `mitra-bo-wd`: offline `chrF++` + optional ref-backed pairwise (`pair`).
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PIPELINE_SRC = REPO / "pipeline" / "src"
EVAL_SRC = REPO.parent / "eval" / "src"
for p in (str(PIPELINE_SRC), str(EVAL_SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

from mitra_eval import methods as ME_METHODS  # noqa: E402
from tibetan_workflow.translate.core import chrfpp  # noqa: E402

import run_arms as T02_ARMS  # noqa: E402

CONFIG_PATH = HERE / "config.json"
RUNS_DIR = HERE / "runs"

POINTWISE_CHOICES = ("strict-bdrc-v2", "atomic-clause-mqm", "evidence-armed-judge", "bdrc")


def _prepare_item_for_eval(item: dict[str, Any], *, include_ref: bool = False) -> dict[str, Any]:
    out = dict(item)
    out["lang"] = item.get("lang") or "bo"
    src = item.get("src")
    out["src"] = "\n".join(str(x) for x in src) if isinstance(src, list) else str(src or "")
    ctx = item.get("ctx_prev_src") or []
    out["ctx_prev_src"] = list(ctx)[-10:] if isinstance(ctx, list) else ([str(ctx)] if ctx else [])
    if include_ref:
        ref = item.get("ref")
        if isinstance(ref, list):
            out["ref"] = "\n".join(str(x) for x in ref)
    elif "ref" in out:
        out.pop("ref", None)
    return out


def run_pointwise_eval(
    split_name: str,
    arms: list[str],
    methods_list: list[str],
    judge_names: list[str],
    items: list[dict[str, Any]],
    *,
    config: dict[str, Any] | None = None,
    runs_dir: Path = RUNS_DIR,
    workers: int = 4,
    complete_fn=None,
) -> dict[str, dict[str, int]]:
    """Run pointwise evaluations (`runs/<split>/eval/pw-<method>-<judge>-<arm>.jsonl`)."""
    cfg = config or T02_ARMS.load_config()
    judges_cfg = cfg["judges"]
    split_dir = runs_dir / split_name
    eval_dir = split_dir / "eval"
    eval_dir.mkdir(parents=True, exist_ok=True)
    lex_dir = (REPO / cfg.get("lexicon_sqlite", "data/processed/lexicon_bo/lexicon.sqlite")).parent
    by_id = {it["id"]: it for it in items}
    summary: dict[str, dict[str, int]] = {}

    for method_name in methods_list:
        m_obj = ME_METHODS.get(method_name)
        m_ver = ME_METHODS.version(method_name)
        for jname in judge_names:
            jspec = judges_cfg[jname]["spec"]
            jfam = judges_cfg[jname]["family"]
            for arm in arms:
                arm_rows = {
                    r["id"]: r
                    for r in T02_ARMS.read_jsonl(split_dir / f"{arm}.jsonl")
                    if r.get("id") and r.get("translation")
                }
                if not arm_rows:
                    continue
                out_path = eval_dir / f"pt-{method_name}-{jname}-{arm}.jsonl"
                done = {
                    r["id"]: r
                    for r in T02_ARMS.read_jsonl(out_path)
                    if r.get("id") and r.get("score") is not None
                }
                pending = [it["id"] for it in items if it["id"] in arm_rows and it["id"] not in done]
                lock = threading.Lock()
                errors: list[dict[str, Any]] = []
                new_n = 0

                def _one(
                    iid: str,
                    _arm_rows: dict[str, Any] = arm_rows,
                    _method_name: str = method_name,
                    _m_obj: Any = m_obj,
                    _m_ver: str = m_ver,
                    _arm: str = arm,
                    _jname: str = jname,
                    _jfam: str = jfam,
                    _jspec: str = jspec,
                ) -> dict[str, Any]:
                    it_eval = _prepare_item_for_eval(by_id[iid], include_ref=False)
                    hyp = _arm_rows[iid]["translation"].strip()
                    kw: dict[str, Any] = {}
                    if complete_fn is not None:
                        kw["complete"] = complete_fn
                    if _method_name == "evidence-armed-judge" and lex_dir.exists():
                        kw["resources_dir"] = lex_dir
                    t0 = time.time()
                    verdict = _m_obj.fn(it_eval, hyp, _jspec, **kw)
                    row = {
                        "id": iid,
                        "work": by_id[iid].get("work") or by_id[iid].get("group") or iid,
                        "stratum": by_id[iid].get("hard_stratum") or by_id[iid].get("stratum") or "unknown",
                        "arm": _arm,
                        "method": _method_name,
                        "method_version": _m_ver,
                        "judge": _jname,
                        "judge_family": _jfam,
                        "judge_spec": _jspec,
                        "seconds": round(time.time() - t0, 3),
                        **verdict,
                    }
                    return row

                if pending:
                    if workers <= 1:
                        for iid in pending:
                            try:
                                row = _one(iid)
                                done[iid] = row
                                new_n += 1
                                ordered = [done[x["id"]] for x in items if x["id"] in done]
                                T02_ARMS.write_jsonl_atomic(out_path, ordered)
                            except Exception as exc:  # noqa: BLE001
                                errors.append({"id": iid, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
                    else:
                        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
                            futs = {ex.submit(_one, iid): iid for iid in pending}
                            for fut in cf.as_completed(futs):
                                iid = futs[fut]
                                try:
                                    row = fut.result()
                                    with lock:
                                        done[iid] = row
                                        new_n += 1
                                        ordered = [done[x["id"]] for x in items if x["id"] in done]
                                        T02_ARMS.write_jsonl_atomic(out_path, ordered)
                                except Exception as exc:  # noqa: BLE001
                                    with lock:
                                        errors.append({"id": iid, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})

                err_path = out_path.with_suffix(".errors.jsonl")
                if errors:
                    T02_ARMS.write_jsonl_atomic(err_path, errors)
                elif err_path.exists():
                    err_path.unlink()

                summary[f"{method_name}:{jname}:{arm}"] = {"new": new_n, "total": len(done), "errors": len(errors)}
                print(
                    f"[T02-pt:{split_name}] {method_name:20s} {jname:6s} {arm:20s}: "
                    f"new={new_n:2d} total={len(done):2d}/{len(arm_rows)} errs={len(errors)}",
                    flush=True,
                )
    return summary


def run_pairwise_arena(
    split_name: str,
    pairs: list[tuple[str, str]],
    judge_names: list[str],
    items: list[dict[str, Any]],
    *,
    pair_method: str = "pair-choice-noref",
    config: dict[str, Any] | None = None,
    runs_dir: Path = RUNS_DIR,
    workers: int = 4,
    complete_fn=None,
) -> dict[str, dict[str, int]]:
    """Run position-balanced (both orders `first='a'` and `first='b'`) pairwise arena for 3-family BT Elo."""
    cfg = config or T02_ARMS.load_config()
    judges_cfg = cfg["judges"]
    m_obj = ME_METHODS.get(pair_method)
    m_ver = ME_METHODS.version(pair_method)
    needs_ref = bool(m_obj.needs_ref)
    split_dir = runs_dir / split_name
    pw_dir = split_dir / "pairwise"
    pw_dir.mkdir(parents=True, exist_ok=True)
    by_id = {it["id"]: it for it in items}
    summary: dict[str, dict[str, int]] = {}

    for jname in judge_names:
        jspec = judges_cfg[jname]["spec"]
        jfam = judges_cfg[jname]["family"]
        for arm_a, arm_b in pairs:
            ha = {r["id"]: r for r in T02_ARMS.read_jsonl(split_dir / f"{arm_a}.jsonl") if r.get("translation")}
            hb = {r["id"]: r for r in T02_ARMS.read_jsonl(split_dir / f"{arm_b}.jsonl") if r.get("translation")}
            shared = [it["id"] for it in items if it["id"] in ha and it["id"] in hb]
            if not shared:
                continue

            out_path = pw_dir / f"{pair_method}-{jname}-{arm_a}__vs__{arm_b}.jsonl"
            existing = T02_ARMS.read_jsonl(out_path)
            done = {(r["item"], r["first"]): r for r in existing if r.get("item") and r.get("first") in ("a", "b")}
            tasks = [(iid, first) for iid in shared for first in ("a", "b") if (iid, first) not in done]
            lock = threading.Lock()
            errors: list[dict[str, Any]] = []
            new_n = 0

            def _one(
                task: tuple[str, str],
                _ha: dict[str, Any] = ha,
                _hb: dict[str, Any] = hb,
                _arm_a: str = arm_a,
                _arm_b: str = arm_b,
                _jname: str = jname,
                _jfam: str = jfam,
                _jspec: str = jspec,
            ) -> dict[str, Any]:
                iid, first = task
                ta = _ha[iid]["translation"].strip()
                tb = _hb[iid]["translation"].strip()
                len_a = len(ta.split())
                len_b = len(tb.split())
                if ta.split() == tb.split():
                    return {
                        "item": iid,
                        "work": by_id[iid].get("work") or by_id[iid].get("group") or iid,
                        "stratum": by_id[iid].get("hard_stratum") or by_id[iid].get("stratum") or "unknown",
                        "sys_a": _arm_a,
                        "sys_b": _arm_b,
                        "first": first,
                        "score_a": 50.0,
                        "score_b": 50.0,
                        "better": "tie",
                        "margin": "none",
                        "identical": True,
                        "len_a": len_a,
                        "len_b": len_b,
                        "method": pair_method,
                        "method_version": m_ver,
                        "judge": _jname,
                        "judge_family": _jfam,
                        "judge_spec": _jspec,
                    }
                it_eval = _prepare_item_for_eval(by_id[iid], include_ref=needs_ref)
                hyp1, hyp2 = (ta, tb) if first == "a" else (tb, ta)
                kw: dict[str, Any] = {}
                if complete_fn is not None:
                    kw["complete"] = complete_fn
                verdict = m_obj.fn(it_eval, hyp1, hyp2, _jspec, **kw)
                s1, s2 = float(verdict["score_1"]), float(verdict["score_2"])
                score_a, score_b = (s1, s2) if first == "a" else (s2, s1)
                return {
                    "item": iid,
                    "work": by_id[iid].get("work") or by_id[iid].get("group") or iid,
                    "stratum": by_id[iid].get("hard_stratum") or by_id[iid].get("stratum") or "unknown",
                    "sys_a": _arm_a,
                    "sys_b": _arm_b,
                    "first": first,
                    "score_a": score_a,
                    "score_b": score_b,
                    "better": verdict.get("better"),
                    "margin": verdict.get("margin"),
                    "why": verdict.get("why"),
                    "identical": False,
                    "len_a": len_a,
                    "len_b": len_b,
                    "method": pair_method,
                    "method_version": m_ver,
                    "judge": _jname,
                    "judge_family": _jfam,
                    "judge_spec": _jspec,
                }

            def _ordered_rows(
                _shared: list[str] = shared,
                _done: dict[tuple[str, str], dict[str, Any]] = done,
            ) -> list[dict[str, Any]]:
                out: list[dict[str, Any]] = []
                for iid in _shared:
                    for first in ("a", "b"):
                        if (iid, first) in _done:
                            out.append(_done[(iid, first)])
                return out

            if tasks:
                if workers <= 1:
                    for t in tasks:
                        try:
                            row = _one(t)
                            done[t] = row
                            new_n += 1
                            T02_ARMS.write_jsonl_atomic(out_path, _ordered_rows())
                        except Exception as exc:  # noqa: BLE001
                            errors.append({"item": t[0], "first": t[1], "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
                else:
                    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
                        futs = {ex.submit(_one, t): t for t in tasks}
                        for fut in cf.as_completed(futs):
                            t = futs[fut]
                            try:
                                row = fut.result()
                                with lock:
                                    done[t] = row
                                    new_n += 1
                                    T02_ARMS.write_jsonl_atomic(out_path, _ordered_rows())
                            except Exception as exc:  # noqa: BLE001
                                with lock:
                                    errors.append({"item": t[0], "first": t[1], "error": f"{type(exc).__name__}: {str(exc)[:300]}"})

            err_path = out_path.with_suffix(".errors.jsonl")
            if errors:
                T02_ARMS.write_jsonl_atomic(err_path, errors)
            elif err_path.exists():
                err_path.unlink()

            summary[f"{pair_method}:{jname}:{arm_a}:{arm_b}"] = {
                "new": new_n,
                "total": len(done),
                "target": 2 * len(shared),
                "errors": len(errors),
            }
            print(
                f"[T02-pw:{split_name}] {jname:6s} {arm_a} vs {arm_b}: "
                f"new={new_n:2d} total={len(done):3d}/{2 * len(shared)} errs={len(errors)}",
                flush=True,
            )
    return summary


def compute_ref_chrf(
    split_name: str,
    arms: list[str],
    items: list[dict[str, Any]],
    *,
    runs_dir: Path = RUNS_DIR,
) -> dict[str, dict[str, float]]:
    """Compute reference `chrF++` on reference-backed splits (e.g., `mitra-bo-wd`)."""
    split_dir = runs_dir / split_name
    refs = {}
    for it in items:
        r = it.get("ref")
        if r:
            refs[it["id"]] = "\n".join(str(x) for x in r) if isinstance(r, list) else str(r)
    if not refs:
        return {}

    out: dict[str, dict[str, float]] = {}
    for arm in arms:
        rows = T02_ARMS.read_jsonl(split_dir / f"{arm}.jsonl")
        scores = [
            chrfpp(r["translation"], refs[r["id"]])
            for r in rows
            if r.get("id") in refs and r.get("translation")
        ]
        if scores:
            out[arm] = {"n": len(scores), "chrfpp_mean": round(sum(scores) / len(scores), 2)}
    (split_dir / "ref_metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def _resolve_judge_names(raw: list[str] | None, cfg: dict[str, Any], default_key: str) -> list[str]:
    """Resolve judge names or model specs into keys of `cfg['judges']`."""
    judges_cfg = cfg.get("judges", {})
    if not raw:
        return list(cfg.get(default_key) or list(judges_cfg.keys()))
    spec_to_name = {v["spec"]: k for k, v in judges_cfg.items() if isinstance(v, dict) and v.get("spec")}
    out: list[str] = []
    for tok in raw:
        if tok in judges_cfg:
            out.append(tok)
        elif tok in spec_to_name:
            out.append(spec_to_name[tok])
        else:
            # Allow ad-hoc model spec by registering it into cfg["judges"]
            fam = "claude" if "claude" in tok else ("gemini" if "gemini" in tok else ("openai" if "openai" in tok or "gpt" in tok else "other"))
            key = tok.replace(":", "_").replace("@", "_").replace("/", "_")
            judges_cfg[key] = {"spec": tok, "family": fam}
            out.append(key)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="T02 multi-family evaluation runner")
    ap.add_argument("--split", required=True)
    ap.add_argument("--arms", nargs="*", default=None)
    ap.add_argument("--pointwise", nargs="*", default=[], choices=POINTWISE_CHOICES)
    ap.add_argument("--judges", nargs="*", default=None, help="Override judges for both pointwise and pairwise")
    ap.add_argument("--pt-judges", nargs="*", default=None, help="Override judges for pointwise evaluation")
    ap.add_argument("--pw-judges", nargs="*", default=None, help="Override judges for pairwise evaluation")
    ap.add_argument("--pairwise", nargs="*", default=[], help="Explicit A:B pairs")
    ap.add_argument("--pairwise-preset", choices=("none", "primary"), default="none")
    ap.add_argument("--pair-method", default="pair-choice-noref", choices=("pair-choice-noref", "pair"))
    ap.add_argument("--ref-chrf", action="store_true")
    ap.add_argument("--max-items", type=int, default=None)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = ap.parse_args(argv)

    os.environ.setdefault("MEVAL_BO_GLOSSARY_DIR", str(REPO / "data" / "processed" / "lexicon_bo"))
    cfg = T02_ARMS.load_config()
    items = T02_ARMS.load_split_items(args.split, config=cfg, max_items=args.max_items)
    arms = args.arms or (cfg.get("splits", {}).get(args.split, {}).get("default_arms") or [])
    pt_judges = _resolve_judge_names(args.pt_judges if args.pt_judges is not None else args.judges, cfg, "pointwise_judges")
    pw_judges = _resolve_judge_names(args.pw_judges if args.pw_judges is not None else args.judges, cfg, "pairwise_judges")

    if args.pointwise:
        run_pointwise_eval(
            args.split, arms, args.pointwise, pt_judges, items, config=cfg, runs_dir=args.runs_dir, workers=args.workers
        )

    pairs: list[tuple[str, str]] = []
    if args.pairwise_preset == "primary":
        pairs.extend((a, b) for a, b in cfg.get("primary_pairs", []))
    for p in args.pairwise:
        a, sep, b = p.partition(":")
        if not sep:
            raise SystemExit(f"Invalid pair {p!r}; expected A:B")
        pairs.append((a, b))
    if pairs:
        run_pairwise_arena(
            args.split,
            pairs,
            pw_judges,
            items,
            pair_method=args.pair_method,
            config=cfg,
            runs_dir=args.runs_dir,
            workers=args.workers,
        )

    if args.ref_chrf or cfg.get("splits", {}).get(args.split, {}).get("has_ref"):
        compute_ref_chrf(args.split, arms, items, runs_dir=args.runs_dir)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
