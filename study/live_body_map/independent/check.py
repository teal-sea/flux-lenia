"""Check and re-score one long body-map run from its files. NumPy only, no engine.

    python -B study/live_body_map/independent/check.py --repo . --runs DIR --out NEW.json
        [--score score.json] [--seeds 51,52 | 51-57] [--outside DIR]
    python -B study/live_body_map/independent/check.py --merge A.json B.json --out NEW.json
        [--score score.json]

Exit 0: every validity check passed. Exit 1: at least one failed (or the score file disagrees).
Whether the primary question passes or misses does not change the exit code.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
import time
import zipfile
from pathlib import Path

import numpy as np

import replay as R
import rules

FIELD_TOL = 1e-9        # replay, absolute on fields
TOTAL_TOL = 1e-9        # replay, relative on totals
BOOK_TOL = 1e-9         # 100-step books, relative
CONSERVE_TOL = 1e-10    # body + food over the run, relative
DECAY_TOL = 1e-12       # decay at logged single steps, relative
BODY_FLOOR = 1e-6       # G_end is judged where the replayed body (all channels) is above this density
LATE_JUDGED = ("A_end", "G_end_where_body", "F_end")
PRACTICE_NA_GATES = ("first_meal", "step0_map", "sources_equal_manifest")
LATE_SEEDS = (51, 56, 61)
TEST_STEPS = 50000
F64 = np.float64
FIRST = ("first_eaten", "first_decayed", "first_food")
SERIES = ("t", "body", "food", "eaten", "decayed", "held")
LATE = ("A_late", "G_late", "F_late")
END = ("A_end", "G_end", "F_end")
META_KEYS = ("seed", "group", "steps", "copies", "start_state_sha256", "start_sha256",
             "source_sha256", "gates", "complete")


def frame_steps(T):
    return [s for s in sorted({0, 100, 300, 1000, 3000, 5000, *range(5000, T + 1, 5000)}) if s <= T]


def ranks(x):
    """Ranks with ties given their average rank."""
    _, inverse, counts = np.unique(np.ravel(x), return_inverse=True, return_counts=True)
    return (np.cumsum(counts) - (counts - 1) / 2.0)[inverse]


def rank_correlation(x, y) -> float:
    a, b = ranks(x), ranks(y)
    a, b = a - a.mean(), b - b.mean()
    den = math.sqrt(float(a @ a) * float(b @ b))
    return float(a @ b) / den if den > 0 else float("nan")


def rel(a, b) -> float:
    a, b = np.asarray(a, F64), np.asarray(b, F64)
    den = np.maximum(np.abs(b), 1e-300)
    return float(np.max(np.where(a == b, 0.0, np.abs(a - b) / den))) if a.size else 0.0


def gap(a, b) -> float:
    return float(np.max(np.abs(a - b)))


class Faults(list):
    def need(self, ok, text):
        if not bool(ok):
            self.append(text)


# ------------------------------- one file -------------------------------
def expected_fields(T, late):
    n = T // 100 + 1
    out = {k: (F64, (100,)) for k in FIRST}
    out.update(a20=(F64, (128, 128)), F20=(F64, (128, 128)))
    out.update({k: (F64, (n,)) for k in SERIES})
    out["t"] = (np.int64, (n,))
    out["frame_t"] = (np.int64, (len(frame_steps(T)),))
    out["frames"] = (np.float32, (len(frame_steps(T)), 128, 128))
    out.update(A_end=(F64, (3, 128, 128)), G_end=(F64, (9, 128, 128)), F_end=(F64, (128, 128)))
    if late:
        out.update(A_late=(F64, (3, 128, 128)), G_late=(F64, (9, 128, 128)), F_late=(F64, (128, 128)))
    return out


def load_copy(path, T, late, faults, notes, tag):
    """The arrays of one copy, or None if the file cannot be trusted for further checks."""
    if not path.is_file():
        faults.append(f"{tag}: file is missing")
        return None
    try:
        raw = path.read_bytes()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if any(i.compress_type != zipfile.ZIP_STORED for i in z.infolist()):
                faults.append(f"{tag}: the file is compressed")
        with np.load(io.BytesIO(raw), allow_pickle=False) as z:
            data = {k: np.array(z[k]) for k in z.files}
    except Exception as e:  # truncated, not a zip, pickled
        faults.append(f"{tag}: unreadable ({type(e).__name__})")
        return None
    want = expected_fields(T, late)
    if not late and all(k in data for k in LATE):
        notes.append(f"{tag}: carries late states although the format does not ask for them")
        want = expected_fields(T, True)
    usable = True
    for k in sorted(set(data) - set(want)):
        faults.append(f"{tag}: unexpected field {k}")
    for k, (dtype, shape) in want.items():
        if k not in data:
            faults.append(f"{tag}: field {k} is missing")
            usable = False
        elif data[k].dtype != np.dtype(dtype) or data[k].shape != shape:
            faults.append(f"{tag}: {k} is {data[k].dtype}{data[k].shape}, expected "
                          f"{np.dtype(dtype)}{shape}")
            usable = False
        elif not np.isfinite(data[k]).all():
            faults.append(f"{tag}: {k} is not finite")
            usable = False
    return data if usable else None


def check_books(d, start, start0, copy, T, faults, tag) -> dict:
    """Grid, bookkeeping, conservation, signs and the recorded summaries of one copy."""
    n = T // 100 + 1
    A0, _, F0 = start
    body0, food0 = float(A0.sum()), float(F0.sum())
    total = body0 + food0
    faults.need(np.array_equal(d["t"], np.arange(n) * 100), f"{tag}: t is not 0, 100, ..., T")
    faults.need(np.array_equal(d["frame_t"], frame_steps(T)), f"{tag}: frame_t is not the step grid")
    for k in ("a20", "F20", "frames", "A_end", "F_end", "A_late", "F_late"):
        if k in d:
            faults.need(d[k].min() >= 0, f"{tag}: negative density in {k}")
    b, f, e, x = d["body"], d["food"], d["eaten"], d["decayed"]
    faults.need(min(b.min(), f.min(), e.min(), x.min(), d["first_food"].min(),
                    d["first_eaten"].min(), d["first_decayed"].min()) >= 0, f"{tag}: negative total")
    faults.need(rel(b[0], body0) <= 1e-12 and rel(f[0], food0) <= 1e-12,
                f"{tag}: totals at step 0 are not the start totals")
    faults.need(e[0] == 0 and x[0] == 0, f"{tag}: eaten or decayed at step 0 is not zero")
    books = {}
    books["body_book"] = rel(b[:-1] + e[1:] - x[1:], b[1:])
    books["food_book"] = rel(f[:-1] + x[1:] - e[1:], f[1:])
    ff, fe, fx = d["first_food"], d["first_eaten"], d["first_decayed"]
    books["first_food_book"] = max(rel(ff[:-1] + fx[:-1] - fe[:-1], ff[1:]),
                                   rel(ff[-1] + fx[-1] - fe[-1], f[1]), rel(ff[0], food0))
    books["first_sums"] = max(rel(math.fsum(fe), e[1]), rel(math.fsum(fx), x[1]))
    for k, v in books.items():
        faults.need(v <= BOOK_TOL, f"{tag}: {k} off by {v:.3e} relative")
    drift = float(np.max(np.abs(b + f - total))) / total
    drift = max(drift, abs(float(d["A_end"].sum() + d["F_end"].sum()) - total) / total)
    if "A_late" in d:
        drift = max(drift, abs(float(d["A_late"].sum() + d["F_late"].sum()) - total) / total)
    drift = max(drift, abs(float(d["a20"].sum() + d["F20"].sum()) - total) / total)
    faults.need(drift <= CONSERVE_TOL, f"{tag}: body plus food not conserved, {drift:.3e}")
    books["conservation"] = drift
    books["decay_law"] = rel(fx, R.FOOD["decay"] * (total - ff))
    faults.need(books["decay_law"] <= DECAY_TOL,
                f"{tag}: first_decayed is not 5e-4 of the arrived body, {books['decay_law']:.3e}")
    faults.need(rel(d["A_end"].sum(), b[-1]) <= BOOK_TOL and rel(d["F_end"].sum(), f[-1]) <= BOOK_TOL,
                f"{tag}: end state does not match the last recorded totals")
    ref = start0[0].sum(axis=0)
    held0 = rank_correlation(start[0].sum(axis=0), ref)
    held_end = rank_correlation(d["A_end"].sum(axis=0), ref)
    faults.need(abs(d["held"][0] - held0) <= 1e-9, f"{tag}: held at step 0 is wrong")
    faults.need(abs(d["held"][-1] - held_end) <= 1e-9,
                f"{tag}: recorded held at T differs from the one computed from A_end")
    faults.need(np.abs(d["held"]).max() <= 1 + 1e-9, f"{tag}: held outside [-1, 1]")
    times = list(range(0, n * 100, 100))
    for i, s in enumerate(frame_steps(T)):
        frame = d["frames"][i]
        faults.need(rel(float(frame.sum(dtype=F64)), b[times.index(s)]) <= 1e-5,
                    f"{tag}: frame at {s} does not carry the recorded body")
    faults.need(np.allclose(d["frames"][0], start[0].sum(axis=0), rtol=1e-6, atol=1e-30),
                f"{tag}: first frame is not the start body")
    if T in frame_steps(T):
        faults.need(np.allclose(d["frames"][-1], d["A_end"].sum(axis=0), rtol=1e-6, atol=1e-30),
                    f"{tag}: last frame is not the end body")
    return books


def replay_first(d, start, copy, frozen, faults, tag) -> dict:
    A, G, F, eaten, decayed, food = R.run(*start, copy, 20, frozen)
    out = {"a20": gap(d["a20"], A.sum(axis=0)), "F20": gap(d["F20"], F),
           "first_eaten": rel(d["first_eaten"][:20], eaten),
           "first_decayed": rel(d["first_decayed"][:20], decayed),
           "first_food": rel(d["first_food"][:20], food)}
    for k, v in out.items():
        tol = FIELD_TOL if k in ("a20", "F20") else TOTAL_TOL
        faults.need(v <= tol, f"{tag}: replay of steps 1..20 differs in {k} by {v:.3e}")
    return out


def end_gaps(d, state, held) -> dict:
    """End-state differences. G_end covers every cell, G_end_where_body only the cells in `held`."""
    out = {k: gap(d[k], a) for k, a in zip(END, state)}
    out["G_end_where_body"] = float(np.max(np.abs(d["G_end"] - state[1])[:, held])) if held.any() else 0.0
    return out


def replay_late(d, copy, frozen, faults, tag, notes) -> dict:
    late = tuple(d[k] for k in LATE)
    state = R.run(*late, copy, 20, frozen)[:3]
    held = state[0].sum(axis=0) > BODY_FLOOR
    out = end_gaps(d, state, held)
    if out["G_end"] > FIELD_TOL:
        notes.append(f"{tag}: G_end differs by {out['G_end']:.3e} over all cells, "
                     f"{out['G_end_where_body']:.3e} where there is body (only the latter is judged)")
    for k in LATE_JUDGED:
        faults.need(out[k] <= FIELD_TOL, f"{tag}: replay of the last 20 steps differs in {k} by {out[k]:.3e}")
    other = {"live": "frozen", "frozen": "live"}.get(copy)
    if other:
        wrong = end_gaps(d, R.run(*late, other, 20, frozen)[:3], held)
        own, bad = max(out[k] for k in LATE_JUDGED), max(wrong[k] for k in LATE_JUDGED)
        out["wrong_rule"] = {"rule": other, **wrong, "largest": bad, "own_largest": own,
                             "times_larger": bad / own if own > 0 else None,
                             "test_can_tell": bad > FIELD_TOL >= own}
    return out


def measures(d, start0, T) -> dict:
    times = [int(s) for s in d["t"]]
    return {"left": rules.left(times, d["food"], T),
            "held_end": rank_correlation(d["A_end"].sum(axis=0), start0[0].sum(axis=0)),
            "s20": rules.meal20(d["first_eaten"], d["first_food"]),
            "course": {str(s): {"held": float(d["held"][times.index(s)]),
                                "food": float(d["food"][times.index(s)])}
                       for s in rules.COURSE if s <= T}}


# ------------------------------- one world -------------------------------
def group_of(seed, outside) -> str:
    return "outside" if outside else next(g for g, seeds in rules.GROUPS.items() if seed in seeds)

def check_meta(meta, seed, group, T, digests, repo, faults, notes):
    for k in META_KEYS:
        faults.need(k in meta, f"meta: {k} is missing")
    faults.need(meta.get("seed") == seed, "meta: wrong seed")
    if group != "outside":
        faults.need(meta.get("group") == group, "meta: wrong group")
        faults.need(meta.get("steps") == TEST_STEPS, f"meta: a test world must run {TEST_STEPS} steps")
    faults.need(list(meta.get("copies", [])) == list(R.COPIES), "meta: copies are not the six in order")
    faults.need(meta.get("start_state_sha256") == digests["food"], "meta: wrong start state digest")
    got = meta.get("start_sha256")
    if isinstance(got, list) and len(got) == len(R.COPIES):
        got = dict(zip(R.COPIES, got))
    for c in R.COPIES:
        faults.need(isinstance(got, dict) and got.get(c) == digests[c], f"meta: wrong start digest for {c}")
    gates = meta.get("gates")
    practice_run = group == "outside" and seed not in R.TEST_SEEDS and meta.get("practice") is True
    faults.need(isinstance(gates, dict) and gates and all(
        v is True or (practice_run and k in PRACTICE_NA_GATES and v == "not applicable")
        for k, v in gates.items()), "meta: not every gate is true")
    faults.need(meta.get("complete") is True, "meta: run not marked complete")
    sources = meta.get("source_sha256")
    faults.need(isinstance(sources, dict) and bool(sources), "meta: no source hashes")
    matched, absent = 0, []
    for name, want in (sources if isinstance(sources, dict) else {}).items():
        path = Path(repo) / name
        if not Path(name).is_absolute() and path.is_file():
            faults.need(hashlib.sha256(path.read_bytes()).hexdigest() == want,
                        f"meta: source hash of {name} differs from the file in the repository")
            matched += 1
        else:
            absent.append(name)
    if absent:
        notes.append(f"meta: {len(absent)} listed source files are not in this checkout, not compared")
    return matched


def check_world(repo, runs, seed, outside=None) -> dict:
    t0 = time.time()
    faults, notes = Faults(), []
    world = {"seed": seed, "group": group_of(seed, outside), "valid": False, "faults": faults, "notes": notes, "copies": None}
    try:
        start, group, digest = (R.load_outside(outside, seed) if outside else
                                R.load_published(repo, seed))
    except Exception as e:
        faults.append(f"start state: {type(e).__name__}: {e}")
        return world
    world.update(group=group, start_state_sha256=digest)
    frozen = R.frozen_input(start[0])
    if not outside:
        world["published_meal"], bad = R.published_calibration(repo, seed, start)
        faults.extend(bad)
    folder = Path(runs) / str(seed)
    digests = {c: R.state_digest(*R.copy_start(start, c)) for c in R.COPIES}
    try:
        meta = json.loads((folder / "meta.json").read_text())
        T = meta["steps"]
        if not (isinstance(T, int) and T >= 100 and T % 100 == 0):
            raise ValueError("steps must be a positive multiple of 100")
    except Exception as e:
        faults.append(f"meta: unreadable ({type(e).__name__}: {e})")
        return world
    world["steps"] = T
    world["source_files_matched"] = check_meta(meta, seed, group, T, digests, repo, faults, notes)
    late = bool(outside) or seed in LATE_SEEDS
    copies, books, first, last = {}, {}, {}, {}
    for c in R.COPIES:
        tag = f"{c}"
        d = load_copy(folder / f"{c}.npz", T, late, faults, notes, tag)
        if d is None:
            continue
        begin = R.copy_start(start, c)
        books[c] = check_books(d, begin, start, c, T, faults, tag)
        first[c] = replay_first(d, begin, c, frozen, faults, tag)
        if "A_late" in d:
            last[c] = replay_late(d, c, frozen, faults, tag, notes)
        copies[c] = measures(d, start, T)
    if folder.is_dir():
        known = {f"{c}.npz" for c in R.COPIES} | {"meta.json"}
        notes += [f"unexpected file {p.name}" for p in sorted(folder.iterdir()) if p.name not in known]
    world.update(books=books, replay_first20=first, replay_last20=last,
                 copies=copies if len(copies) == len(R.COPIES) else None, seconds=time.time() - t0)
    world["valid"] = not faults and world["copies"] is not None
    return world


def guarded(repo, runs, seed, outside=None) -> dict:
    """A crash while checking a world is a failed check of that world, not of the whole report."""
    try:
        return check_world(repo, runs, seed, outside)
    except Exception as e:
        return {"seed": seed, "group": group_of(seed, outside), "valid": False, "notes": [], "copies": None,
                "faults": [f"check failed: {type(e).__name__}: {e}"]}


# ------------------------------- whole run -------------------------------
def parse_seeds(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    if len(set(out)) != len(out):
        raise ValueError("a seed is listed twice")
    return sorted(out)


def selection(runs, seeds, outside):
    """Seeds to check and the directories in the run that should not be there."""
    found = [p.name for p in sorted(Path(runs).iterdir()) if p.is_dir()]
    if outside:
        allowed = {p.name for p in Path(outside).iterdir() if (p / "spatial.npz").is_file()}
        chosen = seeds or sorted(int(n) for n in found if n in allowed)
    else:
        allowed = {str(s) for s in R.TEST_SEEDS}
        chosen = seeds or list(R.TEST_SEEDS)
    return chosen, [n for n in found if n not in allowed]


def derived(worlds) -> dict:
    """Per-world numbers in the layout used for comparison with score.json."""
    out = {}
    for w in worlds:
        if not w.get("copies"):
            continue
        flags, judged = rules.world_flags(w), rules.judge(w)
        entry = {"group": w["group"], "first20": rules.first20(w), "copies": {}}
        for c, m in w["copies"].items():
            entry["copies"][c] = {"left": m["left"], "held_end": m["held_end"], "s": m["s20"],
                                  "course": m["course"], **judged.get(c, {})}
        entry["flags"] = flags
        out[str(w["seed"])] = entry
    return out


def assemble(worlds, run_faults, expected) -> dict:
    listed = [w["seed"] for w in worlds]
    missing = sorted(set(expected) - set(listed))
    faults = list(run_faults) + [f"seed {s}: not checked" for s in missing]
    faults += [f"seed {w['seed']}: {f}" for w in worlds for f in w["faults"]]
    return {"valid": not faults, "faults": faults, "expected_seeds": sorted(expected),
            "invalid_worlds": [w["seed"] for w in worlds if not w["valid"]],
            "summary": rules.summarize(worlds) if worlds else None,
            "per_world": derived(worlds),
            "largest_differences": largest(worlds), "worlds": worlds}


def largest(worlds) -> dict:
    out = {}
    for part in ("books", "replay_first20", "replay_last20"):
        for w in worlds:
            for rec in w.get(part, {}).values():
                for k, v in rec.items():
                    if isinstance(v, float):
                        key = f"{part}.{k}"
                        out[key] = max(out.get(key, 0.0), v)
    ratios = [r["wrong_rule"] for w in worlds for r in w.get("replay_last20", {}).values()
              if "wrong_rule" in r]
    if ratios:
        out["wrong_rule.smallest_error"] = min(r["largest"] for r in ratios)
        out["wrong_rule.cases_told_apart"] = sum(r["test_can_tell"] for r in ratios)
        out["wrong_rule.cases"] = len(ratios)
    return out


# ------------------------------- score comparison -------------------------------
_FILLER = {"world", "worlds", "per_world", "perworld", "seed", "seeds", "per_seed", "copy", "copies",
           "summary", "rows", "records"}


def leaves(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from leaves(v, path + (str(k),))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            key = (str(i),)
            if isinstance(v, dict) and "seed" in v:          # a list of records: name by seed and copy
                key = (str(v["seed"]),) + ((str(v["copy"]),) if "copy" in v else ())
            yield from leaves(v, path + key)
    else:
        yield path, obj


def key_of(path):
    """Names without filler words, in any order."""
    return tuple(sorted(p.lower() for p in path if p.lower() not in _FILLER))


def compare_score(score, mine) -> dict:
    """Match every field of score.json to a recomputed value by name and compare values."""
    table = {}
    for tree in (mine["per_world"], mine["summary"] or {}):
        for path, v in leaves(tree):
            table.setdefault(key_of(path), []).append(v)
    matched, wrong, unmatched, text, used = 0, [], [], [], set()
    for path, v in leaves(score):
        name, k = ".".join(path), key_of(path)
        got = table.get(k)
        if not got or len(got) != 1:
            unmatched.append(name)
            continue
        g = got[0]
        if isinstance(v, bool) or isinstance(g, bool):
            if not (isinstance(v, bool) and isinstance(g, bool)):
                unmatched.append(name)
                continue
            ok = v is g
        elif isinstance(v, (int, float)) and isinstance(g, (int, float)):
            ok = math.isclose(v, g, rel_tol=1e-9, abs_tol=1e-12)
        elif isinstance(v, str) and isinstance(g, str):
            if v != g:
                text.append({"field": name, "score": v, "checker": g})
                continue
            ok = True
        elif v is None and g is None:
            ok = True
        else:
            unmatched.append(name)
            continue
        matched += 1
        used.add(k)
        if not ok:
            wrong.append({"field": name, "score": v, "checker": g})
    core = [k for k in table if k not in used and set(k) & {"left", "held_end", "stands_in", "fed", "stays"}]
    return {"matched": matched, "wrong": wrong, "score_fields_not_matched_by_name": unmatched,
            "text_that_differs": text,
            "checker_core_fields_not_found_in_score": sorted(".".join(k) for k in core)}


def clean(x):
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.floating, np.integer, np.bool_)):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo")
    ap.add_argument("--runs")
    ap.add_argument("--out", required=True)
    ap.add_argument("--score")
    ap.add_argument("--seeds")
    ap.add_argument("--outside")
    ap.add_argument("--merge", nargs="+")
    a = ap.parse_args(argv)
    if Path(a.out).exists():
        ap.error("--out exists; give a new file")
    if not a.merge and not (a.repo and a.runs):
        ap.error("--repo and --runs are required")
    t0 = time.time()
    if a.merge:
        parts = [json.loads(Path(p).read_text()) for p in a.merge]
        worlds = [w for p in parts for w in p["worlds"]]
        if len({w["seed"] for w in worlds}) != len(worlds):
            ap.error("a seed appears in more than one part")
        expected = set()
        for p in parts:
            expected |= set(p["expected_seeds"])
        if expected <= set(R.TEST_SEEDS):
            expected = set(R.TEST_SEEDS)
        run_faults = sorted({f for p in parts for f in p["run_faults"]})
    else:
        seeds, extra = selection(a.runs, parse_seeds(a.seeds) if a.seeds else None, a.outside)
        run_faults = [f"unexpected seed directory {n}" for n in extra]
        if not a.outside and not set(seeds) <= set(R.TEST_SEEDS):
            ap.error("without --outside only seeds 51..65 exist")
        if not seeds:
            run_faults.append("no worlds found")
        worlds = [guarded(a.repo, a.runs, s, a.outside) for s in seeds]
        expected = seeds
    out = assemble(worlds, run_faults, expected)
    out["run_faults"] = run_faults
    if a.score:
        try:
            out["score_comparison"] = compare_score(json.loads(Path(a.score).read_text()), out)
            bad = [f"score: {w['field']} is {w['score']!r}, recomputed {w['checker']!r}"
                   for w in out["score_comparison"]["wrong"]]
        except Exception as e:
            bad = [f"score: unreadable ({type(e).__name__}: {e})"]
        out["faults"] += bad
        out["valid"] = not out["faults"]
    out["seconds"] = time.time() - t0
    with open(a.out, "x") as f:
        json.dump(clean(out), f, indent=1, allow_nan=False)
    report(out)
    return 0 if out["valid"] else 1


def report(out):
    s = out["summary"] or {}
    print("VALID" if out["valid"] else "INVALID", "| worlds", len(out["worlds"]),
          "| invalid", out["invalid_worlds"], "| seconds", round(out["seconds"], 1))
    for f in out["faults"][:40]:
        print("  fault:", f)
    print("controls", s.get("controls"), "| primary", s.get("primary"), "| verdicts", s.get("verdicts"))
    for k, c in s.get("counts", {}).items():
        print(f"  {k}: {c['count']}/{c['of']}", {g: v["count"] for g, v in c["groups"].items()},
              "meets", c["meets"])
    print("largest differences", json.dumps(clean(out["largest_differences"])))
    if "score_comparison" in out:
        c = out["score_comparison"]
        print("score: matched", c["matched"], "wrong", len(c["wrong"]),
              "not matched by name", len(c["score_fields_not_matched_by_name"]),
              c["score_fields_not_matched_by_name"][:20])
        if not c["matched"]:
            print("  WARNING: no field of score.json could be matched; its values were not checked")


if __name__ == "__main__":
    sys.exit(main())
