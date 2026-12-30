# The exchange at time zero

One archived body, before and after its channel mix is edited. It opens as two identical gray pictures. **Look inside** colors every pixel by its three channels. Nothing moves: this is the edit before the first update, not a result or a prediction.

The page has two rules, and the circled spot stays put when you switch between them.

- **Exchange shared mass** is the study's rule and the default. Where the body and its twin both have mass, they trade the lesser amount, each part in its owner's proportions. Any excess stays as it was. Choosing the other body shows the other half of the same trade.
- **Copy proportions** is discarded and marked so. It gives all of a body's mass the twin's proportions, even where the twin holds only a trace.

World 108, clockwise, shows why. The copy changes the channel of 34.19% of the mass, and 82.44% of that change sits where the twin has less than a millionth of the body's mass. The exchange changes 1.36%. World 106, clockwise, opens first: 12.84% under the exchange, 21.44% under the copy.

All ten pairs and both bodies are in the chart. Links work too, such as `inside.html#108-cw-inside` and `inside.html#108-cw-copy-inside`.

## What is drawn

- The archived 64 bit states at update 80,000. Light is proportional to mass, on one scale for all pairs. Faint spots are not brightened, and the colors give the same light as the gray, to within 8 bit rounding.
- Density is stored once per body as 32 bit numbers, after the builder confirms both edits leave it identical at that precision. The page also prints the 64 bit rounding differences.
- The mix of each edit is computed from its own 64 bit state and stored in 65,535 steps. The browser never divides small densities.
- Food and local traits stay with the edited body and are not drawn.

## Build

From the repository root, with Python 3.14.10 and NumPy 2.5.5:

    python -B study/turn/viewer/build.py --root ROOT --out NEW.html --meta NEW.json

`ROOT` holds `study/theseus` and `study/loop_body_map` with their results. Existing files are never replaced. The same inputs give the same bytes with the same zlib.

The builder stops unless:

- `check.load_seed` accepts the archived inputs;
- `exchange` in `../run.py` agrees with a second formula in the builder, and each pair keeps its channel totals;
- the copy, written out in the builder, matches the state digests and numbers in `../verification/input-audit.json`.

It does not import the engine or run an update. `--meta` writes the numbers and state digests of both edits for comparison with a separate audit. `--report NEW_DIR` writes the expected pixels for a browser test.
