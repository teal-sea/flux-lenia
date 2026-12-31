# Light-memory figures

Offline, read only. Needs a genuine `screen` archive and the `score.json` made from it.

    python -m study.light.visuals.memory.render --input SCREEN --score SCORED/score.json --out NEW_DIR

It runs the strict archive check, reruns the frozen scorer and requires `score.json` to match byte
for byte. Smoke, synthetic, stale or changed inputs are refused (exit 2). `NEW_DIR` must not exist
and must be outside the archive.

## Files

- `outcome.png`: all 8 core starts, both old lamps. Signed contrast J (keep minus remix), dim-write
  contrast, centre sign, the separate erasure criterion, flags, then secondary counts with
  eligibility.
- `example_nodulus_3107.png`, `example_bifida_3107.png`: minority write, both lamps, read start and
  all four read ends. Seed 3107 was fixed before data and is not replaced if it fails.

## Reading them

- y points south. s = +1 after pN, -1 after pS. Positive s·value means away from the old lamp.
- Verdicts and counts come from the scorer. A failed dark control, failed write or differing dark
  twins make that history "unavailable". After a failed write the scorer has no derived J but keeps
  the locally healthy raw reads; with differing twins it keeps diagnostic numbers. Neither is shown.
  A start that cannot count is "not judged".
- Pictures use the saved float64 states. Visible total and marked class each have one linear scale,
  shared by every panel of both species. Do not read direction off the pictures.
- The dim-write contrast is shown as |J| in the plot and as s·J in the table.
- These are engineering screens, not significance tests.

## Tests

    python -m study.light.visuals.memory.test_render
    python -m study.light.visuals.memory.test_render --samples DIR

Both use invented blobs and records only. Sample files are named `SYNTHETIC_*` and carry a banner.
They say nothing about the experiment.
