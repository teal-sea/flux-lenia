# Copy proportions: the discarded edit, at time zero

This page is version 1 and is kept as a reference. **The study does not use this rule**, and no trajectory was planned or run with it here.

Two pictures of one archived body start out gray and identical. Press **Look inside** to color each pixel by its three channels. The right body kept the mass in every pixel but copied the split from the same spot in its twin, the return led around the loop the other way. Nothing moves: this is the edit before the first update.

The copy was dropped because it uses the twin's proportions even where the twin is nearly empty. In world 108, clockwise, 34.19% of the mass changes channel, and 82.44% of that change sits where the twin has less than a millionth of the mass found in the edited body. A trace can become a large area.

The page opens on world 106, clockwise (21.44%). All ten pairs and both edited bodies are in the chart below the pictures. A link can name one, such as `inside.html#108-cw-inside`.

## What is drawn

- The archived 64 bit states at update 80,000. Light is proportional to mass, on one scale for all ten pairs. Faint spots are not brightened.
- The three channel colors and the gray give off equal light for equal mass, to within 8 bit rounding.
- Density is stored as 32 bit numbers. It is stored once per body, after the builder confirms the untouched and edited densities are identical at that precision. Splits are stored in 65,535 steps. Printed shares come from the 64 bit states.
- The 64 bit densities are not bit identical. The page prints how many cells differ and by how much.
- Food and local traits stay with the edited body and are not drawn.

## Build

From the repository root, with Python 3.14.10 and NumPy 2.5.5:

    python -B study/turn/viewer/build.py --root ROOT --out NEW.html

`ROOT` holds `study/theseus` and `study/loop_body_map` with their results. The builder reads inputs through `../independent/check.py` and stops unless each untouched and edited state matches its digest in `../verification/input-audit.json`. That check is tied to the copy rule: if `variants` in `check.py` changes to another rule, this builder refuses to run. Existing files are never replaced. The same inputs give the same bytes with the same zlib.

`--report NEW_DIR` also writes the pixels expected from the 64 bit states, for a browser test.
