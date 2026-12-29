"""Record-directory I/O for the fusion lane (stdlib + NumPy only).

Layout under the run out dir:

    meta.json                  run provenance + expected case ids
    progress.json              flushed progress (rewritten atomically per case)
    completion.json            final status of every case
    cases/<case_id>/record.json     one record per case
    cases/<case_id>/frames.npz      sampled float16 Atot/tag frames
    cases/<case_id>/state.npz       base cases only: exact float64 fork state
"""
from __future__ import annotations

import json
import os

import numpy as np


def cases_dir(out_root):
    return os.path.join(out_root, "cases")


def case_dir(out_root, case_id):
    return os.path.join(cases_dir(out_root), case_id)


def _atomic_json(path, payload):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(payload, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_json(path):
    with open(path) as f:
        return json.load(f)


def write_record(out_root, case_id, payload):
    d = case_dir(out_root, case_id)
    os.makedirs(d, exist_ok=True)
    _atomic_json(os.path.join(d, "record.json"), payload)


def read_record(out_root, case_id):
    return read_json(os.path.join(case_dir(out_root, case_id), "record.json"))


def write_frames(out_root, case_id, t, Atot, tag):
    d = case_dir(out_root, case_id)
    os.makedirs(d, exist_ok=True)
    np.savez_compressed(
        os.path.join(d, "frames.npz"),
        t=np.asarray(t, dtype=np.int64),
        Atot=np.asarray(Atot, dtype=np.float16),
        tag=np.asarray(tag, dtype=np.float16),
    )


def read_frames(out_root, case_id):
    with np.load(os.path.join(case_dir(out_root, case_id), "frames.npz")) as z:
        return (np.asarray(z["t"]), np.asarray(z["Atot"], dtype=np.float64),
                np.asarray(z["tag"], dtype=np.float64))


def write_state(out_root, case_id, A, Gf):
    d = case_dir(out_root, case_id)
    os.makedirs(d, exist_ok=True)
    np.savez(os.path.join(d, "state.npz"),
             A=np.asarray(A, dtype=np.float64), Gf=np.asarray(Gf, dtype=np.float64))


def read_state(out_root, case_id):
    with np.load(os.path.join(case_dir(out_root, case_id), "state.npz")) as z:
        return np.asarray(z["A"]), np.asarray(z["Gf"])


def state_exists(out_root, case_id):
    return os.path.exists(os.path.join(case_dir(out_root, case_id), "state.npz"))


def write_progress(out_root, payload):
    _atomic_json(os.path.join(out_root, "progress.json"), payload)


def write_meta(out_root, payload):
    _atomic_json(os.path.join(out_root, "meta.json"), payload)


def write_completion(out_root, payload):
    _atomic_json(os.path.join(out_root, "completion.json"), payload)
