# Motion replay of the fork screen

One offline HTML file: for each world, four saved density movies in step (rows: the clockwise and counterclockwise returns; columns: before and after the exchange, fork map), the calls and reasons for all 32 arms, and the world's status. Calls and counts come from the checked score. Nothing is interpolated.

## Build

Run `score.py --check` on the score first. The builder does not score anything again.

    python -B study/turn/replay/build.py --runs RUNS --score SCORE.json --score-sha HEX \
        --manifest reader-manifest.sha256 [--manifest-sha HEX] --out NEW.html [--practice]

`RUNS` holds only the seed folders: `99` with `--practice`, `101` to `110` without. The manifest is a `sha256sum` list, relative to `RUNS`, of exactly the 32 `.npz` and 32 `.json` files of each world. It must be the producer's original list: the builder cannot tell a refreshed list from the original unless `--manifest-sha` is given.

## Checks

    python -B study/turn/replay/verify.py --page NEW.html --runs RUNS --score SCORE.json --expected NEW.json
    python -B study/turn/replay/test_build.py RUNS SCORE.json HEX reader-manifest.sha256 NEW_SCRATCH_DIR
    study/turn/replay/qa.sh NEW.html NEW.json SCORE.json NEW_OUT_DIR

`test_build.py` takes a practice return. `qa.sh` needs Chromium at `/usr/bin/chromium` and Playwright (set `PLAYWRIGHT` if it is elsewhere), and takes practice and study builds.

## What is drawn

Total density, one linear gray scale for every picture on the page, 256 steps from 0 to the largest density in any movie shown. Position is as saved on the wrapping grid. Hold, single target and the other arms appear as calls and reasons, not movies. The secondary own-body translation reading is not included. There is no channel-color reveal.
