"""One explanatory figure for the World 102 conditional echo pilot. Reads results, decides nothing.

    python3 -IB study/echo/figure.py --runs DIR --out NEW.png

DIR holds s1/cw_self.npz, s1/ccw_self.npz (only A[0] is used), gate.json and, only when the gate
passed, score.json. Masks, disks and constants come from score.py. Counts are recomputed from the
saved distances and must agree with the saved verdicts. Exit 1 and no output on any problem.
"""
import argparse
import hashlib
import importlib.util
import io
import json
import math
import sys
import textwrap
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

_spec = importlib.util.spec_from_file_location("echo_score", Path(__file__).resolve().parent / "score.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
require = S.require

SHAMS = ("echo", "tiny", "reverse", "shuffle")


def load_json(path):
    return json.loads(path.read_text(), object_pairs_hook=S._pairs, parse_constant=S._constant)


def number(x):
    require(type(x) in (int, float) and math.isfinite(x) and x >= 0, "a distance is not a valid number")
    return x


def indexed(rows, keys, want, what):
    """Rows by key; every wanted key exactly once and nothing else."""
    out = {tuple(r[k] for k in keys): r for r in rows}
    require(len(rows) == len(want) and set(out) == want, f"{what}: incomplete or unexpected rows")
    return out


def header(d, stage, name):
    require(isinstance(d, dict) and d.get("schema") == "echo-v1" and d.get("seed") == S.SEED
            and d.get("stage") == stage and d.get("valid") is True, f"{name}: not a valid stage {stage} result")


def read_gate(gate):
    """Per arm, per direction: how many of 25 neighbor checks passed."""
    header(gate, 1, "gate.json")
    require(type(gate["proceed"]) is bool and isinstance(gate["reason"], str), "gate.json: verdict")
    require(tuple(gate["mask_sha256"]) == S.MASK_SHA, "gate.json: other region masks")
    want = {(a, h, t, i) for a in S.ARMS[1] for h in S.HOSTS for t in S.LATE for i in S.NEIGH}
    rows = indexed(gate["metrics"]["neighbors"], ("arm", "host", "t", "region"), want, "gate.json")
    counts = {a: {h: 0 for h in S.HOSTS} for a in S.ARMS[1][1:]}
    separated = True
    for (arm, host, _, _), r in rows.items():
        own, opp, pair = (number(r[k]) for k in ("tv_self", "tv_opposite", "tv_pair"))
        if arm == "self":
            separated &= pair >= S.SEP_GATE
            continue
        closer = opp < min(own, pair)
        require(r["closer_to_opposite"] is closer, "gate.json: a saved check disagrees with its distances")
        counts[arm][host] += closer
    require(gate["metrics"]["references_separated"] is bool(separated), "gate.json: separation flag")
    failed = [a for a in ("full", "both", "tiny") if sum(counts[a].values()) < 50]
    error = gate["controls_error"]
    reason = ("weak_reference: an unedited pair is closer than 0.002" if not separated
              else "effect_not_recovered: " + ",".join(failed) if failed
              else "invalid_controls: " + error if error else "gate_passed")
    require(gate["reason"] == reason and gate["proceed"] is (reason == "gate_passed"),
            "gate.json: verdict disagrees with its own numbers")
    return counts


def read_score(score, gate):
    header(score, 2, "score.json")
    if "gate" in score:
        require(score["gate"] == gate, "score.json was made from a different gate")
    body = score["score"]
    want = {(a, h, i, t, m) for a in SHAMS for h in S.HOSTS for i in S.CORES for t in S.LATE
            for m in ("density", "mix")}
    rows = indexed(body["values"], ("arm", "host", "region", "t", "measure"), want, "score.json")
    counts = {a: {"density": 0, "mix": 0} for a in SHAMS}
    base, weak = {}, set()
    for (arm, host, region, t, m), r in rows.items():
        dr, ds, b = (number(r[k]) for k in ("to_retained", "from_self", "self_to_retained"))
        require(base.setdefault((host, region, t, m), b) == b, "score.json: arms use different references")
        close = dr < ds and dr <= S.HALF * b
        require(r["restored"] is close, "score.json: a saved check disagrees with its distances")
        counts[arm][m] += close
        if not b >= (S.SEP_DENSITY if m == "density" else S.SEP_MIX):
            weak.add((host, region, t, m))
    full = {a: counts[a]["density"] == 20 and counts[a]["mix"] == 20 for a in SHAMS}
    reason = ("unreadable_weak_reference" if weak else "echo_does_not_restore" if not full["echo"]
              else "restoration_lost_under_tiny_disturbance" if not full["tiny"]
              else "not_specific_a_sham_also_restores" if full["reverse"] or full["shuffle"]
              else "restored")
    listed = [(w["host"], w["region"], w["t"], w["measure"]) for w in body["weak_reference_checks"]]
    require(score["reason"] == reason and score["restored"] is (reason == "restored")
            and body["readable"] is (not weak) and len(listed) == len(weak) and set(listed) == weak
            and body["checks_close"] == counts and body["checks_per_arm_and_measure"] == 20
            and body["arm_meets_full_rule"] == full, "score.json: summary disagrees with its own numbers")
    return counts, reason, len(weak)


def read_runs(runs):
    gate = load_json(runs / "gate.json")
    counts = read_gate(gate)
    starts = {}
    for h in S.HOSTS:
        data = (runs / f"s1/{h}_self.npz").read_bytes()
        require(gate["captures"][f"{h}_self"]["sha"] == hashlib.sha256(data).hexdigest(),
                f"s1/{h}_self.npz is not the file the gate scored")
        with np.load(io.BytesIO(data), allow_pickle=False) as z:
            A = z["A"]
        require(A.ndim == 4 and len(A) > 0 and A.shape[1:] == (3, 128, 128), f"{h}: shape of A")
        a = np.array(A[0], dtype=np.float64)
        require(bool(np.isfinite(a).all() and (a >= 0).all() and a.sum() > 0), f"{h}: bad starting A")
        starts[h] = a
    masks = S.regions(starts["cw"], starts["ccw"])
    path = runs / "score.json"
    score = None
    if gate["proceed"]:
        score = load_json(path)
        second = read_score(score, gate)
    else:
        require(not path.exists(), "score.json exists although the gate stopped the run")
        second = None
    synthetic = "synthetic" in gate or (score is not None and "synthetic" in score)
    return gate, counts, second, starts["cw"], masks, synthetic


# ------------------------------- drawing -------------------------------
INK, GREY, LIGHT, PAPER = (28, 30, 34), (98, 102, 110), (226, 228, 232), (255, 255, 255)
RED, ORANGE, BLUE, PURPLE = (200, 36, 48), (232, 132, 0), (38, 98, 176), (124, 72, 160)
W = 1500


def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)


def text(d, x, y, s, size=20, color=INK, bold=False, width=None):
    """Draw, wrapped to width pixels; return the y below."""
    f = font(size, bold)
    lines, line = [], ""
    for word in s.split():
        trial = f"{line} {word}".strip()
        if width and line and d.textlength(trial, font=f) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    for ln in lines + [line]:
        d.text((x, y), ln, font=f, fill=color)
        y += int(size * 1.4)
    return y


def picture(A, masks, side=640):
    k = side // 128
    rho = A.sum(axis=0)
    shade = (246 - 190 * np.clip(rho / np.quantile(rho, 0.999), 0, 1) ** 0.7).astype(np.uint8)
    img = Image.fromarray(shade).resize((side, side), Image.NEAREST).convert("RGB")
    px = np.array(img)
    for i in S.NEIGH:
        m = np.kron(masks[i], np.ones((k, k), bool))
        inner = m.copy()
        for axis in (0, 1):
            for step in range(-3, 4):
                inner &= np.roll(m, step, axis)
        px[m & ~inner] = ORANGE
    img = Image.fromarray(px)
    d = ImageDraw.Draw(img)
    for (r, c), name in zip(S.DISKS, ("upper", "lower")):
        x, y, rad = (c + .5) * k, (r + .5) * k, (S.RADIUS + .5) * k
        d.ellipse((x - rad, y - rad, x + rad, y + rad), outline=RED, width=4)
        d.text((x + rad * .72, y - rad - 8), name, font=font(19, True), fill=RED,
               stroke_width=3, stroke_fill=PAPER)
    for n, i in enumerate(S.NEIGH, 1):
        ys, xs = np.nonzero(masks[i])
        # circular mean, so a region that wraps the edge is still labelled on itself
        cy, cx = (np.angle(np.exp(2j * np.pi * v / 128).mean()) / (2 * np.pi) % 1 * 128 for v in (ys, xs))
        x, y = min(max(cx * k, 16), side - 16), min(max(cy * k, 16), side - 16)
        d.ellipse((x - 15, y - 15, x + 15, y + 15), fill=PAPER, outline=ORANGE, width=3)
        d.text((x, y), str(n), font=font(18, True), fill=INK, anchor="mm")
    return img


def bar(d, x, y, n, total, width, color):
    d.rectangle((x, y, x + width, y + 24), fill=LIGHT)
    if n:
        d.rectangle((x, y, x + width * n / total, y + 24), fill=color)
    d.text((x + width + 14, y + 12), f"{n} of {total}", font=font(21, True), fill=INK, anchor="lm")


def stop_reason(gate):
    reason = gate["reason"]
    if reason.startswith("weak_reference"):
        return ("The two untouched copies were already too alike in at least one check "
                "(difference below 0.002), so closeness to the other trip could not be judged.")
    if reason.startswith("effect_not_recovered"):
        names = {"full": "the whole-world edit", "both": "the edit in both disks",
                 "tiny": "the very slightly weaker edit"}
        which = " and ".join(names[a] for a in reason.split(": ")[1].split(","))
        return f"Not all 50 checks passed for {which}. The rule required all 50 for each."
    return ("The preset comparison starts for the second test could not be built: "
            + gate["controls_error"].replace("\u2014", ":"))


def draw(gate, counts, second, A, masks, synthetic):
    img = Image.new("RGB", (W, 2000), PAPER)
    d = ImageDraw.Draw(img)
    y = 30
    if synthetic:
        d.rectangle((0, 0, W, 52), fill=RED)
        d.text((W / 2, 26), "SYNTHETIC TEST DATA. NOT A RESULT.", font=font(28, True), fill=PAPER,
               anchor="mm")
        y = 75
    y = text(d, 40, y, "World 102: can a change in the surroundings recreate what caused it?", 36, bold=True)
    y = text(d, 40, y + 2, "One simulated world, chosen after looking at earlier runs. Two copies of it had "
             "travelled a square in opposite directions (two histories).", 20, GREY, width=1420)

    top = y + 18
    img.paste(picture(A, masks), (40, top))
    text(d, 40, top + 648, "Actual starting density, clockwise copy. Darker means more mass.", 17, GREY)
    x, w, yy = 720, 740, top
    yy = text(d, x, yy, "Test 1: from the two rings outward", 25, RED, True)
    yy = text(d, x, yy + 4, "Red disks: swap in the other copy's internal mix. Only the mix changed. The "
              "visible picture stayed the same at the start (to display precision).", 21, width=w)
    yy = text(d, x, yy + 8, "Question: later, do the five surrounding regions (orange, 1 to 5) look more "
              "like the other history?", 21, width=w)
    yy = text(d, x, yy + 36, "Test 2: from the surroundings back", 25, ORANGE, True)
    yy = text(d, x, yy + 4, "Take an untouched copy. Rearrange mass inside regions 1 to 5 to match their "
              "shapes at the end of test 1. This edit is visible. The two rings are not touched.", 21, width=w)
    yy = text(d, x, yy + 8, "Question: do the two rings then develop the changed shape and hidden mix?",
              21, width=w)
    yy = text(d, x, yy + 36, "Comparisons use late times (updates 10,000 to 12,000), in both directions.",
              19, GREY, width=w)

    y = top + 690
    d.line((40, y, W - 40, y), fill=LIGHT, width=3)
    y = text(d, 40, y + 18, "Test 1 results: neighbor checks that ended up closer to the other history", 26,
             bold=True)
    y = text(d, 40, y, "A check passes if the region is closer to the other untouched copy than to its own, "
             "and closer than the two untouched copies are to each other.", 19, GREY, width=1420)
    y = text(d, 40, y, "50 checks = 5 regions x 2 histories x 5 times. These are repeated readings of one "
             "simulation, not 50 independent experiments.", 19, GREY, width=1420)
    y += 14
    d.text((1140, y), "clockwise / counterclockwise", font=font(17), fill=GREY)
    y += 28
    for arm, label in (("both", "Both disks"), ("upper", "Upper disk alone"), ("lower", "Lower disk alone"),
                       ("full", "Whole world edited"), ("tiny", "Both disks, 0.000001% weaker")):
        c = counts[arm]
        d.text((40, y + 12), label, font=font(21), fill=INK, anchor="lm")
        bar(d, 390, y, sum(c.values()), 50, 580, RED if arm in ("both", "upper", "lower") else GREY)
        d.text((1140, y + 12), f"{c['cw']} of 25  /  {c['ccw']} of 25", font=font(20), fill=INK, anchor="lm")
        y += 38

    y += 16
    d.line((40, y, W - 40, y), fill=LIGHT, width=3)
    y += 18
    if second is None:
        y = text(d, 40, y, "Test 2 was not run: the preset stopping rule applied after test 1", 26, bold=True)
        y = text(d, 40, y + 6, stop_reason(gate), 22, width=1420)
        y = text(d, 40, y + 6, "There are no second-test numbers. A stop does not show that rebuilding is "
                 "impossible.", 20, GREY, width=1420)
    else:
        score_counts, reason, weak = second
        unreadable = reason == "unreadable_weak_reference"
        verdict = {
            "unreadable_weak_reference":
                f"UNREADABLE. {weak} of 40 reference comparisons were too weak: the changed and untouched "
                "rings differed too little to judge. The counts below are shown but cannot be interpreted.",
            "echo_does_not_restore": "The echo did not meet the preset rule for restoring the rings.",
            "restoration_lost_under_tiny_disturbance":
                "The echo met the rule, but not when made very slightly weaker.",
            "not_specific_a_sham_also_restores":
                "A control also met the rule, so restoration was not specific to the real echo.",
            "restored": "The echo met the rule in every check, also when very slightly weaker. Neither "
                        "control met it."}[reason]
        y = text(d, 40, y, "Test 2 results: ring checks that came close to the changed version", 26, bold=True)
        y = text(d, 40, y, "Close means nearer to the changed copy than to the untouched one, and at most "
                 "half their distance from it. 20 checks = 2 rings x 2 histories x 5 times, per measure. "
                 "Meeting the rule needs 20 of 20 for both.", 19, GREY, width=1420)
        y = text(d, 40, y + 8, verdict, 23, RED if unreadable else INK, True, width=1420)
        y += 14
        d.text((390, y), "Visible shape", font=font(20, True), fill=BLUE)
        d.text((930, y), "Hidden mix", font=font(20, True), fill=PURPLE)
        y += 34
        for arm, label in (("echo", "Real echo"), ("tiny", "Echo, 0.000001% weaker"),
                           ("reverse", "Control: change reversed"), ("shuffle", "Control: change shuffled")):
            d.text((40, y + 12), label, font=font(21), fill=INK, anchor="lm")
            for bx, m, color in ((390, "density", BLUE), (930, "mix", PURPLE)):
                bar(d, bx, y, score_counts[arm][m], 20, 390, GREY if unreadable else color)
            y += 38
    y = text(d, 40, y + 22, "Scope: one selected simulation. This is not evidence of learning or memory, and "
             "says nothing about how often this happens.", 18, GREY, width=1420)
    return img.crop((0, 0, W, y + 20))


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        require(a.out.suffix.lower() == ".png", "--out must end in .png")
        buffer = io.BytesIO()
        draw(*read_runs(a.runs)).save(buffer, "PNG")
        with open(a.out, "xb") as f:
            f.write(buffer.getvalue())
    except Exception as e:  # refuse, never draw from doubtful data
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
