"""Check and re-score a moved-map run from its files. NumPy and the standard library only.

    python -B study/moved_body_map/independent/check.py --repo . --runs DIR --out NEW.json
        [--score SCORE.json] [--seeds 56-60] [--outside RECORDS_DIR]
    python -B study/moved_body_map/independent/check.py --merge A.json B.json --out NEW.json
        [--score SCORE.json]

Exit 0: every check passed and the score (if given) agrees leaf for leaf. Exit 1: otherwise.
Whether the study question passes or misses does not change the exit code.
"""
from __future__ import annotations

import argparse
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

FIELD_TOL = 1e-9        # replay, max absolute difference
BOOK_TOL = 1e-9         # 100-step books, relative to the pool at the block start
CONSERVE_TOL = 1e-10    # body + food against step 0, relative
DECAY_TOL = 1e-12       # decay of single steps, relative
MEAL_TOL = 1e-12
BODY_FLOOR = 1e-6       # G_end is judged where A_end summed over channels is above this
SENSITIVE = 1e-4        # a wrong map must change A_end by more than this
TEST_STEPS = 50000
F64 = np.float64
FIRST = ("first_eaten", "first_decayed", "first_food")
SERIES = ("body", "food", "eaten", "decayed", "held_home", "held_target")
LATE = ("A_late", "G_late", "F_late")
END = ("A_end", "G_end", "F_end")
SWAPS = {"north": "south", "east": "west"}
MANIFEST_REL = "study/moved_body_map/frozen/manifest.json"
REQUIRED_SOURCES = ("study/moved_body_map/PROTOCOL.md", "study/moved_body_map/run_moved.py",
                    "study/moved_body_map/score.py")
GATES = ("archive_and_settings", "manifest", "step0_map", "first_meal", "same_machine", "finite",
         "no_negative_density", "mass_conserved", "decayed_equals_rate_times_arrived",
         "books_balanced")
PRACTICE_NA_GATES = ("manifest", "step0_map", "first_meal")
MACHINE_KEYS = {"cpu", "python", "numpy", "jax", "jaxlib"}


class Faults(list):
    def need(self, ok, text):
        if not bool(ok):
            self.append(text)


def rel(a, b) -> float:
    a, b = np.asarray(a, F64), np.asarray(b, F64)
    if not a.size:
        return 0.0
    den = np.maximum(np.abs(b), 1e-300)
    return float(np.max(np.where(a == b, 0.0, np.abs(a - b) / den)))


def gap(a, b) -> float:
    return float(np.max(np.abs(np.asarray(a) - np.asarray(b))))


def number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


# ------------------------------- one file -------------------------------
def expected_fields(T, late) -> dict:
    n, m, frames = T // 100 + 1, min(100, T), len(R.frame_steps(T))
    out = {k: (F64, (m,)) for k in FIRST}
    out.update(a20=(F64, (128, 128)), F20=(F64, (128, 128)), t=(np.int64, (n,)))
    out.update({k: (F64, (n,)) for k in SERIES})
    out.update(frame_t=(np.int64, (frames,)), frames=(np.float32, (frames, 128, 128)))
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
    except Exception as e:  # truncated, damaged, not a zip, pickled
        faults.append(f"{tag}: unreadable ({type(e).__name__})")
        return None
    if not late and all(k in data for k in LATE):
        notes.append(f"{tag}: carries late states although the format does not ask for them")
        late = True
    want = expected_fields(T, late)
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


def check_books(d, begin, start, copy, T, faults, notes, tag) -> dict:
    """Step grid, signs, bookkeeping, conservation and recorded summaries of one copy."""
    n = T // 100 + 1
    food0 = float(start[2].sum())
    total = float(begin[0].sum()) + food0        # step 0 of this copy (the twin's start is perturbed)
    faults.need(np.array_equal(d["t"], np.arange(n) * 100), f"{tag}: t is not 0, 100, ..., T")
    faults.need(np.array_equal(d["frame_t"], R.frame_steps(T)), f"{tag}: frame_t is not the step grid")
    for k in ("a20", "F20", "frames", "A_end", "F_end", "A_late", "F_late", "body", "food",
              "eaten", "decayed", *FIRST):
        if k in d:
            faults.need(d[k].min() >= 0, f"{tag}: negative value in {k}")
    b, f, e, x = d["body"], d["food"], d["eaten"], d["decayed"]
    fe, fx, ff = d["first_eaten"], d["first_decayed"], d["first_food"]
    faults.need(rel(b[0], float(begin[0].sum())) <= 1e-12 and rel(f[0], food0) <= 1e-12,
                f"{tag}: totals at step 0 are not the start totals")
    faults.need(e[0] == 0 and x[0] == 0, f"{tag}: eaten or decayed at step 0 is not zero")
    books = {}
    with np.errstate(divide="ignore", invalid="ignore"):
        books["body_book"] = float(np.max(np.abs((b[1:] - b[:-1]) - (e[1:] - x[1:])) / b[:-1]))
        books["food_book"] = float(np.max(np.abs((f[1:] - f[:-1]) - (x[1:] - e[1:])) / f[:-1]))
    chain = [rel(ff[0], food0), rel(math.fsum(fe[:100]), e[1]), rel(math.fsum(fx[:100]), x[1]),
             rel(ff[-1] + fx[-1] - fe[-1], f[1])]
    chain.append(rel(ff[:-1] + fx[:-1] - fe[:-1], ff[1:]))
    books["first_step_book"] = max(chain)
    for k, v in books.items():
        faults.need(v <= BOOK_TOL, f"{tag}: {k} off by {v:.3e} relative")
    totals = list(b + f) + [float(d["a20"].sum() + d["F20"].sum()),
                            float(d["A_end"].sum() + d["F_end"].sum())]
    if "A_late" in d:
        totals.append(float(d["A_late"].sum() + d["F_late"].sum()))
    books["conservation"] = float(max(abs(v - total) for v in totals) / total)
    faults.need(books["conservation"] <= CONSERVE_TOL,
                f"{tag}: body plus food not conserved, {books['conservation']:.3e}")
    books["decay_law"] = rel(fx, R.FOOD["decay"] * (total - ff))
    faults.need(books["decay_law"] <= DECAY_TOL,
                f"{tag}: first_decayed is not 5e-4 of the arrived body, {books['decay_law']:.3e}")
    faults.need(rel(d["A_end"].sum(), b[-1]) <= BOOK_TOL and rel(d["F_end"].sum(), f[-1]) <= BOOK_TOL,
                f"{tag}: end state does not match the last recorded totals")
    ref = start[0].sum(axis=0)
    for key, target in (("held_home", ref), ("held_target", R.shifted(ref, copy))):
        faults.need(abs(d[key][0] - rules.rank_corr(begin[0].sum(axis=0), target)) <= 1e-9,
                    f"{tag}: {key} at step 0 is wrong")
        faults.need(abs(d[key][-1] - rules.rank_corr(d["A_end"].sum(axis=0), target)) <= 1e-9,
                    f"{tag}: {key} at T differs from the one computed from A_end")
        faults.need(np.abs(d[key]).max() <= 1 + 1e-9, f"{tag}: {key} outside [-1, 1]")
    if R.OFFSETS[copy] == (0, 0):
        faults.need(np.array_equal(d["held_home"], d["held_target"]),
                    f"{tag}: held_target differs from held_home without a shift")
    for i, s in enumerate(R.frame_steps(T)):
        frame = d["frames"][i]
        faults.need(rel(float(frame.sum(dtype=F64)), b[s // 100]) <= 1e-5,
                    f"{tag}: frame at {s} does not carry the recorded body")
        rough = rules.rank_corr(frame.astype(F64), ref)
        if abs(rough - d["held_home"][s // 100]) > 1e-2:
            notes.append(f"{tag}: held_home at {s} is {d['held_home'][s // 100]:.4f}, "
                         f"the float32 frame gives {rough:.4f} (not judged)")
    faults.need(np.allclose(d["frames"][0], begin[0].sum(axis=0), rtol=1e-6, atol=1e-30),
                f"{tag}: first frame is not the start body")
    if T in R.frame_steps(T):
        faults.need(np.allclose(d["frames"][-1], d["A_end"].sum(axis=0), rtol=1e-6, atol=1e-30),
                    f"{tag}: last frame is not the end body")
    return books


def replay_first(d, begin, Ff, faults, tag) -> dict:
    A, _, F, eaten, decayed, food = R.run(*begin, Ff, 20)
    faults.need(A.min() >= 0 and F.min() >= 0, f"{tag}: negative density in the replay")
    out = {"a20": gap(d["a20"], A.sum(axis=0)), "F20": gap(d["F20"], F),
           "first_eaten": gap(d["first_eaten"][:20], eaten),
           "first_decayed": gap(d["first_decayed"][:20], decayed),
           "first_food": gap(d["first_food"][:20], food)}
    for k, v in out.items():
        faults.need(v <= FIELD_TOL, f"{tag}: replay of steps 1..20 differs in {k} by {v:.3e}")
    return out


def replay_late(d, copy, feats, faults, notes, tag) -> dict:
    late = tuple(d[k] for k in LATE)
    A, G, F = R.run(*late, feats[copy], 20)[:3]
    held = d["A_end"].sum(axis=0) > BODY_FLOOR
    out = {"A_end": gap(d["A_end"], A), "F_end": gap(d["F_end"], F), "G_end": gap(d["G_end"], G),
           "G_end_where_body": float(np.max(np.abs(d["G_end"] - G)[:, held])) if held.any() else 0.0}
    if out["G_end"] > FIELD_TOL:
        notes.append(f"{tag}: G_end differs by {out['G_end']:.3e} over all cells (not judged)")
    for k in ("A_end", "G_end_where_body", "F_end"):
        faults.need(out[k] <= FIELD_TOL, f"{tag}: replay of the last 20 steps differs in {k} by {out[k]:.3e}")
    if copy in SWAPS:
        wrong = gap(d["A_end"], R.run(*late, feats[SWAPS[copy]], 20)[0])
        out["wrong_map_A_end"] = wrong
        faults.need(wrong > SENSITIVE,
                    f"{tag}: the {SWAPS[copy]} map changes A_end by only {wrong:.3e}")
    return out


# ------------------------------- meta -------------------------------
def check_manifest(repo, sources, faults, notes) -> str:
    path = Path(repo) / MANIFEST_REL
    if not path.is_file():
        notes.append("frozen/manifest.json is not in this checkout: sources not compared with it")
        return "absent"
    before = len(faults)
    frozen = json.loads(path.read_text()).get("source_sha256")
    if not isinstance(frozen, dict) or not frozen:
        faults.append("manifest: no source_sha256 table")
        return "failed"
    for name in REQUIRED_SOURCES:
        faults.need(name in frozen, f"manifest: {name} is not listed")
    for name, want in frozen.items():
        file = Path(repo) / name
        faults.need(not Path(name).is_absolute() and file.is_file()
                    and R.sha256_bytes(file.read_bytes()) == want,
                    f"manifest: {name} is missing or differs")
    faults.need(sources == frozen, "meta: source_sha256 differs from the frozen manifest")
    return "compared" if len(faults) == before else "failed"


def check_meta(meta, seed, group, T, start, maps, repo, faults, notes) -> dict:
    practice = group == "outside"
    faults.need(meta.get("seed") == seed, "meta: wrong seed")
    faults.need(meta.get("group") == group, "meta: wrong group")
    faults.need(meta.get("practice") is practice, "meta: wrong practice flag")
    path = meta.get("start_file")
    faults.need(isinstance(path, str) if practice else ("start_file" in meta and path is None),
                "meta: start_file must be a path on practice runs and null otherwise")
    if not practice:
        faults.need(T == TEST_STEPS, f"meta: a test world must run {TEST_STEPS} steps")
    faults.need(meta.get("copies") == list(R.COPIES), "meta: copies are not the six in order")
    faults.need(meta.get("complete") is True, "meta: run not marked complete")
    faults.need(meta.get("start_state_sha256") == R.state_digest(*start), "meta: wrong start state digest")
    tables = {}
    for key in ("start_sha256", "map_sha256", "first_meal", "max_rel_drift", "wall_seconds"):
        got = meta.get(key)
        ok = isinstance(got, dict) and set(got) == set(R.COPIES)
        faults.need(ok, f"meta: {key} does not list the six copies")
        tables[key] = got if ok else {}
    for c in R.COPIES:
        faults.need(tables["start_sha256"].get(c) == R.state_digest(*R.copy_start(start, c)),
                    f"meta: wrong start digest for {c}")
        faults.need(tables["map_sha256"].get(c) == R.map_digest(maps[c]), f"meta: wrong map digest for {c}")
        drift = tables["max_rel_drift"].get(c)
        faults.need(number(drift) and 0 <= drift <= CONSERVE_TOL, f"meta: bad max_rel_drift for {c}")
        wall = tables["wall_seconds"].get(c)
        faults.need(number(wall) and wall >= 0, f"meta: bad wall_seconds for {c}")
    mach = meta.get("machine")
    faults.need(isinstance(mach, dict) and set(mach) == MACHINE_KEYS, "meta: machine record is incomplete")
    gates = meta.get("gates") if isinstance(meta.get("gates"), dict) else {}
    faults.need(set(GATES) <= set(gates), "meta: gates are missing")
    for k, v in gates.items():
        faults.need(v is True or (practice and k in PRACTICE_NA_GATES and v == "not applicable"),
                    f"meta: gate {k} is {v!r}")
    sources = meta.get("source_sha256")
    faults.need(isinstance(sources, dict) and bool(sources), "meta: no source hashes")
    absent = []
    for name, want in (sources if isinstance(sources, dict) else {}).items():
        file = Path(repo) / name
        if not Path(name).is_absolute() and file.is_file():
            faults.need(R.sha256_bytes(file.read_bytes()) == want,
                        f"meta: source hash of {name} differs from the file in the repository")
        else:
            absent.append(name)
    if absent:
        notes.append(f"meta: {len(absent)} listed source files are not in this checkout")
    tables["manifest"] = "not applicable" if practice else check_manifest(repo, sources, faults, notes)
    return tables


def check_first_meal(tables, copies_data, published, seed, practice, faults):
    """The published step-1 meal against the record and against the meta entry."""
    for c in R.COPIES:
        entry = tables["first_meal"].get(c)
        if practice or c == "twin":
            faults.need(entry == "not applicable", f"meta: first_meal of {c} must be not applicable")
            continue
        row = published[(seed, R.MEAL_ARM[c])]
        ok = (isinstance(entry, dict) and set(entry) == {"arm", "published", "got", "abs"}
              and entry["arm"] == R.MEAL_ARM[c] and entry["published"] == row["fraction"]
              and number(entry["got"]) and abs(entry["got"] - row["fraction"]) <= MEAL_TOL
              and number(entry["abs"]) and 0 <= entry["abs"] <= MEAL_TOL)
        faults.need(ok, f"meta: wrong first_meal entry for {c}")
        if c in copies_data:
            d = copies_data[c]
            err = abs(float(d["first_eaten"][0] / d["first_food"][0]) - row["fraction"])
            faults.need(err <= MEAL_TOL, f"{c}: recorded first meal differs from published by {err:.3e}")


# ------------------------------- one world -------------------------------
def incomplete(folder) -> bool:
    """A record not marked complete, or without all six copy files, is not scored at all."""
    try:
        done = json.loads((folder / "meta.json").read_text()).get("complete") is True
    except Exception:
        done = False
    return not (done and all((folder / f"{c}.npz").is_file() for c in R.COPIES))


def check_world(repo, runs, seed, outside=None) -> dict:
    t0 = time.time()
    faults, notes = Faults(), []
    group = "outside" if outside else rules.group_of(seed)
    world = {"seed": seed, "group": group, "valid": False, "faults": faults, "notes": notes,
             "copies": None}
    start = R.load_outside(outside, seed)[0] if outside else R.load_published(repo, seed)[0]
    maps = R.sensor_maps(start[0])
    feats = R.sensor_features(maps)
    published = None
    if not outside:
        published = R.published_rows(repo)
        record, bad = R.published_calibration(repo, seed, start)
        world["published_meals"] = record["meals"]
        faults.extend(bad)
    folder = Path(runs) / str(seed)
    meta = json.loads((folder / "meta.json").read_text())
    T = meta.get("steps")
    if not (type(T) is int and T >= 100 and T % 100 == 0):
        faults.append("meta: steps must be a positive multiple of 100")
        return world
    world["steps"] = T
    tables = check_meta(meta, seed, group, T, start, maps, repo, faults, notes)
    world["manifest"] = tables["manifest"]
    late = bool(outside) or seed in R.LATE_SEEDS
    ref = start[0].sum(axis=0)
    values, books, first, last, loaded = {}, {}, {}, {}, {}
    for c in R.COPIES:
        d = load_copy(folder / f"{c}.npz", T, late, faults, notes, c)
        if d is None:
            continue
        loaded[c] = {k: d[k] for k in ("first_eaten", "first_food")}
        begin = R.copy_start(start, c)
        books[c] = check_books(d, begin, start, c, T, faults, notes, c)
        first[c] = replay_first(d, begin, feats[c], faults, c)
        if "A_late" in d:
            last[c] = replay_late(d, c, feats, faults, notes, c)
        values[c] = rules.copy_values(d, ref, T)
    check_first_meal(tables, loaded, published, seed, bool(outside), faults)
    known = {f"{c}.npz" for c in R.COPIES} | {f"{c}.run.json" for c in R.COPIES} | {"meta.json"}
    notes += [f"unexpected file {p.name}" for p in sorted(folder.iterdir()) if p.name not in known]
    world.update(books=books, replay_first20=first, replay_last20=last,
                 copies=values if len(values) == len(R.COPIES) else None, seconds=time.time() - t0)
    world["valid"] = not faults and world["copies"] is not None
    return world


def guarded(repo, runs, seed, outside=None) -> dict:
    """A crash while checking a world is a failed check of that world."""
    try:
        world = check_world(repo, runs, seed, outside)
    except Exception as e:
        world = {"seed": seed, "group": "outside" if outside else rules.group_of(seed),
                 "valid": False, "notes": [], "copies": None,
                 "faults": [f"check failed: {type(e).__name__}: {e}"]}
    world["incomplete"] = incomplete(Path(runs) / str(seed))
    return world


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
    """(expected seeds, seeds that have a meta.json, faults about the run folder)."""
    runs = Path(runs)
    found = [p.name for p in sorted(runs.iterdir()) if p.is_dir()]
    faults = []
    if outside:
        allowed = {p.name for p in Path(outside).iterdir()
                   if p.name.isdigit() and int(p.name) not in R.TEST_SEEDS and (p / "spatial.npz").is_file()}
        expected = seeds or sorted(int(n) for n in found if n in allowed)
    else:
        allowed = {str(s) for s in R.TEST_SEEDS}
        expected = seeds or list(R.TEST_SEEDS)
    faults += [f"unexpected seed directory {n}" for n in found if n not in allowed]
    present = [s for s in expected if (runs / str(s) / "meta.json").is_file()]
    faults += [f"seed {s}: no record" for s in expected if s not in present]
    if not expected:
        faults.append("no worlds found")
    return expected, present, faults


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


# ------------------------------- score comparison -------------------------------
def leaves(obj, path=()):
    """(path, value) of every leaf. An empty list or object is a leaf of its own."""
    if isinstance(obj, dict) and obj:
        for k, v in obj.items():
            yield from leaves(v, path + (k,))
    elif isinstance(obj, list) and obj:
        for i, v in enumerate(obj):
            yield from leaves(v, path + (i,))
    else:
        yield path, obj


def agree(a, b) -> bool:
    if type(a) is not type(b):
        return False
    if a is None or isinstance(a, bool):
        return a is b
    if isinstance(a, float):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    return a == b


def compare_score(score, mine) -> dict:
    theirs, ours = dict(leaves(score)), dict(leaves(mine))
    name = lambda p: ".".join(map(str, p))
    matched, worst, wrong = 0, 0.0, []
    for path, b in ours.items():
        if path not in theirs:
            continue
        a = theirs[path]
        if type(a) is float and type(b) is float and a != b:
            worst = max(worst, abs(a - b) / max(abs(a), abs(b)))
        if agree(a, b):
            matched += 1
        else:
            wrong.append({"field": name(path), "score": a, "checker": b})
    return {"matched_leaves": matched, "max_rel_gap": worst, "disagreements": wrong,
            "missing_in_score": sorted(name(p) for p in set(ours) - set(theirs)),
            "extra_in_score": sorted(name(p) for p in set(theirs) - set(ours))}


def assemble(worlds, expected, run_faults, outside) -> dict:
    worlds = sorted(worlds, key=lambda w: w["seed"])
    faults = list(run_faults) + [f"seed {w['seed']}: {f}" for w in worlds for f in w["faults"]]
    scored = [w for w in worlds if not w.get("incomplete")]
    score = clean(rules.evaluate(scored, outside))
    return {"valid": not faults, "faults": faults, "outside": outside, "run_faults": list(run_faults),
            "expected_seeds": sorted(expected),
            "invalid_worlds": [w["seed"] for w in worlds if not w["valid"]],
            "largest_differences": largest(worlds), "recomputed_score": score, "worlds": worlds}


def largest(worlds) -> dict:
    out = {}
    for part in ("books", "replay_first20", "replay_last20"):
        for w in worlds:
            for record in w.get(part, {}).values():
                for k, v in record.items():
                    key = f"{part}.{k}"
                    if k == "wrong_map_A_end":
                        out["smallest_wrong_map_A_end"] = min(out.get("smallest_wrong_map_A_end", v), v)
                    else:
                        out[key] = max(out.get(key, 0.0), v)
    return out


def merge(parts):
    worlds = [w for p in parts for w in p["worlds"]]
    seeds = [s for p in parts for s in p["expected_seeds"]]
    if len(set(seeds)) != len(seeds):
        raise ValueError("a seed appears in more than one part")
    modes = {p["outside"] for p in parts}
    if len(modes) != 1:
        raise ValueError("outside and test parts cannot be merged")
    outside = modes.pop()
    run_faults = sorted({f for p in parts for f in p["run_faults"]})
    if not outside:
        missing = sorted(set(R.TEST_SEEDS) - set(seeds))
        run_faults += [f"seed {s}: not checked" for s in missing]
        seeds += missing
    return worlds, seeds, run_faults, outside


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
        worlds, expected, run_faults, outside = merge([json.loads(Path(p).read_text()) for p in a.merge])
    else:
        outside = bool(a.outside)
        seeds = parse_seeds(a.seeds) if a.seeds else None
        if seeds and not outside and not set(seeds) <= set(R.TEST_SEEDS):
            ap.error("without --outside only seeds 56..65 exist")
        if seeds and outside and set(seeds) & set(R.TEST_SEEDS):
            ap.error("with --outside the test seeds are refused")
        expected, present, run_faults = selection(a.runs, seeds, a.outside)
        worlds = [guarded(a.repo, a.runs, s, a.outside) for s in present]
    out = assemble(worlds, expected, run_faults, outside)
    if a.score:
        try:
            cmp = compare_score(json.loads(Path(a.score).read_text()), out["recomputed_score"])
            out["score_comparison"] = cmp
            bad = [f"score: {w['field']} is {w['score']!r}, recomputed {w['checker']!r}"
                   for w in cmp["disagreements"]]
            bad += [f"score: {p} is missing" for p in cmp["missing_in_score"]]
            bad += [f"score: {p} is extra" for p in cmp["extra_in_score"]]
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
    print("VALID" if out["valid"] else "INVALID", "| worlds", len(out["worlds"]),
          "| invalid", out["invalid_worlds"], "| seconds", round(out["seconds"], 1))
    for f in out["faults"][:40]:
        print("  fault:", f)
    s = out["recomputed_score"]
    print("controls", s["controls"], "| primary", s["primary"]["verdict"],
          "| steers_and_feeds", s["steers_and_feeds"]["verdict"], "| reading", s["reading"])
    print("largest differences", json.dumps(clean(out["largest_differences"])))
    if "score_comparison" in out:
        c = out["score_comparison"]
        print("score: matched", c["matched_leaves"], "max relative gap", c["max_rel_gap"],
              "disagreements", len(c["disagreements"]), "missing", len(c["missing_in_score"]),
              "extra", len(c["extra_in_score"]))


if __name__ == "__main__":
    sys.exit(main())
