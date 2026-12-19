#!/usr/bin/env python3
"""Fast standalone regression tests for pair_response_law.py (exact, seconds)."""
import pair_response_law as P


def main():
    # 1. evaluator equivalence and marginalization
    assert P.run_evaluator_checks(), "evaluator checks failed"

    # 2. negative controls, including the deliberately invalid pair
    controls = P.run_controls(7)
    assert controls["valid_pair_collision_accepted"], controls
    assert controls["invalid_pair_rejected"], "invalid pair must be rejected"
    assert controls["pair_level_only_collision_rejected_at_triples"], controls
    assert controls["triple_collision_rejected_at_quads"], controls

    # 3. pre-derived exact facts, hand-verified before running:
    #    R = c_{0111} on hand-checked states
    for s, n, r in [("11100100", 8, 1), ("11001100", 8, 0),
                    ("11101110", 8, 2), ("11011110", 8, 1),
                    ("11111111", 8, 0), ("00000000", 8, 0),
                    ("1110", 4, 1), ("111010", 6, 1), ("110110", 6, 0)]:
        assert P.response_def(P.mask_of(s), n) == r, (s, n, r)
        assert P.long_run_count(P.mask_of(s), n) == r or all(
            int(c) for c in s) or not any(int(c) for c in s) or s == "11111111", (s, n)

    # 4. threshold facts: pairs determine R through n=5, fail from n=6;
    #    all triples fail from n=8; quads never fail.
    motif = P.select_motif(P.BASE)
    cv = motif["chosen_v"]
    for n in (4, 5):
        recs, ident, _ = P.sweep_size(n, cv)
        assert recs["pairs"]["max_spread"] == 0, ("pairs sufficient at n=%d" % n)
        assert recs["all_triples"]["max_spread"] == 0
        assert recs["quads"]["max_spread"] == 0
        assert all(ident.values()), ident
    recs, ident, _ = P.sweep_size(6, cv)
    assert recs["pairs"]["max_spread"] >= 1, "pairs must fail at n=6"
    w = recs["pairs"]["witness"]
    assert w["A"] == P.mask_of("111010") or w["B"] == P.mask_of("111010")
    recs, ident, _ = P.sweep_size(7, cv)
    assert recs["all_triples"]["max_spread"] == 0, "triples sufficient at n=7"
    recs, ident, _ = P.sweep_size(8, cv)
    assert recs["all_triples"]["max_spread"] >= 1, "triples must fail at n=8"
    for n in (6, 8):
        recs, ident, _ = P.sweep_size(n, cv)
        assert recs["quads"]["max_spread"] == 0, "quads must determine R"
        assert all(ident.values()), ident

    print("all tests passed")


if __name__ == "__main__":
    main()
