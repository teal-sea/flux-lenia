# Evidence viewer for the material itinerary study

One page that works offline. At each stop it shows two counts of the same dyed patch: how much is in the ring **here now**, and how much was in the ring at **every stop so far**. Download `index.html` and open it in a current browser.

Three pictures sit side by side: the driven run, the same run with the ring taking the corners in the wrong order, and the copy whose map never moved. The page opens on world 102, clockwise, at stop 4, the planned comparison.

- **Here now / Every stop so far** changes what fills the ring. The second view shows only dye that never missed a stop, so everything outside the ring is empty. That dye left the count, not the dish.
- **True brightness / Powers of ten** changes the brightness scale. True brightness is linear in amount. Powers of ten reveals faint dye.
- **The bar** shows both counts at actual size. **The ruler** shows them in powers of ten beside the wrong order, the unmoved map and the rest of the dish.

## What is drawn

- 41 saved pictures per run. Nothing is drawn between them, and nothing is counted between stops.
- Inside the ring at a stop, the exact state saved just before the filter, as 32 bit numbers. Elsewhere, compressed pictures: dye in steps of about 0.009 above 0.02 per cell and even steps in powers of ten below it, body and food in 127 even steps.
- One scale per kind of picture for the whole file, with nothing clipped. Dye in food has its own scale, stated on the page.
- Every world is slid around the edgeless dish so its patch starts at the same place on screen.

Small shares are never rounded to zero. The study checks its totals to one part in 100 million, so the ruler is shaded below that when it reaches so far.

## Build

From the repository root, with Python 3.14 and NumPy 2.5.5, after `results/runs` and `results/score.json` exist:

    python -B study/theseus/viewer/build.py --out study/theseus/viewer/index.html

Rehearsal on outside world 99, labelled as such on the page:

    python -B study/theseus/viewer/build.py --practice --runs DIR --score SCORE --out PATH

The builder recounts every share from the arrays and compares it with the score, to one part in a billion of the share itself. It stops if a count, digest, clock, center or mode disagrees, or if a saved state is not the one before its filter. The same inputs give the same bytes. Edit the page inside `build.py`, not `index.html`.

Keys: Space plays, left and right step, 1 to 5 choose a stop, V switches the count, B the brightness, D the direction, [ and ] the world.

The counts hold under the proportional mixing rule in [PROTOCOL.md](../PROTOCOL.md). They do not show an unbroken path between stops, and a matching shape does not mean the same material.
