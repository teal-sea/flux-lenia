# Evidence viewer for the material itinerary study

One page that works offline. At each stop it shows two counts of the same dyed patch: how much is in the ring **here now**, and how much was in the ring at **every stop so far**. On GitHub, open [`index.html`](index.html), use **Download raw file** and open the saved file in a current browser.

Three pictures sit side by side: the driven run, the same run with the ring taking the corners in the wrong order, and the copy whose map never moved. The page opens on world 102, clockwise, at stop 4, the planned comparison.

- **Here now / Every stop so far** changes what fills the ring. The second view shows only dye that never missed a stop, so everything outside the ring is empty. That dye left the count, not the dish.
- **True brightness / Powers of ten** changes the brightness scale. True brightness is linear in amount. Powers of ten reveals faint dye.
- **The bar** shows both counts at actual size, with no minimum width, so a tiny share can be thinner than a pixel can show. **The ruler** shows them in powers of ten beside the wrong order, the unmoved map and the rest of the dish.

## What is drawn

- 41 saved pictures per run. Nothing is drawn between them, and nothing is counted between stops.
- Inside the ring at a stop, the state saved just before the filter, kept as 64 bit numbers. Elsewhere, compressed pictures: dye in even steps above 0.02 per cell and in even steps of powers of ten below it, body and food in 127 even steps.
- Very faint amounts can round to black, most of all in true brightness. Black does not mean zero.
- Two sources of numbers. The shares in the ring, here now and at every stop so far, come from the 64 bit states. The whole dish figures for dye in body and in food are sums of the saved pictures, which hold 32 bit numbers.
- One scale per kind of picture for the whole file. Dye in food has its own scale, stated on the page.
- Every world is slid around the edgeless dish so its patch starts at the same place on screen.

Printed shares are never rounded to zero. The ruler is shaded below a fraction of 1e-8, which is 1e-6 percent, when it reaches so far. That is the threshold the study uses to accept its totals. It is not an error bar or a detection limit, and it does not show that a smaller share is the same as zero.

## Build

From the repository root, with Python 3.14 and NumPy 2.5.5, after `results/runs` and `results/score.json` exist:

    python -B study/theseus/viewer/build.py --out "$(mktemp -d)/index.html"

Rehearsal on outside world 99, labelled as such on the page:

    python -B study/theseus/viewer/build.py --practice --runs DIR --score SCORE --out PATH

`--out` must be a new file. The builder never replaces an existing one, so build a revision to a new path.

The builder recounts two kinds of share from the 64 bit states, marked and unmarked, in both ring orders: the share in the ring at each stop, and the share at every stop so far. Each must match the score to one part in a billion of the share itself. The leads and the ten world verdict are derived again from the score's rows, and a stale summary is refused. Room, pooled shares and shape results are read from the score, not recounted. The build also stops if a digest, clock, center or mode disagrees, or if a saved state is not the one before its filter. The same inputs give the same bytes. Edit the page inside `build.py`, not `index.html`.

Keys: Space plays, left and right step, 1 to 5 choose a stop, V switches the count, B the brightness, D the direction, [ and ] the world.

The counts hold under the proportional mixing rule in [PROTOCOL.md](../PROTOCOL.md). They do not show an unbroken path between stops, and a matching shape does not mean the same material.
