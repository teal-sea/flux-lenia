# Provenance of the public edition

The five spatial response studies were developed on a private working branch. This public edition carries the same protocols, code and evidence as fresh commits, in stages, so each stage can be checked out on its own. The private history is not published because it contains machine-local paths, a host name and a private email address.

## Protocols were local, not public preregistrations

Each protocol and engine runner was committed to the private branch before its results. Those commits fix the order of work only for someone with access to that history. The public commits below were all created at publication time, so their dates are not preregistration timestamps. Phrases such as "pre-registered" or "precommitted" inside the study files refer to those local commits.

## Stages

| Public commit | Stage | Source revisions |
| --- | --- | --- |
| `5e259e9f` | Protocols and frozen engine runners, before any results | `bbdba06b`, `5eeaeadb`, `58b3d1e8`, `a3c45a0c` |
| `290ea9dc` | Original results and cross-checks, including the original exact 0111 example | `04dcd7a2`, `9c8b758e`, `35e0f398`, `8270ea0b`; `study/` equals `1447c5cd` apart from the privacy delta |
| `1f521bfe` | Exact 0111 example corrected to the protocol tie-break | `9d6742ff` for `triple_law/`; `study/` equals `8ec29695` apart from the privacy delta (earlier wording said "identical") |
| `cf3bf084` | Before and after tie-break replay, corrected test count and scope | `ee1702af` |
| `1f844c22` | This provenance note, `replay.py` and the root README link | none |
| `ca4b3e3c` | Marked-L protocol, frozen geometry-only inputs, runner and tests, before any engine run | `9547b0d2` |
| `87ba4484` | Marked-L results, raw record and report | `4859bde3` |
| later commits | Editorial corrections listed below | none |

## Source revisions named in the study files

| Source revision | Meaning | Public equivalent |
| --- | --- | --- |
| `2d31b541` | Base of the pair fixture branch | `2d31b541` (already public) |
| `bbdba06b` | Simplified ring protocol | `5e259e9f` |
| `04dcd7a2` | Simplified ring results | `290ea9dc` |
| `5eeaeadb` | Pair fixture protocol and runner; `meta.git.sha` of the pair raw record | `5e259e9f` |
| `9c8b758e` | Pair fixture results; base of the exact 0111 study | `290ea9dc` |
| `58b3d1e8` | Exact 0111 protocol | `5e259e9f` |
| `a3c45a0c` | Triple fixture protocol and runner; `meta.git.sha` of the triple raw record | `5e259e9f` |
| `35e0f398` | Triple fixture results | `290ea9dc` |
| `8270ea0b` | Original exact 0111 example | `290ea9dc` |
| `9d6742ff` | Corrected exact 0111 example; source of the test file in the replay record | `1f521bfe` |
| `ee1702af` | Tie-break replay record; base of the marked-L branch | `cf3bf084` |
| `9547b0d2` | Marked-L precommit; `meta.git.sha` of the marked-L raw record | `ca4b3e3c` |
| `4859bde3` | Marked-L results | `87ba4484` |

The `meta.git.sha` values in the three raw records (`5eeaeadb`, `a3c45a0c`, `9547b0d2`) name the private source revision the runner ran at. Those SHAs are not in the public history; use the table above to find the public commit with the same files.

## Privacy delta

Every public stage equals the source tree at the revision above except for these lines:

- `pair_response/results/raw.json` and `triple_response/results/raw.json`: `meta.host` is `"redacted"`. No other field of either raw record changed.
- `pair_response/REPORT.md`: the machine-local `cd` line in Reproduction is now a comment to run from the repository root.
- `triple_response/REPORT.md`: the host name in the run summary is redacted, and the Replay heading names the repository root instead of a local path.
- `README.md` (from stage `290ea9dc` on): the two opening lines name this directory instead of a local path and private branch.

The protocols, runners, exact-math code, witnesses and all other evidence files are byte-identical to their source revisions. This is a per-file statement, not a claim that the whole `study/` tree equals any single private revision: the public tree combines files from several source revisions plus the edits listed here.

For marked-L the match is exact at directory level: `study/marked_l/` is byte-identical (same Git tree object) between `ca4b3e3c` and `9547b0d2`, and between `87ba4484` and `4859bde3`. The rest of `study/` differs between those commit pairs.

## Editorial corrections after the results

These edits change wording only. No protocol, runner, raw record or evidence file changed. Each is marked inline as editorial in the file concerned.

- `triple_response/REPORT.md`: the sentence saying matching triples "shrinks" the gap compared two different layouts; a note now says it is not a causal comparison.
- `response_law/WRITEUP.md`: "all triples", "all pair statistics" and "needs order 4" are scoped to consecutive windows; the 940 figure (all pairs inside collision classes) is distinguished from the 416 pairs with different R.
- `triple_law/WRITEUP.md`: the precommitted witness is the 1x32 ring; the 2x32 tile is a 2D lift shown as representative.
- `marked_l/REPORT.md`: the replay block ran a command that refuses to overwrite the tracked record and used placeholder tiles; it now points to `replay.py`.
- `pair_response/REPORT.md` and `triple_response/REPORT.md`: notes that the direct runner commands overwrite `results/raw.json`.
- `README.md` (this directory), this file and `verification/README.md`: five studies, the marked-L negative result, scope notes, replay commands and corrected provenance wording.

## Checks already recorded

- Triple fixture: a CPU replay of `35e0f398` from a Git archive matched the original record after removing only `meta` and each arm's `wall` time, including all array digests across 13 arms. See [verification](verification/README.md).
- Simulator tiles: the independent checker found no bin mismatch over all 65,536 offset pairs of the 16x16 tile ([record](verification/engine_tiles_verified.json)).
- Exact 0111 model: the test file from `9d6742ff` gave 21 passed, 1 failed on `8270ea0b` and 22 passed on `9d6742ff` ([record](verification/tie_break_replay.json)).
- Simplified ring: tests and enumeration in [response_law](response_law/WRITEUP.md).
- Marked-L: all 11 gates passed and `verify_tiles.py` confirmed the primary pair ([report](marked_l/REPORT.md)). The marked-L engine run has not been replayed for this edition.

## Replay

From the repository root:

```sh
python3 study/replay.py            # exact-math groups: ring, law, tiles (stdlib only)
python3 study/replay.py law        # one group: ring, law, tiles or engine
python3 study/replay.py engine     # engine group only (needs jax and numpy)
python3 study/replay.py --engine   # all groups, including engine
```

The engine group runs the marked-L tests and `run_fixture.py --check`, then all three OSCILLIS fixtures. A clean one-core Linux command, without `PYTHONPATH` leaking in and with BLAS threads pinned:

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu taskset -c 0 \
  uv run --no-project --python 3.14.10 --with 'jax==0.12.1' --with 'numpy==2.5.5' \
  python -B study/replay.py --engine
```

Omit `--offline` unless the packages are already in the local `uv` cache. Everything runs in a temporary copy, so tracked files are not overwritten; the script also confirms that `study/` is unchanged afterwards. It compares each regenerated record with the tracked one, ignoring CPU and wall timings and the engine records' `meta` block. On one CPU core the ring group took about 1 s, tiles about 26 s and law about 37 s. The original engine runs used Python 3.14.10, jax 0.12.1 and numpy 2.5.5 on CPU with 64-bit floats. The engine group was not run for this edition.

## Limits

- Each OSCILLIS result is one step, one species (OSCILLIS seed 442) and one food-sensing gain, on constructed periodic layouts (one pair each for the pair and triple fixtures, five pairs from one construction family, all q = 19, for marked-L). Nothing here covers rollouts, other species or ordinary simulation states.
- The exact 0111 results concern a binary toy law, not the simulator.
- The four-cell counts are exploratory descriptions of the starting geometry, not evidence of cause.
- The L-shape prediction was tested in [marked_l](marked_l/REPORT.md) and failed. The next question in the [README](README.md) is untested.
